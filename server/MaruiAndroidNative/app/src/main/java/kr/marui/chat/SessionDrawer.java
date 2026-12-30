package kr.marui.chat;

import android.animation.*;
import android.content.Context;
import android.util.AttributeSet;
import android.view.*;
import android.view.animation.PathInterpolator;
import android.widget.FrameLayout;

import androidx.core.view.ViewCompat;

/** This overlay belongs to the pane below its header, including in split view. */
public final class SessionDrawer extends FrameLayout {
    static final int DURATION = 340;
    static final PathInterpolator EASE = new PathInterpolator(.17f, .85f, .23f, 1f);
    View panel, shade;
    Sessions menu;
    private ValueAnimator motion;
    private float reveal, x, y;
    private boolean tracking, right;

    public SessionDrawer(Context c, AttributeSet attrs) {
        super(c, attrs);
    }

    @Override
    protected void onFinishInflate() {
        super.onFinishInflate();
        panel = findViewById(R.id.drawer);
        shade = findViewById(R.id.drawerShade);
        shade.setOnClickListener(v -> close(true));
        ViewCompat.setAccessibilityPaneTitle(panel, "대화 목록");
    }

    @Override
    protected void onMeasure(int w, int h) {
        int width = MeasureSpec.getSize(w);
        float dp = getResources().getDisplayMetrics().density;
        int height =
                getResources().getConfiguration().screenHeightDp > 0
                        ? Math.round(getResources().getConfiguration().screenHeightDp * dp)
                        : MeasureSpec.getSize(h);
        boolean wide = width > height || width >= 600 * dp && 4 * width >= 3 * height;
        panel.getLayoutParams().width =
                wide
                        ? Math.round(
                                Math.min(
                                        width * .8f,
                                        right
                                                ? Math.max(
                                                        420 * dp, Math.min(width * .45f, 520 * dp))
                                                : Math.max(
                                                        320 * dp,
                                                        Math.min(width * .35f, 384 * dp))))
                        : width;
        super.onMeasure(w, h);
        position(reveal);
    }

    // Session list is physically left, calendar physically right, matching the swipe directions.
    @android.annotation.SuppressLint("RtlHardcoded")
    void open(Sessions owner) {
        owner.c.view.showBar();
        MainActivity a = owner.a;
        if (a.drawer != null) a.drawer.close(false);
        boolean previous = right;
        right = owner.calendar != null;
        if (right != previous) {
            cancelMotion();
            position(0);
        }
        ((LayoutParams) panel.getLayoutParams()).gravity = right ? Gravity.RIGHT : Gravity.LEFT;
        panel.findViewById(R.id.bottom).setVisibility(right ? GONE : VISIBLE);
        ViewCompat.setAccessibilityPaneTitle(panel, right ? "캘린더" : "대화 목록");
        requestLayout();
        a.keyboard(false);
        a.drawer = this;
        menu = owner;
        owner.c
                .view
                .findViewById(R.id.chatContent)
                .setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        ViewCompat.setStateDescription(
                owner.c.view.findViewById(right ? R.id.calendar : R.id.menu), "펼침");
        shade.setBackgroundColor(a.theme.text);
        setVisibility(VISIBLE);
        panel.findViewById(R.id.drawerScroll).scrollTo(0, 0);
        animateTo(1);
    }

    void close(boolean animate) {
        if (menu != null) {
            if (menu.a.drawer == this) menu.a.drawer = null;
            menu.c
                    .view
                    .findViewById(R.id.chatContent)
                    .setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_AUTO);
            ViewCompat.setStateDescription(
                    menu.c.view.findViewById(right ? R.id.calendar : R.id.menu), "접힘");
            menu.dismissActions();
            if (right) menu.calendar.stop();
            menu = null;
        }
        if (animate) animateTo(0);
        else {
            cancelMotion();
            position(0);
            setVisibility(GONE);
        }
    }

    private void position(float value) {
        reveal = value;
        panel.setTranslationX((right ? 1 - reveal : reveal - 1) * panel.getMeasuredWidth());
        shade.setAlpha(.31f * value);
    }

    private void cancelMotion() {
        if (motion != null) {
            motion.removeAllListeners();
            motion.cancel();
            motion = null;
        }
    }

    private void animateTo(float end) {
        cancelMotion();
        if (!ValueAnimator.areAnimatorsEnabled() || reveal == end) {
            position(end);
            if (end == 0) setVisibility(GONE);
            return;
        }
        motion = ValueAnimator.ofFloat(reveal, end);
        motion.setDuration(DURATION);
        motion.setInterpolator(EASE);
        motion.addUpdateListener(animator -> position((float) animator.getAnimatedValue()));
        motion.addListener(
                new AnimatorListenerAdapter() {
                    @Override
                    public void onAnimationEnd(Animator animator) {
                        motion = null;
                        if (end == 0) setVisibility(GONE);
                    }
                });
        motion.start();
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (menu == null) return true;
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN -> {
                x = event.getX();
                y = event.getY();
                tracking = true;
            }
            case MotionEvent.ACTION_CANCEL, MotionEvent.ACTION_POINTER_DOWN -> tracking = false;
            case MotionEvent.ACTION_UP -> {
                float dx = (x - event.getX()) * (right ? -1 : 1);
                if (tracking
                        && dx >= menu.a.theme.dp(55)
                        && dx > 1.35f * Math.abs(y - event.getY())) {
                    MotionEvent cancel = MotionEvent.obtain(event);
                    cancel.setAction(MotionEvent.ACTION_CANCEL);
                    super.dispatchTouchEvent(cancel);
                    cancel.recycle();
                    close(true);
                    return true;
                }
            }
        }
        return super.dispatchTouchEvent(event);
    }
}
