package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.net.Uri;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

final class Tools {
    final MainActivity a;
    final Chat c;
    final Gateway api;
    static final String RPATH = G + "/runner/", SK = "/v1/skills";

    Tools(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
    }

    void library() {
        Page p = new Page(a, "스킬 라이브러리");
        new SkillLibrary(this, p).open();
    }

    void defaults(Page options) {
        options.load(
                () -> api.get(L),
                report -> {
                    options.bar("기본 설정", () -> defaults(options), null);
                    JSONObject cfg = child(report, "configuration");
                    options.select(
                            "자동 수정 횟수",
                            Arrays.asList("자동 수정 안 함", "1회", "2회", "3회", "4회", "5회"),
                            cfg.optInt("retries"),
                            i ->
                                    options.save(
                                            () ->
                                                    api.put(
                                                            L + "/rules",
                                                            obj(
                                                                    "revision",
                                                                    cfg.get("revision"),
                                                                    "edits",
                                                                    obj(),
                                                                    "retries",
                                                                    i)),
                                            r -> defaults(options)));
                    options.heading("도구 최초 실행 승인");
                    JSONArray choices = arr(report, "sdk_choices");
                    Set<String> picked = new LinkedHashSet<>();
                    JSONArray first = arr(report, "first_use");
                    for (int i = 0; i < first.length(); i++) picked.add(first.optString(i));
                    for (int i = 0; i < choices.length(); i++) {
                        String key = choices.optString(i);
                        options.check(
                                key,
                                picked.contains(key),
                                on -> {
                                    if (on) picked.add(key);
                                    else picked.remove(key);
                                    options.save(
                                            () -> api.put(L + "/first-use", new JSONArray(picked)),
                                            r -> a.notice("저장했습니다."));
                                });
                    }
                });
    }

    void skills(Page p) {
        p.load(
                () -> api.get(SK),
                data -> {
                    JSONArray skills = arr(data, "skills");
                    p.bar(
                            "스킬 목록",
                            () -> skills(p),
                            () -> {
                                Page pick = new Page(a, "스킬 추가", Page.Size.COMPACT);
                                pick.row(
                                        "새 스킬 작성",
                                        () -> {
                                            pick.close();
                                            skill(p, data, -1);
                                        });
                                for (boolean folder : new boolean[] {false, true})
                                    pick.row(
                                            folder ? "폴더 선택" : "ZIP 파일 선택",
                                            () ->
                                                    a.media.selectFile(
                                                            folder,
                                                            uri -> {
                                                                if (!pick.open()) return;
                                                                pick.save(
                                                                        () -> {
                                                                            JSONObject upload =
                                                                                    folder
                                                                                            ? new SkillFolderReader(
                                                                                                            a
                                                                                                                    .getContentResolver())
                                                                                                    .read(
                                                                                                            uri)
                                                                                            : obj(
                                                                                                    "source",
                                                                                                    "zip",
                                                                                                    "name",
                                                                                                    a
                                                                                                            .media
                                                                                                            .name(
                                                                                                                    uri),
                                                                                                    "archive",
                                                                                                    android
                                                                                                            .util
                                                                                                            .Base64
                                                                                                            .encodeToString(
                                                                                                                    Gateway
                                                                                                                            .read(
                                                                                                                                    a.getContentResolver()
                                                                                                                                            .openInputStream(
                                                                                                                                                    uri),
                                                                                                                                    600000),
                                                                                                                    android
                                                                                                                            .util
                                                                                                                            .Base64
                                                                                                                            .NO_WRAP));
                                                                            return api.post(
                                                                                    SK, upload);
                                                                        },
                                                                        item -> {
                                                                            pick.close();
                                                                            install(p, data, item);
                                                                        });
                                                            }));
                            });
                    if (skills.length() == 0) {
                        p.emptyCard("🧩", "등록된 스킬이 없습니다.", "오른쪽 위 + 버튼으로 새 스킬을 추가하거나 ZIP/폴더에서 가져올 수 있습니다.");
                        return;
                    }
                    LinearLayout listCard = p.cardList();
                    for (int i = 0; i < skills.length(); i++) {
                        int index = i;
                        JSONObject item = skills.optJSONObject(i);
                        String name = str(item, "name", "새 스킬");
                        JSONObject info = child(child(data, "skill_info"), str(item, "id"));
                        String originCode = str(info, "origin");
                        String origin =
                                switch (originCode) {
                                    case "builtin" -> "기본 제공";
                                    case "import" -> "사용자 설치";
                                    case "tool" -> "AI 개발";
                                    case "unknown" -> "출처 미확인";
                                    default -> "직접 작성";
                                };
                        boolean isBuiltin = "builtin".equals(originCode);
                        String badgeText = isBuiltin ? "기본" : "설치";
                        p.cardRow(
                                listCard,
                                name,
                                origin
                                        + " · 실행 도구 "
                                        + arr(info, "tools").length()
                                        + "개 · 파일 "
                                        + (1 + arr(item, "files").length())
                                        + "개",
                                badgeText,
                                !isBuiltin,
                                () -> skill(p, data, index));
                    }
                });
    }

