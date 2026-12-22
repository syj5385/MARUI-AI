package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MainActivity.click;

import android.graphics.Typeface;
import android.view.*;
import android.widget.*;

import androidx.recyclerview.widget.RecyclerView;

import org.json.*;

import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;

final class Transcript extends RecyclerView.Adapter<Transcript.Cell> {
    static class Cell extends RecyclerView.ViewHolder {
        Cell(View root) {
            super(root);
        }
    }

    final List<JSONObject> items = new ArrayList<>();
    private final Map<String, List<JSONObject>> jobs = new HashMap<>();
    private final Set<String> expanded = new HashSet<>();
    final Approvals reviews;
    final Previews previews;
    final Chat c;
    final MainActivity a;

    Transcript(Chat chat) {
        reviews = new Approvals(chat);
        previews = new Previews(chat);
        c = chat;
        a = c.a;
    }

    int find(String id) {
        for (int i = items.size() - 1; i >= 0; i--)
            if (id.equals(str(items.get(i), "turn_id"))) return i;
        return -1;
    }

    void clear() {
        items.clear();
        reviews.clear();
        expanded.clear();
        jobs.clear();
        notifyDataSetChanged();
    }

    void upsert(JSONObject item, boolean notify) {
        String id = str(item, "turn_id");
        if (item.has("superseded_by_turn_id") && !item.isNull("superseded_by_turn_id")) return;
        int index = id.isEmpty() ? -1 : find(id);
        if (RunWatcher.pending(item) && !item.has("_received"))
            set(
                    item,
                    "_received",
                    index < 0
                            ? System.currentTimeMillis()
                            : items.get(index).optLong("_received", System.currentTimeMillis()));
        if (!running(item) && jobs.containsKey(id))
            jobs.get(id).removeIf(j -> j.has("background") && !j.optBoolean("background"));
        if (index < 0) {
            items.add(item);
            notifyItemInserted(items.size() - 1);
        } else {
            JSONObject old = items.get(index);
            try {
                for (String field : new String[] {"input", "created_at"})
                    if (!item.has(field) && old.has(field)) item.put(field, old.get(field));
            } catch (JSONException ignored) {
            }
            items.set(index, item);
            if (notify) notifyItemChanged(index);
        }
    }

    static boolean finished(JSONObject job) {
        return !job.isNull("finished") && !Boolean.FALSE.equals(job.opt("finished"))
                || str(job, "status")
                        .matches("completed|failed|cancelled|interrupted|timeout|timed_out");
    }

    boolean hasActiveJobs() {
        for (List<JSONObject> group : jobs.values())
            for (JSONObject job : group) if (!finished(job)) return true;
        for (JSONObject t : items) if (t.has("job") && !finished(child(t, "job"))) return true;
        return false;
    }

    void jobs(List<JSONObject> result) {
        Map<String, List<JSONObject>> next = new LinkedHashMap<>();
        Set<String> standalone = new HashSet<>();
        for (JSONObject job : result) {
            String id = str(job, "turn_id");
            if (id.isEmpty()) {
                String key = "job:" + str(job, "job_id");
                standalone.add(key);
                int i = find(key);
                if (i < 0 || !child(items.get(i), "job").toString().equals(job.toString()))
                    upsert(
                            obj("turn_id", key, "job", job, "created_at", str(job, "created")),
                            true);
            } else {
                int i = find(id);
                if (i >= 0
                        && !running(items.get(i))
                        && job.has("background")
                        && !job.optBoolean("background")
                        && !finished(job)) continue;
                next.computeIfAbsent(id, k -> new ArrayList<>()).add(job);
            }
        }
        for (int i = items.size() - 1; i >= 0; i--) {
            JSONObject t = items.get(i);
            String key = str(t, "turn_id");
            if (t.has("job") && key.startsWith("job:") && !standalone.contains(key)) {
                items.remove(i);
                notifyItemRemoved(i);
            }
        }
        Set<String> changed = new HashSet<>(jobs.keySet());
        changed.addAll(next.keySet());
        for (String id : changed) {
            int i = find(id);
            if (i >= 0 && !String.valueOf(jobs.get(id)).equals(String.valueOf(next.get(id))))
                notifyItemChanged(i);
        }
        jobs.clear();
        jobs.putAll(next);
        c.controls();
    }

    // Keep streaming updates away from interactive cards, approval inputs and media.
    void updateWork(int index) {
        boolean follow = !c.list.canScrollVertically(1);
        notifyItemChanged(index, "work");
        if (follow) c.bottom();
    }

