package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.net.Uri;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;
import java.util.function.*;

final class Settings {
    final Chat c;
    final MainActivity a;
    final Gateway api;
    final Appearance t;
    final String managed = "/v1/managed-services";

    Settings(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
        t = a.theme;
    }

    void show() {
        Page p = new Page(a, "설정");
        p.page.findViewById(R.id.back).setVisibility(View.GONE);
        p.page.findViewById(R.id.pageTitle).setPadding(t.dp(16), 0, 0, 0);
        p.heading("세션 관리");
        p.row("일반 설정", () -> common(new Page(a, "일반 설정")));
        p.row("일반 & Instant 대화 세션", this::memory);
        p.row("예약 및 자동 메시지", () -> new Automation(c).menu());
        p.row("서비스 세션", this::services);
        p.heading("화면");
        p.row(
                "일반 옵션",
                () -> {
                    Page panel = new Page(a, "일반 옵션");
                    panel.slider(
                            "화면 글자 크기",
                            14,
                            22,
                            t.font,
                            " px",
                            false,
                            value -> saveSize("marui-font", value));
                    panel.text("손을 떼면 글자 크기가 적용되고 이 기기에 저장됩니다.");
                });
        p.row("테마", () -> themes(new Page(a, "테마")));
        p.row("채팅창", () -> cards(new Page(a, "채팅창")));
        Tools tools = new Tools(c);
        p.heading("Tool 및 Secret");
        p.row("스킬 라이브러리", tools::library);
        p.row("Secret 및 Key", tools::vault);
        p.row("Gateway SDK", tools::sdk);
        p.heading("실행환경 관리");
        p.row("Task Runner", tools::runner);
        p.row("Tool Runner", tools::slots);
        p.action(
                        p.body,
                        "로그아웃",
                        () -> Page.confirm(a, "이 기기의 저장 키와 앱 알림을 해제할까요?", "로그아웃", a::logout))
                .setTextColor(t.red);
    }

    void saveSize(String key, int value) {
        t.prefs.edit().putInt(key, value).apply();
        a.applyTheme();
    }

    void cards(Page p) {
        p.clear();
        p.slider(
                "대화창 카드 가로 최대 크기 비율",
                40,
                100,
                t.percent,
                "%",
                true,
                v -> saveSize("marui-chat-card-width", v));
        p.text("메시지 영역 기준입니다. 전체 화면에서는 너비 제한이 해제됩니다.");
        p.slider(
                "카드 글자 크기",
                12,
                24,
                t.cardFont,
                " px",
                true,
                v -> saveSize("marui-chat-card-font", v));
        p.action(
                p.body,
                "화면 글자 크기 따르기",
                () -> {
                    t.prefs.edit().remove("marui-chat-card-font").apply();
                    a.applyTheme();
                    cards(p);
                });
    }

    void themes(Page p) {
        p.clear();
        p.text("시스템 설정은 밝을 때 모노 스톤, 어두울 때 로즈우드 엠버를 적용합니다.");
        String selected = t.prefs.getString("marui-chat-theme", "auto");
        List<JSONObject> list = rows(t.labels, "themes");
        list.add(
                0,
                obj(
                        "id", "auto", "name", "시스템 설정", "mode", "auto", "accent", "#808088", "bg",
                        "#f4f4f5", "text", "#18181b"));
        String group = "auto";
        for (JSONObject item : list) {
            String mode = str(item, "mode"), id = str(item, "id");
            if (!mode.equals(group)) {
                p.heading(mode.equals("light") ? "라이트" : "다크");
                group = mode;
            }
            View v = p.add(R.layout.item_theme);
            TextView label = v.findViewById(R.id.label);
            label.setText(str(item, "name"));
            v.setBackground(t.shape(t.color(item, "bg"), 10, true));
            label.setTextColor(t.color(item, "text"));
            v.findViewById(R.id.swatch).setBackground(t.shape(t.color(item, "accent"), 18, false));
            TextView mark = v.findViewById(R.id.selected);
            mark.setText(selected.equals(id) ? "✓   " : "");
            mark.setTextColor(t.color(item, "accent"));
            v.setSelected(selected.equals(id));
            v.setOnClickListener(
                    x -> {
                        t.prefs.edit().putString("marui-chat-theme", id).apply();
                        a.applyTheme();
                        themes(p);
                    });
        }
    }

