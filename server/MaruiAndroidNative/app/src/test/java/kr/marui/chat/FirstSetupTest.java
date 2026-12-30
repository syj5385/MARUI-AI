package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;
import android.view.View;
import android.view.ViewGroup;
import android.widget.*;
import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w360dp-h720dp")
public class FirstSetupTest {
    @Test public void general() throws Exception { verify(false); }
    @Test public void later() throws Exception { verify(true); }

    void verify(boolean later) throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.connected = true;
            a.account = a.getSharedPreferences("demo",0);
            String id = later ? first : second;
            JSONObject sent = obj();
            a.api = new Fake() {
                @Override JSONObject request(String url,String method,Object body,String key) throws Exception {
                    if (url.equals(FirstSetup.PATH)) {
                        set(sent,"body",body);
                        return obj("reply",later ? "다음에 필요할 때 언제든 말씀해주세요" : "첫 설정을 저장했어요.");
                    }
                    JSONObject res = super.request(url,method,body,key);
                    if (url.endsWith(id)) set(res,"first_setup",obj("defaults",obj("name","마루이","address","사용자","personality","친절하고 상냥하게")));
                    return res;
                }
            };
            Chat c = a.primary;
            a.general = obj("first_setup",obj("defaults",obj("name","마루이")));
            c.open("");
            assertEquals(0, c.transcript.find(FirstSetup.ID));
            c.open(id);
            Transcript t = c.transcript;
            await(() -> id.equals(c.sid()) && t.find(FirstSetup.ID) == 0);
            Transcript.Cell cell = t.onCreateViewHolder(c.list,t.getItemViewType(0));
            t.onBindViewHolder(cell,0);
            LinearLayout card = (LinearLayout) cell.itemView;
            EditText name = (EditText) card.getChildAt(3);
            assertEquals("마루이",name.getHint().toString());
            assertEquals("",name.getText().toString());
            assertEquals(ViewGroup.LayoutParams.MATCH_PARENT, card.getLayoutParams().width);
            for (int widthDp : new int[]{320, 390, 740}) {
                int width = a.theme.dp(widthDp);
                card.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                        View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
                card.layout(0, 0, width, card.getMeasuredHeight());
                for (int i : new int[]{3, 5, 7}) {
                    View input = card.getChildAt(i);
                    assertEquals(card.getPaddingLeft(), input.getLeft());
                    assertEquals(width - card.getPaddingRight(), input.getRight());
                }
            }
            name.setText("모아");
            t.onBindViewHolder(cell,0);
            assertEquals("모아", ((EditText)card.getChildAt(3)).getText().toString());
            ((LinearLayout)card.getChildAt(8)).getChildAt(later ? 0 : 1).performClick();
            await(() -> child(t.items.get(0),"setup").has("reply"));
            assertFalse(a.general.has("first_setup"));
            assertEquals(id,child(sent,"body").getString("session_id"));
            assertEquals(later ? "" : "모아",str(child(sent,"body"),"name"));
            assertEquals(later,child(sent,"body").optBoolean("later"));
            t.onBindViewHolder(cell,0);
            assertEquals(1,card.getChildCount());
            t.onViewRecycled(cell);
        }
    }
}
