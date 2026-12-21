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

    void approval(JSONObject approval, String path) {
        Page p = new Page(a, str(approval, "title", "실행 승인"));
        JSONObject preview = child(approval, "project_preview");
        if (preview.length() > 0) {
            p.heading(str(preview, "purpose"));
            p.text(str(preview, "expected_changes"));
            p.text(str(preview, "file_impact"));
        }
        p.text(str(approval, "details")).setTextIsSelectable(true);
        List<CheckBox> choices = new ArrayList<>();
        for (JSONObject s : rows(approval, "skill_choices"))
            choices.add(p.check(str(s, "name"), false, null));
        String url = path + "/approvals/" + str(approval, "id");
        java.util.function.Consumer<JSONObject> decide =
                body ->
                        p.save(
                                () -> api.post(url, body),
                                r -> {
                                    p.close();
                                    a.notice("결정을 전달했습니다.");
                                });
        p.action("거절", () -> decide.accept(obj("decision", "deny")));
        if (approval.has("collision")) {
            EditText name = p.input("새 도구 이름", "", 48);
            p.row(
                    "새 이름으로 설치",
                    () ->
                            decide.accept(
                                    obj(
                                            "decision",
                                            "rename",
                                            "name",
                                            name.getText().toString().trim())));
            if (child(approval, "collision").optBoolean("replace"))
                p.row(
                        "기존 스킬 교체 후 설치",
                        () ->
                                Page.confirm(
                                        a,
                                        "기존 스킬을 교체할까요?",
                                        "교체",
                                        () -> decide.accept(obj("decision", "replace"))));
            return;
        }
        if (!choices.isEmpty()) {
            p.action(
                    "선택한 스킬 수정 허용",
                    () -> {
                        JSONArray ids = new JSONArray();
                        for (int i = 0; i < choices.size(); i++)
                            if (choices.get(i).isChecked())
                                ids.put(str(arr(approval, "skill_choices").optJSONObject(i), "id"));
                        if (ids.length() > 0)
                            decide.accept(obj("decision", "skill_choices", "skills", ids));
                    });
            return;
        }
        if (approval.has("execution")) {
            p.text("도구는 외부와 LAN에 연결할 수 있습니다. 자동 승인은 이 키의 일반 대화와 Instant에 공통 적용합니다. 계정 사용은 별도입니다.");
            if (!approval.optBoolean("vault_confirmation")
                    || !"auto".equals(str(child(approval, "execution"), "mode")))
                p.row(
                        "자동 승인",
                        () ->
                                Page.confirm(
                                        a,
                                        "같은 도구의 실행을 자동 승인할까요?",
                                        "자동 승인",
                                        () -> decide.accept(obj("decision", "tool_auto"))));
        }
        if (approval.optBoolean("repeat_read"))
            p.row("이번 요청에서 같은 조회 계속 허용", () -> decide.accept(obj("decision", "read_turn")));
        if (!approval.optBoolean("single_use")
                && !str(approval, "scope").matches("general|general_other"))
            p.row("이번 요청에서 계속 허용", () -> decide.accept(obj("decision", "allow_turn")));
        if (approval.has("runner_service") && "service_terminal".equals(str(approval, "scope")))
            p.row(
                    "이 서비스에서 자동 승인",
                    () ->
                            Page.confirm(
                                    a,
                                    "이 서비스의 파일 수정과 셸 실행을 모두 자동 승인할까요?",
                                    "승인",
                                    () -> decide.accept(obj("decision", "allow_service"))));
        p.action(
                approval.has("packages")
                        ? "전체 설치 승인"
                        : approval.has("skill_edit") ? "이 세션에서 수정 허용" : "이번만 허용",
                () -> decide.accept(obj("decision", "allow")));
    }

    static Map<String, EditText> fields(Page p, JSONArray fields, boolean secret) {
        Map<String, EditText> map = new LinkedHashMap<>();
        for (JSONObject item : rows(fields)) {
            EditText field = p.input(str(item, "label", str(item, "id")), str(item, "value"), 4096);
            if (secret) {
                field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
                field.setInputType(
                        InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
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
        Page p = new Page(a, "추가 확인");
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
        page.load(
                () -> api.get(path + "/controls"),
                info -> {
                    JSONObject secure = child(info, "secure");
                    if (secure.length() > 0) {
                        page.heading("🔒 보안 입력");
                        page.text(str(secure, "name") + " · " + str(secure, "target"));
                        if (secure.optBoolean("stored")) stored(page, path, secure);
                        else page.action(page.body, "보안 입력 열기", () -> challenge(page, path));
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
                    if (!info.isNull("stream")) page.text("실시간 영상은 웹 채팅에서 열 수 있습니다.");
                });
    }

    void challenge(Page p, String path) {
        p.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        p.load(
                () -> api.post(path + "/secure/challenge", null),
                data -> {
                    JSONObject tool = child(data, "tool");
                    p.heading("🔒 보안 입력");
                    p.text(str(tool, "name") + " · " + str(data, "target"));
                    p.text(
                            "보관함에 암호화해 저장합니다. 승인된 도구와 패키지는 원문을 외부·LAN으로 전송할 수 있습니다. 저장하면 남은 요청이"
                                + " 이어집니다. 계정 사용과 실행은 별도로 승인합니다.");
                    List<String> labels = new ArrayList<>();
                    labels.add("새 계정 등록");
                    for (JSONObject account : rows(data, "items"))
                        labels.add(str(account, "label"));
                    int[] which = {0};
                    p.select("계정", labels, 0, i -> which[0] = i);
                    EditText label = p.input("새 계정 별칭", "", 80);
                    Map<String, EditText> inputs = fields(p, arr(tool, "fields"), true);
                    p.text("비밀값 사용 · 수동 승인");
                    p.action(
                            "저장하고 이어서 진행",
                            () -> {
                                JSONObject body =
                                        obj(
                                                "action",
                                                "bind",
                                                "tool_id",
                                                str(tool, "id"),
                                                "version",
                                                str(tool, "version"),
                                                "target",
                                                str(data, "target"),
                                                "scope",
                                                "chat",
                                                "mode",
                                                "ask",
                                                "conditions",
                                                obj(),
                                                "revision",
                                                str(data, "revision"),
                                                "confirm",
                                                true,
                                                "nonce",
                                                str(data, "nonce"),
                                                "schedules",
                                                new JSONArray());
                                try {
                                    if (which[0] > 0)
                                        body.put(
                                                "item",
                                                str(
                                                        arr(data, "items")
                                                                .optJSONObject(which[0] - 1),
                                                        "id"));
                                    else
                                        body.put("label", label.getText().toString().trim())
                                                .put("category", "일반")
                                                .put("values", values(inputs, true));
                                } catch (JSONException e) {
                                    return;
                                }
                                p.lock(true);
                                a.run(
                                        () -> api.post(path + "/secure/deliver", body),
                                        r -> {
                                            p.lock(false);
                                            p.clear();
                                            stored(p, path, r);
                                        },
                                        e -> {
                                            p.lock(false);
                                            a.notice(a.error(e));
                                            load(p, path);
                                        });
                            });
                });
    }

    void stored(Page p, String path, JSONObject receipt) {
        p.text("계정을 저장하고 연결했습니다.");
        String id = str(receipt, "resume_turn");
        if (id.isEmpty()) {
            p.text("이어갈 요청이 없거나 맥락이 만료됐습니다.");
            return;
        }
        String turn = path.substring(0, path.indexOf("/turns/")) + "/turns/" + id;
        TextView status = p.text("실행 상태 확인 중…");
        LinearLayout content = p.add(R.layout.view_choices);
        p.action(
                "작업 취소",
                () ->
                        p.save(
                                () -> api.post(turn + "/cancel", null),
                                r -> status.setText("취소 요청 중…")));
        Runnable check =
                new Runnable() {
                    public void run() {
                        if (!p.open()) return;
                        a.run(
                                () -> api.get(turn),
                                r -> {
                                    if (!p.open()) return;
                                    content.removeAllViews();
                                    c.transcript.approvals(content, r, turn);
                                    status.setText(
                                            str(
                                                    child(r, "message"),
                                                    "content",
                                                    str(r, "error", str(r, "status"))));
                                    if (running(r)) a.ui.postDelayed(this, 3000);
                                    else p.footer.removeAllViews();
                                },
                                e -> {
                                    status.setText(a.error(e));
                                    p.action(content, "상태 다시 확인", this);
                                });
                    }
                };
        check.run();
    }
}
