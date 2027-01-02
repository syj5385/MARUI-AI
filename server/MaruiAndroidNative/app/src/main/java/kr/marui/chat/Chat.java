package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.MainActivity.click;

import android.graphics.*;
import android.text.*;
import android.view.*;
import android.widget.*;

import androidx.recyclerview.widget.*;

import org.json.*;

import java.util.*;

final class Chat {
    static final class Draft {
        String text = "", reason = "", idempotency, createKey, signature;
        int widgetId;
        final Map<String,String> replies = new HashMap<>();
        final Map<String,ArrayList<JSONObject>> replyFiles = new HashMap<>();
        ArrayList<JSONObject> filesFor(String topic) {
            return topic.isEmpty() ? files : replyFiles.computeIfAbsent(topic, unused -> new ArrayList<>());
        }
        boolean firstRequest, selectedModel;
        JSONObject model;
        boolean plan;
        boolean silent;
        final ArrayList<JSONObject> files = new ArrayList<>();
    }

    final MainActivity a;
    final ChatPane view;
    final EditText prompt;
    final ChatCommands commands;
    final AttachmentMenu attachments;
    final RecyclerView list;
    final HistoryLayout history;
    final ThreadComposer topics;
    final Transcript transcript;
    final ImageButton send;
    JSONObject current = obj();
    Draft draft = new Draft();
    private final Map<String, RunWatcher> watchers = new HashMap<>();
    private final Set<String> hidden = new HashSet<>();
    private volatile int generation;
    private boolean sending, loading, polling;
    boolean collapsed;
    private double cursor;
    private int tick;
    private String slot;

    Chat(MainActivity a, View view) {
        this.a = a;
        this.view = (ChatPane) view;
        slot = "new." + uid();
        list = view.findViewById(R.id.history);
        send = view.findViewById(R.id.send);
        prompt = view.findViewById(R.id.prompt);
        commands = new ChatCommands(this);
        history = new HistoryLayout(a);
        list.setLayoutManager(history);
        list.setItemAnimator(null);
        list.addItemDecoration(new IntentTimeline.Rails());
        click(view, R.id.approvalJump, this::jumpToApproval);
        transcript = new Transcript(this);
        list.setAdapter(transcript);
        topics = new ThreadComposer(this);
        list.addOnItemTouchListener(new RecyclerView.SimpleOnItemTouchListener() {
            private float start;
            @Override public boolean onInterceptTouchEvent(RecyclerView rv, MotionEvent event) {
                if (event.getActionMasked()==MotionEvent.ACTION_DOWN) start=event.getY();
                if (event.getActionMasked()==MotionEvent.ACTION_MOVE && event.getY()-start>a.theme.dp(22)
                        && !rv.canScrollVertically(-1)) {
                    start=Float.MAX_VALUE;
                    loadEarlier();
                }
                return false;
            }
        });
        list.addOnScrollListener(
                new RecyclerView.OnScrollListener() {
                    private boolean dragging;

                    @Override
                    public void onScrollStateChanged(RecyclerView rv, int state) {
                        // A fling continues a drag. Focus and accessibility can also start
                        // SETTLING directly, without the reader moving the conversation.
                        if (state == RecyclerView.SCROLL_STATE_DRAGGING) dragging = true;
                        else if (state == RecyclerView.SCROLL_STATE_IDLE) dragging = false;
                    }

                    @Override
                    public void onScrolled(RecyclerView rv, int dx, int dy) {
                        if (dragging || Chat.this.view.wheelScrolling) Chat.this.view.followScroll(dy);
                        else if (!rv.canScrollVertically(-1)) Chat.this.view.showBar();
                        IntentTimeline.pin(rv);
                        if (dy<0 && history.findFirstVisibleItemPosition()<=1) loadEarlier();
                        if (dragging && !topics.enabled()) {
                            if (dy < 0) collapse(true);
                            else if (dy > 0 && history.atEnd()) collapse(false);
                        }
                    }
                });
        click(
                view,
                R.id.menu,
                () -> {
                    if (a.drawer != null && a.drawer.menu.c == this && a.drawer.menu.calendar == null) a.drawer.close(true);
                    else new Sessions(this).show();
                });
        View brandView = view.findViewById(R.id.brand);
        brandView.setOnClickListener(null);
        brandView.setClickable(false);
        // Topbar stays uncluttered: long-press the cat mascot (or open Settings) for Improvements.
        view.findViewById(R.id.speech).setVisibility(View.GONE);
        view.findViewById(R.id.brand)
                .setOnLongClickListener(
                        v -> {
                            if (a.drawer != null) a.drawer.close(true);
                            a.keyboard(false);
                            new Improvements(a).refresh();
                            return true;
                        });
        click(view, R.id.resultInbox, () -> {
            if (a.drawer != null) a.drawer.close(true);
            new ResultCenter(this).list();
        });
        click(view, R.id.calendar, () -> {
            if (a.drawer != null && a.drawer.menu.c == this && a.drawer.menu.calendar != null)
                a.drawer.close(true);
            else new Sessions(this).showCalendar();
        });
        click(view, R.id.closePane, () -> a.closePane(this));
        click(
                view,
                R.id.homeMascot,
                () -> a.notice("골골골... 🐾 오늘도 같이 정리해 볼까요?"));
        renderSuggestions();
        attachments = new AttachmentMenu(this);
        click(view, R.id.model, () -> new Settings(this).modelPicker());
        click(
                view,
                R.id.plan,
                () -> {
                    draft.plan = !draft.plan;
                    if (!sid().isEmpty())
                        a.account.edit().putBoolean("plan-mode:" + sid(), draft.plan).apply();
                    controls();
                });
        click(
                view,
                R.id.silent,
                () -> {
                    draft.silent = !draft.silent;
                    if (!sid().isEmpty())
                        a.account.edit().putBoolean("silent-mode:" + sid(), draft.silent).apply();
                    controls();
                });
        click(
                view,
                R.id.box,
                () -> {
                    if (collapsed) expand();
                });
        send.setOnClickListener(
                v -> {
                    JSONObject active = active();
                    if (stopMode(active)) command(active, "cancel");
                    else if (collapsed) expand();
                    else submit(false, null, null);
                });
        prompt.addTextChangedListener(
                new TextWatcher() {
                    public void beforeTextChanged(
                            CharSequence s, int start, int count, int after) {}

                    public void onTextChanged(CharSequence s, int start, int before, int count) {}

                    public void afterTextChanged(Editable s) {
                        draft.text = s.toString();
                        attachments.dismiss();
                        controls();
                        commands.suggest();
                    }
                });
        prompt.setOnEditorActionListener(
                (v, id, e) -> {
                    if (e != null
                            && (e.isShiftPressed()
                                    || e.isAltPressed()
                                    || e.isCtrlPressed()
                                    || e.isMetaPressed()
                                    || android.view.inputmethod.BaseInputConnection
                                                    .getComposingSpanStart(prompt.getText())
                                            >= 0)) return false;
                    if (e == null ? id == 4 : ThreadComposer.hardwareEnter(e,prompt)) {
                        if (e == null
                                || e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0)
                            submit(!topics.enabled() || e != null && (e.getFlags() & KeyEvent.FLAG_SOFT_KEYBOARD)==0, null, null);
                        return true;
                    }
                    return false;
                });
    }

