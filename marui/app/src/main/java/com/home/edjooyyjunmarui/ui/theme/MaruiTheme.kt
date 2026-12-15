package com.home.edjooyyjunmarui.ui.theme

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable

enum class MaruiThemeId(
    val id: String,
    val displayName: String,
    val subtitle: String,
    val isDark: Boolean
) {
    PURE_WHITE("pure_white", "Pure White", "깔끔한 화이트 · 에메랄드 포인트", false),
    WARM_LINEN("warm_linen", "Warm Linen", "따뜻한 리넨 · 올리브 포인트", false),
    SOFT_PASTEL("soft_pastel", "Soft Pastel", "부드러운 파스텔 · 민트 포인트", false),
    PURE_BLACK("pure_black", "Pure Black", "미니멀 블랙 · 모노크롬 화이트", true),
    BLACK_ELECTRIC("black_electric", "Black Electric", "딥 블랙 · 네온 민트 포인트", true),
    IOS_LIGHT("ios_light", "iOS Light", "밝은 시스템 · 선명한 컬러", false),
    IOS_DARK("ios_dark", "iOS Dark", "다크 시스템 · 생생한 그린", true);

    companion object {
        fun fromId(id: String?): MaruiThemeId =
            entries.firstOrNull { it.id == id } ?: IOS_DARK
    }
}

data class MaruiPalette(
    val isDark: Boolean,
    val background: Int,
    val surface: Int,
    val surfaceVariant: Int,
    val surfaceActive: Int,
    val border: Int,
    val borderActive: Int,
    val textPrimary: Int,
    val textSecondary: Int,
    val textMuted: Int,
    val smartHomeAccent: Int,
    val smartHomeAccentSoft: Int,
    val assistantAccent: Int,
    val assistantAccentSoft: Int,
    val monitorAccent: Int,
    val monitorAccentSoft: Int,
    val danger: Int,
    val chipSelectedBg: Int,
    val chipSelectedText: Int,
    val chipUnselectedBg: Int,
    val chipUnselectedText: Int
)

object MaruiThemeConfig {
    @Volatile
    var customAccentColor: Int? = null
}

data class AccentColorPreset(
    val name: String,
    val color: Int? // null = theme default
)

val MARUI_ACCENT_PRESETS: List<AccentColorPreset> = listOf(
    AccentColorPreset("기본", null),
    AccentColorPreset("블루", 0xFF2563EB.toInt()),
    AccentColorPreset("스카이", 0xFF0EA5E9.toInt()),
    AccentColorPreset("인디고", 0xFF4F46E5.toInt()),
    AccentColorPreset("바이올렛", 0xFF7C3AED.toInt()),
    AccentColorPreset("로즈", 0xFFE11D48.toInt()),
    AccentColorPreset("코랄", 0xFFF97316.toInt()),
    AccentColorPreset("앰버", 0xFFD97706.toInt()),
    AccentColorPreset("에메랄드", 0xFF10B981.toInt()),
    AccentColorPreset("티얼", 0xFF0D9488.toInt()),
    AccentColorPreset("슬레이트", 0xFF64748B.toInt()),
    AccentColorPreset("화이트", 0xFFF8FAFC.toInt())
)

fun paletteFor(themeId: MaruiThemeId): MaruiPalette {
    val base = basePaletteFor(themeId)
    val custom = MaruiThemeConfig.customAccentColor ?: return base
    val softAlpha = if (base.isDark) 0.18f else 0.11f
    val activeTintRatio = if (base.isDark) 0.16f else 0.08f
    return base.copy(
        borderActive = custom,
        surfaceActive = blendColor(base.surface, custom, activeTintRatio),
        smartHomeAccent = custom,
        smartHomeAccentSoft = withAlpha(custom, softAlpha),
        assistantAccent = custom,
        assistantAccentSoft = withAlpha(custom, softAlpha),
        monitorAccent = custom,
        monitorAccentSoft = withAlpha(custom, softAlpha),
        chipSelectedBg = custom,
        chipSelectedText = contrastTextFor(custom)
    )
}

