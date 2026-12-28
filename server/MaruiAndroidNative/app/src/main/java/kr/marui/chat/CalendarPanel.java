package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextUtils;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.util.*;

final class CalendarPanel {
    static final String URL = A + "/calendar";
    static final ZoneId KST = ZoneId.of("Asia/Seoul");
    private static final String[] DOW_KO = {"일", "월", "화", "수", "목", "금", "토"};
    final Page p;
    final Chat c;
    final MainActivity a;
    final Appearance theme;
    final Gateway api;
    LocalDate day = LocalDate.now(KST);
    JSONObject data;
    int version;
    boolean filtering, failed;
    String dayFilter = "all";
    final Set<String> expandedTools = new HashSet<>();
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

    int dayColor(DayOfWeek weekday, int weekdayColor) {
        return switch (weekday) {
            case SATURDAY -> theme.dark ? 0xff8abfff : 0xff1855a4;
            case SUNDAY -> theme.dark ? 0xffffa1a8 : 0xffb42332;
            default -> weekdayColor;
        };
    }

    ImageButton icon(LinearLayout row, int drawable, String title, Runnable action) {
        ImageButton button = new ImageButton(a);
        button.setImageResource(drawable);
        button.setContentDescription(title);
        button.setTooltipText(title);
        button.setBackgroundResource(android.R.drawable.list_selector_background);
        button.setColorFilter(theme.text);
        button.setOnClickListener(v -> action.run());
        row.addView(button, new LinearLayout.LayoutParams(theme.dp(40), theme.dp(40)));
        return button;
    }