    void install(Page parent, JSONObject data, JSONObject item) {
        Page preview = new Page(a, "스킬 검토");
        EditText name = preview.input("스킬 이름", str(item, "name"), 80);
        preview.heading("SKILL.md");
        preview.text(str(item, "content")).setTextIsSelectable(true);
        for (JSONObject f : rows(item, "files")) preview.text(str(f, "path"));
        preview.text("실행 도구 · " + child(item, "tools").length() + "개");
        String request = uid();
        preview.action(
                "설치",
                () -> {
                    String label = name.getText().toString().trim();
                    if (label.isEmpty()) return;
                    JSONArray before = arr(data, "skills");
                    int match = before.length();
                    for (int i = 0; i < before.length(); i++)
                        if (label.equalsIgnoreCase(str(before.optJSONObject(i), "name"))) match = i;
                    int index = match;
                    Runnable submit =
                            () ->
                                    preview.save(
                                            () -> {
                                                JSONArray list = new JSONArray(before.toString());
                                                JSONObject entry =
                                                        new JSONObject(item.toString())
                                                                .put("name", label);
                                                if (index < before.length())
                                                    entry.put(
                                                            "id",
                                                            before.getJSONObject(index).get("id"));
                                                list.put(index, entry);
                                                return api.put(
                                                        SK,
                                                        obj(
                                                                "revision",
                                                                data.get("revision"),
                                                                "install_request",
                                                                request,
                                                                "imported_index",
                                                                index,
                                                                "skills",
                                                                list));
                                            },
                                            r -> {
                                                preview.close();
                                                skills(parent);
                                                a.notice("설치했습니다.");
                                            });
                    if (match < before.length())
                        Page.confirm(
                                a, "같은 이름의 스킬과 실행 설정을 교체하고 모든 세션의 수정 승인을 초기화합니다.", "업데이트", submit);
                    else submit.run();
                });
    }

