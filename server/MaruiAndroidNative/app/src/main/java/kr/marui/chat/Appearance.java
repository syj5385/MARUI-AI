package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.content.*;
import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.util.TypedValue;
import android.view.*;
import android.widget.*;

import androidx.core.graphics.PathParser;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import org.json.*;

import java.nio.charset.StandardCharsets;

final class Appearance {
    final MainActivity app;
    final SharedPreferences prefs;
    final JSONObject labels;
    int approvalAction, approvalSecondary, approvalEmphasis;
    int bg,
            surface,
            text,
            muted,
            accent,
            onAccent,
            soft,
            border,
            bubble,
            red,
            font,
            cardFont,
            percent;
    boolean dark;
    Typeface face = Typeface.DEFAULT;
    String family;
    static final String[] FONTS = {"시스템 글꼴", "Pretendard", "Noto Sans KR", "나눔고딕"};
    static final int[] RESOURCES = {
        0, R.font.pretendard_family, R.font.noto_sans_kr_family, R.font.nanum_gothic_family
    };

    Typeface family(int index) {
        if (index == 0) return Typeface.DEFAULT;
        if (android.os.Build.VERSION.SDK_INT < 28 && (index == 1 || index == 2)) {
            TypedValue file = new TypedValue();
            app.getResources()
                    .getValue(index == 1 ? R.font.pretendard : R.font.noto_sans_kr, file, true);
            Typeface regular =
                    new Typeface.Builder(app.getAssets(), file.string.toString())
                            .setFontVariationSettings("'wght' 400")
                            .build();
            if (regular != null) return regular;
        }
        return app.getResources().getFont(RESOURCES[index]);
    }

