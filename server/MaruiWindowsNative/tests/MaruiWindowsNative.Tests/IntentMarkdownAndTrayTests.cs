using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Services;
using Xunit;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Tests;

public sealed class IntentMarkdownAndTrayTests
{
    [Fact]
    public void IntentTimelineGrouperGroupsFollowUpsAndRespectsDismissedFailures()
    {
        var t1 = Obj("turn_id", "turn_1", "status", "completed",
            "input", Obj("content", "오늘 일정 알려줘"),
            "intent_chip", Obj("title", "오늘 일정", "icon", "calendar", "keywords", new[] { "일정", "오늘" }));
        var t2 = Obj("turn_id", "turn_2", "status", "completed", "intent_parent", "turn_1",
            "input", Obj("content", "내일 일정도"));
        var t3 = Obj("turn_id", "turn_3", "status", "failed",
            "input", Obj("content", "실패 요청"));

        var groups = IntentTimelineGrouper.GroupTurns(new[] { t1, t2, t3 }, new HashSet<string> { "turn_3" });
        Assert.Single(groups);
        Assert.Equal("오늘 일정", groups[0].Title);
        Assert.Equal("▦", groups[0].IconSymbol);
        Assert.Equal(2, groups[0].Keywords.Count);
        Assert.Single(groups[0].FollowUps);
        Assert.Equal("turn_2", Str(groups[0].FollowUps[0], "turn_id"));
    }

    [Fact]
    public void BuildEditChipPayloadTrimsAndOmitsBlankKeywords()
    {
        var payload = IntentTimelineGrouper.BuildEditChipPayload("  새 제목  ", new[] { " 키1 ", " ", "키2" });
        Assert.Equal("새 제목", Str(payload, "title"));
        Assert.Equal(new[] { "키1", "키2" }, Strings(payload, "keywords"));
    }

    [Fact]
    public void ChipValidationCountsUnicodeScalarsAndRejectsInvalidEdits()
    {
        var title = new string('가', 39) + "😀";
        var keyword = new string('나', 15) + "😀";
        Assert.Equal(title, Str(IntentTimelineGrouper.BuildEditChipPayload(title, new[] { keyword }), "title"));
        Assert.Throws<ArgumentException>(() => IntentTimelineGrouper.BuildEditChipPayload(" ", Array.Empty<string>()));
        Assert.Throws<ArgumentException>(() => IntentTimelineGrouper.BuildEditChipPayload(title + "가", Array.Empty<string>()));
        Assert.Throws<ArgumentException>(() => IntentTimelineGrouper.BuildEditChipPayload(title, new[] { keyword + "나" }));
        Assert.Throws<ArgumentException>(() => IntentTimelineGrouper.BuildEditChipPayload(title, new[] { "가", " 가 " }));
        Assert.Throws<ArgumentException>(() => IntentTimelineGrouper.BuildEditChipPayload(title, new[] { "가", "나", "다" }));
    }

    [Fact]
    public void MarkdownParserParsesHeadingsTablesAndCodeBlocks()
    {
        var md = "# 제목\n\n| 항목 | 금액 |\n| :--- | ---: |\n| 커피 | 4,500원 |\n\n```csharp\nConsole.WriteLine(1);\n```";
        var blocks = MarkdownDocumentParser.Parse(md);
        Assert.Contains(blocks, b => b is HeadingBlockModel { Level: 1 });
        var table = Assert.IsType<TableBlockModel>(blocks.First(b => b is TableBlockModel));
        Assert.Equal(2, table.Rows.Count);
        Assert.Equal(TableColumnAlign.Right, table.Alignments[1]);
        var code = Assert.IsType<CodeBlockModel>(blocks.First(b => b is CodeBlockModel));
        Assert.Equal("csharp", code.Language);
    }

    [Fact]
    public void TrayAnchorCalculatorPlacesPopupBottomDirectlyAboveTrayIcon()
    {
        var workArea = new RectD(0, 0, 1920, 1040);
        var trayIcon = new RectD(1780, 1042, 24, 36);
        double popupW = 240;
        double popupH = 220;

        var pos = TrayAnchorCalculator.ComputePopupTopLeft(trayIcon, popupW, popupH, workArea, verticalGap: 6, edgeMargin: 8);

        // Bottom of popup must sit above the tray icon (and within workArea.Bottom - edgeMargin)
        Assert.True(pos.Y + popupH <= trayIcon.Top);
        Assert.True(pos.X >= workArea.Left + 8);
        Assert.True(pos.X + popupW <= workArea.Right - 8);
    }

    [Fact]
    public void TrayAnchorCalculatorFallsBackBelowIconWhenTaskbarIsAtTop()
    {
        var workArea = new RectD(0, 40, 1920, 1040);
        var trayIcon = new RectD(1780, 4, 24, 32);
        var pos = TrayAnchorCalculator.ComputePopupTopLeft(trayIcon, 240, 220, workArea, verticalGap: 6, edgeMargin: 8);
        Assert.True(pos.Y >= trayIcon.Bottom);
    }

    [Fact]
    public void ImageDiskCacheStoresReadsAndClearsBytes()
    {
        var dir = Path.Combine(Path.GetTempPath(), "marui_cache_test_" + Guid.NewGuid().ToString("N"));
        try
        {
            var cache = new ImageDiskCache(dir);
            var payload = new byte[] { 1, 2, 3, 4, 5 };
            cache.Write(ImageDiskCache.BucketThumbs, "/img/1", payload, 1024);
            Assert.Equal(payload, cache.Read(ImageDiskCache.BucketThumbs, "/img/1"));
            cache.ClearAll();
            Assert.Null(cache.Read(ImageDiskCache.BucketThumbs, "/img/1"));
        }
        finally
        {
            if (Directory.Exists(dir)) Directory.Delete(dir, recursive: true);
        }
    }
}
