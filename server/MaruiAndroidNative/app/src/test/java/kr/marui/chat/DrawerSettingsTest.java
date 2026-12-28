package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.content.pm.PackageManager;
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
        volatile boolean loggedOut;

        @Override
        void logout() {
            loggedOut = true;
        }

        volatile boolean reject;
        volatile JSONObject pinRequest;
        List<String> puts = new CopyOnWriteArrayList<>();

        @Override
        JSONObject request(String url, String method, Object payload, String key) throws Exception {
            if (method.equals("PATCH") && ((JSONObject) payload).has("pinned"))
                pinRequest = (JSONObject) payload;
            if (method.equals("PUT")) {
                puts.add(url);
                if (reject) throw new IOException("저장 거부");
                if (url.equals(G)) return general = Settings.merge(new JSONObject(general.toString()), (JSONObject) payload);
            }
            if (url.equals(G)) return general;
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
                return obj("settings", obj("enabled", true));
            if (url.endsWith("/runner/channels"))
                return obj("enabled", true, "channels", obj("general", false));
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
        c.open("");
    }

    @After
    public void close() {
        controller.close();
    }

    void idle() {
        Shadows.shadowOf(Looper.getMainLooper()).idleFor(450, TimeUnit.MILLISECONDS);
    }

    private void assertScrollableBottomLogout(View panel, int scroller, int bodyId, int footer)
            throws PackageManager.NameNotFoundException {
        ScrollView list = panel.findViewById(scroller);
        ViewGroup body = panel.findViewById(bodyId);
        ViewGroup bar = panel.findViewById(footer);
        assertNull(CardTest.find(bar, "로그아웃"));
        Button logout = CardTest.find(body, "로그아웃");
        assertNotNull(logout);
        assertNull(logout.getBackground());
        String allText = SettingsParityTest.text(body);
        String versionName = a.getPackageManager().getPackageInfo(a.getPackageName(), 0).versionName;
        assertTrue(allText.contains("v" + versionName));
        assertTrue(allText.contains("© 2026 마루랑 루이. All rights reserved."));
        assertTrue(allText.contains("Developed by 송영준 (Yeongjun Song)"));
        list.scrollTo(0, list.getChildAt(0).getHeight());
        assertTrue(list.getScrollY() > 0);
        assertFalse(list.canScrollVertically(1));
        assertTrue(logout.getWidth() > 0 && logout.getLeft() < panel.getWidth() / 2);
    }

    @Test
    public void drawerCoversTopicComposerAndStylePickerIsCompact() {
        a.theme.prefs.edit().putString(IntentTimeline.KEY, "intent").apply();
        c.topics.open(true);
        c.prompt.setText("작성 중인 질문");
        c.view.findViewById(R.id.menu).performClick();
        ViewGroup body = c.view.findViewById(R.id.chatBody);
        assertEquals(View.VISIBLE, a.drawer.getVisibility());
        assertTrue(body.indexOfChild(a.drawer) > body.indexOfChild(c.view.findViewById(R.id.chatContent)));
        assertSame(c.topics.stage, c.topics.composer.getParent());
        a.drawer.close(false);
        assertEquals("작성 중인 질문", c.prompt.getText().toString());

        Page p = new Page(a, "채팅창");
        new DisplaySettings(a).cards(p);
        View row = p.body.getChildAt(0);
        row.measure(View.MeasureSpec.makeMeasureSpec(350, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
        row.layout(0, 0, 350, row.getMeasuredHeight());
        Dropdown style = row.findViewById(R.id.dropdown);
        assertEquals("채팅창 스타일", style.getContentDescription());
        assertEquals(1, style.getSelectedItemPosition());
        assertTrue(style.getTop() - row.findViewById(R.id.label).getBottom() <= a.theme.dp(12));
        p.close();
    }

    @Test
    public void logoutStaysBelowListsAndConfirmationCanBeCancelled() throws Exception {
        c.view.findViewById(R.id.menu).performClick();
        await(() -> !a.sessions.isEmpty());
        idle();
        for (int i = 0; i < 36; i++)
            a.sessions.add(obj("session_id", "session_" + i, "name", "지난 대화 " + i));
        a.drawer.menu.draw();
        RenderTest.capture(root, "logout-list");
        View panel = a.drawer.panel;
        assertNull(CardTest.find((ViewGroup) panel, "로그아웃"));
        panel.findViewById(R.id.settings).performClick();
        idle();
        View settings = a.dialogs.get(0).findViewById(R.id.page);
        settings.measure(
                View.MeasureSpec.makeMeasureSpec(390, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(410, View.MeasureSpec.EXACTLY));
        settings.layout(0, 0, 390, 410);
        assertScrollableBottomLogout(settings, R.id.scroll, R.id.body, R.id.decisions);
        CardTest.find(settings.findViewById(R.id.body), "로그아웃").performClick();
        CardTest.find(a.dialogs.get(1).findViewById(R.id.decisions), "취소").performClick();
        idle();
        assertTrue(a.connected && !api.loggedOut);
        CardTest.find(settings.findViewById(R.id.body), "로그아웃").performClick();
        CardTest.find(a.dialogs.get(1).findViewById(R.id.decisions), "로그아웃").performClick();
        await(() -> api.loggedOut);
        assertFalse(a.connected);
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
        c.current = obj("session_id",first,"backend","claude");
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
        assertFalse(
                api.calls.stream()
                        .anyMatch(call -> call.endsWith("/cancel") || call.endsWith("/chat")));
    }

    private LinearLayout actions(Sessions drawer, View more, String... expected) {
        more.performClick();
        idle();
        assertTrue(a.dialogs.isEmpty());
        assertSame(drawer, a.drawer.menu);
        PopupWindow popup = drawer.actions;
        assertTrue(popup.isShowing() && popup.isFocusable() && popup.isOutsideTouchable());
        LinearLayout bar = (LinearLayout) popup.getContentView();
        assertEquals(LinearLayout.HORIZONTAL, bar.getOrientation());
        assertEquals(expected.length, bar.getChildCount());
        assertTrue(popup.getWidth() <= a.drawer.panel.getWidth());
        for (int i = 0; i < expected.length; i++) {
            View icon = bar.getChildAt(i);
            assertTrue(icon instanceof ImageButton && icon.isClickable());
            assertEquals(expected[i], icon.getContentDescription());
            assertEquals(expected[i], icon.getTooltipText());
        }
        return bar;
    }

    private View measureDialog(int available) {
        android.app.Dialog dialog = a.dialogs.get(a.dialogs.size() - 1);
        WindowManager.LayoutParams window = dialog.getWindow().getAttributes();
        assertEquals(Gravity.CENTER, window.gravity);
        assertEquals(WindowManager.LayoutParams.WRAP_CONTENT, window.height);
        assertTrue(window.width > 0 && window.width <= a.getResources().getConfiguration().screenWidthDp - 32);
        View panel = dialog.findViewById(R.id.page);
        panel.measure(View.MeasureSpec.makeMeasureSpec(window.width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(available, View.MeasureSpec.AT_MOST));
        panel.layout(0, 0, window.width, panel.getMeasuredHeight());
        assertTrue(panel.getHeight() > 100 && panel.getHeight() <= available);
        ViewGroup bar = panel.findViewById(R.id.decisions);
        assertEquals(panel.getHeight(), bar.getBottom());
        assertTrue(panel.findViewById(R.id.scroll).getBottom() <= bar.getTop());
        for (int i = 0; i < bar.getChildCount(); i++) {
            View button = bar.getChildAt(i);
            assertTrue(button.getWidth() >= 44 && button.getRight() <= bar.getWidth());
        }
        return panel;
    }

    @Test
    @Config(qualifiers = "ko-rKR-w740dp-h360dp-land-mdpi")
    public void dialogGrowsAndShrinksWithContentsAndKeepsActionsVisible() {
        Page p = new Page(a, "확인", Page.Size.COMPACT);
        TextView message = p.text("이 기기에서 로그아웃할까요?");
        p.action("취소", p::close);
        p.action("로그아웃", () -> fail("unexpected logout"));
        int small = measureDialog(360).getHeight();
        assertTrue(small < 210);
        assertEquals(400, p.page.getWidth());
        message.setText(String.join("", Collections.nCopies(80, "긴 확인 내용입니다. ")));
        assertEquals(306, measureDialog(360).getHeight());
        assertEquals(230, measureDialog(230).getHeight());
        ScrollView scroll = p.page.findViewById(R.id.scroll);
        int top = p.footer.getTop();
        scroll.scrollTo(0, p.body.getHeight());
        assertTrue(scroll.getScrollY() > 0);
        assertFalse(scroll.canScrollVertically(1));
        assertEquals(top, p.footer.getTop());
        message.setText("취소할까요?");
        assertEquals(small, measureDialog(360).getHeight());
        p.footer.getChildAt(0).performClick();
        assertFalse(p.open());
    }

    @Test
    public void conversationActionsKeepListAndTargetChosenRow() throws Exception {
        Sessions drawer = new Sessions(c);
        drawer.show();
        await(() -> !a.sessions.isEmpty());
        idle();
        JSONObject pinned = obj("session_id", "other", "name", "생활비", "pinned_at", "2026-12-22");
        a.sessions.add(pinned);
        drawer.draw();
        idle();
        View pinnedMore = drawer.p.body.findViewById(R.id.more);
        String[] labels = {"고정 해제", "태그", "이름 변경", "삭제"};
        actions(drawer, pinnedMore, labels);
        RenderTest.capture(root, "session-actions", pinnedMore, drawer.actions);
        drawer.dismissActions();
        assertNull(drawer.actions);
        assertSame(drawer, a.drawer.menu);
        for (int i = 1; i < 4; i++) {
            actions(drawer, pinnedMore, labels).getChildAt(i).performClick();
            idle();
            assertNull(drawer.actions);
            assertEquals(1, a.dialogs.size());
            View page = a.dialogs.get(0).findViewById(R.id.page);
            assertEquals(
                    new String[] {"", "태그 설정", "대화 이름 변경", "확인"}[i],
                    page.<TextView>findViewById(R.id.pageTitle).getText());
            assertTrue(measureDialog(844).getHeight() < 330);
            if (i == 3) {
                assertTrue(page.getHeight() < 230);
                RenderTest.captureDialog(root, page, "delete-dialog");
                assertFalse(page.findViewById(R.id.scroll).canScrollVertically(1));
                LinearLayout body = page.findViewById(R.id.body);
                assertTrue(((TextView) body.getChildAt(0)).getText().toString().contains("생활비"));
            }
            page.<LinearLayout>findViewById(R.id.decisions).getChildAt(0).performClick();
            idle();
            assertTrue(a.dialogs.isEmpty());
        }
        assertFalse(api.calls.stream().anyMatch(call -> call.startsWith("DELETE ")));
        View normal = null;
        for (int i = 0; i < drawer.p.body.getChildCount(); i++) {
            View button = drawer.p.body.getChildAt(i).findViewById(R.id.more);
            if (button != null && button != pinnedMore) normal = button;
        }
        assertNotNull(normal);
        actions(drawer, normal, "상단에 고정", "태그", "이름 변경", "삭제").getChildAt(0).performClick();
        await(() -> api.calls.contains("PATCH " + Gateway.S + "/" + second));
        assertTrue(api.pinRequest.getBoolean("pinned"));
        assertNull(drawer.actions);
        assertEquals("", c.sid());
        assertSame(drawer, a.drawer.menu);
        View service = drawer.item(obj("session_id", "service", "channel_type", "managed_service"));
        assertEquals(View.GONE, service.findViewById(R.id.more).getVisibility());
    }

    @Test
    @Config(qualifiers = "ko-rKR-w840dp-h600dp-land-mdpi")
    public void wideMenuLimitsServiceToSplitAndClosesWithDrawer() throws Exception {
        Sessions drawer = new Sessions(c);
        drawer.show();
        await(() -> !a.sessions.isEmpty());
        idle();
        View more = drawer.p.body.findViewById(R.id.more);
        actions(drawer, more, "화면 분할", "상단에 고정", "태그", "이름 변경", "삭제");
        drawer.draw();
        assertNull(drawer.actions);
        View service = drawer.item(obj("session_id", "service", "channel_type", "managed_service"));
        actions(drawer, service.findViewById(R.id.more), "화면 분할");
        drawer.p.close();
        assertNull(drawer.actions);
    }

    @Test
    public void settingsRowsIndentOneLevelAndKeepFullTouchWidth() throws Exception {
        new Settings(c).show();
        View page = a.dialogs.get(0).findViewById(R.id.page);
        RenderTest.capture(page, "settings-indent");
        LinearLayout body = page.findViewById(R.id.body);
        int headings = 0, cards = 0, rows = 0;
        View firstRow = null;
        for (int i = 0; i < body.getChildCount(); i++) {
            View item = body.getChildAt(i);
            if (item instanceof Button) continue;
            if (item instanceof TextView) {
                if ("muted".equals(item.getTag())) continue;
                assertEquals("section-label", item.getTag());
                headings++;
            } else if (item instanceof LinearLayout card && "card-list".equals(card.getTag())) {
                cards++;
                for (int j = 0; j < card.getChildCount(); j++) {
                    View row = card.getChildAt(j);
                    if ("line".equals(row.getTag())) continue;
                    assertEquals(a.theme.dp(16), row.getPaddingStart());
                    assertEquals(card.getWidth(), row.getWidth());
                    assertTrue(row.isClickable());
                    if (firstRow == null) firstRow = row;
                    rows++;
                }
            }
        }
        assertEquals(6, headings);
        assertEquals(6, cards);
        assertEquals(19, rows);
        assertNotNull(firstRow);
        firstRow.performClick();
        assertEquals("일반 설정", a.dialogs.get(1).<TextView>findViewById(R.id.pageTitle).getText());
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
        idle();
        assertNotNull(a.drawer);
        menu.performClick();
        idle();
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
        LinearLayout modelCard = (LinearLayout) p.body.getChildAt(1);
        assertEquals(2, modelCard.getChildCount());
        View normal = modelCard.getChildAt(0);
        Dropdown list = normal.findViewById(R.id.modelDropdown);
        assertEquals(3, list.getCount());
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
        View auxiliary = modelCard.getChildAt(1);
        Dropdown picker = auxiliary.findViewById(R.id.modelDropdown);
        assertEquals(0, picker.getSelectedItemPosition());
        picker.setSelection(1);
        await(() -> "codex".equals(str(api.general, "auxiliary_backend")) && !p.saving);
        auxiliary.<LinearLayout>findViewById(R.id.effortTicks).getChildAt(1).performClick();
        await(() -> "medium".equals(str(api.general, "auxiliary_reasoning_effort")) && !p.saving);
        assertEquals("claude", str(api.general, "default_backend"));
        picker.setSelection(0);
        await(() -> api.general.isNull("auxiliary_model") && !p.saving);
        assertFalse(auxiliary.findViewById(R.id.reasoning).isEnabled());
        list.setSelection(0);
        RenderTest.capture(p.page, "auto-model");
        await(() -> api.general.isNull("default_backend") && !p.saving);
        assertFalse(normal.findViewById(R.id.reasoning).isEnabled());
        LinearLayout cacheCard = (LinearLayout) p.body.getChildAt(3);
        Switch master = cacheCard.getChildAt(0).findViewById(R.id.choice);
        master.performClick();
        await(
                () ->
                        !api.general.optBoolean("service_cache_enabled")
                                && p.body.getChildCount() > 3
                                && !p.saving);
        LinearLayout updatedCacheCard = (LinearLayout) p.body.getChildAt(3);
        assertFalse(updatedCacheCard.getChildAt(2).findViewById(R.id.choice).isEnabled());
    }

    @Test
    public void storageInboxAndMaintenance() throws Exception {
        String tid="turn_44444444444444444444444444444444";
        List<String> sent=new CopyOnWriteArrayList<>();
        a.api=new Fake() {
            @Override JSONObject request(String url,String method,Object payload,String key) throws Exception {
                if(url.startsWith(ResultCenter.INBOX+"?"))return obj("through",1,"unread",1,"data",new JSONArray()
                        .put(obj("title","아침 날씨","turn_id",tid,"summary","맑음","ready",1797985649)));
                if(url.endsWith(tid))return obj("turn_id",tid,"status","completed","schedule_result",obj(),
                        "message",obj("content","오늘은 맑습니다."),"ready",1797985649);
                if(url.equals(ResultCenter.INBOX)){sent.add(payload.toString());return obj("unread",0);}
                if(url.equals(ResultCenter.STORAGE))return obj("chat",1048576,"cache",3072,"results",100000,
                        "workspace",204800,"channel","general","trash",0,"sessions",new JSONArray());
                if(url.endsWith("/runner/channels"))return obj("enabled",true,"channels",obj("general",true));
                if(url.endsWith("/runner/storage"))return obj("manage",true,"capacity",obj("total",8000000,"free",7000000,"used",1000000));
                if(url.endsWith("/maintenance")){
                    sent.add(payload.toString());
                    return obj("ticket","test","count",2,"schedules",1,"ready",true,"linked",new JSONArray().put("파일 보고서"));
                }
                return super.request(url,method,payload,key);
            }
        };
        ResultCenter.badge(c,3);
        assertEquals("3",c.view.<TextView>findViewById(R.id.resultBadge).getText().toString());
        RenderTest.capture(root,"result-header");
        c.view.findViewById(R.id.resultInbox).performClick();
        LinearLayout feed=a.dialogs.get(0).findViewById(R.id.body);
        await(()->feed.getChildCount()>=2);
        LinearLayout header=a.dialogs.get(0).findViewById(R.id.pageHeader);
        assertNotNull(header.findViewWithTag("result-header-actions"));
        RenderTest.capture((View)feed.getRootView(),"result-list");
        ((ViewGroup)feed.getChildAt(1)).getChildAt(1).performClick();
        await(()->!sent.isEmpty());
        assertTrue(sent.get(0).contains("read"));
        assertEquals(View.GONE,c.view.findViewById(R.id.resultBadge).getVisibility());
        a.closePages();
        new ResultCenter(c).storage();
        LinearLayout storage=a.dialogs.get(0).findViewById(R.id.body);
        await(()->storage.getChildCount()>=10);
        RenderTest.capture(storage.getRootView(),"account-storage");
        a.closePages();
        Page page=new Page(a,"상태 보기");
        RunnerMonitor monitor=new RunnerMonitor(page,false);
        await(()->monitor.workspace.getChildCount()==1 && ((LinearLayout)monitor.workspace.getChildAt(0)).getChildCount()==3);
        RenderTest.capture(page.page,"runner-maintenance");
        ((LinearLayout)monitor.workspace.getChildAt(0)).getChildAt(2).performClick();
        await(()->sent.size()==2);
        LinearLayout body=a.dialogs.get(1).findViewById(R.id.body);
        await(()->body.getChildCount()>3);
        assertTrue(sent.get(1).contains("reset"));
        assertFalse(sent.get(1).contains("confirm"));
        a.closePages();
    }

    @Test
    public void switchesAndUsage() throws Exception {
        Page page = new Page(a, "Runner");
        new Tools(c).runnerStatus(page);
        LinearLayout pair = page.body.findViewById(R.id.runnerPair);
        await(() -> pair.getChildCount() == 1);
        assertTrue(pair.getChildAt(0).findViewById(R.id.toggle) instanceof Switch);
        new ModelUsage(a).show();
        LinearLayout usage = a.dialogs.get(1).findViewById(R.id.body);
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

    @Test
    public void thirdFeedbackBatchBehaviors() throws Exception {
        // 4. Drawer uses the chat navigation surface
        c.view.findViewById(R.id.menu).performClick();
        await(() -> !a.sessions.isEmpty());
        idle();
        assertEquals(View.VISIBLE, a.drawer.getVisibility());
        assertEquals(a.theme.chatChrome, ((android.graphics.drawable.ColorDrawable) a.drawer.menu.p.body.getBackground()).getColor());

        assertEquals(a.theme.chatChrome, ((android.graphics.drawable.ColorDrawable)
                a.drawer.panel.findViewById(R.id.bottom).getBackground()).getColor());

        // 6. Opening Settings and closing via X or Back keeps drawer open
        a.drawer.panel.findViewById(R.id.settings).performClick();
        idle();
        assertEquals(1, a.dialogs.size());
        a.dialogs.get(0).findViewById(R.id.close).performClick();
        idle();
        assertTrue(a.dialogs.isEmpty());
        assertEquals(View.VISIBLE, a.drawer.getVisibility());

        a.drawer.panel.findViewById(R.id.settings).performClick();
        idle();
        assertEquals(1, a.dialogs.size());
        a.onBackPressed();
        idle();
        assertTrue(a.dialogs.isEmpty());
        assertEquals(View.VISIBLE, a.drawer.getVisibility());

        // 8. Vertical attachment menu with icon + label items
        a.drawer.close(false);
        idle();
        LinearLayout attachMenu = c.view.findViewById(R.id.attachMenu);
        assertEquals(LinearLayout.VERTICAL, attachMenu.getOrientation());
        assertEquals("사진 첨부", ((TextView) attachMenu.findViewById(R.id.attachMedia)).getText().toString());
        assertEquals("파일 첨부", ((TextView) attachMenu.findViewById(R.id.attachFile)).getText().toString());

        // 3. Favorite command chips: no inline X when populated; long-press shows Edit & Delete popup above chip
        c.open("");
        idle();
        LinearLayout suggestions = c.view.findViewById(R.id.homeSuggestions);
        assertEquals(3, suggestions.getChildCount());
        ViewGroup firstRow = (ViewGroup) suggestions.getChildAt(0);
        assertEquals(1, firstRow.getChildCount());
        Button firstChip = firstRow.findViewById(R.id.suggestion1);
        assertTrue(firstChip.getText().toString().contains("가계부"));
        assertTrue(firstChip.performLongClick());
        idle();
        assertNotNull(c.suggestionActions);
        assertTrue(c.suggestionActions.isShowing());
        LinearLayout bar = (LinearLayout) c.suggestionActions.getContentView();
        assertEquals(2, bar.getChildCount());
        ImageButton editBtn = (ImageButton) bar.getChildAt(0);
        ImageButton deleteBtn = (ImageButton) bar.getChildAt(1);
        assertEquals("수정", editBtn.getContentDescription().toString());
        assertEquals("삭제", deleteBtn.getContentDescription().toString());

        // Clicking edit opens a rounded popup dialog with transparent decor and bottom footer padding
        editBtn.performClick();
        idle();
        assertEquals(1, a.dialogs.size());
        android.app.Dialog editDialog = a.dialogs.get(0);
        View editPage = editDialog.findViewById(R.id.page);
        View editFooter = editDialog.findViewById(R.id.decisions);
        assertEquals("dialog-card", editPage.getTag());
        assertTrue(editPage.getClipToOutline());
        assertEquals(android.graphics.Color.TRANSPARENT, ((android.graphics.drawable.ColorDrawable) editDialog.getWindow().getDecorView().getBackground()).getColor());
        assertTrue(editFooter.getPaddingBottom() >= a.theme.dp(16));
        RenderTest.capture(editPage, "dialog-rounded");
        editDialog.dismiss();
        idle();

        // Long-press again and click Delete -> turns slot into clean empty chip (no right-side + button)
        assertTrue(firstChip.performLongClick());
        idle();
        ((LinearLayout) c.suggestionActions.getContentView()).getChildAt(1).performClick();
        idle();
        ViewGroup updatedFirstRow = (ViewGroup) suggestions.getChildAt(0);
        assertEquals(1, updatedFirstRow.getChildCount());
        Button emptyChip = updatedFirstRow.findViewById(R.id.suggestion1);
        assertTrue(emptyChip.getText().toString().contains("자주 쓰는 요청 추가"));
        assertTrue(a.account.contains("home_suggestions_v1"));

        // Opening soft keyboard hides favorite suggestions; closing restores them
        a.setImeVisible(true);
        assertEquals(View.GONE, suggestions.getVisibility());
        a.setImeVisible(false);
        assertEquals(View.VISIBLE, suggestions.getVisibility());
    }

    @Test
    public void appIconPickerSwitchesLauncherAliasesAndNotificationIcon() {
        new Settings(c).show();
        View settingsPage = a.dialogs.get(0).findViewById(R.id.page);
        clickByText(settingsPage, "앱 아이콘");
        idle();

        assertEquals(2, a.dialogs.size());
        View iconPage = a.dialogs.get(1).findViewById(R.id.page);
        assertEquals("앱 아이콘", iconPage.<TextView>findViewById(R.id.pageTitle).getText());
        assertEquals("ivory", AppIcons.currentId(a));
        assertEquals(R.drawable.notification_cats, AppIcons.largeNotificationIcon(a));

        clickByText(iconPage, "세이지");
        idle();

        android.content.pm.PackageManager pm = a.getPackageManager();
        String pkg = a.getPackageName();
        assertEquals("sage", AppIcons.currentId(a));
        assertEquals(R.drawable.app_icon_sage, AppIcons.largeNotificationIcon(a));
        assertEquals(
                android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                pm.getComponentEnabledSetting(
                        new android.content.ComponentName(pkg, "kr.marui.chat.LauncherSage")));
        assertEquals(
                android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                pm.getComponentEnabledSetting(
                        new android.content.ComponentName(pkg, "kr.marui.chat.LauncherIvory")));
        assertEquals(
                android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                pm.getComponentEnabledSetting(
                        new android.content.ComponentName(pkg, "kr.marui.chat.LauncherBlack")));

        clickByText(iconPage, "블랙");
        idle();
        assertEquals("black", AppIcons.currentId(a));
        assertEquals(R.drawable.app_icon_black, AppIcons.largeNotificationIcon(a));
        assertEquals(
                android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                pm.getComponentEnabledSetting(
                        new android.content.ComponentName(pkg, "kr.marui.chat.LauncherBlack")));

        clickByText(iconPage, "아이보리");
        idle();
        assertEquals("ivory", AppIcons.currentId(a));
        assertEquals(R.drawable.notification_cats, AppIcons.largeNotificationIcon(a));
        assertEquals(
                android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                pm.getComponentEnabledSetting(
                        new android.content.ComponentName(pkg, "kr.marui.chat.LauncherIvory")));

        // Topbar & chat-center logo cats use the theme-tinted drawable and recolor on theme switch
        ImageView topCat = c.view.findViewById(R.id.cat);
        ImageView homeCat = c.view.findViewById(R.id.homeCat);
        assertNotNull(topCat.getDrawable());
        assertNotNull(homeCat.getDrawable());
        assertNotNull(topCat.getColorFilter());
        assertNotNull(homeCat.getColorFilter());
        android.graphics.ColorFilter before = topCat.getColorFilter();
        a.theme.prefs.edit().putString("marui-chat-theme", "obsidian-cyan").apply();
        a.applyTheme();
        assertNotNull(topCat.getColorFilter());
        assertNotEquals(before, topCat.getColorFilter());
    }

    static void clickByText(View root, String text) {
        View target = findByText(root, text);
        assertNotNull("Expected view with text: " + text, target);
        while (target != null && !target.isClickable() && target.getParent() instanceof View parent) {
            target = parent;
        }
        assertNotNull(target);
        assertTrue(target.performClick());
    }

    static View findByText(View root, String text) {
        if (root instanceof TextView tv && text.contentEquals(tv.getText())) return tv;
        if (root instanceof ViewGroup vg) {
            for (int i = 0; i < vg.getChildCount(); i++) {
                View found = findByText(vg.getChildAt(i), text);
                if (found != null) return found;
            }
        }
        return null;
    }
}
