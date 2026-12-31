package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;
import android.os.Looper;
import android.view.View;
import android.widget.*;
import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import java.util.concurrent.TimeUnit;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class KeyManagerTest {
    static class Fake extends Gateway {
        JSONObject saved;
        @Override JSONObject request(String path, String method, Object body, String key) {
            assertTrue(path.startsWith("/v1/admin/"));
            if (method.equals("GET")) return obj("data", new JSONArray());
            if (path.endsWith("/login")) return obj();
            saved = (JSONObject) body;
            return obj("owner_id", "abc", "display_name", str(saved, "display_name"),
                    "purpose", str(saved, "purpose"), "backends", arr(saved, "access"), "can_copy", true);
        }
    }

    void finish(KeyManager manager) throws Exception {
        manager.requests.submit(() -> {}).get(5, TimeUnit.SECONDS);
        Shadows.shadowOf(Looper.getMainLooper()).idle();
    }

    @Test public void responsiveCreateAndEdit() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            Fake api = new Fake();
            KeyManager manager = new KeyManager(controller.get(), api);
            Page page = manager.p;
            ((EditText)page.body.findViewById(R.id.field)).setText("test");
            page.footer.getChildAt(0).performClick();
            finish(manager);
            assertTrue(manager.signedIn);
            assertEquals(View.GONE, manager.sheet.getVisibility());
            manager.add.performClick();
            EditText name = (EditText) page.body.getChildAt(2);
            EditText purpose = (EditText) page.body.getChildAt(4);
            name.setText("마루");
            purpose.setText("테스트");
            View panes = manager.panes;
            assertEquals(View.VISIBLE, manager.shade.getVisibility());
            panes.measure(View.MeasureSpec.makeMeasureSpec(900, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(580, View.MeasureSpec.EXACTLY));
            panes.layout(0, 0, 900, 580);
            assertEquals(View.GONE, manager.shade.getVisibility());
            assertEquals(manager.sidebar.getRight(), manager.sheet.getLeft());
            assertEquals(View.VISIBLE, manager.sidebar.getVisibility());
            assertEquals(View.VISIBLE, manager.sheet.getVisibility());
            assertEquals("테스트", purpose.getText().toString());
            page.footer.getChildAt(2).performClick();
            finish(manager);
            assertEquals("테스트", str(manager.selected, "purpose"));
            assertEquals("내 키  1", manager.count.getText().toString());
            assertEquals(4, ((LinearLayout) manager.list.getChildAt(0)).getChildCount());
            ((LinearLayout) manager.list.getChildAt(0)).getChildAt(3).performClick();
            ((EditText) page.body.getChildAt(4)).setText("변경");
            page.footer.getChildAt(2).performClick();
            finish(manager);
            assertEquals(1, manager.keys.size());
            assertEquals("변경", str(manager.selected, "purpose"));
            assertEquals(3, api.saved.length());
            assertFalse(api.saved.has("runner_enabled"));
            page.close();
            Shadows.shadowOf(Looper.getMainLooper()).idle();
        }
    }
}
