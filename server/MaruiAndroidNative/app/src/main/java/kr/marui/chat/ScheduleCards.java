package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

import android.graphics.Typeface;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.time.format.*;
import java.util.*;

final class ScheduleCards {
    private static final DateTimeFormatter CLOCK =
            DateTimeFormatter.ofPattern("yyyy. M. d. a h:mm", Locale.KOREA)
                    .withZone(ZoneId.of("Asia/Seoul"));

    // A batch also carries its first entry in the legacy singular field.
    static List<JSONObject> items(JSONObject turn) {
        if (turn.has("schedules")) return rows(turn, "schedules");
        JSONObject single = turn.optJSONObject("schedule");
        return single == null ? Collections.emptyList() : Collections.singletonList(single);
    }

    private static String summary(JSONObject item) {
        String kind = switch (str(item, "kind")) {
            case "ai" -> "AI 작업";
            case "service" -> "서비스 실행";
            case "tool" -> "도구 직접 실행";
            default -> "단순 메시지";
        };
        String when = "일시정지";
        if (!"paused".equals(str(item, "status"))) {
            try {
                when = CLOCK.format(Instant.parse(str(item, "next_run_at"))) + " (한국 시간)";
            } catch (DateTimeParseException e) {
                when = "실행 시각 미정";
            }
        }
        String text = String.join(" · ", kind, str(item, "repeat_label", "한 번"), when)
                + "\n결과 · 예약 실행 내역";
        if (item.opt("notify") instanceof Boolean)
            text += item.optBoolean("notify") ? " · 예약 결과 알림 받기" : " · 예약 결과 알림 받지 않기";
        JSONObject review = child(child(item, "tool"), "review");
        if (review.has("max_steps")) text += " · 모델 검토 · 추가 실행 최대 " + review.optInt("max_steps") + "회";
        return text;
    }

    static void add(Chat c, LinearLayout parent, JSONObject item) {
        if (session(item).isEmpty() || !c.sid().equals(session(item))
                || str(item, "schedule_id").isEmpty()) return;
        Appearance t = c.a.theme;
        LinearLayout card = new LinearLayout(c.a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(t.shape(t.surface, 14, true));
        card.setPadding(t.dp(16), t.dp(16), t.dp(16), t.dp(6));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT);
        params.topMargin = t.dp(12);
        parent.addView(card, params);

        TextView name = line(card, t, str(item, "title", "예약"), 0);
        name.setTypeface(t.face, Typeface.BOLD);
        if (android.os.Build.VERSION.SDK_INT >= 28) name.setAccessibilityHeading(true);
        String content = str(item, "content");
        if (!content.isEmpty()) line(card, t, content, 10);
        TextView detail = line(card, t, summary(item), 12);
        detail.setTextSize(t.cardFont * .85f);
        detail.setTextColor(t.approvalSecondary);

        Automation automation = new Automation(c);
        // Wrap the two pairs, then individual buttons, when the card is narrow.
        ApprovalActions actions = new ApprovalActions(c.a, null);
        actions.setPadding(0, t.dp(6), 0, 0);
        card.addView(actions, MATCH_PARENT, WRAP_CONTENT);
        LinearLayout first = new ApprovalActions(c.a, null), last = new ApprovalActions(c.a, null);
        actions.addView(first, WRAP_CONTENT, WRAP_CONTENT);
        actions.addView(last, WRAP_CONTENT, WRAP_CONTENT);
        button(first, t, R.drawable.ic_edit, "수정", () ->
                automation.edit(session(item), item, null));
        for (String verb : new String[] {Automation.toggle(item), "run", "delete"}) {
            int icon = switch (verb) {
                case "resume" -> R.drawable.ic_resume;
                case "pause" -> R.drawable.ic_schedule_pause;
                case "run" -> R.drawable.ic_schedule_run;
                default -> R.drawable.ic_remove_item;
            };
            button(verb.equals("delete") || verb.equals("run") ? last : first, t,
                    icon, Automation.actionLabel(verb), () -> automation.confirmAction(item, verb, null));
        }
    }

    private static TextView line(LinearLayout box, Appearance t, String text, int top) {
        TextView view = new TextView(box.getContext());
        view.setText(text);
        view.setTypeface(t.face);
        view.setTextColor(t.text);
        view.setTextSize(t.cardFont);
        view.setLineSpacing(0, 1.28f);
        view.setPadding(0, t.dp(top), 0, 0);
        box.addView(view, MATCH_PARENT, WRAP_CONTENT);
        return view;
    }

    private static void button(LinearLayout parent, Appearance t, int icon, String label, Runnable click) {
        ImageButton b = new ImageButton(parent.getContext());
        b.setImageResource(icon);
        b.setBackground(null);
        b.setMinimumWidth(t.dp(48));
        b.setPadding(0, 0, 0, 0);
        b.setContentDescription(label);
        b.setTooltipText(label);
        b.setOnClickListener(v -> click.run());
        t.paint(b);
        if (icon == R.drawable.ic_remove_item) b.setColorFilter(t.red);
        parent.addView(b, t.dp(48), t.dp(48));
    }

    static void refresh(MainActivity a, String sid) {
        for (Chat chat : new Chat[] {a.primary, a.secondary}) {
            if (chat == null || !sid.equals(chat.sid())) continue;
            Transcript transcript = chat.transcript;
            if (transcript.items.stream().noneMatch(t -> t.has("schedule") || t.has("schedules"))) continue;
            int version = ++transcript.scheduleVersion;
            Gateway api = a.api;
            a.run(() -> api.get(Gateway.S + "/" + sid + "/schedules").getJSONArray("data"), data -> {
                if (version != transcript.scheduleVersion || !sid.equals(chat.sid())) return;
                Map<String, JSONObject> current = new HashMap<>();
                for (JSONObject item : rows(data)) current.put(str(item, "schedule_id"), item);
                for (int i = 0; i < transcript.items.size(); i++) {
                    JSONObject turn = transcript.items.get(i);
                    List<JSONObject> old = items(turn);
                    if (old.isEmpty()) continue;
                    JSONArray updated = new JSONArray();
                    boolean changed = false;
                    for (JSONObject entry : old) {
                        JSONObject next = current.get(str(entry, "schedule_id"));
                        if (next != null) updated.put(next);
                        if (next == null || !entry.toString().equals(next.toString())) changed = true;
                    }
                    if (!changed) continue;
                    turn.remove("schedules");
                    turn.remove("schedule");
                    if (updated.length() > 0) set(turn, "schedule", updated.optJSONObject(0));
                    if (updated.length() > 1) set(turn, "schedules", updated);
                    transcript.notifyItemChanged(i);
                }
            }, error -> a.notice("예약을 변경했지만 카드를 갱신하지 못했습니다. 대화를 다시 열어 주세요."));
        }
    }
}
