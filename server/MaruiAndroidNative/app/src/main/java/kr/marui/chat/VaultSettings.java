package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.text.*;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;

final class VaultSettings {
    static final String PATH = Gateway.L + "/vault";
    final MainActivity a;
    final Gateway api;
    final Page p;

    enum Section {
        ITEMS("비밀값 목록"),
        LINKS("도구 연결 관리"),
        USAGE("사용 현황");
        final String title;

        Section(String title) {
            this.title = title;
        }
    }

    final Section section;
    JSONObject data;
    final Map<String, String> accounts = new HashMap<>(), tools = new HashMap<>();

    VaultSettings(MainActivity a, Section section) {
        this.a = a;
        this.api = a.api;
        this.section = section;
        p = secure(section.title, false);
    }

    Page secure(String title, boolean compact) {
        Page page = new Page(a, title, compact ? Page.Size.COMPACT : Page.Size.NORMAL);
        page.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        return page;
    }

    void load() {
        p.load(
                () -> api.get(PATH),
                result -> {
                    data = result;
                    accounts.clear();
                    tools.clear();
                    for (JSONObject item : rows(data, "items"))
                        accounts.put(str(item, "id"), str(item, "label"));
                    for (JSONObject tool : rows(data, "tools"))
                        tools.put(str(tool, "id"), str(tool, "name"));
                    switch (section) {
                        case ITEMS -> items();
                        case USAGE -> usage();
                        case LINKS -> new VaultLinks(this).render();
                    }
                });
    }

    static String kind(String value) {
        return switch (value) {
            case "username" -> "사용자 이름";
            case "password" -> "비밀번호";
            case "api_key" -> "API 키";
            case "access_token" -> "액세스 토큰";
            case "ssh_key" -> "SSH 키";
            case "certificate" -> "인증서";
            default -> "사용자 지정";
        };
    }

    void row(String label, String detail, JSONObject item) {
        View root = p.add(R.layout.item_vault_row);
        root.<TextView>findViewById(R.id.label).setText(label);
        TextView sub = root.findViewById(R.id.detail);
        sub.setText(detail);
        sub.setTextSize(p.t.font * .89f);
        ImageButton edit = root.findViewById(R.id.editItem),
                delete = root.findViewById(R.id.deleteItem);
        if (item == null) {
            edit.setVisibility(View.GONE);
            delete.setVisibility(View.GONE);
            return;
        }
        edit.setContentDescription(label + " 편집");
        delete.setContentDescription(label + " 삭제");
        delete.setColorFilter(p.t.red);
        edit.setOnClickListener(v -> edit(item));
        delete.setOnClickListener(v -> delete(item));
    }

    void items() {
        p.bar("비밀값 목록", this::load, () -> edit(null))
                .findViewById(R.id.newItem)
                .setContentDescription("비밀값 신규 등록");
        p.text("저장한 원문은 다시 표시하지 않습니다.").setTextColor(p.t.muted);
        EditText query = p.input("", "", 128);
        query.setSingleLine();
        query.setHint("계정 검색 · 별칭 또는 카테고리");
        query.setContentDescription(query.getHint());
        int first = p.body.getChildCount();
        Runnable draw =
                () -> {
                    p.body.removeViews(first, p.body.getChildCount() - first);
                    String filter = query.getText().toString().trim().toLowerCase(Locale.ROOT);
                    for (JSONObject item : rows(data, "items")) {
                        String category = str(item, "category"), label = str(item, "label");
                        if (!(label + " " + category).toLowerCase(Locale.ROOT).contains(filter))
                            continue;
                        List<String> fields = new ArrayList<>();
                        for (JSONObject f : rows(item, "fields")) fields.add(kind(str(f, "kind")));
                        row(label, category + " · " + String.join(", ", fields), item);
                    }
                    if (p.body.getChildCount() == first)
                        p.text(
                                filter.isEmpty()
                                        ? "등록된 비밀값이 없습니다. 위의 + 버튼으로 등록하세요."
                                        : "검색 결과가 없습니다.");
                };
        query.addTextChangedListener(
                new TextWatcher() {
                    public void beforeTextChanged(CharSequence s, int st, int count, int after) {}

                    public void afterTextChanged(Editable s) {
                        draw.run();
                    }

                    public void onTextChanged(CharSequence s, int st, int before, int count) {}
                });
        draw.run();
    }

    String time(long seconds) {
        return DateTimeFormatter.ofPattern("yyyy. M. d. HH:mm", Locale.KOREA)
                .withZone(ZoneId.systemDefault())
                .format(Instant.ofEpochSecond(seconds));
    }

