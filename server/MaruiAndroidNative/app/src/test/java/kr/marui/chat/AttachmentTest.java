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
        for (int i = 0; i < 11; i++) selected.add(new Media.Selected(
                Uri.parse("content://local-only/" + i), 40L << 20, i + ".txt", "text"));
        JSONArray files = new JSONArray(selected);
        JSONObject meta = new JSONObject().put("attachments", files);
        Media.Upload body = (Media.Upload) Media.Upload.prepare(null, meta, files);
        assertEquals(11, body.parts().size());
        assertFalse(body.body().toString().contains("local-only"));
        assertEquals(440L << 20, Media.bytes(selected));
        assertEquals(40L << 20, files.getJSONObject(0).getLong("binary_size"));
        byte[] data = new byte[17 << 20];
        assertEquals(data.length, Media.copy(new ByteArrayInputStream(data), null, Media.MAX_BYTES));
        assertThrows(IOException.class, () -> Media.copy(new ByteArrayInputStream(data), null, 16 << 20));
    }

    @Test public void streamManyPhotosAndArbitraryFiles() throws Exception {
        JSONArray selected = new JSONArray();
        for (int i=0;i<8;i++)
            selected.put(Json.obj("kind","image","name","a.jpg","source_size",100,
                    "frames",new JSONArray().put("/9j//9k=")));
        selected.put(new Media.Selected(Uri.parse("content://local-only/b"), 60L << 20, "noext", "file"));
        JSONObject meta = new JSONObject().put("attachments", selected);
        Media.Upload body = (Media.Upload) Media.Upload.prepare(null,meta,selected);
        assertEquals(9,body.parts().size());
        assertEquals(5,((byte[])body.parts().get(0)).length);
        assertEquals(5,meta.getJSONArray("attachments").getJSONObject(0).getJSONArray("frame_sizes").getInt(0));
        assertFalse(meta.toString().contains("local-only"));
        assertFalse(meta.toString().contains("/9j/"));
        assertTrue(meta.getBoolean("keep_original"));
        assertEquals((60L << 20) + 800,Media.bytes(Json.rows(selected)));
    }
}
