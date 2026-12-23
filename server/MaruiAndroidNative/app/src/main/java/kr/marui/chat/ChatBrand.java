package kr.marui.chat;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Keep both actions reachable when a split pane has little room between its toolbar buttons. */
public final class ChatBrand extends LinearLayout {
    public ChatBrand(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        View cat = findViewById(R.id.brand);
        TextView speech = findViewById(R.id.speech);
        float needed =
                cat.getLayoutParams().width
                        + speech.getPaddingLeft()
                        + speech.getPaddingRight()
                        + speech.getPaint().measureText(speech.getText().toString());
        boolean stack =
                speech.getVisibility() == VISIBLE
                        && MeasureSpec.getMode(widthSpec) != MeasureSpec.UNSPECIFIED
                        && MeasureSpec.getSize(widthSpec) < needed;
        setOrientation(stack ? VERTICAL : HORIZONTAL);
        super.onMeasure(widthSpec, heightSpec);
    }
}
