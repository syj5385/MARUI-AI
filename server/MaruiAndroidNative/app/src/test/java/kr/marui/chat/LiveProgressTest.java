package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.SettingsParityTest.text;

import static org.junit.Assert.*;

import android.os.Looper;
import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

import java.io.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class LiveProgressTest {
    @Test public void glowOnlyWhilePreparingCard() {
        try (var activity = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity screen = activity.get();
            WorkProgress view = (WorkProgress) LayoutInflater.from(screen)
                    .inflate(R.layout.view_work_progress, null);
            TextView lines = view.findViewById(R.id.workLines);
            JSONObject turn = obj("status", "running", "_stage", "preview", "progressText", "카드 생성 중…");
            view.bind(screen.theme, turn);
            assertTrue(lines.getBackground() instanceof CardGlow);
            var bitmap = android.graphics.Bitmap.createBitmap(320, 124, android.graphics.Bitmap.Config.ARGB_8888);
            lines.getBackground().setBounds(0, 0, 320, 124);
            lines.getBackground().draw(new android.graphics.Canvas(bitmap));
            assertNotEquals(bitmap.getPixel(80, 60), bitmap.getPixel(250, 60));
            set(turn, "cancel_requested", true);
            view.bind(screen.theme, turn);
            assertNull(lines.getBackground());
            assertEquals("중지 중…", lines.getText().toString());
            view.bind(screen.theme, obj("status", "completed"));
            assertEquals(0, lines.getMinHeight());
        }
    }

    @Test
    public void unnumberedSnapshotsDoNotMoveCursor() throws Exception {
        String frames =
                "id: 5\n"
                        + "event: message.delta\n"
                        + "data: repeated\n\n"
                        + "event: mobile.call\ndata: {}\n\n"
                        + "event: work.jobs\n"
                        + "data: {\"jobs\":[]}\n\n"
                        + "event: work.history\ndata: {}\n\n"
                        + "event: work.reports\n"
                        + "data: []\n\n"
                        + "id: 6\n"
                        + "event: message.delta\n"
                        + "data: next\n\n";
        List<String> seen = new ArrayList<>();
        assertEquals(
                6,
                EventStream.read(
                        new BufferedReader(new StringReader(frames)),
                        5,
                        (id, type, raw) -> seen.add(id + "-" + type)));
        assertEquals(Arrays.asList("0-mobile.call", "0-work.jobs", "0-work.history", "0-work.reports", "6-message.delta"), seen);
    }

    @Test
    public void liveReportDoesNotOverwriteAnswerOrStayAfterCompletion() throws Exception {
        JSONObject firstStep = obj("label", "가계부 조회 · ledger_lookup", "status", "호출 완료");
        JSONObject history = obj("revision", 3, "items", new JSONArray().put(firstStep)
                .put(obj("label", "진행 보고 · 거래 내역 확인 중")));
        String prefix = "연결된 가계부에서 집 매수 비용 자료를 찾아보겠습니다.\n\n";
        String result =
                "**집 매수 비용 현황**\n\n"
                        + "| 항목 | 금액 |\n"
                        + "| --- | ---: |\n"
                        + "| 지급 완료 | 400,000원 |\n"
                        + "| 남은 잔금 | 720,000원 |";
        CountDownLatch reveal = new CountDownLatch(1), finish = new CountDownLatch(1);
        Instant start = Instant.ofEpochMilli(System.currentTimeMillis() - 15000);
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("fixture", 0);
            a.api =
                    new Fake() {
                        @Override
                        void events(String path, long cursor, EventStream.Sink sink)
                                throws Exception {
                            sink.event(1, "turn.started", "{}");
                            sink.event(
                                    2,
                                    "message.delta",
                                    obj("delta", prefix.substring(0, 6)).toString());
                            sink.event(
                                    3,
                                    "message.delta",
                                    obj("delta", prefix.substring(6)).toString());
                            sink.event(
                                    4,
                                    "turn.progress",
                                    obj("stage", "tool", "source", "job").toString());
                            sink.event(
                                    5,
                                    "turn.report",
                                    obj(
                                                    "report",
                                                    obj(
                                                            "current",
                                                            "거래 내역 확인 중",
                                                            "next",
                                                            "잔금과 대조합니다.",
                                                            "completed",
                                                            2,
                                                            "total",
                                                            5))
                                            .toString());
                            sink.event(
                                    0,
                                    "work.jobs",
                                    obj(
                                                    "jobs",
                                                    new JSONArray()
                                                            .put(
                                                                    obj(
                                                                            "job_id",
                                                                            "one",
                                                                            "name",
                                                                            "가계부 조회",
                                                                            "status",
                                                                            "running",
                                                                            "progress",
                                                                            obj(
                                                                                    "current",
                                                                                    "자료 조회 중")))
                                                            .put(
                                                                    obj(
                                                                            "job_id", "two", "name",
                                                                            "계약서 확인", "status",
                                                                            "queued")))
                                            .toString());
                            sink.event(0, "work.history", obj("revision", 2,
                                    "items", new JSONArray().put(firstStep)).toString());
                            reveal.await(10, TimeUnit.SECONDS);
                            sink.event(0, "work.jobs", "{\"jobs\":[]}");
                            sink.event(0, "work.history", history.toString());
                            sink.event(0, "work.history", obj("revision", 1, "items", new JSONArray()).toString());
                            sink.event(6, "turn.progress", obj("stage", "preview").toString());
                            finish.await(10, TimeUnit.SECONDS);
                            sink.event(7, "turn.completed", "{}");
                        }

                        @Override
                        JSONObject request(String url, String method, Object body, String key)
                                throws Exception {
                            if (url.endsWith("/turns/t"))
                                return obj(
                                        "turn_id",
                                        "t",
                                        "status",
                                        "completed",
                                        "work_history", history,
                                        "message",
                                        obj("content", prefix + result, "progress", prefix),
                                        "created_at",
                                        start.toString(),
                                        "completed_at",
                                        start.plusSeconds(57).toString());
                            return super.request(url, method, body, key);
                        }
                    };
            a.connected = true;
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            Chat c = a.primary;
            c.current = obj("session_id", first, "backend", "codex");
            c.update(
                    obj(
                            "turn_id",
                            "t",
                            "status",
                            "running",
                            "created_at",
                            start.toString(),
                            "input",
                            obj("content", "집 매수 비용 현황")));
            c.watch("t");
            Transcript tr = c.transcript;
            await(() -> arr(tr.items.get(0), "_workJobs").length() == 2);
            Shadows.shadowOf(Looper.getMainLooper()).idleFor(120, TimeUnit.MILLISECONDS);
            View root = a.findViewById(R.id.root);
            RenderTest.capture(root, "live-work");
            assertTrue(text(root.findViewById(R.id.workLines)).contains("거래 내역 확인 중 (2/5)"));
            assertTrue(text(root.findViewById(R.id.workJobs)).contains("자료 조회 중"));
            assertTrue(text(root.findViewById(R.id.workText)).contains("찾아보겠습니다."));
            assertEquals(View.GONE, root.findViewById(R.id.contentBox).getVisibility());
            assertEquals(View.GONE, root.findViewById(R.id.footer).getVisibility());
            Button toggle = root.findViewById(R.id.historyToggle);
            assertTrue(toggle.getText().toString().contains("작업 내역 1건"));
            assertEquals(View.GONE, root.findViewById(R.id.historyItems).getVisibility());
            toggle.performClick();
            assertTrue(text(root.findViewById(R.id.historyItems)).contains("ledger_lookup"));
            reveal.countDown();
            await(() -> "preview".equals(str(tr.items.get(0), "_stage")));
            RenderTest.capture(root, "live-preview");
            assertTrue(text(root.findViewById(R.id.workLines)).contains("카드 생성 중"));
            assertTrue(root.findViewById(R.id.workLines).getBackground() instanceof CardGlow);
            assertEquals("", text(root.findViewById(R.id.workJobs)));
            assertEquals(View.GONE, root.findViewById(R.id.workText).getVisibility());
            assertTrue(text(root.findViewById(R.id.historyItems)).contains("진행 보고"));
            finish.countDown();
            await(() -> c.active() == null);
            RenderTest.capture(root, "live-result");
            assertEquals(View.VISIBLE, root.findViewById(R.id.historyItems).getVisibility());
            assertTrue(text(root.findViewById(R.id.historyToggle)).contains("작업 내역 2건"));
            root.findViewById(R.id.historyToggle).performClick();
            RenderTest.capture(root, "history-closed");
            assertEquals(View.GONE, root.findViewById(R.id.historyItems).getVisibility());
            assertTrue(text(root.findViewById(R.id.workLines)).contains("완료 (57초)"));
            assertTrue(text(root.findViewById(R.id.workText)).contains("찾아보겠습니다."));
            assertFalse(text(root.findViewById(R.id.contentBox)).contains("찾아보겠습니다."));
            assertTrue(text(root.findViewById(R.id.contentBox)).contains("지급 완료"));
            assertEquals(View.VISIBLE, root.findViewById(R.id.footer).getVisibility());
            assertEquals(View.GONE, root.findViewById(R.id.workHeader).getVisibility());
        } finally {
            reveal.countDown();
            finish.countDown();
        }
    }

    @Test
    public void historyIsPerTurnAndStartsClosedAfterReload() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Transcript tr = a.primary.transcript;
            JSONObject history = obj("revision", 1, "items", new JSONArray()
                    .put(obj("label", "일정 조회 · calendar_list", "status", "호출 완료")));
            JSONObject firstTurn = obj("turn_id", "first", "status", "completed",
                    "work_history", history, "message", obj("content", "조회했습니다."));
            tr.upsert(firstTurn, false);
            tr.upsert(obj("turn_id", "second", "status", "completed",
                    "message", obj("content", "네.")), false);
            Transcript.Cell cell = tr.onCreateViewHolder(a.primary.list, 0);
            tr.onBindViewHolder(cell, 0);
            View button = cell.itemView.findViewById(R.id.historyToggle);
            View list = cell.itemView.findViewById(R.id.historyItems);
            assertEquals(View.GONE, list.getVisibility());
            button.performClick();
            assertEquals(View.VISIBLE, list.getVisibility());
            tr.onBindViewHolder(cell, 1);
            assertEquals(View.GONE, button.getVisibility());
            assertEquals(View.GONE, list.getVisibility());
            tr.onBindViewHolder(cell, 0);
            assertEquals(View.VISIBLE, list.getVisibility());
            tr.clear();
            tr.upsert(firstTurn, false);
            tr.onBindViewHolder(cell, 0);
            assertEquals(View.GONE, list.getVisibility());
        }
    }

    @Test
    public void removeStaleJobsAndClosedControls() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Transcript tr = a.primary.transcript;
            tr.upsert(obj("turn_id", "t", "status", "running"), false);
            Transcript.Cell holder = tr.onCreateViewHolder(a.primary.list, 0);
            JSONObject job =
                    obj("turn_id", "t", "job_id", "job", "name", "문서 조회", "status", "running");
            tr.jobs(Collections.singletonList(job));
            tr.onBindViewHolder(holder, 0);
            assertTrue(text(holder.itemView).contains("실행 취소"));
            tr.jobs(Collections.emptyList());
            tr.onBindViewHolder(holder, 0);
            assertFalse(text(holder.itemView).contains("실행 취소"));
            job.put("finished", "2026-12-22T06:50:00Z")
                    .put("background", true)
                    .put("status", "completed");
            tr.jobs(Collections.singletonList(job));
            tr.onBindViewHolder(holder, 0);
            assertFalse(text(holder.itemView).contains("실행 취소"));
            assertTrue(text(holder.itemView).contains("문서 조회 · 완료"));
        }
    }

    @Test
    public void precedenceAndSafeCounts() {
        JSONObject r = obj("current", "검토 중", "completed", 6, "total", 3, "updated_at", 1);
        JSONObject turn =
                obj(
                        "status",
                        "running",
                        "reports",
                        new JSONArray().put(r),
                        "progressText",
                        "답변 작성 중");
        assertEquals("최근 보고 · 검토 중\n답변 작성 중", WorkProgress.details(turn));
        set(turn, "approvals", new JSONArray().put(obj()));
        assertEquals("권한 승인 대기 중…", WorkProgress.details(turn));
        assertEquals(
                "원문",
                Transcript.finalText(
                        obj(
                                "status",
                                "completed",
                                "message",
                                obj("content", "원문", "progress", "불일치"))));
    }

    @Test
    public void cachedInputsAreCountedOnce() {
        JSONObject part = obj("input_tokens",1000,"output_tokens",55,"cached_input_tokens",900,
                "model_calls",1,"reasoning_output_tokens",5);
        JSONObject turn = obj("status","completed","token_totals",part,
                "token_details",obj("total",part,"main",part,"models",new JSONArray().put("Luna")));
        assertEquals("✓ 작업 · 완료 [↓ 55 / ↑ 100 / C 900]", WorkProgress.summary(turn));
        assertTrue(WorkProgress.breakdownText(turn).contains("90.0%"));
        assertTrue(WorkProgress.breakdownText(turn).contains("1,055"));
        try (var activity=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity screen=activity.get();
            WorkProgress view=(WorkProgress) LayoutInflater.from(screen).inflate(R.layout.view_work_progress,null);
            view.bind(screen.theme,turn);
            TextView line=view.findViewById(R.id.workLines);
            assertTrue(line.performClick());
            assertTrue(line.getText().toString().contains("90.0%"));
            assertTrue(line.performClick());
            assertFalse(line.getText().toString().contains("90.0%"));
        }
        part.remove("cached_input_tokens");
        assertTrue(WorkProgress.summary(turn).contains("C 미집계"));
    }

    @Test
    public void completionSummaryShowsTokenTotalsIncludingShortReplies() {
        Instant start = Instant.parse("2026-12-23T10:00:00Z");
        JSONObject shortWithTotals =
                obj(
                        "status",
                        "completed",
                        "created_at",
                        start.toString(),
                        "completed_at",
                        start.plusSeconds(3).toString(),
                        "token_totals",
                        obj("input_tokens", 5678, "output_tokens", 1234));
        assertEquals("✓ 작업 · 완료 (3초) [↓ 1,234 / ↑ 전체 5,678 / C 미집계]", WorkProgress.summary(shortWithTotals));

        JSONObject subSecondWithUsageFallback =
                obj(
                        "status",
                        "completed",
                        "created_at",
                        start.toString(),
                        "completed_at",
                        start.toString(),
                        "usage",
                        obj(
                                "input_tokens",
                                1000,
                                "output_tokens",
                                200,
                                "auxiliary",
                                obj("input_tokens", 500, "output_tokens", 50)));
        assertEquals("✓ 작업 · 완료 [↓ 250 / ↑ 전체 1,500 / C 미집계]", WorkProgress.summary(subSecondWithUsageFallback));

        JSONObject shortContextOnly =
                obj(
                        "status",
                        "completed",
                        "created_at",
                        start.toString(),
                        "completed_at",
                        start.plusSeconds(2).toString(),
                        "usage",
                        obj("context_used_tokens", 4000, "context_window_tokens", 100000));
        assertEquals("", WorkProgress.summary(shortContextOnly));

        JSONObject forwarded =
                obj(
                        "status",
                        "completed",
                        "created_at",
                        start.toString(),
                        "service_forward",
                        obj(
                                "status",
                                "completed",
                                "display_name",
                                "터미널",
                                "completed_at",
                                start.plusSeconds(15).toString(),
                                "token_totals",
                                obj("input_tokens", 12000, "output_tokens", 900)));
        assertEquals("✓ 터미널 · 완료 (15초) [↓ 900 / ↑ 전체 12,000 / C 미집계]", WorkProgress.summary(forwarded));
    }
}
