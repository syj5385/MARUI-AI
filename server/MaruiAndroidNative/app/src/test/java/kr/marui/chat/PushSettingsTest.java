package kr.marui.chat;

import static kr.marui.chat.ConversationTest.await;
import static kr.marui.chat.Json.obj;
import static org.junit.Assert.*;
import android.view.View;
import android.view.ViewGroup;
import android.widget.*;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class PushSettingsTest {
    static class Server extends ConversationTest.Fake {
        volatile JSONObject saved;
        @Override JSONObject request(String path,String method,Object body,String key) throws Exception {
            if (path.equals(S+"/demo/schedules") && body instanceof JSONObject) return saved = (JSONObject)body;
            if (path.equals(A+"/overview"))
                return obj("settings",obj("notify_schedule",true,"notify_direct",false,
                        "notify_ai",true,"notify_requested",true,"notify_tool",true,"notify_approval",true,
                        "push",true,"enabled",true,"chat",true,"missed","latest",
                        "retries",3,"retention",60,"sound",true,"preview",false,"failure",true,
                        "skip_open",true,"quiet",true,"quiet_start","23:00","quiet_end","07:00",
                        "exception",true));
            if (path.equals(A+"/settings?keep_web_push=true")) return saved = (JSONObject)body;
            return super.request(path,method,body,key);
        }
    }

    static View item(ViewGroup body, String title) {
        for (int i = 0; i < body.getChildCount(); i++) {
            View child = body.getChildAt(i);
            Object tag = child.getTag();
            if (child instanceof ViewGroup group
                    && ("card".equals(tag) || "card-list".equals(tag))) {
                View nested = item(group, title);
                if (nested != null) return nested;
                continue;
            }
            TextView label = child.findViewById(R.id.label);
            if (label != null && title.contentEquals(label.getText())) return child;
        }
        return null;
    }

    static Switch findSwitch(ViewGroup root, String desc) {
        for (int i = 0; i < root.getChildCount(); i++) {
            View child = root.getChildAt(i);
            if (child instanceof Switch sw && desc.contentEquals(sw.getContentDescription()))
                return sw;
            if (child instanceof ViewGroup group) {
                Switch nested = findSwitch(group, desc);
                if (nested != null) return nested;
            }
        }
        return null;
    }

    @Test public void newScheduleDefaultsToAlerts() throws Exception {
        saveSchedule(true);
    }

    @Test public void newScheduleAllowsOptOut() throws Exception {
        saveSchedule(false);
    }

    private void saveSchedule(boolean notify) throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Server server = new Server();
            a.api = server;
            a.connected = true;
            a.account = a.getSharedPreferences("prefs",0);
            new Automation(a.primary).edit("demo",null,null,null,()->{});
            LinearLayout body = a.dialogs.get(0).findViewById(R.id.body);
            await(() -> item(body,"예약 결과 알림")!=null);
            Dropdown choice=item(body,"예약 결과 알림").findViewById(R.id.dropdown);
            assertEquals("받기",choice.getSelectedItem());
            assertEquals(2,choice.getCount());
            LinearLayout actions=a.dialogs.get(0).findViewById(R.id.decisions);
            View save=actions.getChildAt(actions.getChildCount()-1);
            if (!notify) choice.setSelection(1);
            save.performClick();
            await(() -> server.saved!=null);
            assertEquals(notify,server.saved.getBoolean("notify"));
        }
    }

    @Test public void executionHasNoNotificationControls() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Server server = new Server();
            a.api = server;
            a.connected = true;
            a.account = a.getSharedPreferences("prefs",0);
            new Settings(a.primary).show();
            item(a.dialogs.get(0).findViewById(R.id.body),"예약 및 자동 메시지").performClick();
            LinearLayout menu = a.dialogs.get(1).findViewById(R.id.body);
            assertNull(item(menu,"알림 및 실행"));
            assertNull(item(menu,"알림 설정"));
            item(menu,"실행 설정").performClick();
            LinearLayout body = a.dialogs.get(2).findViewById(R.id.body);
            await(() -> item(body,"실행 기록 보관 기간 (일)")!=null);
            assertNull(item(body,"이 기기에서 앱 알림 설정"));
            assertNull(item(body,"시작 시간"));
            item(body,"실행 기록 보관 기간 (일)").<EditText>findViewById(R.id.field).setText("45");
            LinearLayout actions = a.dialogs.get(2).findViewById(R.id.decisions);
            actions.getChildAt(actions.getChildCount()-1).performClick();
            await(() -> server.saved!=null);
            assertEquals(45,server.saved.getInt("retention"));
            assertEquals("latest",server.saved.getString("missed"));
            assertEquals("23:00",server.saved.getString("quiet_start"));
            assertFalse(server.saved.getBoolean("notify_direct"));
            assertTrue(server.saved.getBoolean("push"));
        }
    }

    @Test public void changeDirectAlertsAndPreserveWebPush() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Server server = new Server();
            a.api = server;
            a.connected = true;
            a.account = a.getSharedPreferences("prefs",0);
            new Settings(a.primary).show();
            item(a.dialogs.get(0).findViewById(R.id.body),"알림 설정").performClick();
            LinearLayout body = a.dialogs.get(1).findViewById(R.id.body);
            await(() -> item(body,"시작 시간")!=null);
            assertNotNull(item(body,"이 기기에서 앱 알림 설정"));
            assertNotNull(item(body,"시작 시간"));
            assertNull(item(body,"실행 기록 보관 기간 (일)"));
            java.util.List<String> sections = new java.util.ArrayList<>();
            for (int i=0; i<body.getChildCount(); i++) {
                View view=body.getChildAt(i);
                if (view.isAccessibilityHeading()) sections.add(((TextView)view).getText().toString());
            }
            assertEquals(java.util.Arrays.asList("알림 수신","Android 알림 종류","소리와 미리보기","알림 조건","방해 금지"),sections);
            View page=a.dialogs.get(1).findViewById(R.id.page);
            RenderTest.capture(page,"notification-top");
            ScrollView scroll=page.findViewById(R.id.scroll);
            scroll.scrollTo(0,body.getHeight());
            RenderTest.capture(page,"notification-quiet");
            Switch quiet=body.findViewById(R.id.toggle);
            assertTrue(quiet.isChecked());
            quiet.performClick();
            assertEquals(View.GONE,item(body,"시작 시간").getVisibility());
            assertEquals(View.GONE,item(body,"종료 시간").getVisibility());
            quiet.performClick();
            assertEquals(View.VISIBLE,item(body,"시작 시간").getVisibility());
            assertEquals("23:00",item(body,"시작 시간").<EditText>findViewById(R.id.field).getText().toString());
            Delivery.prefs(a).edit().putBoolean("enabled", true).apply();
            item(body,"이 기기에서 앱 알림 설정").performClick();
            Switch deviceSwitch = findSwitch(a.dialogs.get(2).findViewById(R.id.body),"이 기기에서 앱 알림 받기");
            assertNotNull(deviceSwitch);
            assertTrue(deviceSwitch.isChecked());
            a.dialogs.get(2).dismiss();
            Switch directAlert = findSwitch(body, "AI 직접 알림");
            assertNotNull(directAlert);
            assertTrue(directAlert.isChecked());
            directAlert.performClick();
            await(() -> server.saved!=null && !server.saved.optBoolean("notify_requested", true));
            Switch directTool = findSwitch(body, "즉시 실행 도구 결과");
            assertNotNull(directTool);
            assertFalse(directTool.isChecked());
            directTool.performClick();
            await(() -> server.saved!=null && server.saved.optBoolean("notify_direct"));
            assertTrue(server.saved.getBoolean("notify_direct"));
            assertFalse(server.saved.getBoolean("notify_requested"));
            assertTrue(server.saved.getBoolean("skip_open"));
            assertTrue(server.saved.getBoolean("quiet"));
            assertTrue(server.saved.getBoolean("exception"));
            assertEquals("07:00",server.saved.getString("quiet_end"));
            assertEquals("latest",server.saved.getString("missed"));
            assertEquals(3,server.saved.getInt("retries"));
            assertTrue(server.saved.getBoolean("push"));
        }
    }
}
