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
import java.util.*;

final class Appearance {
    static final String DEFAULT_LIGHT = "botanical-terracotta";
    static final String DEFAULT_DARK = "midnight-amber";

    private static final Map<String, String> LEGACY = new HashMap<>();

    static {
        LEGACY.put("claude", "botanical-terracotta");
        LEGACY.put("claude-dark", "midnight-amber");
        LEGACY.put("ocean", "coastal-coral");
        LEGACY.put("forest", "botanical-terracotta");
        LEGACY.put("lavender", "lavender-sage");
        LEGACY.put("rose", "espresso-rose");
        LEGACY.put("mono", "nordic-amber");
        LEGACY.put("midnight", "midnight-amber");
        LEGACY.put("warm-paper", "botanical-terracotta");
        LEGACY.put("soft-lavender", "lavender-sage");
        LEGACY.put("mono-stone", "nordic-amber");
        LEGACY.put("matcha-sage", "botanical-terracotta");
        LEGACY.put("nordic-mist", "nordic-amber");
        LEGACY.put("blush-peach", "coastal-coral");
        LEGACY.put("butter-cream", "paper-indigo");
        LEGACY.put("ocean-mint", "coastal-coral");
        LEGACY.put("sakura-milk", "lavender-sage");
        LEGACY.put("apricot-sunset", "botanical-terracotta");
        LEGACY.put("sand-olive", "matcha-plum");
        LEGACY.put("indigo-linen", "paper-indigo");
        LEGACY.put("cloud-ice", "coastal-coral");
        LEGACY.put("white-cobalt", "paper-indigo");
        LEGACY.put("white-emerald", "botanical-terracotta");
        LEGACY.put("white-violet", "lavender-sage");
        LEGACY.put("white-raspberry", "matcha-plum");
        LEGACY.put("white-tangerine", "botanical-terracotta");
        LEGACY.put("white-lagoon", "coastal-coral");
        LEGACY.put("charcoal-ink", "midnight-amber");
        LEGACY.put("midnight-slate", "obsidian-cyan");
        LEGACY.put("espresso-dark", "espresso-rose");
        LEGACY.put("forest-night", "forest-copper");
        LEGACY.put("velvet-plum", "obsidian-cyan");
        LEGACY.put("obsidian-oled", "obsidian-cyan");
        LEGACY.put("rosewood-amber", "espresso-rose");
    }

    final MainActivity app;
    final SharedPreferences prefs;
    final JSONObject labels;
    String themeId = DEFAULT_LIGHT;
    String themeName = "보태니컬 테라코타";
    String themeDescription = "";

    // 14 Multi-Hue semantic color tokens (Single Source of Truth: themes.json)
    int bgBase,
            bgSurface,
            bgSubtle,
            textMain,
            textMuted,
            border,
            primary,
            primaryContrast,
            primarySoft,
            secondary,
            secondaryContrast,
            secondarySoft,
            danger,
            dangerSoft;

    // WCAG-verified contrast helpers & existing aliases
    int approvalAction, approvalSecondary, approvalEmphasis, secondaryReadable, secondarySoftReadable;
    int bg,
            surface,
            text,
            muted,
            accent,
            onAccent,
            soft,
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

    static String normalizeThemeId(String id) {
        if (id == null || id.isEmpty() || id.equals("auto")) return "auto";
        String mapped = LEGACY.get(id);
        return mapped != null ? mapped : id;
    }

    void load() {
        String next = prefs.getString("marui-font-family", FONTS[0]);
        if (!next.equals(family)) {
            family = next;
            face = family(Math.max(0, Arrays.asList(FONTS).indexOf(next)));
        }
        String rawId = prefs.getString("marui-chat-theme", "auto");
        String id = normalizeThemeId(rawId);
        if (!rawId.equals(id)) {
            prefs.edit().putString("marui-chat-theme", id).apply();
        }
        boolean night =
                (app.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                        == Configuration.UI_MODE_NIGHT_YES;
        if (id.equals("auto")) id = night ? DEFAULT_DARK : DEFAULT_LIGHT;
        JSONObject t = arr(labels, "themes").optJSONObject(0);
        for (JSONObject p : rows(labels, "themes")) if (id.equals(str(p, "id"))) t = p;

        themeId = str(t, "id", DEFAULT_LIGHT);
        themeName = str(t, "name", "보태니컬 테라코타");
        themeDescription = str(t, "description", "");
        dark = t.optBoolean("isDark", "dark".equals(str(t, "mode")));

        bgBase = color(t, "bgBase");
        bgSurface = color(t, "bgSurface");
        bgSubtle = color(t, "bgSubtle");
        textMain = color(t, "textMain");
        textMuted = color(t, "textMuted");
        border = color(t, "border");
        primary = color(t, "primary");
        primaryContrast = color(t, "primaryContrast");
        primarySoft = color(t, "primarySoft");
        secondary = color(t, "secondary");
        secondaryContrast = color(t, "secondaryContrast");
        secondarySoft = color(t, "secondarySoft");
        danger = color(t, "danger");
        dangerSoft = color(t, "dangerSoft");

        // Keep legacy aliases strictly bound to the 14 Multi-Hue tokens
        bg = bgBase;
        surface = bgSurface;
        text = textMain;
        muted = textMuted;
        accent = primary;
        onAccent = primaryContrast;
        soft = primarySoft;
        bubble = bgSubtle;
        red = danger;

        approvalAction = readable(primary, bgSurface, textMain);
        approvalSecondary = readable(textMuted, bgSurface, textMain);
        approvalEmphasis = readable(primary, primarySoft, textMain);
        secondaryReadable = readable(secondary, bgSurface, textMain);
        secondarySoftReadable = readable(secondary, secondarySoft, textMain);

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

    GradientDrawable strokeShape(int fill, int radius, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radius));
        d.setStroke(Math.max(1, dp(1)), strokeColor);
        return d;
    }

