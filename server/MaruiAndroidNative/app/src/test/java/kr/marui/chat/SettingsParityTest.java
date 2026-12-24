package kr.marui.chat;

import static kr.marui.chat.CardTest.find;
import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.app.Dialog;
import android.graphics.*;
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
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class SettingsParityTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    Settings settings;
    Server server;

    static class Server extends Fake {
        List<JSONObject> saved = new CopyOnWriteArrayList<>();
        String memoryLanguage = "english";
        boolean failMemoryLanguage;
        JSONObject vault =
                obj(
                        "revision",
                        "snapshot",
                        "tools",
                        new JSONArray().put(obj("id", "camera", "name", "영상 조회")),
                        "items",
                        new JSONArray()
                                .put(
                                        obj(
                                                "id",
                                                "desk",
                                                "label",
                                                "서재",
                                                "category",
                                                "카메라",
                                                "fields",
                                                new JSONArray()
                                                        .put(
                                                                obj(
                                                                        "kind",
                                                                        "password",
                                                                        "id",
                                                                        "password",
                                                                        "label",
                                                                        "비밀번호"))))
                                .put(
                                        obj(
                                                "id",
                                                "home",
                                                "label",
                                                "거실",
                                                "category",
                                                "카메라",
                                                "last_use",
                                                1781200000,
                                                "fields",
                                                new JSONArray()
                                                        .put(
                                                                obj(
                                                                        "kind",
                                                                        "username",
                                                                        "id",
                                                                        "login",
                                                                        "label",
                                                                        "사용자 이름"))
                                                        .put(
                                                                obj(
                                                                        "kind",
                                                                        "password",
                                                                        "id",
                                                                        "password",
                                                                        "label",
                                                                        "비밀번호")))),
                        "links",
                        new JSONArray()
                                .put(obj("item", "home", "tool_id", "camera", "target", "거실 카메라")),
                        "schedules",
                        new JSONArray()
                                .put(
                                        obj(
                                                "item",
                                                "home",
                                                "title",
                                                "저녁 확인",
                                                "target",
                                                "거실 카메라",
                                                "tool_id",
                                                "camera",
                                                "next_run_at",
                                                1798801000))
                                .put(obj("item", "desk", "title", "아침 확인", "blocked", 1)));

        @Override
        JSONObject request(String url, String method, Object payload, String key) throws Exception {
            if (payload instanceof JSONObject b) saved.add(new JSONObject(b.toString()));
            if (url.equals(Gateway.G + "/attachment-limit")) return (JSONObject) payload;
            if (url.equals(Gateway.G + "/memory-language")) {
                if (failMemoryLanguage) throw new java.io.IOException("offline");
                memoryLanguage = ((JSONObject) payload).getString("memory_write_language");
                return obj("memory_write_language", memoryLanguage);
            }
            if (url.equals(Gateway.G)) return obj(Media.LIMIT, 200, "memory_write_language", memoryLanguage);
            if (url.equals(VaultSettings.PATH))
                return method.equals("GET") ? vault : obj("ok", true);
            if (url.equals(Tools.RPATH + "execution"))
                return obj("slots", 8, "occupied", 3, "waiting", 2, "oldest_seconds", 122);
            if (url.equals(Tools.RPATH + "channels"))
                return obj("enabled", true, "channels", obj("general", true, "instant", false));
            if (url.equals(Tools.RPATH + "storage"))
                return obj(
                        "capacity", obj("used", 11L << 30, "total", 32L << 30, "free", 20L << 30));
            if (url.equals(A + "/overview"))
                return obj(
                        "settings",
                        obj(
                                "proactive",
                                true,
                                "start",
                                "09:00",
                                "end",
                                "22:00",
                                "maximum",
                                4,
                                "gap",
                                60,
                                "interval",
                                30,
                                "recent",
                                true,
                                "memory",
                                false,
                                "wait_reply",
                                true,
                                "guidance",
                                "필요한 경우 먼저 알려주세요."));
            if (url.equals(S + "/instant")) return (JSONObject) payload;
            if (url.equals(Tools.SK))
                return obj(
                        "skills",
                        new JSONArray()
                                .put(obj("name", "날씨 확인", "id", "weather"))
                                .put(obj("name", "생활비 기록", "id", "expense")),
                        "skill_info",
                        obj(
                                "weather",
                                obj("origin", "builtin", "tools", new JSONArray().put("weather"))));
            if (url.equals(L))
                return obj(
                        "skill_count",
                        2,
                        "tools",
                        new JSONArray()
                                .put(
                                        obj(
                                                "name",
                                                "날씨 조회",
                                                "kind",
                                                "script",
                                                "source",
                                                "날씨 확인",
                                                "general_allowed",
                                                true,
                                                "configurable",
                                                true,
                                                "id",
                                                "weather"))
                                .put(
                                        obj(
                                                "name",
                                                "문서 읽기",
                                                "kind",
                                                "native",
                                                "id",
                                                "read",
                                                "configurable",
                                                true,
                                                "check",
                                                obj("status", "verified"))));
            if (url.startsWith(L + "/")) return obj("items", new JSONArray());
            return super.request(url, method, payload, key);
        }
    }

    @Before
    public void init() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        a.api = server = new Server();
        a.connected = true;
        a.account = a.getSharedPreferences("fixture", 0);
        a.instant =
                obj(
                        "session_id",
                        first,
                        "instant",
                        true,
                        "backend",
                        "codex",
                        "model",
                        "demo",
                        "context_limit",
                        16384,
                        "context_minutes",
                        30,
                        "reasoning_effort",
                        "medium");
        settings = new Settings(a.primary);
    }

    @After
    public void close() {
        controller.close();
    }

    Dialog top() {
        return a.dialogs.get(a.dialogs.size() - 1);
    }

    static List<View> views(View v, int id) {
        List<View> found = new ArrayList<>();
        if (v.getId() == id) found.add(v);
        if (v instanceof ViewGroup g)
            for (int i = 0; i < g.getChildCount(); i++) found.addAll(views(g.getChildAt(i), id));
        return found;
    }

    static String text(View v) {
        if (v instanceof TextView t) return t.getText().toString();
        StringBuilder result = new StringBuilder();
        if (v instanceof ViewGroup g)
            for (int i = 0; i < g.getChildCount(); i++) result.append(text(g.getChildAt(i)));
        return result.toString();
    }

    @Test
    public void sharedMemoryLanguagePersistsAndRevertsOnFailure() throws Exception {
        Page panel = new Page(a, "일반 & Instant 대화 세션");
        settings.memoryContent(panel);
        Dropdown language = panel.body.findViewById(R.id.dropdown);
        await(() -> language.isEnabled() && "영어".equals(language.getSelectedItem()));
        language.setSelection(1);
        await(() -> language.isEnabled() && "대화 언어".equals(language.getSelectedItem()));
        assertEquals("conversation", server.saved.get(0).getString("memory_write_language"));
        panel.close();

        Page reopened = new Page(a, "일반 & Instant 대화 세션");
        settings.memoryContent(reopened);
        Dropdown restored = reopened.body.findViewById(R.id.dropdown);
        await(() -> restored.isEnabled() && "대화 언어".equals(restored.getSelectedItem()));
        server.failMemoryLanguage = true;
        restored.setSelection(0);
        await(() -> restored.isEnabled() && "대화 언어".equals(restored.getSelectedItem()));
    }

    @Test
    public void attachmentBudget() throws Exception {
        Page panel = new Page(a, "일반 옵션");
        settings.attachmentOptions(panel);
        SeekBar slider = panel.body.findViewById(R.id.slider);
        await(() -> slider.isEnabled() && a.media.limit() == 200);
        assertEquals(499, slider.getMax());
        assertEquals(199, slider.getProgress());
        slider.onKeyDown(KeyEvent.KEYCODE_DPAD_RIGHT, new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_DPAD_RIGHT));
        await(() -> a.media.limit() > 200 && slider.isEnabled());
        assertEquals(a.media.limit(), server.saved.get(0).getInt(Media.LIMIT));
        assertTrue(a.media.fits((long) a.media.limit() << 20));
        assertFalse(a.media.fits(((long) a.media.limit() << 20) + 1));
    }

    @Test
    public void allTenMultiHueThemesPersistAndSyncSystemBars() throws Exception {
        Page panel = new Page(a, "테마");
        settings.themes(panel);
        String bodyText = text(panel.body);
        assertTrue(bodyText.contains("라이트 (6)"));
        assertTrue(bodyText.contains("다크 (4)"));
        Set<Integer> primaries = new HashSet<>();
        int index = 1; // System selection comes first.
        int lightCount = 0, darkCount = 0;
        for (JSONObject theme : rows(a.theme.labels, "themes")) {
            View tile = views(panel.body, R.id.themeRow).get(index);
            assertEquals(str(theme, "name"), tile.getContentDescription());
            tile.performClick();
            assertTrue(views(panel.body, R.id.themeRow).get(index++).isSelected());
            Appearance saved = new Appearance(a);
            assertEquals(str(theme, "id"), saved.prefs.getString("marui-chat-theme", ""));
            assertEquals(theme.optBoolean("isDark"), saved.dark);
            if (saved.dark) darkCount++;
            else lightCount++;
            assertEquals(saved.color(theme, "bgBase"), saved.bgBase);
            assertEquals(saved.color(theme, "bgSurface"), saved.bgSurface);
            assertEquals(saved.color(theme, "bgSubtle"), saved.bgSubtle);
            assertEquals(saved.color(theme, "primary"), saved.primary);
            assertEquals(saved.color(theme, "secondary"), saved.secondary);
            assertEquals(saved.color(theme, "danger"), saved.danger);
            assertEquals(
                    saved.bgBase,
                    ((android.graphics.drawable.ColorDrawable)
                                    a.getWindow().getDecorView().getBackground())
                            .getColor());
            androidx.core.view.WindowInsetsControllerCompat insets =
                    androidx.core.view.WindowCompat.getInsetsController(
                            a.getWindow(), a.getWindow().getDecorView());
            assertEquals(!saved.dark, insets.isAppearanceLightStatusBars());
            assertEquals(!saved.dark, insets.isAppearanceLightNavigationBars());
            assertTrue(primaries.add(saved.primary));
            for (int bg : new int[] {saved.bgBase, saved.bgSurface, saved.bgSubtle}) {
                assertTrue(
                        androidx.core.graphics.ColorUtils.calculateContrast(saved.textMain, bg)
                                >= 4.5);
            }
            assertTrue(
                    androidx.core.graphics.ColorUtils.calculateContrast(
                                    saved.primaryContrast, saved.primary)
                            >= 4.5);
            if (index == 2) RenderTest.capture(panel.page, "multihue-themes");
        }
        assertEquals(6, lightCount);
        assertEquals(4, darkCount);
        assertEquals(10, primaries.size());
    }

    @Test
    public void displayAndFonts() throws Exception {
        Page panel = new Page(a, "테마");
        settings.themes(panel);
        RenderTest.capture(panel.page, "themes-grid");
        assertEquals(11, views(panel.body, R.id.themeRow).size());
        assertEquals(2, panel.body.<LinearLayout>findViewById(R.id.swatch).getChildCount());
        assertNotNull(panel.body.findViewById(R.id.themeSecondary));
        views(panel.body, R.id.themeRow).get(2).performClick();
        assertTrue(views(panel.body, R.id.themeRow).get(2).isSelected());
        panel.page.<TextView>findViewById(R.id.pageTitle).setText("글꼴");
        new DisplaySettings(a).fonts(panel);
        RenderTest.capture(panel.page, "font-options");
        LinearLayout fontCard = (LinearLayout) panel.body.getChildAt(1);
        for (int i = 1; i <= 3; i++) {
            assertNotNull(a.theme.family(i));
            fontCard.getChildAt(i * 2).performClick();
            assertEquals(Appearance.FONTS[i], new Appearance(a).family);
            assertEquals(a.theme.face, a.primary.prompt.getTypeface());
            fontCard = (LinearLayout) panel.body.getChildAt(1);
        }
        panel.page.<TextView>findViewById(R.id.pageTitle).setText("채팅창");
        settings.cards(panel);
        RenderTest.capture(panel.page, "card-size");
        View sample = panel.page.findViewById(R.id.sampleCard);
        int old = sample.getWidth();
        SeekBar slider = (SeekBar) views(panel.page, R.id.slider).get(0);
        int key = KeyEvent.KEYCODE_DPAD_RIGHT;
        slider.onKeyDown(key, new KeyEvent(KeyEvent.ACTION_DOWN, key));
        RenderTest.capture(panel.page, "card-size-changed");
        assertTrue(sample.getWidth() > old);
        assertEquals(
                a.theme.cardFont,
                panel.page.<TextView>findViewById(R.id.sampleBody).getTextSize(),
                .5);
    }

    @Test
    public void homeSuggestionChipsFillPromptAndSubmitImmediately() throws Exception {
        a.models.add(obj("id", "demo", "backend", "codex", "name", "Demo"));
        a.primary.catalogLoaded();
        View chip = a.primary.view.findViewById(R.id.suggestion1);
        assertNotNull(chip);
        assertNotNull(a.primary.view.findViewById(R.id.suggestion2));
        assertNotNull(a.primary.view.findViewById(R.id.suggestion3));
        assertEquals(View.VISIBLE, a.primary.view.findViewById(R.id.homeSuggestions).getVisibility());
        chip.performClick();
        await(() -> !server.calls.isEmpty());
        assertTrue(
                server.calls.stream()
                        .anyMatch(call -> call.startsWith("POST " + Gateway.S)));
    }

    @Test
    public void sessionDropdownAndInlineSchedule() throws Exception {
        settings.memory();
        View memory = top().findViewById(R.id.page);
        RenderTest.capture(memory, "instant-context");
        assertTrue(memory.findViewById(R.id.chevron) instanceof ImageView);
        assertEquals(1, views(memory, R.id.dropdown).size());
        assertTrue(server.saved.isEmpty());
        Button oneHour = (Button) CardTest.find((ViewGroup) memory, "1시간");
        assertNotNull(oneHour);
        oneHour.performClick();
        RenderTest.capture(memory, "context-change");
        await(() -> a.instant.optInt("context_minutes") == 60);
        assertEquals(16384, a.instant.getInt("context_limit"));
        new Automation(a.primary).preferences(Automation.Section.AI);
        View auto = top().findViewById(R.id.page);
        await(() -> views(auto, R.id.field).size() == 5);
        RenderTest.capture(auto, "proactive-settings");
        for (View field : views(auto, R.id.field)) {
            View label = ((View) field.getParent()).findViewById(R.id.label);
            assertEquals(
                    LinearLayout.HORIZONTAL, ((LinearLayout) field.getParent()).getOrientation());
            assertTrue(label.getRight() <= field.getLeft());
        }
        assertEquals(3, views(auto, R.id.choice).size());
        for (View check : views(auto, R.id.choice)) {
            View row = (View) check.getParent();
            assertTrue(check.getLeft() >= row.findViewById(R.id.choiceLabel).getRight());
            assertEquals(row.getWidth(), check.getRight());
        }
    }

    @Test
    public void usageOrderedAndSecretsProtected() throws Exception {
        VaultSettings usage = new VaultSettings(a, VaultSettings.Section.USAGE);
        usage.load();
        await(() -> text(usage.p.body).contains("계정 연결 필요"));
        RenderTest.capture(usage.p.page, "secret-usage");
        String labels = text(usage.p.body);
        assertTrue(labels.indexOf("거실") < labels.indexOf("서재"));
        assertTrue(labels.contains("영상 조회"));
        assertTrue(labels.contains("다음 실행"));
        VaultSettings vault = new VaultSettings(a, VaultSettings.Section.ITEMS);
        vault.load();
        await(() -> views(vault.p.body, R.id.editItem).size() == 2);
        RenderTest.capture(vault.p.page, "secret-items");
        EditText search = vault.p.body.findViewById(R.id.field);
        search.setText("거실");
        assertEquals(1, views(vault.p.body, R.id.editItem).size());
        vault.p.body.findViewById(R.id.editItem).performClick();
        Dialog editor = top();
        assertTrue(
                (editor.getWindow().getAttributes().flags & WindowManager.LayoutParams.FLAG_SECURE)
                        != 0);
        ViewGroup root = editor.findViewById(R.id.page);
        assertTrue(root.getClipToOutline());
        RenderTest.capture(root, "secret-editor");
        List<View> fields = views(root, R.id.field);
        assertEquals(4, fields.size());
        assertEquals("", text(fields.get(3)));
        assertFalse(fields.get(3).isSaveEnabled());
        ((EditText) fields.get(2)).setText("changed");
        assertTrue(text(root).contains("연결 1개 · 예약 1건"));
        find(root, "변경 저장").performClick();
        await(() -> !editor.isShowing());
        JSONObject payload = server.saved.get(0);
        assertEquals("replace", str(payload, "action"));
        assertFalse(child(payload, "values").has("password"));
        assertEquals("snapshot", payload.getString("revision"));
        assertEquals("", text(fields.get(2)));
        await(() -> vault.p.body.findViewById(R.id.deleteItem) != null);
        vault.p.body.findViewById(R.id.deleteItem).performClick();
        assertEquals(1, server.saved.size());
        find(top().findViewById(R.id.page), "취소").performClick();
        assertEquals(1, server.saved.size());
    }

    @Test
    public void monitors() throws Exception {
        Page disk = new Page(a, "상태 보기");
        new RunnerMonitor(disk, false);
        await(() -> disk.body.findViewById(R.id.diskFill) != null);
        RenderTest.capture(disk.page, "runner-disk");
        assertTrue(text(disk.body).contains("34.4%"));
        assertTrue(text(disk.body).contains("1.00 GiB"));
        assertEquals(2, views(disk.body, R.id.toggle).size());
        Page slots = new Page(a, "Tool Runner");
        new RunnerMonitor(slots, true);
        await(() -> slots.body.findViewById(R.id.slotRing) != null);
        RenderTest.capture(slots.page, "runner-slots");
        assertEquals(3, slots.body.<SlotRing>findViewById(R.id.slotRing).occupied);
        assertTrue(text(slots.body).contains("2분 2초"));
        assertTrue(server.saved.isEmpty());
    }

    @Test
    public void libraryTabs() throws Exception {
        Page p = new Page(a, "스킬 라이브러리");
        SkillLibrary lib = new SkillLibrary(new Tools(a.primary), p);
        lib.open();
        await(() -> text(p.body).contains("날씨 확인"));
        RenderTest.capture(p.page, "skills");
        find(p.body, "실행 도구").performClick();
        await(() -> text(p.body).contains("날씨 조회"));
        RenderTest.capture(p.page, "execution-tools");
        p.body.<EditText>findViewById(R.id.field).setText("문서");
        assertFalse(text(p.body).contains("날씨 조회"));

        find(p.body, "세션 스킬").performClick();
        find(p.body, "공용 도구").performClick();
        await(() -> text(p.body).contains("서버 공용 도구"));
        assertFalse(text(p.body).contains("원래 대화에서"));
        assertTrue(server.saved.isEmpty());
    }

    @Test
    public void librarySelectionRequiresExplicitConfirmation() throws Exception {
        Page p = new Page(a, "스킬 라이브러리");
        SkillLibrary lib = new SkillLibrary(new Tools(a.primary), p);
        lib.open();
        find(p.body, "실행 도구").performClick();
        await(() -> find(p.body, "선택") != null);
        find(p.body, "선택").performClick();
        p.body.<Switch>findViewById(R.id.choice).performClick();
        assertEquals(2, lib.selected.size());
        find(p.footer, "선택한 도구 2개").performClick();
        ViewGroup actions = top().findViewById(R.id.body);
        for (View label : views(actions, R.id.label)) {
            if (text(label).equals("모두 비활성화"))
                ((View) label.getParent().getParent()).performClick();
        }
        assertTrue(server.saved.isEmpty());
        find(top().findViewById(R.id.page), "취소").performClick();
        assertTrue(server.saved.isEmpty());
    }

    @Test
    public void deleteIsScopedToConfirmedRow() throws Exception {
        VaultSettings vault = new VaultSettings(a, VaultSettings.Section.ITEMS);
        vault.load();
        await(() -> views(vault.p.body, R.id.deleteItem).size() == 2);
        views(vault.p.body, R.id.deleteItem).get(1).performClick();
        Dialog dialog = top();
        ViewGroup content = dialog.findViewById(R.id.page);
        assertTrue(text(content).contains("거실"));
        assertTrue(text(content).contains("저녁 확인"));
        assertTrue(server.saved.isEmpty());
        find(content, "삭제").performClick();
        await(() -> !dialog.isShowing());
        assertEquals(1, server.saved.size());
        JSONObject payload = server.saved.get(0);
        assertEquals("home", str(payload, "item"));
        assertEquals("delete", str(payload, "action"));
        assertTrue(payload.getBoolean("confirm"));
        assertEquals("snapshot", payload.getString("revision"));
    }

    @Test
    @Config(qualifiers = "ko-rKR-w840dp-h680dp-land-mdpi")
    public void roundedSettings() {
        settings.show();
        View panel = top().findViewById(R.id.page);
        assertTrue(panel.getClipToOutline());
        assertTrue(top().getWindow().getAttributes().width < 840);
        assertTrue(top().getWindow().getAttributes().height < 680);
    }
}
