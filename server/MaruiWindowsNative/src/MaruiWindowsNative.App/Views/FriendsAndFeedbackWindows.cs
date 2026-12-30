using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed class FriendsWindow : Window
{
    private readonly App _app;
    private readonly StackPanel _body;
    private readonly TextBox _searchBox;
    private readonly StackPanel _searchResults;

    public event Action<string>? OpenSharedChatRequested;
    public event Action? FriendsChanged;

    public FriendsWindow(App app)
    {
        _app = app;
        Title = "친구 관리";
        Width = 560;
        Height = 620;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Background = ThemeManager.ToBrush(app.Theme.Current.BgBase);

        var root = new StackPanel { Margin = new Thickness(16) };
        root.Children.Add(_profile);
        root.Children.Add(new TextBlock { Text = "친구 검색 및 요청", FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(app.Theme.Current.TextMain), Margin = new Thickness(0, 12, 0, 8) });
        var searchRow = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        var searchBtn = new Button { Content = "검색", Style = (Style)Application.Current.FindResource("PrimaryButtonStyle"), Margin = new Thickness(8, 0, 0, 0) };
        DockPanel.SetDock(searchBtn, Dock.Right);
        _searchBox = new TextBox { Padding = new Thickness(10, 7, 10, 7) };
        _searchBox.ToolTip = "사용자 이름 검색";
        _searchBox.KeyDown += async (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) await SearchAsync(); };
        searchBtn.Click += async (_, _) => await SearchAsync();
        searchRow.Children.Add(searchBtn);
        searchRow.Children.Add(_searchBox);
        root.Children.Add(searchRow);

        _searchResults = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        root.Children.Add(_searchResults);
        _body = new StackPanel();
        root.Children.Add(_body);

        Content = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = root };
        Loaded += async (_, _) => await LoadAsync();
    }

    private async Task LoadAsync()
    {
        _body.Children.Clear();
        var t = _app.Theme.Current;
        try
        {
            var data = await _app.Gateway.GetAsync("/v1/friends");
            var me = Child(data, "me");
            _profile.Children.Clear();
            var change = MaruiDialog.Button("변경 ›", () => MarkdownView.OpenExternalUrl(_app.Gateway.KeysUrl));
            DockPanel.SetDock(change, Dock.Right);
            _profile.Children.Add(change);
            _profile.Children.Add(new TextBlock { Text = $"내 표시 이름   {Str(me, "display_name", Str(me, "owner_id"))}\n관리자 키 페이지에서 변경 가능",
                TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMain) });
            var incoming = Rows(data, "incoming");
            var outgoing = Rows(data, "outgoing");
            _body.Children.Add(new TextBlock { Text = "친구 요청", FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.TextMain) });
            var tabs = new WrapPanel();
            var list = new StackPanel();
            _body.Children.Add(tabs);
            _body.Children.Add(list);
            void Draw(bool sent)
            {
                _sent = sent;
                list.Children.Clear();
                foreach (Button tab in tabs.Children) tab.FontWeight = Equals(tab.Tag, sent) ? FontWeights.Bold : FontWeights.Normal;
                var requests = sent ? outgoing : incoming;
                if (requests.Count == 0) list.Children.Add(new TextBlock { Text = sent ? "보낸 친구 요청이 없습니다." : "받은 친구 요청이 없습니다.",
                    Foreground = ThemeManager.ToBrush(t.TextMuted) });
                foreach (var req in requests)
                {
                    var id = Str(req, "friendship_id");
                    var row = new DockPanel { Margin = new Thickness(0, 4, 0, 4) };
                    var reject = MaruiDialog.Button(sent ? "취소" : "거절", () => _ = Respond(id, false));
                    DockPanel.SetDock(reject, Dock.Right);
                    row.Children.Add(reject);
                    if (!sent)
                    {
                        var accept = MaruiDialog.Button("수락", () => _ = Respond(id, true));
                        DockPanel.SetDock(accept, Dock.Right);
                        row.Children.Add(accept);
                    }
                    row.Children.Add(new TextBlock { Text = Str(req, sent ? "target_name" : "requester_name"),
                        TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center,
                        Foreground = ThemeManager.ToBrush(t.TextMain) });
                    list.Children.Add(row);
                }
            }
            foreach (var sent in new[] { false, true })
            {
                var tab = MaruiDialog.Button(sent ? $"보낸 요청 ({outgoing.Count})" : $"받은 요청 ({incoming.Count})", () => Draw(sent));
                tab.Tag = sent;
                tabs.Children.Add(tab);
            }
            Draw(_sent);
            _body.Children.Add(new TextBlock { Text = "친구 공유 대화", FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 10, 0, 6) });
            var friends = Rows(data, "friends");
            if (friends.Count == 0)
            {
                _body.Children.Add(new TextBlock { Text = "등록된 친구가 없습니다.", Foreground = ThemeManager.ToBrush(t.TextMuted) });
            }
            else
            {
                foreach (var f in friends)
                {
                    var fid = Str(f, "friendship_id", Str(f, "id"));
                    var name = Str(f, "friend_name", Str(f, "display_name"));
                    var sid = SessionId(ConversationData.SharedSession(f));
                    var role = Bool(f, "is_master") ? "내 AI 세션 공유" : Str(f, "master_name") + "의 AI 세션";

                    var card = new Border
                    {
                        CornerRadius = new CornerRadius(14),
                        Background = ThemeManager.ToBrush(t.BgSurface),
                        BorderBrush = ThemeManager.ToBrush(t.Border),
                        BorderThickness = new Thickness(1),
                        Padding = new Thickness(12),
                        Margin = new Thickness(0, 0, 0, 8)
                    };
                    var dock = new DockPanel();
                    var del = new Button { Content = "삭제", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger) };
                    var open = new Button { Content = "대화", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    del.Click += async (_, _) =>
                    {
                        if (MaruiDialog.Show($"{name}님과의 친구 관계와 공유 대화를 삭제할까요?", "친구 삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                        {
                            await ChangeAsync(() => _app.Gateway.DeleteAsync($"/v1/friends/{Uri.EscapeDataString(fid)}"));
                        }
                    };
                    open.Click += (_, _) => { if (!string.IsNullOrEmpty(sid)) { Close(); OpenSharedChatRequested?.Invoke(sid); } };
                    DockPanel.SetDock(del, Dock.Right);
                    DockPanel.SetDock(open, Dock.Right);
                    dock.Children.Add(del);
                    dock.Children.Add(open);
                    dock.Children.Add(new TextBlock { Text = $"{name}  [{role}]", VerticalAlignment = VerticalAlignment.Center, FontWeight = FontWeights.SemiBold });
                    card.Child = dock;
                    _body.Children.Add(card);
                }
            }
        }
        catch (Exception ex)
        {
            _body.Children.Add(new TextBlock { Text = "불러오기 실패: " + ex.Message, Foreground = ThemeManager.ToBrush(t.Danger) });
        }
    }

    private readonly DockPanel _profile = new();
    private bool _sent;

    private async Task Respond(string id, bool accept)
    {
        await ChangeAsync(() => _app.Gateway.PostAsync($"/v1/friends/requests/{Uri.EscapeDataString(id)}/{(accept ? "accept" : "reject")}", Obj()));
    }

    private async Task ChangeAsync(Func<Task> change)
    {
        if (!IsEnabled) return;
        IsEnabled = false;
        try
        {
            await change();
            FriendsChanged?.Invoke();
            await LoadAsync();
            await SearchAsync();
        }
        catch (Exception ex) { MaruiDialog.Show("친구 관리 실패: " + ex.Message); }
        finally { IsEnabled = true; }
    }

    private async Task SearchAsync()
    {
        var q = _searchBox.Text.Trim();
        _searchResults.Children.Clear();
        if (string.IsNullOrEmpty(q)) return;
        try
        {
            var res = await _app.Gateway.GetAsync("/v1/friends/search?q=" + Uri.EscapeDataString(q));
            if (q != _searchBox.Text.Trim()) return;
            _searchResults.Children.Clear();
            if (Rows(res, "items").Count == 0) _searchResults.Children.Add(new TextBlock { Text = "검색 결과가 없습니다." });
            foreach (var u in Rows(res, "items"))
            {
                var oid = Str(u, "owner_id");
                var name = Str(u, "display_name");
                var rel = Str(u, "relation");
                var dock = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
                if (rel == "pending_received")
                {
                    var accept = MaruiDialog.Button("수락", () => _ = Respond(Str(u, "friendship_id"), true));
                    DockPanel.SetDock(accept, Dock.Right);
                    dock.Children.Add(accept);
                }
                else if (rel == "none")
                {
                    var reqBtn = new Button { Content = "친구 요청", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    reqBtn.Click += async (_, _) =>
                    {
                        await ChangeAsync(() => _app.Gateway.PostAsync("/v1/friends/requests", Obj("target_owner_id", oid)));
                    };
                    DockPanel.SetDock(reqBtn, Dock.Right);
                    dock.Children.Add(reqBtn);
                }
                else
                {
                    var badge = new TextBlock { Text = rel == "pending_sent" ? "요청됨" : "친구", VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted) };
                    DockPanel.SetDock(badge, Dock.Right);
                    dock.Children.Add(badge);
                }
                dock.Children.Add(new TextBlock { Text = name, VerticalAlignment = VerticalAlignment.Center, FontWeight = FontWeights.SemiBold });
                _searchResults.Children.Add(dock);
            }
        }
        catch (Exception ex) { MaruiDialog.Show("검색 실패: " + ex.Message); }
    }
}

