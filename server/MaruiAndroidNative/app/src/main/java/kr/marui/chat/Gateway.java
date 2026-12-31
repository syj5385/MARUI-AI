package kr.marui.chat;

import static kr.marui.chat.Json.*;

import org.json.*;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

import javax.net.ssl.HttpsURLConnection;

class Gateway {
    static String imageMime(String name) {
        String mime = java.net.URLConnection.guessContentTypeFromName(name);
        return mime != null && mime.startsWith("image/") ? mime : null;
    }

    static final String ORIGIN = "https://58.232.206.129:5447";
    final String origin;

    Gateway() { this(ORIGIN); }

    Gateway(String address) {
        origin = normalizeOrigin(address);
        if (origin == null) throw new IllegalArgumentException("Gateway 주소를 확인하세요.");
    }

    // Bare hosts use Marui's port. Explicit HTTPS URLs use the normal HTTPS port.
    static String normalizeOrigin(String value) {
        String input = value == null ? "" : value.trim();
        boolean explicit = input.regionMatches(true, 0, "https://", 0, 8);
        String authority = explicit ? input.substring(8) : input;
        if (authority.endsWith("/")) authority = authority.substring(0, authority.length() - 1);
        if (authority.isEmpty() || authority.endsWith(":") || authority.matches(".*[/@?#%].*"))
            return null;
        try {
            URI uri = new URI("https://" + authority).parseServerAuthority();
            String host = uri.getHost();
            int port = uri.getPort();
            if (host == null || port == 0 || port > 65535 || uri.getRawUserInfo() != null
                    || !uri.getRawPath().isEmpty() || uri.getRawQuery() != null || uri.getRawFragment() != null)
                return null;
            if (port < 0) port = explicit ? 443 : 5447;
            return "https://" + host.toLowerCase(Locale.ROOT) + (port == 443 ? "" : ":" + port);
        } catch (URISyntaxException invalid) {
            return null;
        }
    }
    static final String S = "/v1/sessions",
            A = S + "/automation",
            G = "/v1/settings/general",
            L = "/v1/tool-library";
    private volatile String cookie;
    private final Set<HttpsURLConnection> connections =
            Collections.synchronizedSet(new HashSet<>());
    private volatile boolean closed;

    static class Failure extends IOException {
        final int status, wait;
        final String code, detail;

        Failure(int status, JSONObject error, int wait) {
            super("Gateway 응답 · HTTP " + status);
            this.status = status;
            this.code = str(error, "code");
            this.detail = str(error, "message");
            this.wait = wait;
        }
    }

    JSONObject saveDocument(String path, String content, Object revision) throws Exception {
        JSONObject body = obj("content", content, "expected_revision", revision);
        if (!path.contains("/documents/")
                || body.toString().getBytes(StandardCharsets.UTF_8).length < 120000)
            return put(path, body);
        String upload = uid();
        byte[] bytes = content.getBytes(StandardCharsets.UTF_8);
        StringBuilder digest = new StringBuilder();
        for (byte b : java.security.MessageDigest.getInstance("SHA-256").digest(bytes))
            digest.append(String.format(Locale.ROOT, "%02x", b & 255));
        for (int offset = 0; offset < bytes.length; offset += 48000) {
            int n = Math.min(48000, bytes.length - offset);
            JSONObject response =
                    put(
                            path.replace("/documents/", "/uploads/"),
                            obj(
                                    "upload",
                                    upload,
                                    "expected_revision",
                                    revision,
                                    "sha256",
                                    digest.toString(),
                                    "offset",
                                    offset,
                                    "chunk",
                                    android.util.Base64.encodeToString(
                                            bytes, offset, n, android.util.Base64.NO_WRAP),
                                    "final",
                                    offset + n == bytes.length));
            if (response.has("revision")) return response;
        }
        throw new IOException("문서 저장 결과를 확인하지 못했습니다.");
    }

    void login(String key) throws Exception {
        if (!key.matches("[A-Za-z0-9._~-]{1,256}")) throw new IOException("Gateway 키를 확인하세요.");
        call("/v1/browser/login", "POST", null, key, null, 0, null, 0);
        if (cookie == null) throw new IOException("로그인 정보를 확인할 수 없습니다.");
    }

