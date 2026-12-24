package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.graphics.*;
import android.text.InputType;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.util.*;

final class CalendarPanel {
    static final String URL = A + "/calendar";
    static final ZoneId KST = ZoneId.of("Asia/Seoul");
    final Page p;
    final Chat c;
    final MainActivity a;
    final Appearance theme;
    final Gateway api;
    LocalDate day = LocalDate.now(KST);
    JSONObject data;
    int version;
    boolean filtering, failed;
    final Runnable poll =
            new Runnable() {
                public void run() {
                    if (!p.open()) return;
                    if (a.dialogs.isEmpty() && p.page.isShown()) refresh();
                    p.page.postDelayed(this, 10000);
                }
            };

    CalendarPanel(Sessions menu) {
        p = menu.p;
        c = menu.c;
        a = c.a;
        theme = a.theme;
        api = a.api;
    }

    void start() {
        draw();
        poll.run();
    }

    void stop() {
        version++;
        p.page.removeCallbacks(poll);
    }

    void refresh() {
        if (!p.open() || filtering) return;
        int ticket = ++version;
        JSONObject args = obj("action", "list", "month", YearMonth.from(day).toString());
        a.run(
                () -> api.post(URL, args),
                r -> {
                    if (!p.open() || ticket != version) return;
                    if (data != null && data.toString().equals(r.toString()) && !failed) return;
                    failed = false;
                    data = r;
                    draw();
                },
                e -> {
                    if (!p.open() || ticket != version) return;
                    failed = true;
                    draw();
                    p.row("다시 불러오기", a.error(e), this::refresh);
                });
    }

    void select(LocalDate d) {
        if (d.getYear() < 2000 || d.getYear() > 2099) return;
        boolean changed = !YearMonth.from(d).equals(YearMonth.from(day));
        day = d;
        if (changed) data = null;
        draw();
        if (changed) refresh();
    }

    LinearLayout line(LinearLayout parent) {
        LinearLayout v = new LinearLayout(a);
        v.setGravity(Gravity.CENTER_VERTICAL);
        parent.addView(v, new LinearLayout.LayoutParams(-1, -2));
        return v;
    }

    TextView cell(LinearLayout row, String label, Runnable action) {
        TextView v = new TextView(a);
        v.setText(label);
        v.setGravity(Gravity.CENTER);
        v.setMinHeight(theme.dp(action == null ? 32 : 46));
        if (action != null) {
            v.setFocusable(true);
            v.setOnClickListener(view -> action.run());
            v.setBackgroundResource(android.R.drawable.list_selector_background);
        }
        theme.paint(v);
        row.addView(v, new LinearLayout.LayoutParams(0, -2, 1));
        return v;
    }

    void icon(LinearLayout row, int drawable, String title, Runnable action) {
        ImageButton button = new ImageButton(a);
        button.setImageResource(drawable);
        button.setContentDescription(title);
        button.setBackgroundResource(android.R.drawable.list_selector_background);
        button.setColorFilter(theme.text);
        button.setOnClickListener(v -> action.run());
        row.addView(button, new LinearLayout.LayoutParams(theme.dp(44), theme.dp(44)));
    }

