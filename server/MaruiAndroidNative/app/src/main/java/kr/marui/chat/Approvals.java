package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.Typeface;
import android.os.SystemClock;
import android.view.*;
import android.widget.*;

import androidx.core.view.ViewCompat;

import org.json.*;

import java.lang.ref.WeakReference;
import java.util.*;

/**
 * Approvals are scoped to an exact server turn and permission request. A link challenge has its own
 * endpoint and never calls chat, retry or tool execution.
 */
final class Approvals {
    static final String LINK_ONLY = "계정 연결만 갱신했습니다. 이전 작업은 실행하지 않았습니다. 기기 제어 등은 별도로 요청하세요.";
    final Chat chat;
    final MainActivity a;
    final Map<String, State> states = new HashMap<>();

    static final class State {
        boolean expanded, busy, done;
        String feedback = "", nonce = "";
        long until;
        JSONObject review;
        WeakReference<LinearLayout> host = new WeakReference<>(null);
    }

    Approvals(Chat c) {
        chat = c;
        a = c.a;
    }

    void clear() {
        states.clear();
    }

    static JSONObject parse(String line) {
        try {
            return new JSONObject(line);
        } catch (JSONException invalid) {
            return null;
        }
    }

    static String value(Object v) {
        if (v == null || v == JSONObject.NULL) return "지정 안 함";
        if (v instanceof Boolean b) return b ? "예" : "아니요";
        return v.toString().isEmpty() ? "빈 값" : v.toString();
    }

    static String permissions(Appearance theme, JSONArray list, boolean omitNetwork) {
        List<String> names = new ArrayList<>();
        for (int i = 0; i < list.length(); i++) {
            String op = list.optString(i);
            if (omitNetwork && op.equals("gateway.network")) continue;
            names.add(str(child(theme.labels, "approvalOperations"), op, op));
        }
        return String.join(", ", names);
    }

    String field(String key) {
        return str(child(a.theme.labels, "approvalFields"), key, key);
    }

    void fact(LinearLayout body, String key, String text) {
        if (text.isEmpty()) return;
        TextView v = chat.transcript.label(body, key.isEmpty() ? text : key + "  ·  " + text);
        v.setTextIsSelectable(true);
    }

    String account(LinearLayout body, JSONObject link) {
        String mode = str(link, "mode");
        String policy = mode.equals("auto") ? "자동 승인" : "사용할 때마다 확인";
        JSONObject rule = child(link, "conditions");
        if (mode.equals("conditional")) {
            String channel =
                    switch (str(rule, "channel")) {
                        case "general" -> "일반 대화";
                        case "instant" -> "Instant";
                        case "service" -> "서비스";
                        case "schedule" -> "예약";
                        default -> "모든 채널";
                    };
            policy =
                    channel
                            + "에서 "
                            + field(str(rule, "field"))
                            + " 값이 ‘"
                            + value(rule.opt("equals"))
                            + "’일 때 자동 승인";
        }
        fact(body, "사용 계정", str(link, "alias"));
        fact(body, "대상", str(link, "target"));
        fact(body, "도구", str(link, "name"));
        fact(body, "사용 범위", str(link, "scope"));
        fact(body, "계정 사용", policy);
        List<String> technical = new ArrayList<>();
        technical.add("도구 버전 · " + str(link, "version"));
        technical.add("대상 필드 · " + str(link, "target_field"));
        for (JSONObject f : rows(link, "fields")) {
            String name = str(f, "label"), source = str(f, "source"), id = str(f, "id");
            fact(body, "전달 정보", name + " · " + str(f, "purpose"));
            technical.add(name + " · " + source + (source.equals(id) ? "" : " → " + id));
        }
        if (mode.equals("conditional")) technical.add("승인 조건 · " + rule);
        fact(body, "", "도구와 설치된 패키지가 위 인증 정보를 원문으로 받아 인터넷이나 내부 네트워크로 보낼 수 있습니다.");
        return String.join("\n", technical);
    }