    boolean hasAdminSession() {
        String active = cookie;
        return active != null && active.startsWith("__Host-llm-admin=");
    }

    void close() {
        closed = true;
        HttpsURLConnection[] active;
        synchronized (connections) {
            active = connections.toArray(new HttpsURLConnection[0]);
        }
        for (HttpsURLConnection c : active) c.disconnect();
        connections.clear();
    }

    void logout() {
        Gateway logout = new Gateway(origin);
        logout.cookie = cookie;
        try {
            logout.post("/v1/browser/logout", null);
        } catch (Exception ignored) {
        }
        cookie = null;
    }

    JSONObject get(String p) throws Exception {
        return request(p, "GET", null, null);
    }

    JSONObject post(String p, Object body) throws Exception {
        return request(p, "POST", body, null);
    }

    JSONObject put(String p, Object body) throws Exception {
        return request(p, "PUT", body, null);
    }

    JSONObject patch(String p, Object body) throws Exception {
        return request(p, "PATCH", body, null);
    }

    JSONObject delete(String p) throws Exception {
        return request(p, "DELETE", null, null);
    }

    JSONObject request(String p, String method, Object body, String key) throws Exception {
        byte[] bytes = call(p, method, body, null, key, 0, null, 0);
        if (bytes.length == 0) return obj();
        Object value = new JSONTokener(new String(bytes, StandardCharsets.UTF_8)).nextValue();
        return value instanceof JSONObject o ? o : obj("data", value);
    }

    void save(String path, OutputStream out) throws Exception {
        validateDownload(path);
        call(path, "GET", null, null, null, 0, null, 0, null, null, out);
    }

    String updateNotes(java.util.concurrent.Callable<String> savedKey) throws Exception {
        String path = "/conversions/update.md";
        int limit = 8 * 1024 * 1024;
        byte[] content;
        try {
            content = download(path, limit);
        } catch (Failure e) {
            if (e.status != 401 && e.status != 403) throw e;
            String key = savedKey.call();
            if (key == null || key.isEmpty()) throw e;
            // This fixed route supports both the login cookie and the saved Gateway key.
            content = call(path, "GET", null, key, null, 0, null, limit);
        }
        return new String(content, StandardCharsets.UTF_8);
    }

    byte[] download(String path, int max) throws Exception {
        validateDownload(path);
        return call(path, "GET", null, null, null, 0, null, max);
    }

    interface ApkProgress {
        void onProgress(long downloaded, long total);
    }

    @SuppressWarnings("deprecation")
    void verifyApk(android.content.pm.PackageManager manager,File file,long code) throws Exception {
        boolean modern=android.os.Build.VERSION.SDK_INT>=28;
        android.content.pm.PackageInfo apk=manager.getPackageArchiveInfo(file.getAbsolutePath(), modern
                ? android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES : android.content.pm.PackageManager.GET_SIGNATURES);
        if (apk==null || !AndroidReleases.APP.equals(apk.packageName)
                || (modern ? apk.getLongVersionCode() : apk.versionCode)!=code)
            throw new SecurityException("설치 파일의 앱 또는 버전이 일치하지 않습니다.");
        android.content.pm.Signature[] signers=modern && apk.signingInfo!=null
                ? apk.signingInfo.getApkContentsSigners() : apk.signatures;
        if (signers==null || signers.length!=1) throw new SecurityException("설치 파일 서명을 확인할 수 없습니다.");
        byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(signers[0].toByteArray());
        StringBuilder cert=new StringBuilder();
        for (byte b:hash) cert.append(String.format(Locale.ROOT,"%02x",b & 255));
        if (!cert.toString().equals("14c291a0af307ef73dcd3a9f59b75b02dc14f4d04f3225e5301f82d9626493bf"))
            throw new SecurityException("설치 파일의 서명이 일치하지 않습니다.");
    }

    String githubJson(String url,int limit) throws IOException {
        if (closed) throw new InterruptedIOException();
        return AndroidReleases.read(url,limit,connections);
    }

    JSONObject androidUpdateInfo() throws Exception {
        try {
            return AndroidReleases.latest(this::githubJson);
        } catch (javax.net.ssl.SSLException invalid) {
            throw invalid;
        } catch (IOException unavailable) {
            if (closed) throw unavailable;
            JSONObject info=get("/v1/android/update");
            // Never allow a fallback manifest to redirect the authenticated download.
            info.put("download_path",AndroidReleases.FALLBACK);
            return info;
        }
    }