    void skill(Page parent, JSONObject data, int index) {
        JSONArray skills;
        try {
            skills = new JSONArray(arr(data, "skills").toString());
        } catch (Exception e) {
            return;
        }
        JSONObject item =
                index < 0
                        ? obj("name", "", "content", "", "files", new JSONArray())
                        : skills.optJSONObject(index);
        if (index < 0) skills.put(item);
        Page p = new Page(a, index < 0 ? "새 스킬 작성" : str(item, "name"));
        EditText name = p.input("스킬 이름", str(item, "name"), 80);
        JSONObject info = child(child(data, "skill_info"), str(item, "id"));
        for (JSONObject w : rows(info, "warnings"))
            p.text("SKILL.md " + str(w, "line") + "행 · " + str(w, "message"))
                    .setTextColor(a.theme.red);
        p.heading("파일");
        file(p, item, "SKILL.md", 12000);
        for (JSONObject f : rows(item, "files")) file(p, f, str(f, "path"), 64000);
        p.row(
                "＋ 파일 추가",
                () -> {
                    Page form = new Page(a, "파일 추가");
                    EditText field = form.input("상대 경로", "", 400);
                    form.action(
                            "추가",
                            () -> {
                                String path = field.getText().toString().trim();
                                if (path.isEmpty()
                                        || path.contains("..")
                                        || path.startsWith("/")
                                        || path.equalsIgnoreCase("SKILL.md")) return;
                                JSONObject f = obj("path", path, "content", "");
                                try {
                                    JSONArray files = arr(item, "files");
                                    files.put(f);
                                    item.put("files", files);
                                } catch (Exception e) {
                                    return;
                                }
                                form.close();
                                file(p, f, path, 64000);
                            });
                });
        if (index >= 0)
            for (boolean backup : new boolean[] {false, true}) {
                p.row(
                        backup ? "마루이 백업" : "표준 ZIP 내보내기",
                        () ->
                                Page.confirm(
                                        a,
                                        (backup ? "실행 설정은 포함하고 계정 연결과 승인은 제외합니다." : "실행 설정을 제외합니다.")
                                                + " 민감한 파일이 없는지 확인하세요.",
                                        "내려받기",
                                        () ->
                                                a.media.download(
                                                        SK
                                                                + "/export?skill_id="
                                                                + str(item, "id")
                                                                + "&revision="
                                                                + data.optInt("revision")
                                                                + "&backup="
                                                                + backup,
                                                        "marui-skill.zip",
                                                        false)));
            }
        if (index >= 0)
            p.action(
                            "스킬 삭제",
                            () ->
                                    Page.confirm(
                                            a,
                                            "스킬과 하위 파일을 삭제할까요?",
                                            "삭제",
                                            () -> {
                                                JSONArray remaining = arr(data, "skills");
                                                JSONArray result = new JSONArray();
                                                for (int i = 0; i < remaining.length(); i++)
                                                    if (i != index) result.put(remaining.opt(i));
                                                p.save(
                                                        () ->
                                                                api.put(
                                                                        SK,
                                                                        obj(
                                                                                "revision",
                                                                                data.get(
                                                                                        "revision"),
                                                                                "skills",
                                                                                result)),
                                                        r -> {
                                                            p.close();
                                                            skills(parent);
                                                        });
                                            }))
                    .setTextColor(a.theme.red);
        p.action(
                "스킬 저장",
                () -> {
                    String label = name.getText().toString().trim();
                    if (label.isEmpty() || str(item, "content").trim().isEmpty()) {
                        a.notice("이름과 SKILL.md 본문을 입력하세요.");
                        return;
                    }
                    p.save(
                            () -> {
                                item.put("name", label);
                                return api.put(
                                        SK,
                                        obj("revision", data.get("revision"), "skills", skills));
                            },
                            r -> {
                                p.close();
                                skills(parent);
                            });
                });
    }

    void file(Page p, JSONObject entry, String name, int limit) {
        p.row(
                name,
                () -> {
                    if ("base64".equals(str(entry, "encoding"))) {
                        a.notice("바이너리 파일은 편집할 수 없습니다.");
                        return;
                    }
                    Page.edit(
                            a,
                            name,
                            str(entry, "content"),
                            limit,
                            (editor, s) -> {
                                try {
                                    entry.put("content", s);
                                } catch (Exception ignored) {
                                }
                                editor.close();
                                a.notice("초안에 적용했습니다. 스킬 저장을 눌러 주세요.");
                            });
                });
    }