    void inputs(LinearLayout body, JSONObject args, String target) {
        int shown = 0, more = 0;
        for (Iterator<String> it = args.keys(); it.hasNext(); ) {
            String key = it.next();
            Object o = args.opt(key);
            if ((key.equals("account") || key.equals("target"))
                    && target != null
                    && target.equals(o)) continue;
            if (shown >= 8
                    || key.matches("command|code|source|script|sql|content")
                    || o instanceof JSONObject
                    || o instanceof JSONArray
                    || value(o).length() > 160) {
                more++;
                continue;
            }
            if (key.matches("action|operation|mode") && "list".equals(o)) fact(body, "작업", "목록 조회");
            else fact(body, field(key), value(o));
            shown++;
        }
        if (more > 0) fact(body, "추가 입력", more + "개 · 기술 정보에서 원문을 확인하세요.");
    }

    String execution(LinearLayout body, JSONObject approval) {
        String raw = str(approval, "details");
        String[] lines = raw.split("\n");
        JSONObject job = parse(lines.length > 0 ? lines[0] : ""),
                info = child(approval, "execution");
        String target = null;
        if (job != null && job.optJSONObject("arguments") != null) {
            for (int i = 1; i < lines.length; i++) {
                JSONObject meta = parse(lines[i]);
                if (meta != null && meta.has("대상")) {
                    target = str(meta, "대상");
                    fact(body, "대상", target);
                    fact(body, "사용 계정", str(meta, "계정 별칭"));
                    List<String> fields = new ArrayList<>();
                    JSONArray defs = arr(meta, "허용 필드");
                    for (int n = 0; n < defs.length(); n++) fields.add(defs.optString(n));
                    fact(body, "전달 정보", String.join(", ", fields));
                } else if (meta != null && meta.has("이전 첨부 파일"))
                    fact(body, "이전 첨부 파일", str(meta, "이전 첨부 파일"));
                else if (meta != null)
                    fact(body, "첨부 파일", str(child(meta, "현재 대화에서 이번 실행만 허용"), "name"));
                else fact(body, "", lines[i]);
            }
            inputs(body, child(job, "arguments"), target);
        } else if (!raw.isEmpty())
            fact(body, "", raw.trim().startsWith("{") ? "기술 정보에서 실행할 입력을 확인하세요." : raw);
        JSONArray ops = arr(info, "operations");
        fact(body, "사용 권한", permissions(a.theme, ops, true));
        fact(
                body,
                "네트워크",
                Boolean.FALSE.equals(info.opt("direct"))
                        ? "외부 및 내부 통신 차단"
                        : "인터넷과 내부 네트워크에 직접 연결 가능");
        return raw + (ops.length() > 0 ? "\n" + ops : "");
    }

    void technical(View card, State s, String raw) {
        TextView details = card.findViewById(R.id.approvalRaw);
        Button toggle = card.findViewById(R.id.approvalToggle);
        details.setText(raw);
        toggle.setVisibility(raw.isEmpty() ? View.GONE : View.VISIBLE);
        Runnable show =
                () -> {
                    details.setVisibility(s.expanded && !raw.isEmpty() ? View.VISIBLE : View.GONE);
                    ViewCompat.setStateDescription(toggle, s.expanded ? "펼침" : "접힘");
                };
        toggle.setOnClickListener(
                v -> {
                    s.expanded = !s.expanded;
                    show.run();
                });
        show.run();
    }

    void notices(LinearLayout host, JSONObject t) {
        Set<String> seen = new LinkedHashSet<>();
        boolean hasExpired = false;
        for (JSONObject link : rows(t, "expired_vault_reviews")) {
            String id = str(link, "id");
            if (!seen.add(id) || id.isEmpty()) continue;
            hasExpired |= str(link, "turn_id").equals(str(t, "turn_id"));
            String path =
                    Gateway.S
                            + "/"
                            + session(link)
                            + "/turns/"
                            + str(link, "turn_id")
                            + "/vault-reviews/"
                            + id;
            mount(host, path, link, true);
        }
        JSONArray codes = arr(t, "notices");
        List<String> lines = new ArrayList<>();
        Set<String> finished = new HashSet<>();
        for (int i = 0; i < codes.length(); i++) {
            String code = codes.optString(i);
            if (hasExpired && code.equals("approval_timed_out")) continue;
            String line =
                    code.startsWith("library_edit:")
                            ? code.substring(13)
                            : str(child(a.theme.labels, "toolNotices"), code);
            int index = line.indexOf(" 개발 제출 ");
            if (index > 0) finished.add(line.substring(0, index));
            if (!line.isEmpty()) lines.add(line);
        }
        for (String line : lines) {
            int i = line.indexOf(" 스킬을 ");
            if (i > 0
                    && finished.contains(line.substring(0, i))
                    && (line.endsWith("개발합니다.") || line.endsWith("등록합니다."))) continue;
            fact(host, "", line);
        }
    }

