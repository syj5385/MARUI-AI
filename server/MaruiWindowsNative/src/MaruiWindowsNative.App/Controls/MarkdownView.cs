using System.Diagnostics;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Controls;

public sealed class MarkdownView : StackPanel
{
    private string _raw = "";
    private readonly ThemeManager _theme;

    public MarkdownView(ThemeManager theme)
    {
        _theme = theme;
        Orientation = Orientation.Vertical;
    }

    public void Render(string? markdown)
    {
        _raw = markdown ?? "";
        Children.Clear();
        if (string.IsNullOrWhiteSpace(_raw)) return;

        var blocks = MarkdownDocumentParser.Parse(_raw);
        foreach (var block in blocks)
            Children.Add(BuildBlock(block));
    }

    private UIElement BuildBlock(MarkdownBlockModel block)
    {
        var t = _theme.Current;
        double baseSize = _theme.Prefs.FontSize;

        switch (block)
        {
            case HeadingBlockModel h:
            {
                double scale = h.Level switch { 1 => 1.35, 2 => 1.22, 3 => 1.12, _ => 1.04 };
                var rtb = CreateSelectableBlock(h.Inlines, baseSize * scale, FontWeights.Bold);
                rtb.Margin = new Thickness(0, 8, 0, 4);
                return rtb;
            }
            case ParagraphBlockModel p:
            {
                var rtb = CreateSelectableBlock(p.Inlines, baseSize, FontWeights.Normal);
                rtb.Margin = new Thickness(0, 2, 0, 6);
                return rtb;
            }
            case CodeBlockModel code:
                return BuildCodeBlock(code);
            case QuoteBlockModel q:
            {
                var inner = new StackPanel { Orientation = Orientation.Vertical };
                foreach (var child in q.Children) inner.Children.Add(BuildBlock(child));
                return new Border
                {
                    BorderBrush = ThemeManager.ToBrush(t.Primary),
                    BorderThickness = new Thickness(3, 0, 0, 0),
                    Padding = new Thickness(10, 4, 4, 4),
                    Margin = new Thickness(0, 4, 0, 6),
                    Background = ThemeManager.ToBrush(t.BgSubtle.WithAlpha(140)),
                    Child = inner
                };
            }
            case ListBlockModel list:
            {
                var panel = new StackPanel { Orientation = Orientation.Vertical, Margin = new Thickness(4, 2, 0, 6) };
                for (int i = 0; i < list.Items.Count; i++)
                {
                    var row = new Grid { Margin = new Thickness(0, 1, 0, 2) };
                    row.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
                    row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

                    var bullet = new TextBlock
                    {
                        Text = list.Ordered ? $"{i + 1}." : "•",
                        Foreground = ThemeManager.ToBrush(t.TextMuted),
                        FontFamily = _theme.CurrentFont,
                        FontSize = baseSize,
                        Margin = new Thickness(0, 2, 8, 0)
                    };
                    Grid.SetColumn(bullet, 0);
                    row.Children.Add(bullet);

                    var itemStack = new StackPanel { Orientation = Orientation.Vertical };
                    foreach (var child in list.Items[i]) itemStack.Children.Add(BuildBlock(child));
                    Grid.SetColumn(itemStack, 1);
                    row.Children.Add(itemStack);
                    panel.Children.Add(row);
                }
                return panel;
            }
            case ThematicBreakBlockModel:
                return new Border
                {
                    Height = 1,
                    Background = ThemeManager.ToBrush(t.Border),
                    Margin = new Thickness(0, 8, 0, 8)
                };
            case TableBlockModel table:
                return BuildTable(table);
            default:
                return new TextBlock { Text = "" };
        }
    }

    private UIElement BuildCodeBlock(CodeBlockModel code)
    {
        var t = _theme.Current;
        var container = new Border
        {
            Background = ThemeManager.ToBrush(t.BgSubtle),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10),
            Margin = new Thickness(0, 4, 0, 8),
            Padding = new Thickness(10, 6, 10, 10)
        };

        var stack = new StackPanel();
        var header = new DockPanel { Margin = new Thickness(0, 0, 0, 4) };
        var copyBtn = new Button
        {
            Content = "복사",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            FontSize = Math.Max(11, _theme.Prefs.FontSize * 0.78),
            Padding = new Thickness(4, 2, 4, 2)
        };
        copyBtn.Click += (_, _) =>
        {
            try { Clipboard.SetText(code.Code); copyBtn.Content = "복사됨"; } catch { }
        };
        DockPanel.SetDock(copyBtn, Dock.Right);
        header.Children.Add(copyBtn);
        header.Children.Add(new TextBlock
        {
            Text = string.IsNullOrWhiteSpace(code.Language) ? "code" : code.Language,
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = Math.Max(11, _theme.Prefs.FontSize * 0.78),
            VerticalAlignment = VerticalAlignment.Center
        });
        stack.Children.Add(header);

