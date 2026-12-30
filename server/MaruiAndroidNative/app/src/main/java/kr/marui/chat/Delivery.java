package kr.marui.chat;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.widget.Toast;
import androidx.work.*;
import com.google.android.gms.tasks.Tasks;
import com.google.firebase.FirebaseApp;
import com.google.firebase.messaging.FirebaseMessaging;
import org.json.*;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.*;
import javax.net.ssl.HttpsURLConnection;

/** Only the authenticated inbox supplies notification content or navigation. */
final class Delivery {
    static final String MESSAGES = "marui.messages", SILENT = "marui.silent";
    private static final ExecutorService network = Executors.newSingleThreadExecutor();

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("message_delivery", Context.MODE_PRIVATE);
    }

    static String id(Context c) {
        return prefs(c).getString("installation", "");
    }

    static boolean current(Context c, String id) {
        return !id.isEmpty() && id.equals(id(c)) && MessageService.enabled(c);
    }

    static boolean registered(Context c) {
        return prefs(c).getBoolean("fcm", false);
    }

    static String status(Context c) {
        if (!MessageService.enabled(c)) return "꺼짐";
        if (registered(c)) return "Google FCM 등록됨";
        return "서버 주기 조회 중 · " + prefs(c).getString("reason", "FCM 연결 확인 중");
    }

    static void start(Context c) {
        SharedPreferences p = prefs(c);
        if (id(c).isEmpty()) p.edit().putString("installation",
                UUID.randomUUID().toString().replace("-", "")).apply();
        p.edit().putBoolean("enabled", true).apply();
        if (FirebaseApp.getApps(c).isEmpty()) {
            p.edit().putBoolean("fcm", false).putString("reason", "Firebase 미설정").apply();
        } else {
            DeliveryWorker.schedule(c, true);
        }
        if (!registered(c)) c.startForegroundService(new Intent(c, MessageService.class));
    }

    static void disable(Context c) {
        String id = id(c);
        prefs(c).edit().clear().apply();
        if (id.isEmpty()) return;
        WorkManager.getInstance(c).cancelAllWorkByTag(id);
        try {
            GatewayKeyStore.Login credential = new GatewayKeyStore(c).read();
            if (credential != null) network.execute(() -> {
                try { post(credential, "disable", id); } catch (Exception ignored) {}
            });
        } catch (Exception ignored) {}
    }

    private static JSONObject post(GatewayKeyStore.Login credential, String path, String id) throws Exception {
        return request(credential, "android/" + path, "POST", new JSONObject().put("installation", id));
    }

    private static JSONObject request(GatewayKeyStore.Login credential, String path, String method, JSONObject body) throws Exception {
        if (credential == null) throw new SecurityException();
        HttpsURLConnection conn = (HttpsURLConnection) new URL(credential.origin + Gateway.A + "/" + path).openConnection();
        try {
            conn.setInstanceFollowRedirects(false);
            conn.setUseCaches(false);
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(20000);
            conn.setRequestMethod(method);
            conn.setRequestProperty("Authorization", "Bearer " + credential.key);
            if (body != null) {
                conn.setDoOutput(true);
                conn.setRequestProperty("Content-Type", "application/json");
                try (OutputStream out = conn.getOutputStream()) {
                    out.write(body.toString().getBytes(StandardCharsets.UTF_8));
                }
            }
            int status = conn.getResponseCode();
            if (status == 401 || status == 403) throw new SecurityException();
            if (status == 404) throw new FileNotFoundException();
            if (status != 200) throw new IOException("HTTP " + status);
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    conn.getInputStream(), StandardCharsets.UTF_8))) {
                StringBuilder text = new StringBuilder();
                String line;
                while ((line = reader.readLine()) != null) text.append(line);
                return new JSONObject(text.toString());
            }
        } finally { conn.disconnect(); }
    }

    static void register(Context c, String id, GatewayKeyStore.Login credential) throws Exception {
        String token = Tasks.await(FirebaseMessaging.getInstance().getToken(), 20, TimeUnit.SECONDS);
        if (!current(c, id)) return;
        JSONObject device = new JSONObject().put("installation", id).put("token", token)
                .put("project", FirebaseApp.getInstance().getOptions().getProjectId())
                .put("package", c.getPackageName());
        JSONObject response = request(credential, "android/device", "PUT", device);
        if (!current(c, id)) {
            post(credential, "disable", id);
            return;
        }
        if (!"registered".equals(response.optString("status"))) {
            String reason = switch (response.optString("status")) {
                case "unconfigured" -> "서버 FCM 미설정";
                case "project_mismatch" -> "Firebase 프로젝트 불일치";
                default -> "FCM 등록 실패";
            };
            prefs(c).edit().putString("reason", reason).putBoolean("fcm", false).apply();
            if ("unconfigured".equals(response.optString("status"))) return;
            throw new IOException(reason);
        }
        prefs(c).edit().putBoolean("fcm", true).remove("legacy_until").remove("reason").apply();
        c.stopService(new Intent(c, MessageService.class));
    }

    interface Inbox {
        JSONObject read(String path) throws Exception;
    }

    static void sync(Context c, String id, GatewayKeyStore.Login credential) throws Exception {
        drain(c, id, path -> request(credential, path, "GET", null));
    }

    static synchronized void drain(Context c, String id, Inbox inbox) throws Exception {
        // An app update can arrive before the Gateway update. The two feeds have independent IDs.
        boolean legacy = prefs(c).getLong("legacy_until", 0) > System.currentTimeMillis();
        while (current(c,id)) {
            String field = legacy ? "cursor" : "android_cursor";
            long cursor = prefs(c).getLong(field, -1);
            String feed = legacy ? "notifications" : "android/notifications";
            JSONObject page;
            try {
                page = inbox.read(feed + (cursor < 0 ? "" : "?after=" + cursor));
            } catch (FileNotFoundException missing) {
                if (legacy || !current(c,id)) throw missing;
                legacy = true;
                prefs(c).edit().putLong("legacy_until", System.currentTimeMillis()+300000)
                        .putString("reason", "서버 업데이트 대기").putBoolean("fcm", false).apply();
                continue;
            }
            if (!current(c,id)) return;
            JSONArray data = page.getJSONArray("data");
            for (int i = 0; i < data.length(); i++) {
                JSONObject item = data.getJSONObject(i);
                show(c, id, item.getString("id"), item.optString("result", item.getString("session")),
                        item.getString("body"), item.getBoolean("sound"));
            }
            if (!current(c,id)) return;
            prefs(c).edit().putLong(field, page.getLong("cursor")).apply();
            if (!page.optBoolean("more", legacy && data.length() == 50)) return;
        }
    }

    static PendingIntent open(Context c, String session) {
        return open(c,session,null);
    }

    private static PendingIntent open(Context c, String session, String task) {
        Intent intent = new Intent(c, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        String chatUrl = new GatewayKeyStore(c).lastOrigin() + "/conversions";
        if (session != null) {
            String field = session.matches("turn_[a-f0-9]{32}") ? "result" : "session";
            intent.setData(Uri.parse(chatUrl + "?" + field + "=" + session));
            intent.putExtra(field, session);
        }
        if (task!=null) {
            intent.setData(Uri.parse(chatUrl).buildUpon().appendQueryParameter("mobile",task).build());
            intent.putExtra("mobile",task);
        }
        return PendingIntent.getActivity(c, 0, intent, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    @android.annotation.SuppressLint("MissingPermission")
    static void show(Context c, String id, String tag, String session, String body, boolean sound) {
        NotificationManager manager = c.getSystemService(NotificationManager.class);
        if (!current(c,id) || !manager.areNotificationsEnabled()) return;
        manager.createNotificationChannel(new NotificationChannel(MESSAGES, "일정 및 도구 알림",
                NotificationManager.IMPORTANCE_DEFAULT));
        manager.createNotificationChannel(new NotificationChannel(SILENT, "무음 메시지",
                NotificationManager.IMPORTANCE_LOW));
        Notification n = new Notification.Builder(c, sound ? MESSAGES : SILENT)
                .setSmallIcon(R.drawable.ic_message)
                .setLargeIcon(android.graphics.drawable.Icon.createWithResource(c, AppIcons.largeNotificationIcon(c)))
                .setContentTitle("Marui")
                .setContentText(body).setCategory(Notification.CATEGORY_MESSAGE)
                .setVisibility(Notification.VISIBILITY_PRIVATE).setOnlyAlertOnce(true)
                .setAutoCancel(true).setContentIntent(open(c,session,tag!=null && tag.startsWith("mobile-")?tag.substring(7):null)).build();
        if (current(c,id)) manager.notify(tag, 1, n);
    }

    static void test(Activity a) {
        String id = id(a);
        network.execute(() -> {
            String status = "";
            try {
                if (current(a,id) && registered(a))
                    status = post(new GatewayKeyStore(a).read(), "test", id).optString("status");
            } catch (Exception ignored) {}
            String result = "accepted".equals(status) ? "FCM이 접수했습니다. 알림 창에서 수신을 확인하세요."
                    : "FCM 등록과 서버 연결을 확인하세요.";
            a.runOnUiThread(() -> {
                if (!a.isDestroyed()) Toast.makeText(a, result, Toast.LENGTH_LONG).show();
            });
        });
    }
}
