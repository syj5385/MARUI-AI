package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.os.Looper;
import android.view.*;
import android.widget.*;
import java.time.Duration;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35, qualifiers="ko-rKR-w390dp-h820dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class InputSelectionTest {
    private static void idle(long ms) {
        Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(ms));
    }

    private static Chat chat(MainActivity a) {
        a.account=a.getSharedPreferences("input-test",0);
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
        Chat c=a.primary;
        c.topics.sync();
        c.transcript.clear();
        return c;
    }

    @Test public void enterKeepsEditorInNonTouchMode() throws Exception {
        try(var ctl=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=ctl.get();
            Chat c=chat(a);
            ConversationTest.Fake fake=new ConversationTest.Fake();
            a.api=fake;
            a.connected=true;
            a.models.add(fake.model);
            c.open(ConversationTest.second);
            ConversationTest.await(()->ConversationTest.second.equals(c.sid()) && c.send.isEnabled());
            c.transcript.clear();
            c.transcript.upsert(obj("turn_id","root","status","completed","input",obj("content","질문"),
                    "message",obj("content","긴 문단입니다.\n\n".repeat(35))),false);
            c.history.showEnd();
            idle(500);
            View row=c.history.findViewByPosition(0);
            ChatPrompt field=row.findViewById(R.id.topicPrompt);
            assertTrue(field.requestFocus());
            field.setText("다음 질문");
            Object info=org.robolectric.util.ReflectionHelpers.getField(field,"mAttachInfo");
            org.robolectric.util.ReflectionHelpers.setField(info,"mInTouchMode",false);
            assertTrue(c.list.canScrollVertically(-1));
            assertFalse(ThreadComposer.hardwareEnter(new KeyEvent(0,1,0,KeyEvent.KEYCODE_ENTER,0,KeyEvent.META_SHIFT_ON),field));
            field.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_ENTER));
            field.dispatchKeyEvent(new KeyEvent(KeyEvent.ACTION_UP,KeyEvent.KEYCODE_ENTER));
            assertTrue(field.hasFocus());
            ConversationTest.await(()->fake.clarificationReply!=null && !c.draft.replies.containsKey("root"));
            assertEquals("root",str(fake.clarificationReply,"intent_parent"));
            idle(500);
            assertTrue(c.list.canScrollVertically(-1));
            assertTrue(field.hasFocus());
        }
    }

    static void dispatch(AnswerSelection box, TextView target, int offset, int action, boolean mouse) {
        int[] pos=new int[2];
        target.getLocationOnScreen(pos);
        var layout=target.getLayout();
        int line=layout.getLineForOffset(offset);
        var coords=new MotionEvent.PointerCoords();
        coords.x=pos[0]+target.getTotalPaddingLeft()+layout.getPrimaryHorizontal(offset);
        coords.y=pos[1]+target.getTotalPaddingTop()+(layout.getLineTop(line)+layout.getLineBottom(line))/2f;
        var props=new MotionEvent.PointerProperties();
        props.toolType=mouse?MotionEvent.TOOL_TYPE_MOUSE:MotionEvent.TOOL_TYPE_FINGER;
        MotionEvent e=MotionEvent.obtain(0,10,action,1,new MotionEvent.PointerProperties[]{props},
                new MotionEvent.PointerCoords[]{coords},0,mouse?MotionEvent.BUTTON_PRIMARY:0,1,1,1,0,
                mouse?InputDevice.SOURCE_MOUSE:InputDevice.SOURCE_TOUCHSCREEN,0);
        box.getLocationOnScreen(pos);
        e.offsetLocation(-pos[0],-pos[1]);
        try { assertTrue(box.dispatchTouchEvent(e)); } finally { e.recycle(); }
    }

    @Test public void dragMouseAcrossTableAndCopy(){ select(true); }
    @Test public void touchWaitsForLongPress(){ select(false); }
    private void select(boolean mouse) {
        try(var ctl=Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a=ctl.get();
            Chat c=chat(a);
            var box=(AnswerSelection)a.getLayoutInflater().inflate(R.layout.view_markdown,null);
            a.setContentView(box);
            String source="first line\n\n**second**\n\n|A|B|\n|---|---|\n|1|2|\n\nlast line";
            box.bind(a,c.list,"id",source,16);
            idle(300);
            TextView first=(TextView)box.getChildAt(0),last=(TextView)box.getChildAt(2);
            dispatch(box,first,1,MotionEvent.ACTION_DOWN,mouse);
            if (!mouse) {
                assertNull(a.selection);
                idle(ViewConfiguration.getLongPressTimeout()+10);
            }
            assertSame(box,a.selection);
            dispatch(box,last,4,MotionEvent.ACTION_MOVE,mouse);
            dispatch(box,last,4,MotionEvent.ACTION_UP,mouse);
            String expected=(mouse?"irst":"first")+" line\n\nsecond\n\nA\tB\n1\t2\n\nlast";
            assertEquals(expected,box.selected());
            box.bind(a,c.list,"id",source,16);
            assertEquals(expected,box.selected());
            a.dispatchKeyEvent(new KeyEvent(0,1,0,KeyEvent.KEYCODE_C,0,KeyEvent.META_CTRL_ON));
            assertNull(a.selection);
            assertEquals(expected,a.getSystemService(android.content.ClipboardManager.class)
                    .getPrimaryClip().getItemAt(0).getText().toString());
        }
    }
}
