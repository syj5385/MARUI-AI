package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;

/** Size both sides against the measured row, including the first layout of a split pane. */
public final class MessageLayout extends LinearLayout {
    private int percent = 80;
    private View sent, answer, footer;

    public MessageLayout(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onFinishInflate() {
        super.onFinishInflate();
        sent = findViewById(R.id.user);
        answer = findViewById(R.id.contentBox);
        footer = findViewById(R.id.footer);
    }

    void setCardPercent(int value) {
        if (percent == value) return;
        percent = value;
        requestLayout();
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int available = MeasureSpec.getSize(widthSpec) - getPaddingLeft() - getPaddingRight();
        int width =
                available > 0 ? Math.round(available * percent / 100f) : LayoutParams.MATCH_PARENT;
        sent.getLayoutParams().width = width;
        answer.getLayoutParams().width = width;
        footer.getLayoutParams().width = width;
        super.onMeasure(widthSpec, heightSpec);
    }
}
