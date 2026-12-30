package kr.marui.chat;

import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.pdf.PdfRenderer;
import android.media.MediaPlayer;
import android.os.ParcelFileDescriptor;
import android.widget.Button;
import android.widget.ImageView;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

final class RequestViewer {
    static void open(MainActivity a, String name, String url, String kind) {
        Page page = new Page(a, name, Page.Size.PREVIEW);
        boolean photo = kind.equals("image");
        boolean pdf = kind.equals("document") && name.toLowerCase(Locale.ROOT).endsWith(".pdf");
        if (kind.equals("file")) {
            page.text("이 파일은 미리볼 수 없습니다.");
            return;
        }
        page.load(() -> a.api.download(photo ? url : url + "?preview=true", 50 << 20), data -> {
            if (photo || kind.equals("video")) {
                page.load(() -> Media.decode(data, 2048), bitmap -> {
                    if (!photo) page.text("동영상 첫 프레임");
                    image(page, bitmap);
                });
            } else if (pdf) pdfPage(page, data, 0);
            else if (kind.equals("audio")) audio(page, data);
            else page.text(new String(data, StandardCharsets.UTF_8)).setTextIsSelectable(true);
        });
    }

    private static void image(Page page, Bitmap bitmap) {
        ImageView view = new ImageView(page.a);
        view.setAdjustViewBounds(true);
        view.setImageBitmap(bitmap);
        page.body.addView(view, -1, -2);
    }

    // Android's PDF renderer needs a seekable descriptor. Unlink the private file immediately.
    private static ParcelFileDescriptor descriptor(Page page, byte[] data) throws IOException {
        File file = File.createTempFile("preview-", ".tmp", page.a.getCacheDir());
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(data);
            return ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
        } finally {
            file.delete();
        }
    }

    private static void pdfPage(Page page, byte[] data, int index) {
        int[] count = new int[1];
        page.load(() -> {
            try (ParcelFileDescriptor fd = descriptor(page, data);
                 PdfRenderer pdf = new PdfRenderer(fd);
                 PdfRenderer.Page current = pdf.openPage(index)) {
                count[0] = pdf.getPageCount();
                float scale = 2048f / Math.max(current.getWidth(), current.getHeight());
                Bitmap bitmap = Bitmap.createBitmap(Math.max(1, Math.round(current.getWidth() * scale)),
                        Math.max(1, Math.round(current.getHeight() * scale)), Bitmap.Config.ARGB_8888);
                bitmap.eraseColor(Color.WHITE);
                current.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                return bitmap;
            }
        }, bitmap -> {
            image(page, bitmap);
            page.action("이전", () -> pdfPage(page, data, index - 1)).setEnabled(index > 0);
            page.action((index + 1) + " / " + count[0], () -> {}).setEnabled(false);
            page.action("다음", () -> pdfPage(page, data, index + 1)).setEnabled(index + 1 < count[0]);
        });
    }

    private static void audio(Page page, byte[] data) {
        MediaPlayer player = new MediaPlayer();
        page.dialog.setOnDismissListener(d -> {
            page.a.dialogs.remove(page.dialog);
            player.release();
        });
        page.load(() -> {
            try (ParcelFileDescriptor fd = descriptor(page, data)) {
                player.setDataSource(fd.getFileDescriptor());
                player.prepare();
            }
            return player;
        }, ready -> {
            Button toggle = page.action(page.body, "재생", () -> {});
            toggle.setOnClickListener(v -> {
                if (ready.isPlaying()) ready.pause();
                else ready.start();
                toggle.setText(ready.isPlaying() ? "일시 정지" : "재생");
            });
            ready.setOnCompletionListener(p -> toggle.setText("재생"));
        });
    }
}