    void modelPicker() {
        Page p = new Page(a, "모델 및 추론 수준");
        modelFields(
                p,
                c.draft.model,
                c.draft.reason,
                false,
                (model, reason) -> {
                    c.draft.selectedModel = true;
                    c.draft.model = model;
                    c.draft.reason = reason;
                    c.controls();
                    p.close();
                });
    }

    void modelFields(
            Page p,
            JSONObject initial,
            String reason,
            boolean defaults,
            BiConsumer<JSONObject, String> save) {
        List<JSONObject> choices = new ArrayList<>();
        int index = 0;
        for (JSONObject m : a.models)
            if (defaults
                    || c.sid().isEmpty()
                    || str(m, "backend").equals(str(c.current, "backend"))) {
                if (str(m, "id").equals(str(initial, "id"))
                        && str(m, "backend").equals(str(initial, "backend")))
                    index = choices.size();
                choices.add(m);
            }
        if (choices.isEmpty()) {
            p.text("사용 가능한 모델이 없습니다.");
            return;
        }
        int[] model = {index};
        String[] level = {reason};
        List<String> labels = new ArrayList<>();
        for (JSONObject m : choices)
            labels.add(backend(str(m, "backend")) + " · " + str(m, "name", str(m, "id")));
        View v = p.add(R.layout.item_slider);
        p.body.removeView(v);
        p.select(
                "모델",
                labels,
                index,
                i -> {
                    model[0] = i;
                    reasons(v, choices.get(i), level, defaults);
                });
        p.body.addView(v);
        reasons(v, choices.get(index), level, defaults);
        p.action("취소", p::close);
        p.action(defaults ? "저장" : "설정", () -> save.accept(choices.get(model[0]), level[0]));
    }

