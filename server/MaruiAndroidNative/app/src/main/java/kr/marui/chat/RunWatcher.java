package kr.marui.chat;

import static kr.marui.chat.Json.*;

import org.json.*;

import java.util.concurrent.atomic.AtomicLong;

/**
 * UI-thread state machine. Only the SSE reader owns partial and cursor. Foreground probes never
 * cancel a stream and never submit a chat request.
 */
final class RunWatcher {
    final Chat chat;
    final MainActivity a;
    final Gateway api;
    final String id, path;
    final int stamp;
    final Runnable finish;
    final StringBuilder partial = new StringBuilder();
    final AtomicLong cursor = new AtomicLong();
    final Runnable refresh = this::probe;
    long rendered, approvalSequence, checkUntil;
    boolean checking;
    final Runnable checkFrame = this::checkFrame;

    void lookForVideo() {
        if (!live() || !a.foreground || !path.matches(Gateway.TURN) || chat.isService()) return;
        checkUntil = android.os.SystemClock.elapsedRealtime() + 4500;
        checkFrame();
    }

    void checkFrame() {
        Previews previews = chat.transcript.previews;
        if (checking || !live() || !a.foreground || previews.cache.containsKey("live:" + path))
            return;
        checking = true;
        a.run(
                () -> api.get(path + "/live-frame"),
                data -> {
                    checking = false;
                    if (!live() || !a.foreground) return;
                    if (data.optBoolean("active") && str(data, "job").matches("[a-f0-9]{32}")) {
                        int index = chat.transcript.find(id);
                        if (index < 0 || !running(chat.transcript.items.get(index))) return;
                        JSONObject file =
                                obj("url", path, "job", str(data, "job"), "name", "도구 미리보기");
                        previews.cache.put("live:" + path, new LivePreview(previews, file));
                        chat.transcript.notifyItemChanged(index);
                    } else if (android.os.SystemClock.elapsedRealtime() < checkUntil)
                        a.ui.postDelayed(checkFrame, 650);
                },
                error -> checking = false);
    }

    volatile boolean stopped;
    boolean streamOpen, probeOpen, probeAgain, eventsAvailable = true;
    int delay = 3000;
    String text = "";
    JSONArray approvals = new JSONArray();

    RunWatcher(Chat chat, String id, int stamp, Runnable finish) {
        this.chat = chat;
        a = chat.a;
        api = a.api;
        this.id = id;
        this.stamp = stamp;
        this.finish = finish;
        path = chat.path() + "/turns/" + id;
    }

    static boolean pending(JSONObject t) {
        return running(t)
                || running(child(t, "service_forward"))
                || running(child(t, "marui_forward"))
                || running(child(t, "service_batch"))
                || str(child(t, "plan"), "phase")
                        .matches("planning|approval|executing|summarizing");
    }

    boolean live() {
        return !stopped && chat.alive(stamp);
    }

    void stop() {
        stopped = true;
        a.ui.removeCallbacks(checkFrame);
        chat.transcript.previews.finishTurn(path);
        a.ui.removeCallbacks(refresh);
        finish.run();
    }

    void start() {
        if (!live() || !a.foreground || streamOpen) return;
        int i = chat.transcript.find(id);
        if (i < 0) {
            stop();
            return;
        }
        if (!eventsAvailable || !running(chat.transcript.items.get(i))) {
            probe();
            return;
        }
        streamOpen = true;
        a.run(
                () -> {
                    api.events(
                            path,
                            cursor.get(),
                            (seq, type, raw) -> {
                                if (stopped) return false;
                                if (seq <= cursor.get()) return true;
                                JSONObject payload = new JSONObject(raw);
                                cursor.set(seq);
                                if (type.matches(
                                        "turn.completed|turn.failed|turn.cancelled|turn.timed_out"))
                                    return false;
                                if (type.startsWith("approval.")) {
                                    a.ui.post(
                                            () -> {
                                                if (!live() || seq <= approvalSequence) return;
                                                approvalSequence = seq;
                                                probe();
                                            });
                                    return true;
                                }
                                if (type.equals("turn.progress")
                                                && str(payload, "stage").equals("tool")
                                        || type.equals("turn.report")
                                                && str(child(payload, "report"), "stage")
                                                        .equals("tool"))
                                    a.ui.post(this::lookForVideo);
                                String progress = "";
                                if (type.equals("message.delta")) {
                                    partial.append(str(payload, "delta"));
                                    if (System.currentTimeMillis() - rendered < 90) return true;
                                    rendered = System.currentTimeMillis();
                                } else if (type.equals("turn.progress"))
                                    progress =
                                            str(
                                                    child(a.theme.labels, "progressStages"),
                                                    str(payload, "stage"),
                                                    "처리 중…");
                                else if (type.equals("turn.report"))
                                    progress = str(child(payload, "report"), "message");
                                else if (type.equals("plan.preparing")) progress = "계획 중…";
                                else if (!type.equals("turn.started")) return true;
                                String current = partial.toString(), label = progress;
                                a.ui.post(
                                        () -> {
                                            if (!live()) return;
                                            int index = chat.transcript.find(id);
                                            if (index < 0
                                                    || !running(chat.transcript.items.get(index)))
                                                return;
                                            text = current;
                                            chat.update(
                                                    obj(
                                                            "turn_id",
                                                            id,
                                                            "status",
                                                            "running",
                                                            "message",
                                                            obj("content", text),
                                                            "progressText",
                                                            label,
                                                            "approvals",
                                                            approvals));
                                        });
                                return true;
                            });
                    return true;
                },
                ignored -> streamEnded(null),
                this::streamEnded);
    }

