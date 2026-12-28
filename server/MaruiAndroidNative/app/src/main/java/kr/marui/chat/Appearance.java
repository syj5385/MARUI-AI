package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.content.*;
import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.util.TypedValue;
import android.view.*;
import android.widget.*;

import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsControllerCompat;

import org.json.*;

import java.nio.charset.StandardCharsets;
import java.util.*;

final class Appearance {
    static final String DEFAULT_LIGHT = "linen-sage";
    static final String DEFAULT_DARK = "linen-sage-dark";
    static final String PURE_WHITE_ACCENT_KEY = "marui-pure-white-accent";
    static final String PURE_WHITE_DEFAULT_ACCENT = "#1F2937";
    static final String[][] PURE_WHITE_ACCENTS = {
        {"#1F2937", "차콜"},
        {"#2563EB", "블루"},
        {"#2F6F4E", "그린"},
        {"#0D9488", "틸"},
        {"#6D4AFF", "바이올렛"},
        {"#DB2777", "로즈"},
        {"#D97706", "앰버"},
        {"#DC2626", "레드"},
    };

    static String normalizeHex(String raw) {
        if (raw == null) return "";
        String s = raw.trim().toUpperCase(Locale.ROOT);
        if (s.startsWith("#")) s = s.substring(1);
        if (s.length() != 6) return "";
        for (int i = 0; i < 6; i++) {
            char ch = s.charAt(i);
            boolean hex = (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'F');
            if (!hex) return "";
        }
        return "#" + s;
    }

    String pureWhiteAccent() {
        String saved = normalizeHex(prefs.getString(PURE_WHITE_ACCENT_KEY, ""));
        return saved.isEmpty() ? PURE_WHITE_DEFAULT_ACCENT : saved;
    }

    void setPureWhiteAccent(String hex) {
        String normalized = normalizeHex(hex);
        if (normalized.isEmpty()) return;
        prefs.edit().putString(PURE_WHITE_ACCENT_KEY, normalized).apply();
    }

    private static final Map<String, String> LEGACY = new HashMap<>();

    static {
        LEGACY.put("botanical-terracotta", "linen-sage");
        LEGACY.put("nordic-amber", "denim-ochre");
        LEGACY.put("matcha-plum", "oat-rose-clay");
        LEGACY.put("coastal-coral", "mist-terracotta");
        LEGACY.put("lavender-sage", "pearl-mauve");
        LEGACY.put("midnight-amber", "linen-sage-dark");
        LEGACY.put("forest-copper", "fog-eucalyptus-dark");
        LEGACY.put("espresso-rose", "sand-rose-dark");
        LEGACY.put("obsidian-cyan", "denim-ochre-dark");
        LEGACY.put("claude", "linen-sage");
        LEGACY.put("claude-dark", "linen-sage-dark");
        LEGACY.put("ocean", "mist-terracotta");
        LEGACY.put("forest", "linen-sage");
        LEGACY.put("lavender", "pearl-mauve");
        LEGACY.put("rose", "sand-rose-dark");
        LEGACY.put("mono", "denim-ochre");
        LEGACY.put("midnight", "linen-sage-dark");
        LEGACY.put("warm-paper", "linen-sage");
        LEGACY.put("soft-lavender", "pearl-mauve");
        LEGACY.put("mono-stone", "denim-ochre");
        LEGACY.put("matcha-sage", "linen-sage");
        LEGACY.put("nordic-mist", "denim-ochre");
        LEGACY.put("blush-peach", "mist-terracotta");
        LEGACY.put("butter-cream", "paper-indigo");
        LEGACY.put("ocean-mint", "mist-terracotta");
        LEGACY.put("sakura-milk", "pearl-mauve");
        LEGACY.put("apricot-sunset", "linen-sage");
        LEGACY.put("sand-olive", "oat-rose-clay");
        LEGACY.put("indigo-linen", "paper-indigo");
        LEGACY.put("cloud-ice", "mist-terracotta");
        LEGACY.put("white-cobalt", "paper-indigo");
        LEGACY.put("white-emerald", "linen-sage");
        LEGACY.put("white-violet", "pearl-mauve");
        LEGACY.put("white-raspberry", "oat-rose-clay");
        LEGACY.put("white-tangerine", "linen-sage");
        LEGACY.put("white-lagoon", "mist-terracotta");
        LEGACY.put("charcoal-ink", "linen-sage-dark");
        LEGACY.put("midnight-slate", "denim-ochre-dark");
        LEGACY.put("espresso-dark", "sand-rose-dark");
        LEGACY.put("forest-night", "fog-eucalyptus-dark");
        LEGACY.put("velvet-plum", "denim-ochre-dark");
        LEGACY.put("obsidian-oled", "denim-ochre-dark");
        LEGACY.put("rosewood-amber", "sand-rose-dark");
    }

