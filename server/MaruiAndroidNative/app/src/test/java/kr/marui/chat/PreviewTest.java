package kr.marui.chat;

import static kr.marui.chat.CardTest.find;
import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.content.Intent;
import android.graphics.*;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.text.Selection;
import android.text.Spannable;
import android.text.style.ClickableSpan;
import android.view.*;
import android.webkit.WebResourceRequest;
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
        volatile Connection conn, second;
        volatile String frame;
        final List<JSONObject> writes = new CopyOnWriteArrayList<>();
        final CountDownLatch release = new CountDownLatch(1);
        boolean stall;

        @Override
        HttpsURLConnection openConnection(URL url) {
            if (second != null && url.equals(second.getURL())) return second;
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
    public void autoStartsOnceFromVideoCard() throws Exception {
        LivePreview live = camera();
        live.play.performClick();
        await(() -> find(parent, "자동 승인") != null);
        Button auto = find(parent, "자동 승인");
        auto.performClick();
        auto.performClick();
        assertTrue(a.dialogs.isEmpty());
        await(() -> live.frame.getDrawable() != null);
        assertEquals(1, Collections.frequency(api.calls, "POST " + path + "/player/start"));
        assertTrue(api.writes.get(0).getBoolean("remember"));
        assertEquals("review-grant", api.writes.get(0).getString("nonce"));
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

    private static WebResourceRequest request(String url, boolean main) {
        return new WebResourceRequest() {
            public Uri getUrl() {
                return Uri.parse(url);
            }

            public String getMethod() {
                return "GET";
            }

            public boolean isForMainFrame() {
                return main;
            }

            public boolean isRedirect() {
                return false;
            }

            public boolean hasGesture() {
                return false;
            }

            public Map<String, String> getRequestHeaders() {
                return Collections.emptyMap();
            }
        };
    }

    @Test
    public void chromiumBootstrapIsLocalButNavigationAndRemoteResourcesStayBlocked() {
        HtmlPreview.Client client =
                new HtmlPreview.Client(new HtmlPreview(cards, obj("url", path)));
        String bootstrap = "data:text/html;charset=utf-8;base64,";
        assertNull(client.shouldInterceptRequest(null, request(bootstrap, true)));
        assertNull(client.shouldInterceptRequest(null, request(bootstrap + "PGgxPg==", true)));
        assertTrue(client.shouldOverrideUrlLoading(null, request(bootstrap, true)));
        assertNull(client.shouldInterceptRequest(null, request("about:srcdoc", false)));
        assertNull(
                client.shouldInterceptRequest(null, request("data:image/png;base64,AA==", false)));
        assertEquals(
                403,
                client.shouldInterceptRequest(null, request(bootstrap, false)).getStatusCode());
        for (String url :
                new String[] {
                    "file:///private",
                    "content://private",
                    Gateway.ORIGIN + path,
                    "https://example.org/",
                    HtmlPreview.ORIGIN + "/fonts/unknown"
                }) {
            for (boolean main : new boolean[] {true, false}) {
                assertEquals(
                        403,
                        client.shouldInterceptRequest(null, request(url, main)).getStatusCode());
                assertTrue(client.shouldOverrideUrlLoading(null, request(url, main)));
            }
        }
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
                        "completed_at", "2026-12-30T06:29:00Z",
                        "status",
                        "completed",
                        "input",
                        obj("content", "표시해 줘"),
                        "message",
                        obj("content", "", "attachments", new JSONArray().put(attachment))));
        RenderTest.capture(a.findViewById(R.id.root), "preview-loading");
        HtmlPreview folded = (HtmlPreview) cards.cache.get("html:" + path);
        assertNull(folded.web);
        assertEquals(View.VISIBLE, folded.cover.getVisibility());
        assertEquals(a.theme.dp(124), folded.cover.getMinimumHeight());
        assertEquals(Color.WHITE, ((android.graphics.drawable.GradientDrawable)
                folded.cover.getBackground()).getColor().getDefaultColor());
        assertEquals("12월 30일 오후 3:29", ((android.widget.TextView) folded.cover.getChildAt(1)).getText().toString());
        assertEquals(android.view.Gravity.END, ((android.widget.LinearLayout.LayoutParams)
                find(folded.cover, "열기").getLayoutParams()).gravity);
        find(folded.cover, "열기").performClick();
        await(() -> folded.web != null);
        assertEquals(View.GONE, folded.cover.getVisibility());
        HtmlPreview card = (HtmlPreview) cards.cache.get("html:" + path);
        String document = Shadows.shadowOf(card.web).getLastLoadDataWithBaseURL().data;
        assertEquals(Color.TRANSPARENT, ((android.graphics.drawable.GradientDrawable)
                card.body.getBackground()).getColor().getDefaultColor());
        assertTrue(document.contains("html,body,iframe{background:transparent}"));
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
    public void markdownTextHasNoRippleButSupportsSelectionAndLinkTaps() throws Exception {
        String url = "https://example.org/guide";
        String answer =
                "정산 결과를 확인했습니다.\n\n[안내 보기]("
                        + url
                        + ")\n\n"
                        + "| 날짜 | 금액 |\n| --- | ---: |\n| 12/01 | 5,000원 |\n\n확인 완료";
        a.primary.update(
                obj(
                        "turn_id",
                        "feedback",
                        "completed_at",
                        "2026-12-22T14:12:00Z",
                        "status",
                        "completed",
                        "message",
                        obj("content", answer)));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "answer-default");
        View article = root.findViewById(R.id.article);
        LinearLayout blocks = article.findViewById(R.id.answerBlocks);
        TextView text = blocks.findViewById(R.id.content);
        LinearLayout grid = blocks.findViewById(R.id.markdownGrid);
        TextView cell = (TextView) ((LinearLayout) grid.getChildAt(1)).getChildAt(1);
        for (int i = 0; i < 2; i++) {
            if (i == 1) a.theme.paint(article);
            for (TextView part : new TextView[] {text, cell, (TextView) blocks.getChildAt(2)}) {
                assertTrue(part.isTextSelectable());
                part.setHovered(true);
                part.setPressed(true);
                assertNull(part.getForeground());
                part.setPressed(false);
                part.setHovered(false);
            }
            assertTrue(article.findViewById(R.id.copyAnswer).getForeground() instanceof RippleDrawable);
        }
        Spannable body = (Spannable) text.getText();
        Selection.setSelection(body, 0, 2);
        assertEquals(
                "정산",
                body.subSequence(text.getSelectionStart(), text.getSelectionEnd()).toString());
        Selection.removeSelection(body);
        ClickableSpan link = body.getSpans(0, body.length(), ClickableSpan.class)[0];
        int offset = body.getSpanStart(link) + 1;
        int line = text.getLayout().getLineForOffset(offset);
        float x = text.getTotalPaddingLeft() + text.getLayout().getPrimaryHorizontal(offset);
        float y = text.getTotalPaddingTop() + text.getLayout().getLineBaseline(line);
        for (int action : new int[] {MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP}) {
            MotionEvent tap = MotionEvent.obtain(0, 10, action, x, y, 0);
            try {
                assertTrue(text.getMovementMethod().onTouchEvent(text, body, tap));
            } finally {
                tap.recycle();
            }
        }
        Intent intent = Shadows.shadowOf(a).getNextStartedActivity();
        assertEquals(Intent.ACTION_VIEW, intent.getAction());
        assertEquals(url, intent.getDataString());
        LinearLayout footer = article.findViewById(R.id.footer);
        assertEquals(2, footer.getChildCount());
        assertFalse(((TextView) footer.findViewById(R.id.answerTime)).getText().toString().isEmpty());
        assertNull(article.findViewById(R.id.previewExpand));
        footer.findViewById(R.id.copyAnswer).performClick();
        assertEquals(
                answer,
                a.getSystemService(android.content.ClipboardManager.class)
                        .getPrimaryClip().getItemAt(0).getText().toString());
    }

    @Test
    public void onlySelectedPreviewLeavesTheAnswer() throws Exception {
        String other = turn + "/artifacts/1";
        api.conn = new Connection(new URL(Gateway.ORIGIN + path + "?preview=true"));
        api.second = new Connection(new URL(Gateway.ORIGIN + other + "?preview=true"));
        api.conn.bytes = api.second.bytes = "<input>".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        JSONArray files = new JSONArray();
        for (String url : new String[] {path, other})
            files.put(obj("kind", "file", "name", "chart.html", "url", url, "preview", "ui"));
        a.primary.update(
                obj("turn_id", "charts", "status", "completed", "message",
                        obj("content", "두 가지 차트입니다.", "attachments", files)));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "two-previews");
        HtmlPreview one = (HtmlPreview) cards.cache.get("html:" + path);
        HtmlPreview two = (HtmlPreview) cards.cache.get("html:" + other);
        one.root.findViewById(R.id.previewExpand).performClick();
        await(() -> one.web != null);
        assertNull(two.web);
        one.expanded.close();
        await(() -> one.expanded == null);
        assertEquals(View.VISIBLE, one.cover.getVisibility());
        assertEquals(View.GONE, one.body.getVisibility());
        Object firstWeb = one.web;
        find(one.cover, "열기").performClick();
        assertSame(firstWeb, one.web);
        find(two.cover, "열기").performClick();
        await(() -> one.web != null && two.web != null);
        LinearLayout footer = root.findViewById(R.id.footer);
        assertEquals(2, footer.getChildCount());
        for (HtmlPreview selected : new HtmlPreview[] {one, two}) {
            HtmlPreview sibling = selected == one ? two : one;
            assertEquals(View.GONE, selected.root.findViewById(R.id.previewTitle).getVisibility());
            assertNull(selected.root.getBackground());
            assertEquals(0, selected.root.getPaddingLeft() + selected.root.getPaddingRight());
            assertSame(selected.root, selected.inline);
            assertTrue(selected.palette().getBoolean("compact"));
            assertEquals(a.theme.dp(12), selected.body.getPaddingLeft());
            assertEquals(a.theme.dp(12), selected.body.getPaddingBottom());
            selected.message("{\"method\":\"ready\"}");
            selected.message("{\"method\":\"height\",\"height\":1120}");
            assertEquals(a.theme.dp(1120), selected.web.getLayoutParams().height);
            assertTrue(selected.root.indexOfChild(selected.body) > 0);
            View original = selected.web;
            selected.root.findViewById(R.id.previewExpand).performClick();
            assertSame(selected.expanded.body, selected.body.getParent());
            assertFalse(selected.palette().getBoolean("compact"));
            assertEquals(0, selected.body.getPaddingLeft());
            assertTrue(sibling.palette().getBoolean("compact"));
            assertSame(sibling.inline, sibling.body.getParent());
            assertNull(sibling.expanded);
            assertTrue(root.findViewById(R.id.answerBlocks).isAttachedToWindow());
            selected.expanded.close();
            await(() -> selected.expanded == null);
            assertSame(selected.inline, selected.body.getParent());
            assertSame(original, selected.web);
            assertTrue(selected.palette().getBoolean("compact"));
            assertEquals(a.theme.dp(12), selected.body.getPaddingTop());
        }
        assertTrue(api.writes.isEmpty());
    }

    @Test
    public void onlyHtmlDownloadsUseCurrentTheme() {
        JSONObject file = obj("url",path,"name","summary.html","preview","ui");
        for (boolean dark : new boolean[]{false,true}) {
            a.theme.dark = dark;
            a.media.save(file);
            assertEquals(path+"?save_theme="+(dark ? "dark" : "light"), a.media.saving);
        }
        for (String kind : new String[]{"image","interactive","video",""}) {
            a.media.save(obj("url",path,"name","original","preview",kind));
            assertEquals(path,a.media.saving);
        }
    }

    @Test
    public void portraitPreviewLimit() throws Exception {
        checkInlineLimit();
    }

    @Test
    @Config(qualifiers = "ko-rKR-w844dp-h390dp-land-mdpi")
    public void landscapePreviewLimit() throws Exception {
        checkInlineLimit();
    }

    private void checkInlineLimit() throws Exception {
        Previews.Card card = new Previews.Card(cards,obj("name","chart.html","url",path)) {};
        card.mount(parent);
        View content = new View(a);
        card.body.addView(content,-1,1400);
        card.status("");
        card.root.measure(View.MeasureSpec.makeMeasureSpec(800,View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(0,View.MeasureSpec.UNSPECIFIED));
        card.root.layout(0,0,card.root.getMeasuredWidth(),card.root.getMeasuredHeight());
        assertEquals(800,card.root.getWidth());
        assertEquals(card.root.inlineLimit(),card.root.getHeight());
        assertTrue(((View)card.inline.getParent()).canScrollVertically(1));
        card.root.findViewById(R.id.previewExpand).performClick();
        assertTrue(card.expanded.isFullscreen(844));
        assertSame(card.expanded.body,card.body.getParent());
        assertSame(content,card.body.getChildAt(0));
        card.expanded.close();
        await(() -> card.expanded == null);
        assertSame(card.inline,card.body.getParent());
        assertSame(content,card.body.getChildAt(0));
    }

    @Test
    public void recycledTableIntroStartsAtTheFirstLine() {
        LinearLayout parent = new LinearLayout(a);
        MarkdownBlocks.add(a,parent,"긴 답변\n".repeat(40),16);
        LinearLayout blocks = (LinearLayout)parent.getChildAt(0);
        TextView intro=(TextView)blocks.getChildAt(0);
        for (int size : new int[]{12,16,24}) {
            intro.scrollTo(0,a.theme.dp(4));
            MarkdownBlocks.bind(a,blocks,"**주말에는 추위가 이어질** 전망이에요.\n\n|날짜|날씨|\n|---|---|\n|1/2|맑음|",size);
            blocks.measure(View.MeasureSpec.makeMeasureSpec(a.theme.dp(320),View.MeasureSpec.EXACTLY),0);
            blocks.layout(0,0,blocks.getMeasuredWidth(),blocks.getMeasuredHeight());
            assertTrue(blocks.getChildAt(1) instanceof MarkdownTable);
            assertEquals(0,intro.getScrollY());
            assertTrue(intro.getBaseline()+intro.getPaint().getFontMetricsInt().top>=0);
            assertTrue(intro.getBottom()<=blocks.getChildAt(1).getTop());
        }
    }

    @Test
    public void ledgerTablesStayAlignedAsCardWidthChanges() throws Exception {
        String answer =
                "회계기간은 **11월 21일~12월 20일**입니다.\n거래원장의 "
                        + "`지출`"
                        + " 항목을 확인했습니다.\n\n"
                        + "3. **가계부 누락 의심 내역**\n\n"
                        + "   | 날짜 | 거래처 | 금액 |\n"
                        + "   | --- | :--- | ---: |\n"
                        + "   | 11/22 | 케이알산업 | 13,000원 |\n"
                        + "   | 11/28 | 이마트 동탄점 | 63,480원 |\n"
                        + "   | 11/29 | CU | 6,400원 |\n"
                        + "   | 12/04 | 쿠팡이츠 | 28,900원 |\n"
                        + "   | 12/05 | 하이프라자 | 4,200원 |\n\n"
                        + "금액을 확인해 주세요.";
        a.primary.update(
                obj("turn_id", "ledger", "status", "completed", "message", obj("content", answer)));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "ledger");
        LinearLayout blocks = root.findViewById(R.id.answerBlocks);
        assertEquals(
                ((TextView) blocks.getChildAt(0)).getText().toString(), 3, blocks.getChildCount());
        assertTrue(((TextView) blocks.getChildAt(2)).getText().toString().contains("금액을 확인"));
        MarkdownTable table = (MarkdownTable) blocks.getChildAt(1);
        LinearLayout grid = (LinearLayout) table.getChildAt(0);
        assertEquals(6, grid.getChildCount());
        for (int width : new int[] {170, 920, 265}) {
            table.measure(
                    View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
            table.layout(0, 0, width, table.getMeasuredHeight());
            assertEquals(width == 170, table.canScrollHorizontally(1));
            int x = -1;
            for (int j = 0; j < grid.getChildCount(); j++) {
                LinearLayout row = (LinearLayout) grid.getChildAt(j);
                assertNull(row.getBackground());
                TextView amount = (TextView) row.getChildAt(2);
                if (x == -1) x = amount.getLeft();
                assertEquals(x, amount.getLeft());
                assertEquals(grid.getWidth(), amount.getRight());
                assertEquals(1, amount.getLineCount());
                assertEquals(Gravity.RIGHT, amount.getGravity() & Gravity.HORIZONTAL_GRAVITY_MASK);
                if (j == 2) assertEquals("63,480원", amount.getText().toString());
            }
        }
        assertFalse(table.canScrollHorizontally(1));
        MarkdownBlocks.bind(a, blocks, "~~~text\n| a | b |\n|---|---|\n| x | y |\n~~~", 16);
        assertEquals(1, blocks.getChildCount());
        assertTrue(((TextView) blocks.getChildAt(0)).getText().toString().contains("| x | y |"));
    }

    @Test
    public void wideTableAtLargeCardSizeCanReachLastColumn() throws Exception {
        String answer =
                "**정산 내역**\n\n| 날짜 | 구분 | 거래처 | 항목 | 금액 |\n"
                        + "|---|:---:|---|---|---:|\n"
                        + "| 12/01 | 식비 | 동탄점 | 아주 긴 항목 이름입니다 | **1,280,450원** |\n"
                        + "| 12/02 | 기타 | 매장 | 배송비 | 3,000원 |";
        a.theme.cardFont = 22;
        a.theme.face = a.theme.family(1);
        a.primary.update(
                obj("turn_id", "large", "status", "completed", "message", obj("content", answer)));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "wide-table");
        LinearLayout blocks = root.findViewById(R.id.answerBlocks);
        MarkdownTable table = (MarkdownTable) blocks.getChildAt(1);
        assertTrue(table.canScrollHorizontally(1));
        LinearLayout grid = table.findViewById(R.id.markdownGrid);
        table.scrollTo(grid.getWidth(), 0);
        assertFalse(table.canScrollHorizontally(1));
        assertEquals(grid.getWidth(), table.getScrollX() + table.getWidth());
        LinearLayout row = (LinearLayout) grid.getChildAt(1);
        TextView amount = (TextView) row.getChildAt(4);
        assertEquals("1,280,450원", amount.getText().toString());
        assertEquals(1, amount.getLineCount());
        assertEquals(grid.getWidth(), amount.getRight());
        assertTrue(row.getChildAt(3).getHeight() <= row.getHeight());
        RenderTest.capture(root, "wide-table-end");
    }

    @Test
    public void shortBubbleKeepsMetadataAndRightEdge() throws Exception {
        a.primary.update(
                obj(
                        "turn_id",
                        "short",
                        "status",
                        "completed",
                        "created_at",
                        "2026-12-22T01:30:00Z",
                        "input",
                        obj("content", "좋아"),
                        "message",
                        obj("content", "다음부터는 짧은 메시지에 맞춰 말풍선 너비를 줄일게요.")));
        View root = a.findViewById(R.id.root);
        RenderTest.capture(root, "short-bubble");
        View user = root.findViewById(R.id.user), answer = root.findViewById(R.id.contentBox);
        TextView time = root.findViewById(R.id.time);
        assertTrue(user.getWidth() < answer.getWidth());
        assertTrue(time.length() > 0);
        assertEquals(0, time.getLayout().getEllipsisCount(0));
        assertEquals(user.getRight(), ((View) user.getParent()).getWidth());
    }

    @Test
    public void shortAndLongMessagesRespectCardLimitOnResizeAndReuse() {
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
        for (String prompt :
                new String[] {"네", "긴 메시지의 너비는 답변 카드와 동일하게 맞춰집니다. ".repeat(12), "짧은 글"}) {
            transcript.upsert(
                    obj(
                            "turn_id",
                            "t",
                            "status",
                            "completed",
                            "input",
                            obj("content", prompt),
                            "message",
                            obj("content", "확인했습니다.")),
                    false);
            for (int percent : new int[] {80, 100, 40, 75}) {
                a.theme.percent = percent;
                transcript.onBindViewHolder(holder, 0);
                for (int pixels : new int[] {362, 240, 480}) {
                    row.measure(
                            View.MeasureSpec.makeMeasureSpec(pixels, View.MeasureSpec.EXACTLY),
                            View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
                    row.layout(0, 0, pixels, row.getMeasuredHeight());
                    View sent = row.findViewById(R.id.user),
                            answer = row.findViewById(R.id.contentBox);
                    int cardWidth = Math.round(pixels * percent / 100f);
                    assertEquals(pixels, answer.getWidth());
                    assertTrue(sent.getWidth() <= cardWidth);
                    if (prompt.length() > 50) assertEquals(cardWidth, sent.getWidth());
                    else if (cardWidth >= 280)
                        assertTrue(sent.getWidth() < cardWidth);
                    assertTrue(sent.getWidth() >= row.findViewById(R.id.copy).getWidth());
                    assertEquals(answer.getWidth(), row.findViewById(R.id.footer).getWidth());
                    assertEquals(pixels, sent.getRight());
                    assertEquals(0, answer.getLeft());
                    assertTrue(row.findViewById(R.id.copy).getRight() <= sent.getWidth());
                }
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
        find(card.cover, "열기").performClick();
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
        cards.mount(parent, data);
        HtmlPreview fresh = (HtmlPreview) cards.cache.get("html:" + path);
        assertNull(fresh.web);
        assertEquals(View.VISIBLE, fresh.cover.getVisibility());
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
        a.primary.current = obj("session_id", first);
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
