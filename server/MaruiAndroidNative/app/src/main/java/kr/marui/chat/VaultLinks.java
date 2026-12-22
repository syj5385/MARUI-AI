package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.VaultSettings.put;

import android.text.*;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

/** The settings catalog contains aliases and field metadata, never stored values. */
final class VaultLinks {
    final VaultSettings vault;
    final Page p;
    final Map<String, JSONObject> tools = new LinkedHashMap<>(), accounts = new LinkedHashMap<>();
    final List<JSONObject> links, plans;
    final Set<JSONObject> selected = new LinkedHashSet<>();
    private TextView count;
    private Button detach, policy;

    VaultLinks(VaultSettings vault) {
        this.vault = vault;
        p = vault.p;
        for (JSONObject tool : rows(vault.data, "tools")) tools.put(str(tool, "id"), tool);
        for (JSONObject item : rows(vault.data, "items")) accounts.put(str(item, "id"), item);
        links = rows(vault.data, "links");
        plans = rows(vault.data, "schedules");
    }

    static void watch(EditText field, Runnable action) {
        field.addTextChangedListener(
                new TextWatcher() {
                    public void beforeTextChanged(
                            CharSequence s, int start, int count, int after) {}

                    public void afterTextChanged(Editable s) {
                        action.run();
                    }

                    public void onTextChanged(CharSequence s, int start, int before, int count) {}
                });
    }

    private JSONObject scope(JSONObject link) {
        for (JSONObject scope : rows(tools.get(str(link, "tool_id")), "scopes"))
            if (str(scope, "id").equals(str(link, "scope"))) return scope;
        return null;
    }

    String title(JSONObject link) {
        JSONObject tool = tools.get(str(link, "tool_id"));
        return str(tool, "name", "이전 도구") + " · " + str(link, "target");
    }

    String detail(JSONObject link) {
        return str(accounts.get(str(link, "item")), "label", "계정 없음")
                + " · "
                + str(
                        scope(link),
                        "name",
                        "chat".equals(str(link, "scope")) ? "일반 · Instant" : "서비스");
    }

    String grant(JSONObject link) {
        if (scope(link) == null) return "연결 사용 불가 · 해제만 가능";
        if (link.optBoolean("review")) return "재승인 필요";
        return Policy.description(link);
    }

    void render() {
        p.bar("연결 " + links.size() + "개", vault::load, this::chooseTool)
                .findViewById(R.id.newItem)
                .setContentDescription("신규 연결");
        if (links.isEmpty()) {
            p.text("연결된 도구가 없습니다. + 버튼을 눌러 새 연결을 추가하세요.");
            return;
        }
        p.text("연필을 눌러 연결을 편집하거나 여러 개를 선택해 함께 변경하세요.").setTextColor(p.t.muted);
        EditText query = p.input("", "", 256);
        query.setSingleLine();
        query.setHint("연결 검색 · 도구, 대상 ID 또는 계정");
        query.setContentDescription(query.getHint());
        count = p.text("");
        count.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        detach = p.action("연결 해제", () -> batch(false));
        policy = p.action("승인 방식 변경", () -> batch(true));
        int first = p.body.getChildCount();
        Runnable draw =
                () -> {
                    p.body.removeViews(first, p.body.getChildCount() - first);
                    selected.clear();
                    sync();
                    String term = query.getText().toString().trim().toLowerCase(Locale.ROOT);
                    for (JSONObject link : links) {
                        String name = title(link), info = detail(link), status = grant(link);
                        if (!(name + " " + info + " " + str(link, "tool_id") + " " + status)
                                .toLowerCase(Locale.ROOT)
                                .contains(term)) continue;
                        View row = p.add(R.layout.item_vault_link);
                        row.<TextView>findViewById(R.id.label).setText(name);
                        row.<TextView>findViewById(R.id.detail).setText(info);
                        TextView badge = row.findViewById(R.id.grant);
                        badge.setText(status);
                        boolean editable = scope(link) != null;
                        badge.setTextColor(
                                !editable || link.optBoolean("review")
                                        ? p.t.red
                                        : p.t.approvalAction);
                        ImageButton edit = row.findViewById(R.id.editItem);
                        edit.setContentDescription(name + " · " + info + " 연결 정보 수정");
                        if (editable)
                            edit.setOnClickListener(
                                    v ->
                                            new VaultLinkEditor(
                                                            this,
                                                            tools.get(str(link, "tool_id")),
                                                            link)
                                                    .open());
                        else edit.setVisibility(View.GONE);
                        CheckBox box = row.findViewById(R.id.choice);
                        box.setContentDescription(name + " · " + info + " · " + status);
                        box.setOnCheckedChangeListener(
                                (v, on) -> {
                                    if (on) selected.add(link);
                                    else selected.remove(link);
                                    sync();
                                });
                        row.findViewById(R.id.linkInfo).setOnClickListener(v -> box.performClick());
                    }
                    if (first == p.body.getChildCount()) p.text("검색 결과가 없습니다.");
                };
        watch(query, draw);
        draw.run();
    }

    private void sync() {
        boolean blocked = false;
        for (JSONObject link : selected)
            if (link.optBoolean("review") || scope(link) == null) blocked = true;
        count.setText(
                vault.a.getString(
                        blocked ? R.string.vault_selection_blocked : R.string.vault_selected,
                        selected.size()));
        count.setTextColor(blocked ? p.t.red : p.t.muted);
        detach.setEnabled(!selected.isEmpty());
        policy.setEnabled(!selected.isEmpty() && !blocked);
        detach.setTextColor(p.t.red);
        detach.setAlpha(detach.isEnabled() ? 1f : .4f);
        policy.setAlpha(policy.isEnabled() ? 1f : .4f);
    }

