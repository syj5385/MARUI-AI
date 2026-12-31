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
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void planPackageCardIsVisibleAndOnlyApprovesChildOnce() throws Exception {
        checkPlanApproval();
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void foldedIntentShowsPlanApproval() throws Exception {
        a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
        a.account.edit().putBoolean("intent:parent:fold",true).apply();
        checkPlanApproval();
    }

    private void checkPlanApproval() throws Exception {
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat.current = obj("session_id", second, "backend", "codex");
        JSONObject request =
                obj(
                        "id",
                        "install",
                        "title",
                        "도구 패키지 일괄 설치 · 웹 검색",
                        "scope",
                        "general_other",
                        "single_use",
                        true,
                        "packages",
                        true,
                        "details",
                        "검색 결과에서 제목과 링크를 가져옵니다.\npip · ddgs\n하위 의존성과 설치 스크립트를 포함합니다.");
        JSONObject group =
                obj(
                        "approval_turn",
                        obj("session_id", second, "turn_id", "step"),
                        "approvals",
                        new JSONArray().put(request));
        JSONObject plan = obj("phase", "executing", "approvals", new JSONArray().put(group));
        JSONObject root =
                obj(
                        "turn_id",
                        "parent",
                        "status",
                        "completed",
                        "plan",
                        plan,
                        "input",
                        obj("content", "웹 검색 도구를 설치해 줘."),
                        "reports",
                        new JSONArray().put(obj("active", true, "current", "검색 도구 확인 중")),
                        "message",
                        obj("content", "계획완료\n실행중 (1/2)\n\n- 웹 검색 도구 설치"));
        chat.update(root);
        View screen = a.findViewById(R.id.root);
        RenderTest.capture(screen, "plan-package-approval");
        assertEquals("승인 대기 중", screen.<TextView>findViewById(R.id.workHeading).getText());
        assertTrue(WorkProgress.details(root).contains("승인"));
        Button jump = screen.findViewById(R.id.approvalJump);
        assertTrue(jump.isShown());
        jump.performClick();
        LinearLayout container = screen.findViewById(R.id.pendingApprovals);
        assertEquals(1, container.getChildCount());
        Button approve = find(container, "전체 설치 승인");
        assertNotNull(approve);
        assertNotNull(find(container, "거절"));
        assertNull(find(container, "자동 승인"));
        assertNull(find(container, "이번 요청에서 계속 허용"));
        assertTrue(a.dialogs.isEmpty());
        assertTrue(writes.isEmpty());
        chat.update(new JSONObject(root.toString()));
        RenderTest.capture(screen, "plan-package-approval");
        assertSame(approve, find(container, "전체 설치 승인"));
        approve.performClick();
        approve.performClick();
        await(() -> !writes.isEmpty());
        assertEquals(1, writes.size());
        assertEquals("allow", str(writes.get(0), "decision"));
        assertEquals(Gateway.S + "/" + second + "/turns/step/approvals/install", endpoints.get(0));
        set(plan, "approvals", new JSONArray());
        chat.update(root);
        RenderTest.capture(screen, "plan-after-approval");
        assertEquals(View.GONE, jump.getVisibility());
        assertNull(screen.findViewById(R.id.approvalTitle));
        assertFalse(WorkProgress.details(root).contains("승인"));
    }

    @Test
    public void ordinaryCardAndSkillChoiceStayScopedAcrossRefresh() throws Exception {
        JSONObject selected =
                obj(
                        "id",
                        "choose",
                        "skill_edit",
                        true,
                        "scope",
                        "general_other",
                        "skill_choices",
                        new JSONArray().put(obj("id", "one", "name", "웹 검색")));
        JSONObject prompt = obj("approvals", new JSONArray().put(selected));
        chat.transcript.approvals(host, prompt, "/turn");
        find(host, "웹 검색").performClick();
        host.removeAllViews();
        chat.transcript.approvals(host, prompt, "/turn");
        assertTrue(((Switch) find(host, "웹 검색")).isChecked());
        find(host, "선택한 스킬 수정 허용").performClick();
        await(() -> writes.size() == 1);
        assertEquals("one", arr(writes.get(0), "skills").getString(0));
        host.removeAllViews();
        JSONObject plain = obj("id", "other", "scope", "general", "details", "작업 내용을 확인하세요.");
        chat.transcript.approvals(host, obj("approvals", new JSONArray().put(plain)), "/other");
        assertNull(find(host, "자동 승인"));
        find(host, "거절").performClick();
        await(() -> writes.size() == 2);
        assertEquals("deny", str(writes.get(1), "decision"));
        assertEquals("/other/approvals/other", endpoints.get(1));
        assertEquals(300000, Approvals.WAIT_MS);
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
    public void sdkExpansionCombinesEditAndExecution() throws Exception {
        JSONObject review = obj("id", "edit", "skill_edit", true, "sdk_expansion", true,
                "single_use", true, "title", "스킬 수정", "details", "추가 SDK · gateway.network");
        chat.transcript.reviews.mount(host, "/turn", review, false);
        assertNull(find(host, "이 세션에서 수정 허용"));
        find(host, "수정 및 이후 실행 허용").performClick();
        await(() -> writes.size() == 1);
        assertEquals("allow", str(writes.get(0), "decision"));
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
        assertEquals(11, arr(t.labels, "themes").length());
        for (JSONObject theme : rows(t.labels, "themes")) {
            t.prefs.edit().putString("marui-chat-theme", str(theme, "id")).apply();
            t.load();
            host.removeAllViews();
            reviews.mount(host, "/approval", data, false);
            assertEquals(View.VISIBLE, host.findViewById(R.id.approvalRaw).getVisibility());
            View frame = (View) host.findViewById(R.id.approvalTitle).getParent();
            assertEquals(android.graphics.Color.TRANSPARENT,
                    ((android.graphics.drawable.GradientDrawable) frame.getBackground()).getColor().getDefaultColor());
            assertTrue(androidx.core.graphics.ColorUtils.calculateContrast(
                    find(host, "이번만 허용").getCurrentTextColor(), t.bgBase) >= 4.5);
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

    @Test public void selectedStyleIsCreatedOnFirstSendAndRestored() throws Exception {
        var api = new Fake() {
            volatile String saved;
            @Override JSONObject request(String url, String method, Object payload, String key) throws Exception {
                JSONObject result = super.request(url, method, payload, key);
                if (url.equals(S) && "POST".equals(method)) saved = ((JSONObject)payload).getString("chat_style");
                if (url.equals(S) || url.equals(S+"/"+second)) result.put("chat_style", saved);
                return result;
            }
        };
        a.api = api;
        a.models.add(api.model);
        chat.startNewChat("intent");
        assertNull(api.saved);
        chat.prompt.setText("질문");
        chat.submit(false, null, null);
        await(() -> api.clarificationReply != null && chat.send.isEnabled() && chat.active() == null);
        assertEquals("intent",api.saved);
        assertTrue(api.clarificationReply.optBoolean("show_intent"));
        chat.startNewChat("original");
        assertFalse(chat.topics.enabled());
        chat.open(second);
        await(() -> second.equals(chat.sid()));
        assertTrue(chat.topics.enabled());
    }

    @Test
    public void slowStartupDoesNotReplaceDraft() throws Exception {
        CountDownLatch gate = new CountDownLatch(1);
        Fake api =
                new Fake() {
                    @Override
                    JSONObject request(String url, String method, Object payload, String key)
                            throws Exception {
                        if (url.equals(G) || url.endsWith("/latest-general")) {
                            gate.await(8, TimeUnit.SECONDS);
                            return url.equals(G)
                                    ? obj("default_model", "demo", "default_backend", "codex")
                                    : obj("session_id", second);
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
        await(() -> a.general.length() > 0);
        assertEquals("", chat.sid());
        assertEquals("작성 중", chat.draft.text);
        Sessions drawer = new Sessions(chat);
        drawer.show();
        assertNotNull(drawer.p.body.findViewById(R.id.openGeneral));
        assertNull(find(drawer.p.body, "⚡ Instant"));
        View start = drawer.p.body.findViewById(R.id.openGeneral);
        start.performClick();
        var picker = a.dialogs.get(a.dialogs.size()-1);
        find(picker.findViewById(R.id.decisions), "취소").performClick();
        assertTrue(drawer.p.open());
        assertEquals("작성 중", chat.prompt.getText().toString());
        start.performClick();
        picker = a.dialogs.get(a.dialogs.size()-1);
        ViewGroup body = picker.findViewById(R.id.body);
        body.measure(View.MeasureSpec.makeMeasureSpec(a.theme.dp(340), View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
        body.layout(0,0,body.getMeasuredWidth(),body.getMeasuredHeight());
        Button messenger = find(body, "메신저형"), timeline = find(body, "타임라인형");
        assertTrue(messenger.getWidth() > 0 && messenger.getRight() < timeline.getLeft());
        assertEquals(messenger.getWidth(),messenger.getHeight());
        assertEquals(timeline.getWidth(),timeline.getHeight());
        timeline.performClick();
        assertTrue(chat.topics.enabled());
        assertEquals("작성 중", chat.prompt.getText().toString());
        assertTrue(chat.sid().isEmpty());
        chat.current = obj("session_id", second, "chat_style", "original");
        a.theme.prefs.edit().putString(IntentTimeline.KEY, "intent").apply();
        assertFalse(chat.topics.enabled());
        chat.current = obj("session_id", first, "chat_style", "intent", "shared", obj());
        assertFalse(chat.topics.enabled());
    }

    @Test
    public void defaultOpensLatestGeneralBeforeSlowSettings() throws Exception {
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
                        if (url.endsWith("/latest-general")) return obj("session_id", second);
                        if (url.equals("/v1/capabilities"))
                            return obj("agent_backends", new JSONArray());
                        return super.request(url, method, payload, key);
                    }
                };
        a.api = api;
        a.startChat(api, "scope");
        try {
            await(() -> second.equals(chat.sid()));
        } finally {
            gate.countDown();
        }
    }

    @Test
    public void downloadsKeepCardMounted() {
        JSONObject f = obj("name", "표.xlsx", "purpose", "delivery", "url", "/test/1");
        TextView preview = new TextView(a);
        host.addView(preview);
        chat.transcript.downloads(host, Arrays.asList(f, f), "turn");
        assertEquals(View.GONE, host.getChildAt(2).getVisibility());
        Button toggle = find(host, "첨부 파일");
        toggle.performClick();
        assertEquals(View.VISIBLE, host.getChildAt(2).getVisibility());
        Button first = find(host, "표.xlsx (1번째 파일)");
        assertNotNull(first.getCompoundDrawablesRelative()[0]);
        assertNotNull(find(host, "표.xlsx (2번째 파일)"));
        assertEquals(android.widget.LinearLayout.VERTICAL,
                ((android.widget.LinearLayout) first.getParent()).getOrientation());
        assertTrue(first.getMinimumHeight() <= a.theme.dp(32));
        first.performClick();
        android.content.Intent save = Shadows.shadowOf(a).getNextStartedActivity();
        assertEquals(android.content.Intent.ACTION_CREATE_DOCUMENT, save.getAction());
        assertEquals("표.xlsx", save.getStringExtra(android.content.Intent.EXTRA_TITLE));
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

    @Test
    public void extensionBelongsOnlyToTheRequestedPlanStep() throws Exception {
        JSONObject card =
                obj(
                        "title",
                        "작업 시간 연장",
                        "id",
                        "clock",
                        "scope",
                        "time_extension",
                        "single_use",
                        true,
                        "details",
                        "15분을 모두 사용했습니다.");
        JSONObject group =
                obj(
                        "approval_turn",
                        obj("session_id", second, "turn_id", "part"),
                        "approvals",
                        new JSONArray().put(card));
        JSONObject turn =
                obj("plan", obj("phase", "executing", "approvals", new JSONArray().put(group)));
        assertTrue(Approvals.extending(turn));
        chat.transcript.approvals(host, group, "/parent");
        assertNotNull(find(host, "종료"));
        assertNull(find(host, "이번만 허용"));
        assertNull(find(host, "자동 승인"));
        Button extend = find(host, "10분 연장");
        extend.performClick();
        extend.performClick();
        await(() -> writes.size() == 1);
        assertEquals("extend_time", str(writes.get(0), "decision"));
        assertEquals(Gateway.S + "/" + second + "/turns/part/approvals/clock", endpoints.get(0));
        assertTrue(a.dialogs.isEmpty());
        host.removeAllViews();
        card.put("id", "clock2");
        chat.transcript.approvals(host, group, "/parent");
        find(host, "종료").performClick();
        await(() -> writes.size() == 2);
        assertEquals("deny", str(writes.get(1), "decision"));
    }

    @Test
    public void automaticApprovalIsOneCardDecision() throws Exception {
        chat.transcript.reviews.mount(host, "/tool", sample(), false);
        Button auto = find(host, "자동 승인");
        assertTrue(
                host.<TextView>findViewById(R.id.approvalEffect)
                        .getText()
                        .toString()
                        .contains("같은 도구"));
        auto.performClick();
        auto.performClick();
        assertTrue(a.dialogs.isEmpty());
        await(() -> writes.size() == 1);
        assertEquals("tool_auto", str(writes.get(0), "decision"));
        assertEquals(Arrays.asList("/tool"), endpoints);
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void attachmentIconsStayAboveComposerAndChooseOnlyOnTap() throws Exception {
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        View root = a.findViewById(R.id.root);
        chat.draft.model = obj("image_input", true);
        chat.prompt.setText("초안 유지");
        View add = chat.view.findViewById(R.id.attach);
        LinearLayout icons = chat.view.findViewById(R.id.attachMenu);
        View photo = chat.view.findViewById(R.id.attachMedia);
        View file = chat.view.findViewById(R.id.attachFile);
        RenderTest.capture(root, "attach-before");
        add.performClick();
        RenderTest.capture(root, "attach-measure");
        chat.attachments.onPreDraw();
        RenderTest.capture(root, "attach-icons");
        assertTrue(a.dialogs.isEmpty());
        assertNull(Shadows.shadowOf(a).getNextStartedActivity());
        assertEquals(2, icons.getChildCount());
        assertTrue(icons.isShown() && photo.isEnabled() && file.isEnabled());
        int[] anchor = new int[2], menu = new int[2];
        add.getLocationInWindow(anchor);
        icons.getLocationInWindow(menu);
        assertEquals(anchor[0], menu[0]);
        assertTrue(menu[1] + icons.getHeight() <= anchor[1]);
        add.performClick();
        assertFalse(icons.isShown());
        add.performClick();
        a.onBackPressed();
        assertFalse(icons.isShown());
        add.performClick();
        photo.performClick();
        assertFalse(icons.isShown());
        assertEquals(
                android.provider.MediaStore.ACTION_PICK_IMAGES,
                Shadows.shadowOf(a).getNextStartedActivity().getAction());
        chat.draft.model = obj("image_input", false);
        add.performClick();
        assertFalse(photo.isEnabled());
        assertTrue(file.isEnabled());
        file.performClick();
        assertEquals(
                android.content.Intent.ACTION_OPEN_DOCUMENT,
                Shadows.shadowOf(a).getNextStartedActivity().getAction());
        assertSame(chat.draft, a.media.destination);
        assertEquals("초안 유지", chat.draft.text);
    }

    private void layoutChat() {
        View root = a.findViewById(R.id.root);
        root.measure(
                View.MeasureSpec.makeMeasureSpec(390, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(844, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 390, 844);
        root.getViewTreeObserver().dispatchOnPreDraw();
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void topBarTracksReadingAndPinnedChipWithoutResizingTheList() {
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat.current = obj("session_id", second,"chat_style","intent","backend","codex");
        chat.controls();
        chat.update(obj("turn_id","topic","status","completed","input",obj("content","정리"),
                "message",obj("content","긴 답변입니다.\n\n".repeat(100))));
        layoutChat();
        int height = chat.list.getHeight(), bar = chat.view.barHeight;
        assertTrue(bar >= 52);
        assertEquals(0,chat.view.hiddenBar());
        chat.list.scrollBy(0,-100000);
        chat.list.scrollBy(0,200);
        assertEquals(0,chat.view.hiddenBar());
        View row = chat.history.findViewByPosition(0);
        View chip = row.findViewById(R.id.intentHeader);
        long start = android.os.SystemClock.uptimeMillis();
        int y = 450, i = 0, origin = row.getTop();
        for (int move : new int[]{0, 32, 100, -18, -120}) {
            y -= move;
            MotionEvent event = MotionEvent.obtain(start,start+20L*i,
                    i++ == 0 ? MotionEvent.ACTION_DOWN : MotionEvent.ACTION_MOVE, 160, y, 0);
            chat.list.onTouchEvent(event);
            event.recycle();
            int offset = chat.view.hiddenBar();
            if (i == 2) {
                assertTrue("offset="+offset+" consumed="+(origin-row.getTop()),offset > 0 && offset < bar);
                assertEquals(origin-row.getTop(),offset);
            }
            if (i == 3) assertEquals(bar,offset);
            if (i == 4) assertEquals(bar-18,offset);
            if (i == 5) assertEquals(0,offset);
            assertEquals(height,chat.list.getHeight());
            assertEquals(chat.list.getPaddingTop()-offset,row.getTop()+chip.getY(),1f);
        }
        MotionEvent cancel = MotionEvent.obtain(start,start+120,MotionEvent.ACTION_CANCEL,160,y,0);
        chat.list.onTouchEvent(cancel);
        cancel.recycle();
        chat.view.followScroll(bar);
        assertEquals(bar,chat.view.hiddenBar());
        chat.detach();
        assertEquals(0,chat.view.hiddenBar());
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void lastIntentHoldsItsPositionDuringStreaming() throws Exception {
        a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat.current = obj("session_id", second, "backend", "codex");
        chat.update(obj("turn_id","one","status","completed","input",obj("content","집 조명 상태"),
                "message",obj("content","거실 조명이 켜져 있습니다.")));
        layoutChat();
        JSONObject message = obj("content","확인 중");
        JSONObject turn = obj("turn_id","two","status","running","input",obj("content","1월 생활비를 조회해 줘."),
                "created_at","2026-12-28T09:59:00Z","message",message);
        chat.update(turn);
        chat.bottom();
        layoutChat();
        turn.put("intent_chip",obj("title","1월 생활비 조회","icon","money",
                "keywords",new JSONArray().put("1월").put("생활비").put("추가")));
        turn.put("_workJobs",new JSONArray().put(obj("name","자료 조회","job_id","a","status","running"))
                .put(obj("name","분류 확인","job_id","b","status","running")));
        chat.update(turn);
        layoutChat();
        View row = chat.history.findViewByPosition(1);
        LinearLayout pin = row.findViewById(R.id.intentHeader);
        LinearLayout card = (LinearLayout)pin.getChildAt(1);
        ViewGroup tags = (ViewGroup)((ViewGroup)card.getChildAt(0)).getChildAt(3);
        assertEquals(2, tags.getChildCount());
        assertEquals("#1월", ((android.widget.TextView)tags.getChildAt(0)).getText().toString());
        assertEquals("#생활비", ((android.widget.TextView)tags.getChildAt(1)).getText().toString());
        assertEquals(chat.list.getPaddingTop(),row.getTop());
        assertNull(pin.getOutlineProvider());
        RenderTest.capture(a.findViewById(R.id.root),"intent-running");
        ((ViewGroup)card.getChildAt(0)).getChildAt(2).performClick();
        layoutChat();
        RenderTest.capture(a.findViewById(R.id.root),"intent-open");
        ((ViewGroup)card.getChildAt(0)).getChildAt(2).performClick();
        layoutChat();
        chat.list.scrollBy(0,-80);
        assertTrue(chat.history.findViewByPosition(1).getTop()>chat.list.getPaddingTop());
        chat.list.scrollBy(0,10000);
        for(int n:new int[]{2,5,20,40,60}) {
            message.put("content","항목을 확인하고 있습니다.\n".repeat(n));
            chat.transcript.updateWork(1);
            layoutChat();
            row = chat.history.findViewByPosition(1);
            assertEquals(chat.list.getPaddingTop(),row.getTop()+row.findViewById(R.id.intentHeader).getY(),1f);
        }
    }

    private void assertBottom() {
        View last = chat.list.getChildAt(chat.list.getChildCount() - 1);
        assertEquals(
                chat.list.getHeight() - chat.list.getPaddingBottom(),
                last.getBottom()
                        + ((ViewGroup.MarginLayoutParams) last.getLayoutParams()).bottomMargin);
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void longRunningRowFollowsItsBottomUntilReaderScrollsUp() throws Exception {
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat.current = obj("session_id", second, "backend", "codex");
        String line = "진행 상황을 확인하고 있습니다.\n\n";
        JSONObject message = obj("content", line.repeat(60));
        JSONObject turn =
                obj(
                        "turn_id",
                        "work",
                        "status",
                        "running",
                        "input",
                        obj("content", "자료 확인"),
                        "message",
                        message);
        chat.update(turn);
        layoutChat();
        assertTrue(chat.list.getChildAt(0).getHeight() > chat.list.getHeight() * 2);
        assertBottom();
        chat.list.scrollBy(0, -220);
        int top = chat.list.getChildAt(0).getTop();
        message.put("content", line.repeat(64));
        chat.transcript.updateWork(0);
        layoutChat();
        assertEquals(top, chat.list.getChildAt(0).getTop());
        chat.list.scrollBy(0, 10000);
        chat.collapse(true);
        layoutChat();
        chat.collapse(false);
        layoutChat();
        assertBottom();
        for (int i = 65; i <= 68; i++) {
            message.put("content", line.repeat(i));
            chat.transcript.updateWork(0);
            layoutChat();
            assertBottom();
        }
        turn.put("approvals", new JSONArray().put(sample()));
        chat.update(turn);
        layoutChat();
        assertBottom();
        chat.view.findViewById(R.id.approvalJump).performClick();
        layoutChat();
        View row = chat.list.getChildAt(0);
        assertEquals(
                chat.list.getPaddingTop(),
                row.getTop() + row.findViewById(R.id.pendingApprovals).getTop());
        chat.list.scrollBy(0, 10000);
        chat.update(new JSONObject(turn.toString()));
        layoutChat();
        assertBottom();
        JSONObject clock =
                obj(
                        "id",
                        "clock",
                        "scope",
                        "time_extension",
                        "title",
                        "작업 시간 연장",
                        "details",
                        "이 단계의 실행 시간 15분을 모두 사용했습니다. 10분 더 진행할까요?");
        turn.put("approvals", new JSONArray().put(clock));
        chat.update(turn);
        layoutChat();
        assertBottom();
        ViewGroup pending = chat.list.findViewById(R.id.pendingApprovals);
        assertTrue(pending.getTop() + chat.list.getChildAt(0).getTop() >= 0);
        assertNotNull(find(pending, "10분 연장"));
        RenderTest.capture(a.findViewById(R.id.root), "time-extension");
        assertTrue(writes.isEmpty());
    }

    private JSONObject longPlan() {
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat.current = obj("session_id", second, "backend", "codex");
        JSONObject turn =
                obj(
                        "turn_id", "plan",
                        "status", "completed",
                        "input", obj("content", "자료를 확인해 주세요.\n\n".repeat(22)),
                        "plan", obj("phase", "executing"),
                        "message", obj("content", "계획완료\n실행중 (0/4)\n\n* 첫 번째 자료 확인"));
        chat.update(turn);
        layoutChat();
        assertBottom();
        return turn;
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void planScrollKeepsProgressVisibleAcrossRefreshes() throws Exception {
        JSONObject turn = longPlan();
        View row = chat.list.getChildAt(0);
        TextView question = row.findViewById(R.id.requestText);
        assertTrue(row.getTop() < -200);
        assertTrue(question.isTextSelectable());
        assertTrue(question.requestFocus());
        chat.list.stopScroll();
        chat.list.scrollBy(0, 10000);
        layoutChat();
        for (int i = 0; i < 3; i++) {
            turn.put("reports", new JSONArray().put(obj("current", "확인 중 " + i)));
            chat.update(new JSONObject(turn.toString()));
            layoutChat();
            Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(800, TimeUnit.MILLISECONDS);
            assertBottom();
            assertEquals(View.VISIBLE, chat.prompt.getVisibility());
        }
        chat.list.scrollBy(0, -180);
        int top = chat.list.getChildAt(0).getTop();
        chat.update(new JSONObject(turn.toString()));
        layoutChat();
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(800, TimeUnit.MILLISECONDS);
        assertEquals(top, chat.list.getChildAt(0).getTop());
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void planScrollKeepsSelectionWhenQuestionIsUnchanged() throws Exception {
        JSONObject turn = longPlan();
        TextView question = chat.list.findViewById(R.id.requestText);
        android.text.Selection.setSelection((android.text.Spannable) question.getText(), 3, 8);
        chat.update(new JSONObject(turn.toString()));
        layoutChat();
        TextView updated = chat.list.findViewById(R.id.requestText);
        assertEquals(3, updated.getSelectionStart());
        assertEquals(8, updated.getSelectionEnd());
        turn.put("input", obj("content", "수정된 질문"));
        chat.update(turn);
        layoutChat();
        assertEquals("수정된 질문", chat.list.<TextView>findViewById(R.id.requestText).getText().toString());
    }

    @Test
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Config(qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
    public void planScrollDoesNotCollapsePromptOnProgrammaticMotion() {
        longPlan();
        chat.list.smoothScrollBy(0, -150);
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(750, TimeUnit.MILLISECONDS);
        assertFalse(chat.history.atEnd());
        assertEquals(View.VISIBLE, chat.prompt.getVisibility());
    }
}