    private void streamEnded(Exception e) {
        if (!live()) return;
        streamOpen = false;
        if (e instanceof Gateway.Failure f && f.status == 410) eventsAvailable = false;
        if (e instanceof Gateway.Failure f && f.status == 429) {
            failure(f);
            return;
        }
        probe();
    }

    void probe() {
        if (!live() || !a.foreground) return;

        if (probeOpen) {
            probeAgain = true;
            return;
        }
        probeAgain = false;
        a.ui.removeCallbacks(refresh);
        probeOpen = true;

        a.run(
                () -> snapshot(),
                result -> {
                    probeOpen = false;
                    if (!live()) return;
                    long seq = result.optLong("approval_sequence", 0);
                    if (running(result)
                            && result.has("approval_sequence")
                            && seq < approvalSequence) {
                        later(probeAgain ? 0 : 1000);
                        return;
                    }

                    if (result.has("approvals")) {
                        approvalSequence = Math.max(approvalSequence, seq);
                        approvals = arr(result, "approvals");
                    }
                    if (running(result)
                            && !text.isEmpty()
                            && str(child(result, "message"), "content").isEmpty()) {
                        try {
                            result.put("message", obj("content", text));
                        } catch (JSONException ignored) {
                        }
                    }
                    delay = 3000;
                    chat.update(result);
                    if (!pending(result)) {
                        stop();
                        a.refresh();
                        return;
                    }
                    if (!streamOpen
                            && running(result)
                            && eventsAvailable
                            && approvals.length() == 0) a.ui.postDelayed(this::start, 500);
                    later(probeAgain ? 0 : 3000);
                },
                e -> {
                    probeOpen = false;
                    if (live()) failure(e);
                });
    }

    private JSONObject snapshot() throws Exception {
        JSONObject result = api.get(path);
        // Service approvals carry an internal turn ID and belong to the service task.
        JSONObject single = child(result, "service_forward");
        if (running(single)) serviceApprovals(single, result);
        for (JSONObject part : rows(child(result, "service_batch"), "parts"))
            if (running(part)) serviceApprovals(part, result);
        return result;
    }

    private void serviceApprovals(JSONObject item, JSONObject result) {
        String task = str(item, "task_id");
        if (!task.matches("[a-zA-Z0-9_-]+")) return;
        try {
            JSONObject data = api.get("/v1/services/tasks/" + task);
            if (data.has("expired_vault_reviews")) {
                JSONArray cards = arr(result, "expired_vault_reviews");
                for (JSONObject card : rows(data, "expired_vault_reviews")) cards.put(card);
                result.put("expired_vault_reviews", cards);
            }
            if (data.has("approval_turn")) item.put("approval_turn", data.get("approval_turn"));
            if (data.has("approvals")) item.put("approvals", data.get("approvals"));
        } catch (Exception ignored) {
            /* A later read can recover the task. */
        }
    }

    private void later(int ms) {
        a.ui.removeCallbacks(refresh);
        if (a.foreground) a.ui.postDelayed(refresh, ms);
    }

    private void failure(Exception e) {
        if (e instanceof Gateway.Failure f
                && f.status < 500
                && f.status != 408
                && f.status != 429) {
            stop();
            a.notice(a.error(e));
            return;
        }
        if (delay == 3000) a.notice("연결을 다시 시도하는 중…");
        int wait = e instanceof Gateway.Failure f ? f.wait * 1000 : 0;
        later(Math.max(wait, delay));
        delay = Math.min(delay * 2, 15000);
    }
}
