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
        p.row("내 스킬", () -> skills(new Page(a, "내 스킬")));
        p.row("실행 도구", this::tools);
        p.row("세션 스킬", () -> catalog("세션 스킬", "/sessions", "items"));
        p.row("공용 도구", () -> catalog("공용 도구", "/shares", "items"));
        p.row(
                "설치 관리",
                () -> {
                    Page info = new Page(a, "설치 관리");
                    info.row("도구 설치 기록", () -> catalog("도구 설치 기록", "/proposals", "proposals"));
                    info.row("승인된 패키지", () -> catalog("승인된 패키지", "/packages", "items"));
                });
        p.row(
                "검증 및 최적화",
                () -> {
                    Page panel = new Page(a, "검증 및 최적화");
                    panel.row("검증 결과", () -> catalog("검증 결과", "/diagnostics", "items"));
                    panel.row("스킬 최적화", () -> optimization(new Page(a, "스킬 최적화")));
                });
        p.row(
                "기본 설정",
                () -> {
                    Page options = new Page(a, "기본 설정");
                    options.load(
                            () -> api.get(L),
                            report -> {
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
                                                        r -> options.close()));
                                options.heading("도구 최초 실행 승인");
                                JSONArray choices = arr(report, "sdk_choices");
                                Set<String> picked = new LinkedHashSet<>();
                                JSONArray first = arr(report, "first_use");
                                for (int i = 0; i < first.length(); i++)
                                    picked.add(first.optString(i));
                                for (int i = 0; i < choices.length(); i++) {
                                    String key = choices.optString(i);
                                    options.check(
                                            key,
                                            picked.contains(key),
                                            on -> {
                                                if (on) picked.add(key);
                                                else picked.remove(key);
                                                options.save(
                                                        () ->
                                                                api.put(
                                                                        L + "/first-use",
                                                                        new JSONArray(picked)),
                                                        r -> a.notice("저장했습니다."));
                                            });
                                }
                            });
                });
    }

    void skills(Page p) {
        p.load(
                () -> api.get(SK),
                data -> {
                    JSONArray skills = arr(data, "skills");
                    p.row("＋ 새 스킬 작성", () -> skill(p, data, -1));
                    p.row(
                            "파일에서 가져오기",
                            () -> {
                                Page pick = new Page(a, "스킬 가져오기");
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
                    for (int i = 0; i < skills.length(); i++) {
                        int index = i;
                        JSONObject item = skills.optJSONObject(i);
                        String name = str(item, "name");
                        p.row(
                                name,
                                "파일 " + (1 + arr(item, "files").length()) + "개",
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

    void tools() {
        Page p = new Page(a, "실행 도구");
        p.load(
                () -> api.get(L),
                report -> {
                    EditText input = p.input("도구 검색", "", 120);
                    List<View> rows = new ArrayList<>();
                    List<String> search = new ArrayList<>();
                    for (JSONObject tool : rows(report, "tools")) {
                        String name = str(tool, "name"),
                                detail = str(tool, "description", str(tool, "source"));
                        rows.add(p.row(name, detail, () -> tool(tool, report)));
                        search.add((name + detail).toLowerCase(Locale.ROOT));
                    }
                    input.addTextChangedListener(
                            new android.text.TextWatcher() {
                                public void onTextChanged(
                                        CharSequence s, int start, int before, int count) {
                                    for (int i = 0; i < rows.size(); i++)
                                        rows.get(i)
                                                .setVisibility(
                                                        search.get(i)
                                                                        .contains(
                                                                                s.toString()
                                                                                        .toLowerCase(
                                                                                                Locale
                                                                                                        .ROOT))
                                                                ? View.VISIBLE
                                                                : View.GONE);
                                }

                                public void beforeTextChanged(
                                        CharSequence s, int st, int count, int after) {}

                                public void afterTextChanged(android.text.Editable s) {}
                            });
                });
    }

    void tool(JSONObject tool, JSONObject report) {
        Page p = new Page(a, str(tool, "name"));
        String id = str(tool, "id"), version = str(tool, "version");
        p.text(str(tool, "description"));
        p.text("버전 · " + version);
        p.text("사용 기능 · " + str(tool, "operations", "없음"));
        if (tool.optBoolean("configurable")) {
            JSONObject cfg = child(report, "configuration"), rule = child(child(cfg, "rules"), id);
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
                                                                                rule.toString()),
                                                                        obj(
                                                                                "key",
                                                                                modes.get(i)))))),
                                r -> {
                                    p.close();
                                    a.notice("저장했습니다.");
                                });
                    });
        }
        if (tool.has("execution") && tool.optJSONObject("execution") != null) {
            JSONObject ex = child(tool, "execution");
            List<String> codes = Arrays.asList("inherit", "auto", "conditional", "ask");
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
                                                                                    "stamp revision"
                                                                                        + " activation"
                                                                                        + " default"),
                                                                            obj(
                                                                                    "tool_id",
                                                                                    id,
                                                                                    "mode",
                                                                                    codes.get(i)))),
                                                    r -> p.close())));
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
                                    "현재 대화에서 이 도구를 실행할까요?\n" + str(tool, "name") + "\n" + raw,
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
        if ("script".equals(str(tool, "kind")))
            p.row("버전 관리", () -> catalog("버전 관리", "/history?tool_id=" + Uri.encode(id), "items"));
    }

    void catalog(String name, String path, String key) {
        Page p = new Page(a, name);
        p.load(
                () -> api.get(L + path),
                r -> {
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
                    for (JSONObject item : rows(r, "items"))
                        if ("builtin".equals(str(item, "kind")))
                            p.row(
                                    str(item, "name"),
                                    () -> {
                                        Page info = new Page(a, str(item, "name"));
                                        info.text(str(item, "description"));
                                        for (String key :
                                                new String[] {
                                                    "channels", "scope", "policy", "contract"
                                                }) if (item.has(key)) info.text(str(item, key));
                                        if (item.has("first_use"))
                                            info.text(
                                                    item.optBoolean("first_use")
                                                            ? "최초 실행 확인 대상입니다."
                                                            : "최초 실행 확인 대상이 아닙니다.");
                                    });
                });
    }

    void vault() {
        Page p = new Page(a, "Secret 및 Key");
        for (String title : new String[] {"비밀값 목록", "도구 연결 관리", "사용 현황"})
            p.row(
                    title,
                    () -> {
                        Page sub = new Page(a, title);
                        sub.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
                        sub.load(
                                () -> api.get(L + "/vault"),
                                r -> {
                                    if (title.equals("도구 연결 관리")) {
                                        for (JSONObject link : rows(r, "links")) {
                                            sub.row(
                                                    str(link, "target"),
                                                    str(link, "scope") + " · " + str(link, "mode"),
                                                    () ->
                                                            Page.confirm(
                                                                    a,
                                                                    "이 연결을 해제하면 연결된 예약이 보류될 수"
                                                                        + " 있습니다.",
                                                                    "연결 해제",
                                                                    () ->
                                                                            sub.save(
                                                                                    () ->
                                                                                            api
                                                                                                    .post(
                                                                                                            L
                                                                                                                    + "/vault",
                                                                                                            obj(
                                                                                                                    "action",
                                                                                                                    "detach",
                                                                                                                    "links",
                                                                                                                    new JSONArray()
                                                                                                                            .put(
                                                                                                                                    link
                                                                                                                                            .get(
                                                                                                                                                    "revision")),
                                                                                                                    "revision",
                                                                                                                    r
                                                                                                                            .get(
                                                                                                                                    "revision"))),
                                                                                    x ->
                                                                                            sub
                                                                                                    .close())));
                                        }
                                        if (arr(r, "links").length() == 0)
                                            sub.text("연결된 도구가 없습니다.");
                                    } else {
                                        boolean usage = title.equals("사용 현황");
                                        if (usage)
                                            sub.text(
                                                    "마지막 사용은 도구에 전달된 시각입니다. 인증 성공은 도구 결과에서 확인하세요.");
                                        else sub.row("＋ 비밀값 신규 등록", () -> account(sub, r, null));
                                        for (JSONObject item : rows(r, "items")) {
                                            String last =
                                                    item.optLong("last_use") == 0
                                                            ? "사용 기록 없음"
                                                            : new Date(
                                                                            item.optLong("last_use")
                                                                                    * 1000L)
                                                                    .toString();
                                            sub.row(
                                                    str(item, "label"),
                                                    usage ? last : str(item, "category"),
                                                    usage ? null : () -> account(sub, r, item));
                                        }
                                        if (usage)
                                            for (JSONObject s : rows(r, "schedules"))
                                                sub.text(
                                                        str(s, "title") + " · " + str(s, "status"));
                                    }
                                });
                    });
    }

    void account(Page parent, JSONObject data, JSONObject item) {
        Page p = new Page(a, "비밀값");
        p.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        EditText name = p.input("계정 별칭", str(item, "label"), 80);
        EditText category = p.input("카테고리", str(item, "category", "일반"), 48);
        JSONArray defs =
                item == null
                        ? new JSONArray()
                                .put(obj("id", "username", "kind", "username", "label", "사용자 이름"))
                                .put(obj("id", "password", "kind", "password", "label", "비밀번호"))
                        : arr(item, "fields");
        Map<String, EditText> values = Cards.fields(p, defs, true);
        p.text("기존 값은 표시하지 않습니다. 변경하면 연결을 다시 확인해야 하며 예약이 보류될 수 있습니다.");
        if (item != null)
            p.action(
                    "삭제",
                    () ->
                            Page.confirm(
                                    a,
                                    "연결된 도구와 예약에 영향을 줍니다. 계정을 삭제할까요?",
                                    "삭제",
                                    () ->
                                            p.save(
                                                    () ->
                                                            api.post(
                                                                    L + "/vault",
                                                                    obj(
                                                                            "revision",
                                                                            data.get("revision"),
                                                                            "action",
                                                                            "delete",
                                                                            "item",
                                                                            item.get("id"),
                                                                            "confirm",
                                                                            true)),
                                                    r -> {
                                                        p.close();
                                                        parent.close();
                                                    })));
        p.action(
                "저장",
                () -> {
                    JSONObject body =
                            obj(
                                    "action",
                                    item == null ? "create" : "replace",
                                    "label",
                                    name.getText().toString(),
                                    "category",
                                    category.getText().toString(),
                                    "values",
                                    Cards.values(values, true),
                                    "revision",
                                    data.opt("revision"));
                    p.save(
                            () -> {
                                if (item == null) {
                                    JSONArray fields = new JSONArray();
                                    for (JSONObject f : rows(defs)) fields.put(pick(f, "id kind"));
                                    body.put("fields", fields);
                                } else body.put("item", item.get("id")).put("confirm", true);
                                return api.post(L + "/vault", body);
                            },
                            r -> {
                                p.close();
                                parent.close();
                                a.notice("저장했습니다.");
                            });
                });
    }

    void runner() {
        Page p = new Page(a, "Task Runner");
        p.row("상태 보기", () -> runnerStatus(new Page(a, "Ubuntu Runner 저장공간")));
        for (boolean usage : new boolean[] {false, true})
            p.row(
                    usage ? "폴더별 용량" : "파일 탐색기",
                    () -> {
                        Page channels = new Page(a, "접속 채널");
                        for (String key : new String[] {"general", "instant"})
                            channels.row(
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
                                                        for (Iterator<String> iter = groups.keys();
                                                                iter.hasNext(); ) {
                                                            String folder = iter.next();
                                                            d.row(
                                                                    folder,
                                                                    groups.optLong(folder) + " B",
                                                                    () -> files(key, folder, 0));
                                                        }
                                                    });
                                        }
                                    });
                    });
    }

    void runnerStatus(Page p) {
        p.load(
                () -> api.get(RPATH + "channels"),
                r -> {
                    p.text("연결하면 Plan 승인 전에도 셸 명령과 파일 변경을 별도 확인 없이 실행할 수 있습니다.");
                    for (String channel : new String[] {"general", "instant"}) {
                        p.check(
                                        channel.equals("general") ? "일반 대화" : "Instant",
                                        child(r, "channels").optBoolean(channel),
                                        on ->
                                                p.save(
                                                        () ->
                                                                api.put(
                                                                        RPATH + channel,
                                                                        obj("connected", on)),
                                                        x -> runnerStatus(p)))
                                .setEnabled(r.optBoolean("enabled"));
                    }
                    if (!r.optBoolean("enabled")) p.text("키 설정에서 Runner 사용을 허용하세요.");
                    else if (child(r, "channels").optBoolean("general")
                            || child(r, "channels").optBoolean("instant"))
                        a.run(
                                () -> api.get(RPATH + "storage"),
                                s -> {
                                    if (p.open()) {
                                        JSONObject cap = child(s, "capacity");
                                        p.text(
                                                "사용 중 "
                                                        + cap.optLong("used") / 1048576
                                                        + " MiB · 사용 가능 "
                                                        + cap.optLong("free") / 1048576
                                                        + " MiB");
                                    }
                                });
                });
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
        Page p = new Page(a, "Tool Runner");
        Runnable tick =
                new Runnable() {
                    public void run() {
                        if (!p.open()) return;
                        if (!a.foreground) {
                            a.ui.postDelayed(this, 10000);
                            return;
                        }
                        a.run(
                                () -> api.get(RPATH + "execution"),
                                r -> {
                                    if (!p.open()) return;
                                    p.clear();
                                    p.heading("공용 실행 슬롯");
                                    p.text(
                                            "사용 중 "
                                                    + r.optInt("occupied")
                                                    + " / "
                                                    + r.optInt("slots"));
                                    p.text(
                                            "내 대기 작업 "
                                                    + r.optInt("waiting")
                                                    + "건 · 최장 대기 "
                                                    + r.optLong("oldest_seconds")
                                                    + "초");
                                    p.text("10초마다 갱신");
                                    a.ui.postDelayed(this, 10000);
                                },
                                e -> {
                                    if (p.open()) {
                                        p.clear();
                                        p.text(a.error(e));
                                        p.row("다시 시도", this);
                                    }
                                });
                    }
                };
        tick.run();
    }
}
