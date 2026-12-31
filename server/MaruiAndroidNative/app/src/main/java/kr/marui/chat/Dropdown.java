package kr.marui.chat;

import android.animation.*;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.transition.TransitionValues;
import android.transition.Visibility;
import android.util.AttributeSet;
import android.view.*;
import android.view.animation.PathInterpolator;
import android.widget.*;

import java.util.ArrayList;
import java.util.List;
import java.util.function.IntConsumer;

/** An anchored list with the same top-down clip animation as the web menu. */
public final class Dropdown extends TextView {
    private List<String> values;
    private int index;
    private Page page;
    private IntConsumer change;
    PopupWindow popup;

    public Dropdown(Context context, AttributeSet attrs) {
        super(context, attrs);
        setFocusable(true);
        setOnClickListener(v -> openMenu());
    }

    void bind(Page owner, List<String> entries, int position, IntConsumer listener) {
        dismiss();
        page = owner;
        values = new ArrayList<>(entries);
        index = values.isEmpty() ? -1 : Math.max(0, Math.min(values.size() - 1, position));
        change = listener;
        setEnabled(index >= 0);
        setText(getSelectedItem());
        decorate(owner.t);
    }

    int getCount() {
        return values.size();
    }

    int getSelectedItemPosition() {
        return index;
    }

    String getSelectedItem() {
        return index < 0 ? "" : values.get(index);
    }

    void setSelection(int i) {
        dismiss();
        if (!isEnabled()
                || i == index
                || i < 0
                || i >= values.size()
                || page.saving
                || !page.open()
                || !isAttachedToWindow()) return;
        index = i;
        setText(getSelectedItem());
        change.accept(i);
    }

    void decorate(Appearance t) {
        boolean active = popup != null || isFocused();
        GradientDrawable field = t.shape(t.surface, 9, false);
        field.setStroke(t.dp(active ? 2 : 1), active ? t.accent : t.border);
        setBackground(field);
        setCompoundDrawableTintList(ColorStateList.valueOf(t.muted));
        setAlpha(isEnabled() ? 1f : .6f);
    }

    @Override
    public void onInitializeAccessibilityNodeInfo(
            android.view.accessibility.AccessibilityNodeInfo info) {
        super.onInitializeAccessibilityNodeInfo(info);
        info.setClassName("android.widget.Spinner");
        info.setContentDescription(getContentDescription() + " · " + getText());
        info.setCanOpenPopup(true);
    }

    @Override
    protected void drawableStateChanged() {
        super.drawableStateChanged();
        if (page != null) decorate(page.t);
    }

    @Override
    protected void onDetachedFromWindow() {
        dismiss();
        super.onDetachedFromWindow();
    }

    private void dismiss() {
        if (popup != null) popup.dismiss();
    }