    void tool(JSONObject tool, JSONObject report) {
        Page p = new Page(a, str(tool, "name"));
        String id = str(tool, "id"), version = str(tool, "version");
        List<String> tabs = new ArrayList<>();
        tabs.add("기본 정보");
        if (tool.optBoolean("configurable") || tool.optJSONObject("execution") != null)
            tabs.add("사용 설정");
        if ("script".equals(str(tool, "kind"))
                && tool.optBoolean("general_allowed")
                && !c.isService()
                && !c.sid().isEmpty()) tabs.add("실행");
        if ("script".equals(str(tool, "kind"))) tabs.add("버전 관리");
        p.tabs(
                tabs,
                tabIndex -> {
                    String tab = tabs.get(tabIndex);
                    if (tab.equals("기본 정보")) {
                        p.heading(str(tool, "name"));
                        p.text(str(tool, "description"));
                        p.text("출처 · " + str(tool, "source", str(tool, "kind")));
                        if (!version.isEmpty()) p.text("버전 · " + version);
                        p.text(
                                "사용 기능 · "
                                        + Approvals.permissions(
                                                a.theme, arr(tool, "operations"), false));
                        for (JSONObject binding : rows(tool, "bindings"))
                            p.text(str(binding, "name") + " · " + str(binding, "alias"));
                        return;
                    }
                    if (tab.equals("버전 관리")) {
                        catalog(p, "버전 관리", "/history?tool_id=" + Uri.encode(id), "items");
                        return;
                    }
                    if (tab.equals("사용 설정")) {
                        if (tool.optBoolean("configurable")) {
                            JSONObject cfg = child(report, "configuration"),
                                    rule = child(child(cfg, "rules"), id);
                            List<String> modes = Arrays.asList("always", "on_demand", "disabled");
                            p.select(
                                    "키 기본값",
                                    Arrays.asList("항상 로드", "필요시 사용", "비활성화"),
                                    modes.indexOf(str(rule, "key")),
                                    i -> {
                                        p.save(
                                                () ->
                                                        api.put(
                                                                L + "/rules",
                                                                obj(
                                                                        "revision",
                                                                        cfg.get("revision"),
                                                                        "edits",
                                                                        obj(
                                                                                id,
                                                                                Settings.merge(
                                                                                        new JSONObject(
                                                                                                rule
                                                                                                        .toString()),
                                                                                        obj(
                                                                                                "key",
                                                                                                modes
                                                                                                        .get(
                                                                                                                i)))))),
                                                r -> {
                                                    p.close();
                                                    a.notice("저장했습니다.");
                                                });
                                    });
                        }
                        if (tool.has("execution") && tool.optJSONObject("execution") != null) {
                            JSONObject ex = child(tool, "execution");
                            List<String> codes =
                                    Arrays.asList("inherit", "auto", "conditional", "ask");
                            p.select(
                                    "도구 실행 승인",
                                    Arrays.asList("최초 확인 설정", "자동 승인", "조건부 승인", "수동 승인"),
                                    codes.indexOf(str(ex, "selected")),
                                    i ->
                                            Page.confirm(
                                                    a,
                                                    "일반·Instant의 실행 승인을 변경할까요? 외부·LAN 통신이 가능합니다.",
                                                    "변경",
                                                    () ->
                                                            p.save(
                                                                    () ->
                                                                            api.put(
                                                                                    L + "/approval",
                                                                                    Settings.merge(
                                                                                            pick(
                                                                                                    ex,
                                                                                                    "stamp"
                                                                                                        + " revision"
                                                                                                        + " activation"
                                                                                                        + " default"),
                                                                                            obj(
                                                                                                    "tool_id",
                                                                                                    id,
                                                                                                    "mode",
                                                                                                    codes
                                                                                                            .get(
                                                                                                                    i)))),
                                                                    r -> p.close())));
                        }
                        return;
                    }
                    if ("script".equals(str(tool, "kind"))
                            && tool.optBoolean("general_allowed")
                            && !c.isService()
                            && !c.sid().isEmpty()) {
                        p.heading("현재 대화에서 실행");
                        EditText arguments = p.input("입력값 (JSON)", "{}", 32000);
                        String[] pending = {"", ""};
                        String path = c.path() + "/tool-jobs";
                        p.action(
                                p.body,
                                "실행",
                                () -> {
                                    String raw = arguments.getText().toString();
                                    if (!raw.equals(pending[0])) {
                                        pending[0] = raw;
                                        pending[1] = uid();
                                    }
                                    try {
                                        JSONObject body =
                                                obj(
                                                        "tool_id",
                                                        id,
                                                        "version",
                                                        version,
                                                        "arguments",
                                                        new JSONObject(raw),
                                                        "request_id",
                                                        pending[1]);
                                        Page.confirm(
                                                a,
                                                "현재 대화에서 이 도구를 실행할까요?\n"
                                                        + str(tool, "name")
                                                        + "\n"
                                                        + raw,
                                                "실행",
                                                () ->
                                                        p.invoke(
                                                                path,
                                                                body,
                                                                r -> {
                                                                    a.closePages();
                                                                    a.notice("실행 요청을 접수했습니다.");
                                                                    c.inbox();
                                                                },
                                                                e -> a.notice(a.error(e))));
                                    } catch (JSONException e) {
                                        a.notice("JSON 객체를 입력하세요.");
                                    }
                                });
                    }
                });
    }

