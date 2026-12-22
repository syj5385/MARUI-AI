package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.*;
import android.os.SystemClock;
import android.util.Base64;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.io.*;
import java.util.concurrent.atomic.*;

final class LivePreview extends Previews.Card {
    final ImageView frame;
    final LinearLayout review;
    final boolean tool, direct;
    Session current;

    LivePreview(Previews previews, JSONObject file) {
        super(previews, file);
        tool = file.optBoolean("tool_stream");
        direct = path.matches(Gateway.TURN);
        frame = (ImageView) a.getLayoutInflater().inflate(R.layout.item_live_frame, body, false);
        body.addView(frame);
        review = (LinearLayout) a.getLayoutInflater().inflate(R.layout.view_choices, body, false);
        body.addView(review);
        review.setVisibility(View.GONE);
        ((TextView) root.findViewById(R.id.previewTitle)).setText("실시간 영상");
        status(direct ? "실행 중인 도구의 영상입니다. 화면을 닫아도 도구는 계속 실행됩니다." : "소리 없이 재생합니다.");
        button("실시간 보기", this::play);
    }

    private boolean checkedActions;

    @Override
    void resume() {
        if (!tool || checkedActions || file.optBoolean("inline")) return;
        checkedActions = true;
        a.run(
                () -> api.get(path + "/controls"),
                result -> {
                    if (disposed) return;
                    JSONObject stream = child(result, "stream");
                    if (!str(stream, "label").isEmpty())
                        ((TextView) root.findViewById(R.id.previewTitle))
                                .setText(str(stream, "label"));
                    if (arr(result, "actions").length() > 0)
                        owner.chat.button(
                                body, "도구 제어", () -> new Cards(owner.chat).controls(file));
                },
                error -> {
                    checkedActions = false;
                });
    }

    void play() {
        if (disposed || current != null || !a.foreground) return;
        if (a.live != null) a.live.pause();
        a.live = this;
        Session s = current = new Session();
        button("영상 닫기", this::pause);
        if (tool) {
            status("도구와 계정 연결 확인 중…");
            a.run(
                    () -> api.post(path + "/player/review", null),
                    info -> {
                        if (current == s) confirm(s, info);
                    },
                    s::failed);
        } else {
            status("영상 연결 중…");
            s.start(null, false);
        }
    }

    void confirm(Session s, JSONObject info) {
        String nonce = str(info, "nonce");
        if (nonce.isEmpty()) {
            s.finish("재생 확인 정보를 받지 못했습니다.");
            return;
        }
        if (Boolean.FALSE.equals(info.opt("confirm"))) {
            s.start(nonce, false);
            return;
        }
        status("");
        review.setVisibility(View.VISIBLE);
        Chat chat = owner.chat;
        chat.transcript.label(review, str(info, "name") + " · 최대 " + info.optInt("seconds") + "초");
        if (!str(info, "account").isEmpty())
            chat.transcript.label(review, "계정 " + str(info, "account") + "의 인증 정보를 전달합니다.");
        String permissions = Approvals.permissions(a.theme, arr(info, "operations"), true);
        if (!permissions.isEmpty()) chat.transcript.label(review, "사용 권한 · " + permissions);
        TextView hint = chat.transcript.label(review, "외부·내부 네트워크에 연결합니다. 90초 안에 선택하세요.");
        hint.setTag("effect");
        hint.setPadding(a.theme.dp(8), a.theme.dp(8), a.theme.dp(8), a.theme.dp(8));
        a.theme.paint(hint);
        chat.transcript.reviews.inputs(review, child(info, "arguments"), null);
        TextView raw =
                chat.transcript.label(
                        review,
                        "도구 버전 · " + str(info, "version") + "\n" + child(info, "arguments"));
        raw.setTextIsSelectable(true);
        raw.setVisibility(View.GONE);
        chat.button(
                review,
                "기술 정보",
                () ->
                        raw.setVisibility(
                                raw.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE));
        LinearLayout actions =
                (LinearLayout)
                        a.getLayoutInflater().inflate(R.layout.item_preview_actions, review, false);
        review.addView(actions);
        chat.button(
                actions,
                "자동 승인",
                () ->
                        Page.confirm(
                                a,
                                "이후 같은 도구의 실행도 자동 승인할까요? 계정 승인 설정은 유지됩니다.",
                                "자동 승인",
                                () -> s.start(nonce, true)));
        chat.button(actions, "거절", () -> s.finish("재생을 취소했습니다."));
        chat.button(actions, "이번만 허용", () -> s.start(nonce, false));
        a.ui.postDelayed(s.expire, 90000);
    }

