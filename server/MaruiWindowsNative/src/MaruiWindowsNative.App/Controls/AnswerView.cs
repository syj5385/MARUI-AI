using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Media;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Controls;

// A single text container lets WPF extend a selection across paragraphs, lists and tables.
internal sealed class AnswerView : RichTextBox
{
    private readonly ThemeManager _theme;
    private readonly Dictionary<object, TextElement> _elements = new(ReferenceEqualityComparer.Instance);
    private IReadOnlyList<MarkdownBlockModel> _blocks = [];
    private string _source = "";
    private string? _pending;
    private readonly ScrollViewer? _viewport;
    private TextPointer? _anchor;
    private readonly System.Windows.Threading.DispatcherTimer _edgeScroll = new() { Interval = TimeSpan.FromMilliseconds(40) };
    private double Size => _theme.Prefs.FontSize;
    private static readonly FontFamily Mono = new("Consolas, Cascadia Mono, D2Coding");

    internal AnswerView(ThemeManager theme, ScrollViewer? viewport = null)
    {
        _theme = theme;
        _viewport = viewport;
        _edgeScroll.Tick += (_, _) => ExtendAtEdge();
        Unloaded += (_, _) => _edgeScroll.Stop();
        PreviewMouseLeftButtonDown += (_, e) =>
        {
            _linkStart = null;
            if (_viewport == null || Keyboard.Modifiers != ModifierKeys.None || e.ClickCount != 1) return;
            _anchor = GetPositionFromPoint(e.GetPosition(this), true);
            if (_anchor != null) _edgeScroll.Start();
        };
        IsReadOnly = true;
        IsDocumentEnabled = true;
        IsUndoEnabled = false;
        IsInactiveSelectionHighlightEnabled = true;
        AllowDrop = false;
        BorderThickness = Padding = new Thickness(0);
        FocusVisualStyle = null;
        Background = Brushes.Transparent;
        VerticalScrollBarVisibility = HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled;
        CommandManager.AddPreviewExecutedHandler(this, (_, e) =>
        {
            if (e.Command != ApplicationCommands.Copy || Selection.IsEmpty) return;
            e.Handled = true;
            var markdown = SelectedMarkdown();
            if (markdown.Length == 0) return;
            try
            {
                var data = new DataObject();
                data.SetText(markdown, TextDataFormat.UnicodeText);
                data.SetData("text/markdown", markdown);
                Clipboard.SetDataObject(data, true);
            }
            catch (System.Runtime.InteropServices.ExternalException) { System.Media.SystemSounds.Beep.Play(); }
        });
        LostMouseCapture += (_, _) => Dispatcher.InvokeAsync(() =>
        {
            if (_pending != null && !IsMouseCaptureWithin) Render(_pending);
        });
    }

    // The read-only document grows to its content. Scroll its outer chat viewport
    // when the pointer remains at an edge, even without additional mouse moves.
    private void ExtendAtEdge()
    {
        if (_viewport == null || _anchor == null || !IsMouseCaptured || Mouse.LeftButton != MouseButtonState.Pressed)
        {
            _edgeScroll.Stop();
            _anchor = null;
            return;
        }
        double y = Mouse.GetPosition(_viewport).Y;
        int direction = y < 14 ? -1 : y > _viewport.ActualHeight - 14 ? 1 : 0;
        if (direction == 0) return;
        var point = Mouse.GetPosition(this);
        if ((direction < 0 && point.Y <= 0) || (direction > 0 && point.Y >= ActualHeight)) return;
        var end = GetPositionFromPoint(point, true);
        if (end != null) Selection.Select(_anchor, end);
        _viewport.ScrollToVerticalOffset(_viewport.VerticalOffset + direction * 14);
    }

    internal (int Start, int End, string Text)? Bookmark()
    {
        if (Selection.IsEmpty) return null;
        var start = Document.ContentStart;
        return (start.GetOffsetToPosition(Selection.Start), start.GetOffsetToPosition(Selection.End), Selection.Text);
    }

    internal void Restore((int Start, int End, string Text)? bookmark)
    {
        if (bookmark is not { } b) return;
        var start = Document.ContentStart.GetPositionAtOffset(b.Start);
        var end = Document.ContentStart.GetPositionAtOffset(b.End);
        if (start != null && end != null && new TextRange(start, end).Text == b.Text)
            Selection.Select(start, end);
    }

