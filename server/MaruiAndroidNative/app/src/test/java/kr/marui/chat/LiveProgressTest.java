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
    @Test
    public void unnumberedSnapshotsDoNotMoveCursor() throws Exception {
        String frames =
                "id: 5\n"
                        + "event: message.delta\n"
                        + "data: repeated\n\n"
                        + "event: work.jobs\n"
                        + "data: {\"jobs\":[]}\n\n"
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
        assertEquals(Arrays.asList("0-work.jobs", "0-work.reports", "6-message.delta"), seen);
    }

    @Test
    public void liveReportDoesNotOverwriteAnswerOrStayAfterCompletion() throws Exception {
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
                            reveal.await(10, TimeUnit.SECONDS);
                            sink.event(0, "work.jobs", "{\"jobs\":[]}");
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
            reveal.countDown();
            await(() -> "preview".equals(str(tr.items.get(0), "_stage")));
            RenderTest.capture(root, "live-preview");
            assertTrue(text(root.findViewById(R.id.workLines)).contains("시각화"));
            assertEquals("", text(root.findViewById(R.id.workJobs)));
            assertEquals(View.GONE, root.findViewById(R.id.workText).getVisibility());
            finish.countDown();
            await(() -> c.active() == null);
            RenderTest.capture(root, "live-result");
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
}
