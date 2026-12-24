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

    private void menuItem(Page page, String name, Runnable action) {
        View row = page.row(name, action);
        row.setPaddingRelative(t.dp(16), 0, 0, 0);
    }

    void show() {
        Page p = new Page(a, "설정");
        p.page.findViewById(R.id.back).setVisibility(View.GONE);
        p.page.findViewById(R.id.pageTitle).setPadding(t.dp(16), 0, 0, 0);
        p.heading("세션 관리");
        menuItem(p, "일반 설정", () -> common(new Page(a, "일반 설정")));
        menuItem(p, "일반 & Instant 대화 세션", this::memory);
        menuItem(p, "예약 및 자동 메시지", () -> new Automation(c).menu());
        menuItem(p, "알림 설정", () -> new Automation(c).notifications());
        menuItem(p, "서비스 세션", this::services);
        p.heading("화면");
        menuItem(
                p,
                "일반 옵션",
                () -> {
                    Page panel = new Page(a, "일반 옵션");
                    TextView[] previewRef = {null};
                    panel.slider(
                            "화면 글자 크기",
                            14,
                            22,
                            t.font,
                            " px",
                            false,
                            size -> {
                                if (previewRef[0] != null) previewRef[0].setTextSize(size);
                            },
                            value -> saveSize("marui-font", value));
                    TextView preview =
                            panel.text("미리보기: 집사야, 오늘 일정과 가계부 내역을 깔끔하게 정리해 뒀어요!");
                    preview.setTag("subtle");
                    t.paint(preview);
                    preview.setTextSize(t.font);
                    preview.setPadding(t.dp(12), t.dp(10), t.dp(12), t.dp(10));
                    previewRef[0] = preview;
                    panel.text("슬라이더를 움직이면 미리보기와 숫자가 바로 바뀝니다. 손을 떼면 전체 화면에 적용됩니다.");
                    attachmentOptions(panel);
                });
        menuItem(p, "글꼴", () -> new DisplaySettings(a).fonts(new Page(a, "글꼴")));
        menuItem(p, "테마", () -> themes(new Page(a, "테마")));
        menuItem(p, "채팅창", () -> cards(new Page(a, "채팅창")));
        Tools tools = new Tools(c);
        p.heading("Tool 및 Secret");
        menuItem(p, "스킬 라이브러리", tools::library);
        menuItem(p, "Secret 및 Key", tools::vault);
        menuItem(p, "Gateway SDK", tools::sdk);
        p.heading("실행환경 관리");
        menuItem(p, "Task Runner", tools::runner);
        menuItem(p, "Tool Runner", tools::slots);
        p.heading("지원 및 피드백");
        menuItem(p, "개선 요구사항", () -> new Improvements(a).refresh());
        p.footer.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        Button logout = p.action(a.getString(R.string.logout_text), a::confirmLogout);
        logout.setTag("danger-btn");
        t.paint(logout);
    }

    void attachmentOptions(Page panel) {
        panel.heading("첨부 파일");
        class Limit {
            SeekBar bar;
            void save(int value) {
                bar.setEnabled(false);
                a.run(() -> api.put(G + "/attachment-limit", obj(Media.LIMIT, value)),
                        data -> {
                            a.media.applyLimit(data);
                            bar.setProgress(a.media.limit() - 1);
                            bar.setEnabled(true);
                            a.notice("저장했습니다.");
                        },
                        error -> {
                            bar.setProgress(a.media.limit() - 1);
                            bar.setEnabled(true);
                            a.notice("저장하지 못했습니다. 다시 조절해 주세요.");
                        });
            }
        }
        Limit limit = new Limit();
        limit.bar = panel.slider("메시지당 첨부 총용량", 1, 500, a.media.limit(), " MB", false, limit::save);
        limit.bar.setEnabled(false);
        panel.text("사진과 동영상을 포함한 한 메시지의 파일 크기 합계입니다. 손을 떼면 같은 키의 웹과 Android에 저장됩니다.");
        a.run(() -> api.get(G), data -> {
            a.media.applyLimit(data);
            limit.bar.setProgress(a.media.limit() - 1);
            limit.bar.setEnabled(true);
        }, error -> {
            limit.bar.setEnabled(true);
            a.notice("한도를 불러오지 못했습니다. 일반 옵션을 다시 열어 주세요.");
        });
    }

    void saveSize(String key, int value) {
        t.prefs.edit().putInt(key, value).apply();
        a.applyTheme();
    }

    void cards(Page p) {
        new DisplaySettings(a).cards(p);
    }

    void themes(Page p) {
        new DisplaySettings(a).themes(p);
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
                () -> {
                    JSONObject data = api.get(G);
                    JSONObject ins;
                    try {
                        ins = api.post(S + "/instant", null);
                    } catch (Exception e) {
                        if (e instanceof Gateway.Failure f && f.status == 401) throw e;
                        ins = null;
                    }
                    return new JSONObject[] {data, ins};
                },
                result -> {
                    a.general = result[0];
                    if (result[1] != null) a.instant = result[1];
                    renderCommon(p);
                });
    }

    private void renderCommon(Page p) {
        p.clear();
        JSONObject g = a.general;
        p.heading("기본 모델");
        ModelPreference generalModel = new ModelPreference(p, this, false);
        ModelPreference instantModel = new ModelPreference(p, this, true);
        p.page.setTag(
                R.id.modelDropdown,
                (Runnable)
                        () -> {
                            if (!p.saving) {
                                generalModel.refresh();
                                instantModel.refresh();
                            }
                        });
        if (a.instant.length() == 0) p.row("Instant 설정 다시 불러오기", () -> common(p));
        p.heading("대화 지식 임시 캐시");
        boolean master = g.optBoolean("service_cache_enabled", true),
                svc = g.optBoolean("service_session_cache_enabled", true);
        p.toggle(
                "일반 세션 내 임시 캐시",
                master,
                v -> saveGeneral(p, obj("service_cache_enabled", v), () -> renderCommon(p)));
        p.toggle(
                        "서비스 세션 내 임시 캐시",
                        svc,
                        v ->
                                saveGeneral(
                                        p,
                                        obj("service_session_cache_enabled", v),
                                        () -> renderCommon(p)))
                .setEnabled(master);
        for (JSONObject s : rows(g, "services")) {
            String id = str(s, "service_id");
            p.check(
                            str(s, "display_name", id) + " · " + s.optInt("cached_count") + "건",
                            s.optBoolean("cache_enabled", true),
                            on -> {
                                JSONArray ids = arr(g, "disabled_service_ids");
                                Set<String> set = new HashSet<>();
                                for (int i = 0; i < ids.length(); i++) set.add(ids.optString(i));
                                if (on) set.remove(id);
                                else set.add(id);
                                saveGeneral(
                                        p,
                                        obj("disabled_service_ids", new JSONArray(set)),
                                        () -> renderCommon(p));
                            })
                    .setEnabled(master && svc);
        }
        p.row("저장공간 관리", () -> new ResultCenter(c).storage());
        int n = g.optInt("total_cached_count");
        p.action(
                        p.body,
                        "캐시 비우기 · " + n + "건",
                        () ->
                                p.save(
                                        () -> api.delete(G + "/cache"),
                                        r -> {
                                            a.general = r;
                                            renderCommon(p);
                                        }))
                .setEnabled(n > 0);
    }

    void saveGeneral(Page p, JSONObject changes, Runnable next) {
        savePreferences(p, false, changes, next, () -> renderCommon(p));
    }

    void savePreferences(
            Page p, boolean instant, JSONObject changes, Runnable next, Runnable restore) {
        if (p.saving) return;
        JSONObject body =
                instant
                        ? pick(
                                a.instant,
                                "backend model reasoning_effort context_minutes context_limit")
                        : pick(
                                a.general,
                                "service_cache_enabled service_session_cache_enabled"
                                        + " disabled_service_ids default_backend default_model"
                                        + " default_reasoning_effort");
        p.lock(true);
        a.run(
                () -> api.put(instant ? S + "/instant" : G, merge(body, changes)),
                data -> {
                    p.lock(false);
                    if (instant) a.instant = data;
                    else a.general = data;
                    for (Chat chat : new Chat[] {a.primary, a.secondary}) {
                        if (chat == null) continue;
                        if (instant && chat.isInstant()) {
                            chat.current = data;
                            chat.draft.selectedModel = false;
                            chat.catalogLoaded();
                        } else if (!instant && chat.sid().isEmpty()) chat.catalogLoaded();
                    }
                    if (p.open()) next.run();
                },
                e -> {
                    p.lock(false);
                    if (p.open()) restore.run();
                    a.notice(a.error(e));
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
        if (a.instant.length() == 0)
            p.load(
                    () -> api.post(S + "/instant", null),
                    data -> {
                        a.instant = data;
                        memoryContent(p);
                    });
        else memoryContent(p);
    }

    void memoryContent(Page p) {
        Dropdown language = p.select("새 기억 저장 언어", List.of(), 0, i -> {});
        a.run(
                () -> api.get(G),
                data -> bindMemoryLanguage(p, language, str(data, "memory_write_language")),
                error -> {
                    if (p.open()) a.notice("새 기억 저장 언어를 불러오지 못했습니다.");
                });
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

    private void bindMemoryLanguage(Page p, Dropdown field, String language) {
        if (!p.open() || !field.isAttachedToWindow()) return;
        List<String> values = List.of("english", "conversation");
        int current = values.indexOf(language);
        if (current < 0) return;
        field.bind(
                p,
                List.of("영어", "대화 언어"),
                current,
                index -> {
                    field.setEnabled(false);
                    a.run(
                            () -> api.put(G + "/memory-language",
                                    obj("memory_write_language", values.get(index))),
                            data -> {
                                bindMemoryLanguage(p, field, str(data, "memory_write_language"));
                                if (p.open()) a.notice("저장했습니다.");
                            },
                            error -> {
                                bindMemoryLanguage(p, field, language);
                                if (p.open()) a.notice("새 기억 저장 언어를 저장하지 못했습니다.");
                            });
                });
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
                i ->
                        savePreferences(
                                p,
                                true,
                                obj(key, choices[i]),
                                () -> a.notice("저장했습니다."),
                                () -> {
                                    p.clear();
                                    memoryContent(p);
                                }));
    }

    void documents(String root) {
        Page p = new Page(a, "대화 지침 및 장기기억");
        p.load(
                () -> api.get(root + "/documents"),
                data -> {
                    if ("knowledge".equals(str(data, "memory_layout")))
                        p.text("여러 대화에서 쓸 사실과 결정은 knowledge/에 주제별로, 날짜별 일지는 memory/에 보관합니다. instructions/, preferences/, knowledge/ 문서 첫머리의 두 --- 사이에 description을 1~150자로 적으세요. 용도와 적용 범위만 적고 개인정보와 비밀값은 제외하세요. 날짜별 일지는 자동 기억 선택에서 제외됩니다.");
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
                    MarkdownBlocks.add(a, p.body, str(file, "content"), a.theme.font);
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
        Switch runner = p.toggle("ubuntu-runner 연결", item.optBoolean("ubuntu_runner"), null);
        p.heading("사용 스킬");
        Map<String, Switch> skills = new LinkedHashMap<>();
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