        var codeBox = new TextBox
        {
            Text = code.Code.TrimEnd('\r', '\n'),
            IsReadOnly = true,
            BorderThickness = new Thickness(0),
            Background = Brushes.Transparent,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            FontFamily = new FontFamily("Consolas, Cascadia Mono, D2Coding"),
            FontSize = Math.Max(12, _theme.Prefs.FontSize * 0.88),
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
            TextWrapping = TextWrapping.NoWrap
        };
        stack.Children.Add(codeBox);
        container.Child = stack;
        return container;
    }

    private UIElement BuildTable(TableBlockModel table)
    {
        var t = _theme.Current;
        var grid = new Grid();
        int cols = table.Rows.Count > 0 ? table.Rows.Max(r => r.Count) : 0;
        for (int c = 0; c < cols; c++)
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

        for (int r = 0; r < table.Rows.Count; r++)
        {
            grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            bool isHeader = r < table.HeaderRowCount;
            var rowCells = table.Rows[r];
            for (int c = 0; c < cols; c++)
            {
                var align = c < table.Alignments.Count ? table.Alignments[c] : TableColumnAlign.Left;
                var inlines = c < rowCells.Count ? rowCells[c] : Array.Empty<InlineRun>();
                var tb = CreateTextBlock(inlines, _theme.Prefs.FontSize * 0.92, isHeader ? FontWeights.SemiBold : FontWeights.Normal);
                tb.TextAlignment = align switch
                {
                    TableColumnAlign.Center => TextAlignment.Center,
                    TableColumnAlign.Right => TextAlignment.Right,
                    _ => TextAlignment.Left
                };

                var cellBorder = new Border
                {
                    Padding = new Thickness(10, 6, 10, 6),
                    BorderBrush = ThemeManager.ToBrush(t.Border),
                    BorderThickness = new Thickness(0, 0, 0, 1),
                    Background = isHeader ? ThemeManager.ToBrush(t.BgSubtle) : Brushes.Transparent,
                    Child = tb
                };
                Grid.SetRow(cellBorder, r);
                Grid.SetColumn(cellBorder, c);
                grid.Children.Add(cellBorder);
            }
        }

        return new Border
        {
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10),
            Margin = new Thickness(0, 4, 0, 8),
            Child = new ScrollViewer
            {
                HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
                VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
                Content = grid
            }
        };
    }

    private RichTextBox CreateSelectableBlock(IReadOnlyList<InlineRun> runs, double fontSize, FontWeight baseWeight)
    {
        var t = _theme.Current;
        var para = new Paragraph { Margin = new Thickness(0), LineHeight = fontSize * 1.55 };
        AppendInlines(para.Inlines, runs, fontSize, baseWeight);
        var doc = new FlowDocument(para)
        {
            PagePadding = new Thickness(0),
            FontFamily = _theme.CurrentFont,
            FontSize = fontSize,
            Foreground = ThemeManager.ToBrush(t.TextMain)
        };
        return new RichTextBox
        {
            Document = doc,
            IsReadOnly = true,
            IsDocumentEnabled = true,
            BorderThickness = new Thickness(0),
            Background = Brushes.Transparent,
            Padding = new Thickness(0),
            FocusVisualStyle = null
        };
    }

    private TextBlock CreateTextBlock(IReadOnlyList<InlineRun> runs, double fontSize, FontWeight baseWeight)
    {
        var t = _theme.Current;
        var tb = new TextBlock
        {
            TextWrapping = TextWrapping.Wrap,
            FontFamily = _theme.CurrentFont,
            FontSize = fontSize,
            Foreground = ThemeManager.ToBrush(t.TextMain)
        };
        AppendInlines(tb.Inlines, runs, fontSize, baseWeight);
        return tb;
    }

    private void AppendInlines(InlineCollection target, IReadOnlyList<InlineRun> runs, double fontSize, FontWeight baseWeight)
    {
        var t = _theme.Current;
        foreach (var r in runs)
        {
            if (r.LineBreak)
            {
                target.Add(new LineBreak());
                continue;
            }

            var run = new Run(r.Text)
            {
                FontWeight = r.Bold ? FontWeights.Bold : baseWeight,
                FontStyle = r.Italic ? FontStyles.Italic : FontStyles.Normal
            };
            if (r.Strikethrough) run.TextDecorations = TextDecorations.Strikethrough;
            if (r.Code)
            {
                run.FontFamily = new FontFamily("Consolas, Cascadia Mono, D2Coding");
                run.Background = ThemeManager.ToBrush(t.BgSubtle);
                run.FontSize = Math.Max(11, fontSize * 0.9);
            }

            if (!string.IsNullOrEmpty(r.LinkUrl))
            {
                var link = new Hyperlink(run)
                {
                    Foreground = ThemeManager.ToBrush(t.Primary)
                };
                var url = r.LinkUrl;
                link.Click += (_, _) => OpenExternalUrl(url);
                target.Add(link);
            }
            else
            {
                target.Add(run);
            }
        }
    }

    public static void OpenExternalUrl(string? url)
    {
        if (string.IsNullOrWhiteSpace(url)) return;
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri) || (uri.Scheme != "http" && uri.Scheme != "https"))
            return;
        try
        {
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
        }
        catch
        {
            // Ignore failed browser launch
        }
    }
}
