using System.Windows;
using System.Windows.Media;
using MaruiWindowsNative.Core.Services;
using MaruiWindowsNative.Core.Theme;

namespace MaruiWindowsNative.App.Platform;

public sealed class ThemeManager
{
    public ThemeCatalog Catalog { get; } = new();
    public LocalPreferences Prefs { get; }
    public ResolvedTheme Current { get; private set; }
    public FontFamily CurrentFont { get; private set; } = new("Segoe UI");

    public event Action? ThemeChanged;

    public ThemeManager(LocalPreferences prefs)
    {
        Prefs = prefs;
        Current = Catalog.Resolve(prefs.ThemeId, prefs.PureWhiteAccent);
        CurrentFont = ResolveFontFamily(prefs.FontFamily);
    }

    public void ReloadAndApply()
    {
        Current = Catalog.Resolve(Prefs.ThemeId, Prefs.PureWhiteAccent);
        CurrentFont = ResolveFontFamily(Prefs.FontFamily);
        ApplyToResources(Application.Current?.Resources);
        ThemeChanged?.Invoke();
    }

    public void SetTheme(string themeId, string? pureWhiteAccent = null)
    {
        Prefs.ThemeId = themeId;
        if (!string.IsNullOrWhiteSpace(pureWhiteAccent))
            Prefs.PureWhiteAccent = pureWhiteAccent;
        ReloadAndApply();
    }

    public void SetFontFamily(string family)
    {
        Prefs.FontFamily = family;
        ReloadAndApply();
    }

    public void SetFontSize(int size)
    {
        Prefs.FontSize = size;
        ReloadAndApply();
    }

    public void SetCardSettings(int cardFontSize, int cardWidthPercent, string chatStyle)
    {
        Prefs.CardFontSize = cardFontSize;
        Prefs.CardWidthPercent = cardWidthPercent;
        Prefs.ChatStyle = chatStyle;
        ReloadAndApply();
    }

    public static Color ToWpfColor(RgbColor c) => Color.FromArgb(c.A, c.R, c.G, c.B);

    public static SolidColorBrush ToBrush(RgbColor c)
    {
        var b = new SolidColorBrush(ToWpfColor(c));
        b.Freeze();
        return b;
    }

    public static FontFamily ResolveFontFamily(string name)
    {
        var fontDir = Path.Combine(AppContext.BaseDirectory, "Assets", "Fonts");
        return name switch
        {
            "Pretendard" => File.Exists(Path.Combine(fontDir, "pretendard.ttf"))
                ? new FontFamily(new Uri(fontDir + Path.DirectorySeparatorChar), "./#Pretendard")
                : new FontFamily("pack://application:,,,/Assets/Fonts/#Pretendard"),
            "Noto Sans KR" => File.Exists(Path.Combine(fontDir, "noto_sans_kr.ttf"))
                ? new FontFamily(new Uri(fontDir + Path.DirectorySeparatorChar), "./#Noto Sans KR")
                : new FontFamily("pack://application:,,,/Assets/Fonts/#Noto Sans KR"),
            "나눔고딕" => File.Exists(Path.Combine(fontDir, "nanum_regular.ttf"))
                ? new FontFamily(new Uri(fontDir + Path.DirectorySeparatorChar), "./#NanumGothic")
                : new FontFamily("pack://application:,,,/Assets/Fonts/#NanumGothic"),
            _ => new FontFamily("Malgun Gothic, Segoe UI")
        };
    }

    public void ApplyToResources(ResourceDictionary? res)
    {
        if (res is null) return;
        var t = Current;
        res["BgBaseBrush"] = ToBrush(t.BgBase);
        res["BgSurfaceBrush"] = ToBrush(t.BgSurface);
        res["BgSubtleBrush"] = ToBrush(t.BgSubtle);
        res["TextMainBrush"] = ToBrush(t.TextMain);
        res["TextMutedBrush"] = ToBrush(t.TextMuted);
        res["BorderBrush"] = ToBrush(t.Border);
        res["PrimaryBrush"] = ToBrush(t.Primary);
        res["PrimaryContrastBrush"] = ToBrush(t.PrimaryContrast);
        res["PrimarySoftBrush"] = ToBrush(t.PrimarySoft);
        res["SecondaryBrush"] = ToBrush(t.Secondary);
        res["SecondaryContrastBrush"] = ToBrush(t.SecondaryContrast);
        res["SecondarySoftBrush"] = ToBrush(t.SecondarySoft);
        res["SecondaryReadableBrush"] = ToBrush(t.SecondarySoftReadable);
        res["DangerBrush"] = ToBrush(t.Danger);
        res["DangerSoftBrush"] = ToBrush(t.DangerSoft);
        res["ChatChromeBrush"] = ToBrush(t.ChatChrome);
        res["ChatSendBrush"] = ToBrush(t.ChatSend);
        res["ChatSendContrastBrush"] = ToBrush(t.ChatSendContrast);
        res["ChipInkBrush"] = ToBrush(t.ChipInk);
        res["ApprovalActionBrush"] = ToBrush(t.ApprovalAction);
        res["ApprovalEmphasisBrush"] = ToBrush(t.ApprovalEmphasis);
        res["AppFontFamily"] = CurrentFont;
        res["AppFontSize"] = (double)Prefs.FontSize;
        res["AppSmallFontSize"] = Math.Max(11.0, Prefs.FontSize * 0.82);
        res["AppHeadingFontSize"] = Prefs.FontSize * 1.12;
        res["AppTitleFontSize"] = Prefs.FontSize * 1.3;
    }
}
