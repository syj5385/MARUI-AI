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
        if (!approval.isNull("vault_review")
                || !approval.isNull("execution")
                || approval.optBoolean("temporary_secret")) {
            c.transcript.reviews.mount(
                    p.body, path + "/approvals/" + str(approval, "id"), approval, false);
            return;
        }
        JSONObject preview = child(approval, "project_preview");
        if (preview.length() > 0) {
            p.heading(str(preview, "purpose"));
            p.text(str(preview, "expected_changes"));
            p.text(str(preview, "file_impact"));
        }
        String raw = str(approval, "details");
        JSONObject data = Approvals.parse(raw);
        if (data != null) {
            if (data.optJSONObject("entry") != null && data.has("source")) {
                JSONObject entry = child(data, "entry");
                p.text(str(entry, "description"));
                p.text(
                        "사용 권한 · "
                                + Approvals.permissions(a.theme, arr(entry, "operations"), false));
                for (JSONObject f : rows(entry, "secret_fields"))
                    p.text("전달 정보 · " + str(f, "label"));
            } else if (str(data, "action").equals("import")) {
                p.text("설치할 패키지 · " + str(data, "package"));
                p.text("가져올 파일 · " + str(data, "name"));
                JSONArray files = arr(data, "files");
                for (int i = 0; i < files.length(); i++) p.text(files.optString(i));
            } else if (str(data, "action").equals("optimize")) {
                p.text("요청 위치 · " + (str(data, "channel").equals("instant") ? "Instant" : "일반 대화"));
                p.text("현재 키에 저장한 최적화 설정을 사용합니다. 적용할 조건은 기술 정보에서 확인하세요.");
            } else if (data.has("source") && data.has("language")) {
                p.text(
                        "실행 환경 · "
                                + str(data, "language")
                                + "\n파일 변경 가능성이 있습니다. 승인 전에 기술 정보에서 실제 명령을 확인하세요.");
            } else
                c.transcript.reviews.inputs(
                        p.body, data.has("rawInput") ? child(data, "rawInput") : data, null);
            TextView technical = p.text(raw);
            technical.setTextIsSelectable(true);
            technical.setVisibility(View.GONE);
            p.action(
                    p.body,
                    "기술 정보",
                    () ->
                            technical.setVisibility(
                                    technical.getVisibility() == View.GONE
                                            ? View.VISIBLE
                                            : View.GONE));
        } else p.text(raw).setTextIsSelectable(true);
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
                                    c.syncActive();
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
                        if (!secure.isNull("temporary")) {
                            String file = str(child(secure, "temporary"), "name");
                            if (!file.isEmpty()) page.text("대상 파일 · " + file);
                            page.text(
                                    "이 대화의 대상에만 임시로 연결합니다. 보관함에 등록하지 않으며 파일이나 대화 기록을 삭제하면 함께"
                                            + " 삭제됩니다.");
                        }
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
        p.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        p.load(
                () -> api.post(path + "/secure/challenge", null),
                data -> {
                    JSONObject tool = child(data, "tool");
                    p.heading("🔒 보안 입력");
                    p.text(str(tool, "name") + " · " + str(data, "target"));
                    if (!data.isNull("temporary")) {
                        temporary(p, path, data, tool);
                        return;
                    }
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

    void temporary(Page p, String path, JSONObject data, JSONObject tool) {
        String file = str(child(data, "temporary"), "name");
        if (!file.isEmpty()) p.text("대상 파일 · " + file);
        p.text("도구 버전 · " + str(tool, "version"));
        p.text(
                tool.optBoolean("local_file")
                        ? "현재 대화에만 암호화해 저장합니다. 승인한 도구와 패키지가 암호를 받으며 실행 중 외부·LAN 통신은 차단됩니다."
                        : "현재 대화에만 암호화해 저장합니다. 승인한 도구와 패키지가 원문을 받아 외부·LAN으로 전송할 수 있습니다.");
        Map<String, EditText> inputs = fields(p, arr(tool, "fields"), true);
        p.text("같은 대상의 기존 임시 입력을 교체하고 남은 요청을 이어갑니다. 실행할 때마다 사용 승인을 받습니다.");
        p.action(
                "취소",
                () -> {
                    values(inputs, true);
                    load(p, path);
                });
        p.action(
                "임시 연결하고 계속",
                () -> {
                    if (p.saving) return;
                    for (JSONObject f : rows(tool, "fields")) {
                        EditText input = inputs.get(str(f, "id"));
                        if (f.optBoolean("required", true) && input.length() == 0) {
                            input.setError("필수 입력입니다.");
                            input.requestFocus();
                            return;
                        }
                    }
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
                    p.lock(true);
                    a.run(
                            () -> {
                                try {
                                    return api.post(path + "/secure/deliver", body);
                                } finally {
                                    body.remove("values");
                                    body.remove("nonce");
                                }
                            },
                            result -> {
                                p.lock(false);
                                p.clear();
                                stored(p, path, result);
                            },
                            error -> {
                                p.lock(false);
                                if (!p.open()) return;
                                a.notice(a.error(error));
                                load(p, path);
                            });
                });
    }

    void stored(Page p, String path, JSONObject receipt) {
        p.text(!receipt.isNull("temporary") ? "이 대화에 임시 비밀값을 연결했습니다." : "계정을 저장하고 연결했습니다.");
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
                                    c.transcript.reviews.notices(content, r);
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