    internal void Render(string source)
    {
        if (IsMouseCaptureWithin) { _pending = source; return; }
        _pending = null;
        if (_source == source) return;
        var saved = Bookmark();
        _source = source;
        _blocks = MarkdownDocumentParser.Parse(source);
        _elements.Clear();
        var doc = new FlowDocument
        {
            PagePadding = new Thickness(0), FontFamily = _theme.CurrentFont,
            FontSize = Size, Foreground = ThemeManager.ToBrush(_theme.Current.TextMain)
        };
        Add(doc.Blocks, _blocks);
        Document = doc;
        Restore(saved);
    }

    internal string SelectedMarkdown()
    {
        if (Selection.IsEmpty) return "";
        if (Selection.Start.CompareTo(Document.ContentStart.GetInsertionPosition(LogicalDirection.Forward)) <= 0 &&
            Selection.End.CompareTo(Document.ContentEnd.GetInsertionPosition(LogicalDirection.Backward)) >= 0)
            return _source;

        string Slice(object key)
        {
            var element = _elements[key];
            var start = element.ContentStart;
            var end = element.ContentEnd;
            if (Selection.End.CompareTo(start) <= 0 || Selection.Start.CompareTo(end) >= 0) return "";
            if (element is LineBreak or BlockUIContainer) return "\n";
            if (Selection.Start.CompareTo(start) > 0) start = Selection.Start;
            if (Selection.End.CompareTo(end) < 0) end = Selection.End;
            return new TextRange(start, end).Text;
        }
        return MarkdownSelection.Format(_blocks, Slice);
    }

    private Paragraph Text(IEnumerable<InlineRun> runs, double size, bool bold = false)
    {
        var p = new Paragraph { FontSize = size, LineHeight = size * 1.55 * _theme.Prefs.AnswerSpacing / 100, Margin = new Thickness(0,2,0,6) };
        foreach (var part in runs)
        {
            if (part.LineBreak)
            {
                var line = new LineBreak();
                p.Inlines.Add(line);
                _elements.Add(part, line);
                continue;
            }
            var run = new Run(part.Text)
            {
                FontWeight = bold || part.Bold ? FontWeights.Bold : FontWeights.Normal,
                FontStyle = part.Italic ? FontStyles.Italic : FontStyles.Normal
            };
            if (part.Strikethrough) run.TextDecorations = TextDecorations.Strikethrough;
            if (part.Code)
            {
                run.FontFamily = Mono;
                run.FontSize = Math.Max(11, size * .9);
                run.Background = ThemeManager.ToBrush(_theme.Current.BgSubtle);
            }
            if (part.LinkUrl is { Length: > 0 } url)
            {
                // A Hyperlink captures mouse-down and prevents starting a selection on the label.
                run.Foreground = ThemeManager.ToBrush(_theme.Current.Primary);
                run.TextDecorations = TextDecorations.Underline;
                run.Cursor = Cursors.Hand;
                run.ToolTip = url;
                run.PreviewMouseLeftButtonDown += (_, e) => _linkStart = (run, e.GetPosition(this));
            }
            p.Inlines.Add(run);
            _elements.Add(part, run);
        }
        return p;
    }

    private (Run Link, Point Point)? _linkStart;

