package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.util.DisplayMetrics;
import android.widget.LinearLayout;

/** Bound the complete inline surface, including its title and expand control. */
public final class PreviewLayout extends LinearLayout {
    boolean bounded;

    public PreviewLayout(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override protected void onMeasure(int width, int height) {
        if (bounded) {
            DisplayMetrics screen = getResources().getDisplayMetrics();
            int edge = Math.min(screen.widthPixels, screen.heightPixels);
            if (edge > 0) {
                int available = MeasureSpec.getMode(width) == MeasureSpec.UNSPECIFIED
                        ? edge : Math.min(edge, MeasureSpec.getSize(width));
                width = MeasureSpec.makeMeasureSpec(available, MeasureSpec.EXACTLY);
                int limit = MeasureSpec.getMode(height) == MeasureSpec.UNSPECIFIED
                        ? edge : Math.min(edge, MeasureSpec.getSize(height));
                height = MeasureSpec.makeMeasureSpec(limit, MeasureSpec.AT_MOST);
            }
        }
        super.onMeasure(width, height);
    }
}
