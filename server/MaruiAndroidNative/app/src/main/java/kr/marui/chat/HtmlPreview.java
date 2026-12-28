package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.annotation.SuppressLint;
import android.net.Uri;
import android.text.TextUtils;
import android.view.*;
import android.webkit.*;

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
    Page confirm;
    final Map<String, String> retries = new HashMap<>();

    HtmlPreview(Previews previews, JSONObject file) {
        super(previews, file);
        preparing("카드 생성 중…");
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
    }

    @Override
    void resume() {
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
        root.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob) -> fit());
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
        body.addView(web);
        web.setBackgroundColor(a.theme.surface);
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
        body.setBackground(a.theme.shape(a.theme.bgSurface, 12, false));
        body.setClipToOutline(true);
        if (web != null) {
            web.setBackgroundColor(a.theme.bgSurface);
            post(palette());
        }
    }

    @Override void fit() {
        if (web==null || channel==null) return;
        int chrome=root.getPaddingTop()+root.getPaddingBottom()+root.getChildAt(0).getMeasuredHeight();
        int limit=Math.max(48,(int)((root.inlineLimit()-chrome)/a.getResources().getDisplayMetrics().density)-3);
        post(obj("type","marui-fit","height",expanded==null ? limit : 0));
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
                play.setVisibility(View.GONE);
                theme();
                fit();
            }
            case "expand" -> { if (visible()) expand(); }
            case "height" -> {
                if (web == null) return;
                int height = a.theme.dp(Math.min(1800, Math.max(48, msg.optInt("height"))));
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
                                reply(obj("value", child(r, "state")));
                            },
                            this::error);
                } else if (!visible() || !a.foreground || data == null) {
                    reply(obj("error", "cancelled"));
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
                action.has("service_id")
                        ? "서비스 요청"
                        : action.has("tool_id") ? "도구 실행" : "Runner에서 Python 실행");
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