    void usage() {
        p.bar("사용 현황", this::load, null);
        p.text("마지막 사용은 도구에 값을 전달한 시각입니다. 인증 성공 여부는 도구의 실행 결과에서 확인하세요.").setTextColor(p.t.muted);
        p.heading("마지막 사용 기록");
        List<JSONObject> items = rows(data, "items");
        items.sort(
                Comparator.comparingDouble((JSONObject it) -> it.optDouble("last_use", 0))
                        .reversed());
        if (items.isEmpty()) p.text("등록된 비밀값이 없습니다.");
        for (JSONObject item : items) {
            long last = item.optLong("last_use");
            row(str(item, "label"), last > 0 ? time(last) : "사용 기록 없음", null);
        }
        p.heading("연결된 예약");
        if (arr(data, "schedules").length() == 0) p.text("연결된 예약이 없습니다.");
        for (JSONObject plan : rows(data, "schedules")) {
            String state =
                    plan.optBoolean("blocked") || plan.optInt("blocked") != 0
                            ? "계정 연결 필요"
                            : str(plan, "status").equals("paused")
                                    ? "일시중지"
                                    : plan.optLong("next_run_at") > 0
                                            ? "다음 실행 " + time(plan.optLong("next_run_at"))
                                            : "다음 실행 없음";
            List<String> parts = new ArrayList<>();
            parts.add(accounts.getOrDefault(str(plan, "item"), "연결 해제"));
            String tool = tools.get(str(plan, "tool_id"));
            if (tool != null) parts.add(tool);
            if (!str(plan, "target").isEmpty()) parts.add(str(plan, "target"));
            row(str(plan, "title", "예약"), String.join(" · ", parts) + "\n" + state, null);
        }
    }

    String impact(JSONObject item) {
        String id = str(item, "id");
        List<String> links = new ArrayList<>(), plans = new ArrayList<>();
        for (JSONObject link : rows(data, "links"))
            if (id.equals(str(link, "item")))
                links.add(
                        tools.getOrDefault(str(link, "tool_id"), "이전 도구")
                                + " · "
                                + str(link, "target")
                                + (link.optBoolean("review") ? " · 재승인 필요" : ""));
        for (JSONObject plan : rows(data, "schedules"))
            if (id.equals(str(plan, "item"))) plans.add("예약 · " + str(plan, "title"));
        String summary = "연결 " + links.size() + "개 · 예약 " + plans.size() + "건";
        links.addAll(plans);
        return summary + (links.isEmpty() ? "" : "\n" + String.join("\n", links));
    }

    void delete(JSONObject item) {
        Page dialog = secure("비밀값 삭제", true);
        dialog.heading(str(item, "label"));
        dialog.text("삭제하면 연결이 해제되고 관련 예약이 보류됩니다. 삭제한 값은 복구할 수 없습니다.");
        dialog.text(impact(item));
        dialog.action("취소", dialog::close);
        dialog.action(
                        "삭제",
                        () ->
                                save(
                                        dialog,
                                        obj(
                                                "action",
                                                "delete",
                                                "item",
                                                str(item, "id"),
                                                "confirm",
                                                true),
                                        "비밀값을 삭제했습니다."))
                .setTextColor(p.t.red);
    }

    static Map<String, EditText> secretFields(Page dialog, JSONArray defs, boolean required) {
        Map<String, EditText> inputs = new LinkedHashMap<>();
        for (JSONObject field : rows(defs)) {
            String id = str(field, "id"),
                    type = str(field, "kind"),
                    title = str(field, "label", kind(type));
            boolean multi = type.matches("certificate|custom|ssh_key");
            String purpose = str(field, "purpose");
            EditText input =
                    dialog.input(
                            title
                                    + (required && field.optBoolean("required", true)
                                            ? " (필수)"
                                            : "")
                                    + (purpose.isEmpty() ? "" : " · " + purpose),
                            "",
                            multi || required ? 65536 : 4096);
            input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
            input.setInputType(
                    InputType.TYPE_CLASS_TEXT
                            | InputType.TYPE_TEXT_VARIATION_PASSWORD
                            | (multi ? InputType.TYPE_TEXT_FLAG_MULTI_LINE : 0));
            if (multi) input.setMinLines(3);
            inputs.put(id, input);
        }
        return inputs;
    }

