using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed class SessionDrawerControl : Border
{
    private readonly App _app;
    private readonly StackPanel _listHost;
    private List<JsonObject> _sessions = new();
    private List<JsonObject> _friendSessions = new();
    private int _pendingFriendRequests;
    private string _activeSessionId = "";

    public event Action<string>? SessionSelected;
    public event Action<string>? SplitSessionRequested;
    public event Action? NewChatRequested;
    public event Action? SettingsRequested;
    public event Action? UpdatesRequested;
    public event Action? FriendsManageRequested;
    public event Action? RefreshRequested;

    public SessionDrawerControl(App app)
    {
        _app = app;
        Width = 286;
        BorderThickness = new Thickness(0, 0, 1, 0);

        var dock = new DockPanel();

        // Bottom fixed bar: Settings on left, Updates + Keys on right
        var bottomBar = new DockPanel { Margin = new Thickness(10, 8, 10, 8) };
        var settingsBtn = new Button
        {
            Content = "⚙  설정",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            FontWeight = FontWeights.Bold
        };
        settingsBtn.Click += (_, _) => SettingsRequested?.Invoke();

        var rightIcons = new StackPanel { Orientation = Orientation.Horizontal };
        var updatesBtn = new Button
        {
            Content = "★",
            ToolTip = "업데이트 내역",
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle")
        };
        updatesBtn.Click += (_, _) => UpdatesRequested?.Invoke();
        var keysBtn = new Button
        {
            Content = "🔑",
            ToolTip = "키 관리 (브라우저)",
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle")
        };
        keysBtn.Click += (_, _) => MarkdownView.OpenExternalUrl(_app.Gateway.KeysUrl);
        rightIcons.Children.Add(updatesBtn);
        rightIcons.Children.Add(keysBtn);

        DockPanel.SetDock(rightIcons, Dock.Right);
        bottomBar.Children.Add(rightIcons);
        bottomBar.Children.Add(settingsBtn);

        var bottomWrap = new Border { BorderThickness = new Thickness(0, 1, 0, 0), Child = bottomBar };
        DockPanel.SetDock(bottomWrap, Dock.Bottom);
        dock.Children.Add(bottomWrap);

        _listHost = new StackPanel { Margin = new Thickness(14, 12, 14, 14) };
        dock.Children.Add(new ScrollViewer
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            Content = _listHost
        });

        Child = dock;

        void ApplyColors()
        {
            var t = _app.Theme.Current;
            Background = ThemeManager.ToBrush(t.BgBase);
            BorderBrush = ThemeManager.ToBrush(t.Border);
            bottomWrap.BorderBrush = ThemeManager.ToBrush(t.Border);
            settingsBtn.Foreground = ThemeManager.ToBrush(t.TextMain);
        }

        ApplyColors();
        _app.Theme.ThemeChanged += () => Dispatcher.BeginInvoke(() => { ApplyColors(); Render(); });
    }

    public void UpdateData(List<JsonObject> sessions, List<JsonObject> friendSessions, int pendingRequests, string activeSessionId)
    {
        _sessions = sessions;
        _friendSessions = friendSessions;
        _pendingFriendRequests = pendingRequests;
        _activeSessionId = activeSessionId;
        Render();
    }

    public void SetActiveSession(string sessionId)
    {
        _activeSessionId = sessionId;
        Render();
    }

    public void Render()
    {
        _listHost.Children.Clear();
        var t = _app.Theme.Current;

        // "+ 새 대화 시작" transparent outline button with primary border
        var newBtn = new Button
        {
            Content = "＋ 새 대화 시작",
            Style = (Style)Application.Current.FindResource("OutlineButtonStyle"),
            BorderBrush = ThemeManager.ToBrush(t.Primary),
            Foreground = ThemeManager.ToBrush(t.Primary),
            FontWeight = FontWeights.SemiBold,
            Margin = new Thickness(0, 0, 0, 14),
            HorizontalAlignment = HorizontalAlignment.Stretch
        };
        newBtn.Click += (_, _) => NewChatRequested?.Invoke();
        _listHost.Children.Add(newBtn);

        var sharedIds = new HashSet<string>(_friendSessions.Select(f => Str(f, "session_id")), StringComparer.Ordinal);
        var normalSessions = _sessions.Where(s => !sharedIds.Contains(SessionId(s))).ToList();
        var pinned = normalSessions.Where(s => Bool(s, "pinned")).ToList();
        var unpinned = normalSessions.Where(s => !Bool(s, "pinned")).ToList();

        // Put currently active normal session at the top of 일반 세션 with accent left bar & "열림" badge
        var activeNormal = normalSessions.FirstOrDefault(s => SessionId(s) == _activeSessionId);
        var generalOrder = new List<JsonObject>();
        if (activeNormal is not null) generalOrder.Add(activeNormal);
        generalOrder.AddRange(unpinned.Where(s => SessionId(s) != _activeSessionId));

        if (pinned.Count > 0)
        {
            AddSectionHeader("고정된 세션");
            foreach (var s in pinned)
                _listHost.Children.Add(BuildSessionRow(s, isShared: false, isActive: SessionId(s) == _activeSessionId));
        }

        // Tag folders (local tags)
        var tagMap = _app.Prefs.GetSessionTags();
        var sessionsByTag = new Dictionary<string, List<JsonObject>>(StringComparer.Ordinal);
        foreach (var s in normalSessions)
        {
            var id = SessionId(s);
            if (!tagMap.TryGetValue(id, out var tags)) continue;
            foreach (var tag in tags)
            {
                if (!sessionsByTag.TryGetValue(tag, out var bucket))
                {
                    bucket = new List<JsonObject>();
                    sessionsByTag[tag] = bucket;
                }
                bucket.Add(s);
            }
        }
        if (sessionsByTag.Count > 0)
        {
            AddSectionHeader("태그");
            foreach (var kv in sessionsByTag.OrderBy(k => k.Key))
            {
                var exp = new Expander
                {
                    Header = $"🏷 {kv.Key} ({kv.Value.Count})",
                    Foreground = ThemeManager.ToBrush(t.TextMain),
                    Margin = new Thickness(0, 0, 0, 4)
                };
                var inner = new StackPanel { Margin = new Thickness(8, 2, 0, 2) };
                foreach (var s in kv.Value)
                    inner.Children.Add(BuildSessionRow(s, isShared: false, isActive: SessionId(s) == _activeSessionId));
                exp.Content = inner;
                _listHost.Children.Add(exp);
            }
        }

        // Friend shared sessions section
        var friendHeader = new DockPanel { Margin = new Thickness(0, 10, 0, 6) };
        var manageBtn = new Button
        {
            Content = _pendingFriendRequests > 0 ? $"친구 관리 ({_pendingFriendRequests})" : "친구 관리",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            FontSize = 11.5,
            Padding = new Thickness(4, 1, 4, 1)
        };
        manageBtn.Click += (_, _) => FriendsManageRequested?.Invoke();
        DockPanel.SetDock(manageBtn, Dock.Right);
        friendHeader.Children.Add(manageBtn);
        friendHeader.Children.Add(new TextBlock
        {
            Text = "친구 공유 대화",
            FontSize = 11.5,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            VerticalAlignment = VerticalAlignment.Center
        });
        _listHost.Children.Add(friendHeader);

        if (_friendSessions.Count == 0)
        {
            _listHost.Children.Add(new TextBlock
            {
                Text = "공유 대화가 없습니다.",
                FontSize = 12,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(4, 0, 0, 8)
            });
        }
        else
        {
            foreach (var f in _friendSessions)
            {
                var sid = Str(f, "session_id");
                if (string.IsNullOrEmpty(sid)) continue;
                var fakeSession = Obj("session_id", sid, "name", Str(f, "friend_name", Str(f, "display_name", "친구 공유 대화")));
                _listHost.Children.Add(BuildSessionRow(fakeSession, isShared: true, isActive: sid == _activeSessionId));
            }
        }

        AddSectionHeader("일반 세션");
        if (generalOrder.Count == 0)
        {
            _listHost.Children.Add(new TextBlock
            {
                Text = "저장된 대화가 없습니다.",
                FontSize = 12,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(4, 2, 0, 4)
            });
        }
        else
        {
            foreach (var s in generalOrder)
                _listHost.Children.Add(BuildSessionRow(s, isShared: false, isActive: SessionId(s) == _activeSessionId));
        }
    }

    private void AddSectionHeader(string text)
    {
        _listHost.Children.Add(new TextBlock
        {
            Text = text,
            FontSize = 11.5,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted),
            Margin = new Thickness(2, 10, 0, 6)
        });
    }

    private UIElement BuildSessionRow(JsonObject s, bool isShared, bool isActive)
    {
        var t = _app.Theme.Current;
        var sid = SessionId(s);
        var title = Str(s, "name", Str(s, "title", "새 대화"));
        if (string.IsNullOrWhiteSpace(title)) title = "새 대화";
        bool pinned = Bool(s, "pinned");

        var grid = new Grid();
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

        var labelRow = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        if (isActive)
        {
            labelRow.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(999),
                Background = ThemeManager.ToBrush(t.PrimarySoft),
                Padding = new Thickness(6, 1, 6, 1),
                Margin = new Thickness(0, 0, 6, 0),
                Child = new TextBlock { Text = "열림", FontSize = 10, FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.Primary) }
            });
        }
        labelRow.Children.Add(new TextBlock
        {
            Text = title,
            TextTrimming = TextTrimming.CharacterEllipsis,
            MaxWidth = isActive ? 148 : 190,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            FontWeight = isActive ? FontWeights.SemiBold : FontWeights.Normal,
            VerticalAlignment = VerticalAlignment.Center
        });

        var selectBtn = new Button
        {
            Content = labelRow,
            Style = (Style)Application.Current.FindResource("TrayMenuItemStyle"),
            Padding = new Thickness(8, 7, 4, 7)
        };
        selectBtn.Click += (_, _) => SessionSelected?.Invoke(sid);
        Grid.SetColumn(selectBtn, 0);
        grid.Children.Add(selectBtn);

        var moreBtn = new Button
        {
            Content = "⋯",
            Width = 30,
            Height = 30,
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"),
            Background = Brushes.Transparent
        };
        moreBtn.Click += (_, _) =>
        {
            var menu = new ContextMenu();
            if (!isActive)
            {
                var splitItem = new MenuItem { Header = "분할 화면으로 열기" };
                splitItem.Click += (_, _) => SplitSessionRequested?.Invoke(sid);
                menu.Items.Add(splitItem);
            }
            if (!isShared)
            {
                var pinItem = new MenuItem { Header = pinned ? "고정 해제" : "상단 고정" };
                pinItem.Click += async (_, _) =>
                {
                    try
                    {
                        await _app.Gateway.PatchAsync($"{GatewayClient.SessionsPath}/{sid}", Obj("pinned", !pinned));
                        RefreshRequested?.Invoke();
                    }
                    catch { }
                };
                var tagItem = new MenuItem { Header = "태그 설정" };
                tagItem.Click += (_, _) => EditTags(sid);

                var renameItem = new MenuItem { Header = "이름 변경" };
                renameItem.Click += async (_, _) => await RenameSessionAsync(sid, title);

                var deleteItem = new MenuItem { Header = "삭제" };
                deleteItem.Click += async (_, _) =>
                {
                    if (MessageBox.Show($"'{title}' 대화를 삭제할까요?", "대화 삭제", MessageBoxButton.YesNo, MessageBoxImage.Warning) == MessageBoxResult.Yes)
                    {
                        try
                        {
                            await _app.Gateway.DeleteAsync($"{GatewayClient.SessionsPath}/{sid}");
                            RefreshRequested?.Invoke();
                        }
                        catch { }
                    }
                };
                menu.Items.Add(pinItem);
                menu.Items.Add(tagItem);
                menu.Items.Add(renameItem);
                menu.Items.Add(new Separator());
                menu.Items.Add(deleteItem);
            }
            else
            {
                var resetItem = new MenuItem { Header = "공유 대화 초기화" };
                resetItem.Click += async (_, _) =>
                {
                    if (MessageBox.Show("공유 대화 맥락을 초기화할까요?", "초기화", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                    {
                        try
                        {
                            await _app.Gateway.PostAsync($"/v1/friends/sessions/{Uri.EscapeDataString(sid)}/reset", Obj());
                            RefreshRequested?.Invoke();
                        }
                        catch { }
                    }
                };
                menu.Items.Add(resetItem);
            }

            menu.PlacementTarget = moreBtn;
            menu.IsOpen = true;
        };
        Grid.SetColumn(moreBtn, 1);
        grid.Children.Add(moreBtn);

        var rowBorder = new Border
        {
            CornerRadius = new CornerRadius(10),
            Background = isActive ? ThemeManager.ToBrush(t.PrimarySoft.WithAlpha(130)) : Brushes.Transparent,
            BorderBrush = isActive ? ThemeManager.ToBrush(t.Primary) : Brushes.Transparent,
            BorderThickness = isActive ? new Thickness(3, 0, 0, 0) : new Thickness(0),
            Margin = new Thickness(0, 0, 0, 2),
            Child = grid
        };
        return rowBorder;
    }

    private void EditTags(string sid)
    {
        var map = _app.Prefs.GetSessionTags();
        var current = map.TryGetValue(sid, out var list) ? string.Join(", ", list) : "";
        var input = SimplePrompt("태그 설정", "쉼표로 구분해 태그를 입력하세요.", current);
        if (input is null) return;
        _app.Prefs.SetSessionTags(sid, input.Split(',', StringSplitOptions.RemoveEmptyEntries));
        Render();
    }

    private async Task RenameSessionAsync(string sid, string currentName)
    {
        var input = SimplePrompt("대화 이름 변경", "새 대화 이름을 입력하세요.", currentName);
        if (string.IsNullOrWhiteSpace(input)) return;
        try
        {
            await _app.Gateway.PatchAsync($"{GatewayClient.SessionsPath}/{sid}", Obj("name", input.Trim()));
            RefreshRequested?.Invoke();
        }
        catch { }
    }

    private string? SimplePrompt(string title, string desc, string initial)
    {
        string? res = null;
        var win = new Window
        {
            Title = title,
            Width = 380,
            SizeToContent = SizeToContent.Height,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Window.GetWindow(this),
            Background = ThemeManager.ToBrush(_app.Theme.Current.BgBase)
        };
        var sp = new StackPanel { Margin = new Thickness(16) };
        sp.Children.Add(new TextBlock { Text = desc, Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted), Margin = new Thickness(0, 0, 0, 8) });
        var tb = new TextBox { Text = initial, Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 0, 0, 12) };
        var btns = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var cancel = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var save = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        cancel.Click += (_, _) => win.Close();
        save.Click += (_, _) => { res = tb.Text; win.Close(); };
        btns.Children.Add(cancel);
        btns.Children.Add(save);
        sp.Children.Add(tb);
        sp.Children.Add(btns);
        win.Content = sp;
        win.ShowDialog();
        return res;
    }
}
