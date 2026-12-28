package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

import android.graphics.Typeface;
import android.view.Gravity;
import android.view.View;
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

    static String remaining(long ms) {
        if (ms <= 0) return "대기 중";
        long minutes = (ms + 59999) / 60000;
        long days = minutes / 1440, hours = minutes / 60 % 24;
        List<String> parts = new ArrayList<>();
        if (days > 0) parts.add(days + "일");
        if (hours > 0) parts.add(hours + "시간");
        if (minutes % 60 > 0 && parts.size() < 2) parts.add(minutes % 60 + "분");
        return String.join(" ", parts) + " 뒤 · 대기 중";
    }

    static void add(Chat c, LinearLayout parent, JSONObject item) {
        if (session(item).equals(c.sid())) add(c, parent, item, null, "");
    }

    static void add(Chat c, LinearLayout parent, JSONObject item, Page page, String filter) {
        insert(c, parent, item, page, filter, -1, false, null, null);
    }

    static void device(Chat c,LinearLayout parent,JSONObject job,Page page,String filter,Runnable reload) {
        insert(c,parent,MobileSchedules.card(job),page,filter,-1,false,job,reload);
    }

    private static void insert(Chat c, LinearLayout parent, JSONObject item, Page page, String filter,
                               int index, boolean expanded, JSONObject local, Runnable reloadLocal) {
        String sid = session(item), id = str(item, "schedule_id");
        if (sid.isEmpty() || id.isEmpty()) return;
        Appearance t = c.a.theme;
        Automation automation = new Automation(c);
        boolean paused = "paused".equals(str(item, "status"));
        boolean repeat = !"once".equals(str(item, "repeat", "once"));
        int edge = paused ? t.textMuted : repeat ? t.primary : t.secondary;
        LinearLayout card = new LinearLayout(c.a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(t.accentLeftCard(t.surface, edge, 16));
        card.setPadding(t.dp(14), t.dp(10), t.dp(10), t.dp(10));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT);
        params.topMargin = t.dp(12);
        parent.addView(card, index, params);

        LinearLayout head = new LinearLayout(c.a) {
            @Override protected void onMeasure(int width, int height) {
                View badge = getChildAt(1), title = getChildAt(0);
                badge.measure(MeasureSpec.UNSPECIFIED, MeasureSpec.UNSPECIFIED);
                boolean stack = badge.getMeasuredWidth() + t.dp(72) > MeasureSpec.getSize(width);
                setOrientation(stack ? VERTICAL : HORIZONTAL);
                LinearLayout.LayoutParams params = (LinearLayout.LayoutParams) title.getLayoutParams();
                params.width = stack ? MATCH_PARENT : 0;
                params.weight = stack ? 0 : 1;
                super.onMeasure(width,height);
            }
        };
        head.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        card.addView(head, MATCH_PARENT, WRAP_CONTENT);
        String title = str(item, "title", "예약");
        TextView name = line(head, t, (paused ? "⏸ " : repeat ? "🔁 " : "⏰ ") + title, 0);
        name.setLayoutParams(new LinearLayout.LayoutParams(0, WRAP_CONTENT, 1));
        name.setSingleLine();
        name.setEllipsize(android.text.TextUtils.TruncateAt.END);
        name.setTypeface(t.face, Typeface.BOLD);
        name.setTextSize(t.cardFont * .95f);
        if (android.os.Build.VERSION.SDK_INT >= 28) name.setAccessibilityHeading(true);
        TextView badge = line(head, t, "", 0);
        badge.setLayoutParams(new LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT));
        badge.setTextSize(t.cardFont * .76f);
        badge.setTypeface(t.face, Typeface.BOLD);
        badge.setPadding(t.dp(8), t.dp(3), t.dp(8), t.dp(3));
        badge.setBackground(t.pill(paused ? t.bgSubtle : repeat ? t.primarySoft : t.secondarySoft, 0));
        badge.setTextColor(paused ? t.approvalSecondary : repeat ? t.approvalEmphasis : t.secondarySoftReadable);

        String kind = switch (str(item, "kind")) {
            case "ai" -> "AI 작업";
            case "service" -> "서비스 실행";
            case "tool" -> "도구 직접 실행";
            default -> "단순 메시지";
        };
        String tool = str(item, "tool_name", str(child(item,"tool"), "tool_id"));
        String source = tool.equals("smartthings_home") ? "스마트싱스" : tool.isEmpty() ? kind : tool;
        String meta = " · " + source + " · " + (repeat ? str(item, "repeat_label") + " 반복" : "1회 실행");
        TextView summary = line(card, t, "", 0);
        summary.setTextSize(t.cardFont * .83f);
        summary.setTextColor(t.approvalSecondary);
        summary.setMinHeight(t.dp(38));
        summary.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout details = new LinearLayout(c.a);
        details.setOrientation(LinearLayout.VERTICAL);
        details.setPadding(t.dp(10), t.dp(8), t.dp(10), t.dp(8));
        details.setBackground(t.shape(t.bgBase, 10, true));
        card.addView(details, MATCH_PARENT, WRAP_CONTENT);
        details.setVisibility(expanded ? View.VISIBLE : View.GONE);
        line(details, t, title, 0);
        long at = 0;
        try {
            Instant instant = Instant.parse(str(item, "next_run_at", str(item,"at")));
            at = instant.toEpochMilli();
            line(details, t, CLOCK.format(instant) + " (한국 시간)", 4);
        } catch (DateTimeParseException ignored) {
            line(details, t, "실행 시각 미정", 4);
        }
        line(details, t, kind + (local == null ? " · Gateway" : " · 이 스마트폰"), 4);
        if (!item.isNull("remaining")) line(details,t,"남은 실행 횟수 "+str(item,"remaining")+"회",4);
        if (!item.isNull("until")) line(details,t,"종료 시각 "+str(item,"until"),4);
        if (local != null && local.has("state")) line(details,t,str(local,"state"),4);
        TextView chip = line(details, t, (tool.isEmpty() ? "" : tool + " · ") + id.substring(Math.max(0,id.length()-8)), 4);
        chip.setTypeface(Typeface.MONOSPACE);
        chip.setBackground(t.shape(t.bgSubtle, 6, false));
        chip.setPadding(t.dp(6), t.dp(6), t.dp(6), t.dp(6));
        chip.setContentDescription("예약 ID 복사 " + id);
        chip.setOnClickListener(v -> c.a.copy(id));
        if (!str(item,"content").isEmpty()) line(details, t, str(item,"content"), 4);
        JSONObject review = child(child(item,"tool"), "review");
        if (review.has("max_steps")) line(details, t, "모델 검토 · 추가 실행 최대 " + review.optInt("max_steps") + "회", 4);
        if (item.opt("notify") instanceof Boolean) {
            TextView notify = line(details, t, "", 6);
            notify.setTextColor(t.secondaryReadable);
            notify.setContentDescription("실행 결과 알림");
            notify.setMinHeight(t.dp(36));
            Runnable render = () -> notify.setText("실행 결과 알림  " + (item.optBoolean("notify") ? "🔔 켜짐" : "🔕 꺼짐"));
            render.run();
            notify.setOnClickListener(v -> {
                if (local!=null) {
                    new MobileSchedules(c).edit(local,reloadLocal);
                    return;
                }
                boolean next = !item.optBoolean("notify");
                v.setEnabled(false);
                c.a.run(() -> automation.api.put(Gateway.S + "/" + sid + "/schedules/" + id + "/notification", obj("notify",next)),
                        r -> {
                            set(item,"notify",next);
                            render.run();
                            v.setEnabled(true);
                            refresh(c.a,sid);
                        }, e -> {
                            v.setEnabled(true);
                            c.a.notice("알림 설정을 변경하지 못했습니다.");
                        });
            });
        }
        for (int i=0; i<details.getChildCount(); i++)
            ((TextView)details.getChildAt(i)).setTextSize(t.cardFont * .82f);

        Runnable reload = page == null ? null : () -> {
            page.close();
            automation.list(filter);
        };
        final long due = at;
        class Timer implements Runnable, View.OnAttachStateChangeListener {
            long nextCheck;
            void draw() {
                long now = System.currentTimeMillis();
                String label = paused ? "일시정지됨" : remaining(due-now);
                if (!label.contentEquals(badge.getText())) badge.setText(label);
                String when = "시각 미정";
                if (due > 0) {
                    ZoneId zone = ZoneId.of("Asia/Seoul");
                    ZonedDateTime time = Instant.ofEpochMilli(due).atZone(zone);
                    LocalDate today = LocalDate.now(zone);
                    String date = time.toLocalDate().equals(today) ? "오늘" :
                            time.toLocalDate().equals(today.plusDays(1)) ? "내일" : time.format(DateTimeFormatter.ofPattern("MM/dd"));
                    when = date + " " + time.format(DateTimeFormatter.ofPattern("a h:mm", Locale.KOREA));
                }
                String description = when + meta + (details.getVisibility()==View.GONE ? "  ▾" : "  ▴");
                if (!description.contentEquals(summary.getText())) summary.setText(description);
            }
            public void run() {
                if (!card.isAttachedToWindow()) return;
                if (card.isShown() && card.hasWindowFocus()) {
                    draw();
                    long now = System.currentTimeMillis();
                    if (!paused && due > 0 && due <= now && now >= nextCheck) {
                        nextCheck = now + 15000;
                        if (local!=null) {
                            c.a.run(()->child(MobileStore.open(c.a).schedules(c.a.mobileScope),id),current->{
                                if (card.isAttachedToWindow() && !current.toString().equals(local.toString()))
                                    reloadLocal.run();
                            },error->nextCheck=System.currentTimeMillis()+60000);
                        } else if (page == null) refresh(c.a,sid);
                        else c.a.run(() -> automation.api.get(Gateway.S + "/" + sid + "/schedules").getJSONArray("data"), list -> {
                            if (!card.isAttachedToWindow()) return;
                            int position = parent.indexOfChild(card);
                            for (JSONObject current : rows(list)) {
                                if (!id.equals(str(current,"schedule_id"))) continue;
                                if (str(item,"next_run_at").equals(str(current,"next_run_at"))
                                        && str(item,"status").equals(str(current,"status"))) return;
                                parent.removeView(card);
                                insert(c,parent,current,page,filter,position,details.getVisibility()==View.VISIBLE,null,null);
                                return;
                            }
                            parent.removeView(card);
                            if (parent.getChildCount()==0) page.text("등록된 예약이 없습니다.");
                        }, error -> nextCheck = System.currentTimeMillis()+60000);
                    }
                }
                card.postDelayed(this, 5000);
            }
            public void onViewAttachedToWindow(View v) { v.post(this); }
            public void onViewDetachedFromWindow(View v) { v.removeCallbacks(this); }
        }
        Timer timer = new Timer();
        summary.setOnClickListener(v -> {
            details.setVisibility(details.getVisibility()==View.GONE ? View.VISIBLE : View.GONE);
            timer.draw();
        });
        timer.draw();
        card.addOnAttachStateChangeListener(timer);
        if (card.isAttachedToWindow()) card.post(timer);

        ApprovalActions actions = new ApprovalActions(c.a, null);
        actions.setPadding(0, t.dp(4), 0, 0);
        card.addView(actions, MATCH_PARENT, WRAP_CONTENT);
        LinearLayout first = new ApprovalActions(c.a, null), last = new ApprovalActions(c.a, null);
        actions.addView(first, WRAP_CONTENT, WRAP_CONTENT);
        actions.addView(last, new LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, 1));
        String toggle = Automation.toggle(item);
        if (local != null) {
            MobileSchedules device=new MobileSchedules(c);
            button(first,t,paused ? R.drawable.ic_resume : R.drawable.ic_schedule_pause,
                    Automation.actionLabel(toggle),t.text,()->device.action(local,toggle,reloadLocal));
            button(first,t,R.drawable.ic_edit,"수정",t.text,()->device.edit(local,reloadLocal));
            button(last,t,R.drawable.ic_remove_item,"삭제",t.red,()->device.action(local,"delete",reloadLocal));
            last.addView(new Space(c.a),new LinearLayout.LayoutParams(0,0,1));
            button(last,t,R.drawable.ic_schedule_run,"지금 실행",t.approvalEmphasis,
                    ()->device.action(local,"run",reloadLocal));
            return;
        }
        button(first,t,paused ? R.drawable.ic_resume : R.drawable.ic_schedule_pause,Automation.actionLabel(toggle),t.text, () -> automation.confirmAction(item,toggle,reload));
        button(first,t,R.drawable.ic_edit,"수정",t.text, () -> automation.edit(page == null ? sid : filter,item,page));
        button(last,t,R.drawable.ic_remove_item,"삭제",t.red, () -> automation.confirmAction(item,"delete",reload));
        last.addView(new Space(c.a), new LinearLayout.LayoutParams(0, 0, 1));
        button(last,t,R.drawable.ic_schedule_run,"지금 실행",t.approvalEmphasis, () -> automation.confirmAction(item,"run",null));
    }

    private static TextView line(LinearLayout box, Appearance t, String text, int top) {
        TextView view = new TextView(box.getContext());
        view.setText(text);
        view.setTypeface(t.face);
        view.setTextColor(t.text);
        view.setTextSize(t.cardFont);
        view.setPadding(0, t.dp(top), 0, 0);
        box.addView(view, MATCH_PARENT, WRAP_CONTENT);
        return view;
    }

    private static void button(LinearLayout parent, Appearance t, int icon, String label, int color, Runnable click) {
        boolean run = icon == R.drawable.ic_schedule_run;
        TextView b = line(parent,t,run ? "" : label,0);
        android.graphics.drawable.Drawable image = b.getContext().getDrawable(icon).mutate();
        image.setTint(color);
        int size = t.dp(run ? 18 : 14);
        image.setBounds(0,0,size,size);
        b.setCompoundDrawablesRelative(image,null,null,null);
        if (!run) b.setCompoundDrawablePadding(t.dp(3));
        b.setFocusable(true);
        b.setGravity(Gravity.CENTER);
        b.setTextSize(t.cardFont * (run ? 1.1f : .79f));
        b.setTextColor(color);
        b.setTypeface(t.face,Typeface.BOLD);
        b.setBackground(t.pill(run ? t.primarySoft : t.bgBase,run ? 0 : t.border));
        b.setMinWidth(t.dp(40));
        b.setMinHeight(t.dp(40));
        b.setPadding(t.dp(run ? 11 : 7),0,t.dp(run ? 11 : 7),0);
        b.setContentDescription(label);
        b.setOnClickListener(v -> click.run());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT);
        params.setMarginEnd(t.dp(5));
        b.setLayoutParams(params);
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
