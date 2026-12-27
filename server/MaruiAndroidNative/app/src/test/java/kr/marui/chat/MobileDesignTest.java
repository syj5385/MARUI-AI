package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;
import android.view.*;
import android.appwidget.*;
import android.content.*;
import android.widget.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk=35,qualifiers="ko-rKR-w390dp-h844dp-mdpi")
public class MobileDesignTest {
    @Test public void layoutsRenderAndOnlyExposeLabels() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            JSONArray items=new JSONArray();
            for(String title:new String[]{"침실 스탠드 끄기","집 상태 확인","오늘 일정","이번 주 결제","취침 모드"})
                items.put(obj("label",title,"prompt","private request","icon","💡"));
            LinearLayout list=new LinearLayout(a);
            list.setOrientation(LinearLayout.VERTICAL);
            list.setBackgroundColor(a.theme.bgSubtle);
            for(int i=0;i<4;i++) {
                JSONObject cfg=obj("layout",i,"items",items);
                assertEquals("private request",RequestWidget.request(cfg,0));
                assertEquals("",RequestWidget.request(cfg,RequestWidget.slots(i)));
                RemoteViews panel=new RequestWidget.Panel(a,13,cfg).render();
                View view=panel.apply(a,list);
                assertNotNull(DrawerSettingsTest.findByText(view,(i>=2?"💡 ":"")+"침실 스탠드 끄기"));
                assertNull(DrawerSettingsTest.findByText(view,"private request"));
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,195);
                lp.setMargins(8,8,8,8);
                list.addView(view,lp);
            }
            RenderTest.capture(list,"mobile-widgets");
        }
    }

    @Test public void fontScaleAppliesToAllLayouts() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            LinearLayout list=new LinearLayout(a);
            list.setOrientation(LinearLayout.VERTICAL);
            list.setBackgroundColor(a.theme.bgSubtle);
            for(int percent:new int[]{80,130})for(int i=0;i<4;i++) {
                JSONObject cfg=obj("layout",i,"fontPercent",percent);
                View view=new RequestWidget.Panel(a,13,cfg).render().apply(a,list);
                assertEquals(13*percent/100f,view.<TextView>findViewById(R.id.widget_title).getTextSize(),.1f);
                assertEquals(11*percent/100f,view.findViewById(R.id.widget_status)
                        .<TextView>findViewById(R.id.cell_label).getTextSize(),.1f);
                list.addView(view,new LinearLayout.LayoutParams(-1,195));
                if(i==3) {
                    RenderTest.capture(list,"mobile-font-"+percent);
                    list.removeAllViews();
                }
            }
        }
    }

    @Test public void settingsAndHiddenFieldsPreserveValues() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            a.mobileScope="sample-1";
            MobileSettings settings=new MobileSettings(a.primary);
            JSONObject data=obj("settings",obj("sms",true,"apps",obj("one",true)),"sms",19,"size","57.34 kB");
            Page hub=new Page(a,"스마트폰 데이터");
            settings.renderHub(hub,data);
            RenderTest.capture(hub.page,"mobile-hub");
            Page storage=new Page(a,"저장 공간 관리");
            settings.renderStorage(storage,data);
            RenderTest.capture(storage.page,"mobile-storage");
            Page privacy=new Page(a,"민감정보 보호");
            MobileUi ui=new MobileUi(privacy);
            LinearLayout group=ui.group("");
            int[] state={-1};
            for(String name:MobilePolicy.LABELS)ui.privacy(group,name,2,i->state[0]=i);
            assertEquals(2,state[0]);
            DrawerSettingsTest.clickByText(group,"원문 유지");
            assertEquals(3,state[0]);
            ui.save(()->{});
            RenderTest.capture(privacy.page,"mobile-privacy");
            Page sms=new Page(a,"문자 수집");
            settings.renderMessages(sms,obj("sms",true,"smsAllow","0123","receivedSms",true));
            View field=(View)DrawerSettingsTest.findByText(sms.body,"0123").getParent();
            DrawerSettingsTest.clickByText(sms.body,"전체 번호 허용");
            assertEquals(View.GONE,field.getVisibility());
            DrawerSettingsTest.clickByText(sms.body,"전체 번호 허용");
            assertEquals(View.VISIBLE,field.getVisibility());
            assertNotNull(DrawerSettingsTest.findByText(field,"0123"));
            field.setAlpha(1);
            RenderTest.capture(sms.page,"mobile-sms");
            DrawerSettingsTest.clickByText(sms.body,"문자 보관 기간");
            View sheet=a.dialogs.get(a.dialogs.size()-1).findViewById(R.id.page);
            assertNotNull(DrawerSettingsTest.findByText(sheet,"180일"));
            assertNotNull(DrawerSettingsTest.findByText(sheet,"선택됨"));
            DrawerSettingsTest.clickByText(sheet,"취소");
            Page apps=new Page(a,"앱 알림 수집");
            settings.renderApps(apps,java.util.Map.of("example.one","갤러리","example.two","달력"),
                    obj("apps",obj("example.two",true)));
            DrawerSettingsTest.clickByText(apps.body,"수집 중 1");
            assertNull(DrawerSettingsTest.findByText(apps.body,"갤러리"));
            assertNotNull(DrawerSettingsTest.findByText(apps.body,"달력"));
            RenderTest.capture(apps.page,"mobile-apps");
            View search=apps.body.findViewById(R.id.field);
            View list=apps.body.getChildAt(apps.body.getChildCount()-1);
            for(String label:new String[]{"전체 2","수집 중 1"}) {
                View button=DrawerSettingsTest.findByText(apps.body,label);
                android.graphics.Rect bounds=new android.graphics.Rect();
                button.getDrawingRect(bounds);
                apps.body.offsetDescendantRectToMyCoords(button,bounds);
                assertEquals(a.theme.dp(8),bounds.top-search.getBottom());
                assertEquals(a.theme.dp(8),list.getTop()-bounds.bottom);
            }
            Page grants=new Page(a,"Gateway 키별 접근 권한");
            settings.renderGrants(grants,obj("notificationAll",true,"smsAll",true));
            RenderTest.capture(grants.page,"mobile-grants");
            a.primary.current=obj("session_id",ConversationTest.first);
            new MobileChat(a.primary).show();
            RenderTest.capture(a.dialogs.get(a.dialogs.size()-1).findViewById(R.id.page),"mobile-ask");
            settings.records();
            View page=a.dialogs.get(a.dialogs.size()-1).findViewById(R.id.page);
            DrawerSettingsTest.clickByText(page,"앱 알림");
            RenderTest.capture(page,"mobile-search");
            for(JSONObject theme:rows(a.theme.labels,"themes")) {
                a.theme.prefs.edit().putString("marui-chat-theme",str(theme,"id")).apply();
                a.theme.load();
                Page panel=new Page(a,"민감정보 보호");
                settings.renderPrivacy(panel,obj());
                assertNotNull(DrawerSettingsTest.findByText(panel.body,"금액"));
                if(a.theme.dark)RenderTest.capture(panel.page,"mobile-dark");
                panel.close();
            }
        }
    }

    @Test public void configAndTapFillNewDraftWithoutGatewayCall() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            a.connected=true;
            a.account=a.getSharedPreferences("widget-test",0);
            ConversationTest.Fake api=new ConversationTest.Fake();
            a.api=api;
            a.primary.current=obj("session_id",ConversationTest.first);
            AppWidgetProviderInfo info=new AppWidgetProviderInfo();
            info.provider=new ComponentName(a,RequestWidget.class);
            info.initialLayout=R.layout.widget_loading;
            var host=Shadows.shadowOf(AppWidgetManager.getInstance(a));
            host.addBoundWidget(15,info);
            Intent config=new Intent(a,WidgetSettings.class).putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,15);
            try(var editor=Robolectric.buildActivity(WidgetSettings.class,config).setup()) {
                WidgetSettings settings=editor.get();
                View root=settings.findViewById(android.R.id.content);
                assertFalse(settings.isFinishing());
                EditText label=findField(root,"버튼 이름"),prompt=findField(root,"요청 내용");
                label.setText("테스트");
                prompt.setText("확인하고 전송");
                SeekBar slider=(SeekBar)root.findViewWithTag("widget-font");
                assertEquals(2,slider.getProgress());
                slider.setProgress(5);
                assertEquals(16.9f,root.<TextView>findViewById(R.id.widget_title).getTextSize(),.1f);
                DrawerSettingsTest.clickByText(root,"기본값");
                assertEquals(2,slider.getProgress());
                slider.setProgress(4);
                RenderTest.capture(root,"mobile-editor");
                DrawerSettingsTest.clickByText(root,"저장");
                assertTrue(settings.isFinishing());
            }
            assertEquals(120,RequestWidget.fontPercent(RequestWidget.read(a,15)));
            assertEquals(100,RequestWidget.fontPercent(RequestWidget.read(a,16)));
            assertEquals("확인하고 전송",RequestWidget.request(RequestWidget.read(a,15),0));
            new RequestWidget.Panel(a,15,RequestWidget.read(a,15)).tap(0).send();
            Intent tap=Shadows.shadowOf(a).getNextStartedActivity();
            assertNotNull(tap);
            a.onNewIntent(tap);
            assertEquals("",a.primary.sid());
            assertEquals("확인하고 전송",a.primary.prompt.getText().toString());
            assertTrue(api.calls.isEmpty());
            JSONObject deck=RequestWidget.read(a,15);
            set(deck,"layout",1);
            RequestWidget.save(a,15,deck);
            RequestWidget widget=new RequestWidget();
            for(int next:new int[]{1,2,0}) {
                widget.onReceive(a,new Intent(RequestWidget.NEXT).putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,15));
                assertEquals(next,RequestWidget.read(a,15).getInt("deck"));
            }
            widget.onDeleted(a,new int[]{15});
            assertEquals("",RequestWidget.request(RequestWidget.read(a,15),0));
        }
    }

    private EditText findField(View v,String name) {
        if(v instanceof EditText e && name.contentEquals(e.getHint()))return e;
        if(v instanceof ViewGroup g)for(int i=0;i<g.getChildCount();i++) {
            EditText result=findField(g.getChildAt(i),name);
            if(result!=null)return result;
        }
        return null;
    }

    private android.graphics.Rect bounds(ViewGroup body, View cell) {
        View bg=cell.findViewById(R.id.cell_background);
        android.graphics.Rect rect=new android.graphics.Rect();
        bg.getDrawingRect(rect);
        body.offsetDescendantRectToMyCoords(bg,rect);
        return rect;
    }

    @Test public void pillFlowSpacingAtMinimumAndNormalSize() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            LinearLayout previews=new LinearLayout(a);
            previews.setOrientation(LinearLayout.VERTICAL);
            previews.setBackgroundColor(a.theme.bgSubtle);
            for(int width:new int[]{260,390}) {
                int height=width==260?138:180;
                View panel=new RequestWidget.Panel(a,13,obj("layout",2)).render().apply(a,previews);
                previews.addView(panel,new LinearLayout.LayoutParams(width,height));
                panel.measure(View.MeasureSpec.makeMeasureSpec(width,View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(height,View.MeasureSpec.EXACTLY));
                panel.layout(0,0,width,height);
                ViewGroup body=panel.findViewById(R.id.widget_body);
                ViewGroup first=(ViewGroup)body.getChildAt(1);
                var input=bounds(body,body.getChildAt(0));
                var left=bounds(body,first.getChildAt(0));
                assertEquals(8,left.top-input.bottom);
                assertEquals(8,bounds(body,first.getChildAt(1)).left-left.right);
                assertEquals(8,bounds(body,body.getChildAt(2)).top-left.bottom);
                assertTrue(input.height()>=24);
                TextView label=first.findViewById(R.id.cell_label);
                assertEquals(0,label.getLayout().getEllipsisCount(0));
                assertTrue(label.getHeight()>=label.getLayout().getHeight());
            }
            RenderTest.capture(previews,"mobile-pill-spacing");
        }
    }

    @Test public void scheduleConfirmationDoesNotSaveOnDisplayOrDismissal() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            a.api=new ConversationTest.Fake();
            a.primary.current=obj("session_id",ConversationTest.first);
            JSONObject args=obj("kind","both","clock","23:30","title","하루 요약",
                    "goal","오늘 수집된 앱 알림과 문자를 함께 정리해 줘","repeat","daily");
            JSONObject call=obj("schedule_id",java.util.UUID.randomUUID().toString(),"call","test","arguments",args);
            RunWatcher watcher=new RunWatcher(a.primary,"test",0,()->{});
            MobileSchedules schedules=new MobileSchedules(a.primary);
            schedules.confirmFromChat(watcher,new MobileTask(a,a.api,"",ConversationTest.first,obj()),call);
            View root=a.dialogs.get(0).findViewById(R.id.page);
            assertNotNull(DrawerSettingsTest.findByText(root,"매일 23:30 · 한국 시간"));
            assertNotNull(DrawerSettingsTest.findByText(root,"예약 저장"));
            RenderTest.capture(root,"mobile-schedule");
            DrawerSettingsTest.clickByText(root,"취소");
            assertTrue(((ConversationTest.Fake)a.api).calls.isEmpty());
        }
    }
}
