package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.net.Uri;
import android.text.*;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.time.Instant;
import java.util.*;

final class SkillLibrary {
    final Tools tools;
    final MainActivity a;
    final Page p;
    final Gateway api;
    final List<String> names =
            Arrays.asList("내 스킬", "실행 도구", "세션 스킬", "공용 도구", "설치 관리", "검증 및 최적화", "기본 설정");
    int tab, kind, scope, state, sort, group;
    String search = "";
    boolean selecting;
    final Set<String> selected = new LinkedHashSet<>();
    Runnable redraw;
    JSONObject report;
    final Map<String, JSONObject> diagnostics = new HashMap<>();
    final List<String> channels = new ArrayList<>(), channelNames = new ArrayList<>();
    final List<Entry> entries = new ArrayList<>();

    SkillLibrary(Tools tools, Page p) {
        this.tools = tools;
        a = tools.a;
        this.p = p;
        api = tools.api;
    }

    void open() {
        p.tabs(names, this::show);
    }

    void show(int page) {
        tab = page;
        report = null;
        selecting = false;
        selected.clear();
        redraw = null;
        switch (tab) {
            case 0 -> tools.skills(p);
            case 1, 5 -> loadReport();
            case 2 -> sessions();
            case 3 -> shared();
            case 4 -> {
                p.clear();
                p.bar("설치 관리", () -> show(4), null);
                p.row("도구 설치 기록", () -> tools.catalog("도구 설치 기록", "/proposals", "proposals"));
                p.row("승인된 패키지", () -> tools.catalog("승인된 패키지", "/packages", "items"));
            }
            case 6 -> tools.defaults(p);
        }
    }

    void sessions() {
        p.load(
                () -> api.get(L + "/sessions"),
                data -> {
                    p.bar("세션 스킬", this::sessions, null);
                    Map<String, List<JSONObject>> groups = new LinkedHashMap<>();
                    for (JSONObject item : rows(data, "items")) {
                        String id =
                                str(item, "session_id")
                                        + "/"
                                        + str(item, "skill_id", str(item, "tool_id"));
                        groups.computeIfAbsent(id, k -> new ArrayList<>()).add(item);
                    }
                    if (groups.isEmpty()) p.text("조회할 수 있는 세션 스킬이 없습니다.");
                    else p.text("원래 대화에서만 사용합니다.").setTextColor(p.t.muted);
                    for (List<JSONObject> items : groups.values()) {
                        JSONObject first = items.get(0);
                        String name = str(first, "skill_name", str(first, "name"));
                        String channel =
                                str(first, "channel").equals("instant") ? "Instant" : "일반 대화";
                        p.row(
                                name,
                                channel + " · " + str(first, "title") + " · " + items.size() + "개",
                                () -> {
                                    Page detail = new Page(a, name);
                                    for (JSONObject item : items) {
                                        detail.heading(str(item, "name"));
                                        detail.text(str(item, "description"));
                                        detail.text("버전 · " + str(item, "version"));
                                        detail.text(
                                                str(item, "last").isEmpty()
                                                        ? "사용 기록 없음"
                                                        : "최근 사용 "
                                                                + Transcript.time(
                                                                        str(item, "last")));
                                    }
                                });
                    }
                });
    }

    void shared() {
        p.load(
                () -> api.get(L + "/shares"),
                data -> {
                    p.bar("서버 공용 도구 · " + arr(data, "items").length() + "개", this::shared, null);
                    p.text("공개된 도구는 가져온 뒤 검토하고 설치할 수 있습니다.").setTextColor(p.t.muted);
                    for (JSONObject item : rows(data, "items")) {
                        String version = str(item, "version");
                        boolean approved = item.optBoolean("approved");
                        p.row(
                                str(item, "name"),
                                version.substring(0, Math.min(12, version.length()))
                                        + " · "
                                        + (approved ? "공개" : "검토 대기"),
                                () -> {
                                    Page details = new Page(a, str(item, "name"));
                                    details.text("버전 · " + version);
                                    if (!approved) {
                                        details.text("검토 대기 중입니다.");
                                        return;
                                    }
                                    details.action(
                                            "가져오기 및 검토",
                                            () ->
                                                    details.save(
                                                            () -> {
                                                                JSONObject skills =
                                                                        api.get(Tools.SK);
                                                                JSONObject preview =
                                                                        api.put(
                                                                                L
                                                                                        + "/shares?id="
                                                                                        + Uri
                                                                                                .encode(
                                                                                                        str(
                                                                                                                item,
                                                                                                                "id"))
                                                                                        + "&action=import",
                                                                                null);
                                                                return new JSONObject[] {
                                                                    skills,
                                                                    api.post(Tools.SK, preview)
                                                                };
                                                            },
                                                            result -> {
                                                                details.close();
                                                                p.tabButtons.get(0).performClick();
                                                                tools.install(
                                                                        p, result[0], result[1]);
                                                            }));
                                });
                    }
                });
    }