    void catalog(String name, String path, String key) {
        catalog(new Page(a, name), name, path, key);
    }

    void catalog(Page p, String name, String path, String key) {
        p.load(
                () -> api.get(L + path),
                r -> {
                    p.bar(name, () -> catalog(p, name, path, key), null);
                    if (arr(r, key).length() == 0) p.text("항목이 없습니다.");
                    for (JSONObject item : rows(r, key)) {
                        String label =
                                str(item, "name", str(item, "tool_id", str(item, "version", "항목")));
                        p.row(
                                label,
                                str(item, "status", str(item, "description")),
                                () -> {
                                    Page detail = new Page(a, label);
                                    try {
                                        detail.text(item.toString(2)).setTextIsSelectable(true);
                                    } catch (Exception ignored) {
                                    }
                                });
                    }
                });
    }

    void optimization(Page p) {
        p.load(
                () -> api.get(L + "/optimization"),
                r -> {
                    JSONObject policy = child(r, "policy");
                    String[] keys = {
                        "weekly",
                        "load",
                        "diagnostics",
                        "review",
                        "environments",
                        "versions",
                        "trash"
                    };
                    String[] text = {
                        "매주 일요일 오전 4시 실행 (한국 시간)",
                        "채널별 자동 로드 조정",
                        "격리 검증 시작",
                        "미사용·중복 도구 검토",
                        "미사용 환경 정리",
                        "이전 버전 정리",
                        "휴지통 7일 후 영구 삭제"
                    };
                    for (int i = 0; i < keys.length; i++) {
                        String k = keys[i];
                        p.check(
                                text[i],
                                policy.optBoolean(k),
                                on -> {
                                    Runnable save =
                                            () ->
                                                    p.save(
                                                            () ->
                                                                    api.put(
                                                                            L + "/optimization",
                                                                            Settings.merge(
                                                                                    new JSONObject(
                                                                                            policy
                                                                                                    .toString()),
                                                                                    obj(k, on))),
                                                            result -> optimization(p));
                                    if (k.equals("trash") && on)
                                        Page.confirm(
                                                a,
                                                "이후 휴지통에 넣은 항목이 7일 후 최적화 시 영구 삭제됩니다.",
                                                "계속",
                                                save);
                                    else save.run();
                                });
                    }
                    p.action(
                            "지금 최적화",
                            () ->
                                    Page.confirm(
                                            a,
                                            "선택한 정책에 따라 정리와 최적화를 실행할까요?",
                                            "실행",
                                            () ->
                                                    p.save(
                                                            () ->
                                                                    api.post(
                                                                            L + "/optimization",
                                                                            obj(
                                                                                    "request_id",
                                                                                    uid())),
                                                            x -> {
                                                                p.close();
                                                                a.notice("최적화 요청을 접수했습니다.");
                                                            })));
                });
    }

