package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.annotation.SuppressLint;
import android.graphics.Color;
import android.net.Uri;
import android.text.TextUtils;
import android.view.*;
import android.webkit.*;
import android.widget.*;

import org.json.*;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

final class HtmlPreview extends Previews.Card {
    static final String ORIGIN = "https://preview.marui.invalid";
    WebView web;
    WebMessagePort channel;
    boolean loading, failed, busy;
    long revision, sequence;
    private String verifiedPr = "";
    private LinearLayout report;
    private String reportText = "";

    @Override
    void mount(LinearLayout parent) {
        super.mount(parent);
        if (!file.optBoolean("external_card")) return;
        if (report == null) {
            report = new LinearLayout(a);
            report.setOrientation(LinearLayout.VERTICAL);
            report.addView(new TextView(a));
            report.setVisibility(View.GONE);
        }
        if (report.getParent() instanceof ViewGroup old) old.removeView(report);
        parent.addView(report, new LinearLayout.LayoutParams(-1, -2));
        bindReport();
    }

    private void bindReport() {
        if (report == null) return;
        report.setVisibility(reportText.isEmpty() ? View.GONE : View.VISIBLE);
        if (!reportText.isEmpty()) MarkdownBlocks.bind(a, report, reportText, a.theme.cardFont);
    }

    Page confirm;
    final Map<String, String> retries = new HashMap<>();

    final LinearLayout cover;
    private final TextView title, created;
    private final Button open;
    private boolean started;

    HtmlPreview(Previews previews, JSONObject file) {
        super(previews, file, true);
        cover = new LinearLayout(a);
        cover.setOrientation(LinearLayout.VERTICAL);
        cover.setMinimumHeight(a.theme.dp(124));
        cover.setPadding(a.theme.dp(16), a.theme.dp(16), a.theme.dp(12), a.theme.dp(6));
        cover.setBackground(a.theme.strokeShape(Color.WHITE, 16, Color.BLACK));
        LinearLayout line = new LinearLayout(a);
        line.setGravity(Gravity.CENTER_VERTICAL);
        cover.addView(line, -1, -2);
        ImageView poster = new ImageView(a);
        poster.setImageResource(R.drawable.ic_card_poster);
        line.addView(poster, a.theme.dp(22), a.theme.dp(22));
        title = new TextView(a);
        String label = name.replaceFirst("(?i)(\\.marui\\.json|\\.html?)$", "");
        title.setText(label.isEmpty() ? "시각화 카드" : label);
        title.setPadding(a.theme.dp(12), 0, 0, 0);
        line.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        created = new TextView(a);
        created.setPadding(a.theme.dp(34), a.theme.dp(6), 0, 0);
        created.setVisibility(View.GONE);
        cover.addView(created, -1, -2);
        cover.addView(new Space(a), new LinearLayout.LayoutParams(-1, 0, 1));
        open = owner.chat.button(cover, "열기", () -> {
            owner.opened.add(path);
            theme();
            resume();
        });
        open.setTag("action");
        open.setContentDescription(title.getText() + " 열기");
        open.setMinWidth(a.theme.dp(56));
        open.setMinimumWidth(a.theme.dp(56));
        open.setPadding(a.theme.dp(8), 0, a.theme.dp(8), 0);
        LinearLayout.LayoutParams action = new LinearLayout.LayoutParams(-2, a.theme.dp(48));
        action.gravity = Gravity.END;
        open.setLayoutParams(action);
        root.addView(cover, 1, new LinearLayout.LayoutParams(-1, -2));
        body.setVisibility(View.GONE);
        status("");
    }

    void setCreated(String iso) {
        try {
            created.setText(java.time.format.DateTimeFormatter.ofPattern("M월 d일 a h:mm", Locale.KOREA)
                    .withZone(java.time.ZoneId.of("Asia/Seoul")).format(java.time.Instant.parse(iso)));
            created.setVisibility(View.VISIBLE);
        } catch (java.time.DateTimeException e) {
            created.setVisibility(View.GONE);
        }
    }

    @Override
    boolean visible() {
        return (owner.opened.contains(path) || expanded != null) && super.visible();
    }

    @Override
    void preparing(String label) {
        super.preparing(label);
        // Keep the WebView mounted for first paint without a second blank row.
        body.getLayoutParams().height = 0;
        body.requestLayout();
    }

