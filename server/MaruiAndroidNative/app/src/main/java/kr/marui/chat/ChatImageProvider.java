package kr.marui.chat;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.List;
import java.util.UUID;

public final class ChatImageProvider extends ContentProvider {
    private static final long CACHE_AGE_MS = 24L * 60 * 60 * 1000;

    static Uri stage(Context context, String name, byte[] data) throws IOException {
        File root = new File(context.getCacheDir(), "shared-chat-images");
        File[] previous = root.listFiles();
        if (previous != null) {
            long cutoff = System.currentTimeMillis() - CACHE_AGE_MS;
            for (File folder : previous) {
                if (folder.lastModified() >= cutoff) continue;
                File[] files = folder.listFiles();
                if (files != null) for (File file : files) file.delete();
                folder.delete();
            }
        }

        String id = UUID.randomUUID().toString();
        File folder = new File(root, id);
        if (!folder.mkdirs()) throw new IOException("Cannot create share directory");
        try (FileOutputStream stream = new FileOutputStream(new File(folder, name))) {
            stream.write(data);
        }
        return new Uri.Builder()
                .scheme("content")
                .authority(context.getPackageName() + ".chat-images")
                .appendPath(id)
                .appendPath(name)
                .build();
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    private File fromUri(Uri uri) {
        List<String> path = uri.getPathSegments();
        if (path.size() != 2
                || !path.get(0).matches("[a-f0-9-]{36}")
                || path.get(1).startsWith(".")
                || path.get(1).contains("/")
                || path.get(1).contains("\\")
                || Gateway.imageMime(path.get(1)) == null) {
            throw new IllegalArgumentException("Invalid image URI");
        }
        return new File(
                getContext().getCacheDir(),
                "shared-chat-images/" + path.get(0) + "/" + path.get(1));
    }

    @Override
    public String getType(Uri uri) {
        String name = fromUri(uri).getName();
        return Gateway.imageMime(name);
    }

    @Override
    public Cursor query(
            Uri uri, String[] projection, String selection, String[] args, String order) {
        File file = fromUri(uri);
        String[] columns =
                projection != null
                        ? projection
                        : new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor result = new MatrixCursor(columns, 1);
        if (!file.isFile()) return result;
        Object[] row = new Object[columns.length];
        for (int index = 0; index < columns.length; index++) {
            if (OpenableColumns.DISPLAY_NAME.equals(columns[index])) row[index] = file.getName();
            if (OpenableColumns.SIZE.equals(columns[index])) row[index] = file.length();
        }
        result.addRow(row);
        return result;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("Read-only image");
        return ParcelFileDescriptor.open(fromUri(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int delete(Uri uri, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException();
    }
}
