package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w320dp-h640dp-port")
public class ImprovementsTest {
    volatile JSONObject saved;
    MainActivity a;

    View find(View root, String text) {
        if (root instanceof TextView t && text.contentEquals(t.getText())) return t;
        if (root instanceof ViewGroup g)
            for (int i = 0; i < g.getChildCount(); i++) {
                View v = find(g.getChildAt(i), text);
                if (v != null) return v;
            }
        return null;
    }

    View named(View root, String label) {
        if (label.equals(root.getContentDescription())) return root;
        if (root instanceof ViewGroup group) {
            for (int i=0; i<group.getChildCount(); i++) {
                View result = named(group.getChildAt(i), label);
                if (result != null) return result;
            }
        }
        return null;
    }

    View top() {
        return a.dialogs.get(a.dialogs.size() - 1).getWindow().getDecorView();
    }

    @Test
    public void sharedListAndRegistrationLeaveDraftAlone() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            a = controller.get();
            a.api =
                    new Fake() {
                        @Override
                        JSONObject request(String url, String method, Object body, String key)
                                throws Exception {
                            if (!url.startsWith(Improvements.URL))
                                return super.request(url, method, body, key);
                            if ("PUT".equals(method)) {
                                assertEquals(Improvements.URL + "/2", url);
                                saved = obj("id", 2, "title", str((JSONObject)body,"title"), "content", str((JSONObject)body,"content"));
                                return saved;
                            }
                            if ("DELETE".equals(method)) {
                                assertEquals(Improvements.URL + "/2", url);
                                saved = null;
                                return obj("id",2);
                            }
                            if ("POST".equals(method)) {
                                assertFalse(str((JSONObject) body, "request_id").isEmpty());
                                saved =
                                        obj(
                                                "id",
                                                2,
                                                "title", str((JSONObject) body, "title"),
                                                "created_at",
                                                120,
                                                "content",
                                                str((JSONObject) body, "content"));
                                return saved;
                            }
                            JSONObject old = obj("id", 1, "created_at", 60, "content", "다른 키의 의견");
                            return saved == null
                                    ? obj("items", new JSONArray().put(old))
                                    : url.endsWith("?before=2")
                                            ? obj("items", new JSONArray().put(old))
                                            : obj(
                                                    "items",
                                                    new JSONArray().put(saved),
                                                    "next_before",
                                                    2);
                        }
                    };
            a.account = a.getSharedPreferences("board-test", 0);
            a.connected = true;
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat chat = a.primary;
            chat.open("");
            chat.prompt.setText("기존 초안");
            TextView speech = chat.view.findViewById(R.id.speech);
            assertEquals(View.GONE, speech.getVisibility());
            RenderTest.capture(a.findViewById(R.id.root), "board-chat");
            assertTrue(chat.view.findViewById(R.id.brand).performLongClick());
            await(() -> find(top(), "다른 키의 의견") != null);
            RenderTest.capture(top().findViewById(R.id.page), "board-list");
            top().findViewById(R.id.newItem).performClick();
            EditText field = top().findViewById(R.id.field);
            field.setText("  ");
            find(top(), "등록").performClick();
            assertNotNull(field.getError());
            assertNull(saved);
            field.setText("목록 검색");
            EditText content = (EditText) named(top(), "내용");
            content.setText("세부 내용");
            find(top(), "등록").performClick();
            await(() -> a.dialogs.size() == 1 && find(top(), "목록 검색") != null);
            ((View) find(top(), "더 보기").getParent().getParent()).performClick();
            await(() -> find(top(), "다른 키의 의견") != null);
            assertNull(find(top(), "세부 내용"));
            named(top(), "목록 검색 편집").performClick();
            assertEquals("세부 내용", ((EditText)named(top(),"내용")).getText().toString());
            ((EditText)named(top(),"제목")).setText("편집 후");
            find(top(),"저장").performClick();
            await(() -> a.dialogs.size() == 1 && find(top(),"편집 후") != null);
            named(top(),"편집 후 삭제").performClick();
            find(top(),"삭제").performClick();
            await(() -> saved == null && find(top(), "다른 키의 의견") != null);
            top().findViewById(R.id.back).performClick();
            await(() -> a.dialogs.isEmpty());
            assertEquals("기존 초안", chat.prompt.getText().toString());
        }
    }

    private void measurePanes(int width) {
        View root = a.findViewById(R.id.root);
        root.measure(
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(width), View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(460), View.MeasureSpec.EXACTLY));
        root.layout(0, 0, root.getMeasuredWidth(), root.getMeasuredHeight());
    }

    @Test
    @Config(qualifiers = "ko-rKR-w840dp-h600dp-land-mdpi")
    public void bothPanesOpenTheListWithoutSwitchingChats() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            a = controller.get();
            a.api =
                    new Fake() {
                        @Override
                        JSONObject request(String url, String method, Object body, String key)
                                throws Exception {
                            if (url.equals(Improvements.URL)) return obj("items", new JSONArray());
                            return super.request(url, method, body, key);
                        }
                    };
            assertFalse(a.findViewById(R.id.login).findViewById(R.id.speech).isShown());
            a.account = a.getSharedPreferences("board-split", 0);
            a.connected = true;
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            a.primary.open(first);
            await(() -> first.equals(a.primary.sid()));
            measurePanes(840);
            assertEquals(View.GONE, a.primary.view.findViewById(R.id.speech).getVisibility());
            a.split(second);
            await(() -> second.equals(a.secondary.sid()));
            measurePanes(840);
            for (Chat pane : new Chat[] {a.primary, a.secondary}) {
                assertTrue(pane.view.findViewById(R.id.brand).performLongClick());
                await(() -> !a.dialogs.isEmpty() && top().findViewById(R.id.newItem) != null);
                top().findViewById(R.id.back).performClick();
                await(() -> a.dialogs.isEmpty());
                assertEquals(first, a.primary.sid());
                assertEquals(second, a.secondary.sid());
            }
            a.theme.font = 22;
            a.theme.paint(a.panes);
            a.secondary.controls();
            for (int width : new int[] {600, 720, 840}) {
                measurePanes(width);
                assertEquals(View.GONE, a.primary.view.findViewById(R.id.speech).getVisibility());
                assertEquals(View.GONE, a.secondary.view.findViewById(R.id.speech).getVisibility());
                assertTrue(a.primary.view.findViewById(R.id.brand).getWidth() > 0);
                assertTrue(a.secondary.view.findViewById(R.id.brand).getWidth() > 0);
            }
            a.closePane(a.primary);
            measurePanes(840);
            assertEquals(View.GONE, a.primary.view.findViewById(R.id.speech).getVisibility());
            assertTrue(a.primary.view.findViewById(R.id.brand).getWidth() > 0);
        }
    }
}
