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
        boolean firstRequest, selectedModel;
        JSONObject model;
        boolean plan;
        final ArrayList<JSONObject> files = new ArrayList<>();
    }

    final MainActivity a;
    final View view;
    final EditText prompt;
    final ChatCommands commands;
    final AttachmentMenu attachments;
    final RecyclerView list;
    final HistoryLayout history;
    final Transcript transcript;
    final ImageButton send;
    final Switch remote;
    JSONObject current = obj();
    Draft draft = new Draft();
    private final Map<String, RunWatcher> watchers = new HashMap<>();
    private final Set<String> hidden = new HashSet<>();
    private volatile int generation;
    private boolean sending, loading, collapsed, polling;
    private long before;
    private boolean loadingOlder;
    private final Button olderRetry;
    private double cursor;
    private int tick;
    private String slot;

    Chat(MainActivity a, View view) {
        this.a = a;
        this.view = view;
        slot = "new." + uid();
        list = view.findViewById(R.id.history);
        send = view.findViewById(R.id.send);
        prompt = view.findViewById(R.id.prompt);
        remote = view.findViewById(R.id.remote);
        commands = new ChatCommands(this);
        history = new HistoryLayout(a);
        list.setLayoutManager(history);
        list.setItemAnimator(null);
        olderRetry = view.findViewById(R.id.olderRetry);
        olderRetry.setOnClickListener(v -> loadOlder());
        click(view, R.id.approvalJump, this::jumpToApproval);
        transcript = new Transcript(this);
        list.setAdapter(transcript);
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
                        if (dy < 0 && !rv.canScrollVertically(-1)
                                && olderRetry.getVisibility() == View.GONE) loadOlder();
                        if (dragging) {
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
                R.id.editService,
                () -> {
                    if (a.drawer != null) a.drawer.close(true);
                    new Settings(this).editCurrentService();
                });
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
                    if (!sharedSessionId.isEmpty()) {
                        String cur = prompt.getText().toString();
                        if (!cur.toLowerCase(Locale.ROOT).contains("@ai")) {
                            prompt.setText(cur.isEmpty() ? "@ai " : "@ai " + cur);
                            prompt.setSelection(prompt.getText().length());
                        }
                        prompt.requestFocus();
                        return;
                    }
                    draft.plan = !draft.plan;
                    if (!sid().isEmpty())
                        a.account.edit().putBoolean("plan-mode:" + sid(), draft.plan).apply();
                    controls();
                });
        click(
                view,
                R.id.sharedReset,
                () -> {
                    if (sharedSessionId.isEmpty()) return;
                    String targetSid = sharedSessionId;
                    Page.confirm(
                            a,
                            "공유 대화 기록과 AI 세션 문맥을 모두 초기화할까요?",
                            "초기화",
                            () ->
                                    a.run(
                                            () -> a.api.post("/v1/friends/sessions/" + android.net.Uri.encode(targetSid) + "/reset", obj()),
                                            ignored -> pollShared(true),
                                            err -> a.notice(a.error(err))));
                });
        click(
                view,
                R.id.box,
                () -> {
                    if (collapsed) expand();
                });
        send.setOnClickListener(
                v -> {
                    if (!sharedSessionId.isEmpty()) {
                        if (collapsed) expand();
                        else sendShared();
                        return;
                    }
                    JSONObject active = active();
                    if (!isService() && stopMode(active)) command(active, "cancel");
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
                    if (id == 4 || e != null && e.getKeyCode() == KeyEvent.KEYCODE_ENTER) {
                        if (e == null
                                || e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) {
                            if (!sharedSessionId.isEmpty()) sendShared();
                            else submit(true, null, null);
                        }
                        return true;
                    }
                    return false;
                });
        remote.setOnCheckedChangeListener((v, on) -> controls());
    }

    String sid() {
        return session(current);
    }

    boolean isInstant() {
        return current.optBoolean("instant");
    }

    boolean isService() {
        return service(current);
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
        SessionDrawer overlay = view.findViewById(R.id.drawerOverlay);
        if (!keepDrawer && (overlay.menu != null || !a.connected || a.isFinishing()))
            overlay.close(false);
        commands.dismiss();
        attachments.dismiss();
        dismissSuggestionActions();
        transcript.previews.clear();
        generation++;
        before = 0;
        loadingOlder = false;
        olderRetry.setVisibility(View.GONE);
        for (RunWatcher watcher : new ArrayList<>(watchers.values())) watcher.stop();
        polling = false;
        loading = false;
    }

    void reset() {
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
        bottom();
    }

    private int approvalPosition() {
        for (int i = 0; i < transcript.items.size(); i++)
            if (Approvals.count(transcript.items.get(i)) > 0) return i;
        return -1;
    }

    private void jumpToApproval() {
        int index = approvalPosition();
        if (index < 0) return;
        history.keepPosition(index, 0);
        list.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
            public boolean onPreDraw() {
                list.getViewTreeObserver().removeOnPreDrawListener(this);
                View row = history.findViewByPosition(index);
                if (row != null && approvalPosition() == index) {
                    View cards = row.findViewById(R.id.pendingApprovals);
                    list.scrollBy(0, row.getTop() + cards.getTop() - list.getPaddingTop());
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

    String sharedSessionId = "";
    String sharedPeerName = "";
    boolean sharedSending;
    int sharedPollToken;

    String sharedSid() {
        return sharedSessionId;
    }

    void openShared(String sid, String peerName) {
        if (sid == null || sid.isEmpty()) return;
        sharedSessionId = sid;
        sharedPeerName = peerName == null || peerName.isEmpty() ? "공유 대화" : peerName;
        sharedSending = false;
        sharedPollToken++;
        int token = sharedPollToken;
        View sharedBar = view.findViewById(R.id.sharedBar);
        View sharedScroll = view.findViewById(R.id.sharedScroll);
        if (sharedBar != null) sharedBar.setVisibility(View.VISIBLE);
        if (sharedScroll != null) sharedScroll.setVisibility(View.VISIBLE);
        view.findViewById(R.id.history).setVisibility(View.GONE);
        view.findViewById(R.id.empty).setVisibility(View.GONE);
        prompt.setText("");
        controls();
        pollShared(true);
        Runnable loop =
                new Runnable() {
                    @Override
                    public void run() {
                        if (token != sharedPollToken || sharedSessionId.isEmpty()) return;
                        if (a.foreground) pollShared(false);
                        a.ui.postDelayed(this, 2500);
                    }
                };
        a.ui.postDelayed(loop, 2500);
    }

    void leaveShared() {
        if (sharedSessionId.isEmpty()) return;
        sharedSessionId = "";
        sharedPeerName = "";
        sharedSending = false;
        sharedPollToken++;
        View sharedBar = view.findViewById(R.id.sharedBar);
        View sharedScroll = view.findViewById(R.id.sharedScroll);
        if (sharedBar != null) sharedBar.setVisibility(View.GONE);
        if (sharedScroll != null) sharedScroll.setVisibility(View.GONE);
        view.findViewById(R.id.history).setVisibility(View.VISIBLE);
        controls();
    }

    void sendShared() {
        if (sharedSessionId.isEmpty() || sharedSending) return;
        String content = prompt.getText().toString().trim();
        if (content.isEmpty()) return;
        String targetSid = sharedSessionId;
        sharedSending = true;
        controls();
        a.run(
                () -> a.api.post("/v1/friends/sessions/" + android.net.Uri.encode(targetSid) + "/messages", obj("content", content)),
                res -> {
                    sharedSending = false;
                    if (!targetSid.equals(sharedSessionId)) return;
                    prompt.setText("");
                    String notice = str(res, "ai_notice");
                    if (!notice.isEmpty()) a.notice(notice);
                    controls();
                    pollShared(true);
                    a.loadFriends();
                },
                err -> {
                    sharedSending = false;
                    controls();
                    a.notice(a.error(err));
                });
    }

    void pollShared(boolean scrollBottom) {
        String targetSid = sharedSessionId;
        if (targetSid.isEmpty()) return;
        a.run(
                () -> a.api.get("/v1/friends/sessions/" + android.net.Uri.encode(targetSid)),
                room -> {
                    if (!targetSid.equals(sharedSessionId)) return;
                    renderSharedRoom(room, scrollBottom);
                },
                err -> {
                    if (scrollBottom && targetSid.equals(sharedSessionId)) a.notice(a.error(err));
                });
    }

    void renderSharedRoom(JSONObject room, boolean scrollBottom) {
        Appearance t = a.theme;
        boolean isMaster = room.optBoolean("is_master");
        JSONObject master = room.optJSONObject("master");
        JSONObject peer = room.optJSONObject("peer");
        if (peer != null && !str(peer, "display_name").isEmpty()) {
            sharedPeerName = str(peer, "display_name");
            TextView headerTitle = view.findViewById(R.id.headerTitle);
            if (headerTitle != null) headerTitle.setText(sharedPeerName);
        }
        boolean includeCtx = room.optBoolean("shared_ai_include_context", true);
        TextView roleBadge = view.findViewById(R.id.sharedRoleBadge);
        TextView ctxBadge = view.findViewById(R.id.sharedCtxBadge);
        if (roleBadge != null) {
            roleBadge.setText(isMaster ? "내 AI 세션 (마스터)" : str(master, "display_name") + " AI 세션");
        }
        if (ctxBadge != null) {
            ctxBadge.setText(includeCtx ? "맥락 포함" : "@ai 멘션만");
        }
        LinearLayout box = view.findViewById(R.id.sharedMessages);
        if (box == null) return;
        box.removeAllViews();
        for (JSONObject msg : rows(room, "messages")) {
            String type = str(msg, "sender_type");
            String content = str(msg, "content");
            boolean isSelf = "user".equals(type) && msg.optBoolean("is_self");
            boolean isAi = "ai".equals(type);
            if ("system".equals(type)) {
                TextView sys = new TextView(a);
                sys.setTag("muted");
                sys.setGravity(Gravity.CENTER);
                sys.setText(content);
                sys.setTextColor(t.textMuted);
                sys.setTextSize(12.5f);
                sys.setPadding(t.dp(12), t.dp(5), t.dp(12), t.dp(5));
                sys.setBackground(t.shape(t.bgSubtle, 999, false));
                LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-2, -2);
                slp.gravity = Gravity.CENTER_HORIZONTAL;
                slp.topMargin = t.dp(4);
                slp.bottomMargin = t.dp(8);
                box.addView(sys, slp);
                continue;
            }
            LinearLayout item = new LinearLayout(a);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setGravity(isSelf ? Gravity.END : Gravity.START);
            LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(-1, -2);
            ilp.topMargin = t.dp(6);
            ilp.bottomMargin = t.dp(6);

            if (isAi) {
                TextView aiBody = new TextView(a);
                aiBody.setTextIsSelectable(true);
                aiBody.setTextColor(t.textMain);
                aiBody.setTypeface(t.face);
                aiBody.setTextSize(15f);
                aiBody.setLineSpacing(t.dp(3), 1.0f);
                aiBody.setPadding(t.dp(2), t.dp(2), t.dp(2), t.dp(4));
                a.markdown.setMarkdown(aiBody, content);
                item.addView(aiBody, new LinearLayout.LayoutParams(-1, -2));
                box.addView(item, ilp);
                continue;
            }

            if (!isSelf) {
                TextView sender = new TextView(a);
                sender.setText(str(msg, "sender_name"));
                sender.setTextColor(t.textMuted);
                sender.setTypeface(t.face, Typeface.BOLD);
                sender.setTextSize(12.5f);
                sender.setPadding(t.dp(4), 0, t.dp(4), t.dp(3));
                item.addView(sender);
            }

            TextView bubble = new TextView(a);
            bubble.setText(content);
            bubble.setTextIsSelectable(true);
            bubble.setTypeface(t.face);
            bubble.setTextSize(15f);
            bubble.setTextColor(t.textMain);
            bubble.setLineSpacing(t.dp(2), 1.0f);
            bubble.setPadding(t.dp(14), t.dp(10), t.dp(14), t.dp(10));
            android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
            float r = t.dp(16);
            float small = t.dp(4);
            if (isSelf) {
                bg.setCornerRadii(new float[]{r, r, r, r, small, small, r, r});
                bg.setColor(t.bgSubtle);
            } else {
                bg.setCornerRadii(new float[]{r, r, r, r, r, r, small, small});
                bg.setColor(t.bgSurface);
            }
            bg.setStroke(1, t.border);
            bubble.setBackground(bg);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
            item.addView(bubble, blp);
            box.addView(item, ilp);
        }

        String activeTurn = str(room, "active_turn_id");
        if (!activeTurn.isEmpty()) {
            TextView working = new TextView(a);
            working.setTextColor(t.textMuted);
            working.setTypeface(t.face);
            working.setPadding(t.dp(4), t.dp(6), t.dp(4), t.dp(6));
            if (room.optBoolean("awaiting_master_approval")) {
                working.setText(isMaster ? "도구/작업 승인이 필요합니다." : "마스터의 승인을 기다리는 중...");
            } else {
                working.setText("AI가 답변을 작성하고 있습니다...");
            }
            box.addView(working, new LinearLayout.LayoutParams(-1, -2));
        }

        if (scrollBottom) {
            ScrollView sv = view.findViewById(R.id.sharedScroll);
            if (sv != null) sv.post(() -> sv.fullScroll(View.FOCUS_DOWN));
        }
    }

    boolean closed() {
        return str(current, "status").matches("expired|closed");
    }

    void controls() {
        if (!sharedSessionId.isEmpty()) {
            view.findViewById(R.id.approvalJump).setVisibility(View.GONE);
            view.findViewById(R.id.editService).setVisibility(View.GONE);
            view.findViewById(R.id.serviceNotice).setVisibility(View.GONE);
            view.findViewById(R.id.empty).setVisibility(View.GONE);
            view.findViewById(R.id.attach).setVisibility(View.GONE);
            view.findViewById(R.id.model).setVisibility(View.INVISIBLE);
            view.findViewById(R.id.note).setVisibility(View.GONE);
            remote.setVisibility(View.GONE);
            TextView headerTitle = view.findViewById(R.id.headerTitle);
            TextView headerBadge = view.findViewById(R.id.headerBadge);
            if (headerTitle != null) headerTitle.setText(sharedPeerName);
            if (headerBadge != null) headerBadge.setText("공유 대화");
            Button plan = view.findViewById(R.id.plan);
            plan.setVisibility(View.VISIBLE);
            plan.setText("@ai");
            plan.setContentDescription("@ai 멘션 삽입");
            plan.setTextColor(a.theme.primary);
            plan.setTypeface(a.theme.face, Typeface.BOLD);
            plan.setBackground(a.theme.pill(a.theme.bgSubtle, a.theme.border));
            plan.setSelected(false);
            plan.setEnabled(!sharedSending);
            prompt.setHint("메시지 입력... (@ai 로 AI 호출)");
            prompt.setEnabled(!sharedSending);
            send.setImageResource(R.drawable.ic_send);
            send.setContentDescription("보내기");
            send.setEnabled(!sharedSending);
            send.setAlpha(send.isEnabled() ? 1f : .5f);
            updateHomeSuggestionsVisibility();
            return;
        }
        boolean service = isService(),
                instant = isInstant(),
                external = current.optBoolean("marui_execution") && remote.isChecked();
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
        view.findViewById(R.id.editService)
                .setVisibility(service && !closed() ? View.VISIBLE : View.GONE);
        view.findViewById(R.id.brand).setContentDescription(a.getString(R.string.app_name));
        TextView headerTitle = view.findViewById(R.id.headerTitle);
        TextView headerBadge = view.findViewById(R.id.headerBadge);
        if (headerTitle != null) {
            String title =
                    sid().isEmpty()
                            ? a.getString(R.string.app_name)
                            : instant ? "Instant" : str(current, "name", "일반 대화");
            headerTitle.setText(title);
        }
        if (headerBadge != null) {
            String badgeText =
                    service
                            ? "서비스"
                            : instant
                                    ? "Instant"
                                    : !str(current, "backend").isEmpty()
                                            ? backend(str(current, "backend"))
                                            : "온라인";
            headerBadge.setText(badgeText);
        }
        int width = a.getResources().getConfiguration().screenWidthDp;
        view.findViewById(R.id.closePane)
                .setVisibility(a.secondary == null ? View.GONE : View.VISIBLE);
        boolean command = commands.matches();
        view.findViewById(R.id.serviceNotice)
                .setVisibility(service && !command ? View.VISIBLE : View.GONE);
        boolean commandsOnly = service;
        int actions = commandsOnly ? View.GONE : View.VISIBLE;
        view.findViewById(R.id.attach).setVisibility(actions);
        view.findViewById(R.id.plan).setVisibility(actions);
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
        remote.setVisibility(
                !service && current.optBoolean("marui_execution") ? View.VISIBLE : View.GONE);
        remote.setEnabled(!busy);
        Button plan = view.findViewById(R.id.plan);
        plan.setText("✦ Plan");
        plan.setContentDescription(draft.plan ? "Plan 켜짐" : "Plan 꺼짐");
        plan.setTextColor(draft.plan ? a.theme.secondarySoftReadable : a.theme.textMuted);
        plan.setTypeface(a.theme.face, draft.plan ? Typeface.BOLD : Typeface.NORMAL);
        plan.setBackground(
                draft.plan
                        ? a.theme.pill(a.theme.secondarySoft, a.theme.secondary)
                        : a.theme.pill(a.theme.bgSubtle, a.theme.border));
        plan.setSelected(draft.plan);
        plan.setEnabled(!external && !sending);
        TextView model = view.findViewById(R.id.model);
        boolean locked = instant || str(current, "backend").matches("codex|claude");
        model.setEnabled(!locked && !busy && !closed() && !external);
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
        model.setBackground(a.theme.shape(a.theme.bgSubtle, 14, true));
        model.setTextColor(a.theme.textMain);
        TextView note = view.findViewById(R.id.note);
        note.setText(
                locked
                        ? backend(str(current, "backend"))
                                + " 모델과 추론 수준은 새 대화에서 선택할 수 있습니다."
                        : "");
        note.setVisibility(
                !commandsOnly && lines > 1 && note.length() > 0 ? View.VISIBLE : View.GONE);
        view.findViewById(R.id.attach).setEnabled(!external && !sending);
        attachments.update();
        prompt.setEnabled(!sending && !loading && (!external || !busy));
        boolean stop = !service && stopMode(active);
        send.setImageResource(stop ? R.drawable.ic_stop : R.drawable.ic_send);
        send.setContentDescription(
                stop
                        ? "응답 중지"
                        : collapsed ? "입력창 열기" : command ? "명령어 실행" : "보내기");
        send.setEnabled(
                prompt.isEnabled()
                        && (command
                                || collapsed
                                || stop
                                || !commandsOnly && !str(current, "status").equals("unavailable")));
        send.setAlpha(send.isEnabled() ? 1f : .5f);
        transcript.updateClarification();
        view.findViewById(R.id.empty)
                .setVisibility(
                        !loading && !service && transcript.items.isEmpty()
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

    void open(String id) {
        leaveShared();
        if (sending || loading) return;
        if (id.isEmpty()) {
            show(obj(), obj());
            showSetupIfNeeded();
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
                    JSONObject data = history(api, s, Long.MAX_VALUE);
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
                    else if (sid().isEmpty()) show(obj(), obj());
                    else controls();
                });
    }

    private JSONObject history(Gateway api, JSONObject s, long earlier) throws Exception {
        String url = S + "/" + session(s) + "/history?include_incomplete=true";
        if (s.optBoolean("instant"))
            return api.get(url + "&limit=30&before=" + Math.min(earlier, 9007199254740991L));
        JSONArray all = new JSONArray();
        int offset = 0;
        do {
            JSONObject page = api.get(url + "&limit=100&offset=" + offset);
            for (JSONObject t : rows(page, "data")) all.put(t);
            int next = page.optInt("next_offset", -1);
            if (next <= offset) break;
            offset = next;
        } while (true);
        return obj("data", all);
    }

    private void show(JSONObject s, JSONObject data) {
        detach();
        current = s;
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
        if (!id.isEmpty()) draft.plan = a.account.getBoolean("plan-mode:" + id, false);
        transcript.clear();
        JSONObject setup = child(s, "first_setup");
        if (!id.isEmpty() && !isService() && !setup.has("defaults")) a.general.remove("first_setup");
        if (setup.has("reply")) FirstSetup.show(this, setup);
        cursor = System.currentTimeMillis() / 1000.0;
        for (JSONObject item : rows(data, "data"))
            if (!a.account.getBoolean("replaced:" + str(item, "turn_id"), false))
                transcript.upsert(item, false);
        if (setup.has("defaults")) FirstSetup.show(this, setup);
        prompt.setText(draft.text);
        prompt.setHint(sample("promptPlaceholders"));
        ((TextView) view.findViewById(R.id.greeting)).setText(sample("welcomeHeadings"));
        before = data.optLong("before", 0);
        fillShortHistory();
        remote.setChecked(s.optBoolean("marui_execution"));
        if (!s.isNull("marui_active_request")) {
            String request = str(child(s, "marui_active_request"), "request_id");
            if (!request.isEmpty()) {
                sending = true;
                pollRemote(request, generation);
            }
        }
        collapse(false);
        files();
        queue();
        bottom();
        returned();
    }

    // If the page fits completely, the user has no upward scroll available.
    private void fillShortHistory() {
        if (before <= 0) return;
        int stamp = generation;
        androidx.core.view.OneShotPreDrawListener.add(
                list,
                () -> {
                    if (alive(stamp)
                            && list.getHeight() > 0
                            && !list.canScrollVertically(-1)
                            && !list.canScrollVertically(1)
                            && olderRetry.getVisibility() == View.GONE) loadOlder();
                });
    }

    private void loadOlder() {
        if (!isInstant() || before <= 0 || loadingOlder || loading) return;
        int stamp = generation;
        JSONObject s = current;
        long at = before;
        Gateway api = a.api;
        loadingOlder = true;
        olderRetry.setEnabled(false);
        a.run(
                () -> history(api, s, at),
                data -> {
                    if (!alive(stamp)) return;
                    loadingOlder = false;
                    long next = data.optLong("before", 0);
                    before = next < at ? next : 0;
                    List<JSONObject> added = new ArrayList<>();
                    for (JSONObject item : rows(data, "data")) {
                        String id = str(item, "turn_id");
                        if (transcript.find(id) < 0 && !a.account.getBoolean("replaced:" + id, false))
                            added.add(item);
                    }
                    // Use the current row, since the user may have scrolled during the request.
                    int index = history.findFirstVisibleItemPosition();
                    View anchor = history.findViewByPosition(index);
                    if (anchor != null && !history.atEnd()) {
                        int offset = history.getDecoratedTop(anchor) - list.getPaddingTop();
                        if (olderRetry.isShown()) offset += olderRetry.getHeight();
                        history.keepPosition(index + added.size(), offset);
                    }
                    olderRetry.setVisibility(View.GONE);
                    if (!added.isEmpty()) {
                        transcript.items.addAll(0, added);
                        transcript.notifyItemRangeInserted(0, added.size());
                        controls();
                    }
                    if (added.isEmpty()) loadOlder();
                    else fillShortHistory();
                },
                e -> {
                    if (!alive(stamp)) return;
                    loadingOlder = false;
                    olderRetry.setEnabled(true);
                    olderRetry.setVisibility(View.VISIBLE);
                });
    }

    boolean canClarify() {
        return !sending && !loading && send.isEnabled() && !isService()
                && active() == null && !str(current, "status").equals("unavailable");
    }

    void submit(boolean keep, String reply, String previous) {
        if (sending || loading || !send.isEnabled()) return;
        if (reply == null && commands.execute()) return;
        if (isService() || str(current, "status").equals("unavailable")) return;
        Draft d = draft;
        boolean external = remote.isChecked() && reply == null;
        String message = reply == null ? prompt.getText().toString().trim() : reply;
        JSONArray files = reply == null ? new JSONArray(d.files) : new JSONArray();
        if (message.isEmpty() && files.length() == 0) return;
        if (d.model == null && !external) {
            a.notice("사용 가능한 모델을 확인하세요.");
            return;
        }
        if (external && files.length() > 0) {
            a.notice("마루이에서 실행하려면 첨부를 지워 주세요.");
            return;
        }
        if (files.length() > 0 && !a.media.fits(Media.bytes(d.files))) return;
        for (JSONObject f : rows(files))
            if (f.has("frames") && !external && !d.model.optBoolean("image_input")) {
                a.notice("이미지 입력을 지원하는 모델을 선택하세요.");
                return;
            }
        String sent = message.isEmpty() ? "첨부한 내용을 설명해 주세요." : message;
        boolean fresh = sid().isEmpty();
        String signature =
                sent
                        + "|"
                        + d.plan
                        + "|"
                        + d.reason
                        + "|"
                        + str(d.model, "id")
                        + "|"
                        + d.files.hashCode()
                        + "|"
                        + previous
                        + "|"
                        + external;
        if (!signature.equals(d.signature)) {
            d.signature = signature;
            d.idempotency = uid();
            d.createKey = uid();
        }
        String request = d.idempotency;
        int stamp = generation;
        int ticket = a.epoch;
        boolean instant = isInstant();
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
                    if (!fresh && !external && str(target, "status").matches("expired|closed")) {
                        target = api.post(p + "/resume", null);
                        JSONObject resumed = target;
                        a.onUi(
                                ticket,
                                () -> {
                                    if (alive(stamp)) current = resumed;
                                });
                    }
                    if (external) {
                        JSONObject receipt =
                                api.post(
                                        p + "/marui/requests",
                                        obj("request_id", request, "message", sent));
                        return obj("remote", receipt, "session", target);
                    }
                    if (!fresh && !instant && "antigravity".equals(str(source, "backend"))) {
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
                    JSONObject payload = obj("message", sent, "async", true, "plan_mode", d.plan);
                    if (d.firstRequest) payload.put("auto_title", true);
                    if (files.length() > 0) payload.put("attachments", files);
                    if (previous != null) payload.put("reply_to_clarification", previous);
                    JSONObject turn =
                            api.request(
                                    p + "/chat",
                                    "POST",
                                    Media.Upload.prepare(a.getContentResolver(), payload, files),
                                    request);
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
                    if (reply == null) {
                        prompt.setText("");
                        prompt.setHint(sample("promptPlaceholders"));
                        d.files.clear();
                        files();
                    }
                    if (r.has("remote")) {
                        sending = true;
                        pollRemote(request, stamp);
                    } else {
                        JSONObject turn = child(r, "turn");
                        transcript.upsert(turn, true);
                        queue();
                        watch(str(turn, "turn_id"));
                    }
                    if (!keep && reply == null) collapse(true);
                    else if (keep) prompt.requestFocus();
                    bottom();
                    controls();
                    a.refresh();
                },
                e -> {
                    if (alive(stamp)) {
                        sending = false;
                        status(a.error(e));
                        controls();
                    }
                });
    }

    void pollRemote(String request, int stamp) {
        if (!alive(stamp)) return;
        status("마루이에서 실행 중…");
        String p = path() + "/marui/requests/" + request;
        a.run(
                () -> a.api.get(p),
                data -> {
                    if (!alive(stamp)) return;
                    if (running(data)) a.ui.postDelayed(() -> pollRemote(request, stamp), 3000);
                    else {
                        sending = false;
                        a.notice(str(data, "reply", "마루이 실행 상태를 확인하세요."));
                        open(sid());
                    }
                },
                e -> {
                    if (alive(stamp)) {
                        sending = false;
                        status("실행 결과 미확인 · " + a.error(e));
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
        sending = true;
        controls();
        a.run(
                () ->
                        a.api.request(
                                p + "/" + verb, "POST", null, verb.equals("retry") ? uid() : null),
                result -> {
                    if (!alive(stamp)) return;
                    sending = false;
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
        {"📊 이번 달 가계부 요약", "이번 달 가계부 내역을 요약해 줘."},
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
                            if (sending || isService()) return;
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

    void update(JSONObject turn) {
        if (hidden.contains(str(turn, "turn_id"))) return;
        transcript.upsert(turn, true);
        queue();
    }

    void inbox() {
        if (polling || loading || sid().isEmpty()) return;
        polling = true;
        int stamp = generation;
        String id = sid();
        String url = A + "/messages?sid=" + id + "&after=" + cursor;
        Gateway client = a.api;
        a.run(
                () -> client.get(url),
                result -> {
                    if (!alive(stamp)) return;
                    polling = false;
                    ResultCenter.badge(this, result.optInt("inbox_unread"));
                    JSONArray unseen = arr(result, "unread");
                    for (int i = 0; i < unseen.length(); i++)
                        if (!id.equals(unseen.optString(i))) a.unread.add(unseen.optString(i));
                    if (active() != null) return;
                    JSONArray seen = new JSONArray();
                    for (JSONObject t : rows(result, "data")) {
                        if (t.isNull("turn_id")) continue;
                        update(t);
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
        if (isService() || sid().isEmpty() || !a.foreground) return;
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