private fun basePaletteFor(themeId: MaruiThemeId): MaruiPalette = when (themeId) {
    MaruiThemeId.PURE_WHITE -> MaruiPalette(
        isDark = false,
        background = 0xFFF7F9FB.toInt(),
        surface = 0xFFFFFFFF.toInt(),
        surfaceVariant = 0xFFEEF2F6.toInt(),
        surfaceActive = 0xFFECFDF5.toInt(),
        border = 0xFFE2E8F0.toInt(),
        borderActive = 0xFF059669.toInt(),
        textPrimary = 0xFF0F172A.toInt(),
        textSecondary = 0xFF475569.toInt(),
        textMuted = 0xFF64748B.toInt(),
        smartHomeAccent = 0xFF047857.toInt(),
        smartHomeAccentSoft = 0x1A047857,
        assistantAccent = 0xFF2563EB.toInt(),
        assistantAccentSoft = 0x1A2563EB,
        monitorAccent = 0xFFB45309.toInt(),
        monitorAccentSoft = 0x1AB45309,
        danger = 0xFFDC2626.toInt(),
        chipSelectedBg = 0xFF047857.toInt(),
        chipSelectedText = 0xFFFFFFFF.toInt(),
        chipUnselectedBg = 0xFFEEF2F6.toInt(),
        chipUnselectedText = 0xFF334155.toInt()
    )

    MaruiThemeId.WARM_LINEN -> MaruiPalette(
        isDark = false,
        background = 0xFFF5F1E8.toInt(),
        surface = 0xFFFCFBF7.toInt(),
        surfaceVariant = 0xFFEBE4D7.toInt(),
        surfaceActive = 0xFFEDF4EE.toInt(),
        border = 0xFFE0D7C6.toInt(),
        borderActive = 0xFF3A6B4C.toInt(),
        textPrimary = 0xFF262018.toInt(),
        textSecondary = 0xFF63594C.toInt(),
        textMuted = 0xFF837868.toInt(),
        smartHomeAccent = 0xFF3A6B4C.toInt(),
        smartHomeAccentSoft = 0x1A3A6B4C,
        assistantAccent = 0xFF6E56CF.toInt(),
        assistantAccentSoft = 0x1A6E56CF,
        monitorAccent = 0xFFA66022.toInt(),
        monitorAccentSoft = 0x1AA66022,
        danger = 0xFFC83E37.toInt(),
        chipSelectedBg = 0xFF3A6B4C.toInt(),
        chipSelectedText = 0xFFFFFFFF.toInt(),
        chipUnselectedBg = 0xFFEBE4D7.toInt(),
        chipUnselectedText = 0xFF4B4236.toInt()
    )

    MaruiThemeId.SOFT_PASTEL -> MaruiPalette(
        isDark = false,
        background = 0xFFF0F4FA.toInt(),
        surface = 0xFFFFFFFF.toInt(),
        surfaceVariant = 0xFFE7ECF8.toInt(),
        surfaceActive = 0xFFE6F7F4.toInt(),
        border = 0xFFD8E1F0.toInt(),
        borderActive = 0xFF0D8272.toInt(),
        textPrimary = 0xFF1A2238.toInt(),
        textSecondary = 0xFF525E7A.toInt(),
        textMuted = 0xFF74819E.toInt(),
        smartHomeAccent = 0xFF0D8272.toInt(),
        smartHomeAccentSoft = 0x1A0D8272,
        assistantAccent = 0xFF6D4AFF.toInt(),
        assistantAccentSoft = 0x1A6D4AFF,
        monitorAccent = 0xFFA85D14.toInt(),
        monitorAccentSoft = 0x1AA85D14,
        danger = 0xFFDC2626.toInt(),
        chipSelectedBg = 0xFF0D8272.toInt(),
        chipSelectedText = 0xFFFFFFFF.toInt(),
        chipUnselectedBg = 0xFFE7ECF8.toInt(),
        chipUnselectedText = 0xFF3A4664.toInt()
    )

    MaruiThemeId.PURE_BLACK -> MaruiPalette(
        isDark = true,
        background = 0xFF000000.toInt(),
        surface = 0xFF121212.toInt(),
        surfaceVariant = 0xFF1F1F1F.toInt(),
        surfaceActive = 0xFF222222.toInt(),
        border = 0xFF2B2B2B.toInt(),
        borderActive = 0xFFFFFFFF.toInt(),
        textPrimary = 0xFFFFFFFF.toInt(),
        textSecondary = 0xFFA3A3A3.toInt(),
        textMuted = 0xFF737373.toInt(),
        smartHomeAccent = 0xFFFFFFFF.toInt(),
        smartHomeAccentSoft = 0x1FFFFFFF,
        assistantAccent = 0xFFE5E5E5.toInt(),
        assistantAccentSoft = 0x1FE5E5E5,
        monitorAccent = 0xFFD4D4D4.toInt(),
        monitorAccentSoft = 0x1FD4D4D4,
        danger = 0xFFEF4444.toInt(),
        chipSelectedBg = 0xFFFFFFFF.toInt(),
        chipSelectedText = 0xFF000000.toInt(),
        chipUnselectedBg = 0xFF1C1C1C.toInt(),
        chipUnselectedText = 0xFFB3B3B3.toInt()
    )

    MaruiThemeId.BLACK_ELECTRIC -> MaruiPalette(
        isDark = true,
        background = 0xFF000000.toInt(),
        surface = 0xFF121215.toInt(),
        surfaceVariant = 0xFF1D1E24.toInt(),
        surfaceActive = 0xFF0F2620.toInt(),
        border = 0xFF262830.toInt(),
        borderActive = 0xFF34D399.toInt(),
        textPrimary = 0xFFFFFFFF.toInt(),
        textSecondary = 0xFF9CA3AF.toInt(),
        textMuted = 0xFF6B7280.toInt(),
        smartHomeAccent = 0xFF34D399.toInt(),
        smartHomeAccentSoft = 0x2434D399,
        assistantAccent = 0xFF60A5FA.toInt(),
        assistantAccentSoft = 0x2460A5FA,
        monitorAccent = 0xFFFBBF24.toInt(),
        monitorAccentSoft = 0x24FBBF24,
        danger = 0xFFF87171.toInt(),
        chipSelectedBg = 0xFF34D399.toInt(),
        chipSelectedText = 0xFF041A13.toInt(),
        chipUnselectedBg = 0xFF1B1C22.toInt(),
        chipUnselectedText = 0xFFD1D5DB.toInt()
    )

    MaruiThemeId.IOS_LIGHT -> MaruiPalette(
        isDark = false,
        background = 0xFFF2F2F7.toInt(),
        surface = 0xFFFFFFFF.toInt(),
        surfaceVariant = 0xFFEFEFF4.toInt(),
        surfaceActive = 0xFFEBF9EE.toInt(),
        border = 0xFFE5E5EA.toInt(),
        borderActive = 0xFF248A3D.toInt(),
        textPrimary = 0xFF000000.toInt(),
        textSecondary = 0xFF55555A.toInt(),
        textMuted = 0xFF8E8E93.toInt(),
        smartHomeAccent = 0xFF248A3D.toInt(),
        smartHomeAccentSoft = 0x1A248A3D,
        assistantAccent = 0xFF007AFF.toInt(),
        assistantAccentSoft = 0x1A007AFF,
        monitorAccent = 0xFFC97000.toInt(),
        monitorAccentSoft = 0x1AC97000,
        danger = 0xFFFF3B30.toInt(),
        chipSelectedBg = 0xFF248A3D.toInt(),
        chipSelectedText = 0xFFFFFFFF.toInt(),
        chipUnselectedBg = 0xFFE5E5EA.toInt(),
        chipUnselectedText = 0xFF3A3A3C.toInt()
    )

    MaruiThemeId.IOS_DARK -> MaruiPalette(
        isDark = true,
        background = 0xFF000000.toInt(),
        surface = 0xFF1C1C1E.toInt(),
        surfaceVariant = 0xFF2C2C2E.toInt(),
        surfaceActive = 0xFF15291B.toInt(),
        border = 0xFF2C2C2E.toInt(),
        borderActive = 0xFF30D158.toInt(),
        textPrimary = 0xFFFFFFFF.toInt(),
        textSecondary = 0xFF98989F.toInt(),
        textMuted = 0xFF636366.toInt(),
        smartHomeAccent = 0xFF30D158.toInt(),
        smartHomeAccentSoft = 0x2630D158,
        assistantAccent = 0xFF0A84FF.toInt(),
        assistantAccentSoft = 0x260A84FF,
        monitorAccent = 0xFFFF9F0A.toInt(),
        monitorAccentSoft = 0x26FF9F0A,
        danger = 0xFFFF453A.toInt(),
        chipSelectedBg = 0xFF30D158.toInt(),
        chipSelectedText = 0xFF031A0A.toInt(),
        chipUnselectedBg = 0xFF1C1C1E.toInt(),
        chipUnselectedText = 0xFFD1D1D6.toInt()
    )
}

