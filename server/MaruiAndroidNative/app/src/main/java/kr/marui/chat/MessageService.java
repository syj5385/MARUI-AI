package kr.marui.chat;

import android.app.*;
import android.content.*;
import android.os.IBinder;
import java.util.concurrent.*;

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
        Delivery.disable(c);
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
        Delivery.start(c);
    }

    private Notification status(String text) {
        return new Notification.Builder(this, CONNECTION)
                .setSmallIcon(R.drawable.ic_message)
                .setContentTitle("Marui")
                .setContentText(text)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setContentIntent(Delivery.open(this,null))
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

    private void receive() {
        String id = Delivery.id(this);
        if (closed || !Delivery.current(this,id) || Delivery.registered(this)) {
            stopSelf();
            return;
        }
        int delay = 20;
        try {
            if (!notifications.areNotificationsEnabled()) throw new SecurityException();
            Delivery.sync(this, id, new GatewayKeyStore(this).read());
            if (closed || !Delivery.current(this,id) || Delivery.registered(this)) return;
            if (!connected) notifications.notify(STATUS, status("일정 및 도구 알림 수신 중"));
            connected = true;
            retry = 15;
        } catch (SecurityException unauthorized) {
            if (Delivery.current(this,id)) disable(this);
            return;
        } catch (Exception e) {
            if (closed || !Delivery.current(this,id)) return;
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
