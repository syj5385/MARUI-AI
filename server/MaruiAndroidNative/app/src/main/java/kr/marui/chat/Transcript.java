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
    final DeviceTimeline device=new DeviceTimeline(this);
    int scheduleVersion;

    int lastConversationIndex() {
        int i=items.size()-1;
        while(i>=0 && items.get(i) instanceof DeviceTimeline.Result)i--;
        return i;
    }
    private final Map<String, List<JSONObject>> jobs = new HashMap<>();
    private final Set<String> expanded = new HashSet<>();
    private ClarificationForm clarification;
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
        clarification = null;
        items.clear();
        device.clear();
        scheduleVersion++;
        reviews.clear();
        expanded.clear();
        jobs.clear();
        notifyDataSetChanged();
    }

    void upsert(JSONObject item, boolean notify) {
        String id = str(item, "turn_id");
        if (item.has("superseded_by_turn_id") && !item.isNull("superseded_by_turn_id")) return;
        int index = id.isEmpty() ? -1 : find(id);
        if (index < 0 && c.topics.enabled()) {
            // A retry replaces only its explicit predecessor, never equal text.
            for (JSONObject old : rows(item,"intent_attempts")) {
                int prior = find(str(old,"turn_id"));
                if (prior >= 0 && IntentTimeline.failed(items.get(prior))) {
                    index = prior;
                    break;
                }
            }
        }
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
            int last = lastConversationIndex();
            items.add(item);
            if (last >= 0 && child(items.get(last), "message").has("clarification")) {
                clarification = null;
                refreshRow(last);
            }
            notifyItemInserted(items.size() - 1);
        } else {
            JSONObject old = items.get(index);
            try {
                if (id.equals(str(old, "turn_id")) && child(old, "intent_chip").optBoolean("edited")
                        && !child(item, "intent_chip").optBoolean("edited"))
                    item.put("intent_chip", old.get("intent_chip"));
                for (String field : new String[] {"input", "created_at", "intent_chip", "intent_parent", "intent_attempts"})
                    if (!item.has(field) && old.has(field)) item.put(field, old.get(field));
            } catch (JSONException ignored) {
            }
            items.set(index, item);
            if (notify) notifyItemChanged(index);
        }
        if (notify && c.topics.enabled() && item.has("intent_parent")) {
            int parent = find(str(item, "intent_parent"));
            if (parent >= 0 && timeline(items.get(parent))) {
                a.account.edit().remove("intent:"+str(item,"intent_parent")+":fold").apply();
                notifyItemChanged(parent);
                if (joined(item) && index < 0) {
                    c.history.keepPosition(parent,0);
                    c.list.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
                        public boolean onPreDraw() {
                            c.list.getViewTreeObserver().removeOnPreDrawListener(this);
                            View row = c.history.findViewByPosition(parent);
                            if (row != null) {
                                View replies = row.findViewById(R.id.intentChildren);
                                View header = row.findViewById(R.id.intentHeader);
                                View nested = childRow(row, id);
                                if (nested != null)
                                    c.list.scrollBy(0, Math.max(0, row.getTop()+replies.getTop()
                                            +nested.getTop()-header.getHeight()-c.list.getPaddingTop()));
                            }
                            return true;
                        }
                    });
                }
            }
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
                        && job.optJSONObject("question") == null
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
                refreshRow(i);
        }
        jobs.clear();
        jobs.putAll(next);
        c.controls();
    }

    boolean lastVisible(int index) {
        if (index < 0 || index >= items.size()) return false;
        for (int i = index + 1; i < items.size(); i++) {
            JSONObject next = items.get(i);
            if (!joined(next) && !(timeline(next) && IntentTimeline.hidden(c, next))
                    && !("queued".equals(str(next, "status")) && c.active() != next)) return false;
        }
        return true;
    }

    int owner(int index) {
        JSONObject t = items.get(index);
        return joined(t) ? find(str(t, "intent_parent")) : index;
    }

    void refreshRow(int index) {
        notifyItemChanged(owner(index));
    }

    static View childRow(View row, String id) {
        LinearLayout children = row.findViewById(R.id.intentChildren);
        if (children == null) return null;
        for (int i = 0; i < children.getChildCount(); i++) {
            View nested = children.getChildAt(i);
            if (id.equals(nested.getTag(R.id.intentChildren))) return nested;
        }
        return null;
    }

    // Keep streaming updates away from interactive cards, approval inputs and media.
    void updateWork(int index) {
        notifyItemChanged(owner(index), str(items.get(index), "turn_id"));
    }

    @Override
    public void onBindViewHolder(Cell h, int pos, List<Object> payloads) {
        if (!payloads.isEmpty()) {
            for (Object payload : new HashSet<>(payloads)) {
                String id = payload.toString();
                int index = find(id);
                View row = index == pos ? h.itemView : childRow(h.itemView, id);
                if (index < 0 || row == null || !RunWatcher.pending(items.get(index))) {
                    onBindViewHolder(h, pos);
                    return;
                }
                work(row, items.get(index));
            }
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

    private void history(View root, JSONObject t) {
        Button toggle = root.findViewById(R.id.historyToggle);
        TextView list = root.findViewById(R.id.historyItems);
        JSONObject history = child(t, "work_history");
        int count = arr(history, "items").length();
        toggle.setVisibility(count == 0 ? View.GONE : View.VISIBLE);
        if (count == 0) {
            toggle.setOnClickListener(null);
            list.setText("");
            list.setVisibility(View.GONE);
            return;
        }
        String key = "history:" + str(t, "turn_id");
        boolean open = expanded.contains(key);
        String title = a.getString(R.string.work_history_title, count);
        toggle.setText(a.getString(R.string.work_history_toggle, title, open ? "⌄" : "›"));
        toggle.setContentDescription(title);
        toggle.setTextColor(a.theme.primary);
        toggle.setBackground(null);
        toggle.setPadding(0, a.theme.dp(4), a.theme.dp(6), a.theme.dp(4));
        toggle.setMinHeight(a.theme.dp(32));
        toggle.setMinimumHeight(a.theme.dp(32));
        toggle.setTextSize(a.theme.cardFont * .88f);
        toggle.setOnFocusChangeListener((v, focused) -> {
            int underline = android.graphics.Paint.UNDERLINE_TEXT_FLAG;
            int flags = toggle.getPaintFlags();
            toggle.setPaintFlags(focused ? flags | underline : flags & ~underline);
        });
        toggle.setCompoundDrawableTintList(
                android.content.res.ColorStateList.valueOf(a.theme.primary));
        androidx.core.view.ViewCompat.setStateDescription(toggle, open ? "펼침" : "접힘");
        toggle.setOnClickListener(v -> {
            if (open) expanded.remove(key);
            else expanded.add(key);
            history(root, t);
        });
        list.setVisibility(open ? View.VISIBLE : View.GONE);
        if (!open) return;
        StringBuilder lines = new StringBuilder();
        int number = 0;
        for (JSONObject entry : rows(history, "items")) {
            if (number > 0) lines.append("\n");
            lines.append(++number).append(".  ").append(str(entry, "label"));
            String state = str(entry, "status");
            if (!state.isEmpty()) lines.append(" · ").append(state);
        }
        list.setTextSize(a.theme.cardFont * .86f);
        list.setTextColor(a.theme.textMuted);
        list.setBackground(null);
        list.setPadding(a.theme.dp(4), a.theme.dp(2), a.theme.dp(4), a.theme.dp(10));
        if (!lines.toString().contentEquals(list.getText())) list.setText(lines);
    }

    private void work(View root, JSONObject t) {
        history(root, t);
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
    public void onViewRecycled(Cell holder) {
        LinearLayout pending = holder.itemView.findViewById(R.id.pendingApprovals);
        if (pending != null) {
            pending.removeAllViews();
            pending.setTag(null);
        }
        super.onViewRecycled(holder);
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    @Override
    public int getItemViewType(int position) {
        return items.get(position).has("setup") ? 1 : 0;
    }

    @Override
    public Cell onCreateViewHolder(ViewGroup p, int type) {
        if (type == 1) {
            LinearLayout card = new LinearLayout(a);
            card.setLayoutParams(new RecyclerView.LayoutParams(-1, -2));
            return new Cell(card);
        }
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
        bindRow(h, pos, false);
    }

    private void bindRow(Cell h, int pos, boolean nested) {
        JSONObject t = items.get(pos), m = child(t, "message"), in = child(t, "input");
        View root = h.itemView;
        if (t.has("setup")) {
            FirstSetup.bind(c, (LinearLayout) root, child(t, "setup"));
            return;
        }
        MessageLayout messageRow = (MessageLayout) root;
        boolean keepEditor = !nested && timeline(t) && str(t,"turn_id").equals(messageRow.topicId)
                && "completed".equals(str(t,"status")) && !RunWatcher.pending(t)
                && str(t,"intent_parent").isEmpty() && root.findViewById(R.id.topicPrompt).hasFocus();
        LinearLayout replies=root.findViewById(R.id.intentChildren);
        View selectedReply=null;
        for (int i=replies.getChildCount()-1;i>=0;i--) {
            View child=replies.getChildAt(i);
            if (a.selection!=null && !nested && timeline(t) && !joined(t) && !IntentTimeline.hidden(c,t)
                    && child.findViewById(R.id.answerBlocks)==a.selection) selectedReply=child;
            else replies.removeViewAt(i);
        }
        IntentTimeline.reset(messageRow, keepEditor);
        ViewGroup.MarginLayoutParams margins = (ViewGroup.MarginLayoutParams) root.getLayoutParams();
        margins.bottomMargin = a.theme.dp(6);
        if (!nested && (joined(t) || timeline(t) && IntentTimeline.hidden(c,t))) {
            margins.bottomMargin = 0;
            root.getLayoutParams().height = 0;
            root.setVisibility(View.GONE);
            return;
        }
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
        boolean isPeer = !str(t, "sender_owner_id").isEmpty() && !t.optBoolean("is_self", true);
        boolean humanOnly = t.optBoolean("human_only");
        user.setVisibility(
                question.isEmpty() && arr(in, "attachments").length() == 0
                        ? View.GONE
                        : View.VISIBLE);
        LinearLayout.LayoutParams ulp = (LinearLayout.LayoutParams) user.getLayoutParams();
        ulp.gravity = isPeer ? Gravity.START : Gravity.END;
        user.setLayoutParams(ulp);
        if (isPeer) {
            android.graphics.drawable.GradientDrawable peerBg = new android.graphics.drawable.GradientDrawable();
            float r = theme.dp(16), small = theme.dp(4);
            peerBg.setCornerRadii(new float[]{r, r, r, r, r, r, small, small});
            peerBg.setColor(theme.bgSurface);
            peerBg.setStroke(1, theme.border);
            user.setBackground(peerBg);
            ((TextView) root.findViewById(R.id.author)).setText(str(t, "sender_name", "친구"));
        } else {
            user.setBackground(theme.bubbleShape(theme.bgSubtle, true));
            ((TextView) root.findViewById(R.id.author)).setText("나");
        }
        ((TextView) root.findViewById(R.id.time)).setText(time(str(t, "created_at")));
        TextView sent = root.findViewById(R.id.requestText);
        sent.setLineSpacing(0, theme.requestSpacing / 100f);
        LinearLayout userFilesBox = root.findViewById(R.id.userFiles);
        userFilesBox.removeAllViews();
        if (nested) IntentTimeline.styleFollowUp(user, theme);
        for (JSONObject file : rows(in, "attachments")) {
            String name = str(file, "name", "첨부 파일");
            String url = str(file, "url");
            TextView link = new TextView(a);
            link.setText(name);
            link.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, sent.getTextSize() * 2);
            link.setTextColor(theme.textMain);
            link.setTypeface(theme.face, Typeface.NORMAL);
            link.setPaintFlags(link.getPaintFlags() | android.graphics.Paint.UNDERLINE_TEXT_FLAG);
            if (!url.isEmpty() && !nested && timeline(t))
                link.setOnClickListener(v -> RequestViewer.open(a, name, url, str(file, "kind")));
            else if (!url.isEmpty()) link.setOnClickListener(v -> Page.confirm(a,
                    "\"" + name + "\" 파일을 저장할까요?", "저장", () -> a.media.download(url, name, false)));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            lp.topMargin = theme.dp(6);
            userFilesBox.addView(link, lp);
        }
        userFilesBox.setVisibility(userFilesBox.getChildCount() > 0 ? View.VISIBLE : View.GONE);
        // Resetting selectable text also resets its selection during a Plan refresh.
        sent.setVisibility(question.isEmpty() ? View.GONE : View.VISIBLE);
        if (!tid.equals(sent.getTag(R.id.requestText)) || !question.contentEquals(sent.getText())) {
            sent.setText(question);
            sent.setTag(R.id.requestText, tid);
        }
        click(root, R.id.copy, () -> a.copy(question));
        View brand = root.findViewById(R.id.assistantBrand);
        if (humanOnly) {
            brand.setVisibility(View.GONE);
            root.findViewById(R.id.sender).setVisibility(View.GONE);
            View wp = root.findViewById(R.id.workProgress);
            if (wp != null) wp.setVisibility(View.GONE);
            root.findViewById(R.id.historyToggle).setVisibility(View.GONE);
            root.findViewById(R.id.historyItems).setVisibility(View.GONE);
            root.findViewById(R.id.pendingApprovals).setVisibility(View.GONE);
            root.findViewById(R.id.workText).setVisibility(View.GONE);
            box.setVisibility(View.GONE);
            extra.setVisibility(View.GONE);
            root.findViewById(R.id.footer).setVisibility(View.GONE);
            actions.setVisibility(View.GONE);
            return;
        }
        TextView senderView = root.findViewById(R.id.sender);
        root.findViewById(R.id.pendingApprovals).setVisibility(View.VISIBLE);
        box.setVisibility(View.VISIBLE);
        extra.setVisibility(View.VISIBLE);
        root.findViewById(R.id.footer).setVisibility(View.VISIBLE);
        actions.setVisibility(View.VISIBLE);
        String source = "";
        if (t instanceof DeviceTimeline.Result run)
            source = (run.failed ? "스마트폰 예약 실패 · " : "스마트폰 예약 실행 · ") + run.title;
        else if (t.has("schedule_result")) source = "예약 실행";
        else if (t.has("job")) source = "도구 실행";
        else if (t.has("context_event")) source = str(t, "context_event");
        boolean reply = source.isEmpty() || (t.has("context_event") && (m.length() > 0 || RunWatcher.pending(t)));
        brand.setVisibility(reply && !IntentTimeline.failed(t) ? View.VISIBLE : View.GONE);
        senderView.setText(source);
        senderView.setVisibility(source.isEmpty() ? View.GONE : View.VISIBLE);
        LinearLayout cards = root.findViewById(R.id.scheduleCards);
        cards.removeAllViews();
        for (JSONObject item : ScheduleCards.items(t)) ScheduleCards.add(c, cards, item);
        JSONObject deviceJob=device.card(tid);
        if(deviceJob!=null)ScheduleCards.device(c,cards,deviceJob,null,c.sid(),device::refresh);
        boolean hasCards = cards.getChildCount() > 0;
        // AI assistant text sits directly on bgBase across full width; cards are reserved for interactive visualizations & secrets.
        box.setBackground(null);
        box.setPadding(0, theme.dp(2), 0, theme.dp(2));
        ((MessageLayout) root).setCardPercent(theme.percent);
        work(root, t);
        LinearLayout pending = root.findViewById(R.id.pendingApprovals);
        List<JSONObject> groups = Approvals.groups(t);
        // Polling the same Plan must leave inputs and keyboard focus intact.
        StringBuilder approvalKey = new StringBuilder(tid);
        for (JSONObject group : groups)
            approvalKey.append(group.opt("approval_turn")).append(group.opt("approvals"));
        String signature = approvalKey.toString();
        if (!signature.equals(pending.getTag())) {
            pending.removeAllViews();
            // Keep the time decision at the reading edge, even after a very long response.
            ViewGroup article = (ViewGroup) root;
            article.removeView(pending);
            int position = Approvals.extending(t) ? article.getChildCount()
                    : article.indexOfChild(root.findViewById(R.id.workText));
            article.addView(pending, position);
            for (JSONObject group : groups) approvals(pending, group, c.turn(t));
            pending.setTag(signature);
        }
        String copy = finalText(t);
        JSONObject q = m.optJSONObject("clarification");
        boolean asking = q != null && !tid.isEmpty() && pos == lastConversationIndex()
                && state.equals("completed");
        LinearLayout host = root.findViewById(R.id.clarification);
        host.setVisibility(asking ? View.VISIBLE : View.GONE);
        if (asking) {
            if (clarification == null || !clarification.matches(tid, q))
                clarification = new ClarificationForm(c, tid, q);
            clarification.mount(host);
        } else host.removeAllViews();
        // The server also includes a plain-text copy of the choices for older clients.
        AnswerSelection answers = root.findViewById(R.id.answerBlocks);
        answers.bind(a, c.list, tid, asking ? str(q, "question") : copy, theme.cardFont);
        applyAnswerSpacing(answers, theme.dp(1), 1.17f * theme.answerSpacing / 100f);
        if (!str(t, "error").isEmpty() && !(timeline(t) && state.equals("cancelled")))
            label(extra, str(child(theme.labels, "errors"), str(t, "error"), str(t, "error")))
                    .setTextColor(theme.red);
        if (!str(t, "backend_message").isEmpty()) label(extra, str(t, "backend_message"));
        if(t instanceof DeviceTimeline.Result) {
            TextView detail=label(extra,"실행 결과 상세 보기");
            detail.setTextColor(theme.approvalAction);
            detail.setOnClickListener(v->new ResultCenter(c).detail(tid,device::refresh));
        }
        if (a.account!=null && a.account.getBoolean("mobile:"+tid,false)
                && c.current.isNull("shared")) {
            TextView records=label(extra,"이 기기에서 기록 보기");
            records.setTextColor(theme.approvalAction);
            records.setOnClickListener(v->new MobileChat(c).openRecords(tid));
        }
        if (t.has("job")) job(extra, child(t, "job"));
        if (jobs.containsKey(tid))
            for (JSONObject job : jobs.get(tid)) {
                if (t.has("_workJobs") && !job.optBoolean("background") && !finished(job)) {
                    boolean asked = false;
                    for (JSONObject live : rows(t, "_workJobs"))
                        if (str(live, "job_id").equals(str(job, "job_id"))
                                && live.optBoolean("question_pending")) asked = true;
                    if (!asked && job.optJSONObject("question") == null) continue;
                }
                job(extra, job);
            }
        JSONObject plan = child(t, "plan");
        if (plan.length() > 0) plan(extra, t, plan);

        reviews.notices(extra, t);
        if (running(t)) previews.activeTurn(extra, c.turn(t));
        if (timeline(t) && arr(t,"intent_attempts").length()>0) {
            StringBuilder records = new StringBuilder();
            for (JSONObject prior : rows(t,"intent_attempts"))
                records.append(IntentTimeline.reason(prior)).append(" · ")
                        .append(new java.util.Date(1000L*prior.optLong("created_at"))).append("\n");
            TextView log = label(extra,records.toString().trim());
            log.setVisibility(View.GONE);
            c.button(extra,"재시도 내역 "+arr(t,"intent_attempts").length()+"건", () ->
                    log.setVisibility(log.getVisibility()==View.GONE ? View.VISIBLE : View.GONE));
        }
        if (timeline(t) && IntentTimeline.failed(t)) {
            if (nested) IntentTimeline.failure(c,actions,t,true);
        } else if (state.matches("failed|cancelled|timed_out|unknown") && !question.isEmpty()) {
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
        for (JSONObject f : files) {
            String type = str(f, "preview");
            if (type.equals("image")) a.media.thumbnail(media, f);
            previews.mount(media, f);
            if (type.equals("interactive")
                    && !str(f, "name").equals("secure-input.marui.json")
                    && !f.optBoolean("inline")
                    && !f.optBoolean("tool_stream")) {
                c.button(
                        extra,
                        "실행 및 실시간 보기",
                        () -> new Cards(c).controls(f));
            }
            if (f.optBoolean("preview_unavailable"))
                label(extra, "미리보기 전용입니다. 실행 형식이나 러너 연결을 확인하세요.");
        }
        box.setVisibility(!asking && !hasCards && copy.isEmpty() && media.getChildCount() == 0 ? View.GONE : View.VISIBLE);
        downloads(actions, files, tid);
        View footer = root.findViewById(R.id.footer);
        footer.setVisibility(copy.isEmpty() ? View.GONE : View.VISIBLE);
        ((TextView) root.findViewById(R.id.answerTime)).setText(time(str(t, "completed_at")));
        click(root, R.id.copyAnswer, () -> a.copy(copy));
        if (!nested && timeline(t)) {
            LinearLayout children = root.findViewById(R.id.intentChildren);
            int slot=0;
            for (int i = pos + 1; i < items.size(); i++) {
                JSONObject follow = items.get(i);
                if (!tid.equals(str(follow, "intent_parent")) || !joined(follow) || IntentTimeline.hidden(c,follow)) continue;
                if (selectedReply!=null && str(follow,"turn_id").equals(selectedReply.getTag(R.id.intentChildren))) {
                    bindRow(new Cell(selectedReply),i,true);
                    selectedReply=null;
                    slot++;
                    continue;
                }
                Cell cell = onCreateViewHolder(children, 0);
                cell.itemView.setTag(R.id.intentChildren, str(follow, "turn_id"));
                bindRow(cell, i, true);
                // Only the root owns a composer. Avoid duplicate IDs when binding the root.
                ((MessageLayout) cell.itemView).removeView(cell.itemView.findViewById(R.id.intentAsk));
                children.addView(cell.itemView,slot++);
            }
            if (selectedReply!=null) children.removeView(selectedReply);
            IntentTimeline.bind(c, (MessageLayout) root, t, question);
        }
    }

    private static void applyAnswerSpacing(android.view.ViewGroup group, int extra, float multiplier) {
        for (int i = 0; i < group.getChildCount(); i++) {
            View v = group.getChildAt(i);
            if (v instanceof TextView text) text.setLineSpacing(extra, multiplier);
            else if (v instanceof android.view.ViewGroup child) applyAnswerSpacing(child, extra, multiplier);
        }
    }

    private boolean timeline(JSONObject t) {
        return c.topics.enabled()
                && !str(t, "turn_id").isEmpty() && !str(child(t, "input"), "content").isEmpty()
                && !t.has("external_request_id") && !t.optBoolean("human_only")
                && str(t, "status").matches("queued|running|completed|failed|cancelled|timed_out|unknown");
    }

    private boolean joined(JSONObject t) {
        if (!c.topics.enabled() || str(t, "intent_parent").isEmpty()) return false;
        // Server-created secure continuations have no visible user input.
        if (!timeline(t) && !t.isNull("input")) return false;
        int parent = find(str(t, "intent_parent"));
        return parent >= 0 && timeline(items.get(parent));
    }

    void updateClarification() {
        if (clarification != null) clarification.refresh();
    }

    void plan(LinearLayout p, JSONObject turn, JSONObject plan) {
        String phase = str(plan, "phase");
        if (phase.equals("executing") && Approvals.count(turn) > 0) return;
        if (phase.equals("approval")) {
            LinearLayout outline = new LinearLayout(a);
            outline.setOrientation(LinearLayout.VERTICAL);
            outline.setTag("chat-outline");
            int pad = a.theme.dp(12);
            outline.setPadding(pad, pad, pad, pad);
            a.theme.paint(outline);
            p.addView(outline, -1, -2);
            p = outline;
        }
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
            reviews.mount(p, path + "/approvals/" + str(approval, "id"), approval, false);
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
            if (c.topics.enabled()) {
                row.setMinimumHeight(a.theme.dp(28));
                info.setPadding(0,0,0,0);
                button.setMinHeight(a.theme.dp(28));
                button.setMinimumHeight(a.theme.dp(28));
                button.setPadding(a.theme.dp(6),0,a.theme.dp(6),0);
            }
            button.setVisibility(done || cancel ? View.GONE : View.VISIBLE);
            button.setContentDescription(str(job, "name") + " 실행 취소");
            button.setOnClickListener(v -> stop.run());
            p.addView(row);
            return;
        }
        label(p, caption).setTextColor(a.theme.muted);
        JSONObject consent = child(job, "question");
        if ("memory_consent".equals(str(consent, "kind"))) {
            label(p, str(consent, "question"));
            LinearLayout controls = new LinearLayout(a);
            controls.setOrientation(LinearLayout.VERTICAL);
            p.addView(controls);
            JSONArray choices = arr(consent, "choices");
            Gateway gateway = a.api;
            String sid = c.sid();
            for (int i = 0; i < choices.length(); ++i) {
                String choice = choices.optString(i);
                c.button(controls, choice, () -> {
                    if (gateway != a.api || !sid.equals(c.sid())) return;
                    for (int k = 0; k < controls.getChildCount(); ++k) controls.getChildAt(k).setEnabled(false);
                    a.run(() -> gateway.post(url + "/answer", obj("id", str(consent,"id"), "choice",choice)),
                            r -> c.refreshJobs(), e -> {
                                for (int k = 0; k < controls.getChildCount(); ++k) controls.getChildAt(k).setEnabled(true);
                                a.notice(a.error(e));
                                c.refreshJobs();
                            });
                });
            }
            return;
        }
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

    private void compactFileButton(Button button, int height) {
        button.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        button.setPadding(0, 0, 0, 0);
        button.setMinimumHeight(a.theme.dp(height));
        button.setMinHeight(a.theme.dp(height));
    }

    void downloads(LinearLayout parent, List<JSONObject> files, String key) {
        if (files.isEmpty()) return;
        boolean open = expanded.contains(key);
        Button toggle = c.button(parent, "첨부 파일", () -> {});
        compactFileButton(toggle, 32);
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
            Button b = c.button(list, label, () -> a.media.save(f));
            compactFileButton(b, 30);
            b.setSingleLine(false);
            b.setCompoundDrawablePadding(a.theme.dp(5));
            b.setCompoundDrawablesRelativeWithIntrinsicBounds(R.drawable.ic_paperclip, 0, 0, 0);
            b.setCompoundDrawableTintList(b.getTextColors());
            b.setContentDescription(label + " 다운로드");
            if (!purpose.isEmpty()) b.setTooltipText("도구가 제안한 용도 · " + purpose);
        }
    }
}
