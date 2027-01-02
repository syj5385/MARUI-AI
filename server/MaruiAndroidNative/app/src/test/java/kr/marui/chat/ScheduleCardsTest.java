package kr.marui.chat;

import static kr.marui.chat.ConversationTest.await;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.DrawerSettingsTest.clickByText;
import static kr.marui.chat.DrawerSettingsTest.findByText;
import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.List;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class ScheduleCardsTest {
    static final String SID = ConversationTest.first;
    static final String PATH = Gateway.S + "/" + SID + "/schedules";
    static JSONObject sample(String id) {
        return obj("session_id", SID, "schedule_id", id, "title", "인사",
                "content", "안녕하세요, 영준님!", "notify", true, "status", "active",
                "at", "2026-12-23T00:27:12+09:00", "next_run_at", java.time.Instant.now().plusSeconds(1800).toString(),
                "kind", "message", "repeat", "once", "repeat_label", "한 번");
    }

    static class Server extends ConversationTest.Fake {
        JSONObject item = sample("one");
        volatile int runs;
        volatile String marker;

        @Override JSONObject request(String url, String method, Object body, String key) throws Exception {
            if (url.equals(A + "/tools/" + SID))
                return obj("data", new JSONArray(), "device_tools", new JSONArray().put("sms"));
            if (url.equals(A + "/overview"))
                return obj("data", new JSONArray().put(item), "settings", obj("notify_requested", true),
                        "sessions", new JSONArray().put(obj("session_id", SID)));
            if (url.equals(PATH + "/one/notification") && method.equals("PUT"))
                return item.put("notify", ((JSONObject) body).getBoolean("notify"));
            if (url.equals(PATH)) return obj("data", item == null ? new JSONArray() :
                    new JSONArray().put(new JSONObject(item.toString())));
            if (url.equals(PATH + "/one") && method.equals("PUT"))
                return item.put("title", ((JSONObject) body).getString("title"));
            if (url.startsWith(PATH + "/one/") && method.equals("POST")) {
                switch (url.substring(url.lastIndexOf('/') + 1)) {
                    case "pause" -> item.put("status", "paused");
                    case "resume" -> item.put("status", "active");
                    case "delete" -> item = null;
                    case "run" -> { marker = key; runs++; }
                    default -> throw new AssertionError(url);
                }
                return obj("ok", true);
            }
            return super.request(url, method, body, key);
        }
    }

    private JSONObject setup(MainActivity a) {
        a.api = new Server();
        a.account = a.getSharedPreferences("demo", 0);
        a.connected = true;
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        a.primary.current = obj("session_id", SID, "backend", "codex");
        a.theme.prefs.edit().putString("marui-chat-theme", "white-royal-violet")
                .putString("marui-font-family", "Pretendard").putInt("marui-chat-card-width", 100).apply();
        a.applyTheme();
        JSONObject turn = obj("turn_id", "t", "status", "completed", "schedule", sample("one"),
                "completed_at", "2026-12-22T15:27:12Z", "message",
                obj("content", "예약을 등록했습니다. 실행 결과는 예약 실행 내역에서 확인하세요.\n\n"
                        + "• 인사 · 결과 알림 받기 · 한 번 · 2026-12-23 00:27:12 (한국 시간)"));
        a.primary.update(turn);
        a.primary.controls();
        return turn;
    }

    private View named(View view, String label) {
        if (label.contentEquals(String.valueOf(view.getContentDescription()))) return view;
        if (view instanceof ViewGroup group)
            for (int i = 0; i < group.getChildCount(); i++) {
                View result = named(group.getChildAt(i), label);
                if (result != null) return result;
            }
        return null;
    }

    @Test public void managementUsesSameControlsAndUpdatesOnlyNotifications() throws Exception {
        assertEquals("대기 중", ScheduleCards.remaining(0));
        assertEquals("1분 뒤 · 대기 중", ScheduleCards.remaining(1));
        assertEquals("1일 2시간 뒤 · 대기 중", ScheduleCards.remaining(26*3600000L));
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            setup(a);
            Server server = (Server)a.api;
            server.item.put("repeat","daily").put("repeat_label","매일").put("tool_name","smartthings_home");
            new Automation(a.primary).list("");
            View body = a.dialogs.get(0).findViewById(R.id.body);
            await(() -> named(body,"일시정지") != null);
            View alert = named(body,"실행 결과 알림");
            LinearLayout card = (LinearLayout)alert.getParent().getParent();
            assertTrue(((TextView)card.getChildAt(1)).getText().toString().contains("매일 반복"));
            assertTrue(((TextView)card.getChildAt(1)).getText().toString().contains("smartthings_home"));
            card.getChildAt(1).performClick();
            alert.performClick();
            await(() -> !server.item.optBoolean("notify"));
            assertEquals(0,server.runs);
        }
    }

    @Test public void renderBatchAndRecycle() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            View root = a.findViewById(R.id.root);
            RenderTest.capture(root, "schedule-light");
            LinearLayout cards = root.findViewById(R.id.scheduleCards);
            assertEquals(1, cards.getChildCount());
            LinearLayout card = (LinearLayout) cards.getChildAt(0);
            LinearLayout head = (LinearLayout) card.getChildAt(0);
            assertEquals("30분 뒤 · 대기 중", ((TextView) head.getChildAt(1)).getText().toString());
            assertEquals(View.GONE,card.getChildAt(2).getVisibility());
            card.getChildAt(1).performClick();
            assertEquals(View.VISIBLE,card.getChildAt(2).getVisibility());
            assertNotNull(named(card,"실행 결과 알림"));
            card.getChildAt(1).performClick();
            for (String label : new String[]{"수정", "일시정지", "지금 실행", "삭제"}) {
                View button = named(card, label);
                assertTrue(button.getWidth() >= 40);
                assertTrue(button.getHeight() >= 40);
                assertTrue(button.isFocusable());
                assertNotNull(button.getBackground());
            }
            a.theme.prefs.edit().putString("marui-chat-theme", "white-plum-gold").apply();
            a.applyTheme();
            RenderTest.capture(root, "schedule-plum");
            JSONObject paused = sample("two").put("notify", false).put("status", "paused")
                    .put("title", "회의 자료 확인 및 회의록을 공유할 사람 목록 정리").put("kind", "ai");
            turn.put("schedules", new JSONArray().put(sample("one")).put(paused));
            a.primary.update(turn);
            RenderTest.capture(root, "schedule-batch");
            cards = root.findViewById(R.id.scheduleCards);
            assertEquals(2, cards.getChildCount());
            assertNotNull(named(cards.getChildAt(1), "재개"));
            Transcript adapter = a.primary.transcript;
            Transcript.Cell holder = adapter.onCreateViewHolder(a.primary.list, 0);
            a.theme.percent = 40;
            a.theme.cardFont = 22;
            adapter.onBindViewHolder(holder, 0);
            View row = holder.itemView;
            row.measure(View.MeasureSpec.makeMeasureSpec(280, View.MeasureSpec.EXACTLY), 0);
            row.layout(0, 0, 280, row.getMeasuredHeight());
            LinearLayout narrow = row.findViewById(R.id.scheduleCards);
            View delete = named(narrow, "삭제");
            android.graphics.Rect rect = new android.graphics.Rect();
            delete.getDrawingRect(rect);
            narrow.offsetDescendantRectToMyCoords(delete, rect);
            assertTrue(rect.toString(), rect.right <= narrow.getWidth());
            assertNull(row.findViewById(R.id.contentBox).getBackground());
            turn.remove("schedule");
            turn.remove("schedules");
            adapter.onBindViewHolder(holder, 0);
            assertEquals(0, narrow.getChildCount());
            assertNull(row.findViewById(R.id.contentBox).getBackground());
            assertEquals(0, row.findViewById(R.id.contentBox).getPaddingStart());
        }
    }

    private void decide(MainActivity a, boolean confirm) {
        LinearLayout bar = a.dialogs.get(a.dialogs.size() - 1).findViewById(R.id.decisions);
        bar.getChildAt(confirm ? bar.getChildCount() - 1 : 0).performClick();
    }

    @Test public void batchRefreshKeepsOnlyLinkedSchedules() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            turn.put("schedules", new JSONArray().put(sample("two")).put(sample("one")));
            ScheduleCards.refresh(a, SID);
            await(() -> !turn.has("schedules"));
            assertEquals("one", str(child(turn, "schedule"), "schedule_id"));
            assertEquals(1, ScheduleCards.items(turn).size());
            ScheduleCards.refresh(a, SID);
            a.primary.transcript.clear();
            a.primary.update(obj("turn_id", "other", "schedule", sample("new")));
            org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            assertEquals("new", str(child(a.primary.transcript.items.get(0), "schedule"), "schedule_id"));
        }
    }

    @Test public void actionsRefreshWithoutReplaying() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            JSONObject turn = setup(a);
            Server server = (Server) a.api;
            View root = a.findViewById(R.id.root);
            RenderTest.capture(root, "schedule-actions");
            named(root.findViewById(R.id.scheduleCards), "수정").performClick();
            View editor = a.dialogs.get(0).findViewById(R.id.body);
            await(() -> named(editor, "예약 이름") != null);
            ((EditText) named(editor, "예약 이름")).setText("새 인사");
            decide(a, true);
            await(() -> "새 인사".equals(str(child(turn, "schedule"), "title")));
            for (String label : new String[]{"일시정지", "재개", "지금 실행", "삭제"}) {
                RenderTest.capture(root, "schedule-" + label);
                View action = named(root.findViewById(R.id.scheduleCards), label);
                assertNotNull(label, action);
                if (label.equals("지금 실행")) {
                    action.performClick();
                    decide(a, false);
                    await(a.dialogs::isEmpty);
                    assertEquals(0, server.runs);
                }
                action.performClick();
                decide(a, true);
                await(() -> a.dialogs.isEmpty() && switch (label) {
                    case "일시정지" -> str(child(turn, "schedule"), "status").equals("paused");
                    case "재개" -> str(child(turn, "schedule"), "status").equals("active");
                    case "지금 실행" -> server.runs == 1;
                    default -> !turn.has("schedule");
                });
            }
            assertNotNull(server.marker);
            assertEquals(1, server.runs);
        }
    }

    @Test public void keyboardThenNewChatThenExit() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            setup(a);
            a.primary.current = obj("session_id", SID, "backend", "codex");
            a.primary.prompt.setText("draft");
            var draft = a.primary.draft;
            a.setImeVisible(true);
            a.onBackPressed();
            assertEquals(SID, a.primary.sid());
            a.setImeVisible(false);
            a.onBackPressed();
            assertEquals("", a.primary.sid());
            assertEquals("draft", draft.text);
            assertEquals("", a.primary.prompt.getText().toString());
            assertFalse(a.isFinishing());
            a.onBackPressed();
            assertTrue(a.isFinishing());
        }
    }

    @Test public void deviceOptionsAndMergedHistory() {
        assertEquals(java.util.List.of("sms"), MobileSchedules.available(new JSONArray().put("sms")));
        assertEquals(java.util.List.of("sms", "notification", "both"),
                MobileSchedules.available(new JSONArray().put("sms").put("notification").put("sms_delete")));
        JSONObject job = obj("session", SID, "kind", "sms", "paused", true);
        JSONObject jobs = obj("a",job,"b",obj("session","other"));
        assertEquals(java.util.List.of(job), MobileSchedules.localRows(jobs,SID));
        assertEquals(2, MobileSchedules.localRows(jobs,"").size());
        assertEquals("paused", MobileSchedules.card(job).optString("status"));
        JSONObject a=obj("ready",1), b=obj("ready",2), c=obj("ready",3);
        assertEquals(java.util.List.of(c,b,a), ResultCenter.merge(java.util.List.of(c,a),java.util.List.of(b)));
    }

    @Test public void filtersAndDeviceEditorShareManagement() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            setup(a);
            a.primary.current = obj("session_id", SID, "backend", "codex");
            new Automation(a.primary).list("");
            View body = a.dialogs.get(0).findViewById(R.id.body);
            await(() -> named(body, "일시정지") != null);
            clickByText(body, "스마트폰");
            assertNull(named(body, "일시정지"));
            clickByText(body, "Gateway");
            assertNotNull(named(body, "일시정지"));
            clickByText(body, "＋ 예약 추가");
            View edit = a.dialogs.get(1).findViewById(R.id.body);
            await(() -> named(edit, "예약 이름") != null);
            ((EditText) named(edit, "예약 이름")).setText("저녁 확인");
            clickByText(edit, "도구 직접 실행 설정");
            View tools = a.dialogs.get(2).findViewById(R.id.body);
            await(() -> findByText(tools, "문자 조회") != null);
            assertNull(findByText(tools, "앱 알림 조회"));
            clickByText(tools, "문자 조회");
            assertNotNull(named(edit, "첫 실행 기준 (한국 시간, YYYY-MM-DDTHH:mm)"));
            assertEquals("60",((EditText)named(edit,"반복 간격 (분)")).getText().toString());
            assertNotNull(named(edit,"남은 실행 횟수 (선택)"));
            assertEquals("저녁 확인", ((EditText) named(edit, "예약 이름")).getText().toString());
            assertEquals(0, ((Server) a.api).runs);
        }
    }

    @Test public void reviewDeviceChangesBeforeSaving() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            setup(a);
            JSONObject before=obj("id","one","title","기존","clock","23:40","goal","이전 조건","notify",true);
            JSONObject after=obj("title","생활비","goal","새 조건","notify",false,"automate",true,
                    "rule",obj("at","2099-01-01T20:30:00+09:00","repeat","weekly"));
            Page page=PhoneEdits.review(a,false,obj("one",after),List.of(obj("id","one","before",before)));
            assertNotNull(findByText(page.page,"변경 전"));
            assertNotNull(findByText(page.page,PhoneEdits.summary(before)));
            assertNotNull(findByText(page.page,"변경 후"));
            assertNotNull(findByText(page.page,PhoneEdits.summary(after)));
            assertNotNull(findByText(page.page,MobileSchedules.AUTOMATION));
            page.close();
        }
    }

    @Test public void deviceResultsJoinCreationTopic() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            JSONObject root=setup(a);
            a.mobileScope="test";
            a.primary.current.put("chat_style","intent");
            Transcript t=a.primary.transcript;
            root.put("input",obj("content","정산해 줘"));
            t.upsert(root,true);
            t.upsert(obj("turn_id","reply","intent_parent","t","status","completed",
                    "input",obj("content","매일 예약해 줘")),false);
            JSONObject job=obj("id","one","session",SID,"originTurn","reply");
            var failure=new DeviceTimeline.Result(4,200,"정산",true,"실패","reply");
            t.device.apply(new DeviceTimeline.Snapshot(1,List.of(job),List.of(failure)));
            assertEquals(t.find("t"),t.owner(t.find("local:4")));
            var cell=t.onCreateViewHolder(a.primary.list,0);
            t.onBindViewHolder(cell,t.find("t"));
            assertNotNull(findByText(Transcript.childRow(cell.itemView,"local:4"),"실행 결과 상세 보기"));
            t.onBindViewHolder(cell,t.find("local:4"));
            assertEquals(View.GONE,cell.itemView.getVisibility());
            var success=new DeviceTimeline.Result(5,210,"정산",false,"완료","t");
            var unrelated=new DeviceTimeline.Result(6,220,"정산",true,"실패");
            t.device.apply(new DeviceTimeline.Snapshot(2,List.of(),List.of(success,unrelated)));
            assertEquals(-1,t.find("local:4"));
            assertEquals(t.find("t"),t.owner(t.find("local:5")));
            assertEquals(t.find("local:6"),t.owner(t.find("local:6")));
            a.primary.current.put("chat_style","original");
            assertEquals(t.find("local:5"),t.owner(t.find("local:5")));
            t.clear();
            a.primary.current.put("chat_style","intent");
            t.device.apply(new DeviceTimeline.Snapshot(3,List.of(),List.of(
                    new DeviceTimeline.Result(5,210,"정산",false,"완료","t"))));
            assertEquals(0,t.owner(0));
            t.items.add(0,root);
            t.notifyItemInserted(0);
            t.device.linkResults();
            assertEquals(0,t.owner(1));
            t.onBindViewHolder(cell,0);
            assertNotNull(Transcript.childRow(cell.itemView,"local:5"));
        }
    }

    @Test public void deviceCardAndLocalResultsSurviveReloadAndDeletion() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            JSONObject turn=setup(a);
            a.mobileScope="test";
            a.primary.current=obj("session_id",SID,"backend","codex");
            turn.remove("schedule");
            turn.put("input",obj("content","매일 23:30에 문자와 앱 알림을 정리해 줘"));
            turn.put("message",obj("content","매일 23:30에 이 스마트폰에서 분석하도록 예약했어요."));
            turn.put("created_at","2026-12-22T15:27:00Z");
            Transcript t=a.primary.transcript;
            t.upsert(turn,true);
            JSONObject job=obj("session",SID,"id","test-id","title","하루 요약","kind","both",
                    "originTurn","t","next",MobileSchedules.first("23:30",System.currentTimeMillis()),"goal","알림과 문자 정리");
            long stamp=java.time.Instant.parse("2026-12-23T14:30:06Z").getEpochSecond();
            var result=new DeviceTimeline.Result(17,stamp,"하루 요약",false,"오늘 수집된 문자는 4건, 앱 알림은 12건이에요.");
            t.device.apply(new DeviceTimeline.Snapshot(1,List.of(job),List.of(result)));
            View root=a.findViewById(R.id.root);
            RenderTest.capture(root,"mobile-schedule-chat");
            View card=root.findViewById(R.id.scheduleCards);
            for(String label:new String[]{"수정","일시정지","지금 실행","삭제"})assertNotNull(named(card,label));
            assertNotNull(findByText(root,"실행 결과 상세 보기"));
            assertEquals(1,t.find("local:17"));
            assertEquals(0,t.lastConversationIndex());
            assertFalse(turn.has("schedule"));
            JSONObject paused=new JSONObject(job.toString()).put("paused",true);
            t.device.apply(new DeviceTimeline.Snapshot(2,List.of(paused),List.of(result)));
            RenderTest.capture(root,"mobile-schedule-paused");
            assertNotNull(named(root.findViewById(R.id.scheduleCards),"재개"));
            assertEquals(2,t.items.size());
            t.clear();
            t.upsert(turn,true);
            t.upsert(obj("turn_id","later","created_at","2026-12-24T15:00:00Z","status","completed"),true);
            var failure=new DeviceTimeline.Result(18,stamp+1,"하루 요약",true,"권한 확인 필요");
            t.device.apply(new DeviceTimeline.Snapshot(3,List.of(),List.of(result,failure)));
            assertNull(t.device.card("t"));
            assertEquals(1,t.find("local:17"));
            assertEquals(2,t.find("local:18"));
            assertEquals(3,t.find("later"));
            t.device.apply(new DeviceTimeline.Snapshot(4,List.of(),List.of(failure)));
            t.device.apply(new DeviceTimeline.Snapshot(3,List.of(job),List.of(result)));
            assertEquals(-1,t.find("local:17"));
            assertEquals(1,t.find("local:18"));
            t.clear();
            a.primary.current.put("shared",obj());
            t.device.apply(new DeviceTimeline.Snapshot(5,List.of(job),List.of(result)));
            assertTrue(t.items.isEmpty());
            assertNull(t.device.card("t"));
            assertEquals(0,((Server)a.api).runs);
        }
    }
}
