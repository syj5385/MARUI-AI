package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.Tools.RPATH;

import android.graphics.drawable.GradientDrawable;
import android.text.*;
import android.text.style.*;
import android.view.*;
import android.widget.*;

import androidx.core.graphics.ColorUtils;

import org.json.*;

import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

final class RunnerMonitor {
    final Page p;
    final MainActivity a;
    final Gateway api;
    final Appearance t;
    final boolean slots;
    final LinearLayout chart, pair;
    final TextView notice, time;
    final View refresh;
    final int fill, track;
    int revision;
    final Runnable tick = this::load;
    LinearLayout workspace;

    RunnerMonitor(Page page, boolean jobs) {
        p = page;
        a = p.a;
        t = p.t;
        api = a.api;
        slots = jobs;
        fill = t.primary;
        track = t.bgSubtle;
        p.clear();
        refresh =
                p.bar(jobs ? "공용 실행 슬롯" : "Ubuntu Runner 저장공간", this::load, null)
                        .findViewById(R.id.reload);
        View root = p.add(R.layout.view_runner_status);
        chart = root.findViewById(R.id.runnerChart);
        pair = root.findViewById(R.id.runnerPair);
        notice = root.findViewById(R.id.runnerNotice);
        time = root.findViewById(R.id.runnerTime);
        if (!jobs) {
            TextView note = root.findViewById(R.id.runnerNote);
            note.setVisibility(View.VISIBLE);
            note.setText(R.string.runner_channel_info);
            workspace = p.add(R.layout.item_vertical);
        }
        p.dialog.setOnDismissListener(
                d -> {
                    a.dialogs.remove(p.dialog);
                    a.ui.removeCallbacks(tick);
                    revision++;
                });
        load();
    }

