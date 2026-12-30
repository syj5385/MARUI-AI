package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.view.autofill.AutofillValue;
import android.view.inputmethod.EditorInfo;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w840dp-h600dp-land")
public class ChatCommandsTest {
    private ActivityController<MainActivity> controller;
    private MainActivity a;
    private Chat chat;
    private Fake api;
    private LinearLayout items;

    @Before
    public void setup() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        api =
                new Fake() {
                    @Override
                    JSONObject request(String url, String method, Object body, String key)
                            throws Exception {
                        if (url.equals("/v1/backend-usage")) {
                            calls.add(method + " " + url);
                            return obj("data", new JSONArray());
                        }
                        if (url.endsWith("/resume")) {
                            calls.add(method + " " + url);
                            return obj("session_id", second, "status", "active", "backend", "codex");
                        }
                        return super.request(url, method, body, key);
                    }
                };
        a.api = api;
        a.account = a.getSharedPreferences("commands", 0);
        a.connected = a.usageAllowed = true;
        a.models.add(api.model);
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat = a.primary;
        chat.open("");
        chat.prompt.requestFocus();
        items = chat.view.findViewById(R.id.dropdownItems);
    }

    @After
    public void close() {
        a.closePages();
        controller.close();
    }

    @Test
    public void statusShowsTokenBreakdown() throws Exception {
        chat.current = obj("session_id", first);
        JSONObject usage = obj("input_tokens", 100, "cached_input_tokens", 81,
                "output_tokens", 7, "total_tokens", 107, "model_calls", 3,
                "auxiliary", obj("requests", 2, "total_tokens", 35, "unreported", 1));
        chat.transcript.items.add(obj("usage", usage));
        chat.prompt.setText("/st");
        items.getChildAt(0).performClick();
        assertEquals("세션 정보", title());
        String content = org.robolectric.Shadows.shadowOf(a.dialogs.get(0).getWindow().getDecorView()).innerText();
        assertTrue(content, content.contains("캐시 재사용 81 · 캐시 제외 입력 19"));
        assertTrue(content.contains("모델 호출 3회"));
        assertTrue(content.contains("보조 요청 2건 · 별도 35 토큰 · 미집계 1건"));
        assertFalse(Sessions.usageText(obj("total_tokens", 12)).contains("캐시"));
        assertTrue(Sessions.usageText(obj("context_used_tokens", 3, "context_window_tokens", 50))
                .contains("3 / 50"));
    }

    @Test public void sharedChatOmitsModelNoteWithoutChangingModelAccess() {
        TextView note = chat.view.findViewById(R.id.note);
        View model = chat.view.findViewById(R.id.model);
        for (boolean editable : new boolean[]{false, true}) {
            chat.current = obj("session_id", first, "backend", "codex",
                    "shared", obj("can_change_model", editable));
            chat.controls();
            assertEquals(View.GONE, note.getVisibility());
            assertEquals(0, note.length());
            assertEquals(editable, model.isEnabled());
            assertEquals(View.VISIBLE, chat.view.findViewById(R.id.silent).getVisibility());
        }
        chat.current = obj("session_id", second, "backend", "codex", "chat_style", "original");
        chat.controls();
        assertEquals(View.VISIBLE, note.getVisibility());
        assertTrue(note.length() > 0);
    }

    @Test public void mobileCommandStaysLocalAndRejectsSharedSessions() {
        chat.current=obj("session_id",first,"shared",obj("can_change_model",true));
        chat.prompt.setText("/mobile");
        chat.submit(false,null,null);
        assertTrue(a.dialogs.isEmpty());
        assertTrue(api.calls.isEmpty());
        chat.current=obj("session_id",first);
        chat.prompt.setText("/mobile");
        chat.submit(false,null,null);
        assertEquals("스마트폰 데이터 · 기기 전용",title());
        assertTrue(api.calls.isEmpty());
    }

    private String title() {
        assertEquals(1, a.dialogs.size());
        return a.dialogs.get(0).<TextView>findViewById(R.id.pageTitle).getText().toString();
    }

    private void key(int code) {
        assertTrue(chat.prompt.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, code)));
    }

    @Test
    public void chatPromptsRejectCredentialAutofillInBothPanes() throws Exception {
        a.split(first);
        await(() -> first.equals(a.secondary.sid()));
        for (Chat pane : new Chat[] {chat, a.secondary}) {
            EditText prompt = pane.prompt;
            assertTrue(prompt.requestFocus());
            assertTrue(prompt.isEnabled());
            assertFalse(prompt.isImportantForAutofill());
            assertEquals(View.AUTOFILL_TYPE_NONE, prompt.getAutofillType());
            prompt.setText("작성 중인 초안");
            assertNull(prompt.getAutofillValue());
            prompt.autofill(AutofillValue.forText("unexpected"));
            assertEquals("작성 중인 초안", prompt.getText().toString());
            assertEquals("작성 중인 초안", pane.draft.text);
        }
    }

    @Test
    public void autocompleteAndLocalUsage() throws Exception {
        chat.prompt.setText("/");
        assertEquals(2, items.getChildCount());
        key(KeyEvent.KEYCODE_DPAD_DOWN);
        assertTrue(items.getChildAt(1).isSelected());
        key(KeyEvent.KEYCODE_TAB);
        assertEquals("/usage", chat.draft.text);
        assertTrue(a.dialogs.isEmpty());
        chat.prompt.setText("/us");
        assertEquals(1, items.getChildCount());
        key(KeyEvent.KEYCODE_ESCAPE);
        assertEquals("/us", chat.draft.text);
        assertFalse(chat.commands.dismiss());
        chat.prompt.setText("/");
        key(KeyEvent.KEYCODE_DPAD_UP);
        chat.prompt.onEditorAction(EditorInfo.IME_ACTION_SEND);
        assertEquals("모델 한도", title());
        await(() -> api.calls.contains("GET /v1/backend-usage"));
        assertEquals("", chat.draft.text);
        assertTrue(api.calls.stream().noneMatch(s -> s.startsWith("POST")));
    }

    @Test
    public void statusPreservesAttachmentsAndDoesNotRunRemote() throws Exception {
        chat.current = obj("session_id", first);
        chat.draft.files.add(obj("name", "draft.txt"));
        chat.prompt.setText("/st");
        assertEquals(1, items.getChildCount());
        assertEquals(View.GONE, chat.view.findViewById(R.id.guide).getVisibility());
        assertEquals(View.GONE, chat.view.findViewById(R.id.keys).getVisibility());
        items.getChildAt(0).performClick();
        assertEquals("세션 정보", title());
        assertEquals("", chat.draft.text);
        assertEquals(1, chat.draft.files.size());
        assertTrue(api.calls.isEmpty());
    }

    @Test
    public void restrictedConversationsAndPermissions() throws Exception {
        a.usageAllowed = false;
        chat.current = obj("session_id", first);
        chat.prompt.setText("/status");
        chat.send.performClick();
        assertEquals("세션 정보", title());
        a.closePages();
        await(() -> a.dialogs.isEmpty());
        chat.current = obj("status", "closed", "session_id", second, "backend", "codex");
        chat.prompt.setText("/status");
        chat.send.performClick();
        assertEquals("세션 정보", title());
        assertEquals("보내기", chat.send.getContentDescription());
        assertTrue(api.calls.isEmpty());
        a.closePages();
        await(() -> a.dialogs.isEmpty());
        chat.prompt.setText("다시 이어서 진행해 줘");
        chat.send.performClick();
        await(() -> api.calls.stream().anyMatch(s -> s.endsWith("/chat")));
        assertTrue(api.calls.stream().anyMatch(s -> s.endsWith("/resume")));
    }

    @Test
    public void selectionIsLocalToSplitPane() throws Exception {
        chat.prompt.setText("기존 초안");
        a.split(first);
        await(() -> first.equals(a.secondary.sid()));
        Chat other = a.secondary;
        other.prompt.requestFocus();
        other.prompt.setText("/");
        a.onBackPressed();
        assertSame(other, a.secondary);
        other.prompt.setText("/status");
        other.send.performClick();
        assertEquals("세션 정보", title());
        assertEquals("기존 초안", chat.draft.text);
        assertEquals("", other.draft.text);
    }

    @Test
    public void hardwareEnterWhileBusyDoesNotCancelOrQueue() {
        chat.update(obj("turn_id", "running", "status", "running"));
        chat.prompt.setText("/status");
        chat.prompt.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_ENTER));
        chat.prompt.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, KeyEvent.KEYCODE_ENTER));
        assertEquals("세션 정보", title());
        assertEquals("응답 중지", chat.send.getContentDescription());
        assertTrue(api.calls.isEmpty());
    }

    @Test
    public void ordinaryMessageStillSends() throws Exception {
        chat.prompt.setText("/status 사용법");
        assertFalse(chat.commands.dismiss());
        chat.send.performClick();
        await(() -> api.calls.stream().anyMatch(s -> s.endsWith("/chat")));
        assertTrue(a.dialogs.isEmpty());
    }
}