    void loadReport() {
        report = null;
        selected.clear();
        selecting = false;
        p.load(
                () -> api.get(L),
                data -> {
                    report = data;
                    channels.clear();
                    channelNames.clear();
                    channels.addAll(Arrays.asList("", "general", "instant"));
                    channelNames.addAll(Arrays.asList("전체 채널", "일반 대화", "Instant"));
                    for (JSONObject s : rows(data, "services")) {
                        channels.add("service:" + str(s, "registration_id"));
                        channelNames.add(str(s, "name"));
                    }
                    if (scope >= channels.size()) scope = 0;
                    readDiagnostics(child(data, "diagnostics"));
                    if (tab == 1) list();
                    else health();
                });
    }

    void readDiagnostics(JSONObject data) {
        diagnostics.clear();
        for (JSONObject item : rows(data, "items")) diagnostics.put(str(item, "tool_id"), item);
        entries.clear();
        for (JSONObject tool : rows(report, "tools")) entries.add(new Entry(tool));
    }

    final class Entry {
        final JSONObject tool, rule;
        final String name, id, kind, group, query;
        final List<String> scopes = new ArrayList<>(), labels = new ArrayList<>();
        String status;
        int state;

        Entry(JSONObject tool) {
            this.tool = tool;
            id = str(tool, "id");
            name = str(tool, "name");
            kind = str(tool, "kind");
            rule = child(child(child(report, "configuration"), "rules"), id);
            group =
                    kind.equals("native")
                            ? "Gateway 내장"
                            : (kind.equals("mcp") ? "MCP · " : "스킬 · ") + str(tool, "source");
            if (kind.equals("native")) scopes.addAll(Arrays.asList("general", "instant"));
            else if (tool.optBoolean("general_allowed")) {
                JSONArray links = arr(rule, "links");
                for (int i = 0; i < links.length(); i++) scopes.add(links.optString(i));
            }
            boolean issue = false;
            for (JSONObject binding : rows(tool, "bindings")) {
                scopes.add("service:" + str(binding, "registration_id"));
                for (String flag : new String[] {"matched", "enabled", "runner_configured"})
                    if (!binding.optBoolean(flag, true)) issue = true;
            }
            if (kind.equals("native") && name.matches("ubuntu_runner_shell|report_progress"))
                for (int i = 3; i < channels.size(); i++) scopes.add(channels.get(i));
            boolean disabled = scopes.isEmpty() ? str(rule, "key").equals("disabled") : true;
            for (String scope : scopes) {
                int index = channels.indexOf(scope);
                labels.add(index < 0 ? "서비스" : channelNames.get(index));
                String mode =
                        scope.startsWith("service:")
                                ? str(child(rule, "services"), scope.substring(8), "inherit")
                                : str(rule, scope, "inherit");
                if (mode.equals("inherit")) mode = str(rule, "key", "always");
                if (scope.startsWith("service:")
                        && kind.equals("script")
                        && !report.optBoolean("service_enabled", true)) mode = "disabled";
                if (!mode.equals("disabled")) disabled = false;
            }
            JSONObject d = diagnostics.get(id);
            if (!str(d, "version").equals(str(tool, "version"))) d = null;
            String check = str(child(tool, "check"), "status"), result = str(d, "status");
            state = 3;
            status = "미검증";
            if (result.matches("passed|declared") || d == null && check.equals("verified")) {
                state = 1;
                status = result.equals("declared") ? "등록 확인" : "모의 검증 통과";
            }
            if (check.equals("pending") || result.equals("running")) {
                state = 3;
                status = result.equals("running") ? "검증 중" : "검증 대기";
            }
            if (!kind.equals("native") && scopes.isEmpty()) {
                state = 2;
                status = "연결 없음";
            }
            if (issue || result.equals("blocked")) {
                state = 2;
                status = "연결·권한 확인";
            }
            if (child(tool, "execution").optBoolean("review")
                    || child(tool, "accounts").optBoolean("review")) {
                state = 2;
                status = "재승인 필요";
            }
            if (result.equals("failed") || check.equals("failed")) {
                state = 2;
                status = "검증 실패";
            }
            if (disabled) {
                state = 4;
                status = "비활성화";
            }
            query =
                    (name
                                    + " "
                                    + id
                                    + " "
                                    + group
                                    + " "
                                    + str(tool, "description")
                                    + " "
                                    + str(tool, "bindings")
                                    + " "
                                    + labels)
                            .toLowerCase(Locale.ROOT);
        }