    void load() {
        a.ui.removeCallbacks(tick);
        if (!p.open()) return;
        if (!a.foreground) {
            a.ui.postDelayed(tick, 10000);
            return;
        }
        if (workspace != null) workspace.removeAllViews();
        int rev = ++revision;
        refresh.setEnabled(false);
        if (chart.getChildCount() == 0) notice("확인 중…");
        a.run(
                () -> api.get(RPATH + (slots ? "execution" : "channels")),
                result -> {
                    if (!active(rev)) return;
                    if (slots) {
                        renderSlots(result);
                        done("");
                        return;
                    }
                    channels(result);
                    JSONObject channels = child(result, "channels");
                    if (!result.optBoolean("enabled")
                            || !(channels.optBoolean("general")
                                    || channels.optBoolean("instant"))) {
                        chart.removeAllViews();
                        done(
                                result.optBoolean("enabled")
                                        ? "아래에서 일반 대화 또는 Instant를 연결하면 저장공간이 표시됩니다."
                                        : "키 설정에서 Ubuntu Runner 사용을 허용해 주세요.");
                        return;
                    }
                    a.run(
                            () -> api.get(RPATH + "storage"),
                            data -> {
                                if (!active(rev)) return;
                                if (data.has("channels")) channels(data);
                                JSONObject capacity = child(data, "capacity");
                                if (capacity.optLong("total") <= 0) {
                                    chart.removeAllViews();
                                    done("저장공간을 확인할 수 없습니다.");
                                    return;
                                }
                                disk(capacity);
                                if (data.optBoolean("manage")) {
                                    String channel = child(data,"channels").optBoolean("general") ? "general" : "instant";
                                    ResultCenter center = new ResultCenter(a.primary);
                                    LinearLayout actions = new LinearLayout(a);
                                    actions.setOrientation(LinearLayout.HORIZONTAL);
                                    LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-1, -2);
                                    alp.topMargin = t.dp(10);
                                    workspace.addView(actions, alp);
                                    String[] labels = {"워크스페이스 파일 관리", "워크스페이스 비우기", "러너 완전 초기화"};
                                    String[] shortLabels = {"파일 관리", "비우기", "완전 초기화"};
                                    for (int i = 0; i < labels.length; i++) {
                                        String label = labels[i];
                                        Button b = p.action(actions, shortLabels[i], () -> {
                                            if (label.equals("워크스페이스 파일 관리")) center.files(channel, "", false, 0);
                                            else center.maintain(channel, label.equals("러너 완전 초기화"), this::load);
                                        });
                                        b.setContentDescription(label);
                                        b.setTag(i == 0 ? "btn-outline" : "danger-btn");
                                        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, -2, 1);
                                        if (i > 0) blp.setMarginStart(t.dp(8));
                                        b.setLayoutParams(blp);
                                        b.setSingleLine(true);
                                        b.setTextSize(t.font * .86f);
                                        t.paint(b);
                                    }
                                }
                                done("");
                            },
                            e -> error(rev, e));
                },
                e -> {
                    if (active(rev)) pair.removeAllViews();
                    error(rev, e);
                });
    }

    boolean active(int rev) {
        return p.open() && rev == revision;
    }

    void notice(String message) {
        notice.setText(message);
        notice.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    void done(String message) {
        notice(message);
        refresh.setEnabled(true);
        time.setText(
                a.getString(
                        slots ? R.string.monitor_poll_time : R.string.monitor_time,
                        LocalTime.now().format(DateTimeFormatter.ofPattern("HH:mm:ss"))));
        if (slots) a.ui.postDelayed(tick, 10000);
    }

    void error(int rev, Exception e) {
        if (!active(rev)) return;
        chart.removeAllViews();
        done(a.error(e));
        time.setText("");
    }

    <T extends View> T inflate(LinearLayout parent, int layout) {
        T v = (T) a.getLayoutInflater().inflate(layout, parent, false);
        parent.addView(v);
        t.paint(v);
        return v;
    }

    LinearLayout metric(LinearLayout parent, String label, String value, int color) {
        LinearLayout box = inflate(parent, R.layout.item_metric);
        if (parent.getOrientation() == LinearLayout.VERTICAL)
            box.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        TextView title = box.findViewById(R.id.label);
        title.setText(label);
        if (color != 0) dot(title, color);
        TextView number = box.findViewById(R.id.value);
        number.setText(value);
        number.setTextSize(t.font * 1.1f);
        return box;
    }

    void dot(TextView view, int color) {
        GradientDrawable d = t.shape(color, 6, false);
        d.setBounds(0, 0, t.dp(10), t.dp(10));
        view.setCompoundDrawablesRelative(d, null, null, null);
        view.setCompoundDrawablePadding(t.dp(6));
    }

    void channels(JSONObject data) {
        pair.removeAllViews();
        pair.setOrientation(
                a.getResources().getConfiguration().screenWidthDp < t.font * 20 + 32
                        ? LinearLayout.VERTICAL
                        : LinearLayout.HORIZONTAL);
        for (String channel : new String[] {"general", "instant"}) {
            boolean enabled = data.optBoolean("enabled"),
                    on = enabled && child(data, "channels").optBoolean(channel);
            String title = channel.equals("general") ? "일반 대화" : "Instant";
            LinearLayout box = metric(pair, title, "", 0);
            if (pair.getOrientation() == LinearLayout.VERTICAL)
                box.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
            box.setPaddingRelative(
                    channel.equals("instant") ? t.dp(7) : 0,
                    t.dp(8),
                    channel.equals("general") ? t.dp(7) : 0,
                    t.dp(8));
            box.findViewById(R.id.value).setVisibility(View.GONE);
            Switch button = inflate(box, R.layout.item_switch);
            button.setContentDescription(title + " Ubuntu Runner 연결");
            button.setChecked(on);
            button.setEnabled(enabled);
            button.setText(on ? "연결 켜짐" : "연결 꺼짐");
            button.setTextSize(t.font * .9f);
            button.setTextColor(on ? t.secondaryReadable : t.textMuted);
            dot(button, on ? t.secondary : track);
            button.setOnCheckedChangeListener(
                    (v, value) -> {
                        revision++;
                        p.lock(true);
                        a.run(
                                () -> api.put(RPATH + channel, obj("connected", value)),
                                r -> {
                                    p.lock(false);
                                    if (p.open()) load();
                                },
                                e -> {
                                    p.lock(false);
                                    if (p.open()) {
                                        channels(data);
                                        done(a.error(e));
                                    }
                                });
                    });
        }
    }

    static String size(long bytes) {
        if (bytes >= 1073741824L)
            return String.format(Locale.KOREA, "%.2f GiB", bytes / 1073741824d);
        if (bytes >= 1048576L) return String.format(Locale.KOREA, "%.1f MiB", bytes / 1048576d);
        return (long) Math.ceil(bytes / 1024d) + " KiB";
    }

    void disk(JSONObject data) {
        chart.removeAllViews();
        View box = inflate(chart, R.layout.item_disk);
        long total = data.optLong("total"),
                used = data.optLong("used"),
                free = data.optLong("free");
        float ratio = Math.max(0, Math.min(1, used / (float) total));
        TextView label = box.findViewById(R.id.diskPercent);
        java.text.NumberFormat fmt = java.text.NumberFormat.getPercentInstance(Locale.KOREA);
        fmt.setMaximumFractionDigits(1);
        label.setText(fmt.format(ratio));
        label.setTextSize(2 * t.font);
        box.<TextView>findViewById(R.id.diskTotal)
                .setText(a.getString(R.string.disk_total, size(total)));
        View meter = box.findViewById(R.id.diskMeter), bar = box.findViewById(R.id.diskFill);
        meter.setBackground(t.shape(track, 8, false));
        meter.setClipToOutline(true);
        bar.setBackground(t.shape(fill, 8, false));
        ((LinearLayout.LayoutParams) bar.getLayoutParams()).weight = ratio;
        LinearLayout sizes = box.findViewById(R.id.diskSizes);
        metric(sizes, "사용 중", size(used), fill);
        metric(sizes, "사용 가능", size(free), track);
        TextView reserved = box.findViewById(R.id.reserved);
        if (total > used + free)
            reserved.setText(a.getString(R.string.disk_reserved, size(total - used - free)));
        else reserved.setVisibility(View.GONE);
    }

    void renderSlots(JSONObject data) {
        chart.removeAllViews();
        pair.removeAllViews();
        int total = data.optInt("slots"),
                used = data.optInt("occupied"),
                waiting = data.optInt("waiting");
        LinearLayout box = inflate(chart, R.layout.item_slot_chart);
        box.<SlotRing>findViewById(R.id.slotRing).set(total, used, fill, track);
        TextView count = box.findViewById(R.id.slotCount);
        SpannableString text = new SpannableString(used + " / " + total);
        text.setSpan(
                new RelativeSizeSpan(1.75f),
                0,
                String.valueOf(used).length(),
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        text.setSpan(
                new ForegroundColorSpan(t.muted),
                String.valueOf(used).length(),
                text.length(),
                Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        count.setText(text);
        LinearLayout legend = box.findViewById(R.id.slotLegend);
        metric(legend, "사용 중", used + "개", fill);
        metric(legend, "빈 슬롯", (total - used) + "개", track);
        box.addOnLayoutChangeListener(
                (v, l, y, r, b, ol, ot, or, ob) -> {
                    if (r - l == or - ol) return;
                    boolean small = r - l < t.dp(Math.max(320, 20 * t.font));
                    box.setOrientation(small ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
                    legend.setOrientation(small ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
                    LinearLayout.LayoutParams lp =
                            (LinearLayout.LayoutParams) legend.getLayoutParams();
                    lp.setMarginStart(small ? 0 : t.dp(28));
                    lp.width = small ? -1 : -2;
                    legend.setLayoutParams(lp);
                    for (int i = 0; i < legend.getChildCount(); i++)
                        legend.getChildAt(i)
                                .setLayoutParams(
                                        new LinearLayout.LayoutParams(
                                                small ? 0 : -2, -2, small ? 1 : 0));
                });
        metric(pair, "내 대기 작업", waiting + "건", 0);
        metric(pair, "최장 대기", waiting == 0 ? "—" : elapsed(data.optLong("oldest_seconds")), 0);
    }

    static String elapsed(long s) {
        return s >= 3600
                ? s / 3600 + "시간 " + s % 3600 / 60 + "분"
                : s >= 60 ? s / 60 + "분 " + s % 60 + "초" : s + "초";
    }
}
