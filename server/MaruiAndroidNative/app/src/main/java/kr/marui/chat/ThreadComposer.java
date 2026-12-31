package kr.marui.chat;

import android.animation.ValueAnimator;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.*;
import android.view.animation.AnticipateInterpolator;
import android.view.animation.OvershootInterpolator;
import android.view.inputmethod.EditorInfo;
import android.widget.*;

/** Per-pane controls. Each question owns a text draft, not a separate AI session. */
final class ThreadComposer {
    final Chat c;
    final FrameLayout stage;
    final LinearLayout home;
    final View composer;
    final ImageButton pencil, cancel;
    final View dot;
    final int position, padding, leftPadding, rightPadding, topPadding;
    final ViewGroup.LayoutParams original;
    boolean mounted, showing;
    private int animation;

    ThreadComposer(Chat chat) {
        c = chat;
        composer = c.view.findViewById(R.id.composer);
        home = (LinearLayout)composer.getParent();
        stage = c.view.findViewById(R.id.stage);
        position = home.indexOfChild(composer);
        padding = c.list.getPaddingBottom();
        leftPadding = c.list.getPaddingLeft();
        rightPadding = c.list.getPaddingRight();
        topPadding = c.list.getPaddingTop();
        pencil = action(R.drawable.ic_topic_edit, "새 주제 작성", 12);
        cancel = action(R.drawable.ic_stop, "응답 중지", 74);
        dot = new View(c.a);
        dot.setVisibility(View.GONE);
        stage.addView(dot, corner(12, 13, 54));
        original = composer.getLayoutParams();
        pencil.setOnClickListener(v -> {
            dismissKeyboard();
            open(hasDraft());
        });
        cancel.setOnClickListener(v -> {
            if (c.active()!=null) c.command(c.active(),"cancel");
        });
    }

    private FrameLayout.LayoutParams corner(int size, int right, int bottom) {
        Appearance t = c.a.theme;
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(t.dp(size),t.dp(size),
                Gravity.BOTTOM | Gravity.END);
        lp.setMarginEnd(t.dp(right));
        lp.bottomMargin = t.dp(bottom);
        return lp;
    }

    private ImageButton action(int resource, String label, int right) {
        ImageButton b = new ImageButton(c.a);
        b.setImageResource(resource);
        b.setContentDescription(label);
        b.setVisibility(View.GONE);
        stage.addView(b,corner(52,right,12));
        return b;
    }

    boolean enabled() {
        return IntentTimeline.active(c);
    }

    boolean hasDraft() {
        return c.prompt.getText().toString().trim().length()>0 || !c.draft.files.isEmpty();
    }

