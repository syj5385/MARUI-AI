using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

/// <summary>
/// Alarm-clock Result Center (예약 실행 내역) window.
/// </summary>
public sealed class ResultsPage : UserControl
{
    private readonly App _app;
    private readonly StackPanel _listHost;
    private readonly TextBlock _statusText;
    public event Action<string, UIElement>? DetailRequested;
    private readonly HashSet<string> _checked = new();
    private string _filter = "all";

    public event Action<int>? UnreadCountChanged;

    public ResultsPage(App app, string? initialResultId = null)
    {
        _app = app;
        HorizontalContentAlignment = HorizontalAlignment.Stretch;
        VerticalContentAlignment = VerticalAlignment.Stretch;
        Background = ThemeManager.ToBrush(app.Theme.Current.BgBase);

        var dock = new DockPanel { Margin = new Thickness(16) };
        var topTabs = new WrapPanel { Margin = new Thickness(0, 0, 0, 10) };

        var filterPanel = new StackPanel { Orientation = Orientation.Horizontal };
        void AddTab(string id, string label)
        {
            var b = new Button { Content = label, Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Margin = new Thickness(0, 0, 6, 0) };
            b.Click += (_, _) => { _filter = id; _ = LoadListAsync(); };
            filterPanel.Children.Add(b);
        }
        AddTab("all", "전체");
        AddTab("unread", "읽지 않음");
        AddTab("failed", "실패");

        _statusText = new TextBlock { Foreground = ThemeManager.ToBrush(app.Theme.Current.TextMuted), FontSize = 12, Margin = new Thickness(0, 6, 0, 0) };
        var clearAll = new Button
        {
            Content = "전체 삭제",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Foreground = ThemeManager.ToBrush(app.Theme.Current.Danger)
        };
        clearAll.Click += async (_, _) =>
        {
            var through = _through;
            if (through <= 0) return;
            if (MaruiDialog.Show("모든 예약 실행 내역과 결과 파일을 영구 삭제할까요?", "전체 삭제", MessageBoxButton.YesNo, MessageBoxImage.Warning) == MessageBoxResult.Yes)
            {
                try
                {
                    await _app.Gateway.PostAsync(GatewayClient.InboxPath, Obj("action", "delete", "through", through, "confirm", true));
                    await LoadListAsync();
                }
                catch (Exception ex) { _statusText.Text = "삭제 실패: " + ex.Message; }
            }
        };
        topTabs.Children.Add(filterPanel);
        var read = MaruiDialog.Button("모두 읽음", async () =>
        {
            if (_through <= 0) return;
            try
            {
                await _app.Gateway.PostAsync(GatewayClient.InboxPath, Obj("action", "read", "through", _through));
                await LoadListAsync();
            }
            catch (Exception ex) { _statusText.Text = ex.Message; }
        });
        var remove = MaruiDialog.Button("선택 삭제", async () =>
        {
            if (_checked.Count == 0 || MaruiDialog.Show($"{_checked.Count}개 결과를 삭제할까요?", "선택 삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            try
            {
                await _app.Gateway.PostAsync(GatewayClient.InboxPath, Obj("action", "delete", "ids", _checked.ToArray(), "confirm", true));
                await LoadListAsync();
            }
            catch (Exception ex) { _statusText.Text = ex.Message; }
        });
        var footer = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
        footer.Children.Add(read); footer.Children.Add(remove); footer.Children.Add(clearAll);
        DockPanel.SetDock(footer, Dock.Bottom);
        dock.Children.Add(footer);
        DockPanel.SetDock(topTabs, Dock.Top);
        dock.Children.Add(topTabs);

        DockPanel.SetDock(_statusText, Dock.Bottom);
        dock.Children.Add(_statusText);

        _listHost = new StackPanel();
        dock.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _listHost });
        Content = dock;

        Loaded += async (_, _) =>
        {
            if (!string.IsNullOrEmpty(initialResultId))
            {
                var id = initialResultId;
                initialResultId = null;
                await OpenDetailAsync(id);
                if (!IsLoaded) return;
            }
            await LoadListAsync();
        };
    }

