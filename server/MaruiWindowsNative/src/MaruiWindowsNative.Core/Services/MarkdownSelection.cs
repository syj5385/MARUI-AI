using System.Text.RegularExpressions;

namespace MaruiWindowsNative.Core.Services;

// The caller supplies only the visible slice of each original run, in document order.
// Do not look up selected strings in the source: identical words can have different links.
public static class MarkdownSelection
{
    public static string Format(IReadOnlyList<MarkdownBlockModel> blocks, Func<object, string> slice)
    {
        string Inline(IEnumerable<InlineRun> runs) => string.Concat(runs.Select(run =>
        {
            string text = slice(run);
            if (text.Length == 0) return "";
            if (run.LineBreak) return "  \n";
            string core = text.Trim();
            if (core.Length == 0) return text;
            var value = core;
            if (run.Code)
            {
                var delimiter = Ticks(core, 1);
                var pad = core.StartsWith('`') || core.EndsWith('`') ? " " : "";
                value = delimiter + pad + core + pad + delimiter;
            }
            else value = Regex.Replace(core, @"[\\`*_\[\]~<>]", m => "\\" + m.Value);
            if (run.Bold) value = "**" + value + "**";
            if (run.Italic) value = "*" + value + "*";
            if (run.Strikethrough) value = "~~" + value + "~~";
            if (!string.IsNullOrEmpty(run.LinkUrl))
            {
                var url = run.LinkUrl.Replace(" ", "%20").Replace("(", "%28").Replace(")", "%29");
                value = "[" + value + "](" + url + ")";
            }
            return text.Replace(core, value, StringComparison.Ordinal);
        }));

        string Render(MarkdownBlockModel block)
        {
            switch (block)
            {
                case HeadingBlockModel h:
                    var title = Inline(h.Inlines);
                    return title.Length == 0 ? "" : new string('#', h.Level) + " " + title;
                case ParagraphBlockModel p: return Inline(p.Inlines);
                case ThematicBreakBlockModel line: return slice(line).Length == 0 ? "" : "---";
                case QuoteBlockModel q:
                    var body = Format(q.Children, slice);
                    return body.Length == 0 ? "" : "> " + body.Replace("\n", "\n> ");
                case ListBlockModel list:
                    return Join(list.Items.Select((item, i) =>
                    {
                        var content = Format(item, slice);
                        var marker = list.Ordered ? $"{i+1}. " : "- ";
                        return content.Length == 0 ? "" : marker + content.Replace("\n", "\n" + new string(' ', marker.Length));
                    }), "\n");
                case CodeBlockModel code:
                    var selected = slice(code).ReplaceLineEndings("\n");
                    if (selected.Length == 0) return "";
                    var fence = Ticks(selected, 3);
                    return fence + code.Language + "\n" + selected.TrimEnd('\n') + "\n" + fence;
                case TableBlockModel table:
                    var rows = table.Rows.Select(r => r.Select(Inline).ToArray()).ToList();
                    var included = rows.Where(r => r.Any(s => s.Length > 0)).ToList();
                    if (included.Count == 0) return "";
                    if (included.Count == 1 && included[0].Count(s => s.Length > 0) == 1)
                        return included[0].First(s => s.Length > 0);
                    int columns = included.Max(r => r.Length);
                    static string Row(IEnumerable<string> cells) => "| " + string.Join(" | ", cells) + " |";
                    var lines = included.Select(row => Row(Enumerable.Range(0, columns).Select(i =>
                        (row.ElementAtOrDefault(i) ?? "").Replace("|", "\\|").Replace("\n","<br>")))).ToList();
                    if (table.HeaderRowCount == 0 || included[0] != rows[0])
                        lines.Insert(0, Row(Enumerable.Repeat("", columns)));
                    lines.Insert(1, Row(Enumerable.Range(0, columns).Select(i => table.Alignments.ElementAtOrDefault(i) switch
                    {
                        TableColumnAlign.Center => ":---:", TableColumnAlign.Right => "---:", _ => "---"
                    })));
                    return string.Join("\n", lines);
                default: return "";
            }
        }
        return Join(blocks.Select(Render), "\n\n");
    }

    private static string Join(IEnumerable<string> parts, string separator) =>
        string.Join(separator, parts.Where(s => s.Length != 0));

    private static string Ticks(string text, int minimum) =>
        new('`', Math.Max(minimum, Regex.Matches(text, "`+").Select(m => m.Length + 1).DefaultIfEmpty().Max()));
}