    void mount(LinearLayout parent, String path, JSONObject data, boolean expired) {
        State s = states.computeIfAbsent(path, k -> new State());
        LinearLayout card =
                (LinearLayout) a.getLayoutInflater().inflate(R.layout.item_approval, parent, false);
        parent.addView(card);
        s.host = new WeakReference<>(card);
        render(path, data, expired, s);
    }

    void render(String path, JSONObject data, boolean expired, State state) {
        LinearLayout card = state.host.get();
        if (card == null || states.get(path) != state) return;
        LinearLayout body = card.findViewById(R.id.approvalBody),
                actions = card.findViewById(R.id.approvalActions);
        body.removeAllViews();
        actions.removeAllViews();
        TextView title = card.findViewById(R.id.approvalTitle),
                effect = card.findViewById(R.id.approvalEffect);
        boolean vault = expired || data.optJSONObject("vault_review") != null;
        boolean temp =
                data.optBoolean("temporary_secret")
                        || data.optJSONObject("temporary_secret") != null;
        title.setText(
                vault
                        ? "🔒 계정 재승인"
                        : (temp || data.optBoolean("vault_confirmation") ? "🔒 " : "")
                                + str(data, "title", "도구 실행 승인"));
        if (expired && data.optBoolean("renewed")) {
            state.done = true;
            state.feedback = LINK_ONLY;
        }
        String raw = "", hint;
        if (expired && state.review == null) {
            fact(body, str(data, "name"), str(data, "target"));
            hint = "90초가 지나 이전 재승인 요청이 만료됐습니다. 새 카드에서 연결만 갱신할 수 있습니다.";
            if (!state.done)
                action(
                        actions,
                        "새 재승인 카드 열기",
                        state,
                        () -> decide(path, data, true, state, "open"));
        } else {
            if (vault) {
                fact(body, "", expired ? "기존 계정 연결만 갱신할까요?" : "도구가 변경됐습니다. 기존 계정을 이 도구에 계속 연결할까요?");
                raw = account(body, expired ? state.review : child(data, "vault_review"));
                hint =
                        expired
                                ? "90초 안에 승인하면 연결만 갱신합니다. 이전 작업은 실행하지 않습니다."
                                : "90초 안에 재승인하면 남은 작업을 이어갑니다. 도구 실행에는 기존 승인 설정이 적용됩니다.";
            } else {
                raw = execution(body, data);
                hint =
                        temp
                                ? "임시 비밀값은 이번 실행에만 사용합니다."
                                : "승인하면 지금 표시된 작업을 실행합니다. 계정 사용은 별도 설정을 따릅니다.";
            }
            if (!state.done) {
                if (!vault
                        && !temp
                        && (!data.optBoolean("vault_confirmation")
                                || !"auto".equals(str(child(data, "execution"), "mode")))) {
                    hint =
                            "이번 작업을 실행합니다. 자동 승인은 이 키의 일반 대화와 Instant에서 같은 도구에 적용됩니다. 계정 사용은 별도 설정을"
                                    + " 따릅니다.";
                    action(
                            actions,
                            "자동 승인",
                            state,
                            () ->
                                    Page.confirm(
                                            a,
                                            "앞으로도 같은 도구를 자동 승인할까요?",
                                            "자동 승인",
                                            () -> decide(path, data, false, state, "tool_auto")));
                }
                if (!vault && !temp && data.optBoolean("repeat_read"))
                    action(
                            actions,
                            "이번 요청에서 같은 조회 계속 허용",
                            state,
                            () -> decide(path, data, false, state, "read_turn"));
                if (!vault
                        && !temp
                        && !data.optBoolean("single_use")
                        && !str(data, "scope").matches("general|general_other"))
                    action(
                            actions,
                            "이번 요청에서 계속 허용",
                            state,
                            () -> decide(path, data, false, state, "allow_turn"));
                action(
                        actions,
                        expired ? "취소" : "거절",
                        state,
                        () -> decide(path, data, expired, state, expired ? "cancel" : "deny"));
                action(
                        actions,
                        expired ? "연결만 재승인" : vault ? "재승인하고 계속" : "이번만 허용",
                        state,
                        () ->
                                decide(
                                        path,
                                        data,
                                        expired,
                                        state,
                                        expired ? "renew" : vault ? "vault_renew" : "allow"));
            }
        }
        effect.setText(state.busy ? "처리 중…" : state.feedback.isEmpty() ? hint : state.feedback);
        technical(card, state, raw);
        a.theme.paint(card);
    }