    @Override
    void pause() {
        if (current != null) current.finish("재생이 종료됐습니다.");
    }

    final class Session {
        final Gateway.Preview stream = api.new Preview();
        final AtomicReference<Bitmap> pending = new AtomicReference<>();
        final AtomicReference<String> job = new AtomicReference<>();
        final Runnable expire = () -> finish("재생 확인 시간이 지났습니다. 다시 시도하세요.");
        volatile boolean stopped;
        boolean started;
        String last;

        void start(String nonce, boolean remember) {
            if (stopped || started || !a.foreground || current != this) return;
            started = true;
            a.ui.removeCallbacks(expire);
            review.removeAllViews();
            review.setVisibility(View.GONE);
            status("영상 연결 중…");
            a.run(
                    () -> {
                        if (stopped) return "";
                        try {
                            if (direct) return activeTool();
                            if (tool) return camera(nonce, remember);
                            try (InputStream input = stream.open(path, "live", 0, -1)) {
                                lines(
                                        input,
                                        line -> {
                                            if (stopped) throw new InterruptedIOException();
                                            display(line);
                                        });
                            }
                            return "영상 연결이 종료됐습니다.";
                        } finally {
                            stream.close();
                            cancelJob();
                        }
                    },
                    this::finish,
                    this::failed);
        }

        // A turn preview is already running independently. Closing the viewer must
        // not cancel the user's underlying task or start a second tool job.
        String activeTool() throws Exception {
            while (!stopped) {
                JSONObject data = api.get(path + "/live-frame");
                if (!data.optBoolean("active") || !str(data, "job").equals(str(file, "job"))) break;
                display(str(data, "frame"));
                Thread.sleep(300);
            }
            return "도구 미리보기가 종료됐습니다.";
        }

        String camera(String nonce, boolean remember) throws Exception {
            JSONObject receipt =
                    api.post(
                            path + "/player/start",
                            obj("nonce", nonce, "approve", true, "remember", remember));
            String id = str(receipt, "job_id");
            if (!id.matches("[a-f0-9]{32}")) throw new IOException("영상 작업을 확인하지 못했습니다.");
            job.set(id);
            String url =
                    path.substring(0, path.indexOf("/artifacts/")) + "/live-frame?job_id=" + id;
            long lastFrame = SystemClock.elapsedRealtime();
            while (!stopped) {
                JSONObject data = api.get(url);
                if (stopped) break;
                String state = str(data, "status");
                if (state.equals("playing") && !str(data, "frame").isEmpty()) {
                    display(str(data, "frame"));
                    lastFrame = SystemClock.elapsedRealtime();
                } else if (state.matches("queued|running|preparing|ready")) {
                    if (last == null)
                        a.ui.post(
                                () -> {
                                    if (!stopped)
                                        status(
                                                state.equals("queued")
                                                        ? "도구 실행 대기 중…"
                                                        : "카메라 연결 중…");
                                });
                } else {
                    if (state.matches("completed|failed|cancelled|timed_out")) job.set(null);
                    if (!str(data, "error").isEmpty() && !state.equals("cancelled"))
                        throw new Gateway.Failure(409, obj("code", str(data, "error")), 0);
                    return state.equals("completed") ? "재생이 끝났습니다." : "영상이 중단됐습니다.";
                }
                if (SystemClock.elapsedRealtime() - lastFrame > 30000)
                    throw new IOException("영상 연결 시간이 지났습니다.");
                Thread.sleep(state.equals("playing") ? 40 : 250);
            }
            return "";
        }