    void sdk() {
        Page p = new Page(a, "Gateway SDK");
        p.load(
                () -> api.get(L + "/sdk"),
                r -> {
                    List<JSONObject> builtins = new ArrayList<>();
                    LinkedHashSet<String> namespaces = new LinkedHashSet<>();
                    namespaces.add("전체");
                    for (JSONObject item : rows(r, "items")) {
                        if (!"builtin".equals(str(item, "kind"))) continue;
                        builtins.add(item);
                        String[] parts = str(item, "name").split("\\.");
                        namespaces.add(parts.length >= 3 ? parts[1] : "core");
                    }
                    EditText search = p.input("", "", 80);
                    search.setHint("SDK 함수 검색 (예: gateway.file)…");
                    HorizontalScrollView scroller = new HorizontalScrollView(a);
                    scroller.setHorizontalScrollBarEnabled(false);
                    LinearLayout pills = new LinearLayout(a);
                    pills.setOrientation(LinearLayout.HORIZONTAL);
                    scroller.addView(pills, new ViewGroup.LayoutParams(-2, -2));
                    LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
                    slp.topMargin = p.t.dp(12);
                    slp.bottomMargin = p.t.dp(14);
                    p.body.addView(scroller, slp);
                    LinearLayout listHost = p.add(R.layout.item_vertical);
                    String[] activeNs = {"전체"};
                    List<Button> pillBtns = new ArrayList<>();
                    Runnable renderList =
                            () -> {
                                listHost.removeAllViews();
                                String q = search.getText().toString().trim().toLowerCase(Locale.ROOT);
                                List<JSONObject> filtered = new ArrayList<>();
                                for (JSONObject item : builtins) {
                                    String name = str(item, "name");
                                    String[] parts = name.split("\\.");
                                    String ns = parts.length >= 3 ? parts[1] : "core";
                                    if (!"전체".equals(activeNs[0]) && !ns.equals(activeNs[0]))
                                        continue;
                                    if (!q.isEmpty()
                                            && !name.toLowerCase(Locale.ROOT).contains(q)
                                            && !str(item, "description")
                                                    .toLowerCase(Locale.ROOT)
                                                    .contains(q)) continue;
                                    filtered.add(item);
                                }
                                if (filtered.isEmpty()) {
                                    LinearLayout empty = p.card(listHost);
                                    empty.setGravity(Gravity.CENTER_HORIZONTAL);
                                    TextView msg = new TextView(a);
                                    msg.setTag("muted");
                                    msg.setText("일치하는 SDK 함수가 없습니다.");
                                    empty.addView(msg);
                                    p.t.paint(empty);
                                    return;
                                }
                                LinearLayout card = p.cardList(listHost);
                                for (JSONObject item : filtered) {
                                    String name = str(item, "name");
                                    View row =
                                            p.cardRow(
                                                    card,
                                                    name,
                                                    "",
                                                    "",
                                                    false,
                                                    () -> {
                                                        Page info = new Page(a, name);
                                                        LinearLayout detailCard = info.card();
                                                        TextView desc = new TextView(a);
                                                        desc.setText(str(item, "description"));
                                                        detailCard.addView(desc);
                                                        for (String key :
                                                                new String[] {
                                                                    "channels",
                                                                    "scope",
                                                                    "policy",
                                                                    "contract"
                                                                }) {
                                                            if (item.has(key)) {
                                                                TextView extra = new TextView(a);
                                                                extra.setTag("muted");
                                                                extra.setText(str(item, key));
                                                                extra.setPadding(0, p.t.dp(6), 0, 0);
                                                                detailCard.addView(extra);
                                                            }
                                                        }
                                                        if (item.has("first_use")) {
                                                            TextView firstUse = new TextView(a);
                                                            firstUse.setTag("muted");
                                                            firstUse.setText(
                                                                    item.optBoolean("first_use")
                                                                            ? "최초 실행 확인 대상입니다."
                                                                            : "최초 실행 확인 대상이 아닙니다.");
                                                            firstUse.setPadding(0, p.t.dp(6), 0, 0);
                                                            detailCard.addView(firstUse);
                                                        }
                                                        info.t.paint(detailCard);
                                                    });
                                    TextView lbl = row.findViewById(R.id.label);
                                    lbl.setTypeface(android.graphics.Typeface.MONOSPACE);
                                }
                            };
                    int idx = 0;
                    for (String ns : namespaces) {
                        Button btn =
                                (Button)
                                        a.getLayoutInflater()
                                                .inflate(R.layout.item_tab, pills, false);
                        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
                        if (idx++ > 0) lp.setMarginStart(p.t.dp(6));
                        pills.addView(btn, lp);
                        btn.setText(ns);
                        p.t.paint(btn);
                        pillBtns.add(btn);
                        btn.setOnClickListener(
                                v -> {
                                    activeNs[0] = ns;
                                    for (Button b : pillBtns) {
                                        boolean on = b == btn;
                                        b.setSelected(on);
                                        b.setTextColor(on ? p.t.primaryContrast : p.t.textMuted);
                                        b.setBackground(
                                                on
                                                        ? p.t.pill(p.t.primary, 0)
                                                        : p.t.pill(p.t.bgSurface, p.t.border));
                                    }
                                    renderList.run();
                                });
                    }
                    search.addTextChangedListener(
                            new android.text.TextWatcher() {
                                public void beforeTextChanged(
                                        CharSequence s, int a1, int b1, int c1) {}

                                public void onTextChanged(
                                        CharSequence s, int a1, int b1, int c1) {
                                    renderList.run();
                                }

                                public void afterTextChanged(android.text.Editable s) {}
                            });
                    if (!pillBtns.isEmpty()) pillBtns.get(0).performClick();
                    else renderList.run();
                });
    }

