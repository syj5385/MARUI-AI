package kr.marui.chat;

import static kr.marui.chat.Json.*;

import org.json.*;

import java.util.concurrent.atomic.AtomicLong;

/**
 * UI-thread state machine. Only the SSE reader advances the cursor. Foreground probes never cancel
 * a stream and never submit a chat request.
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
    long approvalSequence, checkUntil;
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
                        chat.transcript.refreshRow(index);
                    } else if (android.os.SystemClock.elapsedRealtime() < checkUntil)
                        a.ui.postDelayed(checkFrame, 650);
                },
                error -> checking = false);
    }

    volatile boolean stopped;
    boolean streamOpen, probeOpen, probeAgain, eventsAvailable = true;
    int delay = 3000;
    String text = "";
    boolean reportsOpen, scheduled;
    private final Runnable flush = this::renderText;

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
        a.ui.removeCallbacks(flush);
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
                                if (seq==0 && type.equals("mobile.call")) {
                                    a.ui.post(()->chat.privateWidgetTurn(id));
                                    JSONObject call = new JSONObject(raw);
                                    a.ui.post(() -> {
                                        if (live() && a.foreground && api == a.api)
                                            new MobileChat(chat).tool(this, call);
                                    });
                                    return true;
                                }
                                if (type.equals("work.history")) return history(raw);
                                if (type.equals("work.jobs")) {
                                    JSONArray jobs = new JSONObject(raw).getJSONArray("jobs");
                                    a.ui.post(() -> jobs(jobs));
                                    return true;
                                }
                                if (seq <= cursor.get()) return true;
                                JSONObject payload = new JSONObject(raw);
                                cursor.set(seq);
                                if (type.matches(
                                        "turn.completed|turn.failed|turn.cancelled|turn.timed_out"))
                                    return false;
                                a.ui.post(() -> frame(seq, type, payload));
                                return true;
                            });
                    return true;
                },
                ignored -> streamEnded(null),
                this::streamEnded);
    }

    private int index() {
        return live() ? chat.transcript.find(id) : -1;
    }

    private void jobs(JSONArray jobs) {
        int i = index();
        if (i < 0) return;
        JSONObject t = chat.transcript.items.get(i);
        if (!running(t)) return;
        JSONArray old = arr(t, "_workJobs");
        boolean refresh = !separateJobs(old).equals(separateJobs(jobs));
        boolean first = !t.has("_workJobs");
        if (old.length() > 0 && jobs.length() == 0 && "tool".equals(str(t, "_stage")))
            stage(t, "tool_returned");
        set(t, "_workJobs", jobs);
        t.remove("_reconnecting");
        if (refresh) chat.refreshJobs();
        if (first || refresh) chat.transcript.refreshRow(i);
        else chat.transcript.updateWork(i);
    }

    private java.util.Set<String> separateJobs(JSONArray jobs) {
        java.util.Set<String> ids = new java.util.HashSet<>();
        for (JSONObject job : rows(jobs))
            if (job.optBoolean("question_pending") || job.optBoolean("background"))
                ids.add(str(job, "job_id") + ":" + job.optBoolean("question_pending"));
        return ids;
    }

    private void stage(JSONObject t, String stage) {
        set(t, "_stage", stage);
        set(t, "progressText", str(child(a.theme.labels, "progressStages"), stage, "처리 중…"));
    }

    private void renderText() {
        scheduled = false;
        int i = index();
        if (i < 0) return;
        JSONObject t = chat.transcript.items.get(i);
        if (!running(t)) return;
        text = partial.toString();
        set(t, "message", obj("content", text));
        chat.transcript.updateWork(i);
    }

    private void frame(long seq, String type, JSONObject payload) {
        int i = index();
        if (i < 0) return;
        JSONObject t = chat.transcript.items.get(i);
        if (!running(t)) return;
        t.remove("_reconnecting");
        if (type.startsWith("approval.")) {
            if (seq > approvalSequence) {
                approvalSequence = seq;
                probe();
            }
            return;
        }
        switch (type) {
            case "turn.started" -> {
                set(t, "status", "running");
                set(t, "progressText", "서버에서 요청을 준비하는 중…");
                chat.update(t);
                return;
            }
            case "message.delta" -> {
                partial.append(str(payload, "delta"));
                if (!"preview".equals(str(t, "_stage"))) stage(t, "writing");
                t.remove("backend_message");
                if (!scheduled) {
                    scheduled = true;
                    a.ui.postDelayed(flush, 90);
                }
                return;
            }
            case "turn.intent" -> {
                if (child(t, "intent_chip").optBoolean("edited")) return;
                set(t, "intent_chip", child(payload, "intent_chip"));
                chat.update(t);
                return;
            }
            case "turn.progress" -> {
                String phase = str(payload, "stage");
                if (phase.equals("tool") && !"job".equals(str(payload, "source"))) lookForVideo();
                stage(t, phase);
                if ("preview".equals(phase) && payload.optBoolean("secure_input"))
                    set(t, "progressText", "보안 입력 준비 중…");
                set(t, "backend_message", str(payload, "backend_message"));
                if (phase.equals("preview") || phase.equals("attachment")) {
                    a.ui.removeCallbacks(flush);
                    scheduled = false;
                    partial.setLength(0);
                    text = "";
                    set(t, "message", obj("content", ""));
                }
            }
            case "turn.report" -> {
                JSONObject report = child(payload, "report");
                set(report, "active", true);
                long at = WorkProgress.timestamp(str(payload, "timestamp"));
                set(report, "updated_at", (at > 0 ? at : System.currentTimeMillis()) / 1000.0);
                mergeReports(t, new JSONArray().put(report));
            }
            case "settings.instructions_updated",
                            "settings.memory_updated",
                            "settings.memory_deleted",
                            "markdown.updated" ->
                    stage(t, "model_wait");
            case "plan.preparing" -> set(t, "progressText", "계획 중…");
            case "settings.instructions_updating" -> set(t, "progressText", "대화 지침 업데이트 중…");
            case "settings.memory_preparing" -> set(t, "progressText", "장기기억에 저장할 내용 확인 중…");
            case "settings.memory_updating" -> set(t, "progressText", "장기기억 업데이트 중…");
            default -> {
                return;
            }
        }
        chat.transcript.updateWork(i);
    }

    private boolean history(String raw) throws JSONException {
        JSONObject snapshot = new JSONObject(raw);
        a.ui.post(() -> {
            int i = index();
            if (i < 0) return;
            JSONObject t = chat.transcript.items.get(i);
            if (pending(t) && mergeHistory(t, snapshot)) chat.transcript.updateWork(i);
        });
        return true;
    }

    static boolean mergeHistory(JSONObject t, JSONObject snapshot) {
        if (snapshot.optLong("revision") <= child(t, "work_history").optLong("revision"))
            return false;
        set(t, "work_history", snapshot);
        return true;
    }

    private static void mergeReports(JSONObject t, JSONArray reports) {
        JSONArray old = arr(t, "reports");
        if (old.length() > 0
                && (reports.length() == 0
                        || old.optJSONObject(0).optDouble("updated_at", 0)
                                > reports.optJSONObject(0).optDouble("updated_at", 0))) return;
        set(t, "reports", reports);
    }

    // The original event stream ends on handoff. Child reports have no replay id.
    private void followReports() {
        if (reportsOpen || !a.foreground || !path.matches(Gateway.TURN)) return;
        reportsOpen = true;
        a.run(
                () -> {
                    api.reports(
                            path,
                            (seq, type, raw) -> {
                                if (stopped) return false;
                                if (type.equals("work.history")) return history(raw);
                                if (type.equals("work.reports")) {
                                    JSONArray reports = new JSONArray(raw);
                                    a.ui.post(
                                            () -> {
                                                int i = index();
                                                if (i < 0) return;
                                                JSONObject t = chat.transcript.items.get(i);
                                                if (!pending(t)) return;
                                                mergeReports(t, reports);
                                                chat.transcript.updateWork(i);
                                            });
                                }
                                return true;
                            });
                    return true;
                },
                x -> reportsOpen = false,
                e -> reportsOpen = false);
    }

    private void reconnecting() {
        int i = index();
        if (i < 0) return;
        JSONObject t = chat.transcript.items.get(i);
        if (!pending(t)) return;
        set(t, "_reconnecting", true);
        chat.transcript.updateWork(i);
    }

    private void streamEnded(Exception e) {
        if (!live()) return;
        streamOpen = false;
        if (e != null) reconnecting();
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
                    }
                    int currentIndex = index();
                    if (currentIndex < 0) {
                        stop();
                        return;
                    }
                    JSONObject old = chat.transcript.items.get(currentIndex);
                    if (running(result)) {
                        for (String key : new String[] {"progressText", "_stage", "_workJobs"})
                            if (old.has(key)) set(result, key, old.opt(key));
                        if (!text.isEmpty() || str(old, "_stage").matches("preview|attachment"))
                            set(result, "message", obj("content", text));
                    }
                    if (pending(result)) mergeHistory(result, child(old, "work_history"));
                    if (pending(result) && old.has("reports"))
                        mergeReports(result, arr(old, "reports"));
                    if (!running(result)
                            && old.has("_workJobs")
                            && arr(old, "_workJobs").length() > 0) chat.refreshJobs();
                    delay = 3000;
                    chat.update(result);
                    if (!pending(result)) {
                        stop();
                        a.refresh();
                        return;
                    }
                    if (!running(result)
                            && !"approval".equals(str(child(result, "plan"), "phase"))
                            && !running(child(result, "marui_forward"))) followReports();
                    if (!streamOpen
                            && running(result)
                            && eventsAvailable
                            && arr(result, "approvals").length() == 0)
                        a.ui.postDelayed(this::start, 500);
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
        reconnecting();
        if (delay == 3000) a.notice("연결을 다시 시도하는 중…");
        int wait = e instanceof Gateway.Failure f ? f.wait * 1000 : 0;
        later(Math.max(wait, delay));
        delay = Math.min(delay * 2, 15000);
    }
}
