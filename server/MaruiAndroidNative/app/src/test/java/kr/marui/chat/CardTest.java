package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

import java.util.*;
import java.util.concurrent.CopyOnWriteArrayList;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp")
public class CardTest {
    static class Ledger extends Gateway {
        final List<String> changes = new CopyOnWriteArrayList<>();
        boolean recorded = false;

        @Override
        JSONObject request(String path, String method, Object body, String key) throws Exception {
            JSONObject entry =
                    obj(
                            "spreadsheet_id",
                            "test-sheet",
                            "amount",
                            1200,
                            "item",
                            "우유",
                            "date",
                            "2026-12-21");
            if (path.endsWith("/state"))
                return obj(
                        "state",
                        recorded
                                ? obj("receipt", obj("entry", entry, "range", "A1"))
                                : obj(
                                        "draft",
                                        obj("draft_id", "d1", "version", 1, "entry", entry)));
            if (path.endsWith("/expense/refresh")) return obj("documents", new JSONArray());
            changes.add(path);
            if (path.endsWith("/expense/confirm")) {
                recorded = true;
                throw new java.io.IOException("lost response");
            }
            return obj();
        }
    }

    static Button find(ViewGroup root, String text) {
        for (int i = 0; i < root.getChildCount(); i++) {
            View v = root.getChildAt(i);
            if (v instanceof Button b && b.getText().toString().equals(text)) return b;
            if (v instanceof ViewGroup g) {
                Button b = find(g, text);
                if (b != null) return b;
            }
        }
        return null;
    }

    @Test
    public void restoreIsReadOnlyEvenAfterLostReceipt() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Ledger api = new Ledger();
            a.api = api;
            Expense card = new Expense(a, "/demo");
            card.restore();
            ConversationTest.await(() -> find(card.page.footer, "확인하고 저장") != null);
            assertTrue(api.changes.isEmpty());
            find(card.page.footer, "확인하고 저장").performClick();
            ConversationTest.await(() -> find(card.page.footer, "상태 다시 확인") != null);
            find(card.page.footer, "상태 다시 확인").performClick();
            ConversationTest.await(() -> find(card.page.footer, "새로고침") != null);
            assertEquals(Collections.singletonList("/demo/expense/confirm"), api.changes);
        }
    }

    @Test
    public void attachmentsAndAuthBoundaries() throws Exception {
        Gateway g = new Gateway();
        for (String url :
                new String[] {
                    "https://outside.invalid/",
                    "//example.org/test",
                    "/v1/admin/keys",
                    "/conversions/../v1/settings"
                }) {
            assertThrows(java.io.IOException.class, () -> g.download(url, 4096));
        }
        assertThrows(
                java.io.IOException.class,
                () -> Gateway.read(new java.io.ByteArrayInputStream(new byte[3]), 2));
        assertThrows(java.io.IOException.class, () -> g.login("a b"));
    }
}
