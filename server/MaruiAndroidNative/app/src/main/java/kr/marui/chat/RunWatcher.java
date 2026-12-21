package kr.marui.chat;

import static kr.marui.chat.Json.*;

import org.json.*;

import java.util.concurrent.atomic.AtomicLong;

// Subscribe once. Recovery reads the existing turn. It never repeats chat or tool calls.
final class RunWatcher {
    final Chat chat;
    final MainActivity a;
    final Gateway api;
    final String id, path;
    final int stamp;
    final Runnable finish;
    final StringBuilder partial = new StringBuilder();
    final AtomicLong cursor = new AtomicLong();
    long rendered;
    int delay = 3000;
    boolean stream = true;

    RunWatcher(Chat c, String id, int stamp, Runnable finish) {
        chat = c;
        a = c.a;
        api = a.api;
        this.id = id;
        this.stamp = stamp;
        this.finish = finish;
        path = c.path() + "/turns/" + id;
    }

    static boolean pending(JSONObject t) {
        return running(t)
                || running(child(t, "service_forward"))
                || running(child(t, "marui_forward"))
                || running(child(t, "service_batch"))
                || str(child(t, "plan"), "phase")
                        .matches("planning|approval|executing|summarizing");
    }

    void start() {
        if (!chat.alive(stamp)) return;
        if (!a.foreground) {
            finish.run();
            return;
        }
        a.run(
                () -> {
                    if (stream)
                        try {
                            api.events(
                                    path,
                                    cursor.get(),
                                    (seq, type, raw) -> {
                                        if (!chat.alive(stamp)) return false;
                                        JSONObject event = new JSONObject(raw);
                                        cursor.set(seq);
                                        if (type.matches(
                                                "turn.completed|turn.failed|turn.cancelled|turn.timed_out|approval.requested|approval.resolved"))
                                            return false;
                                        String progress = "";
                                        if (type.equals("message.delta")) {
                                            partial.append(str(event, "delta"));
                                            if (System.currentTimeMillis() - rendered < 90)
                                                return true;
                                            rendered = System.currentTimeMillis();
                                        } else if (type.equals("turn.progress"))
                                            progress =
                                                    str(
                                                            child(a.theme.labels, "progressStages"),
                                                            str(event, "stage"),
                                                            "처리 중…");
                                        else if (type.equals("turn.report"))
                                            progress = str(child(event, "report"), "message");
                                        else if (type.equals("plan.preparing")) progress = "계획 중…";
                                        else if (!type.equals("turn.started")) return true;
                                        JSONObject update =
                                                obj(
                                                        "turn_id",
                                                        id,
                                                        "status",
                                                        "running",
                                                        "message",
                                                        obj("content", partial.toString()),
                                                        "progressText",
                                                        progress);
                                        a.ui.post(
                                                () -> {
                                                    if (chat.alive(stamp)) chat.update(update);
                                                });
                                        return true;
                                    });
                        } catch (Gateway.Failure f) {
                            if (f.status == 401
                                    || f.status == 403
                                    || f.status == 404
                                    || f.status == 429) throw f;
                            if (f.status == 410) stream = false;
                        } catch (java.io.IOException ignored) {
                        }
                    return api.get(path);
                },
                t -> {
                    if (!chat.alive(stamp)) return;
                    delay = 3000;
                    if (running(t)
                            && str(child(t, "message"), "content").isEmpty()
                            && partial.length() > 0)
                        try {
                            t.put("message", obj("content", partial.toString()));
                        } catch (JSONException ignored) {
                        }
                    chat.update(t);
                    if (pending(t)) {
                        stream = running(t) && arr(t, "approvals").length() == 0;
                        a.ui.postDelayed(this::start, stream ? 400 : 3000);
                    } else {
                        finish.run();
                        a.refresh();
                    }
                },
                e -> {
                    if (!chat.alive(stamp)) return;
                    if (e instanceof Gateway.Failure f
                            && f.status < 500
                            && f.status != 408
                            && f.status != 429) {
                        finish.run();
                        a.notice(a.error(e));
                        return;
                    }
                    if (delay == 3000) a.notice("연결을 다시 시도하는 중…");
                    stream = false;
                    int wait = e instanceof Gateway.Failure f ? f.wait * 1000 : 0;
                    a.ui.postDelayed(this::start, Math.max(wait, delay));
                    delay = Math.min(delay * 2, 15000);
                });
    }
}