    String sid() {
        return session(current);
    }


    String path() {
        return S + "/" + sid();
    }

    String turn(JSONObject t) {
        return path() + "/turns/" + str(t, "turn_id");
    }

    boolean alive(int stamp) {
        return generation == stamp && a.connected && view.getParent() != null;
    }

    private boolean keepDrawer;

    void openKeepingDrawer(String id) {
        keepDrawer = true;
        try {
            open(id);
        } finally {
            keepDrawer = false;
        }
    }

    void restyle() {
        controls();
        renderSuggestions();
        commands.restyle();
        attachments.dismiss();
        transcript.notifyDataSetChanged();
        if (a.connected) files();
    }

    void detach() {
        view.showBar();
        SessionDrawer overlay = view.findViewById(R.id.drawerOverlay);
        if (!keepDrawer && (overlay.menu != null || !a.connected || a.isFinishing()))
            overlay.close(false);
        commands.dismiss();
        attachments.dismiss();
        dismissSuggestionActions();
        topics.close(false);
        transcript.previews.clear();
        generation++;
        olderCursor="";
        readingEarlier=false;
        for (RunWatcher watcher : new ArrayList<>(watchers.values())) watcher.stop();
        polling = false;
        loading = false;
    }

    void reset() {
        replyWidget=0;
        detach();
        current = obj();
        draft = new Draft();
        prompt.setText("");
        transcript.clear();
        files();
        sending = false;
        status("");
    }