        double score() {
            if (sort == 1)
                try {
                    return Instant.parse(str(child(tool, "stats"), "last")).getEpochSecond();
                } catch (Exception ignored) {
                }
            return sort == 2
                    ? child(tool, "stats").optDouble("calls", 0)
                    : sort == 3 ? tool.optDouble("installed", 0) : 0;
        }

        boolean matches() {
            return query.contains(search.trim().toLowerCase(Locale.ROOT))
                    && (SkillLibrary.this.kind == 0
                            || Arrays.asList("", "native", "script", "mcp")
                                    .get(SkillLibrary.this.kind)
                                    .equals(kind))
                    && (scope == 0 || scopes.contains(channels.get(scope)))
                    && (SkillLibrary.this.state == 0 || state == SkillLibrary.this.state);
        }
    }

    void list() {
        p.bar("실행 도구", this::loadReport, null);
        LinearLayout buttons = p.add(R.layout.item_horizontal);
        Button select =
                p.action(
                        buttons,
                        "선택",
                        () -> {
                            selecting = !selecting;
                            selected.clear();
                            redraw.run();
                        });
        p.action(buttons, "전체 검증", () -> verify(obj()));
        EditText input = p.input("", search, 120);
        input.setSingleLine();
        input.setHint("도구, 기능, 스킬, 서비스 검색");
        input.setContentDescription(input.getHint());
        View toggle = p.row("필터 및 정렬", () -> {});
        int first = p.body.getChildCount();
        p.select(
                "분류",
                Arrays.asList("전체 분류", "Gateway 내장", "스킬", "MCP"),
                kind,
                i -> {
                    kind = i;
                    redraw.run();
                });
        p.select(
                "연결 채널",
                channelNames,
                scope,
                i -> {
                    scope = i;
                    redraw.run();
                });
        p.select(
                "상태",
                Arrays.asList("전체 상태", "검증·등록 확인", "확인 필요", "미검증·대기", "비활성화"),
                state,
                i -> {
                    state = i;
                    redraw.run();
                });
        p.select(
                "정렬",
                Arrays.asList("이름순", "최근 사용순", "사용 빈도순", "최근 설치순"),
                sort,
                i -> {
                    sort = i;
                    redraw.run();
                });
        p.select(
                "보기",
                Arrays.asList("전체 목록", "출처별 묶음"),
                group,
                i -> {
                    group = i;
                    redraw.run();
                });
        p.action(
                p.body,
                "필터 및 정렬 초기화",
                () -> {
                    kind = scope = state = sort = group = 0;
                    search = "";
                    p.clear();
                    list();
                });
        int last = p.body.getChildCount();
        for (int i = first; i < last; i++) p.body.getChildAt(i).setVisibility(View.GONE);
        toggle.setOnClickListener(
                v -> {
                    boolean open = p.body.getChildAt(first).getVisibility() != View.VISIBLE;
                    for (int i = first; i < last; i++)
                        p.body.getChildAt(i).setVisibility(open ? View.VISIBLE : View.GONE);
                    toggle.findViewById(R.id.chevron).setRotation(open ? 90 : 0);
                });
        TextView count = p.text("");
        int start = p.body.getChildCount();
        redraw =
                () -> {
                    select.setText(selecting ? "선택 해제" : "선택");
                    p.body.removeViews(start, p.body.getChildCount() - start);
                    p.footer.removeAllViews();
                    List<Entry> matching = new ArrayList<>();
                    int attention = 0;
                    Set<String> ids = new HashSet<>();
                    for (Entry e : entries)
                        if (e.matches()) {
                            matching.add(e);
                            if (e.state == 2) attention++;
                            if (e.tool.optBoolean("configurable")) ids.add(e.id);
                        }
                    selected.retainAll(ids);
                    java.text.Collator ko = java.text.Collator.getInstance(Locale.KOREA);
                    matching.sort(
                            (x, y) -> {
                                int byGroup = group == 0 ? 0 : ko.compare(x.group, y.group);
                                if (byGroup != 0) return byGroup;
                                int score = Double.compare(y.score(), x.score());
                                return score != 0 ? score : ko.compare(x.name, y.name);
                            });
                    count.setText(
                            a.getString(
                                    R.string.tools_count,
                                    matching.size(),
                                    report.optInt("skill_count"),
                                    attention));
                    if (matching.isEmpty()) p.text("검색 결과가 없습니다.");
                    if (selecting) {
                        p.check(
                                "검색 결과 선택",
                                !ids.isEmpty() && selected.containsAll(ids),
                                on -> {
                                    selected.clear();
                                    if (on) selected.addAll(ids);
                                    redraw.run();
                                });
                        batch();
                    }
                    String previous = "";
                    for (Entry entry : matching) {
                        if (group == 1 && !previous.equals(entry.group)) {
                            previous = entry.group;
                            p.heading(previous);
                        }
                        if (selecting && ids.contains(entry.id))
                            p.check(
                                    entry.name + " · " + entry.status,
                                    selected.contains(entry.id),
                                    on -> {
                                        if (on) selected.add(entry.id);
                                        else selected.remove(entry.id);
                                        batch();
                                    });
                        else
                            p.row(
                                    entry.name,
                                    entry.group
                                            + " · "
                                            + entry.status
                                            + (entry.labels.isEmpty()
                                                    ? ""
                                                    : "\n" + String.join(", ", entry.labels)),
                                    () -> tools.tool(entry.tool, report));
                    }
                };
        input.addTextChangedListener(
                new TextWatcher() {
                    public void onTextChanged(CharSequence s, int start, int before, int count) {
                        if (tab == 1) {
                            search = s.toString();
                            redraw.run();
                        }
                    }

                    public void beforeTextChanged(
                            CharSequence s, int start, int count, int after) {}

                    public void afterTextChanged(Editable text) {}
                });
        redraw.run();
        poll(child(report, "diagnostics"));
    }

