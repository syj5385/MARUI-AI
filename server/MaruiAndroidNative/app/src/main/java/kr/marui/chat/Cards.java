package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.text.InputType;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

final class Cards {
    final Chat c;
    final MainActivity a;
    final Gateway api;

    Cards(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
    }

    static Map<String, EditText> fields(Page p, JSONArray fields, boolean secret) {
        Map<String, EditText> map = new LinkedHashMap<>();
        for (JSONObject item : rows(fields)) {
            EditText field = p.input(str(item, "label", str(item, "id")), str(item, "value"), 4096);
            if (secret) {
                if (item.optBoolean("required", true)) field.setHint("필수");
                field.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
                field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
                field.setInputType(
                        InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                                | (str(item, "kind").matches("ssh_key|certificate|custom")
                                        ? InputType.TYPE_TEXT_FLAG_MULTI_LINE : 0));
            }
            map.put(str(item, "id"), field);
        }
        return map;
    }

    static JSONObject values(Map<String, EditText> map, boolean clear) {
        JSONObject body = obj();
        map.forEach(
                (id, input) -> {
                    String text = input.getText().toString();
                    if (clear) input.setText("");
                    try {
                        if (!clear || !text.isEmpty()) body.put(id, text);
                    } catch (JSONException ignored) {
                    }
                });
        return body;
    }

    void question(String path, JSONObject q) {
        Page p = new Page(a, "추가 확인", Page.Size.COMPACT);
        p.text(str(q, "question"));
        Map<String, EditText> fields = fields(p, arr(q, "fields"), false);
        JSONArray choices = arr(q, "choices");
        for (int i = 0; i < choices.length(); i++) {
            String choice = choices.optString(i);
            p.action(
                    p.body,
                    choice,
                    () -> {
                        JSONObject inputs = values(fields, false);
                        p.save(
                                () ->
                                        api.post(
                                                path + "/answer",
                                                obj(
                                                        "id",
                                                        str(q, "id"),
                                                        "choice",
                                                        choice,
                                                        "inputs",
                                                        inputs)),
                                r -> p.close());
                    });
        }
    }

    void controls(JSONObject file) {
        String path = str(file, "url");
        if (!path.matches(
                "/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}/artifacts/[0-9]+")) return;
        Page page = new Page(a, "실행 및 실시간 보기");
        load(page, path);
    }

    void load(Page page, String path) {
        if (page.inline != null) {
            page.clear();
            page.inline.protect(false);
        }
        page.load(
                () -> api.get(path + "/controls"),
                info -> {
                    JSONObject secure = child(info, "secure");
                    if (page.inline != null && secure.length() == 0) {
                        page.text("보안 입력을 확인할 수 없습니다.");
                        return;
                    }
                    if (secure.length() > 0) {
                        page.heading("🔒 보안 입력");
                        page.text(str(secure, "name") + " · " + str(secure, "target"));
                        if (!secure.isNull("temporary")) {
                            String file = str(child(secure, "temporary"), "name");
                            if (!file.isEmpty()) page.text("대상 파일 · " + file);
                            page.text(
                                    "이 대화의 대상에만 임시로 연결합니다. 보관함에 등록하지 않으며 파일이나 대화 기록을 삭제하면 함께"
                                            + " 삭제됩니다.");
                        }
                        if (secure.optBoolean("stored")) {
                            if (page.inline != null) {
                                page.text(secure.isNull("resume_turn") ? "연결 완료 · 이어갈 요청이 없습니다."
                                        : "연결 완료 · 진행 상황과 결과는 대화에서 확인하세요.");
                            } else stored(page, path, secure);
                            return;
                        }
                        page.action(page.body, "보안 입력 열기", () -> challenge(page, path));
                        return;
                    }
                    for (JSONObject action : rows(info, "actions")) {
                        page.heading(str(action, "label"));
                        Map<String, EditText> inputs = fields(page, arr(action, "inputs"), false);
                        TextView output = page.text(str(child(action, "last"), "result"));
                        output.setTextIsSelectable(true);
                        String[] request = {"", ""};
                        page.action(
                                page.body,
                                str(action, "label"),
                                () -> {
                                    JSONObject body = values(inputs, false);
                                    Page.confirm(
                                            a,
                                            str(action, "label") + "\n" + body,
                                            "실행 확인",
                                            () -> {
                                                if (!request[0].equals(body.toString())) {
                                                    request[0] = body.toString();
                                                    request[1] = uid();
                                                }
                                                output.setText("실행 중…");
                                                page.invoke(
                                                        path + "/actions/" + str(action, "id"),
                                                        obj(
                                                                "request_id",
                                                                request[1],
                                                                "inputs",
                                                                body),
                                                        r -> {
                                                            request[0] = "";
                                                            output.setText(r.toString());
                                                            Previews.Card preview =
                                                                    c.transcript.previews.cache.get(
                                                                            "html:" + path);
                                                            if (preview instanceof HtmlPreview html)
                                                                html.post(
                                                                        obj(
                                                                                "type",
                                                                                "marui-action-result",
                                                                                "id",
                                                                                str(action, "id"),
                                                                                "result",
                                                                                r));
                                                        },
                                                        e -> {
                                                            output.setText(
                                                                    a.error(e)
                                                                            + "\n"
                                                                            + "실행 결과를 확인한 후 다시"
                                                                            + " 시도하세요.");
                                                        });
                                            });
                                });
                    }
                    if (info.has("stream")
                            && child(info, "stream").has("tool_id")
                            && arr(info, "actions").length() == 0)
                        page.text("이 카드는 대화창의 실시간 보기에서 재생할 수 있습니다.");
                    if (!info.isNull("stream") && !child(info, "stream").has("tool_id")) {
                        JSONObject stream = child(info, "stream");
                        c.transcript.previews.attach(
                                page.body,
                                obj(
                                        "url",
                                        path,
                                        "name",
                                        str(stream, "label", "실시간 영상"),
                                        "tool_stream",
                                        false),
                                "live");
                    }
                });
    }

