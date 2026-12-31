package kr.marui.chat;

import android.content.Context;
import android.graphics.Rect;
import android.view.View;
import android.widget.TextView;

import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

/** One row may contain many screens of streaming text, controls and previews. */
final class HistoryLayout extends LinearLayoutManager {
    private int previousCount, previousEnd;
    private boolean toEnd, toAnchor;

    HistoryLayout(Context context) {
        super(context);
    }

    @Override
    protected void calculateExtraLayoutSpace(RecyclerView.State state, int[] extra) {
        super.calculateExtraLayoutSpace(state, extra);
        // Keep rows drawn under the moving bar attached, including during a reverse fling.
        extra[0] = Math.max(extra[0], getPaddingTop());
    }

    @Override
    public boolean isAutoMeasureEnabled() {
        // The pane fixes both dimensions. The weighted parent may first measure with
        // an unbounded height, which would temporarily make every row look visible.
        return false;
    }

    @Override
    public boolean requestChildRectangleOnScreen(
            RecyclerView parent, View child, Rect rect, boolean immediate, boolean focusedChildVisible) {
        // A selectable TextView can try to reveal its cursor again on pre-draw after
        // a progress update. Only an actual selection needs that in touch mode.
        if (parent.isInTouchMode()
                && child.findFocus() instanceof TextView text
                && text.isTextSelectable()
                && !text.onCheckIsTextEditor()
                && !text.hasSelection()) return false;
        return super.requestChildRectangleOnScreen(
                parent, child, rect, immediate, focusedChildVisible);
    }

    private int bottom(View row) {
        return getDecoratedBottom(row)
                + ((RecyclerView.LayoutParams) row.getLayoutParams()).bottomMargin;
    }

    boolean atEnd() {
        if (getChildCount() == 0) return true;
        View last = getChildAt(getChildCount() - 1);
        return getPosition(last) == previousCount - 1 && bottom(last) <= previousEnd;
    }

    void showEnd() {
        toEnd = true;
        toAnchor = false;
        requestLayout();
    }

    void keepPosition(int position, int offset) {
        toEnd = false;
        toAnchor = true;
        scrollToPositionWithOffset(position, offset);
    }

    // Give only the last question the unused viewport space. As the answer grows,
    // the empty space shrinks, keeping the header fixed without a scroll animation.
    @Override
    public void measureChildWithMargins(View child, int widthUsed, int heightUsed) {
        if (child instanceof MessageLayout row) {
            RecyclerView.LayoutParams lp = (RecyclerView.LayoutParams) child.getLayoutParams();
            int room = getHeight() - getPaddingTop() - getPaddingBottom() - lp.topMargin - lp.bottomMargin;
            int min = row.rail != null && child.getParent() instanceof RecyclerView list
                    && list.getAdapter() instanceof Transcript transcript && transcript.lastVisible(getPosition(row))
                    ? Math.max(0, room) : 0;
            if (row.getMinimumHeight() != min) row.setMinimumHeight(min);
        }
        super.measureChildWithMargins(child, widthUsed, heightUsed);
    }

    @Override
    public void onLayoutChildren(RecyclerView.Recycler recycler, RecyclerView.State state) {
        if (state.isPreLayout()) {
            super.onLayoutChildren(recycler, state);
            return;
        }
        // Decide before the old rows are rebound. Reading earlier text must suspend following.
        boolean follow = !toAnchor && (toEnd || atEnd());
        int last = state.getItemCount() - 1;
        if (!follow && !toAnchor && getChildCount() > 0 && previousCount == state.getItemCount()) {
            View first = getChildAt(0);
            scrollToPositionWithOffset(
                    getPosition(first), getDecoratedTop(first) - getPaddingTop());
        }
        if (follow && last >= 0 && (toEnd || last >= previousCount)) scrollToPosition(last);
        super.onLayoutChildren(recycler, state);
        previousCount = state.getItemCount();
        previousEnd = getHeight() - getPaddingBottom();
        toEnd = toAnchor = false;
        if (follow && last >= 0) {
            View row = findViewByPosition(last);
            // scrollToPosition alone aligns an oversized row to its start.
            if (row != null && bottom(row) > previousEnd)
                scrollVerticallyBy(bottom(row) - previousEnd, recycler, state);
        }
        // Internal bottom-follow scrolls can move a row without calling RecyclerView.onScrolled.
        // Resolve the pinned position after those offsets and before the next draw.
        for (int i = 0; i < getChildCount(); i++) {
            if (getChildAt(i) instanceof MessageLayout message) message.pinHeader();
        }
    }
}