    void filter(LinearLayout row, String title, String field) {
        boolean isTools = field.equals("tools");
        boolean checked = data == null || data.optBoolean(field);
        Switch box = (Switch) a.getLayoutInflater().inflate(R.layout.item_switch, row, false);
        box.setText(title);
        theme.paint(box);
        if (isTools) {
            int[][] states = {{android.R.attr.state_checked}, {}};
            box.setTrackTintList(
                    new android.content.res.ColorStateList(
                            states, new int[] {theme.secondary, theme.bgSubtle}));
            box.setThumbTintList(
                    new android.content.res.ColorStateList(
                            states,
                            new int[] {
                                theme.secondaryContrast,
                                theme.dark ? theme.textMain : theme.bgSurface
                            }));
        }
        android.graphics.drawable.GradientDrawable dot =
                theme.shape(isTools ? theme.secondary : theme.primary, 99, false);
        dot.setBounds(0, 0, theme.dp(8), theme.dp(8));
        box.setCompoundDrawablesRelative(dot, null, null, null);
        box.setCompoundDrawablePadding(theme.dp(6));
        box.setBackground(
                theme.pill(
                        checked ? (isTools ? theme.secondarySoft : theme.primarySoft) : theme.bgSubtle,
                        checked ? 0 : theme.border));
        box.setPadding(theme.dp(12), theme.dp(4), theme.dp(10), theme.dp(4));
        box.setMinHeight(theme.dp(38));
        box.setTextSize(theme.font * .86f);
        box.setTextColor(
                checked ? (isTools ? theme.secondaryReadable : theme.primary) : theme.textMuted);
        box.setEnabled(data != null && !filtering);
        box.setChecked(checked);
        box.setOnCheckedChangeListener(
                (button, on) -> {
                    if (filtering || data == null) return;
                    ++version;
                    filtering = true;
                    JSONObject body =
                            obj(
                                    "action",
                                    "filters",
                                    "personal",
                                    data.optBoolean("personal"),
                                    "tools",
                                    data.optBoolean("tools"));
                    set(body, field, on);
                    draw();
                    a.run(
                            () -> api.post(URL, body),
                            r -> {
                                filtering = false;
                                if (!p.open()) return;
                                if (data != null && r.optBoolean("saved")) set(data, field, on);
                                draw();
                                refresh();
                            },
                            e -> {
                                filtering = false;
                                if (p.open()) {
                                    a.notice(a.error(e));
                                    draw();
                                    refresh();
                                }
                            });
                });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1);
        if (isTools) lp.setMarginStart(theme.dp(8));
        row.addView(box, lp);
    }

    boolean matches(JSONObject item, LocalDate d) {
        String start = str(item, "start");
        if (str(item, "kind").equals("tool"))
            return data.optBoolean("tools") && start.startsWith(d.toString());
        return data.optBoolean("personal")
                && start.compareTo(d + "T23:59") <= 0
                && str(item, "end").compareTo(d + "T00:00") > 0;
    }

    void draw() {
        if (!p.open()) return;
        p.body.removeAllViews();
        p.body.setBackgroundColor(theme.bgBase);
        LinearLayout top = line(p.body);
        TextView title = cell(top, "캘린더", null);
        title.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        title.setTypeface(theme.face, Typeface.BOLD);
        title.setTextSize(theme.font * 1.08f);
        icon(
                top,
                R.drawable.ic_add,
                "추가",
                () -> {
                    Page add = new Page(a, "추가", Page.Size.COMPACT);
                    LinearLayout addCard = add.cardList();
                    add.cardRow(
                            addCard,
                            "개인 일정 추가",
                            () -> {
                                add.close();
                                edit(null, "all");
                            });
                    add.cardRow(
                            addCard,
                            "도구 실행 예약",
                            () -> {
                                add.close();
                                new Automation(c)
                                        .edit("", null, null, day + "T09:00", this::refresh);
                            });
                });
        icon(top, R.drawable.ic_close, "캘린더 닫기", p::close);

        LinearLayout calCard = p.card();
        LinearLayout nav = line(calCard);
        icon(nav, R.drawable.ic_back, "이전 달", () -> select(day.withDayOfMonth(1).minusMonths(1)));
        TextView monthLabel = cell(nav, day.getYear() + "년 " + day.getMonthValue() + "월", null);
        monthLabel.setTypeface(theme.face, Typeface.BOLD);
        icon(nav, R.drawable.ic_back, "다음 달", () -> select(day.withDayOfMonth(1).plusMonths(1)));
        nav.getChildAt(2).setRotation(180);
        Button todayBtn = p.action(nav, "오늘", () -> select(LocalDate.now(KST)));
        todayBtn.setTag("pill");
        theme.paint(todayBtn);

        LinearLayout filters = line(calCard);
        filters.setPadding(0, theme.dp(8), 0, theme.dp(10));
        filter(filters, "개인 일정", "personal");
        filter(filters, "도구 예약", "tools");

        LinearLayout week = line(calCard);
        for (String s : "일월화수목금토".split(""))
            if (!s.isEmpty()) {
                TextView wd = cell(week, s, null);
                wd.setTextColor(theme.textMuted);
                wd.setTextSize(theme.font * .82f);
            }
        int offset = day.withDayOfMonth(1).getDayOfWeek().getValue() % 7;
        List<JSONObject> items = rows(data, "items");
        for (int i = 0; i < ((offset + day.lengthOfMonth() + 6) / 7) * 7; i++) {
            if (i % 7 == 0) week = line(calCard);
            int n = i - offset + 1;
            if (n < 1 || n > day.lengthOfMonth()) {
                cell(week, "", null);
                continue;
            }
            LocalDate d = day.withDayOfMonth(n);
            boolean event = false, tool = false;
            for (JSONObject x : items)
                if (matches(x, d)) {
                    if (str(x, "kind").equals("tool")) tool = true;
                    else event = true;
                }
            android.text.SpannableStringBuilder cellText =
                    new android.text.SpannableStringBuilder(n + "\n");
            if (event) {
                int start = cellText.length();
                cellText.append("•");
                cellText.setSpan(
                        new android.text.style.ForegroundColorSpan(
                                day.equals(d) ? theme.primaryContrast : theme.primary),
                        start,
                        cellText.length(),
                        android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            if (tool) {
                int start = cellText.length();
                cellText.append("•");
                cellText.setSpan(
                        new android.text.style.ForegroundColorSpan(
                                day.equals(d) ? theme.primaryContrast : theme.secondary),
                        start,
                        cellText.length(),
                        android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            TextView v = cell(week, "", () -> select(d));
            v.setText(cellText);
            v.setContentDescription(d + (event ? " 개인 일정" : "") + (tool ? " 도구 예약" : ""));
            v.setSelected(day.equals(d));
            if (day.equals(d)) {
                v.setBackground(theme.shape(theme.primary, 12, false));
                v.setTextColor(theme.primaryContrast);
                v.setTypeface(theme.face, Typeface.BOLD);
            } else if (d.equals(LocalDate.now(KST)))
                v.setBackground(theme.shape(theme.primarySoft, 12, true));
        }

        LinearLayout agendaCard = p.card();
        TextView agendaTitle = new TextView(a);
        agendaTitle.setTag("heading");
        agendaTitle.setText(
                day.getMonthValue()
                        + "월 "
                        + day.getDayOfMonth()
                        + "일 · "
                        + "일월화수목금토".charAt(day.getDayOfWeek().getValue() % 7)
                        + "요일");
        agendaTitle.setPadding(0, 0, 0, theme.dp(10));
        agendaCard.addView(agendaTitle);
        theme.paint(agendaTitle);

        if (data == null) {
            TextView loading = new TextView(a);
            loading.setTag("muted");
            loading.setText("불러오는 중…");
            agendaCard.addView(loading);
            theme.paint(loading);
            return;
        }
        boolean empty = true;
        int rowCount = 0;
        for (JSONObject item : items)
            if (matches(item, day)) {
                empty = false;
                boolean tool = str(item, "kind").equals("tool");
                String start = str(item, "start"),
                        time =
                                child(item, "event").optBoolean("all_day")
                                        ? "종일"
                                        : start.startsWith(day.toString())
                                                ? start.substring(11)
                                                : "계속";
                if (rowCount++ > 0) p.divider(agendaCard);
                String label = (tool ? "▪ " : "• ") + time + "  " + str(item, "title");
                LinearLayout v =
                        (LinearLayout)
                                a.getLayoutInflater().inflate(R.layout.item_setting, agendaCard, false);
                v.setPadding(theme.dp(4), theme.dp(4), theme.dp(2), theme.dp(4));
                v.<TextView>findViewById(R.id.label).setText(label);
                TextView det = v.findViewById(R.id.detail);
                String dStr = detail(item);
                det.setText(dStr);
                if (dStr.isEmpty()) det.setVisibility(View.GONE);
                TextView mark = p.badge(tool ? "도구 예약" : "개인 일정", tool);
                LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
                blp.setMarginStart(theme.dp(8));
                v.addView(mark, v.getChildCount() - 1, blp);
                v.setOnClickListener(view -> details(item));
                agendaCard.addView(v);
                theme.paint(v);
            }
        if (empty) {
            TextView none = new TextView(a);
            none.setTag("muted");
            none.setText("표시할 일정이 없습니다.");
            none.setPadding(0, theme.dp(6), 0, theme.dp(4));
            agendaCard.addView(none);
            theme.paint(none);
        }
    }

    String detail(JSONObject item) {
        ArrayList<String> parts = new ArrayList<>();
        JSONObject event = child(item, "event");
        if (str(item, "kind").equals("tool")) {
            parts.add(
                    switch (str(item, "status")) {
                        case "active" -> "예정";
                        case "paused" -> "일시정지";
                        case "completed" -> "완료";
                        case "failed" -> "실패";
                        case "running" -> "실행 중";
                        case "expired" -> "만료";
                        case "cancelled" -> "취소";
                        case "unknown" -> "결과 미확인";
                        case "waiting", "ready", "queued" -> "대기 중";
                        default -> str(item, "status");
                    });
            parts.add(str(item, "repeat_label"));
            if (item.optInt("count") > 1)
                parts.add(str(item, "interval") + "분 간격 " + str(item, "count") + "회");
            if (str(item, "delivery").equals("failed")) parts.add("전달 실패");
            parts.add(str(item, "detail"));
        } else {
            parts.add(str(event, "location"));
            if (!str(event, "repeat").equals("once")) parts.add("반복");
            if (!event.isNull("reminder")) parts.add(str(event, "reminder") + "분 전 알림");
            parts.add(str(event, "notes"));
        }
        parts.removeAll(Collections.singleton(""));
        return String.join(" · ", parts);
    }

    void details(JSONObject item) {
        Page q = new Page(a, str(item, "title"));
        q.text(
                str(item, "start").replace('T', ' ')
                        + (item.has("end") ? " ~ " + str(item, "end").replace('T', ' ') : ""));
        q.text(detail(item));
        if (item.has("event")) {
            if (str(child(item, "event"), "repeat").equals("once"))
                q.row(
                        "수정 또는 삭제",
                        () -> {
                            q.close();
                            edit(item, "all");
                        });
            else {
                String[] keys = {"one", "future", "all"}, labels = {"이번 일정만", "이번 일정과 이후", "전체 일정"};
                for (int i = 0; i < 3; i++) {
                    String key = keys[i];
                    q.row(
                            labels[i],
                            () -> {
                                q.close();
                                edit(item, key);
                            });
                }
            }
        } else if (!item.optBoolean("history")) {
            q.row(
                    "예약 수정",
                    () ->
                            a.run(
                                    () -> api.get(A + "/overview"),
                                    result -> {
                                        if (!q.open()) return;
                                        for (JSONObject entry : rows(result, "data"))
                                            if (str(entry, "schedule_id")
                                                    .equals(str(item, "schedule_id"))) {
                                                q.close();
                                                new Automation(c)
                                                        .edit(
                                                                session(entry),
                                                                entry,
                                                                null,
                                                                null,
                                                                this::refresh);
                                                return;
                                            }
                                        a.notice("예약이 변경됐습니다.");
                                        refresh();
                                    }));
            for (String verb : new String[] {Automation.toggle(item), "delete"}) {
                q.row(Automation.actionLabel(verb),
                        () -> new Automation(c).confirmAction(item, verb, () -> {
                            q.close();
                            refresh();
                        }));
            }
        }
        if (!session(item).isEmpty())
            q.row(
                    "원본 대화 열기",
                    () -> {
                        q.close();
                        p.close();
                        c.open(session(item));
                    });
    }

    void picker(EditText field, Switch whole) {
        field.setShowSoftInputOnFocus(false);
        field.setOnClickListener(
                view -> {
                    String value = field.getText().toString();
                    LocalDate initial = day;
                    LocalTime clock = LocalTime.of(9, 0);
                    try {
                        initial = LocalDate.parse(value.substring(0, 10));
                        if (value.length() >= 16) clock = LocalTime.parse(value.substring(11, 16));
                    } catch (RuntimeException ignored) {
                    }
                    LocalTime time = clock;
                    new android.app.DatePickerDialog(
                                    a,
                                    (picker, y, m, d) -> {
                                        LocalDate date = LocalDate.of(y, m + 1, d);
                                        if (whole == null || whole.isChecked())
                                            field.setText(date.toString());
                                        else
                                            new android.app.TimePickerDialog(
                                                            a,
                                                            (v, h, min) ->
                                                                    field.setText(
                                                                            LocalDateTime.of(
                                                                                            date,
                                                                                            LocalTime
                                                                                                    .of(
                                                                                                            h,
                                                                                                            min))
                                                                                    .toString()),
                                                            time.getHour(),
                                                            time.getMinute(),
                                                            true)
                                                    .show();
                                    },
                                    initial.getYear(),
                                    initial.getMonthValue() - 1,
                                    initial.getDayOfMonth())
                            .show();
                });
    }

    void edit(JSONObject item, String scope) {
        JSONObject event = child(item, "event");
        Page q = new Page(a, item == null ? "개인 일정 추가" : "개인 일정 수정");
        EditText title = q.input("제목", str(event, "title"), 150);
        JSONObject base = scope.equals("all") ? event : item;
        String from = str(base, "start", day + "T09:00").substring(0, 16);
        String to = str(base, "end", day + "T10:00").substring(0, 16);
        boolean all = event.optBoolean("all_day");
        Switch whole = q.toggle("종일", all, null);
        EditText start = q.input("시작 (한국 시간)", all ? from.substring(0, 10) : from, 16);
        EditText end =
                q.input(
                        "종료 (한국 시간)",
                        all ? LocalDate.parse(to.substring(0, 10)).minusDays(1).toString() : to,
                        16);
        picker(start, whole);
        picker(end, whole);
        whole.setOnCheckedChangeListener(
                (b, on) -> {
                    for (EditText field : new EditText[] {start, end}) {
                        String value = field.getText().toString();
                        String d = value.length() >= 10 ? value.substring(0, 10) : day.toString();
                        field.setText(on ? d : d + (field == start ? "T09:00" : "T10:00"));
                    }
                });
        List<String> keys =
                Arrays.asList("once", "daily", "weekdays", "weekly", "monthly", "yearly");
        String[] repeat = {scope.equals("one") ? "once" : str(event, "repeat", "once")};
        if (!scope.equals("one"))
            q.select(
                    "반복",
                    Arrays.asList("반복 안 함", "매일", "평일", "매주", "매월", "매년"),
                    keys.indexOf(repeat[0]),
                    i -> repeat[0] = keys.get(i));
        EditText until =
                scope.equals("one")
                        ? null
                        : q.input("반복 종료일 (선택, YYYY-MM-DD)", str(event, "until"), 10);
        if (until != null) {
            picker(until, null);
            q.action(q.body, "반복 종료일 지우기", () -> until.setText(""));
        }
        EditText lead = q.input("Instant 알림 (분 전, 빈칸은 없음)", str(event, "reminder"), 5);
        lead.setInputType(InputType.TYPE_CLASS_NUMBER);
        EditText location = q.input("장소", str(event, "location"), 300),
                notes = q.input("메모", str(event, "notes"), 4000);
        JSONObject change =
                item == null
                        ? null
                        : obj(
                                "event_id",
                                str(item, "event_id"),
                                "revision",
                                item.optInt("revision"),
                                "occurrence",
                                str(item, "occurrence"),
                                "scope",
                                scope);
        if (item != null)
            q.action(
                    "삭제",
                    () ->
                            Page.confirm(
                                    a,
                                    "선택한 범위의 일정을 삭제할까요?",
                                    "삭제",
                                    () -> save(q, obj("action", "delete", "change", change))));
        q.action("취소", q::close);
        q.action(
                "저장",
                () -> {
                    try {
                        String s = start.getText().toString(),
                                e = end.getText().toString(),
                                u = until == null ? "" : until.getText().toString();
                        if (whole.isChecked()) {
                            s = LocalDate.parse(s) + "T00:00";
                            e = LocalDate.parse(e).plusDays(1) + "T00:00";
                        }
                        if (title.getText().toString().trim().isEmpty()
                                || !LocalDateTime.parse(e).isAfter(LocalDateTime.parse(s)))
                            throw new IllegalArgumentException();
                        JSONObject spec =
                                obj(
                                        "title",
                                        title.getText().toString(),
                                        "start",
                                        s,
                                        "end",
                                        e,
                                        "all_day",
                                        whole.isChecked(),
                                        "repeat",
                                        repeat[0],
                                        "until",
                                        u.isEmpty() || repeat[0].equals("once")
                                                ? null
                                                : LocalDate.parse(u).toString(),
                                        "reminder",
                                        lead.length() == 0
                                                ? null
                                                : Integer.parseInt(lead.getText().toString()),
                                        "location",
                                        location.getText().toString(),
                                        "notes",
                                        notes.getText().toString());
                        save(
                                q,
                                obj(
                                        "action",
                                        item == null ? "create" : "update",
                                        "event",
                                        spec,
                                        "change",
                                        change,
                                        "session_id",
                                        c.sid().isEmpty() ? null : c.sid()));
                    } catch (RuntimeException ex) {
                        a.notice("제목과 날짜, 종료 시간을 확인하세요.");
                    }
                });
    }

    void save(Page q, JSONObject body) {
        q.save(
                () -> api.post(URL, body),
                r -> {
                    if (r.optBoolean("overlap")) {
                        Page.confirm(
                                a,
                                str(r, "error"),
                                "저장",
                                () -> {
                                    set(body, "allow_overlap", true);
                                    save(q, body);
                                });
                    } else if (r.has("error")) a.notice(str(r, "error"));
                    else if (r.has("deleted") || r.has("event_id")) {
                        q.close();
                        if (str(body, "action").equals("create"))
                            select(LocalDate.parse(str(r, "start").substring(0, 10)));
                        refresh();
                    } else a.notice("저장 여부를 확인하려면 다시 조회하세요.");
                });
    }
}