    @Override
    void status(String label) {
        if (status.getBackground() instanceof CardGlow) {
            body.getLayoutParams().height = ViewGroup.LayoutParams.WRAP_CONTENT;
            body.requestLayout();
        }
        super.status(label);
        if (expanded == null && !owner.opened.contains(path)) status.setVisibility(View.GONE);
    }

    @Override
    void resume() {
        if (!visible()) return;
        if (!started) {
            started = true;
            if (!file.optBoolean("preview_has_html", true)) {
                new Cards(owner.chat).load(new Page(this), path);
                return;
            }
            preparing("카드 생성 중…");
        }
        if (!file.optBoolean("preview_has_html", true)) return;
        if (web != null) {
            web.onResume();
            return;
        }
        if (loading || failed || disposed) return;
        loading = true;
        a.run(
                () -> {
                    String shell =
                            new String(
                                    Gateway.read(a.getAssets().open("preview.html"), 32768),
                                    StandardCharsets.UTF_8);
                    String html = new String(api.html(path), StandardCharsets.UTF_8);
                    return new String[] {shell, html};
                },
                result -> {
                    loading = false;
                    if (!visible() || !a.foreground) return;
                    try {
                        show(result[0], result[1]);
                    } catch (RuntimeException e) {
                        failure("Android System WebView를 확인하세요.");
                    }
                },
                e -> {
                    loading = false;
                    if (!disposed) failure(a.error(e));
                });
    }

    static final class Client extends WebViewClient {
        final HtmlPreview card;

        Client(HtmlPreview c) {
            card = c;
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
            return request.isForMainFrame() || !"about:srcdoc".equals(request.getUrl().toString());
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest request) {
            // loadDataWithBaseURL uses an internal data: main request even with an HTTPS
            // base. A synthetic 403 here replaces the entire document with Chromium's
            // ERR_HTTP_RESPONSE_CODE_FAILURE page. Leave local loads to WebView.
            String url = request.getUrl().toString();
            if ("GET".equals(request.getMethod())) {
                if (request.isForMainFrame()) {
                    String prefix = "data:text/html;charset=utf-8;base64,";
                    if (url.regionMatches(true, 0, prefix, 0, prefix.length())
                            || url.equals("data:text/html;base64,")) return null;
                } else if (url.equals("about:srcdoc")
                        || url.startsWith("data:image/")
                        || url.startsWith("data:font/")) return null;
            }
            // Only four compiled font resources are visible to the isolated preview.
            if (!request.isForMainFrame() && "GET".equals(request.getMethod())) {
                WebResourceResponse font = card.localFont(url);
                if (font != null) return font;
            }
            return new WebResourceResponse(
                    "text/plain",
                    "UTF-8",
                    403,
                    "Blocked",
                    Collections.emptyMap(),
                    new ByteArrayInputStream(new byte[0]));
        }

        private void loadFailed(WebView view, WebResourceRequest request, String reason) {
            if (!request.isForMainFrame()) return;
            view.post(
                    () -> {
                        if (view == card.web && !card.disposed)
                            card.failure("카드를 표시할 수 없습니다. " + reason);
                    });
        }

        @Override
        public void onReceivedError(
                WebView view, WebResourceRequest request, WebResourceError error) {
            loadFailed(view, request, "WebView " + error.getErrorCode());
        }

        @Override
        public void onReceivedHttpError(
                WebView view, WebResourceRequest request, WebResourceResponse error) {
            loadFailed(view, request, "HTTP " + error.getStatusCode());
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (card.web == view) card.failure("미리보기가 종료되었습니다.");
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (view != card.web || card.channel != null || card.disposed) return;
            card.status("");
            // Only the fixed local host can receive the port. The iframe has an opaque origin.
            try {
                connect(view);
            } catch (RuntimeException unavailable) {
                card.channelUnavailable();
            }
        }

        private void connect(WebView view) {
            WebMessagePort[] pair = view.createWebMessageChannel();
            card.channel = pair[0];
            pair[0].setWebMessageCallback(
                    new WebMessagePort.WebMessageCallback() {
                        @Override
                        public void onMessage(WebMessagePort port, WebMessage m) {
                            if (port == card.channel && !card.disposed) card.message(m.getData());
                        }
                    });
            view.postWebMessage(
                    new WebMessage("connect", new WebMessagePort[] {pair[1]}), Uri.parse(ORIGIN));
        }
    }

    boolean connected;

