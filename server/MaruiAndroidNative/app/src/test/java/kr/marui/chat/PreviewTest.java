package kr.marui.chat;

import static kr.marui.chat.CardTest.find;
import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.graphics.*;
import android.net.Uri;
import android.view.*;
import android.widget.*;

import androidx.media3.datasource.DataSpec;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;

import javax.net.ssl.HttpsURLConnection;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class PreviewTest {
    static final String turn =
            Gateway.S + "/" + first + "/turns/turn_22222222222222222222222222222222";
    static final String path = turn + "/artifacts/0", job = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    ActivityController<MainActivity> controller;
    MainActivity a;
    LinearLayout parent;
    Previews cards;
    FakeMedia api;

    static class Connection extends HttpsURLConnection {
        byte[] bytes = new byte[0];
        String mime = "text/html; charset=utf-8";
        boolean disconnected;
        String range;

        Connection(URL u) {
            super(u);
        }

        public void disconnect() {
            disconnected = true;
        }

        public boolean usingProxy() {
            return false;
        }

        public void connect() {}

        public java.security.cert.Certificate[] getServerCertificates() {
            return null;
        }

        public java.security.cert.Certificate[] getLocalCertificates() {
            return null;
        }

        public String getCipherSuite() {
            return "fixture";
        }

        public int getResponseCode() {
            return range == null ? 200 : 206;
        }

        public String getContentType() {
            return mime;
        }

        public String getHeaderField(String name) {
            return "Content-Range".equals(name) ? range : null;
        }

        public long getContentLengthLong() {
            return bytes.length;
        }

        public InputStream getInputStream() {
            return new ByteArrayInputStream(bytes);
        }
    }

    class FakeMedia extends Fake {
        volatile Connection conn;
        volatile String frame;
        final List<JSONObject> writes = new CopyOnWriteArrayList<>();
        final CountDownLatch release = new CountDownLatch(1);
        boolean stall;

        @Override
        HttpsURLConnection openConnection(URL url) {
            assertEquals(url, conn.getURL());
            return conn;
        }

        @Override
        JSONObject request(String url, String method, Object body, String key) throws Exception {
            calls.add(method + " " + url);
            if (body instanceof JSONObject value) writes.add(value);
            if (url.endsWith("/player/review"))
                return obj(
                        "name",
                        "거실 카메라",
                        "arguments",
                        obj("device", "거실"),
                        "confirm",
                        true,
                        "account",
                        "내 계정",
                        "seconds",
                        60,
                        "nonce",
                        "review-grant",
                        "version",
                        "v1");
            if (url.endsWith("/player/start")) {
                if (stall) release.await(8, TimeUnit.SECONDS);
                return obj("job_id", job);
            }
            if (url.endsWith("/live-frame")) return obj("active", true, "frame", frame, "job", job);
            if (url.endsWith("/live-frame?job_id=" + job))
                return obj("status", "playing", "frame", frame);
            if (url.endsWith("/state"))
                return obj("revision", method.equals("GET") ? 2 : 3, "state", obj("n", 1));
            if (url.endsWith("/controls"))
                return obj(
                        "actions",
                        new JSONArray()
                                .put(
                                        obj(
                                                "id",
                                                "show",
                                                "label",
                                                "표시",
                                                "inputs",
                                                new JSONArray()
                                                        .put(obj("id", "n", "label", "수량")))));
            return obj();
        }
    }

    @Before
    public void setup() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        api = new FakeMedia();
        a.api = api;
        a.connected = true;
        a.account = a.getSharedPreferences("demo", 0);
        cards = a.primary.transcript.previews;
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        parent = a.primary.view.findViewById(R.id.files);
        Bitmap b = Bitmap.createBitmap(256, 144, Bitmap.Config.ARGB_8888);
        b.eraseColor(Color.rgb(22, 80, 101));
        ByteArrayOutputStream stream = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 88, stream);
        api.frame =
                android.util.Base64.encodeToString(
                        stream.toByteArray(), android.util.Base64.NO_WRAP);
    }

    @After
    public void teardown() {
        api.release.countDown();
        controller.close();
    }

    LivePreview camera() {
        cards.mount(parent, obj("preview", "interactive", "tool_stream", true, "url", path));
        return (LivePreview) cards.cache.get("live:" + path);
    }

    @Test
    public void denyAndCloseNeverStart() throws Exception {
        LivePreview live = camera();
        assertTrue(api.calls.stream().noneMatch(call -> call.startsWith("POST ")));
        live.play.performClick();
        await(() -> find(parent, "거절") != null);
        find(parent, "거절").performClick();
        assertNull(live.current);
        live.play.performClick();
        await(() -> find(parent, "거절") != null);
        controller.pause().resume();
        assertNull(live.current);
        assertEquals(
                Arrays.asList("POST " + path + "/player/review", "POST " + path + "/player/review"),
                api.calls.stream()
                        .filter(call -> call.startsWith("POST "))
                        .collect(java.util.stream.Collectors.toList()));
    }

    @Test
    public void approvedCameraStopsInBackground() throws Exception {
        LivePreview live = camera();
        live.play.performClick();
        await(() -> find(parent, "이번만 허용") != null);
        Button once = find(parent, "이번만 허용");
        once.performClick();
        once.performClick();
        await(() -> live.frame.getDrawable() != null);
        assertEquals(1, Collections.frequency(api.calls, "POST " + path + "/player/start"));
        assertEquals("review-grant", api.writes.get(0).getString("nonce"));
        assertFalse(api.writes.get(0).getBoolean("remember"));
        assertTrue(api.calls.contains("GET " + turn + "/live-frame?job_id=" + job));
        controller.pause();
        await(
                () ->
                        api.calls.contains(
                                "POST "
                                        + Gateway.S
                                        + "/"
                                        + first
                                        + "/tool-jobs/"
                                        + job
                                        + "/cancel"));
        assertNull(live.frame.getDrawable());
        assertNull(live.current);
        controller.resume();
        assertEquals(1, Collections.frequency(api.calls, "POST " + path + "/player/start"));
    }

    @Test
    public void detachedBeforeStartReceiptStillCancels() throws Exception {
        api.stall = true;
        LivePreview live = camera();
        live.play.performClick();
        await(() -> find(parent, "이번만 허용") != null);
        find(parent, "이번만 허용").performClick();
        await(() -> api.calls.contains("POST " + path + "/player/start"));
        cards.clear();
        api.release.countDown();
        await(
                () ->
                        api.calls.contains(
                                "POST "
                                        + Gateway.S
                                        + "/"
                                        + first
                                        + "/tool-jobs/"
                                        + job
                                        + "/cancel"));
        assertFalse(api.calls.contains("GET " + turn + "/live-frame?job_id=" + job));
    }

    @Test
    public void runnerHandlesFragmentedJpegAndLimits() throws Exception {
        byte[] line = (api.frame + "\r\n" + api.frame + "\n").getBytes();
        List<String> frames = new ArrayList<>();
        LivePreview.lines(
                new ByteArrayInputStream(line) {
                    public synchronized int read(byte[] b, int off, int n) {
                        return super.read(b, off, Math.min(5, n));
                    }
                },
                frames::add);
        assertEquals(2, frames.size());
        assertEquals(256, LivePreview.decode(frames.get(1)).getWidth());
        assertThrows(IOException.class, () -> LivePreview.decode("QUJD"));
        assertThrows(
                IOException.class,
                () -> LivePreview.lines(new ByteArrayInputStream("bad".getBytes()), frames::add));
        assertThrows(
                IOException.class,
                () -> LivePreview.lines(new ByteArrayInputStream(new byte[700001]), frames::add));
        api.conn = new Connection(new URL(Gateway.ORIGIN + path + "/live"));
        api.conn.mime = "text/plain";
        api.conn.bytes = line;
        cards.attach(parent, obj("url", path), "live");
        LivePreview live = (LivePreview) cards.cache.get("live:" + path);
        live.play.performClick();
        await(() -> live.current == null);
        assertTrue(api.conn.disconnected);
        assertEquals("POST", api.conn.getRequestMethod());
    }

    @Test
    public void protectedRangeAndRedirectPolicy() throws Exception {
        String url = Gateway.ORIGIN + path + "?preview=true";
        api.conn = new Connection(new URL(url));
        api.conn.mime = "video/mp4";
        api.conn.range = "bytes 2-4/6";
        api.conn.bytes = new byte[] {3, 4, 5};
        VideoPreview.Source source = new VideoPreview.Source(api, path, "video");
        DataSpec spec = new DataSpec.Builder().setUri(url).setPosition(2).setLength(3).build();
        assertEquals(3, source.open(spec));
        assertEquals("bytes=2-4", api.conn.getRequestProperty("Range"));
        assertFalse(api.conn.getInstanceFollowRedirects());
        byte[] b = new byte[10];
        assertEquals(3, source.read(b, 0, 10));
        assertEquals(5, b[2]);
        assertEquals(-1, source.read(b, 0, 10));
        source.close();
        assertTrue(api.conn.disconnected);
        assertThrows(
                IOException.class,
                () -> source.open(new DataSpec(Uri.parse("https://example.invalid/file"))));
        api.conn.range = null;
        assertThrows(IOException.class, () -> source.open(spec));
        assertThrows(IOException.class, () -> api.html(path + "/../state"));
        assertThrows(IOException.class, () -> api.html(path));
    }

    @Test
    public void transcriptShowsHtmlBeforeMessageChannel() throws Exception {
        api.conn = new Connection(new URL(Gateway.ORIGIN + path + "?preview=true"));
        String body = "<h1>이번 달 지출</h1><input value=\"입력 &amp; 값\"><p>__INLINE__</p>";
        api.conn.bytes = body.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        JSONObject attachment =
                obj("name", "summary.html", "url", path, "kind", "file", "preview", "ui");
        a.primary.update(
                obj(
                        "turn_id",
                        "t1",
                        "status",
                        "completed",
                        "input",
                        obj("content", "표시해 줘"),
                        "message",
                        obj("content", "", "attachments", new JSONArray().put(attachment))));
        RenderTest.capture(a.findViewById(R.id.root), "preview-loading");
        await(() -> cards.cache.get("html:" + path) instanceof HtmlPreview h && h.web != null);
        HtmlPreview card = (HtmlPreview) cards.cache.get("html:" + path);
        String document = Shadows.shadowOf(card.web).getLastLoadDataWithBaseURL().data;
        assertTrue(document.contains("sandbox=\"allow-scripts\""));
        assertTrue(
                document.contains(
                        "srcdoc=\""
                                + android.text.TextUtils.htmlEncode(body + HtmlPreview.FONT_CSS)
                                + "\""));
        assertFalse(document.contains("<h1>"));
        assertNull(card.localFont("https://example.invalid/fonts/pretendard"));
        assertNull(card.localFont(HtmlPreview.ORIGIN + "/fonts/../file"));
        try (InputStream input =
                card.localFont(HtmlPreview.ORIGIN + "/fonts/pretendard").getData()) {
            assertEquals(0, input.read());
            assertEquals(1, input.read());
        }
        assertTrue(card.web.isAttachedToWindow());
        assertNull(card.channel);
        assertTrue(api.writes.isEmpty());
        assertTrue(card.web.getSettings().getBlockNetworkLoads());
        java.nio.file.Files.write(
                new File("build/screens/android-card.html").toPath(),
                document.getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }

    @Test
    public void messageWidthsMatchOnFirstLayoutResizeAndReuse() {
        Chat chat = a.primary;
        Transcript transcript = chat.transcript;
        transcript.upsert(
                obj(
                        "turn_id",
                        "t",
                        "status",
                        "completed",
                        "created_at",
                        "2026-12-22T01:30:00Z",
                        "input",
                        obj("content", "네"),
                        "message",
                        obj("content", "확인했습니다.")),
                false);
        Transcript.Cell holder = transcript.onCreateViewHolder(chat.list, 0);
        View row = holder.itemView;
        for (int percent : new int[] {80, 100, 40, 75}) {
            a.theme.percent = percent;
            transcript.onBindViewHolder(holder, 0);
            for (int pixels : new int[] {362, 240, 480}) {
                row.measure(
                        View.MeasureSpec.makeMeasureSpec(pixels, View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
                row.layout(0, 0, pixels, row.getMeasuredHeight());
                View sent = row.findViewById(R.id.user), answer = row.findViewById(R.id.contentBox);
                assertEquals(Math.round(pixels * percent / 100f), answer.getWidth());
                assertEquals(answer.getWidth(), sent.getWidth());
                assertEquals(answer.getWidth(), row.findViewById(R.id.footer).getWidth());
                assertEquals(pixels, sent.getRight());
                assertEquals(0, answer.getLeft());
                assertTrue(row.findViewById(R.id.copy).getRight() <= sent.getWidth());
            }
        }
    }

    @Test
    public void cardStateAndNativeConsent() throws Exception {
        api.conn = new Connection(new URL(Gateway.ORIGIN + path + "?preview=true"));
        api.conn.bytes = "<p>test</p>".getBytes();
        JSONObject data =
                obj(
                        "url",
                        path,
                        "preview",
                        "interactive",
                        "preview_has_html",
                        true,
                        "inline",
                        true);
        cards.mount(parent, data);
        HtmlPreview card = (HtmlPreview) cards.cache.get("html:" + path);
        await(() -> card.web != null);
        assertTrue(card.web.getSettings().getBlockNetworkLoads());
        assertFalse(card.web.getSettings().getAllowFileAccess());
        assertFalse(card.web.getSettings().getAllowContentAccess());
        assertEquals("iframe", api.conn.getRequestProperty("Sec-Fetch-Dest"));
        card.message(obj("method", "load", "sequence", 1).toString());
        await(() -> !card.busy);
        assertEquals(2, card.revision);
        card.message(obj("method", "save", "sequence", 2, "payload", obj("n", 2)).toString());
        await(() -> !card.busy);
        assertEquals(2, api.writes.get(0).getInt("revision"));
        assertEquals(3, card.revision);
        Object original = card.web;
        cards.mount(parent, data);
        assertSame(original, card.web);
        assertTrue(api.calls.stream().noneMatch(c -> c.startsWith("POST")));
        JSONObject payload = obj("id", "show", "inputs", obj("n", "10"));
        card.message(obj("method", "invoke", "sequence", 3, "payload", payload).toString());
        await(() -> card.confirm != null);
        assertFalse(api.calls.contains("POST " + path + "/actions/show"));
        find(card.confirm.footer, "취소").performClick();
        await(() -> !card.busy);
        assertFalse(api.calls.contains("POST " + path + "/actions/show"));
        card.message(obj("method", "invoke", "sequence", 4, "payload", payload).toString());
        await(() -> card.confirm != null);
        find(card.confirm.footer, "실행 확인").performClick();
        await(() -> !card.busy);
        assertEquals(1, Collections.frequency(api.calls, "POST " + path + "/actions/show"));
        cards.clear();
        assertNull(card.web);
    }

    @Test
    public void observeAnExistingToolWithoutRestartingIt() throws Exception {
        a.primary.current = obj("session_id", first);
        String id = turn.substring(turn.lastIndexOf('/') + 1);
        a.primary.update(obj("turn_id", id, "status", "running"));
        RunWatcher watcher = new RunWatcher(a.primary, id, 0, () -> {});
        watcher.lookForVideo();
        await(() -> cards.cache.containsKey("live:" + turn));
        LivePreview live = (LivePreview) cards.cache.get("live:" + turn);
        live.mount(parent);
        live.play.performClick();
        await(() -> live.frame.getDrawable() != null);
        live.play.performClick();
        watcher.stop();
        assertNull(live.current);
        assertTrue(api.calls.stream().noneMatch(c -> c.startsWith("POST")));
    }

    @Test
    public void nativeReviewAndFrameRender() throws Exception {
        a.primary.current = obj("session_id", first, "instant", true);
        a.primary.update(
                obj(
                        "turn_id",
                        "item",
                        "status",
                        "completed",
                        "input",
                        obj("content", "거실 카메라를 보여줘."),
                        "message",
                        obj(
                                "content",
                                "실시간 보기를 누르면 카메라에 연결합니다.",
                                "attachments",
                                new JSONArray()
                                        .put(
                                                obj(
                                                        "url",
                                                        path,
                                                        "preview",
                                                        "interactive",
                                                        "name",
                                                        "거실 카메라",
                                                        "tool_stream",
                                                        true)))));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "camera");
        LivePreview live = (LivePreview) cards.cache.get("live:" + path);
        live.play.performClick();
        await(() -> find(live.review, "이번만 허용") != null);
        RenderTest.capture(root, "camera-review");
        find(live.review, "이번만 허용").performClick();
        await(() -> live.frame.getDrawable() != null);
        RenderTest.capture(root, "camera-frame");
        live.play.performClick();
    }

    @Test
    public void mediaViewsAreLazyAndInvalidPathsIgnored() {
        cards.mount(parent, obj("url", "https://example.invalid/m", "preview", "video"));
        assertTrue(cards.cache.isEmpty());
        cards.mount(parent, obj("url", path, "preview", "video"));
        assertNotNull(find(parent, "동영상 재생"));
        assertNull(a.playing);
        cards.mount(parent, obj("url", path + "1", "preview", "audio"));
        assertNotNull(find(parent, "오디오 재생"));
        assertTrue(api.calls.stream().noneMatch(call -> call.startsWith("POST ")));
        assertNotNull(a.getLayoutInflater().inflate(R.layout.item_player, parent, false));
    }
}
