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
        var searchRow = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        var searchBtn = new Button { Content = "검색", Style = (Style)Application.Current.FindResource("PrimaryButtonStyle"), Margin = new Thickness(8, 0, 0, 0) };
        DockPanel.SetDock(searchBtn, Dock.Right);
        _searchBox = new TextBox { Padding = new Thickness(10, 7, 10, 7) };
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
            _body.Children.Add(new TextBlock
            {
                Text = $"내 표시 이름: {Str(me, "display_name", "-")}",
                FontWeight = FontWeights.Bold,
                Foreground = ThemeManager.ToBrush(t.TextMain),
                Margin = new Thickness(0, 0, 0, 10)
            });

            var incoming = Rows(data, "incoming");
            if (incoming.Count > 0)
            {
                _body.Children.Add(new TextBlock { Text = "받은 친구 요청", FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 6, 0, 6) });
                foreach (var req in incoming)
                {
                    var fid = Str(req, "friendship_id", Str(req, "id"));
                    var name = Str(req, "requester_name", Str(req, "display_name", Str(req, "sender_name")));
                    var row = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
                    var reject = new Button { Content = "거절", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger) };
                    var accept = new Button { Content = "수락", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    reject.Click += async (_, _) => { await _app.Gateway.PostAsync($"/v1/friends/requests/{Uri.EscapeDataString(fid)}/reject", Obj()); await LoadAsync(); FriendsChanged?.Invoke(); };
                    accept.Click += async (_, _) => { await _app.Gateway.PostAsync($"/v1/friends/requests/{Uri.EscapeDataString(fid)}/accept", Obj()); await LoadAsync(); FriendsChanged?.Invoke(); };
                    DockPanel.SetDock(reject, Dock.Right);
                    DockPanel.SetDock(accept, Dock.Right);
                    row.Children.Add(reject);
                    row.Children.Add(accept);
                    row.Children.Add(new TextBlock { Text = name, VerticalAlignment = VerticalAlignment.Center });
                    _body.Children.Add(row);
                }
            }

            _body.Children.Add(new TextBlock { Text = "친구 목록", FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 10, 0, 6) });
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
                    var role = Str(f, "role") == "master" ? "마스터" : "게스트";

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
                            await _app.Gateway.DeleteAsync($"/v1/friends/{Uri.EscapeDataString(fid)}");
                            await LoadAsync();
                            FriendsChanged?.Invoke();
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

    private async Task SearchAsync()
    {
        var q = _searchBox.Text.Trim();
        _searchResults.Children.Clear();
        if (string.IsNullOrEmpty(q)) return;
        try
        {
            var res = await _app.Gateway.GetAsync("/v1/friends/search?q=" + Uri.EscapeDataString(q));
            foreach (var u in Rows(res, "items"))
            {
                var oid = Str(u, "owner_id");
                var name = Str(u, "display_name");
                var rel = Str(u, "relation");
                var dock = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
                if (rel == "none")
                {
                    var reqBtn = new Button { Content = "친구 요청", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
                    reqBtn.Click += async (_, _) =>
                    {
                        await _app.Gateway.PostAsync("/v1/friends/requests", Obj("target_owner_id", oid));
                        await SearchAsync();
                        await LoadAsync();
                    };
                    DockPanel.SetDock(reqBtn, Dock.Right);
                    dock.Children.Add(reqBtn);
                }
                else
                {
                    var badge = new TextBlock { Text = rel, VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted) };
                    DockPanel.SetDock(badge, Dock.Right);
                    dock.Children.Add(badge);
                }
                dock.Children.Add(new TextBlock { Text = name, VerticalAlignment = VerticalAlignment.Center, FontWeight = FontWeights.SemiBold });
                _searchResults.Children.Add(dock);
            }
        }
        catch { }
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
        Title = "서버 업데이트 내역";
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
