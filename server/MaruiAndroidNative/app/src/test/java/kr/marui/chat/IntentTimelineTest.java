package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.view.View;
import android.widget.LinearLayout;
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
    @Test public void independentTogglesAndGroupedHistory() {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("intent-test",0);
            Chat c = a.primary;
            Transcript tr = c.transcript;
            tr.clear();
            JSONObject chip = obj("title","일정 확인","icon","calendar",
                    "keywords", new JSONArray().put("오늘").put("오후").put("두 시간"));
            tr.upsert(obj("turn_id","root","status","completed","input",obj("content","일정 알려줘"),
                    "intent_chip",chip,"message",obj("content","회의는 2시입니다.\n".repeat(50))),false);
            tr.upsert(obj("turn_id","next","status","completed","input",obj("content","날씨"),
                    "message",obj("content","맑음")),false);
            tr.upsert(obj("turn_id","reply","intent_parent","root","status","completed",
                    "input",obj("content","어디서?"),"message",obj("content","회의실")),false);
            Transcript.Cell cell = tr.onCreateViewHolder(c.list,0);
            MessageLayout row = (MessageLayout)cell.itemView;
            LinearLayout header = row.findViewById(R.id.intentHeader);
            tr.onBindViewHolder(cell,0);
            assertEquals(View.GONE,header.getVisibility());
            a.theme.prefs.edit().putString(IntentTimeline.KEY,"intent").apply();
            tr.onBindViewHolder(cell,0);
            row.measure(View.MeasureSpec.makeMeasureSpec(390,View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(0,View.MeasureSpec.UNSPECIFIED));
            row.layout(0,-100,390,row.getMeasuredHeight()-100);
            assertEquals(100f,header.getTranslationY(),.5f);
            LinearLayout card = (LinearLayout)header.getChildAt(0);
            LinearLayout line = (LinearLayout)card.getChildAt(0);
            View title = line.getChildAt(1), raw = row.findViewById(R.id.user);
            assertEquals(1,row.<LinearLayout>findViewById(R.id.intentChildren).getChildCount());
            assertEquals(View.GONE,raw.getVisibility());
            assertTrue(line.getChildAt(0) instanceof android.widget.ImageView);
            assertNotNull(((android.widget.TextView)title).getCompoundDrawablesRelative()[2]);
            LinearLayout tools = (LinearLayout)((android.view.ViewGroup)card.getChildAt(1)).getChildAt(0);
            assertEquals(View.VISIBLE, tools.getVisibility());
            tools.getChildAt(1).performClick();
            assertEquals("일정 알려줘",c.prompt.getText().toString());
            assertEquals(3,tr.items.size());
            title.performClick();
            assertTrue(card.findViewById(R.id.user)==raw);
            assertNull(raw.getBackground());
            assertEquals(View.GONE,raw.findViewById(R.id.meta).getVisibility());
            card.performClick();
            assertEquals(View.VISIBLE,raw.getVisibility());
            assertTrue(row.hiddenAnswer);
            tr.onBindViewHolder(cell,0);
            assertTrue(row.hiddenAnswer);
            header.getChildAt(0).performClick();
            assertFalse(row.hiddenAnswer);
            a.theme.prefs.edit().remove(IntentTimeline.KEY).apply();
            tr.onBindViewHolder(cell,2);
            assertEquals(View.GONE,header.getVisibility());
            assertEquals(View.VISIBLE,row.getVisibility());
            assertEquals("next",str(tr.items.get(1),"turn_id"));
        }
    }
}