    final Context app;
    final SharedPreferences prefs;
    final JSONObject labels;
    String themeId = DEFAULT_LIGHT;
    String themeName = "린넨 · 더스티 블루 · 세이지";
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

    int chatChrome, chatSend, chatSendContrast;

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

    Appearance(Context a) {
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
        themeName = str(t, "name", "린넨 · 더스티 블루 · 세이지");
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

        if ("pure-white".equals(themeId)) {
            String custom = normalizeHex(prefs.getString(PURE_WHITE_ACCENT_KEY, ""));
            if (!custom.isEmpty()) {
                primary = Color.parseColor(custom);
                double lum = androidx.core.graphics.ColorUtils.calculateLuminance(primary);
                primaryContrast = lum > 0.52 ? Color.parseColor("#111827") : Color.WHITE;
                primarySoft = androidx.core.graphics.ColorUtils.blendARGB(primary, Color.WHITE, 0.88f);
            }
        }

        chatChrome = colorOr(t, "chatChrome", bgBase);
        chatSend = colorOr(t, "chatSend", primary);
        chatSendContrast = colorOr(t, "chatSendContrast", primaryContrast);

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

    int colorOr(JSONObject palette, String key, int fallback) {
        return palette.has(key) ? color(palette, key) : fallback;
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
        window(w, bgBase);
    }

    void window(Window w, int statusColor) {
        w.getDecorView().setBackgroundColor(bgBase);
        w.setStatusBarColor(statusColor);
        w.setNavigationBarColor(bgBase);
        WindowInsetsControllerCompat c = WindowCompat.getInsetsController(w, w.getDecorView());
        c.setAppearanceLightStatusBars(!dark);
        c.setAppearanceLightNavigationBars(!dark);
    }

    void dialogWindow(Window w, boolean fullscreen) {
        if (fullscreen) {
            window(w);
            return;
        }
        w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        w.getDecorView().setBackgroundColor(Color.TRANSPARENT);
        WindowInsetsControllerCompat c = WindowCompat.getInsetsController(w, w.getDecorView());
        c.setAppearanceLightStatusBars(!dark);
        c.setAppearanceLightNavigationBars(!dark);
    }

    GradientDrawable pill(int fill, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(999));
        if (strokeColor != 0) d.setStroke(Math.max(1, dp(1)), strokeColor);
        return d;
    }

