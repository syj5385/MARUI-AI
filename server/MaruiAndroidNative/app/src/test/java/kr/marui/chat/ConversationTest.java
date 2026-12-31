package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

import java.util.*;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w840dp-h600dp-land")
public class ConversationTest {
    static final String first = "sess_11111111111111111111111111111111",
            second = "sess_22222222222222222222222222222222";

    static class Fake extends Gateway {
        final List<String> calls = new CopyOnWriteArrayList<>();
        volatile boolean fail;
        volatile JSONObject clarificationReply;
        JSONObject model =
                obj(
                        "backend",
                        "codex",
                        "id",
                        "demo",
                        "name",
                        "모델 A",
                        "image_input",
                        true,
                        "reasoning_efforts",
                        new JSONArray().put("medium"));

        @Override
        JSONObject request(String url, String method, Object body, String key) throws Exception {
            calls.add(method + " " + url);
            if (url.contains("/history?")) return obj("data", new JSONArray(), "next_offset", null);
            if (url.contains("/messages?") || url.endsWith("/tool-jobs")) return obj();
            if (url.startsWith(S + "?")) return obj("data", new JSONArray());
            if (url.endsWith("/chat")) {
                if (body instanceof JSONObject data) clarificationReply = data;
                if (fail) throw new java.io.IOException("모의 전송 실패");
                return obj("turn_id", "turn_demo", "status", "queued");
            }
            if (url.endsWith("/turns/turn_demo"))
                return obj(
                        "turn_id",
                        "turn_demo",
                        "status",
                        "completed",
                        "message",
                        obj("content", "답변"));
            if (url.equals(S) || url.equals(S + "/" + first) || url.equals(S + "/" + second))
                return obj(
                        "session_id",
                        url.endsWith(first) ? first : second,
                        "status",
                        "active",
                        "backend",
                        "codex",
                        "model",
                        "demo");
            throw new java.io.IOException("unexpected " + url);
        }

        @Override
        void events(String path, long cursor, EventStream.Sink sink) throws Exception {
            sink.event(1, "turn.started", "{}");
            sink.event(2, "message.delta", "{\"delta\":\"답\"}");
            sink.event(3, "turn.completed", "{}");
        }
    }

    static void await(BooleanSupplier condition) throws Exception {
        for (int i = 0; i < 200; i++) {
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            if (condition.getAsBoolean()) return;
            Thread.sleep(10);
        }
        fail("화면 상태 변경 시간 초과");
    }