    // Insert the untrusted document last, as a single escaped srcdoc attribute.
    // A large preview never has to cross a WebMessagePort to reach the first paint.
    WebResourceResponse localFont(String url) {
        int resource =
                switch (url) {
                    case ORIGIN + "/fonts/pretendard" -> R.font.pretendard;
                    case ORIGIN + "/fonts/noto" -> R.font.noto_sans_kr;
                    case ORIGIN + "/fonts/nanum" -> R.font.nanum_regular;
                    case ORIGIN + "/fonts/nanum-bold" -> R.font.nanum_bold;
                    default -> 0;
                };
        if (resource == 0) return null;
        return new WebResourceResponse(
                "font/ttf",
                null,
                200,
                "OK",
                Collections.singletonMap("Access-Control-Allow-Origin", "null"),
                a.getResources().openRawResource(resource));
    }

    static final String FONT_CSS =
            "<style>"
                    + "@font-face{font-family:MaruiPretendard;src:url('"
                    + ORIGIN
                    + "/fonts/pretendard');font-weight:100 900;font-display:swap}"
                    + "@font-face{font-family:MaruiNoto;src:url('"
                    + ORIGIN
                    + "/fonts/noto');font-weight:100 900;font-display:swap}"
                    + "@font-face{font-family:MaruiNanum;src:url('"
                    + ORIGIN
                    + "/fonts/nanum');font-weight:400;font-display:swap}"
                    + "@font-face{font-family:MaruiNanum;src:url('"
                    + ORIGIN
                    + "/fonts/nanum-bold');font-weight:700;font-display:swap}"
                    + "</style>";

    static String document(String shell, String content, JSONObject theme, boolean inline) {
        return shell.replace("__INLINE__", Boolean.toString(inline))
                .replace("__THEME__", TextUtils.htmlEncode(theme.toString()))
                .replace("__DOCUMENT__", TextUtils.htmlEncode(content + FONT_CSS));
    }

    private void channelUnavailable() {
        if (disposed || connected || web == null) return;
        if (file.optBoolean("inline")) {
            status("카드 연결이 지연되고 있습니다. 실행하려면 다시 연결하세요.");
            button(
                    "다시 연결",
                    () -> {
                        destroy();
                        play.setText("");
                        play.setVisibility(View.GONE);
                        preparing("카드 생성 중…");
                        resume();
                    });
        } else status("");
    }