    private void reasons(View v, JSONObject m, String[] current, boolean defaults) {
        ((TextView) v.findViewById(R.id.label)).setText("추론 수준");
        JSONArray options = arr(m, "reasoning_efforts");
        List<String> levels = new ArrayList<>();
        levels.add("");
        for (int i = 0; i < options.length(); i++) levels.add(options.optString(i));
        TextView value = v.findViewById(R.id.value);
        SeekBar bar = v.findViewById(R.id.slider);
        bar.setOnSeekBarChangeListener(null);
        int index = Math.max(0, levels.indexOf(current[0]));
        IntConsumer display =
                i -> {
                    current[0] = levels.get(i);
                    value.setText(
                            i == 0
                                    ? (defaults ? "자동" : "기본값")
                                    : str(child(t.labels, "effortNames"), current[0], current[0]));
                };
        bar.setMax(levels.size() - 1);
        bar.setProgress(index);
        bar.setEnabled(levels.size() > 1);
        display.accept(index);
        bar.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    public void onStartTrackingTouch(SeekBar b) {}

                    public void onStopTrackingTouch(SeekBar b) {}

                    public void onProgressChanged(SeekBar b, int i, boolean user) {
                        display.accept(i);
                    }
                });
    }

    void common(Page p) {
        p.load(
                () -> api.get(G),
                g -> {
                    a.general = g;
                    p.heading("기본 모델");
                    for (boolean instant : new boolean[] {false, true}) {
                        JSONObject s = instant ? a.instant : g;
                        String prefix = instant ? "" : "default_";
                        JSONObject initial =
                                c.findModel(str(s, prefix + "backend"), str(s, prefix + "model"));
                        String reason = str(s, prefix + "reasoning_effort");
                        p.row(
                                instant ? "Instant 대화" : "일반 대화",
                                str(initial, "name", "자동")
                                        + " · "
                                        + (reason.isEmpty() ? "자동" : reason),
                                () -> {
                                    Page choose = new Page(a, "기본 모델");
                                    modelFields(
                                            choose,
                                            initial,
                                            reason,
                                            true,
                                            (model, level) -> {
                                                JSONObject change =
                                                        obj(
                                                                prefix + "backend",
                                                                str(model, "backend"),
                                                                prefix + "model",
                                                                str(model, "id"),
                                                                prefix + "reasoning_effort",
                                                                level.isEmpty() ? null : level);
                                                if (instant)
                                                    saveInstant(
                                                            choose,
                                                            change,
                                                            () -> {
                                                                choose.close();
                                                                common(p);
                                                            });
                                                else
                                                    saveGeneral(
                                                            choose,
                                                            change,
                                                            () -> {
                                                                choose.close();
                                                                common(p);
                                                            });
                                            });
                                });
                    }
                    p.heading("대화 지식 임시 캐시");
                    boolean master = g.optBoolean("service_cache_enabled", true),
                            svc = g.optBoolean("service_session_cache_enabled", true);
                    p.check(
                            "일반 세션 내 임시 캐시",
                            master,
                            v -> saveGeneral(p, obj("service_cache_enabled", v), () -> common(p)));
                    p.check(
                                    "서비스 세션 내 임시 캐시",
                                    svc,
                                    v ->
                                            saveGeneral(
                                                    p,
                                                    obj("service_session_cache_enabled", v),
                                                    () -> common(p)))
                            .setEnabled(master);
                    for (JSONObject s : rows(g, "services")) {
                        String id = str(s, "service_id");
                        p.check(
                                        str(s, "display_name", id)
                                                + " · "
                                                + s.optInt("cached_count")
                                                + "건",
                                        s.optBoolean("cache_enabled", true),
                                        on -> {
                                            JSONArray ids = arr(g, "disabled_service_ids");
                                            Set<String> set = new HashSet<>();
                                            for (int i = 0; i < ids.length(); i++)
                                                set.add(ids.optString(i));
                                            if (on) set.remove(id);
                                            else set.add(id);
                                            saveGeneral(
                                                    p,
                                                    obj("disabled_service_ids", new JSONArray(set)),
                                                    () -> common(p));
                                        })
                                .setEnabled(master && svc);
                    }
                    int n = g.optInt("total_cached_count");
                    p.action(
                                    p.body,
                                    "캐시 비우기 · " + n + "건",
                                    () -> p.save(() -> api.delete(G + "/cache"), r -> common(p)))
                            .setEnabled(n > 0);
                });
    }

    void saveGeneral(Page p, JSONObject changes, Runnable next) {
        JSONObject body =
                pick(
                        a.general,
                        "service_cache_enabled service_session_cache_enabled disabled_service_ids"
                                + " default_backend default_model default_reasoning_effort");
        p.save(
                () -> api.put(G, merge(body, changes)),
                g -> {
                    a.general = g;
                    next.run();
                });
    }

    void saveInstant(Page p, JSONObject changes, Runnable next) {
        JSONObject body =
                pick(a.instant, "backend model reasoning_effort context_minutes context_limit");
        p.save(
                () -> api.put(S + "/instant", merge(body, changes)),
                s -> {
                    a.instant = s;
                    if (c.isInstant()) {
                        c.current = s;
                        c.draft.model = c.findModel(str(s, "backend"), str(s, "model"));
                        c.draft.reason = str(s, "reasoning_effort");
                        c.controls();
                    }
                    next.run();
                });
    }

    static JSONObject merge(JSONObject dest, JSONObject changes) throws JSONException {
        for (Iterator<String> it = changes.keys(); it.hasNext(); ) {
            String key = it.next();
            dest.put(key, changes.get(key));
        }
        return dest;
    }

    void memory() {
        Page p = new Page(a, "일반 & Instant 대화 세션");
        p.row("대화 지침 및 장기기억", () -> documents("/v1/settings/memory"));
        p.row(
                "도구 승인과 외부 기억 권한",
                () -> document("/v1/settings/workspace-permissions", "도구 승인과 외부 기억 권한"));
        p.heading("Instant 대화");
        instantField(
                p,
                "컨텍스트 유지 시간",
                "context_minutes",
                new int[] {5, 10, 15, 30, 60, 180, 360, 720, 1440, 0});
        instantField(
                p, "컨텍스트 크기", "context_limit", new int[] {8192, 16384, 32768, 65536, 131072, 0});
    }

    void instantField(Page p, String title, String key, int[] choices) {
        boolean mins = key.endsWith("minutes");
        List<String> labels = new ArrayList<>();
        int index = 0;
        for (int value : choices) {
            if (a.instant.optInt(key) == value) index = labels.size();
            labels.add(
                    mins
                            ? (value == 0 ? "제한 없음" : value < 60 ? value + "분" : value / 60 + "시간")
                            : (value == 0 ? "자동" : value / 1024 + "K"));
        }
        p.select(
                title,
                labels,
                index,
                i -> saveInstant(p, obj(key, choices[i]), () -> a.notice("저장했습니다.")));
    }

    void documents(String root) {
        Page p = new Page(a, "대화 지침 및 장기기억");
        p.load(
                () -> api.get(root + "/documents"),
                data -> {
                    JSONArray paths = arr(data, "paths");
                    for (int i = 0; i < paths.length(); i++) {
                        String file = paths.optString(i);
                        if (file.endsWith("/")) p.heading("▾ " + file);
                        else
                            p.row(
                                    file,
                                    () ->
                                            document(
                                                    root + "/documents/" + Uri.encode(file, "/"),
                                                    file));
                    }
                    if (paths.length() == 0) p.text("등록된 문서가 없습니다.");
                });
    }

    void document(String path, String name) {
        Page p = new Page(a, name);
        p.load(
                () -> api.get(path),
                file -> {
                    TextView preview = p.text("");
                    a.render(preview, str(file, "content"));
                    preview.setTextIsSelectable(true);
                    p.action(
                            "편집",
                            () ->
                                    Page.edit(
                                            a,
                                            name,
                                            str(file, "content"),
                                            1000000,
                                            (editor, s) ->
                                                    editor.save(
                                                            () ->
                                                                    api.saveDocument(
                                                                            path,
                                                                            s,
                                                                            file.get("revision")),
                                                            fresh -> {
                                                                editor.close();
                                                                p.close();
                                                                document(path, name);
                                                            })));
                });
    }

    void editCurrentService() {
        String id = c.sid();
        a.run(
                () -> api.get(managed),
                catalog -> {
                    for (String key : new String[] {"data", "connected_services"})
                        for (JSONObject row : rows(catalog, key))
                            if (id.equals(session(row))) {
                                serviceEdit(catalog, row);
                                return;
                            }
                    a.notice("편집할 수 있는 서비스가 없습니다.");
                });
    }

    void services() {
        Page p = new Page(a, "서비스 세션");
        p.load(
                () -> api.get(managed),
                catalog -> {
                    p.row("＋ 서비스 세션 만들기", () -> serviceEdit(catalog, null));
                    for (String type : new String[] {"data", "connected_services"})
                        for (JSONObject item : rows(catalog, type)) {
                            p.row(
                                    str(item, "display_name"),
                                    type.equals("connected_services")
                                            ? item.optBoolean("service_online")
                                                    ? "앱 연결 · 온라인"
                                                    : "앱 연결 · 오프라인"
                                            : !item.optBoolean("enabled")
                                                    ? "일시중지"
                                                    : item.optBoolean("ready") ? "준비 완료" : "준비 필요",
                                    () -> serviceEdit(catalog, item));
                        }
                });
    }

    void serviceEdit(JSONObject catalog, JSONObject existing) {
        boolean fresh = existing == null;
        JSONObject item = fresh ? obj() : existing;
        String path = S + "/" + session(item);
        Page p = new Page(a, fresh ? "서비스 세션 만들기" : str(item, "display_name"));
        if (!fresh) {
            p.row(
                    "실행 기록",
                    () -> {
                        a.closePages();
                        c.open(session(item));
                    });
            p.row("대화 지침 및 장기기억", () -> documents(path + "/service-workspace"));
            if (str(item, "channel_type").equals("service_channel")) {
                p.text("모델과 연결 설정은 연결한 앱에서 관리합니다.");
                return;
            }
        }
        EditText name = fresh ? p.input("서비스 이름", "", 120) : null,
                id = fresh ? p.input("서비스 ID", "", 48) : null;
        List<String> models = new ArrayList<>();
        models.add("codex");
        for (JSONObject m : a.models)
            if (str(m, "backend").equals("codex")) models.add(str(m, "id"));
        String[] model = {str(item, "model", "codex")};
        if (!models.contains(model[0])) models.add(model[0]);
        p.select(
                "모델 (Codex)",
                models,
                models.indexOf(model[0]),
                index -> model[0] = models.get(index));
        CheckBox runner = p.check("ubuntu-runner 연결", item.optBoolean("ubuntu_runner"), null);
        p.heading("사용 스킬");
        Map<String, CheckBox> skills = new LinkedHashMap<>();
        JSONArray prev = arr(item, "skill_ids");
        for (JSONObject skill : rows(catalog, "skills")) {
            String k = str(skill, "id");
            boolean enabled = false;
            for (int i = 0; i < prev.length(); i++) if (k.equals(prev.optString(i))) enabled = true;
            skills.put(k, p.check(str(skill, "name"), enabled, null));
        }
        if (fresh)
            p.row(
                    "개발 에이전트 기본값 사용",
                    () -> {
                        name.setText("개발 에이전트");
                        id.setText("terminal");
                        runner.setChecked(true);
                        if (skills.containsKey("terminal")) skills.get("terminal").setChecked(true);
                    });
        p.heading("사용 MCP");
        Map<String, JSONObject> bindings = new LinkedHashMap<>();
        JSONArray original = arr(item, "mcp_bindings");
        for (int i = 0; i < original.length(); i++) {
            JSONObject m = original.optJSONObject(i);
            if (m == null)
                m =
                        obj(
                                "id",
                                original.optString(i),
                                "connection_ref",
                                item.opt("mcp_connection_ref"));
            bindings.put(str(m, "id"), pick(m, "id connection_ref"));
        }
        for (JSONObject m : rows(catalog, "mcp_bindings")) {
            String k = str(m, "id");
            p.check(
                    str(m, "name", k),
                    bindings.containsKey(k),
                    on -> {
                        if (on) bindings.put(k, pick(m, "id connection_ref"));
                        else bindings.remove(k);
                    });
        }
        List<EditText[]> docs = new ArrayList<>();
        JSONObject ledger = child(item, "ledger_ref");
        List<JSONObject> sheets = rows(ledger, "spreadsheets");
        if (sheets.isEmpty() && ledger.has("spreadsheet_id")) sheets.add(ledger);
        LinearLayout sheetBox = p.add(R.layout.view_choices);
        Runnable visible =
                () ->
                        sheetBox.setVisibility(
                                bindings.containsKey("google-sheets") || !sheets.isEmpty()
                                        ? View.VISIBLE
                                        : View.GONE);
        Consumer<JSONObject> addSheet =
                doc -> {
                    EditText docId =
                            (EditText)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.item_input, sheetBox, false);
                    EditText docName =
                            (EditText)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.item_input, sheetBox, false);
                    t.paint(docId);
                    t.paint(docName);
                    docId.setHint("문서 ID");
                    docId.setText(str(doc, "spreadsheet_id"));
                    docName.setHint("문서 제목 (선택)");
                    docName.setText(str(doc, "title"));
                    sheetBox.addView(docId);
                    sheetBox.addView(docName);
                    docs.add(new EditText[] {docId, docName});
                };
        for (JSONObject sheet : sheets) addSheet.accept(sheet);
        visible.run();
        p.row(
                "＋ 대상 Google Sheets 문서 추가",
                "비워 두면 MCP가 허용한 모든 문서에 접근합니다. ID를 지우면 목록에서 제외됩니다.",
                () -> {
                    if (!bindings.containsKey("google-sheets")) {
                        a.notice("먼저 Google Sheets MCP를 선택하세요.");
                        return;
                    }
                    sheetBox.setVisibility(View.VISIBLE);
                    addSheet.accept(obj());
                });
        if (!fresh) {
            p.row(
                    "세션 재시작",
                    () ->
                            Page.confirm(
                                    a,
                                    "이 서비스 세션을 재시작할까요?",
                                    "재시작",
                                    () ->
                                            p.save(
                                                    () ->
                                                            api.post(
                                                                    path + "/service-restart",
                                                                    obj(
                                                                            "ubuntu_runner",
                                                                            item.optBoolean(
                                                                                    "ubuntu_runner"),
                                                                            "expected_revision",
                                                                            item.opt("revision"))),
                                                    x -> {
                                                        a.closePages();
                                                        c.open(session(x));
                                                    })));
            boolean enabled = item.optBoolean("enabled");
            p.row(
                    enabled ? "일시중지" : "다시 활성화",
                    () ->
                            p.save(
                                    () ->
                                            api.post(
                                                    path
                                                            + (enabled
                                                                    ? "/service-pause"
                                                                    : "/service-resume"),
                                                    enabled
                                                            ? null
                                                            : obj(
                                                                    "ubuntu_runner",
                                                                    item.optBoolean(
                                                                            "ubuntu_runner"),
                                                                    "expected_revision",
                                                                    item.opt("revision"))),
                                    r -> {
                                        a.closePages();
                                        services();
                                    }));
            p.action(
                            "서비스 삭제",
                            () ->
                                    Page.confirm(
                                            a,
                                            "연결된 장기기억과 세션 예약도 함께 삭제됩니다.",
                                            "삭제",
                                            () ->
                                                    p.save(
                                                            () -> api.delete(path + "/service"),
                                                            r -> {
                                                                a.closePages();
                                                                a.refresh();
                                                                if (c.sid().equals(session(item)))
                                                                    c.open(session(a.instant));
                                                            })))
                    .setTextColor(t.red);
        }
        p.action(
                fresh ? "생성" : "저장",
                () -> {
                    JSONArray ids = new JSONArray();
                    skills.forEach(
                            (k, b) -> {
                                if (b.isChecked()) ids.put(k);
                            });
                    JSONArray refs = new JSONArray();
                    for (EditText[] doc : docs) {
                        String docId = doc[0].getText().toString().trim(),
                                docTitle = doc[1].getText().toString().trim();
                        if (!docId.isEmpty())
                            refs.put(
                                    obj(
                                            "spreadsheet_id",
                                            docId,
                                            "title",
                                            docTitle.isEmpty() ? null : docTitle));
                    }
                    JSONObject fields =
                            obj(
                                    "model",
                                    model[0],
                                    "ubuntu_runner",
                                    runner.isChecked(),
                                    "skill_ids",
                                    ids,
                                    "mcp_bindings",
                                    new JSONArray(bindings.values()),
                                    "ledger_ref",
                                    refs.length() == 0 ? null : obj("spreadsheets", refs));
                    JSONObject identity =
                            fresh
                                    ? obj(
                                            "display_name",
                                            name.getText().toString().trim(),
                                            "service_id",
                                            id.getText().toString().trim())
                                    : obj("expected_revision", item.opt("revision"));
                    p.save(
                            () ->
                                    fresh
                                            ? api.post(managed, merge(fields, identity))
                                            : api.patch(
                                                    path + "/service-settings",
                                                    merge(fields, identity)),
                            r -> {
                                a.closePages();
                                a.refresh();
                                c.open(session(r));
                            });
                });
    }
}
