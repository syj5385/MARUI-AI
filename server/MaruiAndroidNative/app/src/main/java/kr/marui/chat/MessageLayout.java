package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;

/** Size both sides against the measured row, including the first layout of a split pane. */
public final class MessageLayout extends LinearLayout {
    Runnable dismissFailure;
    Runnable restoreRequestSpacing;
    private float swipeX,swipeY;

    @Override public boolean dispatchTouchEvent(android.view.MotionEvent event) {
        if (dismissFailure != null) {
            int action = event.getActionMasked();
            if (action == android.view.MotionEvent.ACTION_DOWN) {
                swipeX = event.getRawX();
                swipeY = event.getRawY();
            } else if (action == android.view.MotionEvent.ACTION_POINTER_DOWN) {
                swipeX = Float.NEGATIVE_INFINITY;
            } else if (action == android.view.MotionEvent.ACTION_UP) {
                float dp = getResources().getDisplayMetrics().density;
                if (swipeX-event.getRawX()>65*dp && Math.abs(swipeY-event.getRawY())<32*dp) {
                    android.view.MotionEvent cancel = android.view.MotionEvent.obtain(event);
                    cancel.setAction(android.view.MotionEvent.ACTION_CANCEL);
                    super.dispatchTouchEvent(cancel);
                    cancel.recycle();
                    dismissFailure.run();
                    return true;
                }
            }
        }
        return super.dispatchTouchEvent(event);
    }

    Appearance rail;
    android.text.TextWatcher draftWatcher;
    String topicId;
    boolean hiddenAnswer;
    private final java.util.Map<View, int[]> original = new java.util.IdentityHashMap<>();

    void captureAnswer() {
        // Never reparent previews or approval controls. Preserve each child's own visibility.
        for (int i = indexOfChild(findViewById(R.id.sender)); i < getChildCount(); i++) {
            View child = getChildAt(i);
            LayoutParams params = (LayoutParams) child.getLayoutParams();
            original.put(child, new int[]{child.getVisibility(), params.leftMargin, params.rightMargin});
        }
    }

    void showAnswer(boolean visible, int leftInset, int rightInset) {
        hiddenAnswer = !visible;
        original.forEach((view, state) -> {
            view.setVisibility(visible ? state[0] : GONE);
            LayoutParams params = (LayoutParams) view.getLayoutParams();
            params.leftMargin = state[1] + leftInset;
            params.rightMargin = state[2] + rightInset;
        });
        requestLayout();
    }

    void restoreAnswer() {
        if (!original.isEmpty()) {
            showAnswer(true, 0, 0);
            original.clear();
        }
    }

    void pinHeader() {
        if (rail == null) return;
        View header = findViewById(R.id.intentHeader);
        // A tall expanded question must scroll away so the answer remains reachable.
        if (getParent() instanceof androidx.recyclerview.widget.RecyclerView host
                && header.getHeight() > host.getHeight() * .7f) {
            header.setTranslationY(0);
            return;
        }
        int start = getParent() instanceof androidx.recyclerview.widget.RecyclerView list
                ? list.getPaddingTop() - (list.getAdapter() instanceof Transcript tr ? tr.c.view.hiddenBar() : 0) : 0;
        header.setTranslationY(Math.max(0, Math.min(start-getTop(), getHeight()-header.getHeight())));
    }

    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
        super.onLayout(changed,l,t,r,b);
        pinHeader();
    }

    private int percent = 80;
    private View sent, answer, footer, cards, media;

    public MessageLayout(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onFinishInflate() {
        super.onFinishInflate();
        sent = findViewById(R.id.user);
        answer = findViewById(R.id.contentBox);
        footer = findViewById(R.id.footer);
        cards = findViewById(R.id.scheduleCards);
        media = findViewById(R.id.finalMedia);
    }

    void setCardPercent(int value) {
        if (percent == value) return;
        percent = value;
        requestLayout();
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int available = MeasureSpec.getSize(widthSpec) - getPaddingLeft() - getPaddingRight();
        int cardWidth =
                available > 0 ? Math.round(available * percent / 100f) : LayoutParams.MATCH_PARENT;
        // User bubble stays right-aligned within cardWidth; peer bubble stays flush-left.
        LayoutParams bubble = (LayoutParams) sent.getLayoutParams();
        int horizontalGravity = bubble.gravity & android.view.Gravity.HORIZONTAL_GRAVITY_MASK;
        int gutter = rail == null && bubble.width != LayoutParams.MATCH_PARENT
                ? Math.max(0, available - Math.max(0, cardWidth)) : 0;
        if (horizontalGravity == android.view.Gravity.START
                || horizontalGravity == android.view.Gravity.LEFT) {
            bubble.leftMargin = 0;
            bubble.rightMargin = gutter;
        } else {
            bubble.leftMargin = gutter;
            bubble.rightMargin = 0;
        }
        answer.getLayoutParams().width = LayoutParams.MATCH_PARENT;
        footer.getLayoutParams().width = LayoutParams.MATCH_PARENT;
        // Inline cards are measured inside the answer, including in split panes.
        LayoutParams body = (LayoutParams) answer.getLayoutParams();
        if (rail != null) cardWidth = Math.round(Math.max(0, available - body.leftMargin - body.rightMargin) * percent / 100f);
        if (cards != null) cards.getLayoutParams().width = cardWidth;
        if (media != null) media.getLayoutParams().width = cardWidth;
        super.onMeasure(widthSpec, heightSpec);
    }
}
