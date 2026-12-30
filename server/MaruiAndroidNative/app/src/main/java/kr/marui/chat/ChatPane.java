package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.MotionEvent;
import android.view.View;
import android.widget.FrameLayout;

import androidx.recyclerview.widget.RecyclerView;

/** Each pane scrolls beneath its own header. The system status inset stays outside this view. */
public final class ChatPane extends FrameLayout {
    private View bar;
    private RecyclerView history;
    int barHeight;
    boolean wheelScrolling;

    public ChatPane(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override protected void onFinishInflate() {
        super.onFinishInflate();
        bar = findViewById(R.id.chatTopBar);
        history = findViewById(R.id.history);
    }

    @Override protected void onMeasure(int width, int height) {
        measureChild(bar, width, height);
        int size = bar.getMeasuredHeight();
        if (size != barHeight) {
            // Reserve the full bar only once. A moving inset would change the scroll range.
            int gap = history.getPaddingTop() - barHeight;
            barHeight = size;
            history.setPadding(history.getPaddingLeft(), size + gap,
                    history.getPaddingRight(), history.getPaddingBottom());
            ((LayoutParams)findViewById(R.id.empty).getLayoutParams()).topMargin = size;
            ((LayoutParams)findViewById(R.id.drawerOverlay).getLayoutParams()).topMargin = size;
            bar.setTranslationY(0);
        }
        super.onMeasure(width, height);
    }

    int hiddenBar() {
        return Math.round(-bar.getTranslationY());
    }

    void followScroll(int dy) {
        int hidden = history.canScrollVertically(-1)
                ? Math.min(barHeight, Math.max(0, hiddenBar() + dy)) : 0;
        bar.setTranslationY(-hidden);
    }

    void showBar() {
        if (hiddenBar() == 0) return;
        bar.setTranslationY(0);
        IntentTimeline.pin(history);
    }

    @Override public void requestChildFocus(View child, View focused) {
        if (child == bar && bar != null) showBar();
        super.requestChildFocus(child, focused);
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent event) {
        wheelScrolling = event.getActionMasked() == MotionEvent.ACTION_SCROLL;
        try {
            return super.dispatchGenericMotionEvent(event);
        } finally {
            wheelScrolling = false;
        }
    }
}
