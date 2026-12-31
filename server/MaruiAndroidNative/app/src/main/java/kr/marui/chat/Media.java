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
    private String destinationTopic = "";
    Chat target;
    String saving;
    static final int MAX_BYTES = 500 << 20;
    static final String LIMIT = "attachment_limit_mib";

    int limit() {
        return a.general.optInt(LIMIT, 500);
    }

    static long bytes(List<JSONObject> files) {
        long total = 0;
        for (JSONObject file : files)
            total += file.optLong("binary_size", file.optLong("source_size"));
        return total;
    }

    boolean fits(long size) {
        if (size <= ((long) limit() << 20)) return true;
        a.notice("메시지당 첨부 총용량은 " + limit() + " MB입니다. 설정 → 일반 옵션에서 변경하세요.");
        return false;
    }

    void refreshLimit() {
        Gateway client = a.api;
        int before = limit();
        a.run(() -> client.get(Gateway.G), data -> {
            if (before == limit()) applyLimit(data);
        }, error -> {});
    }

    void applyLimit(JSONObject data) {
        set(a.general, LIMIT, data.optInt(LIMIT, limit()));
        a.primary.files();
        if (a.secondary != null) a.secondary.files();
    }

    // The local URI is never serialized. Each draft owns its selected file.
    static final class Selected extends JSONObject {
        final Uri uri;
        final long length;
        Selected(Uri uri, long length, String name, String kind) throws JSONException {
            this.uri = uri;
            this.length = length;
            put("name", name);
            put("kind", kind);
            put("binary_size", length);
        }
    }

    static long copy(InputStream source, OutputStream destination, long limit) throws IOException {
        if (source == null) throw new IOException("파일을 읽을 수 없습니다.");
        byte[] buf = new byte[65536];
        long total = 0;
        int count;
        while ((count = source.read(buf)) != -1) {
            total += count;
            if (total > limit) throw new IOException("파일 크기를 확인하세요.");
            if (destination != null) destination.write(buf, 0, count);
        }
        return total;
    }

    record Upload(ContentResolver resolver, JSONObject body, List<Object> parts) {
        static Object prepare(ContentResolver resolver, JSONObject body, JSONArray files) throws JSONException {
            List<Object> parts = new ArrayList<>();
            JSONArray header = new JSONArray();
            for (JSONObject file : rows(files)) {
                if (file instanceof Selected selected) {
                    parts.add(selected);
                } else if (file.has("frames")) {
                    JSONArray sizes = new JSONArray();
                    JSONArray frames = arr(file, "frames");
                    for (int i = 0; i < frames.length(); i++) {
                        byte[] jpeg = Base64.decode(frames.getString(i), Base64.NO_WRAP);
                        parts.add(jpeg);
                        sizes.put(jpeg.length);
                    }
                    file = Json.pick(file, "kind name source_size").put("frame_sizes", sizes);
                }
                header.put(file);
            }
            if (parts.isEmpty()) return body;
            body.put("attachments", header).put("keep_original", true);
            return new Upload(resolver, body, parts);
        }

        void send(javax.net.ssl.HttpsURLConnection connection) throws IOException {
            byte[] header = (body.toString() + "\n").getBytes(StandardCharsets.UTF_8);
            long size = header.length;
            for (Object part : parts) size += part instanceof Selected file ? file.length : ((byte[]) part).length;
            connection.setRequestProperty("Content-Type", "application/vnd.marui.chat");
            connection.setReadTimeout(150000);
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(size);
            try (OutputStream dest = connection.getOutputStream()) {
                dest.write(header);
                for (Object part : parts) {
                    if (part instanceof byte[] frame) {
                        dest.write(frame);
                        continue;
                    }
                    Selected file = (Selected) part;
                    try (InputStream src = resolver.openInputStream(file.uri)) {
                        if (copy(src,dest,file.length) != file.length)
                            throw new IOException("파일이 변경됐습니다. 다시 선택하세요.");
                    }
                }
            }
        }
    }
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

    static final long CACHE_TTL_MS = 8L * 60L * 60L * 1000L;
    static final long THUMB_DISK_LIMIT = 30L * 1024L * 1024L;
    static final long FULL_DISK_LIMIT = 100L * 1024L * 1024L;
    static final String BUCKET_THUMBS = "img_thumbs";
    static final String BUCKET_FULL = "img_full";

    final android.util.LruCache<String, Bitmap> thumbnails =
            new android.util.LruCache<String, Bitmap>(16 * 1024 * 1024) {
                @Override
                protected int sizeOf(String key, Bitmap bitmap) {
                    return bitmap.getAllocationByteCount();
                }
            };

    final android.util.LruCache<String, Bitmap> fullImages =
            new android.util.LruCache<String, Bitmap>(24 * 1024 * 1024) {
                @Override
                protected int sizeOf(String key, Bitmap bitmap) {
                    return bitmap.getAllocationByteCount();
                }
            };

    private final Object diskCacheLock = new Object();

    Media(MainActivity a) {
        this.a = a;
        if (a.pool != null) a.pool.execute(this::sweepExpiredDiskCache);
    }

    private File diskCacheDir(String bucket) {
        File dir = new File(a.getCacheDir(), bucket);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private File diskCacheFile(String bucket, String key) {
        try {
            byte[] digest =
                    java.security.MessageDigest.getInstance("SHA-256")
                            .digest(key.getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder(64);
            for (byte b : digest) hex.append(String.format(Locale.ROOT, "%02x", b & 255));
            return new File(diskCacheDir(bucket), hex + ".bin");
        } catch (Exception e) {
            return new File(diskCacheDir(bucket), Integer.toHexString(key.hashCode()) + ".bin");
        }
    }

    byte[] readDiskCache(String bucket, String key) {
        synchronized (diskCacheLock) {
            File file = diskCacheFile(bucket, key);
            if (!file.isFile()) return null;
            if (System.currentTimeMillis() - file.lastModified() > CACHE_TTL_MS) {
                file.delete();
                return null;
            }
            try (FileInputStream in = new FileInputStream(file)) {
                return Gateway.read(in, 16 * 1024 * 1024);
            } catch (IOException e) {
                file.delete();
                return null;
            }
        }
    }

    private void writeDiskCache(String bucket, String key, byte[] data, long limitBytes) {
        if (data == null || data.length == 0 || data.length > limitBytes) return;
        synchronized (diskCacheLock) {
            File target = diskCacheFile(bucket, key);
            File tmp = new File(target.getParentFile(), target.getName() + ".tmp");
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(data);
                out.flush();
            } catch (IOException e) {
                tmp.delete();
                return;
            }
            if (!tmp.renameTo(target)) {
                tmp.delete();
                return;
            }
            target.setLastModified(System.currentTimeMillis());
            pruneBucketLocked(bucket, limitBytes);
        }
    }

    private void pruneBucketLocked(String bucket, long limitBytes) {
        File dir = new File(a.getCacheDir(), bucket);
        File[] files = dir.listFiles();
        if (files == null || files.length == 0) return;
        long now = System.currentTimeMillis();
        ArrayList<File> alive = new ArrayList<>(files.length);
        long total = 0;
        for (File f : files) {
            if (!f.isFile()) continue;
            if (f.getName().endsWith(".tmp") || now - f.lastModified() > CACHE_TTL_MS) {
                f.delete();
                continue;
            }
            alive.add(f);
            total += f.length();
        }
        if (total <= limitBytes) return;
        alive.sort(Comparator.comparingLong(File::lastModified));
        for (File f : alive) {
            if (total <= limitBytes) break;
            long len = f.length();
            if (f.delete()) total -= len;
        }
    }

    void sweepExpiredDiskCache() {
        synchronized (diskCacheLock) {
            pruneBucketLocked(BUCKET_THUMBS, THUMB_DISK_LIMIT);
            pruneBucketLocked(BUCKET_FULL, FULL_DISK_LIMIT);
        }
    }

    void clearCache() {
        thumbnails.evictAll();
        fullImages.evictAll();
        Runnable wipe =
                () -> {
                    synchronized (diskCacheLock) {
                        for (String bucket : new String[] {BUCKET_THUMBS, BUCKET_FULL}) {
                            File dir = new File(a.getCacheDir(), bucket);
                            File[] files = dir.listFiles();
                            if (files != null) for (File f : files) f.delete();
                        }
                    }
                };
        if (a.pool != null) a.pool.execute(wipe);
        else wipe.run();
    }

    private byte[] fetchCachedBytes(String bucket, String path, long limitBytes) throws Exception {
        byte[] cached = readDiskCache(bucket, path);
        if (cached != null) return cached;
        byte[] data = a.api.download(path, 16 * 1024 * 1024);
        writeDiskCache(bucket, path, data, limitBytes);
        return data;
    }

    void pick(Chat chat, boolean photo) { pick(chat, photo, ""); }

    void pick(Chat chat, boolean photo, String topic) {
        destinationTopic = topic;
        target = chat;
        destination = chat.draft;
        Intent i =
                new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*");
        if (photo) {
            if (Build.VERSION.SDK_INT >= 33) {
                i = new Intent(MediaStore.ACTION_PICK_IMAGES);
                i.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, MediaStore.getPickImagesMaxLimit());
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
            String path = saving;
            Gateway client = a.api;
            saving = null;
            if (path == null || data.getData() == null) return;
            a.run(
                    () -> {
                        try (OutputStream out =
                                a.getContentResolver().openOutputStream(data.getData(), "w")) {
                            if (out == null) throw new IOException("저장할 수 없습니다.");
                            byte[] cached = readDiskCache(BUCKET_FULL, path);
                            if (cached != null) {
                                out.write(cached);
                                out.flush();
                            } else {
                                client.save(path, out);
                            }
                        }
                        return true;
                    },
                    ok -> a.notice("저장했습니다."));
            return;
        }
        if (destination == null || target == null) return;
        Chat.Draft draft = destination;
        String parent = destinationTopic;
        var pending = draft.filesFor(parent);
        Chat chat = target;
        destination = null;
        List<Uri> uris = new ArrayList<>();
        ClipData clip = data.getClipData();
        if (clip != null)
            for (int i = 0; i < clip.getItemCount(); i++) uris.add(clip.getItemAt(i).getUri());
        else if (data.getData() != null) uris.add(data.getData());
        final long available = ((long) limit() << 20) - bytes(pending);
        a.notice("첨부를 준비하는 중…");
        a.run(
                () -> {
                    ArrayList<JSONObject> files = new ArrayList<>();
                    long remaining = available;
                    for (Uri uri : uris) {
                        JSONObject file = prepare(uri, code == PHOTO, remaining);
                        remaining -= file.optLong("binary_size", file.optLong("source_size"));
                        files.add(file);
                    }
                    return files;
                },
                files -> {
                    if (!fits(bytes(pending) + bytes(files))) return;
                    pending.addAll(files);
                    if (chat.draft == draft && !parent.isEmpty()) {
                        int index = chat.transcript.find(parent);
                        if (index >= 0) chat.transcript.notifyItemChanged(index);
                    } else if (chat.draft == draft) {
                        chat.collapse(false);
                        chat.files();
                    }
                    Set<String> kinds = new HashSet<>();
                    for (JSONObject f : files) {
                        if (!kinds.add(str(f, "kind"))) continue;
                        if ("file".equals(str(f, "kind")))
                            a.notice("원본 파일을 첨부했습니다. 형식이나 크기에 따라 자동으로 읽지 못할 수 있습니다.");
                        if ("audio".equals(str(f, "kind")))
                            a.notice("오디오는 파일 정보만 확인하며 음성을 전사하지 않습니다.");
                        if ("video".equals(str(f, "kind")))
                            a.notice("동영상의 대표 장면 4장을 보냅니다. 소리는 포함되지 않습니다.");
                    }
                });
    }

    JSONObject prepare(Uri uri, boolean photo, long remaining) throws Exception {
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
        if (name.codePointCount(0,name.length()) > 180) name = name.substring(0, name.offsetByCodePoints(0,180));
        String lower = name.toLowerCase(Locale.ROOT);
        if (size < 0) {
            try (InputStream src = resolver.openInputStream(uri)) {
                size = copy(src, null, MAX_BYTES);
            }
        }
        if (size > remaining) throw new IOException("첨부 총용량을 초과했습니다. 설정 → 일반 옵션을 확인하세요.");
        if (photo) {
            String mime = resolver.getType(uri);
            boolean video =
                    mime != null
                            ? mime.startsWith("video/")
                            : lower.matches(".*\\.(mp4|mov|m4v|webm)");
            JSONArray frames = new JSONArray();
            if (video) {
                MediaMetadataRetriever reader = new MediaMetadataRetriever();
                try {
                    reader.setDataSource(a, uri);
                    long ms =
                            Long.parseLong(
                                    reader.extractMetadata(
                                            MediaMetadataRetriever.METADATA_KEY_DURATION));
                    if (ms <= 0) throw new IOException("영상을 읽을 수 없습니다. 모든 파일에서 원본을 선택하세요.");
                    for (int pc : new int[] {10, 35, 65, 90}) {
                        Bitmap frame =
                                Build.VERSION.SDK_INT >= 27
                                    ? reader.getScaledFrameAtTime(ms * 10 * pc, MediaMetadataRetriever.OPTION_CLOSEST, 1152, 1152)
                                    : reader.getFrameAtTime(ms * 10 * pc, MediaMetadataRetriever.OPTION_CLOSEST);
                        frames.put(jpeg(frame));
                        frame.recycle();
                    }
                } finally {
                    reader.release();
                }
            } else {
                BitmapFactory.Options options = new BitmapFactory.Options();
                options.inJustDecodeBounds = true;
                try (InputStream src = resolver.openInputStream(uri)) {
                    BitmapFactory.decodeStream(src, null, options);
                }
                options.inSampleSize = 1;
                while (Math.max(options.outWidth, options.outHeight) / options.inSampleSize > 2304)
                    options.inSampleSize *= 2;
                options.inJustDecodeBounds = false;
                Bitmap bitmap;
                try (InputStream src = resolver.openInputStream(uri)) {
                    bitmap = BitmapFactory.decodeStream(src, null, options);
                }
                if (bitmap == null) throw new IOException("사진을 읽을 수 없습니다. 모든 파일에서 원본을 선택하세요.");
                int rotation;
                try (InputStream src = resolver.openInputStream(uri)) {
                    rotation = new ExifInterface(src).getRotationDegrees();
                }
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
            long encodedBytes = 0;
            for (int i = 0; i < frames.length(); i++) {
                String data = frames.getString(i);
                encodedBytes += data.length() / 4 * 3 - (data.endsWith("==") ? 2 : data.endsWith("=") ? 1 : 0);
            }
            return obj("kind", video ? "video" : "image", "name", name,
                    "source_size", Math.max(size, encodedBytes), "frames", frames);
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
                                                        : "file";
        if (size == 0 || size > (50L << 20)) kind = "file";
        return new Selected(uri,size,name,kind);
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
        String thumbUrl = path + (attachment ? "?preview=true&thumb=true" : "?thumb=true");
        String fullUrl = path + (attachment ? "?preview=true" : "");
        FrameLayout card = new FrameLayout(a);
        card.setBackground(a.theme.shape(a.theme.bgSurface, 12, true));
        int pad = a.theme.dp(4);
        card.setPadding(pad, pad, pad, pad);
        card.setClipToOutline(true);
        int screenW = a.getResources().getDisplayMetrics().widthPixels;
        int halfBubble = Math.max(
                a.theme.dp(110),
                Math.round((screenW - a.theme.dp(32)) * a.theme.percent / 200f));
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(halfBubble, -2);
        clp.topMargin = a.theme.dp(6);
        ImageView image =
                (ImageView) a.getLayoutInflater().inflate(R.layout.item_image, card, false);
        image.setAdjustViewBounds(true);
        image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        image.setContentDescription(str(f, "name", "사진"));
        image.setBackground(a.theme.shape(a.theme.bgSubtle, 10, false));
        image.setClipToOutline(true);
        card.addView(image);
        container.addView(card, clp);
        Bitmap cached = thumbnails.get(thumbUrl);
        if (cached != null) image.setImageBitmap(cached);
        else
            a.run(
                    () -> decode(fetchCachedBytes(BUCKET_THUMBS, thumbUrl, THUMB_DISK_LIMIT), 640),
                    b -> {
                        thumbnails.put(thumbUrl, b);
                        image.setImageBitmap(b);
                    });
        image.setOnClickListener(
                v -> {
                    Page page = new Page(a, str(f, "name", "사진"), Page.Size.EXPANDED);
                    ImageView full = page.add(R.layout.item_image);
                    Bitmap cachedFull = fullImages.get(fullUrl);
                    if (cachedFull != null) {
                        full.setImageBitmap(cachedFull);
                    } else {
                        Bitmap placeholder = thumbnails.get(thumbUrl);
                        if (placeholder != null) full.setImageBitmap(placeholder);
                        a.run(
                                () -> decode(fetchCachedBytes(BUCKET_FULL, fullUrl, FULL_DISK_LIMIT), 1600),
                                b -> {
                                    fullImages.put(fullUrl, b);
                                    full.setImageBitmap(b);
                                });
                    }
                    String original = path + (attachment ? "?original_image=true" : "");
                    page.action(
                            "저장", () -> download(original, str(f, "name", "photo.jpg"), false));
                    page.action(
                            "공유", () -> download(original, str(f, "name", "photo.jpg"), true));
                });
    }

    void save(JSONObject f) {
        String path = str(f, "url");
        if ("ui".equals(str(f, "preview")) && Gateway.artifact(path))
            path += "?save_theme=" + (a.theme.dark ? "dark" : "light");
        download(path, str(f, "name", "첨부"), false);
    }

    void download(String path, String name, boolean share) {
        if (name.isEmpty() || name.startsWith(".") || name.matches(".*[\\\\/:\\p{Cntrl}].*")) {
            a.notice("파일 이름을 확인하세요.");
            return;
        }
        if (!share) {
            saving = path;
            try {
                a.startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                        .putExtra(Intent.EXTRA_TITLE, name), SAVE);
            } catch (ActivityNotFoundException e) {
                saving = null;
                a.notice("저장 위치를 열지 못했습니다.");
            }
            return;
        }
        a.run(() -> fetchCachedBytes(BUCKET_FULL, path, FULL_DISK_LIMIT), data -> {
            try {
                Uri uri = ChatImageProvider.stage(a, name, data);
                a.startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND)
                        .setType("image/*").putExtra(Intent.EXTRA_STREAM, uri)
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), "공유"));
            } catch (Exception e) {
                a.notice("사진을 공유할 수 없습니다.");
            }
        });
    }
}
