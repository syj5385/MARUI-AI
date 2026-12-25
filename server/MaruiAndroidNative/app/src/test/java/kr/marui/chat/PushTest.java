package kr.marui.chat;

import static org.junit.Assert.*;
import android.app.*;
import android.content.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import com.google.firebase.messaging.RemoteMessage;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class PushTest {
    @Test public void legacyCursorSurvivesServerUpgrade() throws Exception {
        Context c = RuntimeEnvironment.getApplication();
        Delivery.prefs(c).edit().clear().putBoolean("enabled",true).putString("installation","phone")
                .putLong("cursor",10).putLong("android_cursor",20).apply();
        java.util.List<String> paths = new java.util.ArrayList<>();
        Delivery.drain(c,"phone",path -> {
            paths.add(path);
            if (path.startsWith("android/")) throw new java.io.FileNotFoundException();
            return new org.json.JSONObject("{\"cursor\":11,\"data\":[]}");
        });
        assertEquals(java.util.Arrays.asList("android/notifications?after=20","notifications?after=10"),paths);
        assertEquals(11,Delivery.prefs(c).getLong("cursor",0));
        Delivery.prefs(c).edit().remove("legacy_until").apply();
        Delivery.drain(c,"phone",path -> {
            assertEquals("android/notifications?after=20",path);
            return new org.json.JSONObject("{\"cursor\":21,\"data\":[]}");
        });
        assertEquals(21,Delivery.prefs(c).getLong("android_cursor",0));
        Delivery.prefs(c).edit().clear().apply();
    }

    @Test public void chatAlertOpensTheOriginatingConversation() throws Exception {
        Context app = RuntimeEnvironment.getApplication();
        NotificationManager manager = app.getSystemService(NotificationManager.class);
        manager.cancelAll();
        String sid = "sess_0123456789abcdef0123456789abcdef";
        Delivery.prefs(app).edit().clear().putString("installation","phone").putBoolean("enabled",true)
                .putLong("android_cursor",12).apply();
        org.json.JSONObject alert = new org.json.JSONObject().put("id","13").put("session",sid)
                .put("body","현관 감지 · 사람을 확인했습니다.").put("sound",false);
        Delivery.drain(app,"phone",path -> {
            assertEquals("android/notifications?after=12",path);
            return new org.json.JSONObject().put("cursor",13).put("data",new org.json.JSONArray().put(alert));
        });
        assertEquals(1,manager.getActiveNotifications().length);
        Notification n = manager.getActiveNotifications()[0].getNotification();
        assertEquals("현관 감지 · 사람을 확인했습니다.",n.extras.getString(Notification.EXTRA_TEXT));
        assertEquals("marui.silent",n.getChannelId());
        assertEquals(sid,Shadows.shadowOf(n.contentIntent).getSavedIntent().getStringExtra("session"));
        assertEquals(13,Delivery.prefs(app).getLong("android_cursor",0));
        manager.cancelAll();
        Delivery.prefs(app).edit().clear().apply();
    }

    private static void assertCatIcons(Notification notification) {
        assertEquals(R.drawable.ic_message, notification.getSmallIcon().getResId());
        assertEquals(R.drawable.notification_cats, notification.getLargeIcon().getResId());
    }

    @Test public void notificationsAreBoundToInstallation() {
        Context app = RuntimeEnvironment.getApplication();
        NotificationManager manager = app.getSystemService(NotificationManager.class);
        manager.cancelAll();
        PushService service = Robolectric.buildService(PushService.class).create().get();
        Delivery.prefs(app).edit().putString("installation","myphone").putBoolean("enabled",true).apply();
        assertTrue(Delivery.status(app).contains("주기 조회"));
        RemoteMessage test = new RemoteMessage.Builder("test").addData("kind","test")
                .addData("installation","myphone").addData("body","untrusted").build();
        service.onMessageReceived(new RemoteMessage.Builder("test").addData("kind","test")
                .addData("installation","other").build());
        assertEquals(0,manager.getActiveNotifications().length);
        Delivery.prefs(app).edit().putBoolean("fcm",true).apply();
        assertTrue(Delivery.status(app).contains("FCM"));
        service.onMessageReceived(test);
        service.onMessageReceived(test);
        assertEquals(1,manager.getActiveNotifications().length);
        Notification n = manager.getActiveNotifications()[0].getNotification();
        assertCatIcons(n);
        assertEquals("FCM 테스트 알림을 받았습니다.",n.extras.getString(Notification.EXTRA_TEXT));
        manager.cancelAll();
        String sid = "sess_0123456789abcdef0123456789abcdef";
        Delivery.show(app,"myphone","1",sid,"message",false);
        n = manager.getActiveNotifications()[0].getNotification();
        assertCatIcons(n);
        assertEquals("marui.silent",n.getChannelId());
        assertEquals(sid,Shadows.shadowOf(n.contentIntent).getSavedIntent().getStringExtra("session"));
        Delivery.prefs(app).edit().clear().apply();
        manager.cancelAll();
        service.onMessageReceived(test);
        assertEquals(0,manager.getActiveNotifications().length);
    }

    @Test public void notificationSmallIconResolvesForLightAndDarkTheme() {
        Context app = RuntimeEnvironment.getApplication();
        android.content.res.Configuration lightCfg = new android.content.res.Configuration(app.getResources().getConfiguration());
        lightCfg.uiMode = (lightCfg.uiMode & ~android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                | android.content.res.Configuration.UI_MODE_NIGHT_NO;
        android.graphics.drawable.Drawable lightIcon = app.createConfigurationContext(lightCfg).getDrawable(R.drawable.ic_message);
        assertNotNull(lightIcon);

        android.content.res.Configuration darkCfg = new android.content.res.Configuration(app.getResources().getConfiguration());
        darkCfg.uiMode = (darkCfg.uiMode & ~android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                | android.content.res.Configuration.UI_MODE_NIGHT_YES;
        android.graphics.drawable.Drawable darkIcon = app.createConfigurationContext(darkCfg).getDrawable(R.drawable.ic_message);
        assertNotNull(darkIcon);
    }
}
