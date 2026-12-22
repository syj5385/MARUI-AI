package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.VaultSettings.put;

import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

/** One settings snapshot is used for editing, impact review and the final write. */
final class VaultLinkEditor {
    private final VaultLinks links;
    private final VaultSettings vault;
    private final JSONObject tool, original;
    private final String toolId;
    private final Page page;
    private final List<JSONObject> scopes, accounts;
    private final Map<String, CheckBox> schedules = new LinkedHashMap<>();
    private final Set<String> initial = new LinkedHashSet<>();
    private final List<View> freshFields = new ArrayList<>();
    private final Map<String, String> mapping = new LinkedHashMap<>();
    private Map<String, EditText> secrets;
    private EditText target, label, category;
    private LinearLayout mappingPanel;
    private TextView error;
    private VaultLinks.Policy policy;
    private JSONObject account;
    private String scope;
    private int impactStart;
    private boolean compatible;

    VaultLinkEditor(VaultLinks links, JSONObject tool, JSONObject original) {
        this.links = links;
        vault = links.vault;
        this.tool = tool;
        this.original = original;
        toolId = str(tool, "id");
        scopes = rows(tool, "scopes");
        accounts = new ArrayList<>(links.accounts.values());
        page = vault.secure(original == null ? "신규 연결" : "연결 정보 수정", true);
    }

    void open() {
        String version = str(tool, "version");
        page.heading(
                str(tool, "name") + " · " + version.substring(0, Math.min(10, version.length())));
        boolean review = original != null && original.optBoolean("review");
        if (review) page.text("재승인 필요 · 변경된 도구와 전달할 필드를 확인하세요.").setTextColor(page.t.red);
        page.text("승인된 도구와 패키지는 선택한 필드의 원문을 받아 외부나 내부 네트워크로 전송할 수 있습니다. 새 값은 이 키의 보관함에 암호화해 저장합니다.")
                .setTextColor(page.t.muted);
        for (JSONObject field : rows(tool, "fields"))
            page.text(str(field, "label") + " · " + str(field, "purpose"));
        List<String> names = new ArrayList<>();
        int selected = 0;
        for (JSONObject s : scopes) {
            if (str(s, "id").equals(str(original, "scope"))) selected = names.size();
            names.add(str(s, "name"));
        }
        scope = str(scopes.get(selected), "id");
        page.select(
                "사용 범위",
                names,
                selected,
                i -> {
                    scope = str(scopes.get(i), "id");
                    impact();
                });
        target = page.input("대상 ID · " + str(tool, "target"), str(original, "target"), 128);
        target.setSingleLine();
        List<String> options = new ArrayList<>();
        options.add("새 계정 등록");
        selected = 0;
        for (JSONObject item : accounts) {
            if (str(item, "id").equals(str(original, "item"))) selected = options.size();
            options.add(str(item, "label"));
        }
        page.select("보관함 항목", options, selected, this::chooseAccount);
        int start = page.body.getChildCount();
        label = page.input("계정 별칭", "", 80);
        category = page.input("카테고리", "일반", 48);
        secrets = VaultSettings.secretFields(page, arr(tool, "fields"), true);
        for (int i = start; i < page.body.getChildCount(); i++)
            freshFields.add(page.body.getChildAt(i));
        page.dialog.setOnDismissListener(
                d -> {
                    vault.a.dialogs.remove(page.dialog);
                    clearSecrets();
                });
        mappingPanel = page.add(R.layout.vault_mapping);
        error = page.text("");
        error.setVisibility(View.GONE);
        error.setTextColor(page.t.red);
        error.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        chooseAccount(selected);
        page.heading("사용 승인 정책");
        policy = new VaultLinks.Policy(page, original);
        impactStart = page.body.getChildCount();
        VaultLinks.watch(target, this::impact);
        impact();
        page.action("취소", page::close);
        page.action(review ? "저장 및 재승인" : original == null ? "저장 및 연결" : "변경 저장", this::submit);
    }

    private void clearSecrets() {
        for (EditText input : secrets.values()) input.setText("");
    }

    private void chooseAccount(int position) {
        mappingPanel.removeAllViews();
        mapping.clear();
        compatible = true;
        error.setVisibility(View.GONE);
        account = position == 0 ? null : accounts.get(position - 1);
        for (View v : freshFields) v.setVisibility(account == null ? View.VISIBLE : View.GONE);
        if (account == null) return;
        clearSecrets();
        label.setText("");
        category.setText("일반");
        JSONObject previous =
                str(account, "id").equals(str(original, "item"))
                        ? child(original, "mapping")
                        : obj();
        for (JSONObject field : rows(tool, "fields")) {
            String id = str(field, "id"), kind = str(field, "kind");
            List<String> ids = new ArrayList<>(), labels = new ArrayList<>();
            ids.add("");
            labels.add("필드 선택");
            for (JSONObject candidate : rows(account, "fields")) {
                if (!kind.equals(str(candidate, "kind"))) continue;
                ids.add(str(candidate, "id"));
                labels.add(
                        str(candidate, "label", VaultSettings.kind(kind))
                                + " · "
                                + str(candidate, "id"));
            }
            if (ids.size() == 1) {
                compatible = false;
                report(str(field, "label") + "에 맞는 필드가 없습니다. 다른 계정을 선택하세요.");
                return;
            }
            if (ids.size() == 2 && ids.contains(id) && !previous.has(id)) continue;
            int initial = Math.max(0, ids.indexOf(str(previous, id, id)));
            java.util.function.IntConsumer select =
                    i -> {
                        if (id.equals(ids.get(i)) && !previous.has(id)) mapping.remove(id);
                        else mapping.put(id, ids.get(i));
                        if (compatible) error.setVisibility(View.GONE);
                    };
            select.accept(initial);
            page.select(
                    mappingPanel,
                    str(field, "label") + " (" + id + ")에 사용할 필드",
                    labels,
                    initial,
                    select);
        }
    }