        void cancelJob() {
            String id = job.getAndSet(null);
            if (id == null) return;
            try {
                api.post(
                        path.substring(0, path.indexOf("/turns/")) + "/tool-jobs/" + id + "/cancel",
                        null);
            } catch (Exception ignored) {
                a.ui.post(
                        () -> {
                            if (!disposed && current == null)
                                status("화면을 닫았습니다. 서버 작업 종료 여부를 확인하세요.");
                        });
            }
        }

        void display(String encoded) throws IOException {
            if (stopped || encoded.equals(last)) return;
            Bitmap b = decode(encoded);
            last = encoded;
            if (stopped) return;
            if (pending.getAndSet(b) == null)
                a.ui.post(
                        () -> {
                            Bitmap next = pending.getAndSet(null);
                            if (stopped || next == null || current != this) return;
                            frame.setImageBitmap(next);
                            frame.setVisibility(View.VISIBLE);
                            status("실시간 재생 중 · 무음");
                        });
        }

        void failed(Exception e) {
            String message =
                    e instanceof Gateway.Failure f
                            ? switch (f.code) {
                                case "credential_required", "credential_unavailable" ->
                                        "도구 연결 관리에서 카메라 계정을 연결하세요.";
                                case "authentication_failed" -> "카메라 인증을 확인하세요.";
                                case "vault_review_required", "approval_changed" ->
                                        "권한이나 계정 연결을 다시 확인하세요.";
                                case "tool_version_changed", "player_context_expired" ->
                                        "현재 대화에서 새 영상 카드를 요청하세요.";
                                case "no_frame",
                                                "stream_unavailable",
                                                "media_unavailable",
                                                "decode_failed" ->
                                        "카메라에서 영상을 받지 못했습니다. 연결과 스트림을 확인하세요.";
                                default -> a.error(e);
                            }
                            : a.error(e);
            finish(message);
        }

        void finish(String message) {
            if (stopped || current != this) return;
            stopped = true;
            current = null;
            if (a.live == LivePreview.this) a.live = null;
            a.ui.removeCallbacks(expire);
            pending.set(null);
            if (!a.pool.isShutdown())
                a.pool.execute(
                        () -> {
                            stream.close();
                            cancelJob();
                        });
            frame.setImageDrawable(null);
            frame.setVisibility(View.GONE);
            review.removeAllViews();
            review.setVisibility(View.GONE);
            status(message);
            button("다시 재생", LivePreview.this::play);
        }
    }

    interface FrameSink {
        void accept(String encoded) throws IOException;
    }

    static void lines(InputStream stream, FrameSink sink) throws IOException {
        byte[] bytes = new byte[16384];
        StringBuilder line = new StringBuilder();
        int n;
        while ((n = stream.read(bytes)) != -1) {
            for (int i = 0; i < n; i++) {
                int c = bytes[i] & 255;
                if (c == '\n') {
                    if (line.length() > 0) sink.accept(line.toString());
                    line.setLength(0);
                } else if (c != '\r') {
                    if (line.length() >= 700000 || c > 127)
                        throw new IOException("영상 프레임을 읽을 수 없습니다.");
                    line.append((char) c);
                }
            }
        }
        if (line.length() > 0) throw new EOFException("영상 프레임이 중단됐습니다.");
    }

    static Bitmap decode(String encoded) throws IOException {
        if (encoded.length() > 2800000) throw new IOException("영상 프레임이 너무 큽니다.");
        byte[] bytes;
        try {
            bytes = Base64.decode(encoded, Base64.DEFAULT);
        } catch (IllegalArgumentException e) {
            throw new IOException("잘못된 영상 데이터입니다.");
        }
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(bytes, 0, bytes.length, o);
        if (!"image/jpeg".equals(o.outMimeType)
                || o.outWidth <= 0
                || o.outHeight <= 0
                || (long) o.outWidth * o.outHeight > 32000000)
            throw new IOException("잘못된 영상 프레임입니다.");
        o.inJustDecodeBounds = false;
        o.inSampleSize = 1;
        while (Math.max(o.outWidth, o.outHeight) / o.inSampleSize > 1600) o.inSampleSize *= 2;
        Bitmap image = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, o);
        if (image == null) throw new IOException("영상을 표시할 수 없습니다.");
        return image;
    }
}
