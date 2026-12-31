package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;
import android.view.*;
import android.widget.TextView;
import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w360dp-h720dp")
public class KnowledgeTest {
    @Test public void oldKey() throws Exception { check(false); }
    @Test public void topicKey() throws Exception { check(true); }

    static TextView find(View view, String text) {
        if (view instanceof TextView t && text.contentEquals(t.getText())) return t;
        if (view instanceof ViewGroup g) {
            for (int i = 0; i < g.getChildCount(); i++) {
                TextView match = find(g.getChildAt(i), text);
                if (match != null) return match;
            }
        }
        return null;
    }

    void check(boolean modern) throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.connected = true;
            a.account = a.getSharedPreferences("memory-layout",0);
            String file = modern ? "knowledge/travel.md" : "MEMORY.md";
            String base = "/v1/settings/memory";
            a.api = new Fake() {
                @Override JSONObject request(String path, String method, Object body, String key) {
                    if (path.equals(base+"/search-folders")) {
                        assertEquals("PUT", method);
                        assertEquals("meetings/", str((JSONObject)body,"path"));
                        assertFalse(((JSONObject)body).optBoolean("enabled", true));
                        return obj("search_folders", new JSONArray()
                                .put(obj("path","meetings/","enabled",false))
                                .put(obj("path","meetings/2026/","enabled",true,"inherited",true)));
                    }
                    assertEquals("GET", method);
                    if (path.equals(base+"/documents")) {
                        JSONObject data = obj("paths", new JSONArray().put(file).put("memory/").put("meetings/empty/"));
                        set(data,"search_folders",new JSONArray()
                                .put(obj("path","meetings/","enabled",true))
                                .put(obj("path","meetings/2026/","enabled",true)));
                        if (modern) set(data,"memory_layout","knowledge");
                        return data;
                    }
                    assertEquals(base+"/documents/"+file, path);
                    return obj("content",modern ? "---\ndescription: 여행 정보\n---\n# 제목\n기록 확인" : "기록 확인", "revision","v1");
                }
            };
            new Settings(a.primary).documents(base);
            View root = a.dialogs.get(0).getWindow().getDecorView();
            String label = modern ? "travel.md" : file;
            await(() -> find(root, label) != null);
            assertNotNull(find(root, "meetings/empty/"));
            View expand = find(root, "장기기억 검색 폴더");
            while (!expand.isClickable()) expand = (View)expand.getParent();
            expand.performClick();
            View row = (View)find(root,"meetings/").getParent();
            while (!row.isClickable()) row = (View)row.getParent();
            row.performClick();
            await(() -> {
                View parent = (View)find(root,"meetings/").getParent();
                while (parent.findViewById(R.id.choice)==null) parent=(View)parent.getParent();
                android.widget.Switch toggle=parent.findViewById(R.id.choice);
                return toggle.isEnabled() && !toggle.isChecked();
            });
            expand.performClick();
            String message = Shadows.shadowOf(root).innerText();
            assertEquals(modern,message.contains("날짜별 일지"));
            assertEquals(modern,message.contains("description"));
            assertEquals(modern,message.contains("자동 기억 선택에서 제외"));
            assertEquals(!modern,message.contains("MEMORY.md"));
            View target = find(root, label);
            while (!target.isClickable()) target = (View)target.getParent();
            if (modern) {
                assertEquals(file, String.valueOf(target.getContentDescription()));
                assertEquals(View.GONE, target.getVisibility());
                View folder = find(root, "knowledge/");
                assertNotNull(folder);
                while (!folder.isClickable()) folder = (View) folder.getParent();
                folder.performClick();
                assertEquals(View.VISIBLE, target.getVisibility());
            }
            target.performClick();
            await(() -> a.dialogs.size()==2 && Shadows.shadowOf(a.dialogs.get(1).getWindow().getDecorView()).innerText().contains("기록 확인"));
            assertEquals(modern, Shadows.shadowOf(a.dialogs.get(1).getWindow().getDecorView()).innerText().contains("여행 정보"));
        }
    }
}
