package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h820dp")
public class IntentTimelineTest {
    private static void wheel(View target, float delta) {
        android.view.MotionEvent.PointerProperties pointer = new android.view.MotionEvent.PointerProperties();
        pointer.toolType = android.view.MotionEvent.TOOL_TYPE_MOUSE;
        android.view.MotionEvent.PointerCoords coords = new android.view.MotionEvent.PointerCoords();
        coords.setAxisValue(android.view.MotionEvent.AXIS_VSCROLL, delta);
        android.view.MotionEvent event = android.view.MotionEvent.obtain(0,10,android.view.MotionEvent.ACTION_SCROLL,
                1,new android.view.MotionEvent.PointerProperties[]{pointer},new android.view.MotionEvent.PointerCoords[]{coords},
                0,0,1,1,1,0,android.view.InputDevice.SOURCE_MOUSE,0);
        try { assertTrue(target.dispatchGenericMotionEvent(event)); } finally { event.recycle(); }
    }

    private static ViewGroup chipLine(LinearLayout header) {
        return (ViewGroup)((LinearLayout)header.getChildAt(1)).getChildAt(0);
    }

    @Test public void recycledReplyKeepsHumanAndEventLabelsSeparate() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Chat c = a.primary;
            Transcript tr = c.transcript;
            tr.clear();
            tr.upsert(obj("turn_id","live","status","running","input",obj("content","질문")),false);
            tr.upsert(obj("turn_id","peer","status","completed","human_only",true,
                    "sender_name","친구","sender_owner_id","other","is_self",false,
                    "input",obj("content","안녕")),false);
            tr.upsert(obj("turn_id","event","status","completed","context_event","대화 변경"),false);
            tr.upsert(obj("turn_id","answer","status","completed","context_event","대화 변경",
                    "message",obj("content","답변")),false);
            Transcript.Cell cell = tr.onCreateViewHolder(c.list,0);
            View brand = cell.itemView.findViewById(R.id.assistantBrand);
            tr.onBindViewHolder(cell,0);
            assertEquals(View.VISIBLE,brand.getVisibility());
            tr.onBindViewHolder(cell,1);
            assertEquals(View.GONE,brand.getVisibility());
            assertEquals("친구",cell.itemView.<TextView>findViewById(R.id.author).getText().toString());
            tr.onBindViewHolder(cell,2);
            assertEquals(View.GONE,brand.getVisibility());
            assertEquals("대화 변경",cell.itemView.<TextView>findViewById(R.id.sender).getText().toString());
            tr.onBindViewHolder(cell,3);
            assertEquals(View.VISIBLE,brand.getVisibility());
            tr.onBindViewHolder(cell,0);
            assertEquals(View.VISIBLE,brand.getVisibility());
        }
    }

    @org.robolectric.annotation.GraphicsMode(org.robolectric.annotation.GraphicsMode.Mode.NATIVE)
    @Test public void independentTogglesAndGroupedHistory() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("intent-test",0);
            Chat c = a.primary;
            Transcript tr = c.transcript;
            tr.clear();
            JSONObject chip = obj("title","일정 확인","icon","calendar",
                    "keywords", new JSONArray().put("오늘").put("오후").put("두 시간"));
            tr.upsert(obj("turn_id","root","status","completed","input",obj("content","일정 알려줘","attachments",new JSONArray()
                    .put(obj("name","사진.jpg","kind","image","url","/photo"))
                    .put(obj("name","자료.pdf","kind","file","url","/pdf"))),
                    "intent_chip",chip,"message",obj("content","회의는 2시입니다.\n".repeat(50))),false);
            tr.upsert(obj("turn_id","next","status","completed","input",obj("content","날씨"),
                    "message",obj("content","맑음")),false);
            tr.upsert(obj("turn_id","reply","intent_parent","root","status","completed","created_at","2026-12-28T15:15:00Z",
                    "input",obj("content","어디서?"),"message",obj("content","회의실")),false);
            Transcript.Cell cell = tr.onCreateViewHolder(c.list,0);
            MessageLayout row = (MessageLayout)cell.itemView;
            LinearLayout header = row.findViewById(R.id.intentHeader);
            tr.onBindViewHolder(cell,0);
            assertEquals(View.GONE,header.getVisibility());
            TextView sent = row.findViewById(R.id.requestText);
            TextView messengerFile = (TextView) row.<LinearLayout>findViewById(R.id.userFiles).getChildAt(0);
            assertEquals(sent.getTextSize() * 2, messengerFile.getTextSize(), .1f);
            View brand = row.findViewById(R.id.assistantBrand);
            assertEquals(View.VISIBLE, brand.getVisibility());
            assertNotNull(chipText(brand,"마루이"));
            assertNotNull(brand.<android.widget.ImageView>findViewById(R.id.assistantLogo).getDrawable());
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            a.theme.prefs.edit().putString(Appearance.CHIP_BACKGROUND_KEY, "#234567").apply();
            a.theme.setPureWhiteAccent("#265A55");
            a.theme.load();
            tr.onBindViewHolder(cell,0);
            row.measure(View.MeasureSpec.makeMeasureSpec(390,View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(0,View.MeasureSpec.UNSPECIFIED));
            row.layout(0,-100,390,row.getMeasuredHeight()-100);
            assertEquals(100f,header.getTranslationY(),.5f);
            LinearLayout card = (LinearLayout)header.getChildAt(1);
            ViewGroup line = chipLine(header);
            View title = line.getChildAt(0), raw = row.findViewById(R.id.user);
            assertEquals(android.graphics.Color.BLACK, ((android.widget.TextView)title).getCurrentTextColor());
            assertEquals(android.graphics.Color.parseColor("#234567"), ((android.graphics.drawable.GradientDrawable)
                    card.getBackground()).getColor().getDefaultColor());
            android.graphics.Bitmap chipBitmap = android.graphics.Bitmap.createBitmap(
                    card.getWidth(), card.getHeight(), android.graphics.Bitmap.Config.ARGB_8888);
            card.draw(new android.graphics.Canvas(chipBitmap));
            assertEquals(android.graphics.Color.BLACK, chipBitmap.getPixel(card.getWidth()/2, 0));
            assertEquals(1,row.<LinearLayout>findViewById(R.id.intentChildren).getChildCount());
            View follow = Transcript.childRow(row, "reply");
            assertEquals(View.VISIBLE, follow.findViewById(R.id.assistantBrand).getVisibility());
            View question = follow.findViewById(R.id.user);
            assertTrue(question.getBackground() instanceof android.graphics.drawable.LayerDrawable);
            android.graphics.drawable.LayerDrawable marker =
                    (android.graphics.drawable.LayerDrawable) question.getBackground();
            assertEquals(a.theme.primary,
                    ((android.graphics.drawable.ColorDrawable) marker.getDrawable(0)).getColor());
            assertEquals(a.theme.dp(3),marker.getLayerWidth(0));
            assertEquals(follow.getWidth(), question.getWidth());
            assertEquals(a.theme.dp(10), question.getPaddingLeft());
            assertEquals(0, question.getPaddingRight());
            int inset = card.getLeft();
            assertTrue(inset > 0);
            assertEquals(a.theme.dp(17), row.getWidth() - card.getRight());
            View answer = row.findViewById(R.id.contentBox);
            assertEquals(inset, brand.getLeft());
            assertEquals(inset, answer.getLeft());
            assertEquals(a.theme.dp(17), row.getWidth() - answer.getRight());
            assertEquals(answer.getWidth(), follow.getWidth());
            assertEquals(answer.getWidth(), follow.findViewById(R.id.contentBox).getWidth());
            assertEquals(Math.round(answer.getWidth() * a.theme.percent / 100f),
                    row.findViewById(R.id.scheduleCards).getLayoutParams().width);
            assertEquals("나", follow.<android.widget.TextView>findViewById(R.id.author).getText().toString());
            android.widget.TextView followText = follow.findViewById(R.id.requestText);
            assertTrue(header.getZ() > row.findViewById(R.id.intentChildren).getZ());
            assertEquals(android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP,
                    a.theme.cardFont,a.getResources().getDisplayMetrics()),followText.getTextSize(),.1f);
            assertTrue(followText.getTypeface().isBold() || followText.getPaint().isFakeBoldText());
            assertEquals(Math.round(a.theme.dp(5) / 3f), header.getPaddingTop());
            assertTrue(follow.<android.widget.TextView>findViewById(R.id.time).getText().length() == 5);
            assertTrue(follow.findViewById(R.id.copy).hasOnClickListeners());
            assertEquals(View.GONE,raw.getVisibility());
            View mark = header.getChildAt(0), arrow = line.getChildAt(2);
            assertTrue(mark.getRight() < card.getLeft());
            assertEquals(1, ((TextView) title).getMaxLines());
            ViewGroup tags = (ViewGroup)line.getChildAt(3);
            assertEquals("#오늘", ((TextView) tags.getChildAt(0)).getText().toString());
            assertEquals(2,tags.getChildCount());
            for (int i = 0; i < tags.getChildCount(); i++) {
                TextView tag = (TextView)tags.getChildAt(i);
                assertEquals(i == 0 ? 0xFF205F50 : 0xFF58428C,tag.getCurrentTextColor());
                var fill = (android.graphics.drawable.GradientDrawable)tag.getBackground();
                assertEquals(i == 0 ? 0xFFD6EFE6 : 0xFFE9E3FA,fill.getColor().getDefaultColor());
            }
            for (int width : new int[]{900, 150, 900}) {
                line.measure(View.MeasureSpec.makeMeasureSpec(a.theme.dp(width),View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0,View.MeasureSpec.UNSPECIFIED));
                line.layout(0,0,line.getMeasuredWidth(),line.getMeasuredHeight());
                if (width == 150) {
                    assertTrue(tags.getTop() >= title.getBottom());
                } else {
                    for (int i = 0; i < tags.getChildCount(); i++) {
                        View tag = tags.getChildAt(i);
                        assertEquals((title.getTop()+title.getBottom())/2f,
                                tags.getTop()+(tag.getTop()+tag.getBottom())/2f, .5f);
                    }
                    assertTrue(title.getRight() < tags.getLeft());
                    assertTrue(tags.getRight() <= line.getChildAt(1).getLeft());
                    assertEquals(0, ((TextView)title).getLayout().getEllipsisCount(0));
                }
            }
            assertTrue(title.getRight() <= line.getChildAt(1).getLeft());
            assertEquals(android.text.TextUtils.TruncateAt.END, ((TextView)title).getEllipsize());
            LinearLayout tools = (LinearLayout)card.getChildAt(2);
            assertEquals(View.GONE, tools.getVisibility());
            assertFalse(mark.performClick());
            assertFalse(card.performClick());
            assertFalse(line.getChildAt(1).performClick());
            assertFalse(tags.performClick());
            assertEquals(View.GONE,raw.getVisibility());
            arrow.performClick();
            assertEquals(View.VISIBLE, tools.getVisibility());
            assertEquals(1, ((TextView)title).getMaxLines());
            assertFalse(row.hiddenAnswer);
            arrow.performClick();
            assertEquals(View.GONE,tools.getVisibility());
            arrow.performClick();
            String[] labels = {"원문 복사","다시 보내기","편집"};
            assertEquals(labels.length,tools.getChildCount());
            for (int i=0; i<labels.length; i++) {
                android.widget.ImageButton action = (android.widget.ImageButton)tools.getChildAt(i);
                assertNotNull(action.getDrawable());
                assertNull(action.getBackground());
                assertEquals(labels[i],action.getContentDescription());
                assertEquals(labels[i],action.getTooltipText());
                assertTrue(action.hasOnClickListeners());
            }
            tools.getChildAt(1).performClick();
            assertEquals("일정 알려줘",c.prompt.getText().toString());
            assertEquals(3,tr.items.size());
            assertTrue(card.findViewById(R.id.user)==raw);
            assertTrue(card.getChildAt(1) instanceof android.widget.ScrollView);
            android.widget.TextView request = raw.findViewById(R.id.requestText);
            LinearLayout files = raw.findViewById(R.id.userFiles);
            assertEquals(2, files.getChildCount());
            for (int i = 0; i < 2; i++) {
                android.widget.TextView file = (android.widget.TextView) files.getChildAt(i);
                assertEquals(i == 0 ? "사진.jpg" : "자료.pdf", file.getText().toString());
                assertEquals(request.getTextSize() * 1.1f, file.getTextSize(), .1f);
                assertTrue(file.getTypeface().isBold() || file.getPaint().isFakeBoldText());
                assertTrue(file.getPaint().isUnderlineText());
                assertTrue(file.hasOnClickListeners());
            }
            files.getChildAt(0).performClick();
            android.app.Dialog viewer = a.dialogs.get(a.dialogs.size() - 1);
            assertEquals("사진.jpg", ((TextView)viewer.findViewById(R.id.pageTitle)).getText().toString());
            assertTrue(((Page)viewer.findViewById(R.id.page).getTag(R.id.page)).isFullscreen(1000));
            viewer.dismiss();
            assertFalse(request.getTypeface().isBold());
            assertEquals(android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, a.theme.font*.94f*.8f, a.getResources().getDisplayMetrics()), request.getTextSize(),.1f);
            View original = card.getChildAt(1);
            CharSequence savedText = request.getText();
            request.setText("1\n2\n3\n4\n5\n6\n7");
            original.measure(View.MeasureSpec.makeMeasureSpec(320, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
            original.layout(0, 0, 320, original.getMeasuredHeight());
            assertEquals(7, request.getLineCount());
            assertEquals(original.getPaddingTop() + raw.getTop() + request.getTop()
                    + request.getTotalPaddingTop() + request.getLayout().getLineTop(5), original.getHeight());
            assertTrue(original.canScrollVertically(1));
            request.setText(savedText);
            assertNull(raw.getBackground());
            assertEquals(View.GONE,raw.findViewById(R.id.meta).getVisibility());
            title.performClick();
            assertEquals(View.VISIBLE,raw.getVisibility());
            assertTrue(row.hiddenAnswer);
            assertEquals(View.GONE,brand.getVisibility());
            tr.onBindViewHolder(cell,0);
            assertTrue(row.hiddenAnswer);
            chipLine(header).getChildAt(0).performClick();
            assertFalse(row.hiddenAnswer);
            assertEquals(View.VISIBLE,brand.getVisibility());
            tr.upsert(obj("turn_id","reply","status","running"),false);
            assertEquals(0,tr.owner(2));
            tr.onBindViewHolder(cell,0);
            assertNotNull(Transcript.childRow(row,"reply"));
            assertSame(row,row.findViewById(R.id.intentAsk).getParent());
            tr.onBindViewHolder(cell,0,java.util.List.of("reply"));
            a.theme.prefs.edit().remove(IntentTimeline.KEY).apply();
            assertEquals(2,tr.owner(2));
            tr.onBindViewHolder(cell,2);
            assertEquals(View.GONE,header.getVisibility());
            assertEquals(View.VISIBLE,row.getVisibility());
            LinearLayout.LayoutParams restored = (LinearLayout.LayoutParams) answer.getLayoutParams();
            assertEquals(0, restored.leftMargin);
            assertEquals(0, restored.rightMargin);
            assertEquals("next",str(tr.items.get(1),"turn_id"));
        }
    }

    @org.robolectric.annotation.GraphicsMode(org.robolectric.annotation.GraphicsMode.Mode.NATIVE)
    @Test public void railReturnsAfterExpandedWeatherTableLeavesViewport() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("scroll-rail",0);
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            a.account.edit().putBoolean("intent:weather:fold",true).apply();
            Chat c = a.primary;
            c.topics.sync();
            c.transcript.clear();
            String answer = "**주말에는 추위가 이어질** 전망이에요.\n\n"
                    + "|날짜|날씨|최저 / 최고|\n|---|---|---:|\n"
                    + "|1/2 토|대체로 맑음|-13 / -1 °C|\n".repeat(28);
            c.transcript.upsert(obj("turn_id","weather","status","completed","input",obj("content","수원 날씨"),
                    "message",obj("content",answer)),false);
            c.transcript.upsert(obj("turn_id","next","status","completed","input",obj("content","스탠드 켜기"),
                    "message",obj("content","완료")),false);
            c.history.keepPosition(0,0);
            int width=a.theme.dp(360),height=a.theme.dp(480);
            Runnable layout=()->{
                c.list.measure(View.MeasureSpec.makeMeasureSpec(width,View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(height,View.MeasureSpec.EXACTLY));
                c.list.layout(0,0,width,height);
            };
            layout.run();
            MessageLayout first=(MessageLayout)c.history.findViewByPosition(0);
            assertTrue(first.hiddenAnswer);
            LinearLayout header = first.findViewById(R.id.intentHeader);
            LinearLayout card = (LinearLayout)header.getChildAt(1);
            assertEquals(View.GONE,chipLine(header).getChildAt(3).getVisibility());
            assertEquals(card.getPaddingTop() + chipLine(header).getHeight() + card.getPaddingBottom(),
                    card.getHeight());
            assertEquals("수원 날씨", ((TextView)chipLine(header).getChildAt(0)).getText().toString());
            chipLine(header).getChildAt(0).performClick();
            c.history.keepPosition(0,0);
            layout.run();
            int originalTop = first.getTop();
            for (int i = 0; i < 8; i++) wheel(c.list, -.005f);
            assertTrue(first.getTop() < originalTop);
            wheel(c.list, -1f);
            assertTrue(originalTop - first.getTop() >= a.theme.dp(64));
            wheel(c.list, 2f);
            assertEquals(originalTop, first.getTop());
            int color=android.graphics.Color.BLACK;
            android.graphics.Bitmap screen=android.graphics.Bitmap.createBitmap(width,height,android.graphics.Bitmap.Config.ARGB_8888);
            android.graphics.Canvas canvas=new android.graphics.Canvas(screen);
            for (int scroll : new int[]{0,height,10*height,-height,-10*height}) {
                c.list.scrollBy(0,scroll);
                screen.eraseColor(a.theme.bgBase);
                c.list.draw(canvas);
                MessageLayout row=(MessageLayout)c.history.findViewByPosition(0);
                if (scroll==10*height) {
                    assertTrue(row==null || row.getBottom()<=c.list.getPaddingTop());
                    continue;
                }
                assertNotNull(row);
                View pin=row.findViewById(R.id.intentHeader);
                int x=row.getLeft()+a.theme.dp(IntentTimeline.AXIS_DP);
                int y=Math.round(row.getY()+pin.getY())+pin.getHeight()+a.theme.dp(4);
                assertEquals("rail below chip after scroll "+scroll,color,screen.getPixel(x,y));
                assertEquals(color,screen.getPixel(x,height/2));
                if (scroll < 0) {
                    // Replay only the viewport pass. A cached row need not run dispatchDraw again.
                    screen.eraseColor(a.theme.bgBase);
                    var state = new androidx.recyclerview.widget.RecyclerView.State();
                    for (int i = 0; i < c.list.getItemDecorationCount(); i++)
                        c.list.getItemDecorationAt(i).onDrawOver(canvas,c.list,state);
                    assertEquals("rail on cached return",color,screen.getPixel(x,y));
                    assertEquals(color,screen.getPixel(x,height/2));
                    assertEquals(a.theme.bgBase,screen.getPixel(x, Math.round(row.getY()+pin.getY())+1));
                }
            }
            android.widget.TextView text=c.history.findViewByPosition(0).findViewById(R.id.content);
            assertTrue(text.getText().toString().startsWith("주말에는"));
            assertEquals(0,text.getScrollY());
            assertTrue(text.getBaseline()+text.getPaint().getFontMetricsInt().top>=0);
        }
    }

    @Test public void dismissedMiddleTurnLeavesLastVisibleRail() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("middle-turn",0);
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            Chat c = a.primary;
            c.topics.sync();
            assertEquals(Math.round(c.topics.topPadding / 3f), c.list.getPaddingTop());
            assertEquals(c.list.getPaddingLeft(),c.list.getPaddingRight());
            Transcript tr = c.transcript;
            tr.clear();
            JSONObject input = obj("content","온도");
            tr.upsert(obj("turn_id","root","input",input,"status","completed"),false);
            tr.upsert(obj("turn_id","middle","input",input,"status","cancelled"),false);
            tr.upsert(obj("turn_id","follow","input",input,"status","completed","intent_parent","root"),false);
            Transcript.Cell cell = tr.onCreateViewHolder(c.list,0);
            tr.onBindViewHolder(cell,1);
            MessageLayout row = (MessageLayout)cell.itemView;
            assertFalse(tr.lastVisible(0));
            row.dismissFailure.run();
            assertTrue(tr.lastVisible(0));
            tr.onBindViewHolder(cell,1);
            assertEquals(0, ((android.view.ViewGroup.MarginLayoutParams)row.getLayoutParams()).bottomMargin);
            tr.onBindViewHolder(cell,0);
            assertNotNull(Transcript.childRow(row,"follow"));
            tr.upsert(obj("turn_id","resume","intent_parent","root","status","queued"),false);
            tr.upsert(obj("turn_id","resume","status","completed","message",obj("content","연결 후 응답")),false);
            tr.onBindViewHolder(cell,0);
            View resumed = Transcript.childRow(row,"resume");
            assertNotNull(resumed);
            assertEquals(View.GONE,resumed.findViewById(R.id.user).getVisibility());
            assertTrue(tr.lastVisible(0));
            assertNotNull(row.rail);
            assertEquals(a.theme.dp(20), c.list.getPaddingLeft()+a.theme.dp(IntentTimeline.AXIS_DP));
            a.account.edit().remove("dismissed:middle").apply();
            assertFalse(tr.lastVisible(0));
        }
    }

    @Test public void editChipWithoutSendingOrResettingDraft() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("chip-edit-test",0);
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            var api = new ConversationTest.Fake() {
                volatile JSONObject edit;
                @Override JSONObject request(String url, String method, Object payload, String key) throws Exception {
                    if (url.endsWith("/intent-chip")) {
                        assertEquals("PUT", method);
                        assertTrue(url.endsWith("/turns/root/intent-chip"));
                        edit = (JSONObject)payload;
                        return obj("intent_chip",obj("title",str(edit,"title"), "keywords",arr(edit,"keywords"),
                                "edited",true, "icon","home"));
                    }
                    return super.request(url,method,payload,key);
                }
            };
            a.api = api;
            a.connected = true;
            Chat c = a.primary;
            c.current = obj("session_id",ConversationTest.second);
            Transcript tr = c.transcript;
            tr.clear();
            JSONObject turn = obj("turn_id","root","status","completed","input",obj("content","원래 질문"),
                    "intent_chip",obj("title","집 온도","keywords",new JSONArray().put("오늘")));
            tr.upsert(turn,false);
            Transcript.Cell cell = tr.onCreateViewHolder(c.list,0);
            tr.onBindViewHolder(cell,0);
            ChatPrompt draft = cell.itemView.findViewById(R.id.topicPrompt);
            draft.setText("후속 초안");
            LinearLayout header = cell.itemView.findViewById(R.id.intentHeader);
            chipLine(header).getChildAt(2).performClick();
            LinearLayout tools = (LinearLayout)((LinearLayout)header.getChildAt(1)).getChildAt(2);
            View edit = tools.getChildAt(2);
            assertEquals("편집",edit.getContentDescription());
            edit.performClick();
            var dialog = a.dialogs.get(a.dialogs.size()-1);
            LinearLayout body = dialog.findViewById(R.id.body);
            assertEquals("집 온도", chipField(body,"제목").getText().toString());
            chipField(body,"제목").setText("취소할 제목");
            assertNotNull(chipText(body,"취소할 제목"));
            chipText(dialog.findViewById(R.id.pageHeader),"원문 복원").performClick();
            assertEquals("집 온도",chipField(body,"제목").getText().toString());
            CardTest.find(dialog.findViewById(R.id.decisions),"취소").performClick();
            org.robolectric.Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            assertNull(api.edit);
            edit.performClick();
            dialog = a.dialogs.get(a.dialogs.size()-1);
            body = dialog.findViewById(R.id.body);
            chipField(body,"제목").setText("난방 확인");
            chipField(body,"키워드 1").setText("거실");
            chipField(body,"키워드 2").setText("저녁");
            assertNotNull(chipText(body,"#거실"));
            assertNotNull(chipText(body,"#저녁"));
            CardTest.find(dialog.findViewById(R.id.decisions),"저장").performClick();
            ConversationTest.await(()->child(turn,"intent_chip").optBoolean("edited"));
            assertEquals("난방 확인",str(api.edit,"title"));
            assertEquals("저녁",arr(api.edit,"keywords").getString(1));
            assertEquals("원래 질문",str(child(turn,"input"),"content"));
            tr.onBindViewHolder(cell,0);
            assertEquals("후속 초안",draft.getText().toString());
            assertNull(api.clarificationReply);
        }
    }

    private static View chipText(View root,String name) {
        java.util.ArrayList<View> matches = new java.util.ArrayList<>();
        root.findViewsWithText(matches,name,View.FIND_VIEWS_WITH_TEXT);
        for (View v:matches) if (!(v instanceof android.widget.EditText)) return v;
        throw new AssertionError(name);
    }

    private static android.widget.EditText chipField(View root,String name) {
        java.util.ArrayList<View> matches = new java.util.ArrayList<>();
        root.findViewsWithText(matches,name,View.FIND_VIEWS_WITH_CONTENT_DESCRIPTION);
        for (View v:matches) if (v instanceof android.widget.EditText field) return field;
        throw new AssertionError(name);
    }

    @Test public void cancelledRepliesAndRetryStayInPlace() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            a.account=a.getSharedPreferences("failed-row-test",0);
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            Chat c=a.primary;
            Transcript tr=c.transcript;
            tr.clear();
            JSONObject question=obj("content","조회");
            tr.upsert(obj("turn_id","root","input",question,"status","completed"),false);
            tr.upsert(obj("turn_id","stop","intent_parent","root","input",question,"status","cancelled"),false);
            tr.upsert(obj("turn_id","other","input",question,"status","failed"),false);
            Transcript.Cell cell=tr.onCreateViewHolder(c.list,0);
            tr.onBindViewHolder(cell,0);
            assertNotNull(Transcript.childRow(cell.itemView,"stop"));
            assertNotNull(((MessageLayout)Transcript.childRow(cell.itemView,"stop")).dismissFailure);
            tr.onBindViewHolder(cell,2);
            MessageLayout row=(MessageLayout)cell.itemView;
            assertTrue(row.hiddenAnswer);
            assertNotNull(row.dismissFailure);
            row.dismissFailure.run();
            assertTrue(IntentTimeline.hidden(c,tr.items.get(2)));
            tr.upsert(obj("turn_id","again","intent_parent","root","input",question,"status","completed",
                    "intent_attempts",new JSONArray().put(obj("turn_id","stop","status","cancelled"))),false);
            assertEquals(3,tr.items.size());
            assertEquals(1,tr.find("again"));
            assertEquals(0,tr.owner(1));
            tr.onBindViewHolder(cell,0);
            assertNotNull(Transcript.childRow(row,"again"));
            assertNull(row.dismissFailure);
        }
    }

    @Test public void threadInputsAndTwoStepBack() throws Exception {
        try(var controller=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=controller.get();
            ConversationTest.Fake fake=new ConversationTest.Fake();
            a.account=a.getSharedPreferences("thread-test",0);
            a.api=fake;
            a.connected=true;
            a.models.add(fake.model);
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            Chat c=a.primary;
            c.startNewChat("intent");
            assertTrue(c.collapsed && c.topics.showing);
            c.open(ConversationTest.second);
            ConversationTest.await(()->ConversationTest.second.equals(c.sid()) && c.send.isEnabled());
            assertEquals(View.VISIBLE,c.topics.pencil.getVisibility());
            assertEquals(View.GONE,c.view.findViewById(R.id.composer).getVisibility());
            assertFalse(c.topics.showing);
            c.topics.pencil.performClick();
            assertEquals(View.GONE,c.topics.pencil.getVisibility());
            assertTrue(c.collapsed && c.topics.showing);
            assertFalse(c.prompt.hasFocus());
            c.expand();
            assertTrue(c.topics.back());
            assertTrue(c.collapsed && c.topics.showing);
            c.topics.back();
            assertFalse(c.topics.showing);
            c.topics.pencil.performClick();
            c.expand();
            c.prompt.setText("새 주제 초안");
            c.topics.back();
            assertTrue(c.topics.showing && !c.collapsed && !c.prompt.hasFocus());
            c.topics.back();
            c.topics.pencil.performClick();
            assertTrue(c.topics.showing && !c.collapsed && !c.prompt.hasFocus());
            c.topics.close(false);
            for(String id:new String[]{"one","two"})
                c.transcript.upsert(obj("turn_id",id,"status","completed","input",obj("content",id),
                        "message",obj("content","확인")),false);
            Transcript.Cell cell=c.transcript.onCreateViewHolder(c.list,0);
            ChatPrompt field=cell.itemView.findViewById(R.id.topicPrompt);
            c.transcript.onBindViewHolder(cell,0);
            View send = cell.itemView.findViewById(R.id.topicSend);
            View ask = cell.itemView.findViewById(R.id.intentAsk);
            assertEquals(View.VISIBLE,send.getVisibility());
            assertEquals(5,field.getMaxLines());
            assertTrue(field.isVerticalScrollBarEnabled());
            int width=View.MeasureSpec.makeMeasureSpec(a.theme.dp(300),View.MeasureSpec.EXACTLY);
            ask.measure(width,0);
            int normal=ask.getMeasuredHeight();
            assertTrue(normal >= a.theme.dp(40));
            assertTrue(field.requestFocus());
            assertEquals(View.VISIBLE,send.getVisibility());
            assertFalse(send.isEnabled());
            assertEquals(5,field.getMaxLines());
            ask.measure(width,0);
            assertEquals(normal,ask.getMeasuredHeight());
            assertTrue(field.isVerticalScrollBarEnabled());
            assertFalse(field.isScrollbarFadingEnabled());
            assertNotNull(field.getVerticalScrollbarThumbDrawable());
            String longDraft = "첫 초안\n둘째 줄\n셋째 줄\n넷째 줄\n다섯째 줄\n여섯째 줄\n마지막 줄";
            field.setText(longDraft);
            ask.measure(width,0);
            ask.layout(0,0,ask.getMeasuredWidth(),ask.getMeasuredHeight());
            assertTrue(field.canScrollVertically(1) || field.canScrollVertically(-1));
            int multiline=ask.getMeasuredHeight();
            field.clearFocus();
            assertTrue(field.isVerticalScrollBarEnabled());
            assertEquals(View.VISIBLE,send.getVisibility());
            ask.measure(width,0);
            assertEquals(multiline,ask.getMeasuredHeight());
            assertTrue(field.requestFocus());
            assertEquals(longDraft,field.getText().toString());
            field.setSelection(2);
            c.transcript.onBindViewHolder(cell,0);
            assertTrue(field.hasFocus());
            assertEquals(2, field.getSelectionStart());
            assertEquals(longDraft,field.getText().toString());
            assertTrue(cell.itemView.findViewById(R.id.topicAttach).hasOnClickListeners());
            c.draft.files.add(obj("name","new.txt","kind","text","text","new"));
            c.draft.filesFor("one").add(obj("name","thread.txt","kind","text","text","thread"));
            c.draft.filesFor("two").add(obj("name","other.txt","kind","text","text","other"));
            field.setText("첫 초안");
            c.transcript.onBindViewHolder(cell,1);
            assertTrue(send.isEnabled());
            LinearLayout picked = cell.itemView.findViewById(R.id.topicFiles);
            assertTrue(((TextView)picked.getChildAt(0)).getText().toString().contains("other.txt"));
            assertEquals(0,field.length());
            field.setText("두 번째");
            c.transcript.onBindViewHolder(cell,0);
            assertEquals("첫 초안",field.getText().toString());
            assertTrue(field.requestFocus());
            assertTrue(send.isEnabled());
            send.performClick();
            ConversationTest.await(()->fake.clarificationReply!=null && !c.draft.replies.containsKey("one"));
            assertEquals("one",str(fake.clarificationReply,"intent_parent"));
            assertEquals("첫 초안",str(fake.clarificationReply,"message"));
            assertEquals(1,arr(fake.clarificationReply,"attachments").length());
            assertEquals("thread.txt",str(arr(fake.clarificationReply,"attachments").optJSONObject(0),"name"));
            assertTrue(c.draft.filesFor("one").isEmpty());
            assertEquals(1,c.draft.filesFor("two").size());
            assertEquals(1,c.draft.files.size());
            assertEquals("두 번째",c.draft.replies.get("two"));
            assertEquals("새 주제 초안",c.prompt.getText().toString());
            assertTrue(fake.clarificationReply.optBoolean("show_intent"));
            a.theme.prefs.edit().remove(IntentTimeline.KEY).apply();
            c.controls();
            assertEquals(View.GONE,c.topics.pencil.getVisibility());
            assertEquals(View.VISIBLE,c.prompt.getVisibility());
        }
    }
}