    private void chooseTool() {
        Page dialog = vault.secure("신규 연결", true);
        for (JSONObject tool : tools.values()) {
            if (arr(tool, "scopes").length() == 0) continue;
            List<String> labels = new ArrayList<>();
            for (JSONObject f : rows(tool, "fields")) labels.add(str(f, "label"));
            dialog.row(
                    str(tool, "name"),
                    String.join(", ", labels),
                    () -> {
                        dialog.close();
                        new VaultLinkEditor(this, tool, null).open();
                    });
        }
        if (dialog.body.getChildCount() == 0) dialog.text("비밀값을 사용할 수 있는 도구가 없습니다.");
        dialog.action("취소", dialog::close);
    }

    static boolean matches(JSONObject plan, String tool, String target) {
        return tool.equals(str(plan, "tool_id")) && target.equals(str(plan, "target"));
    }

    private void batch(boolean change) {
        if (selected.isEmpty() || change && !policy.isEnabled()) return;
        Page dialog = vault.secure(change ? "승인 방식 변경" : "연결 해제", true);
        JSONArray revisions = new JSONArray();
        for (JSONObject link : selected) {
            dialog.row(title(link), detail(link) + "\n" + grant(link), null);
            revisions.put(str(link, "revision"));
        }
        Policy editor =
                change
                        ? new Policy(
                                dialog, selected.size() == 1 ? selected.iterator().next() : null)
                        : null;
        if (!change) {
            dialog.text("연결을 해제하면 관련 예약이 보류됩니다. 보관함의 값은 유지됩니다.").setTextColor(p.t.red);
            for (JSONObject plan : plans)
                for (JSONObject link : selected) {
                    if ("chat".equals(str(link, "scope"))
                            && matches(plan, str(link, "tool_id"), str(link, "target"))) {
                        dialog.text("예약 · " + str(plan, "title"));
                        break;
                    }
                }
        }
        dialog.action("취소", dialog::close);
        Button submit =
                dialog.action(
                        change ? "적용" : "연결 해제",
                        () -> {
                            JSONObject request =
                                    obj("action", change ? "policy" : "detach", "links", revisions);
                            if (change && !editor.apply(request)) return;
                            vault.save(dialog, request, change ? "승인 방식을 변경했습니다." : "연결을 해제했습니다.");
                        });
        if (!change) submit.setTextColor(p.t.red);
    }

    static final class Policy {
        static final List<String> MODES = Arrays.asList("ask", "conditional", "auto"),
                LABELS = Arrays.asList("수동 승인", "조건부 승인", "자동 승인"),
                CHANNELS = Arrays.asList("", "general", "instant", "schedule", "service"),
                NAMES = Arrays.asList("전체", "일반", "Instant", "예약", "서비스");
        final EditText field, value;
        final Dropdown mode, channel;
        final List<View> controls = new ArrayList<>();
        final JSONObject rule;

        static String description(JSONObject link) {
            int index = MODES.indexOf(str(link, "mode"));
            if (index != 1) return index < 0 ? "승인 방식 확인 필요" : LABELS.get(index);
            JSONObject rule = child(link, "conditions");
            int channel = CHANNELS.indexOf(str(rule, "channel"));
            return LABELS.get(index)
                    + " · "
                    + NAMES.get(Math.max(0, channel))
                    + " · "
                    + str(rule, "field")
                    + " = "
                    + str(rule, "equals");
        }

        Policy(Page dialog, JSONObject link) {
            rule = child(link, "conditions");
            mode = dialog.select("비밀값 사용", LABELS, MODES.indexOf(str(link, "mode")), this::toggle);
            int first = dialog.body.getChildCount();
            field = dialog.input("입력 필드", str(rule, "field", "action"), 64);
            value = dialog.input("허용할 값", str(rule, "equals"), 2048);
            channel =
                    dialog.select("허용 범위", NAMES, CHANNELS.indexOf(str(rule, "channel")), i -> {});
            for (int i = first; i < dialog.body.getChildCount(); i++)
                controls.add(dialog.body.getChildAt(i));
            toggle(mode.getSelectedItemPosition());
            dialog.text(
                            "수동은 매번 확인하고, 조건부는 입력값과 범위가 일치할 때만 자동 승인합니다. 자동은 매번 확인하지 않습니다. 도구 실행"
                                    + " 승인은 별도입니다.")
                    .setTextColor(dialog.t.muted);
        }

        void toggle(int i) {
            for (View v : controls) v.setVisibility(i == 1 ? View.VISIBLE : View.GONE);
        }

        boolean apply(JSONObject body) {
            int index = mode.getSelectedItemPosition();
            JSONObject conditions = obj();
            if (index == 1) {
                String name = field.getText().toString().trim(),
                        expected = value.getText().toString();
                if (name.isEmpty()) {
                    field.setError("입력 필드를 지정하세요.");
                    field.requestFocus();
                    return false;
                }
                put(conditions, "field", name);
                // Preserve the type of existing boolean and integer conditions.
                put(
                        conditions,
                        "equals",
                        rule.has("equals") && expected.equals(str(rule, "equals"))
                                ? rule.opt("equals")
                                : expected);
                if (channel.getSelectedItemPosition() > 0)
                    put(conditions, "channel", CHANNELS.get(channel.getSelectedItemPosition()));
            }
            put(body, "mode", MODES.get(index));
            put(body, "conditions", conditions);
            return true;
        }
    }
}