    void edit(JSONObject item) {
        boolean fresh = item == null;
        Page dialog = secure(fresh ? "비밀값 신규 등록" : "상세 정보 및 수정", true);
        EditText name = dialog.input("계정 별칭", str(item, "label"), 80);
        EditText category = dialog.input("카테고리", str(item, "category", "일반"), 48);
        dialog.text(
                        fresh
                                ? "비밀값은 값 칸에만 입력하세요. 등록 후 도구 연결 관리에서 연결하세요."
                                : "바꿀 값만 입력하세요. 비워 둔 값은 유지됩니다. 비밀번호 이외의 값을 바꾸면 연결을 다시 승인해야 하며 관련"
                                        + " 예약이 보류됩니다.")
                .setTextColor(p.t.muted);
        JSONArray defs =
                fresh
                        ? new JSONArray()
                                .put(obj("id", "username", "kind", "username"))
                                .put(obj("id", "password", "kind", "password"))
                        : arr(item, "fields");
        Map<String, EditText> inputs = secretFields(dialog, defs, false);
        if (!fresh) {
            TextView affected = dialog.text(impact(item));
            affected.setVisibility(View.GONE);
            TextWatcher watcher =
                    new TextWatcher() {
                        public void afterTextChanged(Editable value) {
                            for (JSONObject f : rows(defs))
                                if (!"password".equals(str(f, "kind"))
                                        && inputs.get(str(f, "id")).length() > 0) {
                                    affected.setVisibility(View.VISIBLE);
                                    return;
                                }
                            affected.setVisibility(View.GONE);
                        }

                        public void onTextChanged(
                                CharSequence s, int start, int before, int count) {}

                        public void beforeTextChanged(
                                CharSequence s, int st, int count, int after) {}
                    };
            for (EditText input : inputs.values()) input.addTextChangedListener(watcher);
        }
        dialog.dialog.setOnDismissListener(
                d -> {
                    a.dialogs.remove(dialog.dialog);
                    for (EditText input : inputs.values()) input.setText("");
                });
        dialog.action("취소", dialog::close);
        dialog.action(
                fresh ? "저장" : "변경 저장",
                () -> {
                    if (dialog.saving) return;
                    for (EditText field : new EditText[] {name, category})
                        if (field.getText().toString().trim().isEmpty()) {
                            field.setError("필수 항목입니다.");
                            return;
                        }
                    if (fresh)
                        for (EditText input : inputs.values())
                            if (input.length() == 0) {
                                input.setError("필수 항목입니다.");
                                return;
                            }
                    JSONObject body =
                            obj(
                                    "action",
                                    fresh ? "create" : "replace",
                                    "label",
                                    name.getText().toString().trim(),
                                    "category",
                                    category.getText().toString().trim(),
                                    "values",
                                    Cards.values(inputs, true));
                    if (fresh) put(body, "fields", defs);
                    else {
                        put(body, "item", str(item, "id"));
                        put(body, "confirm", true);
                    }
                    save(dialog, body, fresh ? "저장했습니다. 아직 도구에 연결되지 않았습니다." : "변경 사항을 저장했습니다.");
                });
    }

    void save(Page dialog, JSONObject body, String message) {
        if (dialog.saving) return;
        put(body, "revision", data.opt("revision"));
        dialog.lock(true);
        a.run(
                () -> {
                    try {
                        JSONObject result = api.post(PATH, body);
                        if (!result.optBoolean("ok"))
                            throw new java.io.IOException("저장 결과를 확인하지 못했습니다. 목록을 새로고침하세요.");
                        return result;
                    } finally {
                        body.remove("values");
                    }
                },
                result -> {
                    dialog.lock(false);
                    dialog.close();
                    a.notice(message);
                    if (p.open()) load();
                },
                e -> {
                    dialog.lock(false);
                    if (!dialog.open()) return;
                    if (e instanceof Gateway.Failure f
                            && ("vault_changed".equals(f.code)
                                    || "tool_version_changed".equals(f.code)
                                    || "vault_review_required".equals(f.code))) {
                        dialog.footer.removeAllViews();
                        dialog.action(
                                "목록 새로고침",
                                () -> {
                                    dialog.close();
                                    load();
                                });
                        dialog.text("목록이 변경되었습니다. 새로고침한 후 다시 확인하세요.").setTextColor(p.t.red);
                    } else a.notice(a.error(e));
                });
    }

    static void put(JSONObject data, String key, Object value) {
        try {
            data.put(key, value);
        } catch (JSONException error) {
            throw new IllegalArgumentException(error);
        }
    }
}
