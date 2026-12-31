using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed class FriendsPage : UserControl
{
    private readonly App _app;
    private readonly StackPanel _body;
    private readonly TextBox _searchBox;
    private readonly StackPanel _searchResults;

    public event Action<string>? OpenSharedChatRequested;
    public event Action? FriendsChanged;

    private Border Card(UIElement content) => new()
    {
        Child=content, Padding=new Thickness(14), Margin=new Thickness(0,0,0,14), CornerRadius=new CornerRadius(16),
        BorderThickness=new Thickness(1), BorderBrush=ThemeManager.ToBrush(_app.Theme.Current.Border),
        Background=ThemeManager.ToBrush(_app.Theme.Current.BgSurface)
    };

    private TextBlock Label(string text, bool bold=false, bool muted=false) => new()
    {
        Text=text, TextWrapping=TextWrapping.Wrap, VerticalAlignment=VerticalAlignment.Center,
        Foreground=ThemeManager.ToBrush(muted ? _app.Theme.Current.TextMuted : _app.Theme.Current.TextMain),
        FontSize=muted ? 13 : _app.Prefs.FontSize, FontWeight=bold ? FontWeights.Bold : FontWeights.Normal
    };

    private Border Badge(string text, bool avatar=false) => new()
    {
        Background=ThemeManager.ToBrush(_app.Theme.Current.PrimarySoft), CornerRadius=new CornerRadius(16),
        VerticalAlignment=VerticalAlignment.Center, Padding=avatar ? new Thickness(12,9,12,9) : new Thickness(7,2,7,2),
        Margin=new Thickness(0,0,8,0), Child=new TextBlock { Text=text, FontWeight=FontWeights.Bold,
            FontSize=avatar ? 17 : 12, Foreground=ThemeManager.ToBrush(_app.Theme.Current.ApprovalEmphasis) }
    };

    public FriendsPage(App app)
    {
        _app = app;
        HorizontalContentAlignment = HorizontalAlignment.Stretch;
        VerticalContentAlignment = VerticalAlignment.Stretch;
        Background = ThemeManager.ToBrush(app.Theme.Current.BgBase);

        var root = new StackPanel { Margin = new Thickness(16) };
        var refresh = new Button { Style=(Style)FindResource("PlainIconButtonStyle"), Content=AppIcon.Get("reload"),
            ToolTip="새로고침",Width=40,Height=40 };
        refresh.Click += async (_,_) => { refresh.IsEnabled=false; try { await LoadAsync(); } finally { refresh.IsEnabled=true; } };
        var tools = new DockPanel();
        DockPanel.SetDock(refresh,Dock.Right);
        tools.Children.Add(refresh);
        tools.Children.Add(Label("새로고침",false,true));
        root.Children.Add(tools);
        root.Children.Add(Card(_profile));
        var search = new StackPanel();
        var caption = new DockPanel { Margin=new Thickness(0,0,0,10) };
        var hint = Label("사용자 이름 검색",false,true);
        DockPanel.SetDock(hint,Dock.Right);
        caption.Children.Add(hint);
        caption.Children.Add(Label("친구 검색 및 요청",true));
        search.Children.Add(caption);
        root.Children.Add(Card(search));
        var searchRow = new DockPanel();
        var searchBtn = new Button { Content = "검색", Style = (Style)Application.Current.FindResource("PrimaryButtonStyle"), Margin = new Thickness(8, 0, 0, 0) };
        DockPanel.SetDock(searchBtn, Dock.Right);
        _searchBox = new TextBox { Padding = new Thickness(10, 7, 10, 7) };
        _searchBox.ToolTip = "사용자 이름 검색";
        _searchBox.KeyDown += async (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) await SearchAsync(); };
        searchBtn.Click += async (_, _) => await SearchAsync();
        searchRow.Children.Add(searchBtn);
        var input = new Grid();
        input.Children.Add(_searchBox);
        var placeholder = Label("이름을 입력하고 검색을 누르세요",false,true);
        placeholder.Margin = new Thickness(11,0,8,0);
        placeholder.IsHitTestVisible = false;
        input.Children.Add(placeholder);
        _searchBox.TextChanged += (_,_) => placeholder.Visibility = _searchBox.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        searchRow.Children.Add(input);
        search.Children.Add(searchRow);

        _searchResults = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        search.Children.Add(_searchResults);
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
            var change = MaruiDialog.Button("변경 ›", () => ((MainWindow)_app.MainWindow).OpenKeys(_app.Gateway.Origin));
            DockPanel.SetDock(change, Dock.Right);
            _profile.Children.Add(change);
            var displayName = Str(me, "display_name", "이름 미설정");
            _profile.Children.Add(Badge(displayName.Length>0 ? System.Globalization.StringInfo.GetNextTextElement(displayName) : "?",true));
            var identity = new StackPanel();
            var names = new WrapPanel();
            names.Children.Add(Label(displayName+"  ",true));
            names.Children.Add(Badge("내 표시 이름"));
            identity.Children.Add(names);
            identity.Children.Add(Label("관리자 키 페이지에서 변경 가능",false,true));
            _profile.Children.Add(identity);
            var incoming = Rows(data, "incoming");
            var outgoing = Rows(data, "outgoing");
            var requestsCard = new StackPanel();
            requestsCard.Children.Add(Label("친구 요청",true));
            var tabs = new System.Windows.Controls.Primitives.UniformGrid { Columns=2 };
            var list = new StackPanel();
            requestsCard.Children.Add(new Border { Child=tabs, Background=ThemeManager.ToBrush(t.BgSubtle),
                Padding=new Thickness(3), CornerRadius=new CornerRadius(20), Margin=new Thickness(0,10,0,6) });
            requestsCard.Children.Add(list);
            _body.Children.Add(Card(requestsCard));
            void Draw(bool sent)
            {
                _sent = sent;
                list.Children.Clear();
                foreach (Border pill in tabs.Children)
                {
                    var tab = (Button)pill.Child;
                    bool active = Equals(tab.Tag,sent);
                    pill.Background = ThemeManager.ToBrush(active ? t.Primary : t.BgSubtle);
                    tab.Foreground = ThemeManager.ToBrush(active ? t.PrimaryContrast : t.TextMuted);
                }
                var requests = sent ? outgoing : incoming;
                if (requests.Count == 0)
                {
                    var empty = Label(sent ? "보낸 친구 요청이 없습니다." : "받은 친구 요청이 없습니다.",false,true);
                    empty.TextAlignment = TextAlignment.Center;
                    empty.Margin = new Thickness(0,10,0,14);
                    list.Children.Add(new Border { Child=AppIcon.Get("person_add",21), Background=ThemeManager.ToBrush(t.BgSubtle),
                        Width=44,Height=44,Padding=new Thickness(10),CornerRadius=new CornerRadius(22),Margin=new Thickness(0,20,0,0) });
                    list.Children.Add(empty);
                }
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
                    row.Children.Add(new TextBlock
                    {
                        Text = Str(req, sent ? "target_name" : "requester_name"),
                        TextTrimming = TextTrimming.CharacterEllipsis,
                        VerticalAlignment = VerticalAlignment.Center,
                        Foreground = ThemeManager.ToBrush(t.TextMain)
                    });
                    list.Children.Add(row);
                }
            }
            foreach (var sent in new[] { false, true })
            {
                var tab = MaruiDialog.Button(sent ? $"보낸 요청 ({outgoing.Count})" : $"받은 요청 ({incoming.Count})", () => Draw(sent));
                tab.Tag = sent;
                tab.MinHeight=36;
                tab.FontSize=14;
                tabs.Children.Add(new Border { Child=tab,CornerRadius=new CornerRadius(18) });
            }
            Draw(_sent);
            var friends = Rows(data, "friends");
            var shared = new WrapPanel { Margin=new Thickness(0,0,0,10) };
            shared.Children.Add(Label("친구 공유 대화",true));
            shared.Children.Add(Badge(friends.Count.ToString()));
            _body.Children.Add(shared);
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
                    open.Click += (_, _) => { if (!string.IsNullOrEmpty(sid)) OpenSharedChatRequested?.Invoke(sid); };
                    DockPanel.SetDock(del, Dock.Right);
                    DockPanel.SetDock(open, Dock.Right);
                    foreach (var action in new[]{del,open})
                    {
                        var chip = new Border { Child=action, Background=ThemeManager.ToBrush(action==del?t.DangerSoft:t.PrimarySoft),
                            CornerRadius=new CornerRadius(12), VerticalAlignment=VerticalAlignment.Center, Margin=new Thickness(4,0,0,0) };
                        DockPanel.SetDock(chip,Dock.Right);
                        dock.Children.Add(chip);
                    }
                    dock.Children.Add(Badge(name.Length>0 ? System.Globalization.StringInfo.GetNextTextElement(name) : "?",true));
                    var info = new StackPanel();
                    info.Children.Add(Label(name,true));
                    var detail = new WrapPanel();
                    detail.Children.Add(Label(role+" ",false,true));
                    detail.Children.Add(Badge(Bool(f,"is_master") ? "마스터" : "게스트"));
                    info.Children.Add(detail);
                    dock.Children.Add(info);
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