    LayerDrawable accentLeftCard(int fill, int accentColor, int radius) {
        GradientDrawable outer = shape(fill, radius, true);
        GradientDrawable bar = new GradientDrawable();
        bar.setColor(accentColor);
        bar.setCornerRadii(new float[] {dp(radius), dp(radius), 0, 0, 0, 0, dp(radius), dp(radius)});
        LayerDrawable layer = new LayerDrawable(new Drawable[] {outer, bar});
        layer.setLayerWidth(1, dp(4));
        layer.setLayerGravity(1, Gravity.START | Gravity.FILL_VERTICAL);
        return layer;
    }

    void window(Window w) {
        w.getDecorView().setBackgroundColor(bgBase);
        w.setStatusBarColor(bgBase);
        w.setNavigationBarColor(bgBase);
        WindowInsetsControllerCompat c = WindowCompat.getInsetsController(w, w.getDecorView());
        c.setAppearanceLightStatusBars(!dark);
        c.setAppearanceLightNavigationBars(!dark);
    }

    void paint(View v) {
        if (v instanceof android.webkit.WebView || v instanceof androidx.media3.ui.PlayerView)
            return;
        String tag = String.valueOf(v.getTag());
        switch (tag) {
            case "bg" -> v.setBackgroundColor(bgBase);
            case "surface" -> v.setBackgroundColor(bgSurface);
            case "subtle" -> v.setBackground(shape(bgSubtle, 12, true));
            case "line" -> v.setBackgroundColor(border);
            case "primary" -> v.setBackground(shape(primary, 12, false));
            case "speech" -> v.setBackground(strokeShape(secondarySoft, 999, border));
            case "secondary-soft" -> v.setBackground(strokeShape(secondarySoft, 12, border));
            case "memory-card" -> v.setBackground(accentLeftCard(bgSurface, secondary, 12));
            case "danger-btn" -> v.setBackground(strokeShape(dangerSoft, 12, danger));
            case "card" -> v.setBackground(shape(bgSurface, 16, true));
            case "composer" -> v.setBackground(shape(bgSurface, 20, true));
            case "field" ->
                    v.setBackground(v.getId() == R.id.prompt ? null : shape(bgBase, 12, true));
            case "effect", "active" -> v.setBackground(shape(primarySoft, 12, false));
        }
        if (v instanceof TextView t) {
            boolean small = tag.equals("small");
            t.setTextColor(
                    tag.equals("primary")
                            ? primaryContrast
                            : tag.equals("danger") || tag.equals("danger-btn")
                                    ? danger
                                    : tag.equals("speech") || tag.equals("secondary-soft")
                                            ? secondarySoftReadable
                                            : small || tag.equals("muted")
                                                    ? textMuted
                                                    : tag.equals("action") ? primary : textMain);
            t.setLinkTextColor(primary);
            t.setHintTextColor(textMuted);
            t.setTextSize(
                    TypedValue.COMPLEX_UNIT_SP,
                    switch (tag) {
                        case "title" -> font * 1.65f;
                        case "heading" -> font * 1.22f;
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
                t.setTypeface(face, style);
            }
            if (t instanceof Switch sw) {
                int[][] states = {{android.R.attr.state_checked}, {}};
                sw.setTrackTintList(new ColorStateList(states, new int[] {primary, bgSubtle}));
                sw.setThumbTintList(
                        new ColorStateList(
                                states, new int[] {primaryContrast, dark ? textMain : bgSurface}));
            } else if (t instanceof CompoundButton cb)
                cb.setButtonTintList(ColorStateList.valueOf(primary));
            if (t instanceof Button && !(t instanceof CompoundButton)) {
                t.setStateListAnimator(null);
                if (!tag.equals("primary") && !tag.equals("danger-btn")) t.setBackground(null);
            }
        }
        if (v instanceof Dropdown menu) menu.decorate(this);
        if (v instanceof TextView label) {
            switch (tag) {
                case "drawer-settings" -> {
                    label.setTextColor(textMain);
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(textMain));
                }
                case "secondary" -> label.setTextColor(approvalSecondary);
                case "decision" -> label.setTextColor(approvalAction);
                case "shortcut" -> {
                    label.setTextColor(approvalAction);
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(approvalAction));
                    GradientDrawable outline = shape(Color.TRANSPARENT, 12, false);
                    int[][] states = {
                        {android.R.attr.state_pressed},
                        {android.R.attr.state_focused},
                        {android.R.attr.state_hovered},
                        {}
                    };
                    outline.setStroke(
                            Math.max(1, dp(1)),
                            new ColorStateList(
                                    states, new int[] {primary, primary, primary, border}));
                    label.setBackground(outline);
                }
                case "effect" -> {
                    label.setTextColor(approvalEmphasis);
                    label.setBackground(shape(primarySoft, 12, false));
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(approvalEmphasis));
                }
            }
        }
        if (v instanceof SeekBar bar) {
            bar.setProgressTintList(ColorStateList.valueOf(primary));
            bar.setThumbTintList(ColorStateList.valueOf(primary));
        }
        if (v.getId() == R.id.chevron && v instanceof ImageView arrow)
            arrow.setColorFilter(textMuted);
        if (v instanceof ImageButton b) {
            b.setColorFilter(b.getId() == R.id.send ? primaryContrast : textMain);
            if (b.getId() == R.id.send) b.setBackground(shape(primary, 32, false));
            if (b.getId() == R.id.swap) b.setBackground(shape(bgSurface, 24, true));
        }
        if (v instanceof ImageView i && v.getId() == R.id.cat) i.setImageBitmap(cat());
        // Drawer shortcuts use their outline for feedback instead of a filled ripple.
        if (v.isClickable() && (v instanceof Button || v instanceof ImageButton)
                && !tag.equals("shortcut")) {
            v.setForeground(
                    new RippleDrawable(
                            ColorStateList.valueOf((primary & 0xffffff) | 0x24000000),
                            null,
                            shape(Color.WHITE, 12, false)));
        }
        if (v.isClickable() && !(v instanceof EditText)) v.setFocusable(true);
        if (v instanceof ViewGroup g)
            for (int i = 0; i < g.getChildCount(); i++) paint(g.getChildAt(i));
    }

    // Multi-Hue cat mascot (primary body + secondary ears/nose/cheeks/mouth + primaryContrast eyes).
    Bitmap cat() {
        Bitmap bitmap = Bitmap.createBitmap(144, 144, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bitmap);
        c.scale(2.25f, 2.25f);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(primary);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M9.5 29.5 8 9.6c-.1-1.6 1.7-2.6 3-1.6l11.6 8.6a27 27 0 0 1 18.8 0L53"
                            + " 8c1.3-1 3.1 0 3 1.6l-1.5 19.9c2 3.3 3 6.9 3 10.6C57.5 51.3 46 58 32"
                            + " 58S6.5 51.3 6.5 40.1c0-3.7 1-7.3 3-10.6Z"),
                p);
        p.setColor(secondary);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "m13 14.6 7.4 5.6a28 28 0 0 0-6.6 5.4Zm38 0-7.4 5.6a28 28 0 0 1 6.6 5.4Z"),
                p);
        for (float x : new float[] {22.5f, 41.5f}) {
            p.setColor(primaryContrast);
            c.drawOval(x - 3.6f, 31.6f, x + 3.6f, 40.4f, p);
            p.setColor(primary);
            c.drawCircle(x + 1.3f, 34.4f, 1.3f, p);
            p.setColor(secondary);
            p.setAlpha(155);
            float y = x < 32 ? 15.5f : 48.5f;
            c.drawOval(y - 3.6f, 41.7f, y + 3.6f, 46.3f, p);
            p.setAlpha(255);
        }
        p.setColor(secondary);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M29.6 41.8h4.8c.8 0 1.2.9.7 1.5l-2.4 2.3a1 1 0 0 1-1.4"
                                + " 0l-2.4-2.3c-.5-.6-.1-1.5.7-1.5Z"),
                p);
        p.setStrokeWidth(1.8f);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeCap(Paint.Cap.ROUND);
        c.drawPath(
                PathParser.createPathFromPathData(
                        "M32 46c0 2.4-1.8 3.8-4 3.8m4-3.8c0 2.4 1.8 3.8 4 3.8"),
                p);
        return bitmap;
    }
}
