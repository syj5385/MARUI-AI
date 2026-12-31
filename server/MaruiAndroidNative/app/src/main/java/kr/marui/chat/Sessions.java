package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.MainActivity.click;

import android.graphics.*;
import android.graphics.drawable.*;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

final class Sessions {
    final Chat c;
    final MainActivity a;
    final Gateway api;
    Page p;
    JSONObject tags;

    Sessions(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
    }

    CalendarPanel calendar;

    private void chooseChatStyle() {
        Page picker = new Page(a, "새 대화 시작", Page.Size.CHAT_STYLE);
        Appearance t = a.theme;
        picker.page.findViewById(R.id.back).setVisibility(View.GONE);
        picker.page.findViewById(R.id.close).setVisibility(View.GONE);
        picker.page.<TextView>findViewById(R.id.pageTitle).setGravity(Gravity.CENTER);
        picker.page.findViewWithTag("line").setVisibility(View.GONE);
        picker.body.setPadding(t.dp(20), 0, t.dp(20), 0);
        TextView hint = picker.text("이번 대화에 사용할 형식을 선택해 주세요.");
        hint.setGravity(Gravity.CENTER);
        hint.setTextSize(t.font * .875f);
        hint.setTextColor(t.textMuted);
        hint.setPadding(0, 0, 0, t.dp(20));
        LinearLayout row = new LinearLayout(a);
        picker.body.addView(row, -1, -2);
        addStyleChoice(picker, row, "original", "메신저형", R.drawable.ic_style_original);
        addStyleChoice(picker, row, "intent", "타임라인형", R.drawable.ic_style_intent);
        picker.footer.setGravity(Gravity.CENTER);
        picker.footer.setPadding(0, t.dp(10), 0, t.dp(8));
        picker.action("취소", picker::close);
        Page.resize(a, picker.dialog);
    }