    private void openAddMenu() {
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
                    new Automation(c).edit("", null, null, day + "T09:00", this::refresh);
                });
    }

    private void openFilterDialog() {
        Page dlg = new Page(a, "표시 항목", Page.Size.COMPACT);
        LinearLayout card = dlg.cardList();
        addFilterCheckbox(card, "개인 일정", "personal", theme.primary);
        dlg.divider(card);
        addFilterCheckbox(card, "도구 예약", "tools", theme.secondary);
        dlg.action("닫기", dlg::close);
    }

    private void addFilterCheckbox(LinearLayout card, String title, String field, int dotColor) {
        boolean checked = data == null || data.optBoolean(field);
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(theme.dp(16), theme.dp(10), theme.dp(16), theme.dp(10));
        row.setMinimumHeight(theme.dp(48));

        View dot = new View(a);
        dot.setBackground(theme.shape(dotColor, 99, false));
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(theme.dp(9), theme.dp(9));
        dlp.setMarginEnd(theme.dp(10));
        row.addView(dot, dlp);

        TextView label = new TextView(a);
        label.setText(title);
        label.setTextColor(theme.textMain);
        label.setTypeface(theme.face, Typeface.NORMAL);
        label.setTextSize(theme.font);
        row.addView(label, new LinearLayout.LayoutParams(0, -2, 1));

        CheckBox box = new CheckBox(a);
        box.setContentDescription(title);
        box.setChecked(checked);
        box.setEnabled(data != null && !filtering);
        box.setButtonTintList(ColorStateList.valueOf(dotColor));
        box.setOnCheckedChangeListener((button, on) -> updateFilter(field, on, box));
        row.addView(box, new LinearLayout.LayoutParams(-2, -2));

        row.setClickable(true);
        row.setFocusable(true);
        row.setOnClickListener(
                v -> {
                    if (box.isEnabled()) box.performClick();
                });
        card.addView(row, new LinearLayout.LayoutParams(-1, -2));
    }

    private void updateFilter(String field, boolean on, CheckBox box) {
        if (filtering || data == null) return;
        ++version;
        filtering = true;
        box.setEnabled(false);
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
                    box.setEnabled(true);
                    if (!p.open()) return;
                    if (data != null && r.optBoolean("saved")) set(data, field, on);
                    draw();
                    refresh();
                },
                e -> {
                    filtering = false;
                    box.setEnabled(true);
                    if (p.open()) {
                        a.notice(a.error(e));
                        draw();
                        refresh();
                    }
                });
    }

    boolean matches(JSONObject item, LocalDate d) {
        String start = str(item, "start");
        if (str(item, "kind").equals("tool"))
            return data.optBoolean("tools") && start.startsWith(d.toString());
        return data.optBoolean("personal")
                && start.compareTo(d + "T23:59") <= 0
                && str(item, "end").compareTo(d + "T00:00") > 0;
    }

    private boolean matchesDayTab(JSONObject item) {
        if ("all".equals(dayFilter)) return true;
        boolean tool = str(item, "kind").equals("tool");
        return "tool".equals(dayFilter) == tool;
    }

    void draw() {
        if (!p.open()) return;
        p.body.removeAllViews();
        p.body.setBackgroundColor(theme.bgBase);
        p.body.setPadding(theme.dp(16), theme.dp(6), theme.dp(16), theme.dp(16));

        LinearLayout top = line(p.body);
        top.setPadding(0, 0, 0, theme.dp(6));
        TextView title = cell(top, "캘린더", null);
        title.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        title.setMinHeight(theme.dp(36));
        title.setTypeface(theme.face, Typeface.BOLD);
        title.setTextSize(theme.font * 1.08f);
        icon(top, R.drawable.ic_filter, "표시 항목", this::openFilterDialog);
        icon(top, R.drawable.ic_add, "추가", this::openAddMenu);
        icon(top, R.drawable.ic_close, "캘린더 닫기", p::close);

        LinearLayout calCard = p.card();
        calCard.setPadding(theme.dp(14), theme.dp(12), theme.dp(14), theme.dp(12));
        LinearLayout nav = line(calCard);
        nav.setPadding(0, 0, 0, theme.dp(8));
        icon(nav, R.drawable.ic_back, "이전 달", () -> select(day.withDayOfMonth(1).minusMonths(1)));
        TextView monthLabel = cell(nav, day.getYear() + "년 " + day.getMonthValue() + "월", null);
        monthLabel.setTypeface(theme.face, Typeface.BOLD);
        icon(nav, R.drawable.ic_back, "다음 달", () -> select(day.withDayOfMonth(1).plusMonths(1)));
        nav.getChildAt(2).setRotation(180);
        Button todayBtn = p.action(nav, "오늘", () -> select(LocalDate.now(KST)));
        todayBtn.setTag("pill");
        theme.paint(todayBtn);

        LinearLayout week = line(calCard);
        for (int column = 0; column < DOW_KO.length; column++) {
            TextView wd = cell(week, DOW_KO[column], null);
            wd.setTextColor(dayColor(DayOfWeek.SUNDAY.plus(column), theme.textMuted));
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
            DayOfWeek weekday = d.getDayOfWeek();
            boolean selected = day.equals(d);
            boolean selectedWeekday =
                    selected && weekday != DayOfWeek.SATURDAY && weekday != DayOfWeek.SUNDAY;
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
                                selectedWeekday ? theme.primaryContrast : theme.primary),
                        start,
                        cellText.length(),
                        android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            if (tool) {
                int start = cellText.length();
                cellText.append("•");
                cellText.setSpan(
                        new android.text.style.ForegroundColorSpan(
                                selectedWeekday ? theme.primaryContrast : theme.secondary),
                        start,
                        cellText.length(),
                        android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            TextView v = cell(week, "", () -> select(d));
            v.setText(cellText);
            v.setContentDescription(d + (event ? " 개인 일정" : "") + (tool ? " 도구 예약" : ""));
            v.setSelected(selected);
            v.setTextColor(dayColor(weekday, selectedWeekday ? theme.primaryContrast : theme.text));
            if (selected) {
                v.setBackground(
                        selectedWeekday
                                ? theme.shape(theme.primary, 12, false)
                                : theme.strokeShape(theme.primarySoft, 12, theme.primary));
                v.setTypeface(theme.face, Typeface.BOLD);
            } else if (d.equals(LocalDate.now(KST))) {
                v.setBackground(theme.shape(theme.primarySoft, 12, true));
            }
        }

        drawAgendaSection(items);
    }

    private void drawAgendaSection(List<JSONObject> items) {
        LinearLayout headerRow = line(p.body);
        headerRow.setPadding(theme.dp(2), theme.dp(4), theme.dp(2), theme.dp(8));
        TextView agendaTitle = new TextView(a);
        agendaTitle.setTag("heading");
        agendaTitle.setText(
                day.getMonthValue()
                        + "월 "
                        + day.getDayOfMonth()
                        + "일 · "
                        + DOW_KO[day.getDayOfWeek().getValue() % 7]
                        + "요일");
        headerRow.addView(agendaTitle, new LinearLayout.LayoutParams(0, -2, 1));
        theme.paint(agendaTitle);

        Button quickAdd = p.action(headerRow, "+ 일정 추가", this::openAddMenu);
        quickAdd.setTag("action");
        quickAdd.setPadding(theme.dp(8), theme.dp(4), theme.dp(4), theme.dp(4));
        quickAdd.setMinHeight(theme.dp(34));
        theme.paint(quickAdd);
        quickAdd.setTypeface(theme.face, Typeface.BOLD);
        quickAdd.setTextSize(Math.max(12f, theme.font * .82f));

        List<String> tabKeys = Arrays.asList("all", "personal", "tool");
        List<String> tabLabels = Arrays.asList("전체", "개인 일정", "도구 예약");
        int selectedTab = Math.max(0, tabKeys.indexOf(dayFilter));
        p.pillRow(
                p.body,
                tabLabels,
                selectedTab,
                idx -> {
                    dayFilter = tabKeys.get(idx);
                    draw();
                });

        if (data == null) {
            LinearLayout loadCard = p.card();
            TextView loading = new TextView(a);
            loading.setTag("muted");
            loading.setText("불러오는 중…");
            loadCard.addView(loading);
            theme.paint(loading);
            return;
        }

        List<JSONObject> visible = new ArrayList<>();
        for (JSONObject item : items) {
            if (matches(item, day) && matchesDayTab(item)) visible.add(item);
        }

        if (visible.isEmpty()) {
            LinearLayout emptyCard = p.card();
            emptyCard.setGravity(Gravity.CENTER_HORIZONTAL);
            emptyCard.setPadding(theme.dp(16), theme.dp(24), theme.dp(16), theme.dp(24));

            FrameLayout iconCircle = new FrameLayout(a);
            iconCircle.setBackground(theme.pill(theme.bgSubtle, 0));
            ImageView calIcon = new ImageView(a);
            calIcon.setImageResource(R.drawable.ic_calendar);
            calIcon.setColorFilter(theme.textMuted);
            FrameLayout.LayoutParams ilp =
                    new FrameLayout.LayoutParams(theme.dp(20), theme.dp(20), Gravity.CENTER);
            iconCircle.addView(calIcon, ilp);
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(theme.dp(44), theme.dp(44));
            clp.bottomMargin = theme.dp(10);
            emptyCard.addView(iconCircle, clp);

            TextView none = new TextView(a);
            none.setTag("muted");
            none.setText("표시할 일정이 없습니다.");
            none.setGravity(Gravity.CENTER);
            emptyCard.addView(none);
            theme.paint(none);

            Button addBtn = p.action(emptyCard, "+ 새 일정 추가", this::openAddMenu);
            addBtn.setTag("badge-pri");
            addBtn.setPadding(theme.dp(14), theme.dp(8), theme.dp(14), theme.dp(8));
            LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-2, -2);
            alp.topMargin = theme.dp(12);
            addBtn.setLayoutParams(alp);
            theme.paint(addBtn);
            return;
        }

        for (JSONObject item : visible) {
            if (str(item, "kind").equals("tool")) addToolCard(item);
            else addPersonalCard(item);
        }
    }

    private Button actionPill(LinearLayout parent, String label, String style, Runnable onClick) {
        Button b = new Button(a);
        b.setAllCaps(false);
        b.setText(label);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinHeight(theme.dp(30));
        b.setMinimumHeight(theme.dp(30));
        b.setPadding(theme.dp(11), theme.dp(4), theme.dp(11), theme.dp(4));
        b.setStateListAnimator(null);
        b.setOnClickListener(v -> onClick.run());
        if ("danger".equals(style)) {
            b.setBackground(theme.pill(theme.dangerSoft, 0));
            b.setTextColor(theme.danger);
        } else if ("primary".equals(style)) {
            b.setBackground(theme.pill(theme.primarySoft, 0));
            b.setTextColor(theme.approvalEmphasis);
        } else {
            b.setBackground(theme.pill(theme.bgBase, theme.border));
            b.setTextColor(theme.textMain);
        }
        b.setTypeface(theme.face, Typeface.BOLD);
        b.setTextSize(Math.max(11.5f, theme.font * .75f));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        if (parent.getChildCount() > 0) lp.setMarginStart(theme.dp(6));
        parent.addView(b, lp);
        return b;
    }

    private void addPersonalCard(JSONObject item) {
        JSONObject event = child(item, "event");
        LinearLayout card = new LinearLayout(a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(theme.accentLeftCard(theme.bgSurface, theme.primary, 16));
        card.setPadding(theme.dp(18), theme.dp(12), theme.dp(14), theme.dp(12));
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
        clp.bottomMargin = theme.dp(10);
        p.body.addView(card, clp);

        LinearLayout topRow = new LinearLayout(a);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(topRow, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout textCol = new LinearLayout(a);
        textCol.setOrientation(LinearLayout.VERTICAL);
        topRow.addView(textCol, new LinearLayout.LayoutParams(0, -2, 1));

        TextView titleView = new TextView(a);
        titleView.setText(str(item, "title"));
        titleView.setTextColor(theme.textMain);
        titleView.setTypeface(theme.face, Typeface.BOLD);
        titleView.setTextSize(theme.font * .96f);
        titleView.setMaxLines(2);
        titleView.setEllipsize(TextUtils.TruncateAt.END);
        textCol.addView(titleView);

        String timeText = formatDisplayTime(item, event);
        String extra = detail(item);
        TextView subView = new TextView(a);
        subView.setText(extra.isEmpty() ? timeText : timeText + " · " + extra);
        subView.setTextColor(theme.textMuted);
        subView.setTypeface(theme.face, Typeface.NORMAL);
        subView.setTextSize(Math.max(12f, theme.font * .78f));
        subView.setPadding(0, theme.dp(3), 0, 0);
        textCol.addView(subView);

        TextView badge = p.badge("개인", false);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
        blp.setMarginStart(theme.dp(8));
        topRow.addView(badge, blp);

        LinearLayout actions = new LinearLayout(a);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-1, -2);
        alp.topMargin = theme.dp(10);
        card.addView(actions, alp);

        actionPill(actions, "수정", "neutral", () -> openPersonalEdit(item));
        actionPill(actions, "삭제", "danger", () -> confirmDeletePersonal(item));
        if (!session(item).isEmpty()) {
            actionPill(
                    actions,
                    "원본 대화",
                    "primary",
                    () -> {
                        p.close();
                        c.open(session(item));
                    });
        }
        card.setClickable(true);
        card.setFocusable(true);
        card.setOnClickListener(v -> openPersonalEdit(item));
    }

    private void addToolCard(JSONObject item) {
        String status = str(item, "status");
        boolean paused = "paused".equals(status);
        boolean failedStatus = "failed".equals(status);
        boolean isHistory = item.optBoolean("history");
        String expandKey = str(item, "schedule_id") + "@" + str(item, "start");
        boolean expanded = expandedTools.contains(expandKey);

        LinearLayout card = new LinearLayout(a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(
                theme.accentLeftCard(
                        theme.bgSurface,
                        paused ? theme.textMuted : failedStatus ? theme.danger : theme.secondary,
                        16));
        card.setPadding(theme.dp(18), theme.dp(12), theme.dp(14), theme.dp(12));
        if (paused) card.setAlpha(0.88f);
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
        clp.bottomMargin = theme.dp(10);
        p.body.addView(card, clp);

        // Row 1: Clock icon + Title + Status badge
        LinearLayout row1 = new LinearLayout(a);
        row1.setOrientation(LinearLayout.HORIZONTAL);
        row1.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(row1, new LinearLayout.LayoutParams(-1, -2));

        ImageView clock = new ImageView(a);
        clock.setImageResource(R.drawable.ic_clock);
        clock.setColorFilter(paused ? theme.textMuted : theme.secondary);
        LinearLayout.LayoutParams clkLp = new LinearLayout.LayoutParams(theme.dp(15), theme.dp(15));
        clkLp.setMarginEnd(theme.dp(6));
        row1.addView(clock, clkLp);

        TextView titleView = new TextView(a);
        titleView.setText(str(item, "title"));
        titleView.setTextColor(theme.textMain);
        titleView.setTypeface(theme.face, Typeface.BOLD);
        titleView.setTextSize(theme.font * .96f);
        titleView.setMaxLines(1);
        titleView.setEllipsize(TextUtils.TruncateAt.END);
        row1.addView(titleView, new LinearLayout.LayoutParams(0, -2, 1));

        String badgeText = toolStatusLabel(status);
        TextView badge;
        if (failedStatus) {
            badge = p.dangerBadge(badgeText);
        } else if (paused) {
            badge = new TextView(a);
            badge.setText(badgeText);
            badge.setBackground(theme.pill(theme.bgSubtle, 0));
            badge.setTextColor(theme.textMuted);
            badge.setTypeface(theme.face, Typeface.BOLD);
            badge.setTextSize(Math.max(11f, theme.font * .72f));
            badge.setPadding(theme.dp(9), theme.dp(3), theme.dp(9), theme.dp(3));
        } else {
            badge = p.badge(badgeText, true);
        }
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
        blp.setMarginStart(theme.dp(8));
        row1.addView(badge, blp);

        // Row 2: Time & summary (tap to expand)
        LinearLayout row2 = new LinearLayout(a);
        row2.setOrientation(LinearLayout.HORIZONTAL);
        row2.setGravity(Gravity.CENTER_VERTICAL);
        row2.setPadding(0, theme.dp(6), 0, theme.dp(2));
        card.addView(row2, new LinearLayout.LayoutParams(-1, -2));

        String timeText = formatDisplayTime(item, null);
        String summaryText = toolSummary(item);
        TextView meta = new TextView(a);
        meta.setText(summaryText.isEmpty() ? timeText : timeText + " · " + summaryText);
        meta.setTextColor(theme.textMuted);
        meta.setTypeface(theme.face, Typeface.NORMAL);
        meta.setTextSize(Math.max(12f, theme.font * .78f));
        meta.setMaxLines(1);
        meta.setEllipsize(TextUtils.TruncateAt.END);
        row2.addView(meta, new LinearLayout.LayoutParams(0, -2, 1));

        ImageView arrow = new ImageView(a);
        arrow.setImageResource(R.drawable.ic_dropdown);
        arrow.setColorFilter(theme.textMuted);
        arrow.setRotation(expanded ? 180f : 0f);
        LinearLayout.LayoutParams arrLp = new LinearLayout.LayoutParams(theme.dp(16), theme.dp(16));
        arrLp.setMarginStart(theme.dp(6));
        row2.addView(arrow, arrLp);

        row2.setClickable(true);
        row2.setFocusable(true);
        row2.setOnClickListener(
                v -> {
                    if (expanded) expandedTools.remove(expandKey);
                    else expandedTools.add(expandKey);
                    draw();
                });

        if (expanded) {
            LinearLayout infoBox = new LinearLayout(a);
            infoBox.setOrientation(LinearLayout.VERTICAL);
            infoBox.setBackground(theme.shape(theme.bgBase, 10, true));
            infoBox.setPadding(theme.dp(10), theme.dp(8), theme.dp(10), theme.dp(8));
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(-1, -2);
            ilp.topMargin = theme.dp(6);
            card.addView(infoBox, ilp);

            String sid = str(item, "schedule_id");
            String detailText = detail(item);
            TextView info = new TextView(a);
            info.setText(
                    (sid.isEmpty() ? "" : "ID · " + sid + (detailText.isEmpty() ? "" : "\n"))
                            + (detailText.isEmpty()
                                    ? str(item, "start").replace('T', ' ')
                                    : detailText));
            info.setTextColor(theme.textMuted);
            info.setTypeface(theme.face, Typeface.NORMAL);
            info.setTextSize(Math.max(11.5f, theme.font * .74f));
            infoBox.addView(info);
        }

        // Row 3: Action pills + Run Now button
        if (!isHistory) {
            LinearLayout row3 = new LinearLayout(a);
            row3.setOrientation(LinearLayout.HORIZONTAL);
            row3.setGravity(Gravity.CENTER_VERTICAL);
            LinearLayout.LayoutParams r3lp = new LinearLayout.LayoutParams(-1, -2);
            r3lp.topMargin = theme.dp(10);
            card.addView(row3, r3lp);

            LinearLayout leftPills = new LinearLayout(a);
            leftPills.setOrientation(LinearLayout.HORIZONTAL);
            leftPills.setGravity(Gravity.CENTER_VERTICAL);
            row3.addView(leftPills, new LinearLayout.LayoutParams(0, -2, 1));

            String toggleVerb = Automation.toggle(item);
            actionPill(
                    leftPills,
                    paused ? "▶ 재개" : "⏸ 일시정지",
                    paused ? "primary" : "neutral",
                    () -> new Automation(c).confirmAction(item, toggleVerb, this::refresh));
            actionPill(leftPills, "수정", "neutral", () -> openToolEdit(item));
            actionPill(
                    leftPills,
                    "삭제",
                    "danger",
                    () -> new Automation(c).confirmAction(item, "delete", this::refresh));

            ImageButton runBtn = new ImageButton(a);
            runBtn.setImageResource(R.drawable.ic_schedule_run);
            runBtn.setContentDescription("지금 실행");
            runBtn.setTooltipText("지금 실행");
            runBtn.setBackground(theme.pill(theme.primarySoft, 0));
            runBtn.setColorFilter(theme.approvalEmphasis);
            runBtn.setPadding(theme.dp(7), theme.dp(7), theme.dp(7), theme.dp(7));
            runBtn.setScaleType(ImageView.ScaleType.FIT_CENTER);
            runBtn.setOnClickListener(
                    v -> new Automation(c).confirmAction(item, "run", this::refresh));
            row3.addView(runBtn, new LinearLayout.LayoutParams(theme.dp(32), theme.dp(32)));
        } else if (!session(item).isEmpty()) {
            LinearLayout row3 = new LinearLayout(a);
            row3.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams r3lp = new LinearLayout.LayoutParams(-1, -2);
            r3lp.topMargin = theme.dp(8);
            card.addView(row3, r3lp);
            actionPill(
                    row3,
                    "원본 대화",
                    "primary",
                    () -> {
                        p.close();
                        c.open(session(item));
                    });
        }
    }

    private String formatDisplayTime(JSONObject item, JSONObject event) {
        if (event != null && event.optBoolean("all_day")) return "종일";
        String start = str(item, "start");
        if (!start.startsWith(day.toString()) || start.length() < 16) return "계속";
        String hhmm = start.substring(11, 16);
        try {
            LocalTime t = LocalTime.parse(hhmm);
            int h = t.getHour();
            String ampm = h < 12 ? "오전" : "오후";
            int h12 = h % 12 == 0 ? 12 : h % 12;
            return String.format(Locale.KOREA, "%s %d:%02d", ampm, h12, t.getMinute());
        } catch (RuntimeException ignored) {
            return hhmm;
        }
    }

    private String toolStatusLabel(String status) {
        return switch (status) {
            case "active" -> "예약 완료";
            case "paused" -> "일시정지됨";
            case "completed" -> "완료";
            case "failed" -> "실패";
            case "running" -> "실행 중";
            case "expired" -> "만료";
            case "cancelled" -> "취소";
            case "unknown" -> "결과 미확인";
            case "waiting", "ready", "queued" -> "대기 중";
            default -> status.isEmpty() ? "예정" : status;
        };
    }

    private String toolSummary(JSONObject item) {
        ArrayList<String> parts = new ArrayList<>();
        if (!str(item, "detail").isEmpty()) parts.add(str(item, "detail"));
        if (!str(item, "repeat_label").isEmpty()) parts.add(str(item, "repeat_label"));
        else parts.add("1회 실행");
        if (item.optInt("count") > 1)
            parts.add(str(item, "interval") + "분 간격 " + str(item, "count") + "회");
        if (str(item, "delivery").equals("failed")) parts.add("전달 실패");
        return String.join(" · ", parts);
    }

    private void openPersonalEdit(JSONObject item) {
        if (str(child(item, "event"), "repeat").equals("once")) {
            edit(item, "all");
            return;
        }
        Page scopeDlg = new Page(a, "수정 범위 선택", Page.Size.COMPACT);
        LinearLayout card = scopeDlg.cardList();
        String[] keys = {"one", "future", "all"};
        String[] labels = {"이번 일정만", "이번 일정과 이후", "전체 일정"};
        for (int i = 0; i < 3; i++) {
            String key = keys[i];
            scopeDlg.cardRow(
                    card,
                    labels[i],
                    () -> {
                        scopeDlg.close();
                        edit(item, key);
                    });
        }
    }

    private void confirmDeletePersonal(JSONObject item) {
        if (str(child(item, "event"), "repeat").equals("once")) {
            JSONObject change =
                    obj(
                            "event_id",
                            str(item, "event_id"),
                            "revision",
                            item.optInt("revision"),
                            "occurrence",
                            str(item, "occurrence"),
                            "scope",
                            "all");
            Page.confirm(
                    a,
                    "이 일정을 삭제할까요?",
                    "삭제",
                    () -> deleteDirectly(obj("action", "delete", "change", change)));
            return;
        }
        Page scopeDlg = new Page(a, "삭제 범위 선택", Page.Size.COMPACT);
        LinearLayout card = scopeDlg.cardList();
        String[] keys = {"one", "future", "all"};
        String[] labels = {"이번 일정만", "이번 일정과 이후", "전체 일정"};
        for (int i = 0; i < 3; i++) {
            String key = keys[i];
            scopeDlg.cardRow(
                    card,
                    labels[i],
                    () -> {
                        scopeDlg.close();
                        JSONObject change =
                                obj(
                                        "event_id",
                                        str(item, "event_id"),
                                        "revision",
                                        item.optInt("revision"),
                                        "occurrence",
                                        str(item, "occurrence"),
                                        "scope",
                                        key);
                        Page.confirm(
                                a,
                                "선택한 범위의 일정을 삭제할까요?",
                                "삭제",
                                () -> deleteDirectly(obj("action", "delete", "change", change)));
                    });
        }
    }

    private void deleteDirectly(JSONObject body) {
        a.run(
                () -> api.post(URL, body),
                r -> {
                    if (r.has("error")) a.notice(str(r, "error"));
                    else refresh();
                },
                e -> a.notice(a.error(e)));
    }

    private void openToolEdit(JSONObject item) {
        a.run(
                () -> api.get(A + "/overview"),
                result -> {
                    if (!p.open()) return;
                    for (JSONObject entry : rows(result, "data"))
                        if (str(entry, "schedule_id").equals(str(item, "schedule_id"))) {
                            new Automation(c)
                                    .edit(session(entry), entry, null, null, this::refresh);
                            return;
                        }
                    a.notice("예약이 변경됐습니다.");
                    refresh();
                });
    }

    String detail(JSONObject item) {
        ArrayList<String> parts = new ArrayList<>();
        JSONObject event = child(item, "event");
        if (str(item, "kind").equals("tool")) {
            parts.add(toolStatusLabel(str(item, "status")));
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

    private static String formatDateDisplay(String iso, boolean allDay) {
        if (iso == null || iso.length() < 10) return "";
        try {
            LocalDate d = LocalDate.parse(iso.substring(0, 10));
            String dow = DOW_KO[d.getDayOfWeek().getValue() % 7];
            if (allDay || iso.length() < 16) return d + " (" + dow + "요일)";
            return d + " (" + dow + "요일) " + iso.substring(11, 16);
        } catch (RuntimeException ignored) {
            return iso;
        }
    }

    private static String parseDisplayToIso(String display, boolean allDay) {
        String s = display == null ? "" : display.trim();
        if (s.length() < 10) return "";
        String datePart = s.substring(0, 10);
        if (allDay) return datePart;
        int idx = s.lastIndexOf(' ');
        if (idx > 0 && idx + 5 <= s.length()) {
            String timePart = s.substring(idx + 1).trim();
            if (timePart.length() >= 5 && timePart.charAt(2) == ':') {
                return datePart + "T" + timePart.substring(0, 5);
            }
        }
        if (s.length() >= 16 && s.charAt(10) == 'T') return s.substring(0, 16);
        return datePart + "T09:00";
    }

    private TextView fieldLabel(Page q, String text, int iconRes) {
        TextView lbl = new TextView(a);
        lbl.setText(text);
        lbl.setTextColor(theme.textMain);
        lbl.setTypeface(theme.face, Typeface.BOLD);
        lbl.setTextSize(Math.max(13f, theme.font * .88f));
        lbl.setGravity(Gravity.CENTER_VERTICAL);
        if (iconRes != 0) {
            Drawable icon = a.getDrawable(iconRes);
            if (icon != null) {
                icon = icon.mutate();
                icon.setTint(theme.textMain);
                int sz = theme.dp(16);
                icon.setBounds(0, 0, sz, sz);
                lbl.setCompoundDrawablesRelative(icon, null, null, null);
                lbl.setCompoundDrawablePadding(theme.dp(6));
            }
        }
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = theme.dp(12);
        lp.bottomMargin = theme.dp(6);
        q.body.addView(lbl, lp);
        return lbl;
    }

    private EditText surfaceInput(Page q, String value, String hint, int max, int endIconRes) {
        EditText e = (EditText) a.getLayoutInflater().inflate(R.layout.item_input, q.body, false);
        e.setFilters(new InputFilter[] {new InputFilter.LengthFilter(max)});
        e.setText(value);
        e.setHint(hint);
        e.setSaveEnabled(false);
        e.setBackground(theme.shape(theme.bgSurface, 12, true));
        e.setPadding(theme.dp(14), theme.dp(12), theme.dp(14), theme.dp(12));
        e.setTextColor(theme.textMain);
        e.setHintTextColor(theme.textMuted);
        e.setTypeface(theme.face, Typeface.NORMAL);
        e.setTextSize(theme.font * .95f);
        if (endIconRes != 0) {
            Drawable icon = a.getDrawable(endIconRes);
            if (icon != null) {
                icon = icon.mutate();
                icon.setTint(theme.textMuted);
                int sz = theme.dp(18);
                icon.setBounds(0, 0, sz, sz);
                e.setCompoundDrawablesRelative(null, null, icon, null);
                e.setCompoundDrawablePadding(theme.dp(8));
            }
        }
        q.body.addView(e, new LinearLayout.LayoutParams(-1, -2));
        return e;
    }

    void picker(EditText field, Switch whole) {
        field.setShowSoftInputOnFocus(false);
        field.setFocusable(false);
        field.setCursorVisible(false);
        field.setOnClickListener(
                view -> {
                    boolean allDay = whole == null || whole.isChecked();
                    String iso = parseDisplayToIso(field.getText().toString(), allDay);
                    LocalDate initial = day;
                    LocalTime clock = LocalTime.of(9, 0);
                    try {
                        if (iso.length() >= 10) initial = LocalDate.parse(iso.substring(0, 10));
                        if (!allDay && iso.length() >= 16)
                            clock = LocalTime.parse(iso.substring(11, 16));
                    } catch (RuntimeException ignored) {
                    }
                    LocalTime time = clock;
                    new android.app.DatePickerDialog(
                                    a,
                                    (picker, y, m, d) -> {
                                        LocalDate date = LocalDate.of(y, m + 1, d);
                                        if (whole == null) {
                                            field.setText(date.toString());
                                        } else if (whole.isChecked()) {
                                            field.setText(formatDateDisplay(date.toString(), true));
                                        } else {
                                            new android.app.TimePickerDialog(
                                                            a,
                                                            (v, h, min) ->
                                                                    field.setText(
                                                                            formatDateDisplay(
                                                                                    LocalDateTime.of(
                                                                                                    date,
                                                                                                    LocalTime
                                                                                                            .of(
                                                                                                                    h,
                                                                                                                    min))
                                                                                            .toString(),
                                                                                    false)),
                                                            time.getHour(),
                                                            time.getMinute(),
                                                            true)
                                                    .show();
                                        }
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

        fieldLabel(q, "제목", R.drawable.ic_calendar);
        EditText title = surfaceInput(q, str(event, "title"), "일정 제목을 입력하세요", 150, 0);
        title.setContentDescription("제목");

        JSONObject base = scope.equals("all") ? event : item;
        String from = str(base, "start", day + "T09:00").substring(0, 16);
        String to = str(base, "end", day + "T10:00").substring(0, 16);
        boolean all = event.optBoolean("all_day");

        LinearLayout wholeRow = new LinearLayout(a);
        wholeRow.setOrientation(LinearLayout.HORIZONTAL);
        wholeRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(-1, -2);
        wlp.topMargin = theme.dp(12);
        q.body.addView(wholeRow, wlp);
        TextView wholeLabel = new TextView(a);
        wholeLabel.setText("종일");
        wholeLabel.setTextColor(theme.textMain);
        wholeLabel.setTypeface(theme.face, Typeface.BOLD);
        wholeLabel.setTextSize(Math.max(13f, theme.font * .88f));
        wholeRow.addView(wholeLabel, new LinearLayout.LayoutParams(0, -2, 1));
        Switch whole =
                (Switch) a.getLayoutInflater().inflate(R.layout.item_switch, wholeRow, false);
        whole.setText("");
        whole.setContentDescription("종일");
        whole.setChecked(all);
        wholeRow.addView(whole, new LinearLayout.LayoutParams(-2, -2));
        theme.paint(whole);

        fieldLabel(q, "시작 (한국 시간)", 0);
        EditText start =
                surfaceInput(
                        q,
                        formatDateDisplay(all ? from.substring(0, 10) : from, all),
                        "",
                        32,
                        R.drawable.ic_calendar);
        start.setContentDescription("시작 (한국 시간)");

        fieldLabel(q, "종료 (한국 시간)", 0);
        String endInitIso =
                all ? LocalDate.parse(to.substring(0, 10)).minusDays(1).toString() : to;
        EditText end =
                surfaceInput(
                        q,
                        formatDateDisplay(endInitIso, all),
                        "",
                        32,
                        R.drawable.ic_calendar);
        end.setContentDescription("종료 (한국 시간)");

        picker(start, whole);
        picker(end, whole);
        whole.setOnCheckedChangeListener(
                (b, on) -> {
                    for (EditText field : new EditText[] {start, end}) {
                        String iso = parseDisplayToIso(field.getText().toString(), !on);
                        String d = iso.length() >= 10 ? iso.substring(0, 10) : day.toString();
                        field.setText(
                                formatDateDisplay(
                                        on ? d : d + (field == start ? "T09:00" : "T10:00"), on));
                    }
                });

        List<String> keys =
                Arrays.asList("once", "daily", "weekdays", "weekly", "monthly", "yearly");
        String[] repeat = {scope.equals("one") ? "once" : str(event, "repeat", "once")};
        if (!scope.equals("one")) {
            fieldLabel(q, "반복", 0);
            Dropdown repBox = new Dropdown(a, null);
            repBox.setContentDescription("반복");
            repBox.setBackground(theme.shape(theme.bgSurface, 12, true));
            repBox.setPadding(theme.dp(14), theme.dp(12), theme.dp(14), theme.dp(12));
            q.body.addView(repBox, new LinearLayout.LayoutParams(-1, -2));
            repBox.bind(
                    q,
                    Arrays.asList("반복 안 함", "매일", "평일", "매주", "매월", "매년"),
                    Math.max(0, keys.indexOf(repeat[0])),
                    i -> repeat[0] = keys.get(i));
            repBox.decorate(theme);
            repBox.setBackground(theme.shape(theme.bgSurface, 12, true));
        }

        EditText until = null;
        if (!scope.equals("one")) {
            fieldLabel(q, "반복 종료일 (선택, YYYY-MM-DD)", 0);
            until = surfaceInput(q, str(event, "until"), "YYYY-MM-DD", 10, 0);
            until.setContentDescription("반복 종료일 (선택, YYYY-MM-DD)");
            picker(until, null);

            EditText finalUntil = until;
            Button clearUntil = new Button(a);
            clearUntil.setAllCaps(false);
            clearUntil.setText("반복 종료일 지우기");
            clearUntil.setBackground(null);
            clearUntil.setStateListAnimator(null);
            clearUntil.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            clearUntil.setPadding(theme.dp(2), theme.dp(8), theme.dp(8), theme.dp(8));
            clearUntil.setTextColor(theme.secondaryReadable);
            clearUntil.setTypeface(theme.face, Typeface.BOLD);
            clearUntil.setTextSize(Math.max(12.5f, theme.font * .82f));
            Drawable eraser = a.getDrawable(R.drawable.ic_eraser);
            if (eraser != null) {
                eraser = eraser.mutate();
                eraser.setTint(theme.secondaryReadable);
                int sz = theme.dp(16);
                eraser.setBounds(0, 0, sz, sz);
                clearUntil.setCompoundDrawablesRelative(eraser, null, null, null);
                clearUntil.setCompoundDrawablePadding(theme.dp(6));
            }
            clearUntil.setOnClickListener(v -> finalUntil.setText(""));
            q.body.addView(clearUntil, new LinearLayout.LayoutParams(-2, -2));
        }

        TextView tagChip = q.badge("• 개인 일정", false);
        LinearLayout.LayoutParams chipLp = new LinearLayout.LayoutParams(-2, -2);
        chipLp.topMargin = theme.dp(6);
        chipLp.bottomMargin = theme.dp(4);
        q.body.addView(tagChip, chipLp);

        fieldLabel(q, "Instant 알림 (분 전, 빈칸은 없음)", 0);
        EditText lead = surfaceInput(q, str(event, "reminder"), "예: 30", 5, 0);
        lead.setContentDescription("Instant 알림 (분 전, 빈칸은 없음)");
        lead.setInputType(InputType.TYPE_CLASS_NUMBER);

        fieldLabel(q, "장소", 0);
        EditText location = surfaceInput(q, str(event, "location"), "장소 (선택)", 300, 0);
        location.setContentDescription("장소");

        fieldLabel(q, "메모", 0);
        EditText notes = surfaceInput(q, str(event, "notes"), "메모 (선택)", 4000, 0);
        notes.setContentDescription("메모");
        notes.setMinLines(2);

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

        q.footer.setGravity(Gravity.CENTER_VERTICAL);
        if (item != null) {
            Button delBtn = new Button(a);
            delBtn.setAllCaps(false);
            delBtn.setText("삭제");
            delBtn.setStateListAnimator(null);
            delBtn.setBackground(theme.pill(theme.dangerSoft, 0));
            delBtn.setTextColor(theme.danger);
            delBtn.setTypeface(theme.face, Typeface.BOLD);
            delBtn.setTextSize(Math.max(13f, theme.font * .88f));
            delBtn.setPadding(theme.dp(14), theme.dp(8), theme.dp(16), theme.dp(8));
            delBtn.setMinHeight(theme.dp(40));
            Drawable trash = a.getDrawable(R.drawable.ic_remove_item);
            if (trash != null) {
                trash = trash.mutate();
                trash.setTint(theme.danger);
                int sz = theme.dp(16);
                trash.setBounds(0, 0, sz, sz);
                delBtn.setCompoundDrawablesRelative(trash, null, null, null);
                delBtn.setCompoundDrawablePadding(theme.dp(6));
            }
            delBtn.setOnClickListener(
                    v ->
                            Page.confirm(
                                    a,
                                    "선택한 범위의 일정을 삭제할까요?",
                                    "삭제",
                                    () -> save(q, obj("action", "delete", "change", change))));
            q.footer.addView(delBtn, new LinearLayout.LayoutParams(-2, -2));
        }

        q.footer.addView(new Space(a), new LinearLayout.LayoutParams(0, 1, 1));

        Button cancelBtn = new Button(a);
        cancelBtn.setAllCaps(false);
        cancelBtn.setText("취소");
        cancelBtn.setStateListAnimator(null);
        cancelBtn.setBackground(theme.pill(theme.bgSubtle, theme.border));
        cancelBtn.setTextColor(theme.textMain);
        cancelBtn.setTypeface(theme.face, Typeface.BOLD);
        cancelBtn.setTextSize(Math.max(13f, theme.font * .88f));
        cancelBtn.setPadding(theme.dp(18), theme.dp(8), theme.dp(18), theme.dp(8));
        cancelBtn.setMinHeight(theme.dp(40));
        cancelBtn.setOnClickListener(v -> q.close());
        LinearLayout.LayoutParams cancelLp = new LinearLayout.LayoutParams(-2, -2);
        cancelLp.setMarginEnd(theme.dp(8));
        q.footer.addView(cancelBtn, cancelLp);

        EditText finalUntilForSave = until;
        Button saveBtn = new Button(a);
        saveBtn.setAllCaps(false);
        saveBtn.setText("저장");
        saveBtn.setStateListAnimator(null);
        saveBtn.setBackground(theme.pill(theme.primary, 0));
        saveBtn.setTextColor(theme.primaryContrast);
        saveBtn.setTypeface(theme.face, Typeface.BOLD);
        saveBtn.setTextSize(Math.max(13f, theme.font * .88f));
        saveBtn.setPadding(theme.dp(20), theme.dp(8), theme.dp(20), theme.dp(8));
        saveBtn.setMinHeight(theme.dp(40));
        saveBtn.setOnClickListener(
                v -> {
                    try {
                        boolean isAllDay = whole.isChecked();
                        String s = parseDisplayToIso(start.getText().toString(), isAllDay);
                        String e = parseDisplayToIso(end.getText().toString(), isAllDay);
                        String u =
                                finalUntilForSave == null
                                        ? ""
                                        : finalUntilForSave.getText().toString().trim();
                        if (isAllDay) {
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
                                        isAllDay,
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
        q.footer.addView(saveBtn, new LinearLayout.LayoutParams(-2, -2));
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