    Appearance(MainActivity a) {
        app = a;
        prefs = a.getSharedPreferences("display", Context.MODE_PRIVATE);
        try {
            labels =
                    new JSONObject(
                            new String(
                                    Gateway.read(a.getAssets().open("ui.json"), 1000000),
                                    StandardCharsets.UTF_8));
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
        load();
    }

    void load() {
        String next = prefs.getString("marui-font-family", FONTS[0]);
        if (!next.equals(family)) {
            family = next;
            face = family(Math.max(0, java.util.Arrays.asList(FONTS).indexOf(next)));
        }
        String id = prefs.getString("marui-chat-theme", "auto");
        boolean night =
                (app.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                        == Configuration.UI_MODE_NIGHT_YES;
        if (id.equals("auto")) id = night ? "rosewood-amber" : "mono-stone";
        JSONObject t = arr(labels, "themes").optJSONObject(0);
        for (JSONObject p : rows(labels, "themes")) if (id.equals(str(p, "id"))) t = p;
        dark = "dark".equals(str(t, "mode"));
        bg = color(t, "bg");
        surface = color(t, "surface");
        border = color(t, "border");
        text = color(t, "text");
        muted = color(t, "muted");
        accent = color(t, "accent");
        onAccent = color(t, "accentFg");
        soft = color(t, "accentSoft");
        bubble = color(t, "userBubble");
        red = Color.parseColor(dark ? "#FFA1AA" : "#AD303F");
        approvalAction = readable(accent, surface, text);
        approvalSecondary = readable(muted, surface, text);
        approvalEmphasis = readable(accent, soft, text);
        font = prefs.getInt("marui-font", 16);
        cardFont = prefs.getInt("marui-chat-card-font", font);
        percent = prefs.getInt("marui-chat-card-width", 80);
    }

    static int readable(int foreground, int background, int ink) {
        for (int step = 0; step <= 100; step += 2) {
            int color = androidx.core.graphics.ColorUtils.blendARGB(foreground, ink, step / 100f);
            if (androidx.core.graphics.ColorUtils.calculateContrast(color, background) >= 4.55)
                return color;
        }
        return ink;
    }

    int color(JSONObject o, String k) {
        return Color.parseColor(str(o, k));
    }

    int dp(float n) {
        return Math.round(app.getResources().getDisplayMetrics().density * n);
    }

    GradientDrawable shape(int fill, int radius, boolean stroke) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radius));
        if (stroke) d.setStroke(Math.max(1, dp(1)), border);
        return d;
    }

    void window(Window w) {
        w.setStatusBarColor(surface);
        w.setNavigationBarColor(bg);
        WindowInsetsControllerCompat c = WindowCompat.getInsetsController(w, w.getDecorView());
        c.setAppearanceLightStatusBars(!dark);
        c.setAppearanceLightNavigationBars(!dark);
    }

    void paint(View v) {
        if (v instanceof android.webkit.WebView || v instanceof androidx.media3.ui.PlayerView)
            return;
        String tag = String.valueOf(v.getTag());
        switch (tag) {
            case "bg" -> v.setBackgroundColor(bg);
            case "surface" -> v.setBackgroundColor(surface);
            case "line" -> v.setBackgroundColor(border);
            case "primary" -> v.setBackground(shape(accent, 10, false));
            case "speech" -> v.setBackground(shape(soft, 12, false));
            case "card", "composer" -> v.setBackground(shape(surface, 14, true));
            case "field" ->
                    v.setBackground(v.getId() == R.id.prompt ? null : shape(surface, 9, true));
            case "effect", "active" -> v.setBackground(shape(soft, 10, false));
        }
        if (v instanceof TextView t) {
            boolean small = tag.equals("small");
            t.setTextColor(
                    tag.equals("primary")
                            ? onAccent
                            : tag.equals("danger")
                                    ? red
                                    : small || tag.equals("muted")
                                            ? muted
                                            : tag.equals("action") ? accent : text);
            t.setLinkTextColor(accent);
            t.setHintTextColor(muted);
            t.setTextSize(
                    TypedValue.COMPLEX_UNIT_SP,
                    switch (tag) {
                        case "title" -> font * 1.72f;
                        case "heading" -> font * 1.26f;
                        case "small", "speech" -> font * .8f;
                        case "action" -> font * .93f;
                        default -> font;
                    });
            if (!tag.equals("font-sample")
                    && t.getTypeface() != Typeface.MONOSPACE
                    && !(t.getTransformationMethod()
                            instanceof android.text.method.PasswordTransformationMethod)) {
                boolean heading = tag.equals("heading") || tag.equals("title");
                int style =
                        heading
                                ? Typeface.BOLD
                                : t.getTypeface() == null
                                        ? Typeface.NORMAL
                                        : t.getTypeface().getStyle();
                t.setTypeface(heading && face == Typeface.DEFAULT ? Typeface.SERIF : face, style);
            }
            if (t instanceof Switch sw) {
                int[][] states = {{android.R.attr.state_checked}, {}};
                sw.setTrackTintList(new ColorStateList(states, new int[] {accent, border}));
                sw.setThumbTintList(new ColorStateList(states, new int[] {onAccent, surface}));
            } else if (t instanceof CompoundButton cb)
                cb.setButtonTintList(ColorStateList.valueOf(accent));
            if (t instanceof Button && !(t instanceof CompoundButton)) {
                t.setStateListAnimator(null);
                if (!tag.equals("primary")) t.setBackground(null);
            }
        }
        if (v instanceof Dropdown menu) menu.decorate(this);
        if (v instanceof TextView label) {
            switch (tag) {
                case "drawer-settings" -> {
                    label.setTextColor(text);
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(text));
                }
                case "secondary" -> label.setTextColor(approvalSecondary);
                case "decision" -> label.setTextColor(approvalAction);
                case "shortcut" -> {
                    label.setTextColor(approvalAction);
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(approvalAction));
                    GradientDrawable outline = shape(Color.TRANSPARENT, 10, false);
                    int[][] states = {
                        {android.R.attr.state_pressed},
                        {android.R.attr.state_focused},
                        {android.R.attr.state_hovered},
                        {}
                    };
                    outline.setStroke(
                            Math.max(1, dp(1)),
                            new ColorStateList(states, new int[] {accent, accent, accent, border}));
                    label.setBackground(outline);
                }
                case "effect" -> {
                    label.setTextColor(approvalEmphasis);
                    label.setBackground(shape(soft, 10, false));
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(approvalEmphasis));
                }
            }
        }
        if (v instanceof SeekBar bar) {
            bar.setProgressTintList(ColorStateList.valueOf(accent));
            bar.setThumbTintList(ColorStateList.valueOf(accent));
        }
        if (v.getId() == R.id.chevron && v instanceof ImageView arrow) arrow.setColorFilter(muted);
        if (v instanceof ImageButton b) {
            b.setColorFilter(b.getId() == R.id.send ? onAccent : text);
            if (b.getId() == R.id.send) b.setBackground(shape(accent, 32, false));
            if (b.getId() == R.id.swap) b.setBackground(shape(surface, 24, true));
        }
        if (v instanceof ImageView i && v.getId() == R.id.cat) i.setImageBitmap(cat());
        // Drawer shortcuts use their outline for feedback instead of a filled ripple.
        if (v.isClickable() && (v instanceof Button || v instanceof ImageButton)
                && !tag.equals("shortcut")) {
            v.setForeground(
                    new RippleDrawable(
                            ColorStateList.valueOf((accent & 0xffffff) | 0x24000000),
                            null,
                            shape(Color.WHITE, 10, false)));
        }
        if (v.isClickable() && !(v instanceof EditText)) v.setFocusable(true);
        if (v instanceof ViewGroup g)
            for (int i = 0; i < g.getChildCount(); i++) paint(g.getChildAt(i));
    }

    // The header SVG geometry is shared by all chat themes.
    private Bitmap cat() {
        Bitmap bitmap = Bitmap.createBitmap(144, 144, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bitmap);
        c.scale(2.25f, 2.25f);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(accent);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M9.5 29.5 8 9.6c-.1-1.6 1.7-2.6 3-1.6l11.6 8.6a27 27 0 0 1 18.8 0L53"
                            + " 8c1.3-1 3.1 0 3 1.6l-1.5 19.9c2 3.3 3 6.9 3 10.6C57.5 51.3 46 58 32"
                            + " 58S6.5 51.3 6.5 40.1c0-3.7 1-7.3 3-10.6Z"),
                p);
        p.setColor(soft);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "m13 14.6 7.4 5.6a28 28 0 0 0-6.6 5.4Zm38 0-7.4 5.6a28 28 0 0 1 6.6 5.4Z"),
                p);
        for (float x : new float[] {22.5f, 41.5f}) {
            p.setColor(onAccent);
            c.drawOval(x - 3.6f, 31.6f, x + 3.6f, 40.4f, p);
            p.setColor(accent);
            c.drawCircle(x + 1.3f, 34.4f, 1.3f, p);
            p.setColor(onAccent);
            p.setAlpha(140);
            float y = x < 32 ? 15.5f : 48.5f;
            c.drawOval(y - 3.6f, 41.7f, y + 3.6f, 46.3f, p);
        }
        p.setColor(onAccent);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M29.6 41.8h4.8c.8 0 1.2.9.7 1.5l-2.4 2.3a1 1 0 0 1-1.4"
                                + " 0l-2.4-2.3c-.5-.6-.1-1.5.7-1.5Z"),
                p);
        p.setStrokeWidth(1.6f);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeCap(Paint.Cap.ROUND);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M32 46c0 2.4-1.8 3.8-4 3.8m4-3.8c0 2.4 1.8 3.8 4 3.8"),
                p);
        return bitmap;
    }
}