    private void addStyleChoice(Page picker, LinearLayout row, String style, String label, int icon) {
        Appearance t = a.theme;
        Drawable picture = a.getDrawable(icon).mutate();
        Button tile = new Button(a) {
            @Override protected void onMeasure(int w, int h) {
                int side = MeasureSpec.getSize(w);
                int width = Math.min(t.dp(110), Math.round(side * .66f));
                if (picture.getBounds().width() != width) {
                    picture.setBounds(0, 0, width, Math.round(width * .75f));
                    setCompoundDrawables(null, picture, null, null);
                }
                int pad = Math.max(0, (side - picture.getBounds().height() - getCompoundDrawablePadding() - getLineHeight()) / 2);
                if (getPaddingTop() != pad) setPadding(0,pad,0,pad);
                super.onMeasure(w, MeasureSpec.makeMeasureSpec(side, MeasureSpec.EXACTLY));
            }
        };
        tile.setText(label);
        tile.setAllCaps(false);
        tile.setTag("btn-outline");
        tile.setIncludeFontPadding(false);
        tile.setPadding(0,0,0,0);
        tile.setCompoundDrawablePadding(t.dp(9));
        tile.setGravity(Gravity.CENTER);
        tile.setTypeface(t.face, Typeface.BOLD);
        tile.setTextSize(t.font);
        tile.setOnClickListener(v -> {
            picker.close();
            p.close();
            c.startNewChat(style);
        });
        t.paint(tile);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,-2,1);
        if (row.getChildCount() > 0) lp.setMarginStart(t.dp(12));
        row.addView(tile,lp);
    }

    void showCalendar() {
        SessionDrawer drawer = c.view.findViewById(R.id.drawerOverlay);
        p = new Page(a,drawer);
        calendar = new CalendarPanel(this);
        drawer.open(this);
        calendar.start();
    }

    void show() {
        SessionDrawer drawer = c.view.findViewById(R.id.drawerOverlay);
        p = new Page(a, drawer);
        drawer.open(this);
        click(
                p.page,
                R.id.settings,
                () -> new Settings(c).show());
        click(
                p.page,
                R.id.drawerKeys,
                () -> {
                    p.close();
                    a.browse(api.origin + "/keys");
                });
        click(
                p.page,
                R.id.updates,
                () -> updates(new Page(a, "업데이트 내역")));
        try {
            tags = new JSONObject(a.account.getString("tags", "{}"));
        } catch (Exception e) {
            tags = obj();
        }
        draw();
        a.refresh();
    }

    void updates(Page notes) {
        notes.load(
                () -> {
                    String raw = api.updateNotes(() -> {
                        GatewayKeyStore.Login login = a.keys.read();
                        return login != null && api.origin.equals(login.origin) ? login.key : null;
                    });
                    List<CharSequence> sections = new ArrayList<>();
                    // Avoid one very tall selectable TextView for the entire history.
                    StringBuilder part = new StringBuilder();
                    for (String line : raw.split("\n", -1)) {
                        if (part.length() > 0
                                && (line.startsWith("## ")
                                        || part.length() + line.length() > 2400)) {
                            sections.add(Markdown.display(part.toString().trim()));
                            part.setLength(0);
                        }
                        if (part.length() > 0) part.append('\n');
                        part.append(line);
                    }
                    if (!part.toString().trim().isEmpty())
                        sections.add(Markdown.display(part.toString().trim()));
                    return sections;
                },
                sections -> {
                    if (sections.isEmpty()) notes.text("등록된 업데이트 내역이 없습니다.");
                    for (CharSequence part : sections) notes.text(part).setTextIsSelectable(true);
                    notes.action("새로고침", () -> updates(notes));
                    notes.page.<ScrollView>findViewById(R.id.scroll).scrollTo(0, 0);
                });
    }

    void tagIcon(TextView label, int color, boolean filled) {
        Drawable shape =
                a.getDrawable(filled ? R.drawable.ic_tag_filled : R.drawable.ic_tag).mutate();
        shape.setTint(color);
        Drawable icon =
                filled
                        ? new LayerDrawable(
                                new Drawable[] {shape, a.getDrawable(R.drawable.ic_tag_dot)})
                        : shape;
        label.setCompoundDrawablesRelativeWithIntrinsicBounds(icon, null, null, null);
        label.setCompoundDrawablePadding(a.theme.dp(7));
    }

    final Set<String> expanded = new HashSet<>();

    void draw() {
        if (calendar!=null) {calendar.draw();return;}
        dismissActions();
        p.body.removeAllViews();
        p.body.setBackgroundColor(a.theme.chatChrome);
        int pad = a.theme.dp(16);
        p.body.setPadding(pad, pad, pad, pad);

        LinearLayout head = new LinearLayout(a);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setPadding(0, 0, 0, a.theme.dp(12));
        TextView drawerTitle = new TextView(a);
        drawerTitle.setTag("heading");
        drawerTitle.setText("대화 세션");
        head.addView(drawerTitle, new LinearLayout.LayoutParams(0, -2, 1));
        TextView modeBadge = p.badge("일반", true);
        head.addView(modeBadge);
        p.body.addView(head, new LinearLayout.LayoutParams(-1, -2));
        a.theme.paint(head);

        View shortcuts = p.add(R.layout.item_shortcuts);
        click(shortcuts, R.id.openGeneral, this::chooseChatStyle);
        List<JSONObject> fixed = new ArrayList<>(),
                normal = new ArrayList<>();
        boolean activeShared = c.current.has("shared") && !c.current.isNull("shared");
        String activeId = !c.sid().isEmpty() && !activeShared ? c.sid() : "";
        JSONObject activeEntry = null;
        for (JSONObject s : a.sessions) {
            if ((s.has("shared") && !s.isNull("shared"))) continue;
            if (!activeId.isEmpty() && session(s).equals(activeId)) {
                activeEntry = s;
                continue;
            }
            (s.isNull("pinned_at") ? normal : fixed).add(s);
        }
        if (!activeId.isEmpty() && activeEntry == null) activeEntry = c.current;
        fixed.sort((x, y) -> str(y, "pinned_at").compareTo(str(x, "pinned_at")));
        if (activeEntry != null) {
            if (!activeEntry.isNull("pinned_at")) fixed.add(0, activeEntry);
            else normal.add(0, activeEntry);
        }
        if (!fixed.isEmpty()) {
            p.sectionLabel("고정된 세션");
            fixed.forEach(this::item);
        }
        p.sectionLabel("태그");
        if (tags.length() == 0) p.text("등록된 태그가 없습니다.").setTextColor(a.theme.textMuted);
        for (Iterator<String> it = tags.keys(); it.hasNext(); ) {
            String id = it.next();
            JSONObject tag = child(tags, id);
            List<JSONObject> members = new ArrayList<>();
            for (JSONObject s : a.sessions)
                if (child(tag, "members").optBoolean(session(s))) members.add(s);
            folder(id, str(tag, "name"), members, tagColor(tag));
        }
        LinearLayout friendHeader = new LinearLayout(a);
        friendHeader.setOrientation(LinearLayout.HORIZONTAL);
        friendHeader.setGravity(Gravity.CENTER_VERTICAL);
        TextView friendLabel = new TextView(a);
        friendLabel.setTag("section-label");
        friendLabel.setText("친구 공유 대화");
        friendHeader.addView(friendLabel, new LinearLayout.LayoutParams(0, -2, 1));
        String manageText = a.incomingFriends > 0 ? "친구 관리 (" + a.incomingFriends + ")" : "친구 관리";
        Button manageBtn = p.action(friendHeader, manageText, () -> {
            p.close();
            new FriendsPanel(a).friends();
        });
        manageBtn.setPadding(a.theme.dp(6), a.theme.dp(4), a.theme.dp(2), a.theme.dp(4));
        LinearLayout.LayoutParams fhlp = new LinearLayout.LayoutParams(-1, -2);
        fhlp.topMargin = a.theme.dp(10);
        p.body.addView(friendHeader, fhlp);
        a.theme.paint(friendHeader);
        if (a.friends.isEmpty()) p.text("친구가 없습니다.").setTextColor(a.theme.textMuted);
        a.friends.forEach(this::friendItem);

        p.sectionLabel("일반 세션");
        if (normal.isEmpty()) p.text("저장된 대화가 없습니다.").setTextColor(a.theme.textMuted);
        normal.forEach(this::item);
        if (a.nextOffset >= 0) p.row("더 보기", () -> a.loadSessions(a.nextOffset));
    }

    View friendItem(JSONObject f) {
        LinearLayout row = (LinearLayout) p.add(R.layout.item_session);
        String sid = str(f, "shared_session_id");
        String friendName = str(f, "friend_name");
        String displayName = str(f, "session_name");
        if (displayName.isEmpty()) displayName = friendName;
        String pinnedAt = str(f, "pinned_at");
        String stamp = str(f, "last_message_at");
        if (stamp.isEmpty()) stamp = str(f, "accepted_at");
        if (stamp.isEmpty()) stamp = str(f, "created_at");
        JSONObject sessionLike = obj(
                "session_id", sid,
                "name", displayName,
                "pinned_at", pinnedAt.isEmpty() ? null : pinnedAt,
                "last_message_at", stamp);
        boolean active = !sid.isEmpty() && sid.equals(c.sid());
        TextView name = row.findViewById(R.id.sessionTitle);
        name.setSingleLine(true);
        name.setText(displayName);
        if (active) {
            row.setBackground(a.theme.accentLeftCard(a.theme.primarySoft, a.theme.primary, 12));
            name.setTypeface(a.theme.face, Typeface.BOLD);
            name.setTextColor(a.theme.textMain);
            TextView openBadge = p.badge("열림", false);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
            blp.setMarginEnd(a.theme.dp(6));
            int ageIdx = row.indexOfChild(row.findViewById(R.id.age));
            row.addView(openBadge, Math.max(1, ageIdx), blp);
            row.setSelected(true);
        }
        itemInfo(row.findViewById(R.id.age), sessionLike);
        LinearLayout dots = row.findViewById(R.id.tagDots);
        for (Iterator<String> it = tags.keys(); it.hasNext() && dots.getChildCount() < 3; ) {
            JSONObject tag = child(tags, it.next());
            if (!child(tag, "members").optBoolean(sid)) continue;
            View dot = a.getLayoutInflater().inflate(R.layout.item_tag_dot, dots, false);
            dot.setBackground(a.theme.shape(tagColor(tag), 7, false));
            dot.setContentDescription(str(tag, "name"));
            dots.addView(dot);
        }
        boolean split = a.secondary == null && a.wide() && !sid.equals(c.sid());
        View more = row.findViewById(R.id.more);
        if (more != null) {
            more.setContentDescription(displayName + " 더보기");
            more.setOnClickListener(anchor -> showFriendActions(anchor, sessionLike, split));
        }
        row.setOnClickListener(v -> {
            p.close();
            if (!sid.isEmpty() && !sid.equals(c.sid())) c.open(sid);
        });
        return row;
    }

    private void showFriendActions(View anchor, JSONObject s, boolean split) {
        dismissActions();
        String id = session(s);
        String label = title(s);
        Appearance t = a.theme;
        LinearLayout bar = new LinearLayout(a);
        int pad = t.dp(4);
        bar.setPadding(pad, pad, pad, pad);
        bar.setBackground(t.shape(t.surface, 10, true));
        PopupWindow popup = new PopupWindow(bar);
        popup.setFocusable(true);
        if (split)
            icon(
                    bar,
                    popup,
                    R.drawable.ic_split,
                    "화면 분할",
                    t.text,
                    () -> {
                        p.close();
                        a.split(id);
                    });
        boolean pinned = !s.isNull("pinned_at");
        icon(
                bar,
                popup,
                pinned ? R.drawable.ic_pinned : R.drawable.ic_pin,
                pinned ? "고정 해제" : "상단에 고정",
                pinned ? t.accent : t.text,
                () -> pin(id, !pinned));
        icon(bar, popup, R.drawable.ic_tag, "태그", t.text, () -> editTags(id));
        icon(bar, popup, R.drawable.ic_edit, "이름 변경", t.text, () -> rename(s));
        icon(
                bar,
                popup,
                R.drawable.ic_reload,
                "대화 초기화",
                t.text,
                () ->
                        Page.confirm(
                                a,
                                label + "의 공유 대화 기록과 AI 문맥을 모두 초기화할까요?",
                                "초기화",
                                () ->
                                        a.run(
                                                () -> api.post("/v1/friends/sessions/" + android.net.Uri.encode(id) + "/reset", obj()),
                                                ignored -> {
                                                    a.loadFriends();
                                                    if (id.equals(c.sid())) c.open(id);
                                                },
                                                err -> a.notice(a.error(err)))));
        bar.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED);
        popup.setWidth(bar.getMeasuredWidth());
        popup.setHeight(bar.getMeasuredHeight());
        popup.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(t.dp(6));
        popup.setAnimationStyle(0);
        popup.setEnterTransition(new Dropdown.Reveal(true));
        popup.setExitTransition(new Dropdown.Reveal(false));
        popup.setOnDismissListener(() -> actions = null);
        actions = popup;
        popup.showAsDropDown(anchor, 0, 0, Gravity.END);
    }

    private int tagColor(JSONObject tag) {
        String raw = str(tag, "color");
        if (raw.isEmpty()) return a.theme.primary;
        try {
            return Color.parseColor(raw);
        } catch (IllegalArgumentException ignored) {
            return a.theme.primary;
        }
    }

    void folder(String id, String label, List<JSONObject> values, int color) {
        List<View> group = new ArrayList<>();
        View header = p.row(label, null);
        ImageView arrow = header.findViewById(R.id.chevron);
        arrow.setVisibility(View.VISIBLE);
        TextView name = header.findViewById(R.id.label);
        if (!id.isEmpty()) tagIcon(name, color, true);
        TextView count =
                (TextView)
                        a.getLayoutInflater()
                                .inflate(R.layout.item_text, (ViewGroup) header, false);
        count.setText(String.valueOf(values.size()));
        count.setTag("small");
        ((LinearLayout) header).addView(count, 1, new LinearLayout.LayoutParams(-2, -2));
        a.theme.paint(count);
        for (JSONObject session : values) group.add(item(session));
        if (group.isEmpty()) group.add(p.text("포함된 대화가 없습니다."));
        Runnable render =
                () -> {
                    boolean open = expanded.contains(id);
                    for (View v : group) v.setVisibility(open ? View.VISIBLE : View.GONE);
                    arrow.setRotation(open ? 90 : 0);
                    androidx.core.view.ViewCompat.setStateDescription(header, open ? "펼침" : "접힘");
                };
        header.setOnClickListener(
                v -> {
                    if (!expanded.remove(id)) expanded.add(id);
                    render.run();
                });
        render.run();
    }

    void itemInfo(TextView age, JSONObject s) {
        String label = "";
        try {
            long m =
                    Math.max(
                            0,
                            java.time.Duration.between(
                                            java.time.Instant.parse(str(s, "last_message_at")),
                                            java.time.Instant.now())
                                    .toMinutes());
            label =
                    m < 1
                            ? "방금 전"
                            : m < 60 ? m + "분 전" : m < 1440 ? m / 60 + "시간 전" : m / 1440 + "일 전";
        } catch (Exception ignored) {
        }
        if (a.unread.contains(session(s))) label = "답변 완료";
        if (session(s).equals(c.sid()) && c.active() != null) label = "응답 중";
        age.setText(label);
    }

    View item(JSONObject s) {
        LinearLayout row = (LinearLayout) p.add(R.layout.item_session);
        String id = session(s);
        boolean active = !id.isEmpty() && id.equals(c.sid());
        TextView name = row.findViewById(R.id.sessionTitle);
        name.setSingleLine(true);
        name.setText(title(s));
        if (active) {
            row.setBackground(a.theme.accentLeftCard(a.theme.primarySoft, a.theme.primary, 12));
            name.setTypeface(a.theme.face, Typeface.BOLD);
            name.setTextColor(a.theme.textMain);
            TextView openBadge = p.badge("열림", false);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
            blp.setMarginEnd(a.theme.dp(6));
            int ageIdx = row.indexOfChild(row.findViewById(R.id.age));
            row.addView(openBadge, Math.max(1, ageIdx), blp);
            row.setSelected(true);
        }
        itemInfo(row.findViewById(R.id.age), s);
        LinearLayout dots = row.findViewById(R.id.tagDots);
        for (Iterator<String> it = tags.keys(); it.hasNext() && dots.getChildCount() < 3; ) {
            JSONObject tag = child(tags, it.next());
            if (!child(tag, "members").optBoolean(id)) continue;
            View dot = a.getLayoutInflater().inflate(R.layout.item_tag_dot, dots, false);
            dot.setBackground(a.theme.shape(tagColor(tag), 7, false));
            dot.setContentDescription(str(tag, "name"));
            dots.addView(dot);
        }
        row.setOnClickListener(
                v -> {
                    p.close();
                    if (!id.equals(c.sid())) c.open(id);
                });
        boolean split = a.secondary == null && a.wide() && !id.equals(c.sid());
        View more = row.findViewById(R.id.more);
        {
            more.setContentDescription(title(s) + " 더보기");
            more.setOnClickListener(anchor -> showActions(anchor, s, split));
        }
        return row;
    }

    PopupWindow actions;

    void dismissActions() {
        if (actions != null) actions.dismiss();
    }

    private void showActions(View anchor, JSONObject s, boolean split) {
        dismissActions();
        String id = session(s);
        Appearance t = a.theme;
        LinearLayout bar = new LinearLayout(a);
        int pad = t.dp(4);
        bar.setPadding(pad, pad, pad, pad);
        bar.setBackground(t.shape(t.surface, 10, true));
        PopupWindow popup = new PopupWindow(bar);
        popup.setFocusable(true);
        if (split)
            icon(
                    bar,
                    popup,
                    R.drawable.ic_split,
                    "화면 분할",
                    t.text,
                    () -> {
                        p.close();
                        a.split(id);
                    });
        {
            boolean pinned = !s.isNull("pinned_at");
            icon(
                    bar,
                    popup,
                    pinned ? R.drawable.ic_pinned : R.drawable.ic_pin,
                    pinned ? "고정 해제" : "상단에 고정",
                    pinned ? t.accent : t.text,
                    () -> pin(id, !pinned));
            icon(bar, popup, R.drawable.ic_tag, "태그", t.text, () -> editTags(id));
            icon(bar, popup, R.drawable.ic_edit, "이름 변경", t.text, () -> rename(s));
            icon(bar, popup, R.drawable.ic_remove_item, "삭제", t.red, () -> confirmDelete(s));
        }
        bar.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED);
        popup.setWidth(bar.getMeasuredWidth());
        popup.setHeight(bar.getMeasuredHeight());
        popup.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(t.dp(6));
        popup.setAnimationStyle(0);
        popup.setEnterTransition(new Dropdown.Reveal(true));
        popup.setExitTransition(new Dropdown.Reveal(false));
        popup.setOnDismissListener(() -> actions = null);
        actions = popup;
        popup.showAsDropDown(anchor, 0, 0, Gravity.END);
    }

    private void icon(
            LinearLayout bar,
            PopupWindow popup,
            int drawable,
            String label,
            int color,
            Runnable action) {
        ImageButton button = new ImageButton(a);
        button.setBackground(null);
        button.setPadding(0, 0, 0, 0);
        button.setImageResource(drawable);
        button.setContentDescription(label);
        button.setTooltipText(label);
        button.setOnClickListener(
                v -> {
                    popup.dismiss();
                    action.run();
                });
        a.theme.paint(button);
        button.setColorFilter(color);
        int size = a.theme.dp(44);
        bar.addView(button, new LinearLayout.LayoutParams(size, size));
    }

    private void pin(String id, boolean pinned) {
        a.run(
                () -> {
                    String path = S + "/" + id;
                    JSONObject body = obj("pinned", pinned);
                    try { return api.post(path + "/pin", body); }
                    catch (Gateway.Failure e) {
                        if (e.status != 404 && e.status != 405) throw e;
                        return api.patch(path, body);
                    }
                },
                updated -> {
                    if (c.sid().equals(id)) c.current = updated;
                    a.refresh();
                });
    }

    private void confirmDelete(JSONObject s) {
        String id = session(s);
        Page confirm = new Page(a, "확인", Page.Size.COMPACT);
        confirm.text(title(s) + "의 대화 기록, 첨부 원본과 생성 파일, 임시 비밀값이 삭제됩니다. 예약과 예약 실행 내역은 유지됩니다.");
        confirm.action("취소", confirm::close);
        confirm.action(
                        "삭제",
                        () ->
                                confirm.save(
                                        () -> api.delete(S + "/" + id),
                                        x -> {
                                            a.drafts.remove(id);
                                            confirm.close();
                                            if (a.secondary != null && a.secondary.sid().equals(id))
                                                a.closePane(a.secondary);
                                            if (a.primary.sid().equals(id))
                                                a.primary.openKeepingDrawer("");
                                            a.refresh();
                                        }))
                .setTextColor(a.theme.red);
    }

    void editTags(String sid) {
        Page edit = new Page(a, "태그 설정", Page.Size.COMPACT);
        Map<String, Switch> selected = new HashMap<>();
        for (Iterator<String> it = tags.keys(); it.hasNext(); ) {
            String id = it.next();
            JSONObject t = child(tags, id);
            Switch b = edit.check(str(t, "name"), child(t, "members").optBoolean(sid), null);
            tagIcon(
                    ((View) b.getParent()).findViewById(R.id.choiceLabel),
                    tagColor(t),
                    true);
            selected.put(id, b);
            edit.action(edit.body, "편집", () -> editOne(edit, id, t, sid));
        }
        edit.row("＋ 새 태그 만들기", () -> editOne(edit, uid(), obj(), sid));
        edit.action("취소", edit::close);
        edit.action(
                "적용",
                () -> {
                    for (String key : selected.keySet()) {
                        JSONObject members = child(child(tags, key), "members");
                        if (!selected.get(key).isChecked()) members.remove(sid);
                        else
                            try {
                                members.put(sid, true);
                            } catch (Exception ignored) {
                            }
                    }
                    store();
                    edit.close();
                });
    }

    void editOne(Page edit, String id, JSONObject old, String sid) {
        Page form = new Page(a, "태그 편집", Page.Size.COMPACT);
        EditText name = form.input("이름", str(old, "name"), 30);
        List<String> colors = new ArrayList<>(), names = new ArrayList<>();
        for (JSONObject color : rows(a.theme.labels, "tagColors")) {
            colors.add(str(color, "hex"));
            names.add(str(color, "name"));
        }
        int[] choice = {colors.indexOf(str(old, "color"))};
        if (choice[0] < 0) choice[0] = tags.length() % colors.size();
        form.select("색상", names, choice[0], i -> choice[0] = i);
        if (old.length() > 0)
            form.action(
                    "삭제",
                    () ->
                            Page.confirm(
                                    a,
                                    "모든 대화에서 이 태그를 삭제할까요?",
                                    "삭제",
                                    () -> {
                                        tags.remove(id);
                                        store();
                                        form.close();
                                        edit.close();
                                        editTags(sid);
                                    }));
        form.action(
                "저장",
                () -> {
                    String label = name.getText().toString().trim();
                    if (label.isEmpty()) return;
                    try {
                        tags.put(
                                id,
                                obj(
                                        "name",
                                        label,
                                        "color",
                                        colors.get(choice[0]),
                                        "members",
                                        child(old, "members")));
                    } catch (Exception ignored) {
                    }
                    store();
                    form.close();
                    edit.close();
                    editTags(sid);
                });
    }

    void store() {
        a.account.edit().putString("tags", tags.toString()).apply();
        draw();
    }

    void rename(JSONObject s) {
        Page edit = new Page(a, "대화 이름 변경", Page.Size.COMPACT);
        EditText field = edit.input("이름", str(s, "name"), 120);
        edit.action("취소", edit::close);
        edit.action(
                "저장",
                () -> {
                    String name = field.getText().toString().trim();
                    if (name.isEmpty()) return;
                    edit.save(
                            () -> api.patch(S + "/" + session(s), obj("name", name)),
                            x -> {
                                if (c.sid().equals(session(x))) c.current = x;
                                edit.close();
                                a.refresh();
                            });
                });
    }

    static String usageText(JSONObject usage) {
        if (usage.has("context_used_tokens"))
            return "컨텍스트 " + usage.optLong("context_used_tokens") + " / "
                    + usage.optLong("context_window_tokens") + " 토큰";
        List<String> lines = new ArrayList<>();
        if (!usage.isNull("total_tokens")) {
            lines.add("최근 응답 " + usage.optLong("total_tokens") + " 토큰");
            long input = usage.optLong("input_tokens");
            lines.add("입력 " + input + " · 출력 " + usage.optLong("output_tokens"));
            if (!usage.isNull("cached_input_tokens")) {
                long cached = usage.optLong("cached_input_tokens");
                if (cached >= 0 && cached <= input)
                    lines.add("캐시 재사용 " + cached + " · 캐시 제외 입력 " + (input - cached));
            }
            if (!usage.isNull("model_calls"))
                lines.add("모델 호출 " + usage.optLong("model_calls") + "회");
        }
        JSONObject aux = usage.optJSONObject("auxiliary");
        if (aux != null) {
            String extra = "보조 요청 " + aux.optLong("requests") + "건";
            if (!aux.isNull("total_tokens"))
                extra += " · 별도 " + aux.optLong("total_tokens") + " 토큰";
            if (aux.optLong("unreported") > 0)
                extra += " · 미집계 " + aux.optLong("unreported") + "건";
            lines.add(extra);
        }
        return lines.isEmpty() ? "서버가 보고한 사용량이 아직 없습니다." : String.join("\n", lines);
    }

    void details() {
        Page info = new Page(a, "세션 정보");
        JSONObject s = c.current;
        String url = c.path();
        if (!c.sid().isEmpty()) info.row("이 세션의 예약", () -> new Automation(c).list(session(s)));
        info.row("채널 종류", "일반 대화", null);
        info.row(
                "상태",
                switch (str(s, "status")) {
                    case "active" -> "활성";
                    case "idle" -> "대기";
                    case "closed" -> "닫힘";
                    case "expired" -> "만료";
                    case "unavailable" -> "사용 불가";
                    default -> "새 대화";
                },
                null);
        info.row("백엔드", s.length() > 0 ? backend(str(s, "backend")) : "—", null);
        info.row("모델", str(s, "model", "—"), null);
        info.row("추론 수준", str(s, "reasoning_effort", "기본값"), null);
        info.row("세션 ID", str(s, "session_id", "—"), null);
        JSONObject usage = obj();
        for (JSONObject t : c.transcript.items)
            if (t.optJSONObject("usage") != null) usage = child(t, "usage");
        info.heading("사용량");
        info.text(usageText(usage));
        if (!c.sid().isEmpty()) {
            info.action("이름 변경", () -> rename(s));
            info.action(
                            "대화 분기",
                            () ->
                                    info.save(
                                            () ->
                                                    api.post(
                                                            url + "/fork",
                                                            obj(
                                                                    "name",
                                                                    title(s).substring(
                                                                                            0,
                                                                                            Math
                                                                                                    .min(
                                                                                                            109,
                                                                                                            title(
                                                                                                                            s)
                                                                                                                    .length()))
                                                                            + " (분기)")),
                                            x -> {
                                                info.close();
                                                c.open(session(x));
                                                a.refresh();
                                            }))
                    .setEnabled(!c.closed() && c.active() == null);
        }
    }
}