fun Context.dp(value: Float): Int = (value * resources.displayMetrics.density).toInt()

fun Context.roundedBox(
    fillColor: Int,
    strokeColor: Int? = null,
    strokeWidthDp: Float = 1f,
    radiusDp: Float = 20f
): GradientDrawable = GradientDrawable().apply {
    shape = GradientDrawable.RECTANGLE
    cornerRadius = valueToPx(radiusDp)
    setColor(fillColor)
    if (strokeColor != null) {
        setStroke(dp(strokeWidthDp).coerceAtLeast(1), strokeColor)
    }
}

fun Context.circleBox(
    fillColor: Int,
    strokeColor: Int? = null,
    strokeWidthDp: Float = 1f
): GradientDrawable = GradientDrawable().apply {
    shape = GradientDrawable.OVAL
    setColor(fillColor)
    if (strokeColor != null) {
        setStroke(dp(strokeWidthDp).coerceAtLeast(1), strokeColor)
    }
}

fun withAlpha(color: Int, alphaFraction: Float): Int {
    val alpha = (alphaFraction.coerceIn(0f, 1f) * 255).toInt()
    return Color.argb(alpha, Color.red(color), Color.green(color), Color.blue(color))
}

fun blendColor(base: Int, overlay: Int, ratio: Float): Int {
    val r = ratio.coerceIn(0f, 1f)
    val inv = 1f - r
    val red = (Color.red(base) * inv + Color.red(overlay) * r).toInt().coerceIn(0, 255)
    val green = (Color.green(base) * inv + Color.green(overlay) * r).toInt().coerceIn(0, 255)
    val blue = (Color.blue(base) * inv + Color.blue(overlay) * r).toInt().coerceIn(0, 255)
    return Color.rgb(red, green, blue)
}

fun contrastTextFor(bgColor: Int): Int {
    val luminance = (0.299 * Color.red(bgColor) + 0.587 * Color.green(bgColor) + 0.114 * Color.blue(bgColor)) / 255.0
    return if (luminance > 0.62) 0xFF0D0D0F.toInt() else Color.WHITE
}

private fun Context.valueToPx(dpVal: Float): Float = dpVal * resources.displayMetrics.density