    @Test public void openingHistoryFetchesOnlyOnePageAndPrependingKeepsPosition() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            List<String> pages=new CopyOnWriteArrayList<>();
            Fake fake=new Fake() {
                @Override JSONObject request(String url,String method,Object body,String key) throws Exception {
                    if (!url.contains("/history?")) return super.request(url,method,body,key);
                    pages.add(url);
                    boolean previous=url.contains("cursor=older");
                    JSONArray data=new JSONArray();
                    int start=previous?1:31;
                    for (int i=start;i<start+30;i++) data.put(obj("turn_id","turn"+i,"status","completed",
                            "input",obj("content","question "+i),"message",obj("content","answer "+i)));
                    return obj("data",data,"next_cursor",previous?JSONObject.NULL:"older");
                }
            };
            a.account=a.getSharedPreferences("page-test",0);
            a.api=fake;
            a.connected=true;
            a.models.add(fake.model);
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat c=a.primary;
            c.open(second);
            await(()->c.transcript.items.size()==30);
            assertEquals(1,pages.size());
            assertTrue(pages.get(0).endsWith("limit=30&recent=turns"));
            c.history.keepPosition(0,-8);
            checkPaneWidth(a,a.theme.dp(640));
            int before=c.history.findViewByPosition(0).getTop();
            c.loadEarlier();
            c.loadEarlier();
            await(()->c.transcript.items.size()==60);
            checkPaneWidth(a,a.theme.dp(640));
            assertEquals(before,c.history.findViewByPosition(30).getTop());
            assertEquals(30,c.transcript.find("turn31"));
            assertEquals(0,c.transcript.find("turn1"));
            c.loadEarlier();
            assertEquals(2,pages.size());
            assertTrue(pages.get(1).endsWith("cursor=older"));
        }
    }

    private static void checkPaneWidth(MainActivity a, int width) {
        int height = a.theme.dp(720);
        a.panes.measure(
                View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
        a.panes.layout(0, 0, width, height);
        int paneWidth = width / a.panes.getChildCount();
        for (int i = 0; i < a.panes.getChildCount(); i++) {
            View pane = a.panes.getChildAt(i);
            assertEquals(paneWidth, pane.getWidth());
            assertEquals(paneWidth, pane.findViewById(R.id.history).getWidth());
            assertEquals(paneWidth, pane.findViewById(R.id.composer).getWidth());
            View composer = pane.findViewById(R.id.composer);
            for (int id : new int[] {R.id.attach, R.id.plan, R.id.model})
                org.junit.Assert.assertNull(composer.findViewById(id).getBackground());
            org.junit.Assert.assertNotNull(composer.findViewById(R.id.send).getBackground());
            assertEquals(
                    paneWidth - composer.getPaddingLeft() - composer.getPaddingRight(),
                    pane.findViewById(R.id.box).getWidth());
        }
    }

    @Test
    public void memoryReviewInChat() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Fake f = new Fake() {
                @Override JSONObject request(String path, String method, Object body, String key) throws Exception {
                    if (path.endsWith("/tool-jobs/mem/answer")) {
                        clarificationReply = (JSONObject)body;
                        return obj("accepted",true);
                    }
                    return super.request(path,method,body,key);
                }
            };
            a.api = f;
            a.account = a.getSharedPreferences("demo",0);
            a.connected = true;
            a.models.add(f.model);
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat c = a.primary;
            c.open(second);
            await(() -> second.equals(c.sid()) && c.send.isEnabled());
            c.transcript.upsert(obj("turn_id","saved","status","completed","message",obj("content","회의록")), true);
            JSONObject q = obj("kind","memory_consent","id","check","question","기억문서 수정 승인",
                    "choices",new JSONArray().put("이번만 허용").put("항상 승인").put("취소"));
            c.transcript.jobs(List.of(obj("job_id","mem","turn_id","saved","status","running","question",q)));
            await(() -> CardTest.find(c.list, "항상 승인") != null);
            assertNotNull(CardTest.find(c.list,"취소"));
            CardTest.find(c.list,"이번만 허용").performClick();
            await(() -> f.clarificationReply != null);
            assertEquals("이번만 허용", str(f.clarificationReply,"choice"));
        }
    }

    @Test
    public void clarificationInChat() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Fake f = new Fake();
            a.api = f;
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.models.add(f.model);
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat c = a.primary;
            c.open(second);
            await(() -> second.equals(c.sid()) && c.send.isEnabled());
            c.prompt.setText("초안 유지");
            JSONObject q = obj("question", "저장할까요?", "options", new JSONArray().put("승인").put("거절"));
            JSONObject t = obj("turn_id", "source", "status", "completed", "message",
                    obj("content", "저장할까요?\n\n- 승인\n- 거절", "clarification", q));
            c.transcript.upsert(t, true);
            await(() -> CardTest.find(c.list, "답변 보내기") != null);
            ViewGroup host = c.list.findViewById(R.id.clarification);
            ViewGroup form = (ViewGroup) host.getChildAt(0);
            RadioGroup group = (RadioGroup) form.getChildAt(0);
            EditText note = (EditText) form.getChildAt(2);
            Button send = CardTest.find(host, "답변 보내기");
            assertFalse(send.isEnabled());
            assertEquals(View.NO_ID, group.getCheckedRadioButtonId());
            note.setText("의견만");
            assertTrue(send.isEnabled());
            note.setText("  ");
            assertFalse(send.isEnabled());
            group.getChildAt(0).performClick();
            assertTrue(send.isEnabled());
            note.setText(" 확인했어요 ");
            c.transcript.upsert(t, true);
            await(() -> send.isAttachedToWindow());
            assertNull(f.clarificationReply);
            f.fail = true;
            send.performClick();
            assertFalse(send.isEnabled());
            await(() -> f.clarificationReply != null && send.isEnabled());
            assertEquals(" 확인했어요 ", note.getText().toString());
            f.fail = false;
            send.performClick();
            send.performClick();
            await(() -> c.transcript.items.size() == 2 && c.active() == null);
            assertEquals(2, Collections.frequency(f.calls, "POST " + Gateway.S + "/" + second + "/chat"));
            assertEquals("source", str(f.clarificationReply, "reply_to_clarification"));
            assertEquals("승인\n\n추가 의견: 확인했어요", str(f.clarificationReply, "message"));
            assertEquals("초안 유지", c.prompt.getText().toString());
            await(() -> CardTest.find(c.list, "답변 보내기") == null);
        }
    }

    @Test
    public void firstSendAndSplit() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Fake f = new Fake();
            a.api = f;
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.models.add(f.model);
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat c = a.primary;
            c.open(first);
            await(() -> first.equals(c.sid()));
            c.prompt.setText("첫 대화 초안");
            c.view.findViewById(R.id.brand).performClick();
            assertEquals(first, c.sid());
            c.open("");
            assertEquals("", c.sid());
            c.prompt.setText("첫 질문");
            f.fail = true;
            c.send.performClick();
            await(() -> second.equals(c.sid()) && c.send.isEnabled());
            assertEquals("첫 질문", c.prompt.getText().toString());
            f.fail = false;
            c.send.performClick();
            await(() -> c.active() == null && c.transcript.getItemCount() == 1);
            assertEquals("답변", str(child(c.transcript.items.get(0), "message"), "content"));
            assertEquals(1, Collections.frequency(f.calls, "POST " + Gateway.S));
            c.expand();
            c.prompt.setText("일반 초안");
            checkPaneWidth(a, a.theme.dp(1920));
            a.split(first);
            await(() -> a.secondary != null && first.equals(a.secondary.sid()));
            checkPaneWidth(a, a.theme.dp(1920));
            assertEquals("첫 대화 초안", a.secondary.prompt.getText().toString());
            a.findViewById(R.id.swap).performClick();
            a.onBackPressed();
            assertNull(a.secondary);
            checkPaneWidth(a, a.theme.dp(1280));
            assertEquals("일반 초안", c.prompt.getText().toString());
            assertFalse(
                    f.calls.stream()
                            .anyMatch(r -> r.startsWith("DELETE") || r.endsWith("/cancel")));
        }
    }
}