    void challenge(Page p, String path) {
        if (p.inline != null) p.inline.protect(true);
        else p.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        p.load(
                () -> api.post(path + "/secure/challenge", null),
                data -> {
                    if (p.inline != null) p.inline.anchor();
                    JSONObject tool = child(data, "tool");
                    p.heading("🔒 보안 입력");
                    p.text(str(tool, "name") + " · " + str(data, "target"));
                    String version = str(tool, "version");
                    p.text(str(tool, "name") + " · " + version.substring(0, Math.min(10, version.length())));
                    if (!data.isNull("temporary")) {
                        temporary(p, path, data, tool);
                        return;
                    }
                    p.text("입력한 값은 이 키의 보관함에 암호화해 영구 저장합니다. 수정과 삭제는 설정에서만 가능합니다. 승인된 도구와 패키지는 원문을 받아 외부·LAN으로 전송할 수 있습니다. 접속 대상 제한은 없습니다.");
                    JSONArray defs = arr(tool, "fields");
                    for (JSONObject f : rows(defs))
                        p.text(str(f, "label") + " · " + str(f, "purpose"));
                    p.text("대상 ID · " + str(tool, "target"));
                    p.text(str(data, "target"));
                    List<String> labels = new ArrayList<>();
                    labels.add("새 계정 등록");
                    for (JSONObject account : rows(data, "items")) labels.add(str(account, "label"));
                    List<View> fresh = new ArrayList<>();
                    Dropdown account = p.select("보관함 항목", labels, 0, i -> {
                        for (View v : fresh) {
                            if (i > 0 && v instanceof EditText e) e.setText("");
                            v.setVisibility(i == 0 ? View.VISIBLE : View.GONE);
                        }
                    });
                    int start = p.body.getChildCount();
                    EditText label = p.input("계정 별칭", "", 80);
                    EditText category = p.input("카테고리", "일반", 48);
                    Map<String, EditText> inputs = fields(p, defs, true);
                    for (int i = start; i < p.body.getChildCount(); i++) fresh.add(p.body.getChildAt(i));
                    VaultLinks.Policy policy = new VaultLinks.Policy(p, obj("mode", "ask"));
                    p.text("저장 후 이 대화에서 남은 요청을 이어갑니다. 선택한 비밀값 사용 방식은 이 도구와 대상에 적용되며 도구 실행 승인은 별도입니다.");
                    cancel(p, path, inputs);
                    p.action("저장하고 이어서 진행", () -> {
                        if (p.saving) return;
                        int which = account.getSelectedItemPosition();
                        if (which == 0 && label.getText().toString().trim().isEmpty()) {
                            label.setError("계정 별칭을 입력하세요.");
                            label.requestFocus();
                            return;
                        }
                        if (which == 0 && !valid(defs, inputs)) return;
                        JSONObject body = obj("action", "bind", "tool_id", str(tool, "id"),
                                "version", version, "target", str(data, "target"), "scope", "chat",
                                "revision", data.opt("revision"), "confirm", true,
                                "nonce", str(data, "nonce"), "schedules", new JSONArray());
                        if (!policy.apply(body)) return;
                        if (which > 0) {
                            VaultSettings.put(body, "item", str(arr(data, "items").optJSONObject(which - 1), "id"));
                        } else {
                            VaultSettings.put(body, "label", label.getText().toString().trim());
                            String group = category.getText().toString().trim();
                            VaultSettings.put(body, "category", group.isEmpty() ? "일반" : group);
                            VaultSettings.put(body, "values", values(inputs, true));
                        }
                        deliver(p, path, body);
                    });
                });
    }

