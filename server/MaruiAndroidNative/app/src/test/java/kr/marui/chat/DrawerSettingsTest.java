package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.os.Looper;
import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class DrawerSettingsTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    Chat c;
    View root;
    Server api;

    static class Server extends Fake {
        volatile JSONObject general =
                obj(
                        "default_backend",
                        "codex",
                        "default_model",
                        "demo",
                        "default_reasoning_effort",
                        "medium",
                        "service_cache_enabled",
                        true,
                        "service_session_cache_enabled",
                        true,
                        "disabled_service_ids",
                        new JSONArray().put("keep"));
        volatile JSONObject instant =
                obj(
                        "session_id",
                        first,
                        "instant",
                        true,
                        "backend",
                        "claude",
                        "model",
                        "sonnet",
                        "reasoning_effort",
                        "low",
                        "context_limit",
                        16384,
                        "context_minutes",
                        30);
        volatile boolean reject;
        List<String> puts = new CopyOnWriteArrayList<>();

        @Override
        JSONObject request(String url, String method, Object payload, String key) throws Exception {
            if (method.equals("PUT")) {
                puts.add(url);
                if (reject) throw new IOException("저장 거부");
                if (url.equals(G)) return general = new JSONObject(payload.toString());
                return instant = Settings.merge(instant, (JSONObject) payload);
            }
            if (url.equals(G)) return general;
            if (url.equals(S + "/instant")) return instant;
            if (url.equals("/v1/capabilities"))
                return obj("agent_backends", new JSONArray().put("codex").put("claude"));
            if (url.equals("/v1/models?details=true"))
                return obj("data", new JSONArray().put(model));
            if (url.equals("/v1/claude/models"))
                return obj(
                        "data",
                        new JSONArray()
                                .put(
                                        obj(
                                                "name",
                                                "Sonnet",
                                                "id",
                                                "sonnet",
                                                "reasoning_efforts",
                                                new JSONArray().put("low").put("high"))));
            if (url.equals("/v1/backend-usage"))
                return obj(
                        "data",
                        new JSONArray()
                                .put(
                                        obj(
                                                "provider",
                                                "claude",
                                                "rows",
                                                new JSONArray()
                                                        .put(
                                                                obj(
                                                                        "group",
                                                                        "공통",
                                                                        "remaining",
                                                                        75,
                                                                        "window",
                                                                        "5시간")))));
            if (url.equals(A + "/overview"))
                return obj("settings", obj("proactive", false, "recent", true));
            if (url.endsWith("/runner/channels"))
                return obj("enabled", true, "channels", obj("general", false, "instant", false));
            if (url.startsWith(S + "?"))
                return obj(
                        "data", new JSONArray().put(obj("session_id", second, "name", "카메라 확인")));
            return super.request(url, method, payload, key);
        }

        @Override
        byte[] download(String path, int max) throws Exception {
            assertEquals("/conversions/update.md", path);
            File fixture = new File("/tmp/update-fixture.md");
            if (fixture.isFile()) return java.nio.file.Files.readAllBytes(fixture.toPath());
            StringBuilder notes = new StringBuilder("# LLM Server 업데이트\n## 2026-12-22 (KST)\n");
            for (int i = 0; i < 1800; i++) notes.append("### 변경 내역 " + i + "\n긴 서버 내역을 테스트합니다.\n");
            return notes.toString().getBytes(StandardCharsets.UTF_8);
        }
    }

    @Before
    public void init() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        api = new Server();
        a.api = api;
        a.connected = true;
        a.account = a.getSharedPreferences("prefs", 0);
        c = a.primary;
        root = a.findViewById(R.id.root);
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        a.models.add(api.model);
        a.models.add(
                obj(
                        "backend",
                        "claude",
                        "id",
                        "sonnet",
                        "name",
                        "Sonnet",
                        "reasoning_efforts",
                        new JSONArray().put("low").put("high")));
        a.instant = api.instant;
        c.open("");
    }

    @After
    public void close() {
        controller.close();
    }

    void idle() {
        Shadows.shadowOf(Looper.getMainLooper()).idleFor(450, TimeUnit.MILLISECONDS);
    }

    private void tapComposerGap() {
        ViewGroup box = c.view.findViewById(R.id.box);
        View plan = box.findViewById(R.id.plan), model = box.findViewById(R.id.model);
        android.graphics.Rect rect = new android.graphics.Rect();
        plan.getDrawingRect(rect);
        box.offsetDescendantRectToMyCoords(plan, rect);
        float x = rect.right + a.theme.dp(8), y = rect.exactCenterY();
        model.getDrawingRect(rect);
        box.offsetDescendantRectToMyCoords(model, rect);
        assertTrue(x < rect.left);
        long now = android.os.SystemClock.uptimeMillis();
        for (int action : new int[] {MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP}) {
            MotionEvent tap = MotionEvent.obtain(now, now, action, x, y, 0);
            try {
                assertTrue(box.dispatchTouchEvent(tap));
            } finally {
                tap.recycle();
            }
        }
        Shadows.shadowOf(Looper.getMainLooper()).idle();
    }

    @Test
    public void collapsedComposerGapOpensWhileRunningAndKeepsDraft() throws Exception {
        c.current = api.instant;
        JSONObject turn = obj("turn_id", "t", "status", "running", "input", obj("content", "질문"));
        c.update(turn);
        c.collapse(true);
        RenderTest.capture(root, "composer-collapsed");
        assertEquals(View.GONE, c.prompt.getVisibility());
        assertEquals("응답 중지", c.send.getContentDescription());
        assertFalse(c.view.findViewById(R.id.model).isEnabled());
        int height = c.view.findViewById(R.id.box).getHeight();
        tapComposerGap();
        RenderTest.capture(root, "composer-expanded");
        assertTrue(c.view.findViewById(R.id.box).getHeight() > height);
        assertTrue(c.prompt.isShown() && c.prompt.hasFocus());
        assertSame(turn, c.active());
        assertEquals("응답 중지", c.send.getContentDescription());

        c.update(obj("turn_id", "t", "status", "completed", "message", obj("content", "완료")));
        c.current = obj();
        c.prompt.setText("작성 중인 메시지");
        c.collapse(true);
        RenderTest.capture(root, "composer-draft");
        assertTrue(c.view.findViewById(R.id.model).isEnabled());
        tapComposerGap();
        assertTrue(c.prompt.isShown() && c.prompt.hasFocus());
        assertEquals("작성 중인 메시지", c.prompt.getText().toString());
        assertTrue(a.dialogs.isEmpty());
        assertFalse(api.calls.stream().anyMatch(call -> call.endsWith("/cancel") || call.endsWith("/chat")));
    }

    @Test
    public void generalTitlesStayOnOneLineWithoutTruncatingSavedNames() throws Exception {
        Sessions drawer = new Sessions(c);
        drawer.show();
        await(() -> !a.sessions.isEmpty());
        idle();
        String title = "12월 가계부 지출 내역과 거래처별 결제 금액을 비교하고 다음 달 예산 계획 세우기";
        JSONObject session = obj("session_id", second, "name", title);
        a.sessions.clear();
        a.sessions.add(session);
        drawer.draw();
        RenderTest.capture(root, "single-line-title");
        TextView name = drawer.p.body.findViewById(R.id.sessionTitle);
        assertEquals(1, name.getLineCount());
        assertEquals(android.text.TextUtils.TruncateAt.END, name.getEllipsize());
        assertTrue(name.getLayout().getEllipsisCount(0) > 0);
        assertEquals(title, name.getText().toString());
        assertEquals(title, str(session, "name"));
        View service = drawer.item(obj("channel_type", "managed_service", "name", title));
        assertEquals(2, service.<TextView>findViewById(R.id.sessionTitle).getMaxLines());
    }

    @Test
    public void headerDrawerAndTags() throws Exception {
        a.account
                .edit()
                .putString(
                        "tags",
                        obj(
                                        "one",
                                        obj(
                                                "name",
                                                "집",
                                                "color",
                                                "#e05252",
                                                "members",
                                                obj(second, true)))
                                .toString())
                .apply();
        RenderTest.capture(root, "before-list");
        View menu = c.view.findViewById(R.id.menu), cat = c.view.findViewById(R.id.cat);
        int[] catBefore = new int[2], catAfter = new int[2];
        cat.getLocationOnScreen(catBefore);
        menu.performClick();
        await(() -> !a.sessions.isEmpty());
        idle();
        RenderTest.capture(root, "chat-list");
        cat.getLocationOnScreen(catAfter);
        assertArrayEquals(catBefore, catAfter);
        assertTrue(menu.isShown() && cat.isShown() && a.dialogs.isEmpty());
        assertTrue(a.drawer.getTop() >= 0);
        assertTrue(SessionDrawer.EASE.getInterpolation(.5f) > .8f);
        assertEquals(340, SessionDrawer.DURATION);
        assertEquals(0f, a.drawer.panel.getTranslationX(), 1f);
        assertEquals(1, a.drawer.panel.<LinearLayout>findViewById(R.id.tagDots).getChildCount());
        Button settings = a.drawer.findViewById(R.id.settings);
        assertTrue(settings.getLeft() < 20);
        assertTrue(settings.getWidth() < 160);
        menu.performClick();
        idle();
        assertNull(a.drawer);
        menu.performClick();
        a.onBackPressed();
        idle();
        assertNull(a.drawer);
        menu.performClick();
        idle();
        c.view.findViewById(R.id.brand).performClick();
        await(c::isInstant);
        assertNull(a.drawer);
    }

    @Test
    public void authenticatedUpdatesRetryOnlyOnAuthFailure() throws Exception {
        List<PreviewTest.Connection> calls = new ArrayList<>();
        Gateway client =
                new Gateway() {
                    @Override
                    javax.net.ssl.HttpsURLConnection openConnection(java.net.URL url) {
                        boolean login = url.getPath().equals("/v1/browser/login");
                        PreviewTest.Connection response =
                                new PreviewTest.Connection(url) {
                                    @Override
                                    public Map<String, List<String>> getHeaderFields() {
                                        return login
                                                ? Collections.singletonMap(
                                                        "Set-Cookie",
                                                        Collections.singletonList(
                                                                "__Host-llm-chat=fixture; Secure"))
                                                : Collections.emptyMap();
                                    }

                                    @Override
                                    public int getResponseCode() {
                                        return !login && getRequestProperty("Authorization") == null
                                                ? 401
                                                : 200;
                                    }
                                };
                        response.bytes = "## 업데이트".getBytes(StandardCharsets.UTF_8);
                        calls.add(response);
                        return response;
                    }
                };
        client.login("test");
        assertEquals("## 업데이트", client.updateNotes(() -> "test"));
        assertEquals(3, calls.size());
        assertEquals("__Host-llm-chat=fixture", calls.get(1).getRequestProperty("Cookie"));
        assertEquals("Bearer test", calls.get(2).getRequestProperty("Authorization"));
        for (int i = 1; i <= 2; i++) {
            assertEquals(
                    Gateway.ORIGIN + "/conversions/update.md", calls.get(i).getURL().toString());
            assertFalse(calls.get(i).getInstanceFollowRedirects());
            assertEquals("web", calls.get(i).getRequestProperty("X-Chat-Client"));
        }
    }

    @Test
    public void swipeDismissesOnlyHorizontally() throws Exception {
        RenderTest.capture(root, "before-swipe");
        c.view.findViewById(R.id.menu).performClick();
        idle();
        SessionDrawer overlay = a.drawer;
        for (int y : new int[] {260, 108}) {
            MotionEvent down = MotionEvent.obtain(0, 0, MotionEvent.ACTION_DOWN, 240, 100, 0);
            MotionEvent up = MotionEvent.obtain(0, 100, MotionEvent.ACTION_UP, 140, y, 0);
            overlay.dispatchTouchEvent(down);
            overlay.dispatchTouchEvent(up);
            down.recycle();
            up.recycle();
            if (y == 260) assertSame(overlay, a.drawer);
        }
        assertNull(a.drawer);
    }

    @Test
    public void saveFailureRestoresPreviousChoice() throws Exception {
        api.reject = true;
        Page p = new Page(a, "일반 설정");
        new Settings(c).common(p);
        await(() -> p.body.findViewById(R.id.modelDropdown) != null);
        View normal = p.body.getChildAt(1);
        normal.<LinearLayout>findViewById(R.id.effortTicks).getChildAt(0).performClick();
        await(() -> !p.saving && !api.puts.isEmpty());
        assertEquals(1, normal.<SeekBar>findViewById(R.id.reasoning).getProgress());
        assertEquals("medium", str(a.general, "default_reasoning_effort"));
    }

    @Test
    public void updateHistoryFromFooter() throws Exception {
        c.view.findViewById(R.id.menu).performClick();
        idle();
        a.drawer.findViewById(R.id.updates).performClick();
        LinearLayout body = a.dialogs.get(0).findViewById(R.id.body);
        await(() -> body.getChildCount() > 5);
        assertTrue(((TextView) body.getChildAt(0)).getText().toString().contains("업데이트"));
        StringBuilder joined = new StringBuilder();
        for (int i = 0; i < body.getChildCount(); i++) {
            CharSequence text = ((TextView) body.getChildAt(i)).getText();
            assertTrue(text.length() < 2600);
            joined.append(text);
        }
        String source =
                new String(api.download("/conversions/update.md", 0), StandardCharsets.UTF_8)
                        .trim();
        for (String line : source.split("\n"))
            if (line.startsWith("## "))
                assertTrue(joined.toString().contains(line.substring(3).trim()));
        assertTrue(
                joined.toString()
                        .endsWith(
                                Markdown.display(source.substring(source.lastIndexOf('\n') + 1))
                                        .toString()
                                        .trim()));
        RenderTest.capture(a.dialogs.get(0).findViewById(R.id.page), "updates");
    }

    @Test
    public void lastFieldScrollsUpToRevealMenuBelowAndDismissesWithoutSaving() throws Exception {
        Page page = new Page(a, "목록");
        for (int i = 0; i < 22; i++) page.text("설정 항목");
        List<String> values = new ArrayList<>();
        for (int i = 0; i < 16; i++) values.add("항목 " + i);
        Dropdown select = page.select("선택", values, 10, i -> fail("닫기로 선택이 바뀌었습니다."));
        await(select::isAttachedToWindow);
        RenderTest.capture(page.page, "dropdown-bottom");
        ScrollView scroll = page.page.findViewById(R.id.scroll);
        scroll.scrollTo(0, scroll.getChildAt(0).getHeight());
        select.performClick();
        assertTrue(select.popup.isShowing());
        assertFalse(select.popup.isAboveAnchor());
        android.graphics.Rect anchor = new android.graphics.Rect();
        select.getDrawingRect(anchor);
        scroll.offsetDescendantRectToMyCoords(select, anchor);
        assertTrue(
                anchor.bottom - scroll.getScrollY() + select.popup.getHeight() + a.theme.dp(4)
                        <= scroll.getHeight());
        select.popup.dismiss();
        assertEquals(0, scroll.getPaddingBottom());
        assertEquals(10, select.getSelectedItemPosition());
        page.close();
    }

    @Test
    public void modelAndCachePreferences() throws Exception {
        Page p = new Page(a, "일반 설정");
        new Settings(c).common(p);
        await(() -> p.body.findViewById(R.id.modelDropdown) != null);
        RenderTest.capture(p.page, "general-settings");
        idle();
        View normal = p.body.getChildAt(1), instant = p.body.getChildAt(2);
        Dropdown list = normal.findViewById(R.id.modelDropdown);
        Dropdown quick = instant.findViewById(R.id.modelDropdown);
        assertEquals(3, list.getCount());
        assertEquals(2, quick.getCount());
        assertEquals(1, list.getSelectedItemPosition());
        assertTrue(api.puts.isEmpty());
        assertTrue(list.performClick());
        assertNotNull(list.popup);
        assertEquals(list.getWidth(), list.popup.getWidth());
        assertTrue(list.popup.isShowing());
        ScrollView menu = (ScrollView) list.popup.getContentView();
        assertTrue(menu.getBackground() instanceof android.graphics.drawable.GradientDrawable);
        LinearLayout entries = (LinearLayout) menu.getChildAt(0);
        assertTrue(entries.getChildAt(1).isSelected());
        RenderTest.capture(p.page, "dropdown-open", list);
        entries.getChildAt(2).performClick();
        assertNull(list.popup);
        RenderTest.capture(p.page, "model-change");
        await(() -> "claude".equals(str(api.general, "default_backend")) && !p.saving);
        assertTrue(api.general.isNull("default_reasoning_effort"));
        assertEquals("keep", arr(api.general, "disabled_service_ids").getString(0));
        instant.<LinearLayout>findViewById(R.id.effortTicks).getChildAt(2).performClick();
        await(() -> "high".equals(str(api.instant, "reasoning_effort")) && !p.saving);
        assertEquals(16384, api.instant.getInt("context_limit"));
        assertEquals(30, api.instant.getInt("context_minutes"));
        list.setSelection(0);
        RenderTest.capture(p.page, "auto-model");
        await(() -> api.general.isNull("default_backend") && !p.saving);
        assertFalse(normal.findViewById(R.id.reasoning).isEnabled());
        Switch master = (Switch) p.body.getChildAt(4);
        master.performClick();
        await(
                () ->
                        !api.general.optBoolean("service_cache_enabled")
                                && p.body.getChildCount() > 5
                                && !p.saving);
        assertFalse(p.body.getChildAt(5).isEnabled());
    }

    @Test
    public void switchesAndUsage() throws Exception {
        Page page = new Page(a, "Runner");
        new Tools(c).runnerStatus(page);
        LinearLayout pair = page.body.findViewById(R.id.runnerPair);
        await(() -> pair.getChildCount() == 2);
        assertTrue(pair.getChildAt(0).findViewById(R.id.toggle) instanceof Switch);
        assertTrue(pair.getChildAt(1).findViewById(R.id.toggle) instanceof Switch);
        new Automation(c).preferences(true);
        LinearLayout body = a.dialogs.get(1).findViewById(R.id.body);
        await(() -> body.getChildCount() > 1);
        assertTrue(body.getChildAt(1) instanceof Switch);
        new ModelUsage(a).show();
        LinearLayout usage = a.dialogs.get(2).findViewById(R.id.body);
        await(() -> usage.getChildCount() > 4);
        TextView quota = (TextView) usage.getChildAt(4);
        assertTrue(quota.getText().toString().contains("75.0%"));
        usage.getChildAt(1).performClick();
        assertTrue(quota.getText().toString().contains("25.0%"));
    }

    @Test
    public void claudeUsesOwnCatalog() throws Exception {
        a.startChat(api, "test");
        await(() -> a.models.size() == 2);
        assertEquals("claude", str(a.models.get(1), "backend"));
        assertEquals("sonnet", str(a.models.get(1), "id"));
    }
}
