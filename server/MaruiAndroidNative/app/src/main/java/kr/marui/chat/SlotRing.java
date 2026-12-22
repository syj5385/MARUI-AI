package kr.marui.chat;

import android.content.Context;
import android.graphics.*;
import android.util.AttributeSet;
import android.view.View;

public final class SlotRing extends View {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF arc = new RectF();
    int slots, occupied, fill, track;

    public SlotRing(Context c, AttributeSet attrs) {
        super(c, attrs);
        paint.setStyle(Paint.Style.STROKE);
    }

    void set(int slots, int occupied, int fill, int track) {
        this.slots = slots;
        this.occupied = occupied;
        this.fill = fill;
        this.track = track;
        setContentDescription("공용 슬롯 " + slots + "개 중 " + occupied + "개 사용 중");
        invalidate();
    }

    @Override
    protected void onDraw(Canvas c) {
        if (slots <= 0) return;
        float size = Math.min(getWidth(), getHeight()), stroke = size * .165f;
        paint.setStrokeWidth(stroke);
        arc.set(stroke / 2, stroke / 2, size - stroke / 2, size - stroke / 2);
        int count = Math.min(slots, 720);
        float slice = 360f / count, gap = Math.min(1.5f, slice * .2f);
        for (int i = 0; i < count; i++) {
            paint.setColor(i / (float) count < occupied / (float) slots ? fill : track);
            c.drawArc(arc, -90 + slice * i + gap, slice - gap, false, paint);
        }
    }
}
