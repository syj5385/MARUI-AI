package kr.marui.chat;

import android.animation.ValueAnimator;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.os.SystemClock;
import android.view.Gravity;
import android.widget.TextView;

/** A background only. The host owns its text, accessibility and lifetime. */
final class CardGlow extends GradientDrawable {
    private final Appearance theme;
    private final boolean animated;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path outline = new Path(), beam = new Path();
    private final PathMeasure measure = new PathMeasure();
    private final Matrix matrix = new Matrix();
    private final float stroke, radius;
    private Shader first, second;
    private int primary, secondary, surface, border;

    static void show(TextView host, Appearance theme) {
        host.setGravity(Gravity.CENTER);
        host.setMinHeight(theme.dp(124));
        host.setTextColor(theme.textMain);
        if (!(host.getBackground() instanceof CardGlow)) host.setBackground(new CardGlow(theme, true));
    }

    static void clear(TextView host) {
        if (!(host.getBackground() instanceof CardGlow)) return;
        host.setBackground(null);
        host.setMinHeight(0);
        host.setGravity(Gravity.START | Gravity.TOP);
    }

    CardGlow(Appearance theme, boolean animated) {
        this.animated = animated;
        this.theme = theme;
        radius = theme.dp(16);
        stroke = theme.dp(2);
        setCornerRadius(radius);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeWidth(stroke);
    }

    @Override protected void onBoundsChange(Rect bounds) {
        super.onBoundsChange(bounds);
        outline.reset();
        RectF box = new RectF(bounds);
        box.inset(stroke / 2, stroke / 2);
        outline.addRoundRect(box, radius, radius, Path.Direction.CW);
        measure.setPath(outline, true);
    }

    private void glow(Canvas canvas, Shader shader, float x, float y) {
        Rect bounds = getBounds();
        matrix.setScale(bounds.width() * .62f, bounds.height() * .92f);
        matrix.postTranslate(bounds.width() * x, bounds.height() * y);
        shader.setLocalMatrix(matrix);
        paint.setShader(shader);
        canvas.drawPath(outline, paint);
    }

    private static Shader fade(int color) {
        return new RadialGradient(0, 0, 1, color, color & 0xffffff, Shader.TileMode.CLAMP);
    }

    @Override public void draw(Canvas canvas) {
        if (first == null || primary != theme.primary || secondary != theme.secondary
                || surface != theme.bgSurface || border != theme.border) {
            primary = theme.primary;
            secondary = theme.secondary;
            first = fade(primary);
            second = fade(secondary);
            setColor(surface = theme.bgSurface);
            setStroke(theme.dp(1), border = theme.border);
        }
        super.draw(canvas);
        boolean motion = animated && ValueAnimator.areAnimatorsEnabled();
        float phase = motion ? (SystemClock.uptimeMillis() % 8400) / 8400f : .12f;
        float dx = .24f * (float) Math.sin(phase * Math.PI * 2);
        float dy = .25f * (float) Math.cos(phase * Math.PI * 2);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(Color.WHITE);
        paint.setAlpha(55);
        glow(canvas, first, .28f + dx, .68f + dy);
        glow(canvas, second, .72f - dx, .32f - dy);
        paint.setShader(null);
        if (!animated) return;
        paint.setStyle(Paint.Style.STROKE);
        paint.setColor(primary);
        float length = measure.getLength();
        float head = phase * 2 % 1 * length;
        for (int i = 0; i < 12; i++) {
            float start = head - length * .013f;
            beam.rewind();
            if (start < 0) measure.getSegment(length + start, length, beam, true);
            measure.getSegment(Math.max(0, start), head, beam, true);
            paint.setAlpha(245 - i * 20);
            canvas.drawPath(beam, paint);
            head = start < 0 ? length + start : start;
        }
        if (motion && getCallback() instanceof TextView host && host.isShown())
            host.postInvalidateDelayed(33);
    }
}
