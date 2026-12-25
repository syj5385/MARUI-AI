package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;

/** Size both sides against the measured row, including the first layout of a split pane. */
public final class MessageLayout extends LinearLayout {
    private int percent = 80;
    private View sent, answer, footer, cards, media;

    public MessageLayout(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onFinishInflate() {
        super.onFinishInflate();
        sent = findViewById(R.id.user);
        answer = findViewById(R.id.contentBox);
        footer = findViewById(R.id.footer);
        cards = findViewById(R.id.scheduleCards);
        media = findViewById(R.id.finalMedia);
    }

    void setCardPercent(int value) {
        if (percent == value) return;
        percent = value;
        requestLayout();
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int available = MeasureSpec.getSize(widthSpec) - getPaddingLeft() - getPaddingRight();
        int cardWidth =
                available > 0 ? Math.round(available * percent / 100f) : LayoutParams.MATCH_PARENT;
        // User bubble stays right-aligned within cardWidth; peer bubble stays flush-left.
        LayoutParams bubble = (LayoutParams) sent.getLayoutParams();
        int horizontalGravity = bubble.gravity & android.view.Gravity.HORIZONTAL_GRAVITY_MASK;
        int gutter = Math.max(0, available - Math.max(0, cardWidth));
        if (horizontalGravity == android.view.Gravity.START
                || horizontalGravity == android.view.Gravity.LEFT) {
            bubble.leftMargin = 0;
            bubble.rightMargin = gutter;
        } else {
            bubble.leftMargin = gutter;
            bubble.rightMargin = 0;
        }
        answer.getLayoutParams().width = LayoutParams.MATCH_PARENT;
        footer.getLayoutParams().width = LayoutParams.MATCH_PARENT;
        if (cards != null) cards.getLayoutParams().width = cardWidth;
        if (media != null) media.getLayoutParams().width = cardWidth;
        super.onMeasure(widthSpec, heightSpec);
    }
}