    @Override
    public void onBindViewHolder(Cell h, int pos, List<Object> payloads) {
        JSONObject t = items.get(pos);
        if (!payloads.isEmpty() && RunWatcher.pending(t)) {
            work(h.itemView, t);
        } else onBindViewHolder(h, pos);
    }

    static String finalText(JSONObject t) {
        if (RunWatcher.pending(t) || !"completed".equals(str(t, "status"))) return "";
        JSONObject m = child(t, "message");
        String text = str(m, "content"), prefix = str(m, "progress");
        if (!prefix.isEmpty()
                && text.startsWith(prefix)
                && !text.substring(prefix.length()).trim().isEmpty())
            return text.substring(prefix.length()).trim();
        return text;
    }

    private void work(View root, JSONObject t) {
        root.<WorkProgress>findViewById(R.id.workProgress).bind(a.theme, t);
        JSONObject m = child(t, "message");
        String raw = str(m, "content");
        String note =
                RunWatcher.pending(t) || !"completed".equals(str(t, "status"))
                        ? raw
                        : raw.equals(finalText(t)) ? "" : str(m, "progress").trim();
        LinearLayout prose = root.findViewById(R.id.workText);
        prose.setVisibility(note.isEmpty() ? View.GONE : View.VISIBLE);
        if (!note.equals(prose.getTag(R.id.workText))) {
            MarkdownBlocks.bind(a, prose, note, a.theme.cardFont);
            prose.setTag(R.id.workText, note);
        }
        LinearLayout controls = root.findViewById(R.id.workJobs);
        String key = arr(t, "_workJobs").toString();
        if (!key.equals(controls.getTag(R.id.workJobs))) {
            controls.removeAllViews();
            for (JSONObject j : rows(t, "_workJobs"))
                if (!j.optBoolean("question_pending") && !j.optBoolean("background"))
                    job(controls, j);
            controls.setTag(R.id.workJobs, key);
        }
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    @Override
    public Cell onCreateViewHolder(ViewGroup p, int type) {
        return new Cell(a.getLayoutInflater().inflate(R.layout.item_message, p, false));
    }

    static String time(String iso) {
        try {
            return DateTimeFormatter.ofPattern("yyyy. M. d. HH:mm", Locale.KOREA)
                    .withZone(ZoneId.of("Asia/Seoul"))
                    .format(Instant.parse(iso));
        } catch (RuntimeException e) {
            return "";
        }
    }

    TextView label(LinearLayout p, CharSequence s) {
        TextView b = (TextView) a.getLayoutInflater().inflate(R.layout.item_text, p, false);
        b.setText(s);
        p.addView(b);
        a.theme.paint(b);
        b.setTextSize(a.theme.cardFont);
        return b;
    }

    @Override
    public void onBindViewHolder(Cell h, int pos) {
        JSONObject t = items.get(pos), m = child(t, "message"), in = child(t, "input");
        View root = h.itemView;
        Appearance theme = a.theme;
        String tid = str(t, "turn_id"), question = str(in, "content"), state = str(t, "status");
        LinearLayout actions = root.findViewById(R.id.actions),
                extra = root.findViewById(R.id.extras);
        LinearLayout media = root.findViewById(R.id.finalMedia);
        media.removeAllViews();
        root.findViewById(R.id.workText).setTag(R.id.workText, null);
        root.findViewById(R.id.workJobs).setTag(R.id.workJobs, null);
        actions.removeAllViews();
        extra.removeAllViews();
        theme.paint(root);
        boolean queued = state.equals("queued") && c.active() != t;
        root.setVisibility(queued ? View.GONE : View.VISIBLE);
        root.getLayoutParams().height = queued ? 0 : ViewGroup.LayoutParams.WRAP_CONTENT;
        LinearLayout user = root.findViewById(R.id.user), box = root.findViewById(R.id.contentBox);
        user.setVisibility(
                question.isEmpty() && arr(in, "attachments").length() == 0
                        ? View.GONE
                        : View.VISIBLE);
        user.setBackground(theme.shape(theme.bubble, 13, true));
        ((TextView) root.findViewById(R.id.author)).setText("나");
        ((TextView) root.findViewById(R.id.time)).setText(time(str(t, "created_at")));
        TextView sent = root.findViewById(R.id.requestText);
        StringBuilder names = new StringBuilder();
        for (JSONObject f : rows(in, "attachments")) {
            if (!question.isEmpty() || names.length() > 0) names.append("\n");
            names.append("📎 ").append(str(f, "name"));
        }
        sent.setText(question + names);
        click(root, R.id.copy, () -> a.copy(question));
        String source = backend(str(c.current, "backend"));
        if (t.has("schedule_result")) source = "예약 실행";
        else if (t.has("job")) source = "도구 실행";
        else if (t.has("context_event")) source += " · " + str(t, "context_event");
        ((TextView) root.findViewById(R.id.sender)).setText(source);
        box.setBackground(theme.shape(theme.surface, 14, true));
        ((MessageLayout) root).setCardPercent(theme.percent);
        work(root, t);
        String copy = finalText(t);
        MarkdownBlocks.bind(a, root.findViewById(R.id.answerBlocks), copy, theme.cardFont);
        if (!str(t, "error").isEmpty())
            label(extra, str(child(theme.labels, "errors"), str(t, "error"), str(t, "error")))
                    .setTextColor(theme.red);
        if (!str(t, "backend_message").isEmpty()) label(extra, str(t, "backend_message"));
        if (t.has("job")) job(extra, child(t, "job"));
        if (jobs.containsKey(tid))
            for (JSONObject job : jobs.get(tid)) {
                if (t.has("_workJobs") && !job.optBoolean("background") && !finished(job)) {
                    boolean asked = false;
                    for (JSONObject live : rows(t, "_workJobs"))
                        if (str(live, "job_id").equals(str(job, "job_id"))
                                && live.optBoolean("question_pending")) asked = true;
                    if (!asked) continue;
                }
                job(extra, job);
            }
        if (t.has("schedule_result")) {
            String id = str(child(t, "schedule_result"), "source_session_id");
            if (!id.isEmpty()) c.button(extra, "대화창으로 이동", () -> c.open(id));
        }
        for (String key : new String[] {"service_forward", "marui_forward", "service_batch"}) {
            JSONObject f = child(t, key);
            if (f.length() == 0) continue;
            label(extra, str(f, "service_id", "실행") + " · " + str(f, "status"));
            if (!str(f, "reply").isEmpty()) label(extra, str(f, "reply"));
            approvals(extra, f, c.turn(t));
            for (JSONObject r : rows(f, "parts")) approvals(extra, r, c.turn(t));
        }
        JSONObject plan = child(t, "plan");
        if (plan.length() > 0) plan(extra, t, plan);
        approvals(extra, t, c.turn(t));
        reviews.notices(extra, t);
        if (running(t)) previews.activeTurn(extra, c.turn(t));
        if (m.has("clarification") && pos == items.size() - 1 && !c.isService()) {
            JSONObject q = child(m, "clarification");
            label(extra, str(q, "question")).setTypeface(a.theme.face, Typeface.BOLD);
            c.button(extra, "답변하기", () -> clarify(tid, q));
        }
        if (state.matches("failed|cancelled|timed_out|unknown") && !question.isEmpty()) {
            c.button(
                    actions,
                    "재전송",
                    () ->
                            Page.confirm(
                                    a,
                                    "이미 실행된 작업이 있는지 먼저 확인하세요. 원래 요청을 다시 보낼까요?",
                                    "재전송",
                                    () -> c.command(t, "retry")));
        }
        List<JSONObject> files = rows(m, "attachments");
        for (JSONObject f : rows(m, "images")) a.media.thumbnail(media, f);
        for (JSONObject f : rows(in, "attachments"))
            if (str(f, "kind").equals("image") && f.has("url")) a.media.thumbnail(extra, f);
        boolean expense = false;
        for (JSONObject f : files) {
            if ("shared_expense".equals(str(f, "template"))) {
                if (!expense)
                    c.button(extra, "공동생활비", () -> new Expense(a, str(f, "url")).restore());
                expense = true;
                continue;
            }
            String type = str(f, "preview");
            if (type.equals("image")) a.media.thumbnail(media, f);
            previews.mount(media, f);
            if (type.equals("interactive")
                    && !f.optBoolean("inline")
                    && !f.optBoolean("tool_stream")) {
                c.button(
                        extra,
                        str(f, "name").equals("secure-input.marui.json") ? "보안 입력" : "실행 및 실시간 보기",
                        () -> new Cards(c).controls(f));
            }
            if (f.optBoolean("preview_unavailable"))
                label(extra, "미리보기 전용입니다. 실행 형식이나 러너 연결을 확인하세요.");
        }
        box.setVisibility(copy.isEmpty() && media.getChildCount() == 0 ? View.GONE : View.VISIBLE);
        downloads(actions, files, tid);
        View footer = root.findViewById(R.id.footer);
        footer.setVisibility(copy.isEmpty() ? View.GONE : View.VISIBLE);
        ((TextView) root.findViewById(R.id.answerTime)).setText(time(str(t, "completed_at")));
        click(root, R.id.copyAnswer, () -> a.copy(copy));
        click(
                root,
                R.id.expand,
                () -> {
                    Page page = new Page(a, "답변");
                    MarkdownBlocks.add(a, page.body, copy, a.theme.cardFont);
                    for (JSONObject f : rows(m, "images")) a.media.thumbnail(page.body, f);
                    page.action("답변 복사", () -> a.copy(copy));
                });
    }

    private void clarify(String tid, JSONObject q) {
        Page p = new Page(a, "추가 질문");
        p.text(str(q, "question"));
        List<String> options = new ArrayList<>();
        options.add("선택 안 함");
        JSONArray values = arr(q, "options");
        for (int i = 0; i < values.length(); i++) options.add(values.optString(i));
        int[] selected = {0};
        p.select("선택", options, 0, i -> selected[0] = i);
        EditText note = p.input("추가 의견", "", 32000);
        p.action(
                "답변 보내기",
                () -> {
                    String choice = selected[0] == 0 ? "" : options.get(selected[0]),
                            text = note.getText().toString().trim();
                    if (text.isEmpty() && choice.isEmpty()) return;
                    if (c.active() != null || find(tid) != items.size() - 1) {
                        a.notice("최신 대화를 확인하세요.");
                        return;
                    }
                    p.close();
                    c.submit(
                            false,
                            choice.isEmpty()
                                    ? text
                                    : choice + (text.isEmpty() ? "" : "\n\n추가 의견: " + text),
                            tid);
                });
    }

    void plan(LinearLayout p, JSONObject turn, JSONObject plan) {
        String phase = str(plan, "phase");
        label(
                p,
                switch (phase) {
                    case "approval" -> "계획 확인";
                    case "executing" -> "계획 실행 중";
                    case "summarizing" -> "결과 정리 중";
                    case "done" -> "계획 완료";
                    case "cancelled" -> "계획 취소됨";
                    default -> "계획 · " + phase;
                });
        for (JSONObject group : rows(plan, "approvals")) approvals(p, group, c.turn(turn));
        if (!phase.equals("approval")) return;
        boolean change = plan.optBoolean("amendment");
        c.button(p, change ? "변경 승인" : "계획대로 실행", () -> decision(turn, plan, "approve", ""));
        if (!change)
            c.button(
                    p,
                    "계획 수정",
                    () ->
                            Page.edit(
                                    a,
                                    "어떤 부분을 수정할까요?",
                                    "",
                                    4000,
                                    (page, s) -> {
                                        if (!s.trim().isEmpty()) {
                                            page.close();
                                            decision(turn, plan, "revise", s);
                                        }
                                    }));
        c.button(p, "취소", () -> decision(turn, plan, "cancel", ""));
    }

    void decision(JSONObject t, JSONObject plan, String action, String note) {
        String path = c.turn(t), sid = c.sid();
        a.run(
                () ->
                        a.api.post(
                                path + "/plan",
                                obj(
                                        "action",
                                        action,
                                        "revision",
                                        plan.getInt("revision"),
                                        "note",
                                        note)),
                updated -> {
                    if (sid.equals(c.sid())) {
                        c.update(updated);
                        c.watch(str(t, "turn_id"));
                    }
                });
    }

    void approvals(LinearLayout p, JSONObject t, String original) {
        JSONObject source = child(t, "approval_turn");
        String path =
                source.length() == 0
                        ? original
                        : Gateway.S + "/" + session(source) + "/turns/" + str(source, "turn_id");
        for (JSONObject approval : rows(t, "approvals")) {
            if (approval.optJSONObject("vault_review") != null
                    || approval.optJSONObject("execution") != null
                    || approval.optBoolean("temporary_secret")) {
                reviews.mount(p, path + "/approvals/" + str(approval, "id"), approval, false);
                continue;
            }
            c.button(
                    p,
                    "승인 대기 · " + str(approval, "title"),
                    () -> new Cards(c).approval(approval, path));
        }
    }

    void job(LinearLayout p, JSONObject job) {
        String url = c.path() + "/tool-jobs/" + str(job, "job_id");
        boolean done = finished(job),
                cancel = job.optBoolean("cancel") || job.optInt("cancel") != 0;
        String state =
                switch (str(job, "status")) {
                    case "queued" -> "실행 자리 대기";
                    case "preparing", "ready" -> "실행 준비 중";
                    case "completed" -> "완료";
                    case "failed" -> "실패";
                    case "cancelled" -> "취소됨";
                    case "interrupted" -> "중단됨";
                    case "timeout", "timed_out" -> "시간 초과";
                    default -> done ? "종료" : "실행 중";
                };
        String report = WorkProgress.report(child(job, "progress"), true);
        if (!done)
            state =
                    cancel
                            ? "취소 요청 중"
                            : job.optJSONObject("question") != null
                                    ? "입력 대기 중"
                                    : report.isEmpty() ? str(job, "waiting", state) : report;
        Runnable stop =
                () ->
                        a.run(
                                () -> a.api.post(url + "/cancel", null),
                                r -> {
                                    a.notice("취소를 요청했습니다.");
                                    c.refreshJobs();
                                });
        String caption = str(job, "name") + " · " + state;
        if (p.getId() == R.id.workJobs) {
            View row = a.getLayoutInflater().inflate(R.layout.item_work_job, p, false);
            a.theme.paint(row);
            TextView info = row.findViewById(R.id.workJobLabel);
            info.setText(caption);
            info.setTextSize(a.theme.cardFont * .9f);
            Button button = row.findViewById(R.id.cancelJob);
            button.setVisibility(done || cancel ? View.GONE : View.VISIBLE);
            button.setContentDescription(str(job, "name") + " 실행 취소");
            button.setOnClickListener(v -> stop.run());
            p.addView(row);
            return;
        }
        label(p, caption).setTextColor(a.theme.muted);
        if (job.optJSONObject("question") != null)
            c.button(p, "추가 정보 입력", () -> new Cards(c).question(url, child(job, "question")));
        if (job.has("result") && !job.isNull("result"))
            c.button(
                    p,
                    "결과 보기",
                    () -> new Page(a, "실행 결과").text(str(job, "result")).setTextIsSelectable(true));
        if (!done && !cancel) c.button(p, a.getString(R.string.work_cancel), stop);
        downloads(p, rows(job, "files"), "files:" + str(job, "job_id"));
    }

    void downloads(LinearLayout parent, List<JSONObject> files, String key) {
        if (files.isEmpty()) return;
        boolean open = expanded.contains(key);
        Button toggle = c.button(parent, "첨부 파일", () -> {});
        LinearLayout list =
                (LinearLayout)
                        a.getLayoutInflater().inflate(R.layout.item_downloads, parent, false);
        parent.addView(list);
        list.setVisibility(open ? View.VISIBLE : View.GONE);
        toggle.setSelected(open);
        androidx.core.view.ViewCompat.setStateDescription(toggle, open ? "펼침" : "접힘");
        toggle.setOnClickListener(
                v -> {
                    boolean visible = list.getVisibility() != View.VISIBLE;
                    if (visible) expanded.add(key);
                    else expanded.remove(key);
                    list.setVisibility(visible ? View.VISIBLE : View.GONE);
                    toggle.setSelected(visible);
                    androidx.core.view.ViewCompat.setStateDescription(
                            toggle, visible ? "펼침" : "접힘");
                });
        Map<String, Integer> totals = new HashMap<>(), seen = new HashMap<>();
        for (JSONObject f : files) totals.merge(str(f, "name"), 1, Integer::sum);
        for (JSONObject f : files) {
            String name = str(f, "name");
            String label =
                    name
                            + (totals.get(name) > 1
                                    ? " (" + seen.merge(name, 1, Integer::sum) + "번째 파일)"
                                    : "");
            String purpose =
                    switch (str(f, "purpose")) {
                        case "temporary" -> "임시";
                        case "cache" -> "캐시";
                        case "delivery" -> "전달용";
                        case "reusable" -> "재사용";
                        case "permanent" -> "장기 보관용";
                        case "unknown" -> "미분류";
                        default -> "";
                    };
            Button b =
                    c.button(
                            list,
                            label + (purpose.isEmpty() ? "" : " · " + purpose),
                            () -> a.media.save(f));
            b.setContentDescription(label + " 다운로드");
            if (!purpose.isEmpty()) b.setTooltipText("도구가 제안한 용도입니다. 저장 위치나 보관 기간은 바뀌지 않습니다.");
        }
    }
}
