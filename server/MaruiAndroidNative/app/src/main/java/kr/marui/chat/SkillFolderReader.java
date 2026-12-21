package kr.marui.chat;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

final class SkillFolderReader {
    private final ContentResolver resolver;
    private final JSONArray files = new JSONArray();
    private int entries;
    private int total;

    SkillFolderReader(ContentResolver resolver) {
        this.resolver = resolver;
    }

    JSONObject read(Uri tree) throws Exception {
        String id = DocumentsContract.getTreeDocumentId(tree);
        Uri root = DocumentsContract.buildDocumentUriUsingTree(tree, id);
        String name;
        try (Cursor cursor =
                resolver.query(
                        root, new String[] {Document.COLUMN_DISPLAY_NAME}, null, null, null)) {
            if (cursor == null || !cursor.moveToFirst()) throw new IOException();
            name = cursor.getString(0);
        }
        readDirectory(tree, id, "");
        return new JSONObject().put("source", "folder").put("name", name).put("files", files);
    }

    private void readDirectory(Uri tree, String id, String prefix) throws Exception {
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, id);
        String[] columns = {
            Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE
        };
        try (Cursor rows = resolver.query(children, columns, null, null, null)) {
            if (rows == null) throw new IOException();
            while (rows.moveToNext()) {
                String childId = rows.getString(0);
                String name = rows.getString(1);
                if (++entries > 100 || name == null || name.contains("/") || name.equals(".."))
                    throw new IOException();
                String path = prefix + name;
                if (Document.MIME_TYPE_DIR.equals(rows.getString(2))) {
                    readDirectory(tree, childId, path + "/");
                } else {
                    if (files.length() >= 27) throw new IOException();
                    Uri uri = DocumentsContract.buildDocumentUriUsingTree(tree, childId);
                    try (InputStream input = resolver.openInputStream(uri)) {
                        if (input == null) throw new IOException();
                        ByteArrayOutputStream output = new ByteArrayOutputStream();
                        byte[] buffer = new byte[8192];
                        int n;
                        while ((n = input.read(buffer)) != -1) {
                            total += n;
                            if (total > 600000 || output.size() + n > 64000)
                                throw new IOException();
                            output.write(buffer, 0, n);
                        }
                        String content =
                                Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP);
                        files.put(
                                new JSONObject()
                                        .put("path", path)
                                        .put("encoding", "base64")
                                        .put("content", content));
                    }
                }
            }
        }
    }
}