    String downloadApk(String path, File destination, ApkProgress progress) throws Exception {
        if (closed) throw new InterruptedIOException();
        if (path.startsWith(AndroidReleases.BASE)) {
            try {
                return githubApk(path,destination,progress);
            } catch (javax.net.ssl.SSLException invalid) {
                throw invalid;
            } catch (IOException unavailable) {
                if (closed) throw unavailable;
                // AppUpdater still verifies the original GitHub size, hash, package and signer.
                path=AndroidReleases.FALLBACK;
            }
        }
        if (!AndroidReleases.FALLBACK.equals(path)) throw new SecurityException();
        return gatewayApk(destination,progress);
    }

    String githubApk(String path, File destination, ApkProgress progress) throws Exception {
        return streamApk(AndroidReleases.open(path,connections),destination,progress);
    }

    String gatewayApk(File destination, ApkProgress progress) throws Exception {
        HttpsURLConnection c=openConnection(new URL(origin+AndroidReleases.FALLBACK));
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        c.setConnectTimeout(15000);
        MobileTask.prove(c,"GET");
        c.setReadTimeout(120000);
        c.setRequestMethod("GET");
        c.setRequestProperty("Origin", origin);
        c.setRequestProperty("X-Chat-Client", "web");
        c.setRequestProperty("Accept", "application/vnd.android.package-archive, */*");
        if (cookie != null) c.setRequestProperty("Cookie", cookie);
        connections.add(c);
        return streamApk(c,destination,progress);
    }

    private String streamApk(HttpsURLConnection c,File destination,ApkProgress progress) throws Exception {
        try {
            if (closed) throw new InterruptedIOException();
            int status = c.getResponseCode();
            if (status < 200 || status >= 300) {
                JSONObject error = obj();
                try {
                    error =
                            child(
                                    new JSONObject(
                                            new String(
                                                    read(c.getErrorStream(), 65536),
                                                    StandardCharsets.UTF_8)),
                                    "error");
                } catch (Exception ignored) {
                }
                throw new Failure(status, error, Math.min(60, c.getHeaderFieldInt("Retry-After", 0)));
            }
            long expected = c.getContentLengthLong();
            java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-256");
            long written = 0;
            byte[] buffer = new byte[32768];
            try (InputStream source = c.getInputStream();
                    FileOutputStream out = new FileOutputStream(destination)) {
                int n;
                while ((n = source.read(buffer)) != -1) {
                    if (closed) throw new InterruptedIOException();
                    if (written+n>AndroidReleases.MAX_BYTES) throw new SecurityException();
                    out.write(buffer, 0, n);
                    digest.update(buffer, 0, n);
                    written += n;
                    if (progress != null) progress.onProgress(written, expected);
                }
                out.flush();
            }
            if (written <= 0 || (expected >= 0 && expected != written))
                throw new IOException("업데이트 파일 다운로드가 중단됐습니다.");
            StringBuilder hex = new StringBuilder(64);
            for (byte b : digest.digest()) hex.append(String.format(Locale.ROOT, "%02x", b & 255));
            return hex.toString();
        } finally {
            connections.remove(c);
            c.disconnect();
        }
    }

    private void validateDownload(String path) throws IOException {
        if (path.matches(TURN + "/artifacts/[0-9]+[?]save_theme=(light|dark)")) return;
        if (!path.matches(
                "/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}/(artifacts/[0-9]+|images/(assistant|user)/[0-9]+|uploads/[0-9]+)(\\?(preview=true(&thumb=true)?|original_image=true|thumb=true))?|/v1/settings/general/runner/download/[a-f0-9]{32}|/v1/skills/export[?]skill_id=[a-zA-Z0-9_-]+&revision=[0-9]+&backup=(true|false)|/conversions/update[.]md|/v1/android/update/apk"))
            throw new IOException("올바른 첨부 주소가 아닙니다.");
    }

    static final String TURN = "/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}";

    static boolean artifact(String path) {
        return path != null && path.matches(TURN + "/artifacts/[0-9]+");
    }

