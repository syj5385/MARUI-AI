package kr.marui.chat;

import static org.junit.Assert.*;
import android.net.Uri;
import java.io.*;
import java.util.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35)
public class AttachmentTest {
    @Test public void binarySelectionKeepsUrisLocal() throws Exception {
        List<JSONObject> selected = new ArrayList<>();
        for (int i = 0; i < 10; i++) selected.add(new Media.Selected(
                Uri.parse("content://local-only/" + i), 50L << 20, i + ".txt", "text"));
        JSONArray files = new JSONArray(selected);
        JSONObject meta = new JSONObject().put("attachments", files);
        Media.Upload body = (Media.Upload) Media.Upload.prepare(null, meta, files);
        assertEquals(10, body.parts().size());
        assertFalse(body.body().toString().contains("local-only"));
        assertEquals(Media.MAX_BYTES, files.getJSONObject(0).getLong("binary_size"));
        byte[] data = new byte[17 << 20];
        assertEquals(data.length, Media.copy(new ByteArrayInputStream(data), null, Media.MAX_BYTES));
        assertThrows(IOException.class, () -> Media.copy(new ByteArrayInputStream(data), null, 16 << 20));
    }
}