    boolean valid(JSONArray defs, Map<String, EditText> inputs) {
        for (JSONObject f : rows(defs)) {
            EditText input = inputs.get(str(f, "id"));
            if (f.optBoolean("required", true) && input.length() == 0) {
                input.setError("필수 입력입니다.");
                input.requestFocus();
                return false;
            }
        }
        return true;
    }

    void cancel(Page p, String path, Map<String, EditText> inputs) {
        p.action("취소", () -> {
            if (p.saving) return;
            values(inputs, true);
            load(p, path);
        });
    }

    void temporary(Page p, String path, JSONObject data, JSONObject tool) {
        String file = str(child(data, "temporary"), "name");
        if (!file.isEmpty()) p.text("대상 파일 · " + file);
        p.text(
                tool.optBoolean("local_file")
                        ? "현재 대화에만 암호화해 저장합니다. 승인한 도구와 패키지가 암호를 받으며 실행 중 외부·LAN 통신은 차단됩니다."
                        : "현재 대화에만 암호화해 저장합니다. 승인한 도구와 패키지가 원문을 받아 외부·LAN으로 전송할 수 있습니다.");
        Map<String, EditText> inputs = fields(p, arr(tool, "fields"), true);
        p.text("같은 대상의 기존 임시 입력을 교체하고 남은 요청을 이어갑니다. 실행할 때마다 사용 승인을 받습니다.");
        cancel(p, path, inputs);
        p.action("임시 연결하고 계속", () -> {
                    if (p.saving || !valid(arr(tool, "fields"), inputs)) return;
                    JSONObject body =
                            obj(
                                    "action",
                                    "temporary",
                                    "tool_id",
                                    str(tool, "id"),
                                    "version",
                                    str(tool, "version"),
                                    "target",
                                    str(data, "target"),
                                    "revision",
                                    data.opt("revision"),
                                    "nonce",
                                    str(data, "nonce"),
                                    "confirm",
                                    true,
                                    "values",
                                    values(inputs, true));
                    deliver(p, path, body);
                });
    }

    void deliver(Page p, String path, JSONObject body) {
        p.lock(true);
        p.clear();
        p.text("연결 중…");
        a.run(() -> {
            try {
                return api.post(path + "/secure/deliver", body);
            } catch (Exception e) {
                // A lost response must never cause a second submission.
                JSONObject state = child(api.get(path + "/controls"), "secure");
                if (state.optBoolean("stored")) return state;
                throw e;
            } finally {
                body.remove("values");
                body.remove("nonce");
            }
        }, result -> {
            p.lock(false);
            p.clear();
            stored(p, path, result);
        }, error -> {
            p.lock(false);
            if (!p.open()) return;
            a.notice(a.error(error));
            load(p, path);
        });
    }

    void stored(Page p, String path, JSONObject receipt) {
        p.text(!receipt.isNull("temporary") ? "이 대화에 임시 비밀값을 연결했습니다." : "계정을 저장하고 연결했습니다.");
        if (p.inline != null) p.inline.protect(false);
        String id = str(receipt, "resume_turn");
        if (id.isEmpty()) {
            p.text("이어갈 요청이 없거나 맥락이 만료됐습니다.");
            return;
        }
        if (p.inline != null) p.text("진행 상황과 결과는 대화에서 확인하세요.");
        p.close();
        if (api != a.api || !path.startsWith(c.path() + "/turns/")) return;
        if (c.transcript.find(id) < 0) {
            c.transcript.upsert(obj("turn_id", id, "status", "queued"), false);
            c.watch(id);
            c.queue();
        } else c.syncActive();
        c.bottom();
        c.controls();
    }
}
