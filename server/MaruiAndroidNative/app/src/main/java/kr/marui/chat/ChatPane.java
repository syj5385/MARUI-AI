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
        history.setOnGenericMotionListener(new MouseWheel());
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

    // Child editors and previews receive events first. Consume only vertical mouse
    // wheel input here, and keep sub-pixel motion from high-resolution wheels.
    static final class MouseWheel implements OnGenericMotionListener {
        private double remainder;
        private int device;
        private long lastTime;

        @Override public boolean onGenericMotion(View view, MotionEvent event) {
            if (event.getActionMasked() != MotionEvent.ACTION_SCROLL
                    || !event.isFromSource(android.view.InputDevice.SOURCE_MOUSE)
                    || (event.getMetaState() & (android.view.KeyEvent.META_SHIFT_ON | android.view.KeyEvent.META_CTRL_ON)) != 0) return false;
            float axis = event.getAxisValue(MotionEvent.AXIS_VSCROLL);
            if (axis == 0 || !Float.isFinite(axis)) return false;
            int direction = axis > 0 ? -1 : 1;
            if (!view.canScrollVertically(direction)) {
                if (direction<0 && view instanceof RecyclerView list && list.getAdapter() instanceof Transcript transcript)
                    transcript.c.loadEarlier();
                remainder = 0;
                return false;
            }
            if (device != event.getDeviceId() || event.getEventTime() - lastTime > 500
                    || direction * remainder < 0) remainder = 0;
            device = event.getDeviceId();
            lastTime = event.getEventTime();
            float systemStep = android.view.ViewConfiguration.get(view.getContext()).getScaledVerticalScrollFactor();
            float density = view.getResources().getDisplayMetrics().density;
            float step = Math.max(64 * density, 1.5f * systemStep);
            double distance = remainder - axis * step;
            int pixels = (int)distance;
            remainder = distance - pixels;
            if (pixels != 0) {
                if (view instanceof RecyclerView list && list.getScrollState() == RecyclerView.SCROLL_STATE_SETTLING)
                    list.stopScroll();
                view.scrollBy(0, pixels);
            }
            return true;
        }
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
