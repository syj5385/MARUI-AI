package kr.marui.chat;

import static kr.marui.chat.CardTest.find;
import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

import java.util.*;
import java.util.concurrent.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp")
public class ServerUpdateTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    Chat chat;
    LinearLayout host;
    final List<JSONObject> writes = new CopyOnWriteArrayList<>();
    final List<String> endpoints = new CopyOnWriteArrayList<>();

    static JSONObject sample() {
        return obj(
                "id",
                "request",
                "title",
                "문서 목록 조회",
                "details",
                obj("arguments", obj("action", "list", "target", "자료실")).toString()
                        + "\n"
                        + obj("대상", "자료실", "계정 별칭", "내 계정"),
                "execution",
                obj("direct", false, "operations", new JSONArray().put("gateway.network")),
                "scope",
                "general");
    }

    @Before
    public void setup() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        chat = a.primary;
        host = new LinearLayout(a);
        a.account = a.getSharedPreferences("demo", 0);
        a.connected = true;
        a.api =
                new Fake() {
                    @Override
                    JSONObject request(String path, String method, Object payload, String key)
                            throws Exception {
                        if (method.equals("GET")) return super.request(path, method, payload, key);
                        endpoints.add(path);
                        JSONObject body =
                                payload == null ? obj() : new JSONObject(payload.toString());
                        writes.add(body);
                        if (path.endsWith("/challenge"))
                            return obj(
                                    "temporary",
                                    obj("name", "report.pdf"),
                                    "tool",
                                    obj(
                                            "id",
                                            "reader",
                                            "version",
                                            "v2",
                                            "local_file",
                                            true,
                                            "fields",
                                            new JSONArray().put(obj("id", "password"))),
                                    "nonce",
                                    "test",
                                    "target",
                                    "attachment",
                                    "revision",
                                    3);
                        if (path.endsWith("/deliver")) return obj("temporary", true);
                        return switch (str(body, "action")) {
                            case "open" ->
                                    obj(
                                            "vault_review",
                                            obj("alias", "내 계정", "target", "자료실"),
                                            "nonce",
                                            "test");
                            case "cancel" -> obj("cancelled", true);
                            default -> obj("renewed", true, "executed", false);
                        };
                    }
                };
    }

    @After
    public void close() {
        controller.close();
    }

    @Test
    public void expiredOnlyRenewsOnExplicitConfirmation() throws Exception {
        JSONObject item = obj("session_id", first, "turn_id", "child", "id", "expired");
        JSONObject turn =
                obj(
                        "turn_id",
                        "parent",
                        "expired_vault_reviews",
                        new JSONArray().put(item).put(item));
        Approvals reviews = chat.transcript.reviews;
        reviews.notices(host, turn);
        assertEquals(1, host.getChildCount());
        assertTrue(writes.isEmpty());
        find(host, "새 재승인 카드 열기").performClick();
        await(() -> find(host, "취소") != null);
        find(host, "취소").performClick();
        await(() -> find(host, "새 재승인 카드 열기") != null);
        find(host, "새 재승인 카드 열기").performClick();
        await(() -> find(host, "연결만 재승인") != null);
        host.removeAllViews();
        reviews.notices(host, turn);
        assertEquals(3, writes.size());
        Button renew = find(host, "연결만 재승인");
        renew.performClick();
        renew.performClick();
        await(
                () ->
                        Approvals.LINK_ONLY.contentEquals(
                                ((TextView) host.findViewById(R.id.approvalEffect)).getText()));
        assertEquals(4, writes.size());
        assertEquals("renew", str(writes.get(3), "action"));
        assertEquals("test", str(writes.get(3), "nonce"));
        for (String path : endpoints)
            assertEquals(Gateway.S + "/" + first + "/turns/child/vault-reviews/expired", path);
    }

    @Test
    public void activeReviewContinuesOnce() throws Exception {
        chat.transcript.approvals(
                host,
                obj(
                        "approvals",
                        new JSONArray()
                                .put(obj("id", "active", "vault_review", obj("target", "서버")))),
                "/turn");
        assertNull(find(host, "자동 승인"));
        find(host, "재승인하고 계속").performClick();
        await(() -> writes.size() == 1);
        assertEquals("vault_renew", str(writes.get(0), "decision"));
        assertEquals("/turn/approvals/active", endpoints.get(0));
    }

    @Test
    public void temporaryScopeAndThemeContrast() throws Exception {
        JSONObject data = sample().put("temporary_secret", true);
        Approvals reviews = chat.transcript.reviews;
        reviews.mount(host, "/approval", data, false);
        assertNull(find(host, "자동 승인"));
        assertNotNull(find(host, "이번만 허용"));
        host.findViewById(R.id.approvalToggle).performClick();
        Appearance t = a.theme;
        assertEquals(20, arr(t.labels, "themes").length());
        for (JSONObject theme : rows(t.labels, "themes")) {
            t.prefs.edit().putString("marui-chat-theme", str(theme, "id")).apply();
            t.load();
            host.removeAllViews();
            reviews.mount(host, "/approval", data, false);
            assertEquals(View.VISIBLE, host.findViewById(R.id.approvalRaw).getVisibility());
            assertTrue(
                    androidx.core.graphics.ColorUtils.calculateContrast(
                                    find(host, "이번만 허용").getCurrentTextColor(), t.surface)
                            >= 4.5);
            assertTrue(
                    androidx.core.graphics.ColorUtils.calculateContrast(t.approvalEmphasis, t.soft)
                            >= 4.5);
            assertTrue(
                    androidx.core.graphics.ColorUtils.calculateContrast(
                                    t.approvalSecondary, t.surface)
                            >= 4.5);
        }
        assertTrue(writes.isEmpty());
    }

    @Test
    public void temporaryInputUsesOnlyConversation() throws Exception {
        Page page = new Page(a, "입력");
        new Cards(chat).challenge(page, "/card");
        await(() -> find(page.footer, "임시 연결하고 계속") != null);
        EditText edit = page.body.findViewById(R.id.field);
        assertFalse(edit.isSaveEnabled());
        assertTrue(
                (page.dialog.getWindow().getAttributes().flags
                                & WindowManager.LayoutParams.FLAG_SECURE)
                        != 0);
        edit.setText("test-value");
        find(page.footer, "임시 연결하고 계속").performClick();
        assertEquals(0, edit.length());
        await(() -> writes.size() == 2 && !page.saving);
        assertEquals(Arrays.asList("/card/secure/challenge", "/card/secure/deliver"), endpoints);
        JSONObject body = writes.get(1);
        assertEquals(8, body.length());
        assertEquals("temporary", body.getString("action"));
        assertEquals("test-value", child(body, "values").getString("password"));
        assertEquals("test", body.getString("nonce"));
        assertFalse(body.has("account"));
    }

    @Test
    public void resumeWithStalledStream() throws Exception {
        CountDownLatch release = new CountDownLatch(1),
                started = new CountDownLatch(1),
                ended = new CountDownLatch(1);
        class Stream extends Fake {
            volatile boolean done;

            @Override
            void events(String path, long cursor, EventStream.Sink sink) throws Exception {
                started.countDown();
                release.await(8, TimeUnit.SECONDS);
                sink.event(2, "message.delta", "{\"delta\":\"late\"}");
                ended.countDown();
            }

            @Override
            JSONObject request(String url, String method, Object payload, String key)
                    throws Exception {
                if (url.endsWith("/turns/t"))
                    return done
                            ? obj(
                                    "turn_id",
                                    "t",
                                    "status",
                                    "completed",
                                    "message",
                                    obj("content", "최종"))
                            : obj(
                                    "turn_id",
                                    "t",
                                    "status",
                                    "running",
                                    "approval_sequence",
                                    3,
                                    "approvals",
                                    new JSONArray().put(sample()));
                return super.request(url, method, payload, key);
            }
        }
        Stream api = new Stream();
        a.api = api;
        chat.current = obj("session_id", first);
        chat.update(obj("turn_id", "t", "status", "running"));
        chat.resume();
        try {
            await(() -> started.getCount() == 0);
            controller.pause().resume();
            await(() -> arr(chat.transcript.items.get(0), "approvals").length() == 1);
            api.done = true;
            chat.returned();
            await(() -> chat.active() == null);
        } finally {
            release.countDown();
        }
        await(() -> ended.getCount() == 0);
        assertEquals("최종", str(child(chat.transcript.items.get(0), "message"), "content"));
        for (String call : api.calls) assertTrue(call.startsWith("GET "));
    }

    @Test
    public void slowStartupDoesNotReplaceDraft() throws Exception {
        CountDownLatch gate = new CountDownLatch(1);
        Fake api =
                new Fake() {
                    @Override
                    JSONObject request(String url, String method, Object payload, String key)
                            throws Exception {
                        if (url.equals(G) || url.endsWith("/instant")) {
                            gate.await(8, TimeUnit.SECONDS);
                            return url.equals(G)
                                    ? obj("default_model", "demo", "default_backend", "codex")
                                    : obj("session_id", first);
                        }
                        if (url.equals("/v1/capabilities"))
                            return obj("agent_backends", new JSONArray().put("codex"));
                        if (url.contains("/models?"))
                            return obj("data", new JSONArray().put(model));
                        return super.request(url, method, payload, key);
                    }
                };
        a.api = api;
        a.startChat(api, "scope");
        try {
            assertEquals(View.VISIBLE, a.findViewById(R.id.shell).getVisibility());
            chat.prompt.setText("작성 중");
            await(() -> a.models.size() == 1);
        } finally {
            gate.countDown();
        }
        await(() -> a.instant.length() > 0 && a.general.length() > 0);
        assertEquals("", chat.sid());
        assertEquals("작성 중", chat.draft.text);
        Sessions drawer = new Sessions(chat);
        drawer.show();
        assertNotNull(drawer.p.body.findViewById(R.id.openGeneral));
        drawer.p.body.findViewById(R.id.openInstant).performClick();
        await(chat::isInstant);
        new Sessions(chat).show();
        a.dialogs.get(0).findViewById(R.id.openGeneral).performClick();
        assertEquals("작성 중", chat.prompt.getText().toString());
    }

    @Test
    public void defaultOpensInstantBeforeSlowSettings() throws Exception {
        CountDownLatch gate = new CountDownLatch(1);
        Fake api =
                new Fake() {
                    @Override
                    JSONObject request(String url, String method, Object payload, String key)
                            throws Exception {
                        if (url.equals(G)) {
                            gate.await(8, TimeUnit.SECONDS);
                            return obj();
                        }
                        if (url.endsWith("/instant")) return obj("session_id", first);
                        if (url.equals("/v1/capabilities"))
                            return obj("agent_backends", new JSONArray());
                        return super.request(url, method, payload, key);
                    }
                };
        a.api = api;
        a.startChat(api, "scope");
        try {
            await(chat::isInstant);
        } finally {
            gate.countDown();
        }
    }

    @Test
    public void downloadsKeepCardMounted() {
        JSONObject f = obj("name", "표.xlsx", "purpose", "delivery");
        TextView preview = new TextView(a);
        host.addView(preview);
        chat.transcript.downloads(host, Arrays.asList(f, f), "turn");
        assertEquals(View.GONE, host.getChildAt(2).getVisibility());
        Button toggle = find(host, "첨부 파일");
        toggle.performClick();
        assertEquals(View.VISIBLE, host.getChildAt(2).getVisibility());
        assertNotNull(find(host, "표.xlsx (1번째 파일) · 전달용"));
        assertNotNull(find(host, "표.xlsx (2번째 파일) · 전달용"));
        toggle.performClick();
        assertEquals(View.GONE, host.getChildAt(2).getVisibility());
        assertSame(preview, host.getChildAt(0));
        assertTrue(writes.isEmpty());
    }

    @Test
    public void foregroundRefreshesOpenDrawer() throws Exception {
        class ListGateway extends Fake {
            volatile String name = "이전 대화";

            @Override
            JSONObject request(String url, String method, Object payload, String key)
                    throws Exception {
                if (url.startsWith(S + "?"))
                    return obj(
                            "data", new JSONArray().put(obj("session_id", second, "name", name)));
                return super.request(url, method, payload, key);
            }
        }
        ListGateway gateway = new ListGateway();
        a.api = gateway;
        Sessions drawer = new Sessions(chat);
        drawer.show();
        await(() -> a.sessions.size() == 1);
        View shortcut = drawer.p.body.findViewById(R.id.openGeneral);
        controller.pause();
        gateway.name = "새 대화 제목";
        controller.resume();
        await(() -> "새 대화 제목".equals(str(a.sessions.get(0), "name")));
        assertNotSame(shortcut, drawer.p.body.findViewById(R.id.openGeneral));
    }
}
