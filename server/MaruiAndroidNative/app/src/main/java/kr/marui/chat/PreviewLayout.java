package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;

/** Bound the complete inline surface, including its title and expand control. */
public final class PreviewLayout extends LinearLayout {
    boolean bounded;

    public PreviewLayout(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    Chat chat;
    int inlineLimit() {
        int room = chat == null ? 0 : chat.list.getHeight() - chat.list.getPaddingBottom();
        if (room <= 0) room = getResources().getDisplayMetrics().heightPixels;
        if (chat != null) {
            View row = chat.list.findContainingItemView(this);
            View pin = row == null ? null : row.findViewById(R.id.intentHeader);
            if (pin != null && pin.getVisibility()==VISIBLE) room -= pin.getMeasuredHeight();
        }
        return Math.max((int)(96*getResources().getDisplayMetrics().density), Math.round(room*.75f));
    }

    @Override protected void onMeasure(int width, int height) {
        if (bounded) {
            int limit = inlineLimit();
            if (MeasureSpec.getMode(height)!=MeasureSpec.UNSPECIFIED)
                limit = Math.min(limit,MeasureSpec.getSize(height));
            height = MeasureSpec.makeMeasureSpec(limit,MeasureSpec.AT_MOST);
        }
        super.onMeasure(width,height);
    }
}