    void vault() {
        Page p = new Page(a, "Secret 및 Key");
        LinearLayout card = p.cardList();
        for (VaultSettings.Section section : VaultSettings.Section.values())
            p.cardRow(card, section.title, () -> new VaultSettings(a, section).load());
    }

    void runner() {
        Page p = new Page(a, "Task Runner");
        LinearLayout card = p.cardList();
        p.cardRow(card, "상태 보기", () -> runnerStatus(new Page(a, "상태 보기")));
        for (boolean usage : new boolean[] {false, true})
            p.cardRow(
                    card,
                    usage ? "폴더별 용량" : "파일 탐색기",
                    () -> {
                        Page channels = new Page(a, "접속 채널");
                        LinearLayout chCard = channels.cardList();
                        for (String key : new String[] {"general", "instant"})
                            channels.cardRow(
                                    chCard,
                                    key.equals("general") ? "일반 대화" : "Instant",
                                    () -> {
                                        if (!usage) files(key, "", 0);
                                        else {
                                            Page d = new Page(a, "폴더별 용량");
                                            d.load(
                                                    () ->
                                                            api.post(
                                                                    RPATH + "files",
                                                                    obj(
                                                                            "action", "usage",
                                                                            "channel", key)),
                                                    r -> {
                                                        JSONObject groups = child(r, "groups");
                                                        LinearLayout gCard = d.cardList();
                                                        for (Iterator<String> iter = groups.keys();
                                                                iter.hasNext(); ) {
                                                            String folder = iter.next();
                                                            d.cardRow(
                                                                    gCard,
                                                                    folder,
                                                                    groups.optLong(folder) + " B",
                                                                    "",
                                                                    false,
                                                                    () -> files(key, folder, 0));
                                                        }
                                                    });
                                        }
                                    });
                    });
    }

    void runnerStatus(Page p) {
        new RunnerMonitor(p, false);
    }

