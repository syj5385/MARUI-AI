package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.widget.LinearLayout;

/** Measure the header and actions first, letting only the weighted ScrollView shrink. */
public final class DialogPanel extends LinearLayout {
    private int maxHeight = Integer.MAX_VALUE;

    public DialogPanel(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    void setMaxHeight(int pixels) {
        if (maxHeight == pixels) return;
        maxHeight = pixels;
        requestLayout();
    }

    @Override
    protected void onMeasure(int width, int height) {
        if (MeasureSpec.getMode(height) == MeasureSpec.AT_MOST) {
            height = MeasureSpec.makeMeasureSpec(
                    Math.min(maxHeight, MeasureSpec.getSize(height)), MeasureSpec.AT_MOST);
        }
        super.onMeasure(width, height);
    }
}
