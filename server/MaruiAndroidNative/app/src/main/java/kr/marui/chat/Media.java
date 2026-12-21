package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.graphics.*;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.os.Build;
import android.provider.*;
import android.util.Base64;
import android.widget.*;

import androidx.exifinterface.media.ExifInterface;

import org.json.*;

import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.util.*;

final class Media {
    static final int FILE = 14, PHOTO = 15, SAVE = 16;
    final MainActivity a;
    Chat.Draft destination;
    Chat target;
    byte[] saving;
    private java.util.function.Consumer<Uri> picked;

    void selectFile(boolean folder, java.util.function.Consumer<Uri> callback) {
        Intent i =
                new Intent(folder ? Intent.ACTION_OPEN_DOCUMENT_TREE : Intent.ACTION_OPEN_DOCUMENT);
        if (!folder) i.setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);
        picked = callback;
        try {
            a.startActivityForResult(i, 17);
        } catch (ActivityNotFoundException e) {
            picked = null;
            a.notice("파일 선택기를 열지 못했습니다.");
        }
    }

    String name(Uri uri) {
        try (Cursor cursor =
                a.getContentResolver()
                        .query(
                                uri,
                                new String[] {OpenableColumns.DISPLAY_NAME},
                                null,
                                null,
                                null)) {
            if (cursor != null && cursor.moveToFirst()) return cursor.getString(0);
        }
        return "첨부";
    }

    final android.util.LruCache<String, Bitmap> thumbnails =
            new android.util.LruCache<String, Bitmap>(16 * 1024 * 1024) {
                @Override
                protected int sizeOf(String key, Bitmap bitmap) {
                    return bitmap.getAllocationByteCount();
                }
            };

    Media(MainActivity a) {
        this.a = a;
    }

    void choose(Chat c) {
        Page p = new Page(a, "첨부");
        if (c.draft.model != null && c.draft.model.optBoolean("image_input"))
            p.row(
                    "사진 및 동영상",
                    () -> {
                        p.close();
                        pick(c, true);
                    });
        else p.text("사진과 동영상은 이미지 입력을 지원하는 모델에서 보낼 수 있습니다.");
        p.row(
                "파일",
                () -> {
                    p.close();
                    pick(c, false);
                });
    }

    void pick(Chat chat, boolean photo) {
        target = chat;
        destination = chat.draft;
        Intent i =
                new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*");
        if (photo) {
            if (Build.VERSION.SDK_INT >= 33) {
                i = new Intent(MediaStore.ACTION_PICK_IMAGES);
                i.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, 4);
            } else i.putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"image/*", "video/*"});
        }
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            a.startActivityForResult(i, photo ? PHOTO : FILE);
        } catch (ActivityNotFoundException e) {
            a.notice("파일 선택기를 열지 못했습니다.");
        }
    }

    void result(int code, int result, Intent data) {
        if (code == 17) {
            java.util.function.Consumer<Uri> callback = picked;
            picked = null;
            if (callback != null
                    && result == Activity.RESULT_OK
                    && data != null
                    && data.getData() != null) callback.accept(data.getData());
            return;
        }
        if (result != Activity.RESULT_OK || data == null) {
            saving = null;
            return;
        }
        if (code == SAVE) {
            byte[] bytes = saving;
            saving = null;
            if (bytes == null || data.getData() == null) return;
            a.run(
                    () -> {
                        try (OutputStream out =
                                a.getContentResolver().openOutputStream(data.getData(), "w")) {
                            out.write(bytes);
                        }
                        return true;
                    },
                    ok -> a.notice("저장했습니다."));
            return;
        }
        if (destination == null || target == null) return;
        Chat.Draft draft = destination;
        Chat chat = target;
        destination = null;
        List<Uri> uris = new ArrayList<>();
        ClipData clip = data.getClipData();
        if (clip != null)
            for (int i = 0; i < clip.getItemCount(); i++) uris.add(clip.getItemAt(i).getUri());
        else if (data.getData() != null) uris.add(data.getData());
        if (uris.size() + draft.files.size() > 4) {
            a.notice("한 메시지에 최대 4개 파일을 첨부할 수 있습니다.");
            return;
        }
        a.notice("첨부를 준비하는 중…");
        a.run(
                () -> {
                    ArrayList<JSONObject> files = new ArrayList<>();
                    for (Uri uri : uris) files.add(prepare(uri, code == PHOTO));
                    return files;
                },
                files -> {
                    int frames = 0;
                    for (JSONObject f : draft.files) frames += arr(f, "frames").length();
                    for (JSONObject f : files) frames += arr(f, "frames").length();
                    if (frames > 4 || draft.files.size() + files.size() > 4) {
                        a.notice("메시지당 파일 4개, 이미지 프레임 4장까지 가능합니다.");
                        return;
                    }
                    draft.files.addAll(files);
                    if (chat.draft == draft) {
                        chat.collapse(false);
                        chat.files();
                    }
                    for (JSONObject f : files) {
                        if ("audio".equals(str(f, "kind")))
                            a.notice("오디오는 파일 정보만 확인하며 음성을 전사하지 않습니다.");
                        if ("video".equals(str(f, "kind")))
                            a.notice("동영상의 대표 장면 4장을 보냅니다. 소리는 포함되지 않습니다.");
                    }
                });
    }

    JSONObject prepare(Uri uri, boolean photo) throws Exception {
        ContentResolver resolver = a.getContentResolver();
        String name = "첨부";
        long size = -1;
        try (Cursor cursor =
                resolver.query(
                        uri,
                        new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE},
                        null,
                        null,
                        null)) {
            if (cursor != null && cursor.moveToFirst()) {
                if (!cursor.isNull(0)) name = cursor.getString(0);
                if (!cursor.isNull(1)) size = cursor.getLong(1);
            }
        }
        name = name.replaceAll("[\\p{Cntrl}/\\\\]", "_");
        if (name.length() > 180) name = name.substring(0, 180);
        String lower = name.toLowerCase(Locale.ROOT);
        if (photo) {
            String mime = resolver.getType(uri);
            boolean video =
                    mime != null
                            ? mime.startsWith("video/")
                            : lower.matches(".*\\.(mp4|mov|m4v|webm)");
            if (size > (video ? 100 : 20) * 1024 * 1024)
                throw new IOException("사진은 20MB, 동영상은 100MB 이하로 선택하세요.");
            JSONArray frames = new JSONArray();
            if (video) {
                MediaMetadataRetriever reader = new MediaMetadataRetriever();
                try {
                    reader.setDataSource(a, uri);
                    long ms =
                            Long.parseLong(
                                    reader.extractMetadata(
                                            MediaMetadataRetriever.METADATA_KEY_DURATION));
                    if (ms <= 0 || ms > 120000) throw new IOException("2분 이내의 영상을 선택하세요.");
                    for (int pc : new int[] {10, 35, 65, 90}) {
                        Bitmap frame =
                                reader.getFrameAtTime(
                                        ms * 10 * pc, MediaMetadataRetriever.OPTION_CLOSEST);
                        frames.put(jpeg(frame));
                        frame.recycle();
                    }
                } finally {
                    reader.release();
                }
            } else {
                byte[] bytes = Gateway.read(resolver.openInputStream(uri), 20 * 1024 * 1024);
                Bitmap bitmap = decode(bytes, 1400);
                int rotation =
                        new ExifInterface(new ByteArrayInputStream(bytes)).getRotationDegrees();
                if (rotation != 0) {
                    Matrix m = new Matrix();
                    m.postRotate(rotation);
                    bitmap =
                            Bitmap.createBitmap(
                                    bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), m, true);
                }
                frames.put(jpeg(bitmap));
                bitmap.recycle();
            }
            return obj("kind", video ? "video" : "image", "name", name, "frames", frames);
        }
        String kind =
                lower.endsWith(".zip")
                        ? "zip"
                        : lower.matches(".*\\.(7z|rar|tar\\.gz)")
                                ? "archive"
                                : lower.matches(".*\\.(pdf|docx?|hwpx?|xlsx?|pptx?)")
                                        ? "document"
                                        : lower.matches(".*\\.(mp3|wav|m4a)")
                                                ? "audio"
                                                : lower.matches(
                                                                ".*\\.(txt|md|csv|tsv|json|log|ya?ml|xml|py|js|html|css|java|kt)")
                                                        ? "text"
                                                        : "";
        if (kind.isEmpty()) throw new IOException("지원하지 않는 파일 형식입니다.");
        byte[] bytes = Gateway.read(resolver.openInputStream(uri), 10 * 1024 * 1024);
        if (bytes.length == 0) throw new IOException("빈 파일입니다.");
        if (kind.equals("text")) {
            String text =
                    StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
            if (text.trim().isEmpty() || text.indexOf(0) >= 0)
                throw new IOException("내용이 있는 UTF-8 파일을 선택하세요.");
            if (text.length() <= 32000) return obj("kind", kind, "name", name, "text", text);
        }
        return obj(
                "kind", kind, "name", name, "data", Base64.encodeToString(bytes, Base64.NO_WRAP));
    }

    static Bitmap decode(byte[] bytes, int edge) throws IOException {
        BitmapFactory.Options opt = new BitmapFactory.Options();
        opt.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opt);
        opt.inSampleSize = 1;
        while (Math.max(opt.outWidth, opt.outHeight) / opt.inSampleSize > edge * 2)
            opt.inSampleSize *= 2;
        opt.inJustDecodeBounds = false;
        Bitmap b = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opt);
        if (b == null) throw new IOException("사진을 읽지 못했습니다.");
        return b;
    }

    static String jpeg(Bitmap b) throws IOException {
        if (b == null) throw new IOException("영상에서 사진을 읽지 못했습니다.");
        for (int max : new int[] {1152, 800, 500}) {
            float scale = Math.min(1, max / (float) Math.max(b.getWidth(), b.getHeight()));
            int w = Math.max(1, Math.round(b.getWidth() * scale)),
                    h = Math.max(1, Math.round(b.getHeight() * scale));
            Bitmap out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(out);
            canvas.drawColor(Color.WHITE);
            canvas.drawBitmap(b, null, new Rect(0, 0, w, h), new Paint(Paint.FILTER_BITMAP_FLAG));
            ByteArrayOutputStream stream = new ByteArrayOutputStream();
            out.compress(Bitmap.CompressFormat.JPEG, 75, stream);
            out.recycle();
            String data = Base64.encodeToString(stream.toByteArray(), Base64.NO_WRAP);
            if (data.length() <= 240000) return data;
        }
        throw new IOException("프레임 크기가 너무 큽니다.");
    }

    void thumbnail(LinearLayout container, JSONObject f) {
        String path = str(f, "url");
        if (path.isEmpty()) return;
        boolean attachment = path.contains("/artifacts/");
        String preview = path + (attachment ? "?preview=true" : "");
        ImageView image =
                (ImageView) a.getLayoutInflater().inflate(R.layout.item_image, container, false);
        image.setContentDescription(str(f, "name", "사진"));
        container.addView(image);
        Bitmap cached = thumbnails.get(preview);
        if (cached != null) image.setImageBitmap(cached);
        else
            a.run(
                    () -> decode(a.api.download(preview, 16 * 1024 * 1024), 640),
                    b -> {
                        thumbnails.put(preview, b);
                        image.setImageBitmap(b);
                    });
        image.setOnClickListener(
                v -> {
                    Page page = new Page(a, str(f, "name", "사진"));
                    ImageView full = page.add(R.layout.item_image);
                    a.run(
                            () -> decode(a.api.download(preview, 16 * 1024 * 1024), 1600),
                            full::setImageBitmap);
                    if (!path.contains("/images/user/")) {
                        String original = path + (attachment ? "?original_image=true" : "");
                        page.action(
                                "저장", () -> download(original, str(f, "name", "photo.jpg"), false));
                        page.action(
                                "공유", () -> download(original, str(f, "name", "photo.jpg"), true));
                    }
                });
    }

    void save(JSONObject f) {
        download(str(f, "url"), str(f, "name", "첨부"), false);
    }

    void download(String path, String name, boolean share) {
        if (name.isEmpty() || name.startsWith(".") || name.matches(".*[\\\\/:\\p{Cntrl}].*")) {
            a.notice("파일 이름을 확인하세요.");
            return;
        }
        a.run(
                () -> a.api.download(path, 16 * 1024 * 1024),
                data -> {
                    try {
                        if (share) {
                            Uri uri = ChatImageProvider.stage(a, name, data);
                            a.startActivity(
                                    Intent.createChooser(
                                            new Intent(Intent.ACTION_SEND)
                                                    .setType("image/*")
                                                    .putExtra(Intent.EXTRA_STREAM, uri)
                                                    .addFlags(
                                                            Intent.FLAG_GRANT_READ_URI_PERMISSION),
                                            "공유"));
                        } else {
                            saving = data;
                            a.startActivityForResult(
                                    new Intent(Intent.ACTION_CREATE_DOCUMENT)
                                            .addCategory(Intent.CATEGORY_OPENABLE)
                                            .setType("application/octet-stream")
                                            .putExtra(Intent.EXTRA_TITLE, name),
                                    SAVE);
                        }
                    } catch (Exception e) {
                        saving = null;
                        a.notice("저장 또는 공유할 수 없습니다.");
                    }
                });
    }
}