    void files(String channel, String path, int offset) {
        Page p = new Page(a, "/workspace/" + path);
        p.load(
                () ->
                        api.get(
                                RPATH
                                        + "files?channel="
                                        + channel
                                        + "&path="
                                        + Uri.encode(path)
                                        + "&offset="
                                        + offset),
                r -> {
                    p.text(
                            r.optInt("count")
                                    + "개 · "
                                    + (r.optBoolean("manage") ? "관리 가능" : "목록 조회 전용"));
                    for (JSONObject f : rows(r, "files")) {
                        String name = str(f, "name");
                        boolean folder = f.optBoolean("directory");
                        if (folder) p.row(name + "/", () -> files(channel, str(f, "path"), 0));
                        else
                            p.row(
                                    name,
                                    str(f, "size") + " B",
                                    !r.optBoolean("manage")
                                            ? null
                                            : () -> {
                                                Page detail = new Page(a, name);
                                                JSONObject ref = pick(f, "path token trash");
                                                detail.row(
                                                        "다운로드",
                                                        () ->
                                                                detail.save(
                                                                        () ->
                                                                                api.post(
                                                                                        RPATH
                                                                                                + "files",
                                                                                        obj(
                                                                                                "action",
                                                                                                "download",
                                                                                                "channel",
                                                                                                channel,
                                                                                                "item",
                                                                                                ref)),
                                                                        url ->
                                                                                a.media.download(
                                                                                        str(
                                                                                                url,
                                                                                                "url"),
                                                                                        name,
                                                                                        false)));
                                                if (f.optLong("size") <= 1048576)
                                                    detail.row(
                                                            "텍스트 수정",
                                                            () ->
                                                                    detail.save(
                                                                            () -> {
                                                                                JSONObject read =
                                                                                        api.post(
                                                                                                RPATH
                                                                                                        + "files",
                                                                                                obj(
                                                                                                        "action",
                                                                                                        "read",
                                                                                                        "channel",
                                                                                                        channel,
                                                                                                        "item",
                                                                                                        ref));
                                                                                return java.nio
                                                                                        .charset
                                                                                        .StandardCharsets
                                                                                        .UTF_8
                                                                                        .newDecoder()
                                                                                        .decode(
                                                                                                java
                                                                                                        .nio
                                                                                                        .ByteBuffer
                                                                                                        .wrap(
                                                                                                                android
                                                                                                                        .util
                                                                                                                        .Base64
                                                                                                                        .decode(
                                                                                                                                read
                                                                                                                                        .getString(
                                                                                                                                                "content"),
                                                                                                                                0)))
                                                                                        .toString();
                                                                            },
                                                                            s ->
                                                                                    Page.edit(
                                                                                            a,
                                                                                            name,
                                                                                            s,
                                                                                            1048576,
                                                                                            (editor,
                                                                                                    value) ->
                                                                                                    editor
                                                                                                            .save(
                                                                                                                    () ->
                                                                                                                            api
                                                                                                                                    .post(
                                                                                                                                            RPATH
                                                                                                                                                    + "files",
                                                                                                                                            obj(
                                                                                                                                                    "action",
                                                                                                                                                    "edit",
                                                                                                                                                    "channel",
                                                                                                                                                    channel,
                                                                                                                                                    "item",
                                                                                                                                                    ref,
                                                                                                                                                    "content",
                                                                                                                                                    value)),
                                                                                                                    x -> {
                                                                                                                        editor
                                                                                                                                .close();
                                                                                                                        detail
                                                                                                                                .close();
                                                                                                                        p
                                                                                                                                .close();
                                                                                                                        files(
                                                                                                                                channel,
                                                                                                                                path,
                                                                                                                                offset);
                                                                                                                    }))));
                                            });
                    }
                    if (offset + 100 < r.optInt("count"))
                        p.row("다음 목록", () -> files(channel, path, offset + 100));
                });
    }

    void slots() {
        new RunnerMonitor(new Page(a, "Tool Runner"), true);
    }
}