    protected override void OnPreviewMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnPreviewMouseLeftButtonUp(e);
        var down = _linkStart;
        _linkStart = null;
        if (down == null || !Selection.IsEmpty) return;
        var point = e.GetPosition(this);
        var delta = point - down.Value.Point;
        if (Math.Abs(delta.X) < SystemParameters.MinimumHorizontalDragDistance &&
            Math.Abs(delta.Y) < SystemParameters.MinimumVerticalDragDistance &&
            GetPositionFromPoint(point, false)?.Parent == down.Value.Link)
            MarkdownView.OpenExternalUrl(down.Value.Link.ToolTip as string);
    }

    private void Add(BlockCollection target, IReadOnlyList<MarkdownBlockModel> blocks)
    {
        var t = _theme.Current;
        foreach (var block in blocks)
        {
            switch (block)
            {
                case HeadingBlockModel h:
                    var title = Text(h.Inlines, Size * (h.Level switch { 1 => 1.35, 2 => 1.22, 3 => 1.12, _ => 1.04 }), true);
                    title.Margin = new Thickness(0,8,0,4);
                    target.Add(title);
                    break;
                case ParagraphBlockModel p:
                    target.Add(Text(p.Inlines, Size));
                    break;
                case QuoteBlockModel q:
                    var quote = new Section { BorderThickness = new Thickness(3,0,0,0),
                        BorderBrush = ThemeManager.ToBrush(t.Primary), Padding = new Thickness(10,4,4,4),
                        Background = ThemeManager.ToBrush(t.BgSubtle.WithAlpha(140)), Margin = new Thickness(0,4,0,6) };
                    Add(quote.Blocks, q.Children);
                    target.Add(quote);
                    break;
                case ListBlockModel items:
                    var list = new System.Windows.Documents.List { MarkerStyle = items.Ordered ? TextMarkerStyle.Decimal : TextMarkerStyle.Disc,
                        Margin = new Thickness(0,2,0,6), Padding = new Thickness(26,0,0,0) };
                    foreach (var children in items.Items)
                    {
                        var item = new ListItem();
                        Add(item.Blocks, children);
                        list.ListItems.Add(item);
                    }
                    target.Add(list);
                    break;
                case CodeBlockModel code:
                    var copy = new Button { Content = "복사", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    copy.Click += (_, _) =>
                    {
                        try { Clipboard.SetText(code.Code); copy.Content = "복사됨"; }
                        catch (System.Runtime.InteropServices.ExternalException) { copy.Content = "다시 복사"; }
                    };
                    var bar = new DockPanel();
                    DockPanel.SetDock(copy, Dock.Right);
                    bar.Children.Add(copy);
                    bar.Children.Add(new TextBlock { Text = code.Language.Length > 0 ? code.Language : "code",
                        VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMuted) });
                    var section = new Section { Padding = new Thickness(10,6,10,10), Background = ThemeManager.ToBrush(t.BgSubtle),
                        BorderThickness = new Thickness(1), BorderBrush = ThemeManager.ToBrush(t.Border), Margin = new Thickness(0,4,0,8) };
                    section.Blocks.Add(new BlockUIContainer(bar));
                    var content = new Run(code.Code.TrimEnd('\r','\n'));
                    _elements.Add(code, content);
                    section.Blocks.Add(new Paragraph(content) { FontFamily = Mono, FontSize = Math.Max(12, Size * .88), Margin = new Thickness(0) });
                    target.Add(section);
                    break;
                case ThematicBreakBlockModel:
                    var rule = new BlockUIContainer(new Border { Height = 1, Background = ThemeManager.ToBrush(t.Border) });
                    _elements.Add(block, rule);
                    target.Add(rule);
                    break;
                case TableBlockModel table:
                    var grid = new Table { CellSpacing = 0, Margin = new Thickness(0,4,0,8) };
                    // Relative widths reflow with the actual document viewport (including
                    // split panes, list indents and timeline gutters), without changing the text.
                    int count = table.Rows.Count == 0 ? 0 : table.Rows.Max(r => r.Count);
                    for (int column = 0; column < count; column++)
                    {
                        int longest = table.Rows.Where(r => column < r.Count)
                            .Max(r => r[column].Sum(run => run.Text.Length));
                        // Give descriptions more room than short labels, but keep every column usable.
                        grid.Columns.Add(new TableColumn { Width = new GridLength(Math.Clamp(longest, 10, 24), GridUnitType.Star) });
                    }
                    var group = new TableRowGroup();
                    grid.RowGroups.Add(group);
                    foreach (var cells in table.Rows)
                    {
                        bool header = group.Rows.Count < table.HeaderRowCount;
                        var row = new TableRow();
                        group.Rows.Add(row);
                        for (int i = 0; i < cells.Count; i++)
                        {
                            var label = Text(cells[i], Size * .92, header);
                            label.Margin = new Thickness(0);
                            label.TextAlignment = table.Alignments.ElementAtOrDefault(i) switch
                            {
                                TableColumnAlign.Right => TextAlignment.Right,
                                TableColumnAlign.Center => TextAlignment.Center,
                                _ => TextAlignment.Left
                            };
                            row.Cells.Add(new TableCell(label) { BorderThickness = new Thickness(.5),
                                BorderBrush = ThemeManager.ToBrush(t.Border), Padding = new Thickness(count >= 5 ? 2 : 6,4,count >= 5 ? 2 : 6,4),
                                Background = header ? ThemeManager.ToBrush(t.BgSubtle) : Brushes.Transparent });
                        }
                    }
                    target.Add(grid);
                    break;
            }
        }
    }
}
