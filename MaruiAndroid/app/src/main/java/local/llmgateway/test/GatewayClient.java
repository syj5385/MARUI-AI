package local.llmgateway.test;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URL;
import java.net.URLDecoder;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

final class GatewayClient {
    static final String HOST = "58.232.206.129";
    static final int PORT = 5447;
    static final String ORIGIN = "https://" + HOST + ":" + PORT;
    static final String CHAT_URL = ORIGIN + "/conversions";
    static final String KEYS_URL = ORIGIN + "/keys";
    static final String CHAT_COOKIE = "__Host-llm-chat";
    static final String LOGIN_PATH = "/v1/browser/login";
    static final String LOGOUT_PATH = "/v1/browser/logout";
    static final Pattern REPLY_IMAGE_PATH = Pattern.compile(
            "/v1/sessions/sess_[0-9a-f]{32}/turns/turn_([0-9a-f]{8})[0-9a-f]{24}/images/assistant/([0-3])");
    static final Pattern ARTIFACT_PATH = Pattern.compile(
            "/v1/sessions/sess_[0-9a-f]{32}/turns/turn_[0-9a-f]{32}/artifacts/[0-9]+|/v1/settings/general/runner/download/[0-9a-f]{32}");
    private static final int IMAGE_LIMIT = 8 * 1024 * 1024;
    private static final int IMAGE_ATTACHMENT_LIMIT = 16 * 1024 * 1024;

    private GatewayClient() {}

    static String login(String key, String previousCookie) throws IOException {
        HttpsURLConnection connection = (HttpsURLConnection) new URL(ORIGIN + LOGIN_PATH).openConnection();
        try {
            connection.setRequestMethod("POST");
            connection.setConnectTimeout(8_000);
            connection.setReadTimeout(12_000);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Authorization", "Bearer " + key);
            connection.setRequestProperty("Origin", ORIGIN);
            connection.setRequestProperty("Accept", "application/json");
            if (previousCookie != null) connection.setRequestProperty("Cookie", previousCookie);
            int status = connection.getResponseCode();
            if (status != 200) throw new HttpFailure(status);
            for (Map.Entry<String, List<String>> field : connection.getHeaderFields().entrySet()) {
                if (!"Set-Cookie".equalsIgnoreCase(field.getKey())) continue;
                for (String cookie : field.getValue()) {
                    if (cookie.startsWith(CHAT_COOKIE + "=")) return cookie;
                }
            }
            throw new IOException("Gateway did not return a chat session");
        } finally {
            connection.disconnect();
        }
    }

    record ChatImage(String name, String mime, byte[] data) {}
    record ChatArtifact(String name, InputStream input, long expected) {
        void save(OutputStream output) throws IOException {
            byte[] buffer = new byte[65536];
            long total = 0;
            int count;
            while ((count = input.read(buffer)) != -1) {
                output.write(buffer, 0, count);
                total += count;
            }
            if (expected >= 0 && total != expected) throw new IOException("Incomplete download");
        }
    }

    interface ArtifactSink {
        void save(ChatArtifact file) throws IOException;
    }

    static void fetchArtifact(String path, String cookie, boolean image, ArtifactSink sink) throws IOException {
        if (!ARTIFACT_PATH.matcher(path).matches() || cookie == null) throw new IOException("Invalid file request");
        HttpsURLConnection connection = (HttpsURLConnection) new URL(ORIGIN + path + (image ? "?original_image=true" : "")).openConnection();
        try {
            connection.setConnectTimeout(8_000);
            connection.setReadTimeout(12_000);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-Chat-Client", "web");
            int status = connection.getResponseCode();
            if (status != 200) throw new HttpFailure(status);
            String disposition = connection.getHeaderField("Content-Disposition");
            String prefix = "attachment; filename*=UTF-8''";
            if (disposition == null || !disposition.startsWith(prefix)) throw new IOException("Missing file name");
            String name = URLDecoder.decode(disposition.substring(prefix.length()), "UTF-8");
            if (name.trim().isEmpty() || name.codePointCount(0, name.length()) > 180 || name.startsWith(".") || name.contains("/")
                    || name.contains("\\") || name.contains(":") || name.chars().anyMatch(Character::isISOControl)) {
                throw new IOException("Invalid file name");
            }
            try (InputStream input = connection.getInputStream()) {
                sink.save(new ChatArtifact(name, input, connection.getContentLengthLong()));
            }
        } catch (IllegalArgumentException error) {
            throw new IOException("Invalid file name encoding", error);
        } finally {
            connection.disconnect();
        }
    }

    static ChatImage fetchImage(String path, String cookie) throws IOException {
        if (ARTIFACT_PATH.matcher(path).matches()) {
            ChatImage[] result = new ChatImage[1];
            fetchArtifact(path, cookie, true, artifact -> {
                String mime = imageMime(artifact.name());
                if (mime == null) throw new IOException("Unsupported image type");
                ByteArrayOutputStream output = new ByteArrayOutputStream();
                byte[] buffer = new byte[16384];
                int count;
                while ((count = artifact.input().read(buffer)) != -1) {
                    if (output.size() + count > IMAGE_ATTACHMENT_LIMIT) throw new IOException("Image too large");
                    output.write(buffer, 0, count);
                }
                result[0] = new ChatImage(artifact.name(), mime, output.toByteArray());
            });
            return result[0];
        }
        var match = REPLY_IMAGE_PATH.matcher(path);
        if (!match.matches() || cookie == null) throw new IOException("Invalid image request");
        HttpsURLConnection connection = (HttpsURLConnection) new URL(ORIGIN + path).openConnection();
        try {
            connection.setConnectTimeout(8_000);
            connection.setReadTimeout(12_000);
            connection.setInstanceFollowRedirects(false);
            connection.setRequestProperty("Cookie", cookie);
            connection.setRequestProperty("X-Chat-Client", "web");
            int status = connection.getResponseCode();
            if (status != 200) throw new HttpFailure(status);
            String mime = connection.getContentType();
            if (mime == null) throw new IOException("Missing image type");
            String extension = switch (mime) {
                case "image/jpeg" -> "jpg";
                case "image/png" -> "png";
                case "image/gif" -> "gif";
                case "image/webp" -> "webp";
                default -> throw new IOException("Unsupported image type");
            };
            try (InputStream input = connection.getInputStream(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[16_384];
                int size;
                while ((size = input.read(buffer)) != -1) {
                    if (output.size() + size > IMAGE_LIMIT) throw new IOException("Image exceeds size limit");
                    output.write(buffer, 0, size);
                }
                String name = "marui-" + match.group(1) + "-" + (Integer.parseInt(match.group(2)) + 1) + "." + extension;
                return new ChatImage(name, mime, output.toByteArray());
            }
        } finally {
            connection.disconnect();
        }
    }

    static String imageMime(String name) {
        int dot = name.lastIndexOf('.');
        if (dot <= 0) return null;
        return switch (name.substring(dot + 1).toLowerCase(java.util.Locale.ROOT)) {
            case "jpg", "jpeg" -> "image/jpeg";
            case "png", "gif", "webp", "heic", "heif" -> "image/" + name.substring(dot + 1).toLowerCase(java.util.Locale.ROOT);
            default -> null;
        };
    }

    static final class HttpFailure extends IOException {
        final int status;

        HttpFailure(int status) {
            super("HTTP " + status);
            this.status = status;
        }
    }
}
