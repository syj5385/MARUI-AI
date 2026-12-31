using MaruiWindowsNative.Core.Services;
using Xunit;

namespace MaruiWindowsNative.Tests;

public sealed class MarkdownSelectionTests
{
    private static string All(object item) => item switch
    {
        InlineRun run => run.Text,
        CodeBlockModel code => code.Code,
        _ => "\n"
    };

    [Fact]
    public void ClippedRunsKeepOnlySelectedCharactersAndTheirOwnFormatting()
    {
        var blocks = MarkdownDocumentParser.Parse("앞 **가나다** 뒤\n\n[같음](https://one.test) [같음](https://two.test)");
        Assert.Equal("**나다**\n\n[같음](https://two.test)", MarkdownSelection.Format(blocks, x => x switch
        {
            InlineRun { Bold:true } => "나다",
            InlineRun { LinkUrl:"https://two.test" } => "같음",
            _ => ""
        }));
    }

    [Fact]
    public void NestedBlocksAndBackticksRemainMarkdown()
    {
        const string md = "## 안내\n\n> 설명\n\n1. *첫째*\n2. 둘째";
        Assert.Equal(md, MarkdownSelection.Format(MarkdownDocumentParser.Parse(md), All));
        var source = "~~~~cs\nvar s = \"\u0060\u0060\u0060\";\n~~~~";
        var fence = new string((char)96,4);
        Assert.Equal(source.Replace("~~~~",fence), MarkdownSelection.Format(MarkdownDocumentParser.Parse(source), All));
    }

    [Fact]
    public void PartialTableDoesNotCopyUnselectedCells()
    {
        var blocks = MarkdownDocumentParser.Parse("| a | b |\n| --- | ---: |\n| first | second |");
        Assert.Equal("second",MarkdownSelection.Format(blocks, x => x is InlineRun { Text:"second" } ? "second" : ""));
        Assert.Equal("|  |  |\n| --- | ---: |\n| first | second |",
            MarkdownSelection.Format(blocks, x => x is InlineRun { Text:"first" or "second" } ? All(x) : ""));
    }
}
