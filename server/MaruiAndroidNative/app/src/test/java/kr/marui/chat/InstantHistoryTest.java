package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.view.View;
import android.widget.Button;
import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

import java.io.IOException;
import java.util.*;
import java.util.concurrent.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class InstantHistoryTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    Chat chat;
    View root;
    Button retry;
    final List<Long> cursors = new CopyOnWriteArrayList<>();
    final CountDownLatch release = new CountDownLatch(1);
    volatile boolean failOnce, shortPage;

    @Before
    public void setUp() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        chat = a.primary;
        a.account = a.getSharedPreferences("demo", 0);
        a.connected = true;
        a.api = new Fake() {
            @Override
            JSONObject request(String url, String method, Object body, String key) throws Exception {
                if (url.contains(first + "/history?")) {
                    assertEquals("GET", method);
                    assertTrue(url.contains("&limit=30&before="));
                    long cursor = Long.parseLong(url.substring(url.indexOf("&before=") + 8));
                    cursors.add(cursor);
                    if (cursor == 31) {
                        assertTrue(release.await(10, TimeUnit.SECONDS));
                        if (failOnce) {
                            failOnce = false;
                            throw new IOException("offline");
                        }
                    }
                    int end = (int) Math.min(61, cursor);
                    JSONArray turns = new JSONArray();
                    int from = shortPage && cursor > 31 ? end - 1 : end - 30;
                    for (int i = from; i < end; i++)
                        turns.put(obj("turn_id", "turn_" + i, "status", "completed",
                                "input", obj("content", "질문 " + i),
                                "message", obj("content", "대화 " + i + "의 답변")));
                    return obj("data", turns, "before", end > 31 ? 31 : null);
                }
                return super.request(url, method, body, key);
            }
        };
        a.instant = obj("session_id", first, "instant", true);
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        root = a.findViewById(R.id.root);
        retry = chat.view.findViewById(R.id.olderRetry);
    }

    @After
    public void tearDown() {
        release.countDown();
        controller.close();
    }

    void layout() {
        root.measure(View.MeasureSpec.makeMeasureSpec(390, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(844, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 390, 844);
        root.getViewTreeObserver().dispatchOnPreDraw();
    }

    void reachTop() throws Exception {
        chat.open(first);
        await(() -> chat.transcript.getItemCount() == 30);
        layout();
        assertFalse(retry.isShown());
        assertTrue(chat.history.atEnd());
        assertEquals(1, cursors.size());
        chat.list.scrollBy(0, -100000);
        await(() -> cursors.size() == 2);
        chat.list.scrollBy(0, 70);
        chat.list.scrollBy(0, -70);
        assertEquals(2,cursors.size());
    }

    @Test
    public void prependPreservesVisibleTurnAndStopsAtOldest() throws Exception {
        reachTop();
        chat.list.scrollBy(0, 90);
        int top = chat.history.findViewByPosition(0).getTop();
        release.countDown();
        await(() -> chat.transcript.getItemCount() == 60);
        layout();
        assertEquals(top, chat.history.findViewByPosition(30).getTop());
        for (int i=0;i<60;i++)
            assertEquals("turn_" + (i+1),str(chat.transcript.items.get(i),"turn_id"));
        assertFalse(retry.isShown());
        chat.list.scrollBy(0, -100000);
        assertEquals(Arrays.asList(9007199254740991L,31L),cursors);
        RenderTest.capture(root,"instant-oldest");
    }

    @Test
    public void failureRequiresExplicitRetryWithSameCursor() throws Exception {
        failOnce = true;
        reachTop();
        release.countDown();
        await(retry::isShown);
        RenderTest.capture(root, "instant-retry");
        assertEquals(30, chat.transcript.getItemCount());
        chat.list.scrollBy(0, 120);
        chat.list.scrollBy(0,-120);
        assertEquals(2,cursors.size());
        retry.performClick();
        retry.performClick();
        await(() -> chat.transcript.getItemCount()==60);
        layout();
        assertFalse(retry.isShown());
        assertEquals(Arrays.asList(9007199254740991L,31L,31L),cursors);
    }

    @Test
    public void fillsShortPageThatCannotScroll() throws Exception {
        shortPage = true;
        release.countDown();
        chat.open(first);
        await(chat::isInstant);
        layout();
        await(() -> chat.transcript.getItemCount() == 31);
        layout();
        assertTrue(chat.history.atEnd());
        assertEquals(Arrays.asList(9007199254740991L, 31L), cursors);
        assertFalse(retry.isShown());
    }

    @Test
    public void leavingInstantDiscardsLateResponse() throws Exception {
        reachTop();
        chat.open(second);
        await(() -> second.equals(chat.sid()));
        release.countDown();
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(200, TimeUnit.MILLISECONDS);
        layout();
        assertEquals(0,chat.transcript.getItemCount());
        assertFalse(retry.isShown());
    }
}