public sealed class ImprovementsWindow : Window
{
    private readonly App _app;
    private readonly StackPanel _listHost;

    public ImprovementsWindow(App app)
    {
        _app = app;
        Title = "개선 요구사항";
        Width = 560;
        Height = 600;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Background = ThemeManager.ToBrush(app.Theme.Current.BgBase);

        var dock = new DockPanel { Margin = new Thickness(16) };
        var topBar = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        var writeBtn = new Button { Content = "개선 요구 작성", Style = (Style)Application.Current.FindResource("PrimaryButtonStyle") };
        writeBtn.Click += (_, _) => OpenWriteDialog();
        var refreshBtn = new Button { Content = "새로고침", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Margin = new Thickness(0, 0, 8, 0) };
        refreshBtn.Click += async (_, _) => await LoadAsync();
        DockPanel.SetDock(writeBtn, Dock.Right);
        DockPanel.SetDock(refreshBtn, Dock.Right);
        topBar.Children.Add(writeBtn);
        topBar.Children.Add(refreshBtn);
        topBar.Children.Add(new TextBlock { Text = "공유 개선 요구사항 (개인정보·키 입력 금지)", VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(app.Theme.Current.TextMuted) });
        DockPanel.SetDock(topBar, Dock.Top);
        dock.Children.Add(topBar);

        _listHost = new StackPanel();
        dock.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = _listHost });
        Content = dock;
        Loaded += async (_, _) => await LoadAsync();
    }

    private async Task LoadAsync()
    {
        _listHost.Children.Clear();
        var t = _app.Theme.Current;
        try
        {
            var res = await _app.Gateway.GetAsync(GatewayClient.ImprovementsPath);
            var items = Rows(res, "items");
            if (items.Count == 0) items = Rows(res, "data");
            foreach (var item in items)
            {
                var card = new Border
                {
                    CornerRadius = new CornerRadius(12),
                    Background = ThemeManager.ToBrush(t.BgSurface),
                    BorderBrush = ThemeManager.ToBrush(t.Border),
                    BorderThickness = new Thickness(1),
                    Padding = new Thickness(12),
                    Margin = new Thickness(0, 0, 0, 8)
                };
                var sp = new StackPanel();
                sp.Children.Add(new TextBlock { Text = $"#{Str(item, "id")} · {Str(item, "created_at")}", FontSize = 11.5, Foreground = ThemeManager.ToBrush(t.TextMuted) });
                sp.Children.Add(new TextBlock { Text = Str(item, "content"), TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMain), Margin = new Thickness(0, 4, 0, 0) });
                card.Child = sp;
                _listHost.Children.Add(card);
            }
        }
        catch (Exception ex)
        {
            _listHost.Children.Add(new TextBlock { Text = "불러오기 실패: " + ex.Message, Foreground = ThemeManager.ToBrush(t.Danger) });
        }
    }

    private void OpenWriteDialog()
    {
        var win = new Window
        {
            Title = "개선 요구 작성 (최대 1,000자)",
            Width = 460,
            Height = 320,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = this,
            Background = ThemeManager.ToBrush(_app.Theme.Current.BgBase)
        };
        var dock = new DockPanel { Margin = new Thickness(16) };
        var btns = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 10, 0, 0) };
        var cancel = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var submit = new Button { Content = "등록", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var box = new TextBox { MaxLength = 1000, AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, Padding = new Thickness(10), VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        cancel.Click += (_, _) => win.Close();
        var requestId = Guid.NewGuid().ToString("D");
        submit.Click += async (_, _) =>
        {
            if (string.IsNullOrWhiteSpace(box.Text)) return;
            try
            {
                await _app.Gateway.PostAsync(GatewayClient.ImprovementsPath, Obj("content", box.Text.Trim(), "request_id", requestId));
                win.Close();
                await LoadAsync();
            }
            catch (Exception ex) { MaruiDialog.Show("등록 실패: " + ex.Message); }
        };
        btns.Children.Add(cancel);
        btns.Children.Add(submit);
        DockPanel.SetDock(btns, Dock.Bottom);
        dock.Children.Add(btns);
        dock.Children.Add(box);
        win.Content = dock;
        win.ShowDialog();
    }
}

public sealed class UpdatesWindow : Window
{
    public UpdatesWindow(App app)
    {
        Title = "업데이트 내역";
        Width = 680;
        Height = 620;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Background = ThemeManager.ToBrush(app.Theme.Current.BgBase);

        var md = new MarkdownView(app.Theme) { Margin = new Thickness(18) };
        Content = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = md };
        Loaded += async (_, _) =>
        {
            try
            {
                var gateway = app.Gateway;
                var notes = await gateway.UpdateNotesAsync(() => app.KeyStore.Read()?.KeyFor(gateway.Origin));
                md.Render(notes);
            }
            catch (Exception ex)
            {
                md.Render("업데이트 내역을 불러오지 못했습니다: " + ex.Message);
            }
        };
    }
}
