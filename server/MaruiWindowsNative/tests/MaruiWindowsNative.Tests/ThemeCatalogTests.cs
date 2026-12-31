using MaruiWindowsNative.Core.Theme;
using Xunit;

namespace MaruiWindowsNative.Tests;

public sealed class ThemeCatalogTests
{
    [Fact]
    public void LoadsAllElevenWhiteThemesWithPureWhiteDefault()
    {
        var catalog = new ThemeCatalog();
        Assert.Equal(11, catalog.Themes.Count);
        Assert.Equal("pure-white", catalog.Themes[0].Id);
        Assert.Contains(catalog.Themes, t => t.Id == "white-mono-ink");
        Assert.Contains(catalog.Themes, t => t.Id == "white-ocean-terracotta");
    }

    [Fact]
    public void HighlightedDaysHaveReadableInkAcrossThemesAndCustomAccents()
    {
        var catalog = new ThemeCatalog();
        foreach (var theme in catalog.Themes.Select(t => catalog.Resolve(t.Id))
            .Concat(new[] {catalog.Resolve("pure-white","#102540"), catalog.Resolve("pure-white","#FFED95")}))
        {
            foreach (var fill in new[] {theme.Primary,theme.PrimarySoft})
                Assert.True(ThemeCatalog.CalculateContrast(fill,ThemeCatalog.ContrastingInk(fill)) >= 4.5);
        }
        for (int i = 0; i <= 255; i++)
        {
            var grey = new RgbColor((byte)i,(byte)i,(byte)i);
            Assert.True(ThemeCatalog.CalculateContrast(grey,ThemeCatalog.ContrastingInk(grey)) >= 4.5);
        }
    }

    [Fact]
    public void UnknownThemeFallsBackToPureWhite()
    {
        var catalog = new ThemeCatalog();
        var resolved = catalog.Resolve("deleted-legacy-theme");
        Assert.Equal("pure-white", resolved.Id);
        Assert.Equal("#FFFFFF", resolved.BgBase.ToHex());
    }

    [Fact]
    public void ComposerAndCardsHaveReadableOutlinesAndMatchingThemeFields()
    {
        var catalog=new ThemeCatalog();
        foreach (var theme in catalog.Themes.Select(t=>catalog.Resolve(t.Id)))
        {
            Assert.True(ThemeCatalog.CalculateContrast(theme.InputOutline,theme.BgSurface)>=3);
            Assert.True(ThemeCatalog.CalculateContrast(theme.InputOutline,theme.BgBase)>=3);
            var message=theme.ToCardThemeMessage("Pretendard",17,false);
            Assert.Equal(theme.InputOutline.ToHex(),message["colors"]?["border"]?.ToString());
            Assert.Equal(theme.TextMain.ToHex(),message["colors"]?["text"]?.ToString());
            Assert.Equal("17px",message["size"]?.ToString());
            Assert.False(message["compact"]!.GetValue<bool>());
        }
    }

    [Fact]
    public void PureWhiteCustomAccentAppliesAndComputesReadableContrast()
    {
        var catalog = new ThemeCatalog();
        var blue = catalog.Resolve("pure-white", "#2563EB");
        Assert.Equal("#2563EB", blue.Primary.ToHex());
        Assert.Equal("#FFFFFF", blue.PrimaryContrast.ToHex());
        Assert.True(ThemeCatalog.CalculateContrast(blue.ApprovalAction, blue.BgSurface) >= 4.5);

        var cardMsg = blue.ToCardThemeMessage("Pretendard", 15);
        Assert.Equal("marui-card-theme", cardMsg["type"]?.ToString());
        Assert.Equal("#2563EB", cardMsg["accent"]?.ToString());
    }

    [Theory]
    [InlineData("#2563eb", "#2563EB")]
    [InlineData("0d9488", "#0D9488")]
    [InlineData("invalid", "")]
    [InlineData("#12345", "")]
    public void NormalizeHexValidatesSixDigitRgb(string raw, string expected)
    {
        Assert.Equal(expected, ThemeCatalog.NormalizeHex(raw));
    }
}