    void sync() {
        if (mounted != enabled()) {
            animation++;
            composer.animate().cancel();
            composer.setScaleX(1);
            composer.setScaleY(1);
            composer.setAlpha(1);
            ((ViewGroup)composer.getParent()).removeView(composer);
            mounted = !mounted;
            showing = false;
            if (mounted) {
                stage.addView(composer,stage.indexOfChild(c.view.findViewById(R.id.chatCommands)),
                        new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
                composer.setVisibility(View.GONE);
            } else {
                home.addView(composer,position,original);
                composer.setVisibility(View.VISIBLE);
                c.collapsed = false;
                c.prompt.setVisibility(View.VISIBLE);
            }
            c.list.setPadding(mounted ? c.a.theme.dp(3) : leftPadding,
                    c.view.barHeight + (mounted ? Math.round(topPadding / 3f) : topPadding),
                    mounted ? c.a.theme.dp(3) : rightPadding,
                    mounted ? c.a.theme.dp(78) : padding);
        }
        buttons();
    }

    private void buttons() {
        boolean idle = mounted && !showing;
        pencil.setVisibility(idle ? View.VISIBLE : View.GONE);
        dot.setVisibility(idle && hasDraft() ? View.VISIBLE : View.GONE);
        cancel.setVisibility(idle && c.active()!=null ? View.VISIBLE : View.GONE);
        if (!idle) return;
        Appearance t = c.a.theme;
        pencil.setContentDescription(hasDraft()?"새 주제 초안 열기":"새 주제 작성");
        pencil.setBackground(t.shape(t.primary,30,false));
        pencil.setColorFilter(t.primaryContrast);
        cancel.setBackground(t.shape(t.bgSurface,30,true));
        cancel.setColorFilter(t.danger);
        dot.setBackground(t.pill(t.secondary,t.bgBase));
    }

    void open(boolean expanded) {
        sync();
        if (!mounted) return;
        boolean start = !showing;
        showing = true;
        c.collapsed = !expanded;
        c.prompt.setVisibility(expanded?View.VISIBLE:View.GONE);
        if (!expanded) c.prompt.clearFocus();
        composer.setVisibility(View.VISIBLE);
        c.controls();
        if (!start) return;
        int token = ++animation;
        composer.animate().cancel();
        composer.setScaleX(.02f);
        composer.setScaleY(.18f);
        composer.setAlpha(0);
        composer.post(() -> {
            if (animation!=token || !showing) return;
            pivot();
            composer.animate().scaleX(1).scaleY(1).alpha(1).setDuration(415)
                    .setInterpolator(new OvershootInterpolator(.9f)).start();
        });
    }

    private void pivot() {
        composer.setPivotX(composer.getWidth()-c.a.theme.dp(38));
        composer.setPivotY(composer.getHeight()-c.a.theme.dp(38));
    }

    void close(boolean animated) {
        if (!showing) return;
        int token = ++animation;
        showing = false;
        c.attachments.dismiss();
        c.commands.dismiss();
        if (c.prompt.hasFocus()) {
            c.a.keyboard(false);
            c.prompt.clearFocus();
        }
        composer.animate().cancel();
        Runnable finish = () -> {
            if (token!=animation) return;
            composer.setVisibility(View.GONE);
            buttons();
        };
        if (!animated || !ValueAnimator.areAnimatorsEnabled()) {
            finish.run();
            return;
        }
        pivot();
        composer.animate().scaleX(.02f).scaleY(.15f).alpha(0).setDuration(305)
                .setInterpolator(new AnticipateInterpolator(.75f)).withEndAction(finish).start();
    }

    boolean dismissKeyboard() {
        if (!mounted) return false;
        View field = c.view.findFocus();
        if (field != c.prompt && (field==null || field.getId()!=R.id.topicPrompt)) return false;
        if (c.a.imeVisible) c.a.keyboard(false);
        field.clearFocus();
        if (field == c.prompt && showing && !hasDraft()) open(false);
        return true;
    }

    boolean back() {
        if (dismissKeyboard()) return true;
        if (!showing) return false;
        if (!c.collapsed && !hasDraft()) open(false);
        else close(true);
        return true;
    }

    void accepted(String id, String sent) {
        String old = c.draft.replies.get(id);
        if (old!=null && old.trim().equals(sent)) c.draft.replies.remove(id);
        int index = c.transcript.find(id);
        if (index >= 0) c.transcript.notifyItemChanged(index);
    }

    static boolean hardwareEnter(KeyEvent event, TextView input) {
        return event != null && (event.getKeyCode()==KeyEvent.KEYCODE_ENTER
                || event.getKeyCode()==KeyEvent.KEYCODE_NUMPAD_ENTER) && event.hasNoModifiers()
                && android.view.inputmethod.BaseInputConnection.getComposingSpanStart(input.getEditableText()) < 0;
    }

    void bindInput(MessageLayout row, String id, String title) {
        LinearLayout host = row.findViewById(R.id.intentAsk);
        ChatPrompt field = row.findViewById(R.id.topicPrompt);
        ImageButton send = row.findViewById(R.id.topicSend);
        Appearance t = c.a.theme;
        Chat.Draft draft = c.draft;
        host.setVisibility(View.VISIBLE);
        host.setBackground(t.shape(t.bgSurface,24,true));
        if (row.draftWatcher!=null) field.removeTextChangedListener(row.draftWatcher);
        if (!id.equals(row.topicId)) field.clearFocus();
        row.topicId = id;
        field.setHint("이어서 질문하세요…");
        field.setHintTextColor(t.textMuted);
        if (android.os.Build.VERSION.SDK_INT >= 29)
            field.setVerticalScrollbarThumbDrawable(t.shape(t.textMuted, 2, false));
        // Keep vertical drags in a long draft instead of scrolling the conversation.
        field.setOnTouchListener((v,event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN && v.hasFocus()
                    && (v.canScrollVertically(-1) || v.canScrollVertically(1)))
                v.getParent().requestDisallowInterceptTouchEvent(true);
            return false;
        });
        field.setTextColor(t.textMain);
        field.setContentDescription(title+"에 이어서 질문");
        field.setTextSize(t.font);
        if (!field.hasFocus()) field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(32000)});
        String text = draft.replies.getOrDefault(id,"");
        if (!text.contentEquals(field.getText())) {
            field.setText(text);
            field.setSelection(text.length());
        }
        ImageButton add = host.findViewById(R.id.topicAttach);
        add.setColorFilter(t.textMain);
        add.setTag(R.id.topicAttach,id);
        add.setOnClickListener(v -> c.attachments.toggle(v,id));
        var pending = draft.filesFor(id);
        LinearLayout files = host.findViewById(R.id.topicFiles);
        files.removeAllViews();
        files.setVisibility(pending.isEmpty() ? View.GONE : View.VISIBLE);
        for (var file : pending) {
            String name = Json.str(file,"name");
            TextView chip = new TextView(c.a);
            chip.setText(name + "   ×");
            chip.setTextColor(t.textMain);
            chip.setBackground(t.shape(t.bgSubtle, 12, false));
            chip.setPadding(t.dp(10),t.dp(8),t.dp(10),t.dp(8));
            chip.setContentDescription(name + " 첨부 해제");
            chip.setOnClickListener(v -> {
                pending.remove(file);
                int index = c.transcript.find(id);
                if (draft == c.draft && index >= 0) c.transcript.notifyItemChanged(index);
            });
            files.addView(chip);
        }
        Runnable refresh = () -> {
            boolean ready = !field.getText().toString().trim().isEmpty() || !pending.isEmpty();
            send.setEnabled(ready);
            send.setBackground(t.shape(ready?t.primary:t.primarySoft,22,false));
            send.setColorFilter(ready?t.primaryContrast:t.approvalEmphasis);
        };
        row.draftWatcher = new TextWatcher() {
            public void beforeTextChanged(CharSequence v,int a,int b,int d) {}
            public void onTextChanged(CharSequence v,int a,int b,int d) {}
            public void afterTextChanged(Editable v) {
                if (v.length()==0) draft.replies.remove(id);
                else draft.replies.put(id,v.toString());
                refresh.run();
            }
        };
        field.addTextChangedListener(row.draftWatcher);
        field.setOnFocusChangeListener((v,focused)->{
            if (focused) close(false);
        });
        host.setPadding(t.dp(4),t.dp(4),t.dp(4),t.dp(4));
        field.setPadding(t.dp(10),t.dp(6),t.dp(10),t.dp(6));
        field.setMaxLines(5);
        field.setVerticalScrollBarEnabled(true);
        send.setVisibility(View.VISIBLE);
        send.setOnClickListener(v -> {
            String question = field.getText().toString().trim();
            if ((question.isEmpty() && pending.isEmpty()) || draft!=c.draft) return;
            dismissKeyboard();
            send.clearFocus();
            c.submit(false,question,null,id);
        });
        field.setOnEditorActionListener((v,action,event)->{
            if (event==null || (event.getFlags() & KeyEvent.FLAG_SOFT_KEYBOARD)!=0) {
                if (action!=EditorInfo.IME_ACTION_SEND) return false;
                if (send.isEnabled() && (event==null || event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0)) send.performClick();
                return true;
            }
            if (!hardwareEnter(event,field)) return false;
            // clearFocus in keyboard mode moves focus to the first topic heading.
            if (event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0
                    && send.isEnabled() && draft==c.draft)
                c.submit(false,field.getText().toString().trim(),null,id);
            return true;
        });
        refresh.run();
    }
}