    void batch() {
        p.footer.removeAllViews();
        Button summary =
                p.action(
                        "선택한 도구 " + selected.size() + "개",
                        () -> {
                            Page actions = new Page(a, "선택한 도구 " + selected.size() + "개");
                            actions.compact();
                            JSONArray targets = new JSONArray();
                            for (Entry e : entries)
                                if (selected.contains(e.id))
                                    targets.put(
                                            obj(
                                                    "tool_id",
                                                    e.id,
                                                    "version",
                                                    str(e.tool, "version")));
                            actions.row(
                                    "검증",
                                    () -> {
                                        actions.close();
                                        verify(obj("targets", targets));
                                    });
                            String[] mode = {"always"};
                            actions.select(
                                    "키 기본값",
                                    Arrays.asList("항상 로드", "필요시 사용", "비활성화"),
                                    0,
                                    i ->
                                            mode[0] =
                                                    new String[] {"always", "on_demand", "disabled"}
                                                            [i]);
                            actions.row("선택 적용", () -> apply(actions, mode[0], false));
                            actions.row("모두 비활성화", () -> apply(actions, "disabled", true));
                        });
        summary.setEnabled(!selected.isEmpty() && selected.size() <= 512);
    }

    void apply(Page actions, String mode, boolean disable) {
        Page.confirm(
                a,
                selected.size()
                        + "개 도구의 "
                        + (disable
                                ? "모든 채널과 키 기본값을 비활성화합니다. 관련 예약과 카드에 영향을 줄 수 있습니다."
                                : "키 기본값을 변경합니다."),
                "적용",
                () -> {
                    actions.save(
                            () -> {
                                JSONObject edits = obj();
                                for (Entry e : entries)
                                    if (selected.contains(e.id)) {
                                        JSONObject rule =
                                                new JSONObject(e.rule.toString()).put("key", mode);
                                        if (disable) {
                                            rule.put("general", "disabled")
                                                    .put("instant", "disabled");
                                            JSONObject services = child(rule, "services");
                                            for (Iterator<String> keys = services.keys();
                                                    keys.hasNext(); )
                                                services.put(keys.next(), "disabled");
                                        }
                                        edits.put(e.id, rule);
                                    }
                                return api.put(
                                        L + "/rules",
                                        obj(
                                                "edits",
                                                edits,
                                                "revision",
                                                child(report, "configuration").get("revision")));
                            },
                            result -> {
                                actions.close();
                                show(1);
                            });
                });
    }

