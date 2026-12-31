using System.Globalization;
using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Assets;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Theme;

public readonly record struct RgbColor(byte R, byte G, byte B, byte A = 255)
{
    public string ToHex() => $"#{R:X2}{G:X2}{B:X2}";

    public static RgbColor Parse(string hex, RgbColor? fallback = null)
    {
        var norm = ThemeCatalog.NormalizeHex(hex);
        if (string.IsNullOrEmpty(norm)) return fallback ?? new RgbColor(31, 41, 55);
        byte r = byte.Parse(norm.AsSpan(1, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        byte g = byte.Parse(norm.AsSpan(3, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        byte b = byte.Parse(norm.AsSpan(5, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        return new RgbColor(r, g, b);
    }

    public RgbColor WithAlpha(byte alpha) => new(R, G, B, alpha);
}

public sealed record ThemeDefinition(
    string Id,
    string Name,
    string NameKo,
    string Description,
    bool IsDark,
    RgbColor BgBase,
    RgbColor BgSurface,
    RgbColor BgSubtle,
    RgbColor TextMain,
    RgbColor TextMuted,
    RgbColor Border,
    RgbColor Primary,
    RgbColor PrimaryContrast,
    RgbColor PrimarySoft,
    RgbColor Secondary,
    RgbColor SecondaryContrast,
    RgbColor SecondarySoft,
    RgbColor Danger,
    RgbColor DangerSoft,
    RgbColor ChatChrome,
    RgbColor ChatSend,
    RgbColor ChatSendContrast);

public sealed record ResolvedTheme(
    string Id,
    string Name,
    string NameKo,
    string Description,
    bool IsDark,
    RgbColor BgBase,
    RgbColor BgSurface,
    RgbColor BgSubtle,
    RgbColor TextMain,
    RgbColor TextMuted,
    RgbColor Border,
    RgbColor Primary,
    RgbColor PrimaryContrast,
    RgbColor PrimarySoft,
    RgbColor Secondary,
    RgbColor SecondaryContrast,
    RgbColor SecondarySoft,
    RgbColor Danger,
    RgbColor DangerSoft,
    RgbColor ChatChrome,
    RgbColor ChatSend,
    RgbColor ChatSendContrast,
    RgbColor ApprovalAction,
    RgbColor ApprovalSecondary,
    RgbColor ApprovalEmphasis,
    RgbColor SecondaryReadable,
    RgbColor SecondarySoftReadable)
{
    public RgbColor ChipInk => Id == ThemeCatalog.DefaultThemeId ? ApprovalEmphasis : SecondarySoftReadable;

    public RgbColor InputOutline
    {
        get
        {
            for (int step = 0; step <= 100; step += 2)
            {
                var candidate = ThemeCatalog.Blend(Border, TextMain, step / 100.0);
                if (ThemeCatalog.CalculateContrast(candidate, BgSurface) >= 3 &&
                    ThemeCatalog.CalculateContrast(candidate, BgBase) >= 3) return candidate;
            }
            return TextMain;
        }
    }

    public JsonObject ToCardThemeMessage(string fontFamily, int cardFontPx, bool compact = true) => Obj(
        "compact", compact,
        "colors", Obj("bg", BgBase.ToHex(), "surface", BgSurface.ToHex(), "text", TextMain.ToHex(),
            "muted", TextMuted.ToHex(), "border", InputOutline.ToHex(), "accent", Primary.ToHex(),
            "accentFg", PrimaryContrast.ToHex(), "accentSoft", PrimarySoft.ToHex(),
            "secondary", Secondary.ToHex(), "secondarySoft", SecondarySoft.ToHex(), "danger", Danger.ToHex(), "userBubble", BgSubtle.ToHex()),
        "font", fontFamily switch {
            "Pretendard" => "MaruiPretendard, Pretendard, sans-serif",
            "Noto Sans KR" => "MaruiNoto, 'Noto Sans KR', sans-serif",
            "나눔고딕" => "MaruiNanum, NanumGothic, sans-serif",
            _ => "system-ui, sans-serif"
        },
        "size", $"{cardFontPx}px", "customSize", true,
        "type", "marui-card-theme",
        "mode", IsDark ? "dark" : "light",
        "bg", BgBase.ToHex(),
        "surface", BgSurface.ToHex(),
        "subtle", BgSubtle.ToHex(),
        "text", TextMain.ToHex(),
        "muted", TextMuted.ToHex(),
        "border", Border.ToHex(),
        "accent", Primary.ToHex(),
        "onAccent", PrimaryContrast.ToHex(),
        "soft", PrimarySoft.ToHex(),
        "secondary", Secondary.ToHex(),
        "danger", Danger.ToHex(),
        "fontFamily", fontFamily,
        "fontSize", cardFontPx);
}

public sealed class ThemeCatalog
{
    public const string DefaultThemeId = "pure-white";
    public const string PureWhiteDefaultAccent = "#1F2937";

    public static readonly (string Hex, string Label)[] PureWhiteAccents =
    {
        ("#1F2937", "차콜"),
        ("#2563EB", "블루"),
        ("#2F6F4E", "그린"),
        ("#0D9488", "틸"),
        ("#6D4AFF", "바이올렛"),
        ("#DB2777", "로즈"),
        ("#D97706", "앰버"),
        ("#DC2626", "레드"),
    };

    public static readonly string[] FontOptions =
    {
        "시스템 글꼴",
        "Pretendard",
        "Noto Sans KR",
        "나눔고딕"
    };

    public IReadOnlyList<ThemeDefinition> Themes { get; }

    public ThemeCatalog(string? themesJson = null)
    {
        var root = ParseObject(themesJson ?? EmbeddedAssets.ThemesJson);
        var list = new List<ThemeDefinition>();
        foreach (var item in Rows(root, "themes"))
        {
            var tokens = Child(item, "tokens");
            var bgBase = RgbColor.Parse(Str(tokens, "bgBase", "#FFFFFF"));
            var primary = RgbColor.Parse(Str(tokens, "primary", "#1F2937"));
            var primaryContrast = RgbColor.Parse(Str(tokens, "primaryContrast", "#FFFFFF"));
            list.Add(new ThemeDefinition(
                Id: Str(item, "id", DefaultThemeId),
                Name: Str(item, "name", "Pure White"),
                NameKo: Str(item, "nameKo", Str(item, "name", "퓨어 화이트")),
                Description: Str(item, "description"),
                IsDark: Bool(item, "isDark"),
                BgBase: bgBase,
                BgSurface: RgbColor.Parse(Str(tokens, "bgSurface", "#FFFFFF")),
                BgSubtle: RgbColor.Parse(Str(tokens, "bgSubtle", "#F4F5F7")),
                TextMain: RgbColor.Parse(Str(tokens, "textMain", "#111827")),
                TextMuted: RgbColor.Parse(Str(tokens, "textMuted", "#5B6472")),
                Border: RgbColor.Parse(Str(tokens, "border", "#E5E7EB")),
                Primary: primary,
                PrimaryContrast: primaryContrast,
                PrimarySoft: RgbColor.Parse(Str(tokens, "primarySoft", "#F1F3F5")),
                Secondary: RgbColor.Parse(Str(tokens, "secondary", "#2563EB")),
                SecondaryContrast: RgbColor.Parse(Str(tokens, "secondaryContrast", "#FFFFFF")),
                SecondarySoft: RgbColor.Parse(Str(tokens, "secondarySoft", "#EFF6FF")),
                Danger: RgbColor.Parse(Str(tokens, "danger", "#DC2626")),
                DangerSoft: RgbColor.Parse(Str(tokens, "dangerSoft", "#FEF2F2")),
                ChatChrome: tokens.ContainsKey("chatChrome") ? RgbColor.Parse(Str(tokens, "chatChrome")) : bgBase,
                ChatSend: tokens.ContainsKey("chatSend") ? RgbColor.Parse(Str(tokens, "chatSend")) : primary,
                ChatSendContrast: tokens.ContainsKey("chatSendContrast") ? RgbColor.Parse(Str(tokens, "chatSendContrast")) : primaryContrast
            ));
        }
        Themes = list;
    }

    public ResolvedTheme Resolve(string? themeId, string? pureWhiteAccent = null)
    {
        var def = Themes.FirstOrDefault(t => t.Id == themeId)
            ?? Themes.FirstOrDefault(t => t.Id == DefaultThemeId)
            ?? Themes[0];

        var primary = def.Primary;
        var primaryContrast = def.PrimaryContrast;
        var primarySoft = def.PrimarySoft;
        var chatSend = def.ChatSend;
        var chatSendContrast = def.ChatSendContrast;

        if (def.Id == DefaultThemeId)
        {
            var custom = NormalizeHex(pureWhiteAccent);
            if (!string.IsNullOrEmpty(custom) && !string.Equals(custom, PureWhiteDefaultAccent, StringComparison.OrdinalIgnoreCase))
            {
                primary = RgbColor.Parse(custom);
                double lum = CalculateLuminance(primary);
                primaryContrast = lum > 0.18 ? RgbColor.Parse("#111827") : new RgbColor(255, 255, 255);
                primarySoft = Blend(primary, new RgbColor(255, 255, 255), 0.88);
                chatSend = primary;
                chatSendContrast = primaryContrast;
            }
        }

        return new ResolvedTheme(
            Id: def.Id,
            Name: def.Name,
            NameKo: def.NameKo,
            Description: def.Description,
            IsDark: def.IsDark,
            BgBase: def.BgBase,
            BgSurface: def.BgSurface,
            BgSubtle: def.BgSubtle,
            TextMain: def.TextMain,
            TextMuted: def.TextMuted,
            Border: def.Border,
            Primary: primary,
            PrimaryContrast: primaryContrast,
            PrimarySoft: primarySoft,
            Secondary: def.Secondary,
            SecondaryContrast: def.SecondaryContrast,
            SecondarySoft: def.SecondarySoft,
            Danger: def.Danger,
            DangerSoft: def.DangerSoft,
            ChatChrome: def.ChatChrome,
            ChatSend: chatSend,
            ChatSendContrast: chatSendContrast,
            ApprovalAction: Readable(primary, def.BgSurface, def.TextMain),
            ApprovalSecondary: Readable(def.TextMuted, def.BgSurface, def.TextMain),
            ApprovalEmphasis: Readable(primary, primarySoft, def.TextMain),
            SecondaryReadable: Readable(def.Secondary, def.BgSurface, def.TextMain),
            SecondarySoftReadable: Readable(def.Secondary, def.SecondarySoft, def.TextMain)
        );
    }

    public static string NormalizeHex(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return "";
        var s = raw.Trim().ToUpperInvariant();
        if (s.StartsWith('#')) s = s[1..];
        if (s.Length != 6) return "";
        foreach (char ch in s)
        {
            bool hex = (ch >= '0' && ch <= '9') || (ch >= 'A' && ch <= 'F');
            if (!hex) return "";
        }
        return "#" + s;
    }

    public static double CalculateLuminance(RgbColor c)
    {
        static double Linear(byte ch)
        {
            double s = ch / 255.0;
            return s <= 0.03928 ? s / 12.92 : Math.Pow((s + 0.055) / 1.055, 2.4);
        }
        return 0.2126 * Linear(c.R) + 0.7152 * Linear(c.G) + 0.0722 * Linear(c.B);
    }

    public static RgbColor ContrastingInk(RgbColor background)
    {
        var white = new RgbColor(255, 255, 255);
        var black = new RgbColor(0, 0, 0);
        return CalculateContrast(white, background) >= CalculateContrast(black, background) ? white : black;
    }

    public static double CalculateContrast(RgbColor a, RgbColor b)
    {
        double l1 = CalculateLuminance(a);
        double l2 = CalculateLuminance(b);
        double lighter = Math.Max(l1, l2);
        double darker = Math.Min(l1, l2);
        return (lighter + 0.05) / (darker + 0.05);
    }

    public static RgbColor Blend(RgbColor from, RgbColor to, double ratio)
    {
        ratio = Math.Clamp(ratio, 0.0, 1.0);
        double inv = 1.0 - ratio;
        byte r = (byte)Math.Round(from.R * inv + to.R * ratio);
        byte g = (byte)Math.Round(from.G * inv + to.G * ratio);
        byte b = (byte)Math.Round(from.B * inv + to.B * ratio);
        return new RgbColor(r, g, b);
    }

    public static RgbColor Readable(RgbColor foreground, RgbColor background, RgbColor ink)
    {
        for (int step = 0; step <= 100; step += 2)
        {
            var candidate = Blend(foreground, ink, step / 100.0);
            if (CalculateContrast(candidate, background) >= 4.55)
                return candidate;
        }
        return ink;
    }
}
