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

    void show() {
        SessionDrawer drawer = c.view.findViewById(R.id.drawerOverlay);
        p = new Page(a, drawer);
        drawer.open(this);
        click(
                p.page,
                R.id.settings,
                () -> {
                    p.close();
                    new Settings(c).show();
                });
        click(
                p.page,
                R.id.drawerGuide,
                () -> {
                    p.close();
                    a.browse(ORIGIN + "/guides");
                });
        click(
                p.page,
                R.id.drawerKeys,
                () -> {
                    p.close();
                    a.browse(ORIGIN + "/keys");
                });
        click(
                p.page,
                R.id.updates,
                () -> {
                    p.close();
                    updates(new Page(a, "업데이트 내역"));
                });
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
                    String raw = api.updateNotes(a.keys::read);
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
        p.body.removeAllViews();
        View shortcuts = p.add(R.layout.item_shortcuts);
        Button instant = shortcuts.findViewById(R.id.openInstant);
        if (a.unread.contains(session(a.instant))) instant.append("  •");
        click(
                shortcuts,
                R.id.openGeneral,
                () -> {
                    p.close();
                    c.open("");
                });
        click(
                shortcuts,
                R.id.openInstant,
                () -> {
                    p.close();
                    if (a.instant.length() > 0) c.open(session(a.instant));
                    else
                        a.run(
                                () -> api.post(S + "/instant", null),
                                s -> {
                                    a.instant = s;
                                    c.open(session(s));
                                });
                });
        if (!c.sid().isEmpty() && !c.isInstant()) item(c.current);
        List<JSONObject> fixed = new ArrayList<>(),
                normal = new ArrayList<>(),
                services = new ArrayList<>();
        for (JSONObject s : a.sessions)
            if (!s.optBoolean("instant") && !session(s).equals(c.sid()))
                (service(s) ? services : s.isNull("pinned_at") ? normal : fixed).add(s);
        if (!fixed.isEmpty()) {
            p.heading("고정된 세션");
            fixed.sort((x, y) -> str(y, "pinned_at").compareTo(str(x, "pinned_at")));
            fixed.forEach(this::item);
        }
        p.heading("태그");
        if (tags.length() == 0) p.text("등록된 태그가 없습니다.").setTextColor(a.theme.muted);
        for (Iterator<String> it = tags.keys(); it.hasNext(); ) {
            String id = it.next();
            JSONObject tag = child(tags, id);
            List<JSONObject> members = new ArrayList<>();
            for (JSONObject s : a.sessions)
                if (child(tag, "members").optBoolean(session(s))) members.add(s);
            folder(id, str(tag, "name"), members, Color.parseColor(str(tag, "color", "#556cd6")));
        }
        p.heading("일반 세션");
        if (normal.isEmpty()) p.text("저장된 대화가 없습니다.").setTextColor(a.theme.muted);
        normal.forEach(this::item);
        if (a.nextOffset >= 0) p.row("더 보기", () -> a.loadSessions(a.nextOffset));
        folder("", "서비스 세션", services, a.theme.text);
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
        View row = p.add(R.layout.item_session);
        String id = session(s);
        ((TextView) row.findViewById(R.id.sessionTitle))
                .setText((s.isNull("pinned_at") ? "" : "📌 ") + title(s));
        if (id.equals(c.sid())) row.setBackground(a.theme.shape(a.theme.soft, 10, false));
        itemInfo(row.findViewById(R.id.age), s);
        LinearLayout dots = row.findViewById(R.id.tagDots);
        for (Iterator<String> it = tags.keys(); it.hasNext() && dots.getChildCount() < 3; ) {
            JSONObject tag = child(tags, it.next());
            if (!child(tag, "members").optBoolean(id)) continue;
            View dot = a.getLayoutInflater().inflate(R.layout.item_tag_dot, dots, false);
            dot.setBackground(
                    a.theme.shape(Color.parseColor(str(tag, "color", "#556cd6")), 7, false));
            dot.setContentDescription(str(tag, "name"));
            dots.addView(dot);
        }
        row.setOnClickListener(
                v -> {
                    p.close();
                    if (!id.equals(c.sid())) c.open(id);
                });
        boolean split = a.secondary == null && a.wide() && !id.equals(c.sid());
        if (service(s) && !split) row.findViewById(R.id.more).setVisibility(View.GONE);
        click(
                row,
                R.id.more,
                () -> {
                    Page menu = new Page(a, title(s));
                    if (split)
                        menu.row(
                                "화면 분할",
                                () -> {
                                    menu.close();
                                    p.close();
                                    a.split(id);
                                });
                    if (service(s)) return;
                    menu.row(
                            s.isNull("pinned_at") ? "상단에 고정" : "고정 해제",
                            () ->
                                    menu.save(
                                            () ->
                                                    api.patch(
                                                            S + "/" + id,
                                                            obj("pinned", s.isNull("pinned_at"))),
                                            updated -> {
                                                if (c.sid().equals(id)) c.current = updated;
                                                menu.close();
                                                a.refresh();
                                            }));
                    View tagRow =
                            menu.row(
                                    "태그",
                                    () -> {
                                        menu.close();
                                        editTags(id);
                                    });
                    tagIcon(tagRow.findViewById(R.id.label), a.theme.text, false);
                    menu.row(
                            "이름 변경",
                            () -> {
                                menu.close();
                                rename(s);
                            });
                    menu.row(
                            "삭제",
                            () ->
                                    Page.confirm(
                                            a,
                                            title(s)
                                                    + "의 대화 기록, 첨부 원본과 생성 파일, 임시 비밀값, 연결된 예약이"
                                                    + " 삭제됩니다.",
                                            "삭제",
                                            () ->
                                                    menu.save(
                                                            () -> api.delete(S + "/" + id),
                                                            x -> {
                                                                menu.close();
                                                                a.drafts.remove(id);
                                                                a.closePages();
                                                                if (a.secondary != null
                                                                        && a.secondary
                                                                                .sid()
                                                                                .equals(id))
                                                                    a.closePane(a.secondary);
                                                                if (a.primary.sid().equals(id))
                                                                    a.primary.open(
                                                                            session(a.instant));
                                                                a.refresh();
                                                            })));
                });
        return row;
    }

    void editTags(String sid) {
        Page edit = new Page(a, "태그 설정");
        Map<String, CheckBox> selected = new HashMap<>();
        for (Iterator<String> it = tags.keys(); it.hasNext(); ) {
            String id = it.next();
            JSONObject t = child(tags, id);
            CheckBox b = edit.check(str(t, "name"), child(t, "members").optBoolean(sid), null);
            tagIcon(
                    ((View) b.getParent()).findViewById(R.id.choiceLabel),
                    Color.parseColor(str(t, "color", "#556cd6")),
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
        Page form = new Page(a, "태그 편집");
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
        Page edit = new Page(a, "대화 이름 변경");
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

    void guide() {
        Page info = new Page(a, "Instant 대화 안내");
        info.text("짧은 질문과 요청을 이어 가는 대화입니다. 일반 대화와 지침, 장기기억을 공유합니다.");
        info.heading("맥락 초기화");
        int min = a.instant.optInt("context_minutes"), limit = a.instant.optInt("context_limit");
        info.text(min > 0 ? "마지막 응답 후 " + min + "분이 지나면 새 맥락으로 시작합니다." : "시간에 따른 자동 초기화가 꺼져 있습니다.");
        info.text("‘새로운 주제로 시작하자’라고 요청할 수 있습니다. 대화 기록과 장기기억은 유지됩니다.");
        info.heading("맥락 압축");
        info.text((limit > 0 ? limit / 1024 + "K 토큰에 도달하면" : "맥락이 길어지면") + " 다음 요청 전에 요약합니다.");
        info.action("확인", info::close);
    }

    void details() {
        Page info = new Page(a, "세션 정보");
        JSONObject s = c.current;
        String url = c.path();
        if (!c.sid().isEmpty()) info.row("이 세션의 예약", () -> new Automation(c).list(session(s)));
        info.row("채널 종류", c.isInstant() ? "Instant 대화" : c.isService() ? "서비스 채널" : "일반 대화", null);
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
        info.text(
                usage.has("context_used_tokens")
                        ? "컨텍스트 "
                                + usage.optInt("context_used_tokens")
                                + " / "
                                + usage.optInt("context_window_tokens")
                                + " 토큰"
                        : usage.has("total_tokens")
                                ? "최근 응답 "
                                        + usage.optInt("total_tokens")
                                        + " 토큰\n입력 "
                                        + usage.optInt("input_tokens")
                                        + " · 출력 "
                                        + usage.optInt("output_tokens")
                                : "서버가 보고한 사용량이 아직 없습니다.");
        if (c.isInstant())
            info.action(
                            "Instant 대화 기록 삭제",
                            () ->
                                    Page.confirm(
                                            a,
                                            "모든 기기에서 이 키의 Instant 대화 기록과 현재 맥락, 첨부 원본과 생성 파일, 임시"
                                                    + " 비밀값을 삭제할까요? 장기기억은 유지됩니다. 되돌릴 수 없습니다.",
                                            "삭제",
                                            () ->
                                                    info.save(
                                                            () ->
                                                                    api.delete(
                                                                            S + "/instant/history"),
                                                            x -> {
                                                                info.close();
                                                                c.open(session(s));
                                                            })))
                    .setTextColor(a.theme.red);
        else if (!c.sid().isEmpty() && !c.isService()) {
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