    private long _through;
    private int _load;
    private async Task LoadListAsync(long before = 0)
    {
        _statusText.Text = "불러오는 중…";
        int version = ++_load;
        if (before == 0) { _checked.Clear(); _through = 0; _listHost.Children.Clear(); }
        try
        {
            var data = await _app.Gateway.GetAsync($"{GatewayClient.InboxPath}?category={_filter}" + (before > 0 ? "&before=" + before : ""));
            if (version != _load) return;
            if (before == 0) _through = Long(data, "through");
            int unread = Int(data, "unread");
            UnreadCountChanged?.Invoke(unread);
            var items = Rows(data, "items");
            if (items.Count == 0) items = Rows(data, "data");

            if (items.Count == 0)
            {
                _listHost.Children.Add(new TextBlock
                {
                    Text = "표시할 예약 실행 내역이 없습니다.",
                    Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted),
                    Margin = new Thickness(4, 16, 4, 4)
                });
            }
            else
            {
                var t = _app.Theme.Current;
                foreach (var item in items)
                {
                    var id = Str(item, "id", Str(item, "turn_id"));
                    var failed = Bool(item, "failed");
                    var isUnread = !Bool(item, "seen");
                    var card = new Border
                    {
                        CornerRadius = new CornerRadius(14),
                        Background = ThemeManager.ToBrush(t.BgSurface),
                        BorderBrush = System.Windows.Media.Brushes.Black,
                        BorderThickness = new Thickness(1),
                        Padding = new Thickness(12),
                        Margin = new Thickness(0, 0, 0, 8)
                    };
                    var sp = new StackPanel();
                    sp.Children.Add(new TextBlock
                    {
                        Text = (failed ? "⚠ " : "✓ ") + Str(item, "title", Str(item, "name", "예약 결과")),
                        FontWeight = isUnread ? FontWeights.Bold : FontWeights.Normal,
                        Foreground = ThemeManager.ToBrush(failed ? t.Danger : t.TextMain)
                    });
                    sp.Children.Add(new TextBlock
                    {
                        Text = Str(item, "preview", Str(item, "summary")),
                        TextWrapping = TextWrapping.Wrap,
                        Foreground = ThemeManager.ToBrush(t.TextMuted),
                        Margin = new Thickness(0, 4, 0, 6)
                    });
                    var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
                    var select = new CheckBox { Content = "선택", VerticalAlignment = VerticalAlignment.Center };
                    select.Click += (_, _) =>
                    {
                        if (select.IsChecked != true) _checked.Remove(id);
                        else if (_checked.Count >= 100) { select.IsChecked = false; _statusText.Text = "한 번에 100건까지 선택하세요."; }
                        else _checked.Add(id);
                    };
                    row.Children.Add(select);
                    var openBtn = new Button { Content = "상세 보기", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    openBtn.Click += async (_, _) => { await OpenDetailAsync(id); };
                    var delBtn = new Button { Content = "삭제", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger) };
                    delBtn.Click += async (_, _) =>
                    {
                        if (MaruiDialog.Show("이 실행 결과를 삭제할까요?", "삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                        try
                        {
                            await _app.Gateway.PostAsync(GatewayClient.InboxPath, Obj("action", "delete", "ids", new[] { id }, "confirm", true));
                            await LoadListAsync();
                        }
                        catch (Exception ex) { _statusText.Text = "삭제 실패: " + ex.Message; }
                    };
                    row.Children.Add(openBtn);
                    row.Children.Add(delBtn);
                    sp.Children.Add(row);
                    card.Child = sp;
                    _listHost.Children.Add(card);
                }
            }
            if (Long(data, "before") is > 0 and var cursor)
            {
                var more = new Button { Content = "더 보기", Style = (Style)FindResource("PlainTextButtonStyle") };
                more.Click += async (_, _) => { _listHost.Children.Remove(more); await LoadListAsync(cursor); };
                _listHost.Children.Add(more);
            }
            _statusText.Text = "";
        }
        catch (Exception ex)
        {
            _statusText.Text = "불러오기 실패: " + ex.Message;
        }
    }

    private async Task OpenDetailAsync(string id)
    {
        try
        {
            var detail = await _app.Gateway.GetAsync($"{GatewayClient.InboxPath}/{id}");
            await _app.Gateway.PostAsync(GatewayClient.InboxPath, Obj("action", "read", "ids", new[] { id }));
            if (!IsLoaded) return;
            var sp = new StackPanel { Margin = new Thickness(16) };
            var content = Str(Child(detail, "message"), "content");
            var md = new MarkdownView(_app.Theme);
            md.Render(content);
            sp.Children.Add(md);

            foreach (var art in Rows(Child(detail, "message"), "attachments"))
            {
                if (Str(art, "preview") == "interactive" && !Bool(art, "inline"))
                    sp.Children.Add(new ArtifactActions(_app.Gateway, _app.Theme, Str(art, "url")));
                if (Str(art, "preview") is "html" or "ui" || Bool(art, "preview_has_html"))
                    sp.Children.Add(new HtmlCardControl(_app.Gateway, _app.Theme, art));
            }

            foreach (var file in Rows(Child(detail, "message"), "attachments").Where(a => Str(a, "url").Length > 0 && Str(a, "preview") is not ("html" or "ui" or "interactive")))
            {
                var name = Str(file, "name", "첨부 파일");
                sp.Children.Add(MaruiDialog.Button(name, async () =>
                {
                    var target = MediaHelper.PickSaveFile(name);
                    if (string.IsNullOrEmpty(target)) return;
                    try { await _app.Gateway.DownloadToFileAsync(Str(file, "url"), target); }
                    catch (Exception ex) { MaruiDialog.Show(ex.Message); }
                }));
            }
            var page = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp };
            page.Unloaded += (_, _) => { foreach (var card in sp.Children.OfType<HtmlCardControl>()) card.Dispose(); };
            DetailRequested?.Invoke(Str(detail, "title", "예약 실행 결과"), page);
        }
        catch (Exception ex)
        {
            _statusText.Text = "상세 조회 실패: " + ex.Message;
        }
    }
}
