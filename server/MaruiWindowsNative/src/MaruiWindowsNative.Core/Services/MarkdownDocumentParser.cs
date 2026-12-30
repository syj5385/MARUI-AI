using Markdig;
using Markdig.Extensions.Tables;
using Markdig.Syntax;
using Markdig.Syntax.Inlines;

namespace MaruiWindowsNative.Core.Services;

public abstract record MarkdownBlockModel;
public sealed record HeadingBlockModel(int Level, IReadOnlyList<InlineRun> Inlines) : MarkdownBlockModel;
public sealed record ParagraphBlockModel(IReadOnlyList<InlineRun> Inlines) : MarkdownBlockModel;
public sealed record CodeBlockModel(string Language, string Code) : MarkdownBlockModel;
public sealed record QuoteBlockModel(IReadOnlyList<MarkdownBlockModel> Children) : MarkdownBlockModel;
public sealed record ListBlockModel(bool Ordered, IReadOnlyList<IReadOnlyList<MarkdownBlockModel>> Items) : MarkdownBlockModel;
public sealed record ThematicBreakBlockModel() : MarkdownBlockModel;
public sealed record TableBlockModel(
    IReadOnlyList<TableColumnAlign> Alignments,
    IReadOnlyList<IReadOnlyList<IReadOnlyList<InlineRun>>> Rows,
    int HeaderRowCount) : MarkdownBlockModel;

public enum TableColumnAlign { Left, Center, Right }

public sealed record InlineRun(
    string Text,
    bool Bold = false,
    bool Italic = false,
    bool Strikethrough = false,
    bool Code = false,
    string? LinkUrl = null,
    bool LineBreak = false);

public static class MarkdownDocumentParser
{
    public const int MaxChars = 65_536;
    public const int MaxTableCells = 1_500;

    private static readonly MarkdownPipeline Pipeline = new MarkdownPipelineBuilder()
        .UsePipeTables()
        .UseEmphasisExtras()
        .UseAutoLinks()
        .UseTaskLists()
        .Build();

    public static IReadOnlyList<MarkdownBlockModel> Parse(string? markdown)
    {
        if (string.IsNullOrEmpty(markdown)) return Array.Empty<MarkdownBlockModel>();
        if (markdown.Length > MaxChars)
            return new MarkdownBlockModel[] { new ParagraphBlockModel(new[] { new InlineRun(markdown) }) };

        var doc = Markdown.Parse(markdown, Pipeline);
        int cellCount = 0;
        foreach (var table in doc.Descendants<Table>())
        {
            foreach (var row in table.OfType<TableRow>())
                cellCount += row.Count;
        }
        if (cellCount > MaxTableCells)
            return new MarkdownBlockModel[] { new ParagraphBlockModel(new[] { new InlineRun(markdown) }) };

        return ConvertContainer(doc);
    }

    private static List<MarkdownBlockModel> ConvertContainer(ContainerBlock container)
    {
        var list = new List<MarkdownBlockModel>();
        foreach (var block in container)
        {
            switch (block)
            {
                case HeadingBlock h:
                    list.Add(new HeadingBlockModel(h.Level, ExtractInlines(h.Inline)));
                    break;
                case ParagraphBlock p:
                    list.Add(new ParagraphBlockModel(ExtractInlines(p.Inline)));
                    break;
                case FencedCodeBlock fc:
                    list.Add(new CodeBlockModel(fc.Info ?? "", fc.Lines.ToString()));
                    break;
                case CodeBlock cb:
                    list.Add(new CodeBlockModel("", cb.Lines.ToString()));
                    break;
                case QuoteBlock qb:
                    list.Add(new QuoteBlockModel(ConvertContainer(qb)));
                    break;
                case ListBlock lb:
                    var items = new List<IReadOnlyList<MarkdownBlockModel>>();
                    foreach (var li in lb.OfType<ListItemBlock>())
                        items.Add(ConvertContainer(li));
                    list.Add(new ListBlockModel(lb.IsOrdered, items));
                    break;
                case ThematicBreakBlock:
                    list.Add(new ThematicBreakBlockModel());
                    break;
                case Table table:
                    list.Add(ConvertTable(table));
                    break;
                case LeafBlock leaf when leaf.Inline is not null:
                    list.Add(new ParagraphBlockModel(ExtractInlines(leaf.Inline)));
                    break;
            }
        }
        return list;
    }

    private static TableBlockModel ConvertTable(Table table)
    {
        var aligns = table.ColumnDefinitions
            .Select(c => c.Alignment switch
            {
                Markdig.Extensions.Tables.TableColumnAlign.Center => TableColumnAlign.Center,
                Markdig.Extensions.Tables.TableColumnAlign.Right => TableColumnAlign.Right,
                _ => TableColumnAlign.Left
            })
            .ToList();

        var rows = new List<IReadOnlyList<IReadOnlyList<InlineRun>>>();
        int headerRows = 0;
        foreach (var row in table.OfType<TableRow>())
        {
            if (row.IsHeader) headerRows++;
            var cells = new List<IReadOnlyList<InlineRun>>();
            foreach (var cell in row.OfType<TableCell>())
            {
                var runs = new List<InlineRun>();
                foreach (var child in cell)
                {
                    if (child is LeafBlock lb && lb.Inline is not null)
                    {
                        if (runs.Count > 0) runs.Add(new InlineRun("\n", LineBreak: true));
                        runs.AddRange(ExtractInlines(lb.Inline));
                    }
                }
                cells.Add(runs);
            }
            rows.Add(cells);
        }

        return new TableBlockModel(aligns, rows, headerRows);
    }

    private static List<InlineRun> ExtractInlines(ContainerInline? container)
    {
        var runs = new List<InlineRun>();
        if (container is null) return runs;
        WalkInline(container, runs, bold: false, italic: false, strike: false, linkUrl: null);
        return runs;
    }

    private static void WalkInline(
        Inline? inline,
        List<InlineRun> runs,
        bool bold,
        bool italic,
        bool strike,
        string? linkUrl)
    {
        while (inline is not null)
        {
            switch (inline)
            {
                case LiteralInline lit:
                    runs.Add(new InlineRun(lit.Content.ToString(), bold, italic, strike, false, linkUrl));
                    break;
                case CodeInline code:
                    runs.Add(new InlineRun(code.Content, bold, italic, strike, Code: true, linkUrl));
                    break;
                case LineBreakInline:
                    runs.Add(new InlineRun("\n", LineBreak: true));
                    break;
                case EmphasisInline em:
                    bool nextBold = bold || (em.DelimiterChar is '*' or '_' && em.DelimiterCount >= 2);
                    bool nextItalic = italic || (em.DelimiterChar is '*' or '_' && em.DelimiterCount % 2 == 1);
                    bool nextStrike = strike || em.DelimiterChar == '~';
                    WalkInline(em.FirstChild, runs, nextBold, nextItalic, nextStrike, linkUrl);
                    break;
                case LinkInline link:
                    WalkInline(link.FirstChild, runs, bold, italic, strike, link.Url ?? linkUrl);
                    break;
                case AutolinkInline auto:
                    runs.Add(new InlineRun(auto.Url, bold, italic, strike, false, auto.Url));
                    break;
                case ContainerInline ci:
                    WalkInline(ci.FirstChild, runs, bold, italic, strike, linkUrl);
                    break;
            }
            inline = inline.NextSibling;
        }
    }
}
