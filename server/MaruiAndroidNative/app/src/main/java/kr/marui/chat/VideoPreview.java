package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.net.Uri;

import androidx.media3.common.*;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.*;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.ProgressiveMediaSource;
import androidx.media3.ui.PlayerView;

import org.json.JSONObject;

import java.io.*;

@androidx.annotation.OptIn(markerClass = UnstableApi.class)
final class VideoPreview extends Previews.Card {
    final String kind;
    ExoPlayer player;
    PlayerView screen;
    long position;

    VideoPreview(Previews previews, JSONObject file) {
        super(previews, file);
        kind = str(file, "preview");
        status("");
        button(kind.equals("audio") ? "오디오 재생" : "동영상 재생", this::start);
    }

    void start() {
        if (player != null || disposed || !a.foreground) return;
        if (a.playing != null) a.playing.pause();
        a.playing = this;
        screen = (PlayerView) a.getLayoutInflater().inflate(R.layout.item_player, body, false);
        body.addView(screen);
        screen.setBackground(a.theme.shape(android.graphics.Color.BLACK, 12, false));
        screen.setClipToOutline(true);
        boolean audio = kind.equals("audio");
        screen.setContentDescription(name);
        screen.setControllerShowTimeoutMs(audio ? 0 : 3500);
        screen.setControllerHideOnTouch(!audio);
        screen.setShowNextButton(false);
        screen.setShowPreviousButton(false);
        screen.setShowFastForwardButton(false);
        screen.setShowRewindButton(false);
        screen.setShowSubtitleButton(false);
        screen.getLayoutParams().height = a.theme.dp(audio ? 114 : 180);
        if (!audio)
            screen.addOnLayoutChangeListener(
                    (v, l, t, r, b, ol, ot, or, ob) -> {
                        if (r - l != or - ol && r > l) {
                            v.getLayoutParams().height =
                                    Math.max(
                                            a.theme.dp(156),
                                            Math.min(a.theme.dp(520), (r - l) * 9 / 16));
                            v.requestLayout();
                        }
                    });
        ExoPlayer exo = player = new ExoPlayer.Builder(a).build();
        exo.setAudioAttributes(AudioAttributes.DEFAULT, true);
        exo.setHandleAudioBecomingNoisy(true);
        screen.setPlayer(exo);
        status("불러오는 중…");
        button("재생 닫기", this::pause);
        exo.addListener(
                new Player.Listener() {
                    public void onPlaybackStateChanged(int state) {
                        if (player != exo) return;
                        if (state == Player.STATE_ENDED) position = 0;
                        status(state == Player.STATE_BUFFERING ? "불러오는 중…" : "");
                    }

                    public void onPlayerError(PlaybackException e) {
                        if (player != exo) return;
                        pause();
                        status("재생할 수 없습니다. 다시 시도하거나 첨부 파일에서 원본을 내려받으세요.");
                        button("다시 시도", VideoPreview.this::start);
                    }
                });
        exo.setMediaSource(
                new ProgressiveMediaSource.Factory(() -> new Source(api, path, kind))
                        .createMediaSource(
                                MediaItem.fromUri(
                                        Uri.parse(Gateway.ORIGIN + path + "?preview=true"))),
                position);
        exo.prepare();
        exo.play();
    }

    @Override
    void pause() {
        if (player == null) return;
        ExoPlayer current = player;
        player = null;
        if (a.playing == this) a.playing = null;
        position =
                current.getPlaybackState() == Player.STATE_ENDED
                        ? 0
                        : Math.max(0, current.getCurrentPosition());
        screen.setPlayer(null);
        current.release();
        body.removeView(screen);
        screen = null;
        status("");
        button(position > 0 ? "이어서 재생" : "다시 재생", this::start);
    }

    /** Progressive media only. A decoder cannot redirect this source to another URL. */
    static final class Source extends BaseDataSource {
        final Gateway api;
        final String path, kind;
        Gateway.Preview request;
        InputStream input;
        Uri uri;
        long remaining;

        Source(Gateway api, String path, String kind) {
            super(true);
            this.api = api;
            this.path = path;
            this.kind = kind;
        }

        public Uri getUri() {
            return uri;
        }

        public long open(DataSpec spec) throws IOException {
            if (!spec.uri.toString().equals(Gateway.ORIGIN + path + "?preview=true")
                    || !Gateway.artifact(path)) throw new IOException("잘못된 영상 주소입니다.");
            transferInitializing(spec);
            request = api.new Preview();
            try {
                input = request.open(path, kind, spec.position, spec.length);
                remaining = request.length;
                if (spec.length >= 0 && (remaining < 0 || spec.length < remaining))
                    remaining = spec.length;
                uri = spec.uri;
                transferStarted(spec);
                return remaining;
            } catch (IOException e) {
                close();
                throw e;
            }
        }

        public int read(byte[] buffer, int offset, int count) throws IOException {
            if (count == 0) return 0;
            if (remaining == 0) return C.RESULT_END_OF_INPUT;
            int n =
                    input.read(
                            buffer,
                            offset,
                            remaining < 0 ? count : (int) Math.min(count, remaining));
            if (n < 0) {
                if (remaining > 0) throw new EOFException();
                return C.RESULT_END_OF_INPUT;
            }
            if (remaining > 0) remaining -= n;
            bytesTransferred(n);
            return n;
        }

        public void close() throws IOException {
            try {
                if (input != null) input.close();
            } finally {
                if (request != null) request.close();
                request = null;
                input = null;
                if (uri != null) {
                    uri = null;
                    transferEnded();
                }
            }
        }
    }
}