    // The renderer and the decoder never receive a Gateway cookie or choose a destination.
    HttpsURLConnection openConnection(URL url) throws IOException {
        return (HttpsURLConnection) url.openConnection();
    }

    final class Preview implements Closeable {
        private volatile HttpsURLConnection connection;
        private volatile boolean cancelled;
        long length = -1;

        InputStream open(String path, String kind, long start, long requested) throws IOException {
            if (!artifact(path) || !kind.matches("html|live|video|audio") || start < 0)
                throw new IOException("잘못된 미리보기 주소입니다.");
            boolean live = kind.equals("live"), html = kind.equals("html");
            HttpsURLConnection c =
                    openConnection(new URL(origin + path + (live ? "/live" : "?preview=true")));
            connections.add(c);
            connection = c;
            if (closed || cancelled) {
                close();
                throw new InterruptedIOException();
            }
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setConnectTimeout(10000);
            MobileTask.prove(c,live ? "POST":"GET");
            c.setReadTimeout(live ? 16000 : 45000);
            c.setRequestMethod(live ? "POST" : "GET");
            c.setRequestProperty("Origin", origin);
            c.setRequestProperty("X-Chat-Client", "web");
            if (cookie != null) c.setRequestProperty("Cookie", cookie);
            if (html) c.setRequestProperty("Sec-Fetch-Dest", "iframe");
            if (!live && !html) {
                c.setRequestProperty("Accept-Encoding", "identity");
                c.setRequestProperty(
                        "Range",
                        "bytes="
                                + start
                                + "-"
                                + (requested > 0
                                        ? Long.toString(Math.addExact(start, requested - 1))
                                        : ""));
            }
            int status = c.getResponseCode();
            if (status != 200 && status != 206) {
                JSONObject err = obj();
                try {
                    err =
                            child(
                                    new JSONObject(
                                            new String(
                                                    read(c.getErrorStream(), 65536),
                                                    StandardCharsets.UTF_8)),
                                    "error");
                } catch (Exception ignored) {
                }
                throw new Failure(status, err, 0);
            }
            String mime =
                    String.valueOf(c.getContentType())
                            .split(";")[0]
                            .trim()
                            .toLowerCase(Locale.ROOT);
            if (!(html
                    ? mime.equals("text/html")
                    : live
                            ? mime.equals("text/plain")
                            : mime.startsWith(kind + "/")
                                    || kind.equals("audio") && mime.equals("application/ogg")))
                throw new IOException("지원하지 않는 미리보기 형식입니다.");
            if (start > 0 && status != 206
                    || status == 206
                            && !String.valueOf(c.getHeaderField("Content-Range"))
                                    .startsWith("bytes " + start + "-"))
                throw new IOException("요청한 재생 구간을 확인할 수 없습니다.");
            length = c.getContentLengthLong();
            return c.getInputStream();
        }

        public void close() {
            cancelled = true;
            HttpsURLConnection c = connection;
            if (c != null && connections.remove(c)) c.disconnect();
        }
    }

    byte[] html(String path) throws IOException {
        try (Preview p = new Preview()) {
            return read(p.open(path, "html", 0, -1), 4 * 1024 * 1024);
        }
    }

    void events(String path, long cursor, EventStream.Sink sink) throws Exception {
        call(path + "/events?work=true", "GET", null, null, null, cursor, sink, 0);
    }

    void reports(String path, EventStream.Sink sink) throws Exception {
        call(path + "/progress", "GET", null, null, null, 0, sink, 0);
    }

    static byte[] read(InputStream in, int max) throws IOException {
        try (InputStream stream = in;
                ByteArrayOutputStream result = new ByteArrayOutputStream()) {
            byte[] b = new byte[16384];
            int n;
            while ((n = stream.read(b)) != -1) {
                if (result.size() + n > max) throw new IOException("파일 또는 응답이 허용 크기를 초과합니다.");
                result.write(b, 0, n);
            }
            return result.toByteArray();
        }
    }

    JSONObject consent(String path, JSONObject body, String nonce, String choice) throws Exception {
        return new JSONObject(
                new String(
                        call(path, "POST", body, null, null, 0, null, 0, nonce, choice),
                        StandardCharsets.UTF_8));
    }