    private void action(LinearLayout actions, String text, State state, Runnable run) {
        Button b = chat.button(actions, text, run);
        b.setTag("decision");
        b.setEnabled(!state.busy);
        b.setTypeface(a.theme.face, Typeface.BOLD);
    }

    void decide(String path, JSONObject data, boolean expired, State s, String verb) {
        if (s.busy || s.done || states.get(path) != s) return;
        if (expired
                && !verb.equals("open")
                && (s.nonce.isEmpty() || SystemClock.elapsedRealtime() >= s.until)) {
            reset(s, "카드가 만료됐습니다. 새 카드를 열어 주세요.", false);
            render(path, data, true, s);
            return;
        }
        JSONObject body =
                expired
                        ? (verb.equals("open")
                                ? obj("action", "open")
                                : obj("action", verb, "nonce", s.nonce))
                        : obj("decision", verb);
        s.busy = true;
        render(path, data, expired, s);
        Gateway api = a.api;
        a.run(
                () -> api.post(path, body),
                result -> {
                    if (states.get(path) != s) return;
                    s.busy = false;
                    if (!expired) {
                        reset(
                                s,
                                verb.equals("deny")
                                        ? "거절했습니다."
                                        : verb.equals("vault_renew")
                                                ? "재승인했습니다. 작업을 이어갑니다."
                                                : "실행 결정을 전달했습니다.",
                                true);
                        if (!verb.equals("deny")
                                && arr(child(data, "execution"), "operations")
                                        .toString()
                                        .contains("\"gateway.preview\"")) chat.watchPreview(path);
                        chat.syncActive();
                    } else if (verb.equals("open")
                            && !str(result, "nonce").isEmpty()
                            && result.optJSONObject("vault_review") != null) {
                        s.review = child(result, "vault_review");
                        s.nonce = str(result, "nonce");
                        s.feedback = "";
                        s.until = SystemClock.elapsedRealtime() + 90000;
                        long deadline = s.until;
                        a.ui.postDelayed(
                                () -> {
                                    if (states.get(path) == s && !s.busy && s.until == deadline) {
                                        reset(s, "카드가 만료됐습니다. 새 카드를 열어 주세요.", false);
                                        render(path, data, true, s);
                                    }
                                },
                                90000);
                    } else if (verb.equals("renew")
                            && Boolean.TRUE.equals(result.opt("renewed"))
                            && Boolean.FALSE.equals(result.opt("executed"))) {
                        reset(s, LINK_ONLY, true);
                    } else if (verb.equals("cancel") && result.optBoolean("cancelled")) {
                        reset(s, "재승인을 취소했습니다. 연결을 변경하지 않았습니다.", false);
                    } else reset(s, "승인 결과를 확인하지 못했습니다. 대화를 다시 열어 확인하세요.", true);
                    render(path, data, expired, s);
                },
                e -> {
                    String code = e instanceof Gateway.Failure f ? f.code : "";
                    String message =
                            switch (code) {
                                case "vault_changed" ->
                                        "도구나 계정 연결이 변경됐습니다. 도구 연결 관리에서 최신 상태를 확인하세요.";
                                case "approval_closed" -> "이미 처리됐거나 만료된 카드입니다. 대화를 다시 열어 확인하세요.";
                                default ->
                                        verb.equals("open")
                                                ? a.error(e)
                                                : "승인 결과를 확인하지 못했습니다. 대화를 다시 열어 확인하세요.";
                            };
                    reset(
                            s,
                            message,
                            !verb.equals("open")
                                    || code.equals("vault_changed")
                                    || code.equals("approval_closed"));
                    render(path, data, expired, s);
                    if (!expired) chat.syncActive();
                });
    }

    void reset(State s, String msg, boolean done) {
        s.review = null;
        s.nonce = "";
        s.until = 0;
        s.expanded = false;
        s.busy = false;
        s.feedback = msg;
        s.done = done;
    }
}
