using MaruiWindowsNative.Core.Services;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class PaneLayoutTests
{
    [Theory]
    [InlineData(398, false, false, false)]
    [InlineData(799, false, false, false)]
    [InlineData(800, true, false, false)]
    [InlineData(1063, true, false, false)]
    [InlineData(1064, true, true, false)]
    [InlineData(1404, true, true, true)]
    public void ShrinkingAndRestoringSplitKeepsSpaceForEachChat(int width, bool split, bool left, bool right)
    {
        Assert.Equal(new PaneLayout(split, left, right), PaneLayout.Measure(width, true, true));
    }

    [Theory]
    [InlineData(899, true, false, false)]
    [InlineData(900, true, true, false)]
    [InlineData(900, false, true, true)]
    [InlineData(1004, true, true, true)]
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
            prefs.FontSize = 15;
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
