package kr.marui.chat;

import static kr.marui.chat.ConversationTest.await;
import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class ScheduleCardsTest {
    static final String SID = ConversationTest.first;
    static final String PATH = Gateway.S + "/" + SID + "/schedules";
    static JSONObject sample(String id) {
        return obj("session_id", SID, "schedule_id", id, "title", "인사",
                "content", "안녕하세요, 영준님!", "notify", true, "status", "active",
                "at", "2026-12-23T00:27:12+09:00", "next_run_at", "2026-12-22T15:27:12Z",
                "kind", "message", "repeat", "once", "repeat_label", "한 번");
    }

    static class Server extends ConversationTest.Fake {
        JSONObject item = sample("one");
        volatile int runs;
        volatile String marker;

        @Override JSONObject request(String url, String method, Object body, String key) throws Exception {
            if (url.equals(A + "/overview"))
                return obj("settings", obj("notify_requested", true),
                        "sessions", new JSONArray().put(obj("session_id", SID, "instant", true)));
            if (url.equals(PATH)) return obj("data", item == null ? new JSONArray() :
                    new JSONArray().put(new JSONObject(item.toString())));
            if (url.equals(PATH + "/one") && method.equals("PUT"))
                return item.put("title", ((JSONObject) body).getString("title"));
            if (url.startsWith(PATH + "/one/") && method.equals("POST")) {
                switch (url.substring(url.lastIndexOf('/') + 1)) {
                    case "pause" -> item.put("status", "paused");
                    case "resume" -> item.put("status", "active");
                    case "delete" -> item = null;
                    case "run" -> { marker = key; runs++; }
                    default -> throw new AssertionError(url);
                }
                return obj("ok", true);
            }
            return super.request(url, method, body, key);
        }
    }

    private JSONObject setup(MainActivity a) {
        a.api = new Server();
        a.account = a.getSharedPreferences("demo", 0);
        a.connected = true;
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        a.primary.current = obj("session_id", SID, "backend", "codex", "instant", true);
        a.theme.prefs.edit().putString("marui-chat-theme", "soft-lavender")
                .putString("marui-font-family", "Pretendard").putInt("marui-chat-card-width", 100).apply();
        a.applyTheme();
        JSONObject turn = obj("turn_id", "t", "status", "completed", "schedule", sample("one"),
                "completed_at", "2026-12-22T15:27:12Z", "message",
                obj("content", "예약을 등록했습니다. 실행 결과는 Instant의 예약 실행 카드에서 확인하세요.\n\n"
                        + "• 인사 · 결과 알림 받기 · 한 번 · 2026-12-23 00:27:12 (한국 시간)"));
        a.primary.update(turn);
        a.primary.controls();
        return turn;
    }

    private View named(View view, String label) {
        if (label.contentEquals(String.valueOf(view.getContentDescription()))) return view;
        if (view instanceof ViewGroup group)
            for (int i = 0; i < group.getChildCount(); i++) {
                View result = named(group.getChildAt(i), label);
                if (result != null) return result;
            }
        return null;
    }

    @Test public void renderBatchAndRecycle() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            View root = a.findViewById(R.id.root);
            RenderTest.capture(root, "schedule-light");
            LinearLayout cards = root.findViewById(R.id.scheduleCards);
            assertEquals(1, cards.getChildCount());
            LinearLayout card = (LinearLayout) cards.getChildAt(0);
            assertTrue(((TextView) card.getChildAt(2)).getText().toString()
                    .contains("2026. 12. 23. 오전 12:27 (한국 시간)\n결과 · 예약 실행 내역 · 예약 결과 알림 받기"));
            for (String label : new String[]{"수정", "일시정지", "지금 실행", "삭제"}) {
                View button = named(card, label);
                assertEquals(48, button.getWidth());
                assertEquals(48, button.getHeight());
                assertTrue(button.isFocusable());
                assertNull(button.getBackground());
            }
            a.theme.prefs.edit().putString("marui-chat-theme", "midnight-slate").apply();
            a.applyTheme();
            RenderTest.capture(root, "schedule-dark");
            JSONObject paused = sample("two").put("notify", false).put("status", "paused")
                    .put("title", "회의 자료 확인 및 회의록을 공유할 사람 목록 정리").put("kind", "ai");
            turn.put("schedules", new JSONArray().put(sample("one")).put(paused));
            a.primary.update(turn);
            RenderTest.capture(root, "schedule-batch");
            cards = root.findViewById(R.id.scheduleCards);
            assertEquals(2, cards.getChildCount());
            assertNotNull(named(cards.getChildAt(1), "재개"));
            Transcript adapter = a.primary.transcript;
            Transcript.Cell holder = adapter.onCreateViewHolder(a.primary.list, 0);
            a.theme.percent = 40;
            a.theme.cardFont = 22;
            adapter.onBindViewHolder(holder, 0);
            View row = holder.itemView;
            row.measure(View.MeasureSpec.makeMeasureSpec(280, View.MeasureSpec.EXACTLY), 0);
            row.layout(0, 0, 280, row.getMeasuredHeight());
            LinearLayout narrow = row.findViewById(R.id.scheduleCards);
            View delete = named(narrow, "삭제");
            android.graphics.Rect rect = new android.graphics.Rect();
            delete.getDrawingRect(rect);
            narrow.offsetDescendantRectToMyCoords(delete, rect);
            assertTrue(rect.toString(), rect.right <= narrow.getWidth());
            assertNull(row.findViewById(R.id.contentBox).getBackground());
            turn.remove("schedule");
            turn.remove("schedules");
            adapter.onBindViewHolder(holder, 0);
            assertEquals(0, narrow.getChildCount());
            assertNotNull(row.findViewById(R.id.contentBox).getBackground());
            assertEquals(16, row.findViewById(R.id.contentBox).getPaddingStart());
        }
    }

    private void decide(MainActivity a, boolean confirm) {
        LinearLayout bar = a.dialogs.get(a.dialogs.size() - 1).findViewById(R.id.decisions);
        bar.getChildAt(confirm ? bar.getChildCount() - 1 : 0).performClick();
    }

    @Test public void batchRefreshKeepsOnlyLinkedSchedules() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            turn.put("schedules", new JSONArray().put(sample("two")).put(sample("one")));
            ScheduleCards.refresh(a, SID);
            await(() -> !turn.has("schedules"));
            assertEquals("one", str(child(turn, "schedule"), "schedule_id"));
            assertEquals(1, ScheduleCards.items(turn).size());
            ScheduleCards.refresh(a, SID);
            a.primary.transcript.clear();
            a.primary.update(obj("turn_id", "other", "schedule", sample("new")));
            org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            assertEquals("new", str(child(a.primary.transcript.items.get(0), "schedule"), "schedule_id"));
        }
    }

    @Test public void actionsRefreshWithoutReplaying() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            Server server = (Server) a.api;
            View root = a.findViewById(R.id.root);
            RenderTest.capture(root, "schedule-actions");
            named(root.findViewById(R.id.scheduleCards), "수정").performClick();
            View editor = a.dialogs.get(0).findViewById(R.id.body);
            await(() -> named(editor, "예약 이름") != null);
            ((EditText) named(editor, "예약 이름")).setText("새 인사");
            decide(a, true);
            await(() -> "새 인사".equals(str(child(turn, "schedule"), "title")));
            for (String label : new String[]{"일시정지", "재개", "지금 실행", "삭제"}) {
                RenderTest.capture(root, "schedule-" + label);
                View action = named(root.findViewById(R.id.scheduleCards), label);
                assertNotNull(label, action);
                if (label.equals("지금 실행")) {
                    action.performClick();
                    decide(a, false);
                    await(a.dialogs::isEmpty);
                    assertEquals(0, server.runs);
                }
                action.performClick();
                decide(a, true);
                await(() -> a.dialogs.isEmpty() && switch (label) {
                    case "일시정지" -> str(child(turn, "schedule"), "status").equals("paused");
                    case "재개" -> str(child(turn, "schedule"), "status").equals("active");
                    case "지금 실행" -> server.runs == 1;
                    default -> !turn.has("schedule");
                });
            }
            assertNotNull(server.marker);
            assertEquals(1, server.runs);
        }
    }
}
