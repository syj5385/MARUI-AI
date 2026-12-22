package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;

/** Keep approval labels intact, including in a narrow split pane. */
public final class ApprovalActions extends LinearLayout {
    public ApprovalActions(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onMeasure(int width, int height) {
        int needed = getPaddingLeft() + getPaddingRight();
        for (int i = 0; i < getChildCount(); i++) {
            View button = getChildAt(i);
            button.measure(MeasureSpec.UNSPECIFIED, MeasureSpec.UNSPECIFIED);
            needed += button.getMeasuredWidth();
        }
        setOrientation(
                MeasureSpec.getMode(width) == MeasureSpec.UNSPECIFIED
                                || needed <= MeasureSpec.getSize(width)
                        ? HORIZONTAL
                        : VERTICAL);
        super.onMeasure(width, height);
    }
}