    private void report(String message) {
        error.setText(message);
        error.setVisibility(View.VISIBLE);
        error.post(
                () ->
                        error.requestRectangleOnScreen(
                                new android.graphics.Rect(
                                        0, 0, error.getWidth(), error.getHeight())));
    }

    private boolean moving() {
        return original != null
                && (!str(original, "scope").equals(scope)
                        || !str(original, "target").equals(target.getText().toString()));
    }

    private void impact() {
        page.body.removeViews(impactStart, page.body.getChildCount() - impactStart);
        schedules.clear();
        initial.clear();
        if (moving()) {
            page.text("저장하면 기존 연결이 새 대상과 범위로 이동합니다.").setTextColor(page.t.red);
            if ("chat".equals(str(original, "scope")))
                for (JSONObject plan : links.plans)
                    if (VaultLinks.matches(plan, toolId, str(original, "target")))
                        page.text("기존 예약 보류 · " + str(plan, "title")).setTextColor(page.t.red);
        }
        if (!"chat".equals(scope)) return;
        for (JSONObject plan : links.plans) {
            if (!VaultLinks.matches(plan, toolId, target.getText().toString())) continue;
            if (schedules.isEmpty()) {
                page.heading("함께 변경할 예약");
                page.text("제외한 예약은 계정이 달라지면 보류됩니다. 연결 문제로 보류된 예약을 선택하면 다시 활성화될 수 있습니다.");
            }
            String id = str(plan, "id");
            boolean blocked = plan.optBoolean("blocked") || plan.optInt("blocked") != 0;
            if (!blocked) initial.add(id);
            long next = plan.optLong("next_run_at");
            String when = blocked ? "연결 보류" : next > 0 ? vault.time(next) : "일시중지";
            schedules.put(id, page.check(str(plan, "title", "예약") + " · " + when, !blocked, null));
        }
    }

    private boolean valid() {
        if (target.getText().toString().trim().isEmpty()) {
            target.setError("대상 ID를 입력하세요.");
            target.requestFocus();
            return false;
        }
        if (!compatible) return false;
        if (mapping.containsValue("")) {
            report("도구에 전달할 필드를 선택하세요.");
            return false;
        }
        if (account != null) return true;
        if (label.getText().toString().trim().isEmpty()) {
            label.setError("계정 별칭을 입력하세요.");
            label.requestFocus();
            return false;
        }
        for (JSONObject field : rows(tool, "fields")) {
            EditText input = secrets.get(str(field, "id"));
            if (field.optBoolean("required", true) && input.length() == 0) {
                input.setError("필수 항목입니다.");
                input.requestFocus();
                return false;
            }
        }
        return true;
    }

    private boolean sameMapping() {
        JSONObject before = child(original, "mapping");
        if (before.length() != mapping.size()) return false;
        for (String key : mapping.keySet())
            if (!mapping.get(key).equals(str(before, key))) return false;
        return true;
    }

    private void submit() {
        if (page.saving || !valid()) return;
        Set<String> selected = new LinkedHashSet<>();
        for (Map.Entry<String, CheckBox> e : schedules.entrySet())
            if (e.getValue().isChecked()) selected.add(e.getKey());
        JSONObject body = obj();
        if (!policy.apply(body)) return;
        if (original != null
                && !original.optBoolean("review")
                && !moving()
                && account != null
                && str(account, "id").equals(str(original, "item"))
                && sameMapping()
                && initial.equals(selected)) {
            put(body, "action", "policy");
            put(body, "links", new JSONArray().put(str(original, "revision")));
            vault.save(page, body, "승인 방식을 변경했습니다.");
            return;
        }
        put(body, "action", "bind");
        put(body, "tool_id", toolId);
        put(body, "version", str(tool, "version"));
        put(body, "target", target.getText().toString());
        put(body, "scope", scope);
        put(body, "edit_link", original == null ? JSONObject.NULL : str(original, "revision"));
        put(body, "confirm", true);
        put(body, "schedules", new JSONArray(selected));
        if (!mapping.isEmpty()) put(body, "mapping", new JSONObject(mapping));
        if (account != null) put(body, "item", str(account, "id"));
        else {
            put(body, "label", label.getText().toString().trim());
            put(body, "category", category.getText().toString().trim());
        }
        Runnable save =
                () -> {
                    if (!page.open() || page.saving) return;
                    if (account == null) put(body, "values", Cards.values(secrets, true));
                    vault.save(page, body, original == null ? "도구에 연결했습니다." : "연결 설정을 저장했습니다.");
                };
        if (schedules.isEmpty()) {
            save.run();
            return;
        }
        Page confirm = vault.secure("예약 변경 확인", true);
        confirm.heading(
                "예약 "
                        + schedules.size()
                        + "건 중 "
                        + selected.size()
                        + "건 적용 · "
                        + (schedules.size() - selected.size())
                        + "건 제외");
        confirm.text(
                str(links.accounts.get(str(original, "item")), "label", "미연결")
                        + " → "
                        + str(account, "label", str(body, "label")));
        confirm.text("계정이 바뀌면 제외한 예약은 보류됩니다.");
        confirm.action("취소", confirm::close);
        confirm.action(
                "변경 확인",
                () -> {
                    confirm.close();
                    save.run();
                });
    }
}
