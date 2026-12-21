package kr.marui.chat;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.IBinder;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

import javax.net.ssl.HttpsURLConnection;

/** Opt-in device receiver. It uses the stored Gateway key, never the chat login cookie. */
public final class MessageService extends Service {
    private static final String CONNECTION = "marui.receiver";
    private static final String MESSAGES = "marui.messages";
    private static final String SILENT = "marui.silent";
    private static final int STATUS = 41;
    private final ScheduledExecutorService worker = Executors.newSingleThreadScheduledExecutor();
    private volatile boolean closed;
    private int retry = 15;
    private boolean connected;
    private NotificationManager notifications;

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("message_delivery", MODE_PRIVATE);
    }

    static boolean enabled(Context c) {
        return prefs(c).getBoolean("enabled", false);
    }

    static void disable(Context c) {
        prefs(c).edit().clear().apply();
        c.stopService(new Intent(c, MessageService.class));
        NotificationManager manager = c.getSystemService(NotificationManager.class);
        for (android.service.notification.StatusBarNotification entry :
                manager.getActiveNotifications()) {
            String channel = entry.getNotification().getChannelId();
            if (MESSAGES.equals(channel) || SILENT.equals(channel))
                manager.cancel(entry.getTag(), entry.getId());
        }
    }

    static void start(Context c) {
        c.startForegroundService(new Intent(c, MessageService.class));
        prefs(c).edit().putBoolean("enabled", true).apply();
    }

    private PendingIntent open(String session) {
        Intent i =
                new Intent(this, MainActivity.class)
                        .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (session != null) {
            i.setData(Uri.parse(Gateway.CHAT_URL + "?session=" + session));
            i.putExtra("session", session);
        }
        return PendingIntent.getActivity(
                this, 0, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification status(String text) {
        return new Notification.Builder(this, CONNECTION)
                .setSmallIcon(R.drawable.ic_message)
                .setContentTitle("Marui")
                .setContentText(text)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setContentIntent(open(null))
                .build();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(
                new NotificationChannel(
                        CONNECTION, "메시지 수신 상태", NotificationManager.IMPORTANCE_LOW));
        notifications.createNotificationChannel(
                new NotificationChannel(
                        MESSAGES, "예약 및 AI 메시지", NotificationManager.IMPORTANCE_DEFAULT));
        notifications.createNotificationChannel(
                new NotificationChannel(SILENT, "무음 메시지", NotificationManager.IMPORTANCE_LOW));
        startForeground(STATUS, status("메시지 수신 연결 중"));
        worker.execute(this::receive);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        return START_STICKY;
    }

    private JSONObject fetch(String key, long cursor) throws Exception {
        String path =
                "/v1/sessions/automation/notifications" + (cursor < 0 ? "" : "?after=" + cursor);
        HttpsURLConnection conn =
                (HttpsURLConnection) new URL(Gateway.ORIGIN + path).openConnection();
        try {
            conn.setInstanceFollowRedirects(false);
            conn.setUseCaches(false);
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(12000);
            conn.setRequestProperty("Authorization", "Bearer " + key);
            int code = conn.getResponseCode();
            if (code == 401 || code == 403) return null;
            if (code != 200) throw new IOException("HTTP " + code);
            try (BufferedReader reader =
                    new BufferedReader(
                            new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                StringBuilder body = new StringBuilder();
                String line;
                while ((line = reader.readLine()) != null) body.append(line);
                return new JSONObject(body.toString());
            }
        } finally {
            conn.disconnect();
        }
    }

    private void receive() {
        if (closed) return;
        if (!enabled(this)) {
            stopSelf();
            return;
        }
        int delay = 20;
        try {
            String key = new GatewayKeyStore(this).read();
            if (key == null || !notifications.areNotificationsEnabled()) {
                disable(this);
                return;
            }
            long cursor = prefs(this).getLong("cursor", -1);
            JSONObject page = fetch(key, cursor);
            if (closed || !enabled(this)) return;
            if (page == null) {
                disable(this);
                return;
            }
            JSONArray data = page.getJSONArray("data");
            for (int i = 0; i < data.length(); i++) {
                JSONObject m = data.getJSONObject(i);
                if (closed || !enabled(this)) return;
                Notification n =
                        new Notification.Builder(this, m.getBoolean("sound") ? MESSAGES : SILENT)
                                .setSmallIcon(R.drawable.ic_message)
                                .setContentTitle("Marui")
                                .setContentText(m.getString("body"))
                                .setCategory(Notification.CATEGORY_MESSAGE)
                                .setVisibility(Notification.VISIBILITY_PRIVATE)
                                .setOnlyAlertOnce(true)
                                .setAutoCancel(true)
                                .setContentIntent(open(m.getString("session")))
                                .build();
                notifications.notify(m.getString("id"), 1, n);
            }
            if (closed || !enabled(this)) return;
            prefs(this).edit().putLong("cursor", page.getLong("cursor")).apply();
            if (!connected) notifications.notify(STATUS, status("예약 및 AI 메시지 수신 중"));
            connected = true;
            if (data.length() == 50) delay = 1;
            retry = 15;
        } catch (Exception e) {
            if (closed || !enabled(this)) return;
            if (retry == 15) notifications.notify(STATUS, status("연결을 다시 시도하고 있습니다."));
            connected = false;
            delay = retry;
            retry = Math.min(300, retry * 2);
        }
        if (!closed) worker.schedule(this::receive, delay, TimeUnit.SECONDS);
    }

    @Override
    public void onDestroy() {
        closed = true;
        worker.shutdownNow();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