    GradientDrawable bubbleShape(int fill, boolean stroke) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        float r = dp(16), sm = dp(4);
        d.setCornerRadii(new float[] {r, r, r, r, sm, sm, r, r});
        if (stroke) d.setStroke(Math.max(1, dp(1)), border);
        return d;
    }

    GradientDrawable topRounded(int fill, int radius, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        float r = dp(radius);
        d.setCornerRadii(new float[] {r, r, r, r, 0, 0, 0, 0});
        if (strokeColor != 0) d.setStroke(Math.max(1, dp(1)), strokeColor);
        return d;
    }

    void paint(View v) {
        if (v instanceof android.webkit.WebView || v instanceof androidx.media3.ui.PlayerView)
            return;
        String tag = String.valueOf(v.getTag());
        switch (tag) {
            case "bg" -> v.setBackgroundColor(bgBase);
            case "chat-chrome" -> v.setBackgroundColor(chatChrome);
            case "surface" -> v.setBackgroundColor(bgSurface);
            case "sheet" -> v.setBackground(topRounded(bgSurface, 22, border));
            case "dialog-card" -> v.setBackground(shape(bgSurface, 20, true));
            case "subtle" -> v.setBackground(shape(bgSubtle, 12, true));
            case "line" -> v.setBackgroundColor(border);
            case "primary" -> v.setBackground(shape(primary, 12, false));
            case "btn-outline" -> v.setBackground(strokeShape(bgSurface, 12, border));
            case "speech", "badge-sec" -> v.setBackground(pill(secondarySoft, 0));
            case "badge-pri" -> v.setBackground(pill(primarySoft, 0));
            case "badge-danger" -> v.setBackground(pill(dangerSoft, 0));
            case "pill" -> v.setBackground(pill(bgSubtle, border));
            case "pill-surface" -> v.setBackground(pill(bgSurface, border));
            case "pill-sec" -> v.setBackground(pill(secondarySoft, secondary));
            case "mascot-box" -> {
                GradientDrawable d = new GradientDrawable();
                d.setColor(primarySoft);
                d.setCornerRadius(dp(24));
                d.setStroke(Math.max(2, dp(2)), border);
                v.setBackground(d);
            }
            case "secondary-soft" -> v.setBackground(strokeShape(secondarySoft, 12, border));
            case "memory-card" -> v.setBackground(accentLeftCard(bgSurface, secondary, 12));
            case "danger-btn" -> v.setBackground(strokeShape(dangerSoft, 12, danger));
            case "chat-outline" -> v.setBackground(shape(Color.TRANSPARENT, 16, true));
            case "card", "card-list" -> v.setBackground(shape(bgSurface, 16, true));
            case "composer" -> v.setBackground(shape(bgSurface, 20, true));
            case "field" ->
                    v.setBackground(v.getId() == R.id.prompt ? null : shape(bgBase, 12, true));
            case "effect", "active" -> v.setBackground(shape(primarySoft, 12, false));
        }
        if (v instanceof TextView t) {
            boolean small = tag.equals("small") || tag.equals("section-label");
            t.setTextColor(
                    tag.equals("primary")
                            ? primaryContrast
                            : tag.equals("danger") || tag.equals("danger-btn") || tag.equals("badge-danger")
                                    ? danger
                                    : tag.equals("speech")
                                                    || tag.equals("secondary-soft")
                                                    || tag.equals("badge-sec")
                                                    || tag.equals("pill-sec")
                                            ? secondarySoftReadable
                                            : tag.equals("badge-pri")
                                                    ? approvalEmphasis
                                                    : small || tag.equals("muted")
                                                            ? textMuted
                                                            : tag.equals("action")
                                                                    ? primary
                                                                    : textMain);
            t.setLinkTextColor(primary);
            t.setHintTextColor(textMuted);
            t.setTextSize(
                    TypedValue.COMPLEX_UNIT_SP,
                    switch (tag) {
                        case "title" -> font * 1.32f;
                        case "heading" -> font * 1.08f;
                        case "section-label" -> Math.max(12f, font * .76f);
                        case "badge-pri", "badge-sec", "badge-danger" -> Math.max(11f, font * .72f);
                        case "pill", "pill-surface", "pill-sec" -> Math.max(12f, font * .78f);
                        case "small", "speech" -> font * .8f;
                        case "action" -> font * .93f;
                        default -> font;
                    });
            if (!tag.equals("font-sample")
                    && t.getTypeface() != Typeface.MONOSPACE
                    && !(t.getTransformationMethod()
                            instanceof android.text.method.PasswordTransformationMethod)) {
                boolean bold =
                        tag.equals("heading")
                                || tag.equals("title")
                                || tag.equals("section-label")
                                || tag.equals("badge-pri")
                                || tag.equals("badge-sec")
                                || tag.equals("badge-danger")
                                || tag.equals("primary")
                                || tag.equals("danger-btn")
                                || tag.equals("pill-sec");
                int style =
                        bold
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
                if (!tag.equals("primary")
                        && !tag.equals("secondary-soft")
                        && !tag.equals("danger-btn")
                        && !tag.equals("btn-outline")
                        && !tag.equals("pill")
                        && !tag.equals("pill-surface")
                        && !tag.equals("pill-sec")) t.setBackground(null);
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
                    label.setTextColor(primary);
                    label.setCompoundDrawableTintList(ColorStateList.valueOf(primary));
                    label.setForeground(null);
                    label.setBackground(strokeShape(Color.TRANSPARENT, 12, primary));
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
            b.setColorFilter(b.getId() == R.id.send ? chatSendContrast : textMain);
            if (b.getId() == R.id.send) b.setBackground(pill(chatSend, 0));
            if (b.getId() == R.id.swap) b.setBackground(shape(bgSurface, 24, true));
        }
        if (v instanceof ImageView i && (v.getId() == R.id.cat || v.getId() == R.id.homeCat)) {
            i.setImageResource(R.drawable.marui_logo_cat);
            int tint = v.getId() == R.id.homeCat ? approvalEmphasis : readable(primary, bgBase, textMain);
            i.setColorFilter(tint, PorterDuff.Mode.SRC_IN);
        }
        if (v.getId() == R.id.attach || v.getId() == R.id.plan || v.getId() == R.id.model)
            v.setBackground(null);
        if (v.isClickable() && (v instanceof Button || v instanceof ImageButton)) {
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
}