    private byte[] call(
            String path,
            String method,
            Object body,
            String bearer,
            String key,
            long cursor,
            EventStream.Sink sink,
            int max)
            throws Exception {
        return call(path, method, body, bearer, key, cursor, sink, max, null, null);
    }

    private byte[] call(
            String path,
            String method,
            Object body,
            String bearer,
            String key,
            long cursor,
            EventStream.Sink sink,
            int max,
            String nonce,
            String choice)
            throws Exception {
        return call(path, method, body, bearer, key, cursor, sink, max, nonce, choice, null);
    }

    private byte[] call(
            String path,
            String method,
            Object body,
            String bearer,
            String key,
            long cursor,
            EventStream.Sink sink,
            int max,
            String nonce,
            String choice,
            OutputStream destination)
            throws Exception {
        if (closed
                || !path.startsWith("/")
                || path.startsWith("//")
                || path.contains("..")
                || path.contains("\\")) throw new IOException("요청이 만료됐습니다.");
        URL url = new URL(origin + path);
        HttpsURLConnection c = openConnection(url);
        connections.add(c);
        try {
            if (closed) throw new InterruptedIOException();
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setConnectTimeout(10000);
            c.setReadTimeout((path.endsWith("/runner/maintenance") || path.endsWith("/mobile")) ? 180000 : sink == null ? 30000 : 45000);
            c.setRequestMethod(method);
            MobileTask.prove(c,method);
            c.setRequestProperty("Origin", origin);
            c.setRequestProperty("X-Chat-Client", "web");
            c.setRequestProperty("X-Marui-Client", "android-native");
            c.setRequestProperty(
                    "Accept",
                    sink != null ? "text/event-stream" : max > 0 ? "*/*" : "application/json");
            if (nonce != null) {
                c.setRequestProperty("X-Tool-Consent", nonce);
                c.setRequestProperty("X-Tool-Decision", choice);
            }
            if (cursor > 0) c.setRequestProperty("Last-Event-ID", Long.toString(cursor));
            if (bearer != null) c.setRequestProperty("Authorization", "Bearer " + bearer);
            else if (cookie != null) c.setRequestProperty("Cookie", cookie);
            if (key != null) c.setRequestProperty("Idempotency-Key", key);
            if (body instanceof Media.Upload upload) {
                upload.send(c);
            } else if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                if (bytes.length > 72 * 1024 * 1024) throw new IOException("첨부 파일을 나누어 보내세요.");
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(bytes.length);
                c.setRequestProperty("Content-Type", "application/json");
                try (OutputStream out = c.getOutputStream()) {
                    out.write(bytes);
                }
            }
            int status = c.getResponseCode();
            if (status < 200 || status >= 300) {
                JSONObject error = obj();
                try {
                    error =
                            child(
                                    new JSONObject(
                                            new String(
                                                    read(c.getErrorStream(), 1024 * 1024),
                                                    StandardCharsets.UTF_8)),
                                    "error");
                } catch (Exception ignored) {
                }
                throw new Failure(
                        status, error, Math.min(60, c.getHeaderFieldInt("Retry-After", 0)));
            }
            boolean adminLogin = path.equals("/v1/admin/login") && method.equals("POST");
            if (bearer != null || adminLogin)
                for (Map.Entry<String, List<String>> h : c.getHeaderFields().entrySet()) {
                    if ("Set-Cookie".equalsIgnoreCase(h.getKey()))
                        for (String value : h.getValue())
                            if (value.startsWith(adminLogin ? "__Host-llm-admin=" : "__Host-llm-chat="))
                                cookie = value.split(";", 2)[0];
                }
            if (destination != null) {
                try (InputStream source = c.getInputStream()) {
                    long expected = c.getContentLengthLong();
                    long written = Media.copy(source, destination, Long.MAX_VALUE);
                    if (expected >= 0 && expected != written)
                        throw new IOException("다운로드가 중단됐습니다.");
                }
                return null;
            }
            if (sink != null) {
                try (BufferedReader input =
                        new BufferedReader(
                                new InputStreamReader(
                                        c.getInputStream(), StandardCharsets.UTF_8))) {
                    EventStream.read(input, cursor, sink);
                }
                return null;
            }
            return read(c.getInputStream(), max > 0 ? max : 64 * 1024 * 1024);
        } finally {
            connections.remove(c);
            c.disconnect();
        }
    }
}