    @SuppressLint("SetJavaScriptEnabled")
    void show(String shell, String content) {
        connected = false;
        web = (WebView) a.getLayoutInflater().inflate(R.layout.item_html, body, false);
        WebSettings s = web.getSettings();
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setBlockNetworkLoads(true);
        s.setDomStorageEnabled(false);
        s.setDatabaseEnabled(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setGeolocationEnabled(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setJavaScriptEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setOnLongClickListener(v -> true);
        web.setDownloadListener((url, ua, disposition, mime, size) -> {});
        web.setWebViewClient(new Client(this));
        web.setWebChromeClient(
                new WebChromeClient() {
                    @Override
                    public void onPermissionRequest(PermissionRequest r) {
                        r.deny();
                    }

                    @Override
                    public boolean onShowFileChooser(
                            WebView v, ValueCallback<Uri[]> callback, FileChooserParams params) {
                        callback.onReceiveValue(null);
                        return true;
                    }

                    @Override
                    public boolean onJsAlert(WebView v, String url, String msg, JsResult r) {
                        r.cancel();
                        return true;
                    }

                    @Override
                    public boolean onJsConfirm(WebView v, String url, String msg, JsResult r) {
                        r.cancel();
                        return true;
                    }

                    @Override
                    public boolean onJsPrompt(
                            WebView v, String url, String msg, String d, JsPromptResult r) {
                        r.cancel();
                        return true;
                    }
                });
        body.addView(web, 0);
        if ("interactive".equals(str(file, "preview")) && !file.optBoolean("inline")
                && !file.optBoolean("tool_stream") && body.getChildCount() == 1)
            owner.chat.button(body, "실행 및 실시간 보기", () -> new Cards(owner.chat).controls(file));
        web.setBackgroundColor(android.graphics.Color.TRANSPARENT);
        web.loadDataWithBaseURL(
                ORIGIN + "/",
                document(shell, content, palette(), file.optBoolean("inline")),
                "text/html",
                "UTF-8",
                ORIGIN + "/");
        WebView expected = web;
        a.ui.postDelayed(
                () -> {
                    if (web == expected && !connected) channelUnavailable();
                },
                15000);
    }

    static String color(int value) {
        return String.format(Locale.US, "#%06x", value & 0xffffff);
    }

    JSONObject palette() {
        Appearance t = a.theme;
        return obj(
                "type",
                "marui-card-theme",
                "compact", expanded == null,
                "mode",
                t.dark ? "dark" : "light",
                "colors",
                obj(
                        "bg",
                        color(t.bg),
                        "surface",
                        color(t.surface),
                        "text",
                        color(t.text),
                        "border",
                        color(t.border),
                        "muted",
                        color(t.muted),
                        "accent",
                        color(t.accent),
                        "accentFg",
                        color(t.primaryContrast),
                        "accentSoft",
                        color(t.primarySoft),
                        "userBubble",
                        color(t.bgSubtle),
                        "secondary",
                        color(t.secondary),
                        "secondaryContrast",
                        color(t.secondaryContrast),
                        "secondarySoft",
                        color(t.secondarySoft),
                        "danger",
                        color(t.danger),
                        "dangerSoft",
                        color(t.dangerSoft)),
                "font",
                switch (t.family) {
                    case "Pretendard" -> "MaruiPretendard, sans-serif";
                    case "Noto Sans KR" -> "MaruiNoto, sans-serif";
                    case "나눔고딕" -> "MaruiNanum, sans-serif";
                    default -> "sans-serif";
                },
                "size",
                t.cardFont + "px",
                "customSize",
                t.prefs.contains("marui-chat-card-font"));
    }

    @Override
    void theme() {
        boolean inlineOpen = owner.opened.contains(path);
        title.setTextColor(Color.BLACK);
        title.setTextSize(a.theme.cardFont);
        created.setTextColor(0xff606060);
        created.setTextSize(a.theme.cardFont * .84f);
        open.setTextColor(0xff075eaa);
        open.setTextSize(a.theme.cardFont);
        cover.setVisibility(inlineOpen ? View.GONE : View.VISIBLE);
        boolean displayed = inlineOpen || expanded != null;
        body.setVisibility(displayed ? View.VISIBLE : View.GONE);
        status.setVisibility(displayed && status.length() > 0 ? View.VISIBLE : View.GONE);
        play.setVisibility(displayed && play.length() > 0 ? View.VISIBLE : View.GONE);
        if (expanded != null) resume();
        body.setBackground(a.theme.shape(android.graphics.Color.TRANSPARENT, 16, expanded == null));
        body.setClipToOutline(true);
        // The full-screen page supplies its own insets.
        int inset = expanded == null ? a.theme.dp(12) : 0;
        body.setPadding(inset, inset, inset, inset);
        if (web != null) {
            web.setBackgroundColor(android.graphics.Color.TRANSPARENT);
            post(palette());
        }
    }

    void post(JSONObject msg) {
        if (channel != null) channel.postMessage(new WebMessage(msg.toString()));
    }

    void message(String raw) {
        if (raw == null || raw.length() > 65536 || disposed) return;
        JSONObject msg = Approvals.parse(raw);
        if (msg == null) return;
        String method = str(msg, "method");
        switch (method) {
            case "ready" -> {
                connected = true;
                status("");
                play.setText("");
                play.setVisibility(View.GONE);
                theme();
            }
            case "expand" -> { if (visible()) expand(); }
            case "height" -> {
                if (web == null) return;
                int height = a.theme.dp(Math.min(1800, Math.max(1, msg.optInt("height"))));
                if (web.getLayoutParams().height != height) {
                    web.getLayoutParams().height = height;
                    web.requestLayout();
                }
            }
            case "load", "save", "invoke" -> {
                if (!file.optBoolean("inline") || busy) return;
                busy = true;
                sequence = msg.optLong("sequence");
                JSONObject data = msg.optJSONObject("payload");
                if (method.equals("load")) {
                    a.run(
                            () -> api.get(path + "/state"),
                            r -> {
                                revision = r.optLong("revision");
                                verifiedPr = str(child(child(r,"state"),"result"),"url");
                                String text = str(child(r, "state"), "report");
                                if (file.optBoolean("external_card") && !text.equals(reportText)) {
                                    reportText = text;
                                    bindReport();
                                }
                                reply(obj("value", child(r, "state")));
                            },
                            this::error);
                } else if (!visible() || !a.foreground || data == null) {
                    reply(obj("error", "cancelled"));
                } else if (method.equals("save") && file.optBoolean("external_card")
                        && "open_pr".equals(str(data,"action"))) {
                    if (path.endsWith("/artifacts/1000000000") && verifiedPr.equals(str(data,"url"))
                            && verifiedPr.matches("https://github[.]com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+/pull/[0-9]+")) {
                        a.browse(verifiedPr);
                        reply(obj("value", true));
                    } else reply(obj("error","invalid_result_url"));
                } else if (method.equals("save")) {
                    if (data.toString().getBytes(StandardCharsets.UTF_8).length > 16384) {
                        reply(obj("error", "invalid_card_state"));
                        return;
                    }
                    JSONObject payload = obj("state", data, "revision", revision);
                    a.run(
                            () -> api.put(path + "/state", payload),
                            r -> {
                                revision = r.optLong("revision");
                                reply(obj("value", true));
                            },
                            this::error);
                } else invoke(data);
            }
        }
    }

    static boolean valid(JSONObject action, JSONObject inputs) {
        if (inputs == null
                || !str(action, "id").matches("[a-z][a-z0-9_]{0,47}")
                || inputs.length() != arr(action, "inputs").length()
                || inputs.length() > 12
                || !action.isNull("connection")) return false;
        for (JSONObject field : rows(action, "inputs")) {
            Object v = inputs.opt(str(field, "id"));
            if (!(v instanceof String text) || text.length() > 4096) return false;
        }
        return true;
    }

    void invoke(JSONObject payload) {
        String id = str(payload, "id");
        JSONObject inputs = payload.optJSONObject("inputs");
        a.run(
                () -> api.get(path + "/controls"),
                response -> {
                    if (!visible() || !a.foreground) {
                        reply(obj("error", "cancelled"));
                        return;
                    }
                    for (JSONObject action : rows(response, "actions")) {
                        if (!id.equals(str(action, "id")) || !valid(action, inputs)) continue;
                        review(action, inputs);
                        return;
                    }
                    reply(obj("error", "invalid_preview_action"));
                },
                this::error);
    }

    void review(JSONObject action, JSONObject inputs) {
        String id = str(action, "id");
        Page p = confirm = new Page(a, "시각화 카드 실행 확인", Page.Size.COMPACT);
        p.heading(str(action, "label"));
        p.text(
                        action.has("tool_id") ? "도구 실행" : "Runner에서 Python 실행");
        JSONArray values = new JSONArray();
        for (JSONObject f : rows(action, "inputs")) {
            String v = str(inputs, str(f, "id"));
            values.put(v);
            p.text(str(f, "label") + " · " + v);
        }
        String key = id + "\n" + values;
        boolean[] sent = {false};
        long activeRequest = sequence;
        p.dialog.setOnDismissListener(
                d -> {
                    a.dialogs.remove(p.dialog);
                    if (confirm == p) confirm = null;
                    if (busy && sequence == activeRequest) reply(obj("error", "cancelled"));
                });
        p.action("취소", p::close);
        p.action(
                "실행 확인",
                () -> {
                    if (sent[0] || !visible() || !a.foreground || !p.open()) return;
                    sent[0] = true;
                    status("실행 중…");
                    JSONObject body =
                            obj(
                                    "request_id",
                                    retries.computeIfAbsent(key, k -> uid()),
                                    "inputs",
                                    inputs);
                    p.invoke(
                            path + "/actions/" + id,
                            body,
                            result -> {
                                retries.remove(key);
                                status("");
                                reply(obj("value", result));
                                p.close();
                            },
                            error -> {
                                error(error);
                                p.close();
                            });
                });
        a.ui.postDelayed(
                () -> {
                    if (p.open() && !sent[0]) p.close();
                },
                60000);
    }

    void reply(JSONObject result) {
        busy = false;
        post(obj("sequence", sequence, "result", result));
    }

    void error(Exception e) {
        status(a.error(e));
        reply(obj("error", e instanceof Gateway.Failure f ? f.code : "preview_result_unknown"));
    }

    void failure(String message) {
        failed = true;
        destroy();
        status(message);
        button(
                "다시 시도",
                () -> {
                    failed = false;
                    play.setText("");
                    play.setVisibility(View.GONE);
                    preparing("카드 생성 중…");
                    resume();
                });
    }

    void destroy() {
        connected = false;
        busy = false;
        if (channel != null) {
            channel.close();
            channel = null;
        }
        if (web != null) {
            body.removeView(web);
            web.destroy();
            web = null;
        }
        if (confirm != null) confirm.close();
    }

    @Override
    void pause() {
        if (web != null) web.onPause();
    }

    @Override
    void dispose() {
        super.dispose();
        destroy();
        retries.clear();
    }
}
