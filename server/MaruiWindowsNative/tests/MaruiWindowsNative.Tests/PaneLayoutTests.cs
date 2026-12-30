using MaruiWindowsNative.Core.Services;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class PaneLayoutTests
{
    [Fact]
    public void HeaderFollowsTravelAndReversesBeforeReachingTheTop()
    {
        double hidden = 0, position = 0;
        foreach (var (delta, expected) in new[] { (13,13), (13,26), (26,52), (300,52), (-13,39), (-39,0) })
        {
            position += delta;
            hidden = PaneLayout.HiddenHeader(hidden, delta, position, 52);
            Assert.Equal((double)expected, hidden);
        }
        Assert.Equal(0d, PaneLayout.HiddenHeader(52, -10, 0, 52));
    }

    [Fact]
    public void RestoreUsesAvailableDisplaysAndKeepsCaptionReachable()
    {
        var primary = new RectD(0, 0, 1280, 760);
        var secondary = new RectD(-1600, 0, 1600, 900);
        var saved = new RectD(-1500, 40, 1000, 700);
        Assert.Equal(saved, TrayAnchorCalculator.RestoreWindow(saved, new[] { primary, secondary }, primary));
        Assert.Equal(new RectD(140, 30, 1000, 700), TrayAnchorCalculator.RestoreWindow(saved, new[] { primary }, primary));
        Assert.Equal(primary, TrayAnchorCalculator.RestoreWindow(new RectD(10, -10, 1920, 1080), new[] { primary }, primary));
    }

    [Theory]
    [InlineData(550, 800, 550)]
    [InlineData(550, 450, 320)]
    [InlineData(650, 960, 650)]
    [InlineData(800, 900, 320)]
    public void OverlayFollowsAndroidAspectRatio(int width, int height, int expected) =>
        Assert.Equal(expected, PaneLayout.OverlayWidth(width, height));

    [Theory]
    [InlineData(368, true, 100, 296)]
    [InlineData(368, true, 80, 236.8)]
    [InlineData(1200, true, 100, 704)]
    [InlineData(1200, false, 80, 620.8)]
    [InlineData(0, true, 100, 0)]
    public void CardWidthUsesTheVisibleColumnAfterBothGutters(double available, bool topic, int percent, double expected)
    {
        Assert.Equal(expected, PaneLayout.CardWidth(available, 776, topic, percent), 3);
    }

    [Theory]
    [InlineData(398, false, false, false)]
    [InlineData(799, false, false, false)]
    [InlineData(800, true, false, false)]
    [InlineData(1139, true, false, false)]
    [InlineData(1183, true, false, true)]
    [InlineData(1184, true, true, false)]
    [InlineData(1524, true, true, true)]
    public void ShrinkingAndRestoringSplitKeepsSpaceForEachChat(int width, bool split, bool left, bool right)
    {
        Assert.Equal(new PaneLayout(split, left, right), PaneLayout.Measure(width, true, true));
    }

    [Theory]
    [InlineData(899, true, false, false)]
    [InlineData(900, true, true, false)]
    [InlineData(900, false, true, true)]
    [InlineData(1139, true, true, true)]
    public void CalendarOverlaysOnlyWhenNeeded(int width, bool drawer, bool left, bool right)
    {
        Assert.Equal(new PaneLayout(false, left, right), PaneLayout.Measure(width, false, drawer));
    }

    [Fact]
    public void CustomChipBackgroundAndFontSurviveRestartsAndThemeSwitches()
    {
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var prefs = new LocalPreferences(root.FullName);
            Assert.Equal(16, prefs.FontSize);
            Assert.Equal("#F4F5F7", prefs.ChipColor);
            prefs.ChipColor = "abcd01";
            prefs.FontSize = 12;
            Assert.Equal(14, prefs.FontSize);
            prefs.CardFontSize = 24;
            prefs.CardWidthPercent = 40;
            Assert.Equal(24, prefs.CardFontSize);
            Assert.Equal(40, prefs.CardWidthPercent);
            prefs.SetGlobal("marui-chat-card-font", null);
            prefs.FontSize = 15;
            Assert.Equal(15, prefs.CardFontSize);
            prefs.ThemeId = "white-cobalt-pure";
            var restored = new LocalPreferences(root.FullName);
            Assert.Equal("#ABCD01", restored.ChipColor);
            Assert.Equal(15, restored.FontSize);
            restored.ChipColor = "bad";
            Assert.Equal("#F4F5F7", restored.ChipColor);
        }
        finally { root.Delete(true); }
    }
}