    private void openMenu() {
        if (page == null
                || page.saving
                || !page.open()
                || !isEnabled()
                || getWidth() == 0
                || popup != null) return;
        Appearance t = page.t;
        ScrollView menu =
                (ScrollView)
                        LayoutInflater.from(getContext())
                                .inflate(R.layout.dropdown_list, page.body, false);
        menu.setBackground(t.shape(t.surface, 10, true));
        menu.setClipToOutline(true);
        LinearLayout list = menu.findViewById(R.id.dropdownItems);
        for (int i = 0; i < values.size(); i++) {
            final int entry = i;
            TextView label =
                    (TextView)
                            LayoutInflater.from(getContext())
                                    .inflate(R.layout.item_model_option, list, false);
            label.setText(values.get(i));
            label.setSelected(i == index);
            label.setFocusable(true);
            t.paint(label);
            if (i == index) {
                label.setTypeface(t.face, Typeface.BOLD);
                label.setTextColor(t.approvalAction);
                label.setCompoundDrawablesRelativeWithIntrinsicBounds(
                        0, 0, R.drawable.ic_selected, 0);
                label.setCompoundDrawableTintList(ColorStateList.valueOf(t.accent));
            }
            StateListDrawable bg = new StateListDrawable();
            for (int state :
                    new int[] {
                        android.R.attr.state_pressed,
                        android.R.attr.state_focused,
                        android.R.attr.state_hovered
                    }) bg.addState(new int[] {state}, t.shape(t.soft, 6, false));
            bg.addState(new int[] {}, t.shape(i == index ? t.soft : Color.TRANSPARENT, 6, false));
            label.setBackground(bg);
            label.setOnClickListener(v -> setSelection(entry));
            list.addView(label);
        }
        int gap = t.dp(4);
        ScrollView scroll = page.page.findViewById(R.id.scroll);
        int maxHeight =
                Math.min(t.dp(300), Math.max(t.dp(54), (scroll == null ? getRootView().getHeight() : scroll.getHeight()) - getHeight() - gap * 3));
        PopupWindow window = new PopupWindow(menu, getWidth(), ViewGroup.LayoutParams.WRAP_CONTENT, true);
        if (page.inline != null) {
            // The transcript owns inline forms. Respect the visible space above/below
            // the anchor, including the keyboard, and let the menu itself scroll.
            int available = window.getMaxAvailableHeight(this, gap);
            if (available > 0) maxHeight = Math.min(maxHeight, available);
        }
        menu.measure(
                MeasureSpec.makeMeasureSpec(getWidth(), MeasureSpec.EXACTLY),
                MeasureSpec.makeMeasureSpec(maxHeight, MeasureSpec.AT_MOST));
        int height = menu.getMeasuredHeight();
        Rect bounds = new Rect();
        getDrawingRect(bounds);
        if (scroll != null) scroll.offsetDescendantRectToMyCoords(this, bounds);
        int need = scroll == null ? 0 : bounds.bottom - scroll.getScrollY() + gap + height - scroll.getHeight();
        int oldPadding = scroll == null ? 0 : scroll.getPaddingBottom();
        if (need > 0) {
            // Provide scroll room even for the very last field, so the list never flips up.
            scroll.setPadding(
                    scroll.getPaddingLeft(),
                    scroll.getPaddingTop(),
                    scroll.getPaddingRight(),
                    oldPadding + need);
            scroll.scrollBy(0, need);
        }
        window.setHeight(height);
        popup = window;
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.setElevation(t.dp(7));
        window.setOutsideTouchable(true);
        window.setAnimationStyle(0);
        window.setEnterTransition(new Reveal(true));
        window.setExitTransition(new Reveal(false));
        window.setOnDismissListener(
                () -> {
                    if (need > 0)
                        scroll.setPadding(
                                scroll.getPaddingLeft(),
                                scroll.getPaddingTop(),
                                scroll.getPaddingRight(),
                                oldPadding);
                    popup = null;
                    decorate(t);
                });
        decorate(t);
        window.showAsDropDown(this, 0, gap, Gravity.START);
        menu.post(
                () -> {
                    View selected = list.getChildAt(index);
                    if (selected != null && window.isShowing()) {
                        menu.scrollTo(
                                0,
                                Math.max(
                                        0,
                                        selected.getTop() - (height - selected.getHeight()) / 2));
                        if (!isInTouchMode()) selected.requestFocus();
                    }
                });
    }

    static final class Reveal extends Visibility {
        final boolean opening;

        Reveal(boolean open) {
            opening = open;
            setMode(open ? MODE_IN : MODE_OUT);
        }

        Animator animate(View v) {
            int duration = opening ? 360 : 260;
            PathInterpolator easing =
                    opening
                            ? new PathInterpolator(.24f, .52f, .26f, 1f)
                            : new PathInterpolator(.35f, .05f, .24f, 1f);
            ValueAnimator animator = ValueAnimator.ofFloat(0, 1);
            animator.setDuration(duration);
            animator.setInterpolator(null);
            Rect clip = new Rect(0, 0, v.getWidth(), v.getHeight());
            animator.addUpdateListener(
                    frame -> {
                        float f = (float) frame.getAnimatedValue();
                        float fraction = easing.getInterpolation(f);
                        clip.bottom =
                                Math.round(v.getHeight() * (opening ? fraction : 1 - fraction));
                        v.setClipBounds(clip);
                        float alpha =
                                Math.min(
                                        1, Math.max(0, (f * duration - (opening ? 0 : 80)) / 180f));
                        v.setAlpha(opening ? alpha : 1 - alpha);
                    });
            animator.addListener(
                    new AnimatorListenerAdapter() {
                        @Override
                        public void onAnimationEnd(Animator animation) {
                            v.setClipBounds(null);
                            v.setAlpha(1);
                        }
                    });
            return animator;
        }

        @Override
        public Animator onAppear(
                ViewGroup root, View v, TransitionValues from, TransitionValues to) {
            return animate(v);
        }

        @Override
        public Animator onDisappear(
                ViewGroup root, View v, TransitionValues from, TransitionValues to) {
            return animate(v);
        }
    }
}