    private void status(String message) {
        TextView t = view.findViewById(R.id.status);
        t.setText(message);
        t.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    void collapse(boolean value) {
        if (topics.enabled()) {
            if (value) topics.close(true);
            else topics.open(true);
            return;
        }
        if (transcript.items.isEmpty()) value = false;
        if (value == collapsed) return;
        collapsed = value;
        if (value) {
            commands.dismiss();
            a.keyboard(false);
            prompt.clearFocus();
        }
        prompt.setVisibility(value ? View.GONE : View.VISIBLE);
        controls();
    }

    void expand() {
        collapse(false);
        prompt.requestFocus();
        prompt.setSelection(prompt.length());
        a.keyboard(true);
        if (!topics.enabled()) bottom();
    }

    private int approvalPosition() {
        for (int i = 0; i < transcript.items.size(); i++)
            if (Approvals.count(transcript.items.get(i)) > 0) return i;
        return -1;
    }

    private void jumpToApproval() {
        int index = approvalPosition();
        if (index < 0) return;
        int owner = transcript.owner(index);
        String id = str(transcript.items.get(index), "turn_id");
        history.keepPosition(owner, 0);
        list.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
            public boolean onPreDraw() {
                list.getViewTreeObserver().removeOnPreDrawListener(this);
                View row = history.findViewByPosition(owner);
                if (row != null && approvalPosition() == index) {
                    View target = index == owner ? row : Transcript.childRow(row, id);
                    if (target == null) return true;
                    View cards = target.findViewById(R.id.pendingApprovals);
                    int offset = index == owner ? 0 : row.findViewById(R.id.intentChildren).getTop() + target.getTop();
                    View header = row.findViewById(R.id.intentHeader);
                    int inset = header.getVisibility() == View.VISIBLE ? header.getHeight() : 0;
                    list.scrollBy(0, row.getTop() + offset + cards.getTop() - list.getPaddingTop() - inset);
                }
                return true;
            }
        });
    }

    void bottom() {
        history.showEnd();
    }

    JSONObject active() {
        for (JSONObject t : transcript.items) if (running(t)) return t;
        return null;
    }

    boolean stopMode(JSONObject t) {
        return t != null && draft.text.trim().isEmpty() && draft.files.isEmpty() && !sending;
    }

    int sharedSyncToken;

    void startSharedSync() {
        sharedSyncToken++;
        if (!current.has("shared") || sid().isEmpty()) return;
        int token = sharedSyncToken;
        String targetSid = sid();
        Runnable loop =
                new Runnable() {
                    @Override
                    public void run() {
                        if (token != sharedSyncToken || !targetSid.equals(sid())) return;
                        if (a.foreground && !sending && !loading && active() == null) {
                            a.run(
                                    () -> a.api.get(historyUrl(targetSid,"turns","")),
                                    data -> {
                                        if (token != sharedSyncToken || !targetSid.equals(sid())) return;
                                        List<JSONObject> latest = rows(data, "data");
                                        if (latest.isEmpty() && !transcript.items.isEmpty()) {
                                            open(targetSid);
                                            return;
                                        }
                                        boolean changed = false;
                                        for (JSONObject item : latest) {
                                            if (!a.account.getBoolean("replaced:" + str(item, "turn_id"), false)) {
                                                changed |= transcript.find(str(item,"turn_id"))<0;
                                                transcript.upsert(item, false);
                                            }
                                        }
                                        if (changed) controls();
                                    },
                                    ignored -> {});
                        }
                        a.ui.postDelayed(this, 2500);
                    }
                };
        a.ui.postDelayed(loop, 2500);
    }

    boolean closed() {
        return str(current, "status").matches("expired|closed");
    }

    void controls() {
        topics.sync();
        JSONObject active = active();
        boolean busy = active != null || sending || loading;
        Button jump = view.findViewById(R.id.approvalJump);
        int count = 0;
        for (JSONObject turn : transcript.items) count += Approvals.count(turn);
        jump.setVisibility(count == 0 ? View.GONE : View.VISIBLE);
        if (count > 0) {
            boolean extend = count == 1 && Approvals.extending(transcript.items.get(approvalPosition()));
            String text = extend ? "시간 연장 · 카드 보기" : "승인 대기 " + count + "건 · 카드 보기";
            if (!text.contentEquals(jump.getText())) jump.setText(text);
        }
        view.findViewById(R.id.brand).setContentDescription(a.getString(R.string.app_name));
        TextView headerBadge = view.findViewById(R.id.headerBadge);
        if (headerBadge != null) {
            String badgeText =
                                    !str(current, "backend").isEmpty()
                                            ? backend(str(current, "backend"))
                                            : "온라인";
            headerBadge.setText(badgeText);
        }
        int width = a.getResources().getConfiguration().screenWidthDp;
        view.findViewById(R.id.closePane)
                .setVisibility(a.secondary == null ? View.GONE : View.VISIBLE);
        boolean command = commands.matches();
        boolean commandsOnly = false;
        boolean sharedChat = current.has("shared") && !current.isNull("shared");
        boolean silentOn = sharedChat && draft.silent;
        int actions = commandsOnly ? View.GONE : View.VISIBLE;
        view.findViewById(R.id.attach).setVisibility(actions);
        view.findViewById(R.id.plan).setVisibility((commandsOnly || silentOn) ? View.GONE : View.VISIBLE);
        view.findViewById(R.id.model).setVisibility(commandsOnly ? View.INVISIBLE : View.VISIBLE);
        int lines =
                commandsOnly
                                || command
                                        && width
                                                > a.getResources().getConfiguration().screenHeightDp
                        ? 1
                        : 2;
        if (prompt.getMinLines() != lines) prompt.setMinLines(lines);
        if (commandsOnly != a.getString(R.string.command_hint).contentEquals(prompt.getHint()))
            prompt.setHint(
                    commandsOnly
                            ? a.getString(R.string.command_hint)
                            : sample("promptPlaceholders"));
        Button silentBtn = view.findViewById(R.id.silent);
        if (silentBtn != null) {
            silentBtn.setVisibility(sharedChat ? View.VISIBLE : View.GONE);
            silentBtn.setText("Silent");
            silentBtn.setContentDescription(silentOn ? "Silent 켜짐" : "Silent 꺼짐");
            silentBtn.setTextColor(silentOn ? a.theme.secondarySoftReadable : a.theme.textMuted);
            silentBtn.setTypeface(a.theme.face, silentOn ? Typeface.BOLD : Typeface.NORMAL);
            silentBtn.setBackground(
                    silentOn
                            ? a.theme.pill(a.theme.secondarySoft, a.theme.secondary)
                            : a.theme.pill(a.theme.bgSubtle, a.theme.border));
            silentBtn.setSelected(silentOn);
            silentBtn.setEnabled(!sending);
        }
        Button plan = view.findViewById(R.id.plan);
        plan.setText("✦ Plan");
        plan.setContentDescription(draft.plan ? "Plan 켜짐" : "Plan 꺼짐");
        plan.setTextColor(draft.plan ? a.theme.secondarySoftReadable : a.theme.textMuted);
        plan.setTypeface(a.theme.face, draft.plan ? Typeface.BOLD : Typeface.NORMAL);
        plan.setSelected(draft.plan);
        plan.setEnabled(!sending);
        TextView model = view.findViewById(R.id.model);
        boolean sharedEditable = child(current, "shared").optBoolean("can_change_model");
        boolean locked = (str(current, "backend").matches("codex|claude")) && !sharedEditable;
        model.setEnabled(!locked && !busy && !closed());
        String level =
                draft.reason.isEmpty()
                        ? "기본값"
                        : str(child(a.theme.labels, "effortNames"), draft.reason, draft.reason);
        String shortModel =
                str(draft.model, "name", str(draft.model, "id", "모델"))
                        .replaceFirst("(?i)^GPT[- ](\\d+(?:\\.\\d+)*)(?:[- ])(.+)$", "$1 $2");
        android.text.SpannableStringBuilder modelText =
                new android.text.SpannableStringBuilder(shortModel);
        modelText.append("\n");
        int reasonStart = modelText.length();
        modelText.append(level).append(" ▾");
        modelText.setSpan(
                new android.text.style.RelativeSizeSpan(.78f),
                reasonStart,
                modelText.length(),
                android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        modelText.setSpan(
                new android.text.style.ForegroundColorSpan(a.theme.textMuted),
                reasonStart,
                modelText.length(),
                android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        model.setText(modelText);
        model.setContentDescription("모델 및 추론 수준 · " + shortModel + " · " + level);
        model.setTextColor(a.theme.textMain);
        TextView note = view.findViewById(R.id.note);
        note.setText(
                locked && !sharedChat
                        ? backend(str(current, "backend"))
                                + " 모델과 추론 수준은 새 대화에서 선택할 수 있습니다."
                        : "");
        note.setVisibility(
                !topics.enabled() && !commandsOnly && lines > 1 && note.length() > 0 ? View.VISIBLE : View.GONE);
        view.findViewById(R.id.attach).setEnabled(!sending);
        attachments.update();
        prompt.setEnabled(!loading && (!sending || prompt.hasFocus()));
        boolean stop = stopMode(active);
        send.setImageResource(stop ? R.drawable.ic_stop : R.drawable.ic_send);
        send.setContentDescription(
                stop
                        ? "응답 중지"
                        : collapsed ? "입력창 열기" : command ? "명령어 실행" : "보내기");
        send.setEnabled(
                prompt.isEnabled() && !sending
                        && (command
                                || collapsed
                                || stop
                                || !commandsOnly && !str(current, "status").equals("unavailable")));
        send.setAlpha(send.isEnabled() ? 1f : .5f);
        transcript.updateClarification();
        view.findViewById(R.id.empty)
                .setVisibility(
                        !loading && transcript.items.isEmpty()
                                ? View.VISIBLE
                                : View.GONE);
        updateHomeSuggestionsVisibility();
    }

    private boolean showFiles;

    void files() {
        LinearLayout parent = view.findViewById(R.id.files);
        parent.removeAllViews();
        TextView usage = view.findViewById(R.id.attachmentUsage);
        usage.setVisibility(draft.files.isEmpty() ? View.GONE : View.VISIBLE);
        usage.setText(String.format(Locale.getDefault(), "%d개 · %.2f MB / %d MB",
                draft.files.size(), Media.bytes(draft.files) / 1048576.0, a.media.limit()));
        if (draft.files.size() <= 3) showFiles = false;
        boolean compact = draft.files.size() > 3;
        View scroll = view.findViewById(R.id.fileScroll);
        scroll.getLayoutParams().height = compact && showFiles
                ? a.theme.dp(Math.min(160, a.getResources().getConfiguration().screenHeightDp / 4))
                : ViewGroup.LayoutParams.WRAP_CONTENT;
        scroll.requestLayout();
        for (JSONObject f : draft.files) {
            Button b =
                    button(
                            parent,
                            "✕  " + str(f, "name"),
                            () -> {
                                if (!sending) {
                                    draft.files.remove(f);
                                    files();
                                }
                            });
            b.setMaxLines(1);
            b.setEllipsize(TextUtils.TruncateAt.MIDDLE);
            if (compact && !showFiles) break;
        }
        if (compact)
            button(
                    parent,
                    showFiles ? "접기" : "+" + (draft.files.size() - 1),
                    () -> {
                        showFiles = !showFiles;
                        files();
                    });
        controls();
    }

    Button button(LinearLayout p, String text, Runnable fn) {
        Button b = (Button) a.getLayoutInflater().inflate(R.layout.item_action, p, false);
        b.setText(text);
        p.addView(b);
        b.setOnClickListener(v -> fn.run());
        a.theme.paint(b);
        return b;
    }

    private String sample(String key) {
        JSONArray values = arr(a.theme.labels, key);
        return values.optString((int) (Math.random() * values.length()));
    }

    JSONObject findModel(String backend, String id) {
        for (JSONObject m : a.models)
            if (backend.equals(str(m, "backend")) && id.equals(str(m, "id"))) return m;
        if (!id.isEmpty()) return obj("backend", backend, "id", id, "name", id);
        for (JSONObject m : a.models) if (str(m, "id").equals("gemini-4-carbon")) return m;
        for (JSONObject m : a.models) if (m.optBoolean("default")) return m;
        return a.models.isEmpty() ? null : a.models.get(0);
    }

    void startNewChat(String style) {
        if (sending || loading) return;
        show(obj("chat_style", style), obj());
        showSetupIfNeeded();
    }

    void backToNewChat() {
        // Invalidate the previous pane's callbacks without cancelling the Gateway turn.
        prompt.clearFocus();
        show(obj("chat_style", "original"), obj());
        showSetupIfNeeded();
    }

    void open(String id) {
        if (sending || loading) return;
        if (id.isEmpty()) {
            startNewChat("original");
            return;
        }
        if (!id.matches("sess_[0-9a-f]{32}")) return;
        if (a.secondary != null) {
            Chat other = a.primary == this ? a.secondary : a.primary;
            if (id.equals(other.sid())) {
                a.notice("다른 창에서 열려 있습니다.");
                return;
            }
        }
        loading = true;
        controls();
        status("대화를 불러오는 중…");
        int stamp = generation;
        Gateway api = a.api;
        a.run(
                () -> {
                    JSONObject s = api.get(S + "/" + id);
                    JSONObject data = api.get(historyUrl(id,historyMode(s),""));
                    return obj("session", s, "history", data);
                },
                result -> {
                    if (alive(stamp)) show(child(result, "session"), child(result, "history"));
                },
                e -> {
                    if (!alive(stamp)) return;
                    loading = false;
                    status("");
                    a.notice(a.error(e));
                    if (this == a.secondary && sid().isEmpty()) a.closePane(this);
                    else if (sid().isEmpty()) show(obj("chat_style", "original"), obj());
                    else controls();
                });
    }

    private String olderCursor="", pageMode="turns";
    private boolean readingEarlier;

    private String historyMode(JSONObject session) {
        String style=str(session,"chat_style");
        if (style.isEmpty()) style=a.theme.prefs.getString(IntentTimeline.KEY,"original");
        return session.isNull("shared") && "intent".equals(style) ? "topics" : "turns";
    }

    static String historyUrl(String id,String mode,String cursor) {
        return S+"/"+id+"/history?include_incomplete=true&limit=30&recent="+mode+
                (cursor.isEmpty()?"":"&cursor="+android.net.Uri.encode(cursor));
    }

    void loadEarlier() {
        if (readingEarlier || loading || olderCursor.isEmpty() || sid().isEmpty()) return;
        int stamp=generation;
        String url=historyUrl(sid(),pageMode,olderCursor);
        Gateway api=a.api;
        readingEarlier=true;
        a.run(() -> api.get(url),page -> {
            if (!alive(stamp)) return;
            readingEarlier=false;
            olderCursor=str(page,"next_cursor");
            List<JSONObject> earlier=new ArrayList<>();
            Set<String> ids=new HashSet<>();
            for (JSONObject t:transcript.items) ids.add(str(t,"turn_id"));
            for (JSONObject t:rows(page,"data")) {
                String id=str(t,"turn_id");
                if (ids.add(id) && !a.account.getBoolean("replaced:"+id,false)) earlier.add(t);
            }
            if (earlier.isEmpty()) return;
            int first=history.findFirstVisibleItemPosition();
            View anchor=history.findViewByPosition(first);
            int top=anchor==null ? 0 : history.getDecoratedTop(anchor)-list.getPaddingTop();
            int start=transcript.find(FirstSetup.ID)==0 ? 1 : 0;
            transcript.items.addAll(start,earlier);
            transcript.notifyItemRangeInserted(start,earlier.size());
            transcript.device.linkResults();
            if (first>=start) history.keepPosition(first+earlier.size(),top);
            else if (first<0) history.keepPosition(start,0);
            controls();
        },error -> {
            if (!alive(stamp)) return;
            readingEarlier=false;
            a.notice("이전 대화 불러오기 실패 · "+a.error(error));
        });
    }

    private void show(JSONObject s, JSONObject data) {
        Set<String> opened = sid().equals(str(s, "session_id"))
                ? new HashSet<>(transcript.previews.opened) : Collections.emptySet();
        detach();
        transcript.previews.opened.addAll(opened);
        current = s;
        pageMode=historyMode(s);
        olderCursor=str(data,"next_cursor");
        topics.sync();
        startSharedSync();
        loading = false;
        sending = false;
        status("");
        hidden.clear();
        String id = sid();
        a.unread.remove(id);
        String store = id.isEmpty() ? slot : id;
        draft = a.drafts.computeIfAbsent(store, k -> new Draft());
        showFiles = false;
        if (!draft.selectedModel || !id.isEmpty()) {
            draft.selectedModel = false;
            applyModel();
        }
        if (!id.isEmpty()) {
            draft.plan = a.account.getBoolean("plan-mode:" + id, false);
            draft.silent = a.account.getBoolean("silent-mode:" + id, false);
        }
        transcript.clear();
        JSONObject setup = child(s, "first_setup");
        if (!id.isEmpty() && !setup.has("defaults")) a.general.remove("first_setup");
        if (setup.has("reply")) FirstSetup.show(this, setup);
        cursor = System.currentTimeMillis() / 1000.0;
        for (JSONObject item : rows(data, "data"))
            if (!a.account.getBoolean("replaced:" + str(item, "turn_id"), false))
                transcript.upsert(item, false);
        if (setup.has("defaults")) FirstSetup.show(this, setup);
        prompt.setText(draft.text);
        prompt.setHint(sample("promptPlaceholders"));
        ((TextView) view.findViewById(R.id.greeting)).setText(sample("welcomeHeadings"));
        if (!topics.enabled()) collapse(false);
        else if (id.isEmpty()) topics.open(false);
        else topics.close(false);
        files();
        queue();
        bottom();
        returned();
    }

    boolean canClarify() {
        return !sending && !loading && send.isEnabled()
                && active() == null && !str(current, "status").equals("unavailable");
    }

    void submit(boolean keep, String reply, String previous) {
        int index = previous != null && topics.enabled() ? transcript.find(previous) : -1;
        submit(keep, reply, previous, index < 0 ? "" :
                str(transcript.items.get(index), "intent_parent", previous));
    }

    void submit(boolean keep, String reply, String previous, String intentParent) {
        boolean follow = !intentParent.isEmpty();
        if (follow && (!topics.enabled() || transcript.find(intentParent)<0)) return;
        if (sending || loading || !send.isEnabled()) return;
        if (reply == null && commands.execute()) return;
        if (str(current, "status").equals("unavailable")) return;
        Draft d = draft;
        String message = reply == null ? prompt.getText().toString().trim() : reply;
        var outgoing = previous == null && (reply == null || follow)
                ? new ArrayList<>(d.filesFor(intentParent)) : new ArrayList<JSONObject>();
        JSONArray files = new JSONArray(outgoing);
        if (message.isEmpty() && files.length() == 0) return;
        if (d.model == null) {
            a.notice("사용 가능한 모델을 확인하세요.");
            return;
        }
        if (files.length() > 0 && !a.media.fits(Media.bytes(outgoing))) return;
        for (JSONObject f : rows(files))
            if (f.has("frames") && !d.model.optBoolean("image_input")) {
                a.notice("이미지 입력을 지원하는 모델을 선택하세요.");
                return;
            }
        String sent = message.isEmpty() ? "첨부한 내용을 설명해 주세요." : message;
        boolean fresh = sid().isEmpty();
        boolean showIntent = topics.enabled();
        boolean plan = !follow && d.plan;
        String signature =
                showIntent + "|" + intentParent + "|" + sent
                        + "|"
                        + plan
                        + "|"
                        + d.reason
                        + "|"
                        + str(d.model, "id")
                        + "|"
                        + outgoing.hashCode()
                        + "|"
                        + previous;
        if (!signature.equals(d.signature)) {
            d.signature = signature;
            d.idempotency = uid();
            d.createKey = uid();
        }
        String request = d.idempotency;
        int stamp = generation;
        int ticket = a.epoch;
        Gateway api = a.api;
        JSONObject source = current;
        sending = true;
        controls();
        status("전송 중…");
        a.run(
                () -> {
                    JSONObject target = source;
                    if (fresh) {
                        JSONObject create =
                                obj(
                                        "model",
                                        str(d.model, "id"),
                                        "backend",
                                        str(d.model, "backend"));
                        create.put("chat_style", showIntent ? "intent" : "original");
                        if (!d.reason.isEmpty()) create.put("reasoning_effort", d.reason);
                        target = api.request(S, "POST", create, d.createKey);
                        d.firstRequest = true;
                        JSONObject created = target;
                        a.onUi(
                                ticket,
                                () -> {
                                    if (alive(stamp) && draft == d) {
                                        current = created;
                                        a.drafts.remove(slot);
                                        a.drafts.put(sid(), d);
                                        a.account
                                                .edit()
                                                .putBoolean("plan-mode:" + sid(), d.plan)
                                                .apply();
                                    }
                                });
                    }
                    String p = S + "/" + session(target);
                    if (!fresh && str(target, "status").matches("expired|closed")) {
                        target = api.post(p + "/resume", null);
                        JSONObject resumed = target;
                        a.onUi(
                                ticket,
                                () -> {
                                    if (alive(stamp)) current = resumed;
                                });
                    }
                    if (!fresh && "antigravity".equals(str(source, "backend"))) {
                        JSONObject patch = obj();
                        if (!str(source, "model").equals(str(d.model, "id")))
                            patch.put("model", str(d.model, "id"));
                        if (!d.reason.isEmpty()
                                && !d.reason.equals(str(source, "reasoning_effort")))
                            patch.put("reasoning", d.reason);
                        if (patch.length() > 0) {
                            api.patch(p + "/options", patch);
                            target = api.get(p);
                        }
                    }
                    boolean silentMode =
                            target.has("shared")
                                    && !target.isNull("shared")
                                    && d.silent
                                    && previous == null;
                    JSONObject payload =
                            obj("message", sent, "async", true, "plan_mode", !silentMode && plan);
                    if (silentMode) payload.put("silent", true);
                    if (showIntent) payload.put("show_intent", true);
                    if (!intentParent.isEmpty()) payload.put("intent_parent", intentParent);
                    if (d.firstRequest) payload.put("auto_title", true);
                    if (files.length() > 0) payload.put("attachments", files);
                    if (previous != null) payload.put("reply_to_clarification", previous);
                    JSONObject turn =
                            api.request(
                                    p + "/chat",
                                    "POST",
                                    Media.Upload.prepare(a.getContentResolver(), payload, files),
                                    request);
                    if (previous == null && (!turn.has("input") || turn.isNull("input")))
                        turn.put("input", obj("content", sent, "attachments", files));
                    return obj("session", target, "turn", turn);
                },
                r -> {
                    if (!alive(stamp)) return;
                    current = child(r, "session");
                    sending = false;
                    status("");
                    d.signature = null;
                    d.firstRequest = false;
                    boolean unchanged = prompt.getText().toString().trim().equals(message);
                    if (follow) {
                        if (previous == null) {
                            d.filesFor(intentParent).removeAll(outgoing);
                            topics.accepted(intentParent, message);
                        }
                    } else if (reply == null) {
                        if (unchanged) prompt.setText("");
                        prompt.setHint(sample("promptPlaceholders"));
                        d.files.removeAll(outgoing);
                        files();
                    }
                    {
                        JSONObject turn = child(r, "turn");
                        if(d.widgetId>0 && fresh) {
                            widgetTurn=str(turn,"turn_id");
                            replyWidget=d.widgetId;
                            d.widgetId=0;
                            widgetResult(turn);
                        }
                        transcript.upsert(turn, true);
                        queue();
                        if (!turn.optBoolean("human_only")) watch(str(turn, "turn_id"));
                    }
                    if (!keep && reply == null && unchanged
                            && !(view.findFocus() instanceof ChatPrompt editor && editor != prompt)) collapse(true);
                    else if (keep && view.findFocus() == null && prompt.isShown()) prompt.requestFocus();
                    if (!follow) bottom();
                    controls();
                    a.refresh();
                },
                e -> {
                    if (alive(stamp)) {
                        sending = false;
                        String failure = e instanceof Failure f && f.status<500 ? "전송 실패" : "전송 결과 확인 필요";
                        status((topics.enabled() ? failure+" · 초안 유지 · " : "") + a.error(e));
                        controls();
                    }
                });
    }

    void queue() {
        LinearLayout q = view.findViewById(R.id.queue);
        q.removeAllViews();
        Appearance t = a.theme;
        int n = 0;
        for (JSONObject item : transcript.items) {
            if (!running(item)) continue;
            if (n++ == 0 || !"queued".equals(str(item, "status"))) continue;
            LinearLayout row =
                    (LinearLayout) a.getLayoutInflater().inflate(R.layout.item_session, q, false);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, -2);
            rlp.bottomMargin = t.dp(6);
            q.addView(row, rlp);
            t.paint(row);
            row.setBackground(t.shape(t.bgSurface, 14, true));
            row.setPadding(t.dp(10), t.dp(6), t.dp(6), t.dp(6));

            TextView badge = new TextView(a);
            badge.setText("대기 " + (n - 1));
            badge.setTextSize(11f);
            badge.setTypeface(t.face, Typeface.BOLD);
            badge.setTextColor(t.primary);
            badge.setBackground(t.shape(t.primarySoft, 999, false));
            badge.setPadding(t.dp(8), t.dp(3), t.dp(8), t.dp(3));
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
            blp.setMarginEnd(t.dp(4));
            row.addView(badge, 0, blp);

            TextView titleView = row.findViewById(R.id.sessionTitle);
            String promptText = str(child(item, "input"), "content").trim();
            titleView.setText(promptText.isEmpty() ? "첨부 파일" : promptText);
            titleView.setSingleLine(true);
            titleView.setMinHeight(t.dp(32));
            titleView.setTextSize(t.font * .86f);
            titleView.setTextColor(t.textMain);

            TextView now = row.findViewById(R.id.age);
            now.setText("즉시 보내기");
            now.setTextSize(12f);
            now.setTypeface(t.face, Typeface.BOLD);
            now.setTextColor(t.primary);
            now.setBackground(t.shape(t.primarySoft, 999, false));
            now.setPadding(t.dp(10), t.dp(5), t.dp(10), t.dp(5));
            now.setOnClickListener(v -> command(item, "send-now"));

            ImageButton cancel = row.findViewById(R.id.more);
            cancel.setImageResource(R.drawable.ic_close);
            cancel.setColorFilter(t.textMuted);
            cancel.setContentDescription("대기 취소");
            cancel.setOnClickListener(v -> command(item, "cancel"));
        }
        q.setVisibility(q.getChildCount() > 0 ? View.VISIBLE : View.GONE);
        controls();
    }

    void command(JSONObject t, String verb) {
        String p = turn(t);
        int stamp = generation;
        if (sending) return;
        String retryKey = !verb.equals("retry") ? null : topics.enabled()
                ? "retry-"+str(t,"turn_id") : uid();
        sending = true;
        controls();
        a.run(
                () ->
                        a.api.request(
                                p + "/" + verb, "POST", null, retryKey),
                result -> {
                    if (!alive(stamp)) return;
                    sending = false;
                    if (verb.equals("retry") && topics.enabled() && result.has("turn_id")) {
                        transcript.upsert(result,true);
                        queue();
                        controls();
                        if (RunWatcher.pending(result)) watch(str(result,"turn_id"));
                        return;
                    }
                    if (verb.equals("retry")) replace(str(t, "turn_id"));
                    JSONArray ids = arr(result, "superseded_turn_ids");
                    for (int i = 0; i < ids.length(); i++) replace(ids.optString(i));
                    open(sid());
                },
                e -> {
                    if (alive(stamp)) {
                        sending = false;
                        controls();
                        a.notice(a.error(e));
                    }
                });
    }

    private void replace(String id) {
        hidden.add(id);
        a.account.edit().putBoolean("replaced:" + id, true).apply();
    }

    void resume() {
        if (!a.connected || loading || sid().isEmpty()) return;
        for (JSONObject t : transcript.items) if (RunWatcher.pending(t)) watch(str(t, "turn_id"));
        List<JSONObject> pending = rows(current, "pending_turns");
        if (pending.isEmpty() && current.optJSONObject("current_turn") != null)
            pending.add(child(current, "current_turn"));
        for (JSONObject t : pending) {
            String id = str(t, "turn_id");
            if (!id.isEmpty() && transcript.find(id) < 0) {
                transcript.upsert(t, false);
                watch(id);
            }
        }
        queue();
    }

    void watch(String id) {
        if (id.isEmpty() || watchers.containsKey(id)) return;
        RunWatcher watcher = new RunWatcher(this, id, generation, () -> watchers.remove(id));
        watchers.put(id, watcher);
        watcher.start();
    }

    void watchPreview(String url) {
        for (RunWatcher watcher : watchers.values())
            if (url.startsWith(watcher.path + "/approvals/")) watcher.lookForVideo();
    }

    void syncActive() {
        if (!a.connected || loading || sid().isEmpty()) return;
        for (RunWatcher watcher : new ArrayList<>(watchers.values())) watcher.probe();
    }

    void returned() {
        resume();
        syncActive();
        inbox();
    }

    java.util.function.Consumer<String> initialGeneral() {
        int stamp = generation;
        return target -> {
            if (alive(stamp)
                    && sid().isEmpty()
                    && draft.text.isEmpty()
                    && draft.files.isEmpty()
                    && !draft.plan
                    && !draft.selectedModel
                    && !prompt.hasFocus()
                    && !target.isEmpty()) open(target);
        };
    }

    void applyModel() {
        draft.model =
                findModel(
                        str(current, "backend", str(a.general, "default_backend")),
                        str(current, "model", str(a.general, "default_model")));
        draft.reason =
                sid().isEmpty()
                        ? str(
                                a.general,
                                "default_reasoning_effort",
                                arr(draft.model, "reasoning_efforts")
                                                .toString()
                                                .contains("\"medium\"")
                                        ? "medium"
                                        : "")
                        : str(current, "reasoning_effort");
    }

    private void showSetupIfNeeded() {
        if (!sid().isEmpty() || loading || transcript.find(FirstSetup.ID) >= 0) return;
        JSONObject setup = child(a.general, "first_setup");
        if (setup.has("defaults")) {
            FirstSetup.show(this, obj("defaults", child(setup, "defaults")));
            bottom();
        }
    }

    void catalogLoaded() {
        showSetupIfNeeded();
        renderSuggestions();
        commands.suggest();
        if (!draft.selectedModel && !sending) applyModel();
        controls();
    }

    private static final String SUGGESTIONS_KEY = "home_suggestions_v1";
    private static final String[][] DEFAULT_SUGGESTIONS = {
        {"📝 이번 주 할 일 정리", "이번 주 할 일을 우선순위별로 정리해 줘."},
        {"📅 오늘 일정 · 예약 확인", "오늘 예정된 일정과 예약 내역을 알려줘."},
        {"🖥️ Ubuntu Runner 상태", "현재 Ubuntu Runner 저장공간과 실행 상태를 확인해 줘."}
    };

    private List<String[]> loadSuggestions() {
        List<String[]> slots = new ArrayList<>(3);
        String raw = a.account == null ? null : a.account.getString(SUGGESTIONS_KEY, null);
        if (raw != null) {
            try {
                JSONArray arr = new JSONArray(raw);
                for (int i = 0; i < 3; i++) {
                    JSONObject item = arr.optJSONObject(i);
                    if (item != null && !str(item, "prompt").trim().isEmpty()) {
                        String promptText = str(item, "prompt").trim();
                        String label = str(item, "label").trim();
                        slots.add(new String[] {label.isEmpty() ? promptText : label, promptText});
                    } else {
                        slots.add(null);
                    }
                }
                return slots;
            } catch (Exception ignored) {
            }
        }
        for (String[] def : DEFAULT_SUGGESTIONS) slots.add(new String[] {def[0], def[1]});
        return slots;
    }

    private void saveSuggestions(List<String[]> slots) {
        if (a.account == null) return;
        JSONArray arr = new JSONArray();
        for (int i = 0; i < 3; i++) {
            String[] entry = i < slots.size() ? slots.get(i) : null;
            if (entry == null) arr.put(JSONObject.NULL);
            else arr.put(obj("label", entry[0], "prompt", entry[1]));
        }
        a.account.edit().putString(SUGGESTIONS_KEY, arr.toString()).apply();
    }

    PopupWindow suggestionActions;

    void dismissSuggestionActions() {
        if (suggestionActions != null) {
            suggestionActions.dismiss();
            suggestionActions = null;
        }
    }

    void showSuggestionActions(View anchor, int index) {
        dismissSuggestionActions();
        Appearance t = a.theme;
        LinearLayout bar = new LinearLayout(a);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        int pad = t.dp(4);
        bar.setPadding(pad, pad, pad, pad);
        bar.setBackground(t.shape(t.bgSurface, 12, true));

        PopupWindow popup = new PopupWindow(bar);
        popup.setFocusable(true);

        ImageButton editBtn = new ImageButton(a);
        editBtn.setBackground(null);
        editBtn.setPadding(0, 0, 0, 0);
        editBtn.setImageResource(R.drawable.ic_edit);
        editBtn.setContentDescription("수정");
        editBtn.setTooltipText("수정");
        editBtn.setOnClickListener(
                v -> {
                    popup.dismiss();
                    editSuggestion(index);
                });
        t.paint(editBtn);
        editBtn.setColorFilter(t.textMain);

        ImageButton deleteBtn = new ImageButton(a);
        deleteBtn.setBackground(null);
        deleteBtn.setPadding(0, 0, 0, 0);
        deleteBtn.setImageResource(R.drawable.ic_remove_item);
        deleteBtn.setContentDescription("삭제");
        deleteBtn.setTooltipText("삭제");
        deleteBtn.setOnClickListener(
                v -> {
                    popup.dismiss();
                    List<String[]> next = loadSuggestions();
                    next.set(index, null);
                    saveSuggestions(next);
                    renderSuggestions();
                });
        t.paint(deleteBtn);
        deleteBtn.setColorFilter(t.danger);

        int btnSize = t.dp(44);
        bar.addView(editBtn, new LinearLayout.LayoutParams(btnSize, btnSize));
        bar.addView(deleteBtn, new LinearLayout.LayoutParams(btnSize, btnSize));

        bar.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED);
        int w = bar.getMeasuredWidth();
        int h = bar.getMeasuredHeight();
        popup.setWidth(w);
        popup.setHeight(h);
        popup.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(t.dp(6));
        popup.setAnimationStyle(0);
        popup.setOnDismissListener(() -> {
            if (suggestionActions == popup) suggestionActions = null;
        });
        suggestionActions = popup;
        int xOff = (anchor.getWidth() - w) / 2;
        int yOff = -(anchor.getHeight() + h + t.dp(6));
        popup.showAsDropDown(anchor, xOff, yOff);
    }

    void renderSuggestions() {
        dismissSuggestionActions();
        LinearLayout host = view.findViewById(R.id.homeSuggestions);
        if (host == null) return;
        host.removeAllViews();
        Appearance t = a.theme;
        List<String[]> slots = loadSuggestions();
        int[] ids = {R.id.suggestion1, R.id.suggestion2, R.id.suggestion3};
        for (int i = 0; i < 3; i++) {
            final int index = i;
            String[] entry = slots.get(i);
            LinearLayout row = new LinearLayout(a);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-2, -2);
            if (i < 2) rlp.bottomMargin = t.dp(8);

            Button chip =
                    (Button) a.getLayoutInflater().inflate(R.layout.item_action, row, false);
            chip.setId(ids[i]);
            chip.setAllCaps(false);
            chip.setGravity(Gravity.CENTER);
            chip.setMinHeight(t.dp(36));
            chip.setMinimumHeight(t.dp(36));
            chip.setPadding(t.dp(14), t.dp(6), t.dp(14), t.dp(6));
            chip.setMaxLines(1);
            chip.setEllipsize(android.text.TextUtils.TruncateAt.END);
            chip.setMaxWidth(t.dp(260));

            if (entry != null) {
                chip.setTag("pill-surface");
                chip.setText(entry[0]);
                chip.setOnClickListener(
                        v -> {
                            dismissSuggestionActions();
                            if (sending) return;
                            prompt.setText(entry[1]);
                            submit(false, null, null);
                        });
                chip.setOnLongClickListener(
                        v -> {
                            showSuggestionActions(chip, index);
                            return true;
                        });
                row.addView(chip, new LinearLayout.LayoutParams(-2, -2));
                host.addView(row, rlp);
                t.paint(row);
            } else {
                chip.setTag("pill");
                chip.setText("＋ 자주 쓰는 요청 추가");
                chip.setOnClickListener(v -> editSuggestion(index));
                row.addView(chip, new LinearLayout.LayoutParams(-2, -2));
                host.addView(row, rlp);
                t.paint(row);
                chip.setTextColor(t.textMuted);
            }
        }
        updateHomeSuggestionsVisibility();
    }

    void updateHomeSuggestionsVisibility() {
        View host = view.findViewById(R.id.homeSuggestions);
        if (host == null) return;
        boolean show = !a.imeVisible;
        if (!show) dismissSuggestionActions();
        host.setVisibility(show ? View.VISIBLE : View.GONE);
    }

    private void editSuggestion(int index) {
        List<String[]> slots = loadSuggestions();
        String[] currentEntry = slots.get(index);
        Page edit = new Page(a, currentEntry == null ? "자주 쓰는 요청 추가" : "자주 쓰는 요청 편집", Page.Size.COMPACT);
        EditText labelInput = edit.input("버튼 이름 (선택)", currentEntry == null ? "" : currentEntry[0], 60);
        EditText promptInput = edit.input("요청 내용", currentEntry == null ? "" : currentEntry[1], 1000);
        promptInput.setSingleLine(false);
        promptInput.setMinLines(2);
        edit.action("취소", edit::close);
        Button saveBtn =
                edit.action(
                        "저장",
                        () -> {
                            String promptText = promptInput.getText().toString().trim();
                            if (promptText.isEmpty()) {
                                promptInput.setError("요청 내용을 입력하세요.");
                                promptInput.requestFocus();
                                return;
                            }
                            String label = labelInput.getText().toString().trim();
                            List<String[]> next = loadSuggestions();
                            next.set(index, new String[] {label.isEmpty() ? promptText : label, promptText});
                            saveSuggestions(next);
                            edit.close();
                            renderSuggestions();
                        });
        saveBtn.setTag("primary");
        a.theme.paint(saveBtn);
    }

    private String widgetTurn="";
    private int replyWidget;

    void privateWidgetTurn(String id) {
        if(widgetTurn.equals(id)) replyWidget=0;
    }

    private void widgetResult(JSONObject turn) {
        if(replyWidget==0 || widgetTurn.isEmpty() || !widgetTurn.equals(str(turn,"turn_id"))
                || !"completed".equals(str(turn,"status")))return;
        if(current.isNull("shared") && !a.account.getBoolean("mobile:"+widgetTurn,false))
            RequestWidget.reply(a,replyWidget,str(child(turn,"message"),"content"));
        replyWidget=0;
    }

    void update(JSONObject turn) {
        widgetResult(turn);
        if (hidden.contains(str(turn, "turn_id"))) return;
        transcript.upsert(turn, true);
        queue();
    }

    void inbox() {
        if (loading || sid().isEmpty()) return;
        DeviceTimeline device=transcript.device;
        device.refresh();
        if(polling)return;
        polling = true;
        int stamp = generation;
        String id = sid();
        boolean link=device.eligible() && !device.linksChecked && MobileStore.exists(a,a.mobileScope);
        String url = A + "/messages?sid=" + id + "&after=" + cursor + (link?"&device_links=true":"");
        Gateway client = a.api;
        String scope = a.mobileScope;
        a.run(
                () -> {
                    JSONObject response=client.get(url);
                    if (MobileStore.exists(a,scope)) {
                        try {
                            MobileStore store=MobileStore.open(a);
                            if(link)store.linkLegacyRuns(scope,id,arr(response,"device_schedule_ids"));
                            long unread = store.unreadRuns(scope);
                            set(response, "inbox_unread", response.optLong("inbox_unread") + unread);
                        } catch (Exception ignored) {
                            // Allow another attempt at linking legacy results on the next poll.
                            response.remove("device_schedule_ids");
                        }
                    }
                    return response;
                },
                result -> {
                    if (!alive(stamp)) return;
                    polling = false;
                    if(link && result.has("device_schedule_ids")) {
                        device.linksChecked=true;
                        device.refresh();
                    }
                    ResultCenter.badge(this, result.optInt("inbox_unread"));
                    JSONArray unseen = arr(result, "unread");
                    for (int i = 0; i < unseen.length(); i++)
                        if (!id.equals(unseen.optString(i))) a.unread.add(unseen.optString(i));
                    if (active() != null) return;
                    JSONArray seen = new JSONArray();
                    for (JSONObject t : rows(result, "data")) {
                        if (t.isNull("turn_id")) continue;
                        if (!t.has("external_report_for")) update(t);
                        seen.put(str(t, "turn_id"));
                        cursor = Math.max(cursor, t.optDouble("ready", cursor));
                    }
                    if (seen.length() > 0)
                        a.run(() -> client.post(A + "/seen", seen), x -> {}, e -> {});
                },
                e -> {
                    if (alive(stamp)) polling = false;
                });
        if (tick++ % 3 == 0 || transcript.hasActiveJobs()) refreshJobs();
    }

    private int jobsVersion;

    void refreshJobs() {
        if (sid().isEmpty() || !a.foreground) return;
        int stamp = generation, version = ++jobsVersion;
        String url = path() + "/tool-jobs";
        Gateway client = a.api;
        a.run(
                () -> client.get(url),
                j -> {
                    if (alive(stamp) && jobsVersion == version) transcript.jobs(rows(j, "jobs"));
                },
                e -> {});
    }
}