    void verify(JSONObject body) {
        p.save(() -> api.post(L + "/diagnostics", body), r -> show(tab));
    }

    void poll(JSONObject data) {
        if (!data.optBoolean("running")) return;
        JSONObject snapshot = report;
        int active = tab;
        p.a.ui.postDelayed(
                () -> {
                    if (!p.open() || report != snapshot || active != tab || p.saving) return;
                    a.run(
                            () -> api.get(L + "/diagnostics"),
                            result -> {
                                if (!p.open() || report != snapshot || active != tab || p.saving)
                                    return;
                                readDiagnostics(result);
                                if (tab == 1) redraw.run();
                                else {
                                    p.clear();
                                    renderHealth();
                                }
                                poll(result);
                            });
                },
                1200);
    }

    void health() {
        renderHealth();
        poll(child(report, "diagnostics"));
    }

    void renderHealth() {
        p.bar("검증 및 최적화", this::loadReport, null);
        p.action(p.body, "전체 검증", () -> verify(obj()));
        for (JSONObject issue : rows(report, "issues"))
            p.text(str(issue, "code") + " · " + str(issue, "skill_id")).setTextColor(p.t.red);
        Map<String, Integer> versions = new HashMap<>();
        for (Entry entry : entries)
            if (entry.kind.equals("script"))
                versions.merge(str(entry.tool, "version"), 1, Integer::sum);
        for (int i = 0; i < 3; i++) {
            List<Entry> found = new ArrayList<>();
            for (Entry e : entries)
                if (i == 0
                        ? e.state == 2
                        : e.kind.equals("script")
                                && (i == 1
                                        ? e.tool.optLong("updated") > 0
                                                && Math.max(e.tool.optDouble("updated"), last(e))
                                                        < System.currentTimeMillis() / 1000.
                                                                - 90 * 86400
                                        : versions.getOrDefault(str(e.tool, "version"), 0) > 1))
                    found.add(e);
            String name = new String[] {"연결·권한 및 검증 확인", "90일 미사용", "동일 버전 중복"}[i];
            p.row(
                    name + " · " + found.size() + "개",
                    () -> {
                        Page panel = new Page(a, name);
                        if (found.isEmpty()) panel.text("항목이 없습니다.");
                        for (Entry e : found)
                            panel.row(e.name, e.status, () -> tools.tool(e.tool, report));
                    });
        }
        p.row("검증 결과", () -> tools.catalog("검증 결과", "/diagnostics", "items"));
        p.row("스킬 최적화", () -> tools.optimization(new Page(a, "스킬 최적화")));
    }

    static double last(Entry entry) {
        try {
            return Instant.parse(str(child(entry.tool, "stats"), "last")).getEpochSecond();
        } catch (Exception e) {
            return 0;
        }
    }
}
