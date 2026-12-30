using System.Windows.Controls.Primitives;
using System.Windows.Automation;
using MaruiWindowsNative.Core.Theme;
using System.Windows.Documents;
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
    private JsonObject _active = new();
    private List<SessionTag> _tags = new();
    private readonly HashSet<string> _expanded = new();
    private HashSet<string> _unread = new();
    private bool _running;
    private bool _hasMore;
    public bool CanSplit { get; set; }
    public event Action? MoreRequested;
    public event Action<string>? Removed;
    public event Action<string>? SharedReset;
    public event Action<string>? Notice;
    private Style StyleFor(string name) => (Style)FindResource(name);
    private Brush MainInk => ThemeManager.ToBrush(_app.Theme.Current.TextMain);
    private Brush Muted => ThemeManager.ToBrush(_app.Theme.Current.TextMuted);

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
        Width = 320;
        BorderThickness = new Thickness(0, 0, 1, 0);

        var dock = new DockPanel();

        // Bottom fixed bar: Settings on left, Updates + Keys on right
        var bottomBar = new DockPanel { Margin = new Thickness(10, 8, 10, 8) };
        var settingsBtn = new Button
        {
            Content = AppIcon.Label("settings", "설정"),
            Style = (Style)Application.Current.FindResource("TrayMenuItemStyle"),
            FontWeight = FontWeights.Bold
        };
        settingsBtn.Click += (_, _) => SettingsRequested?.Invoke();

        var rightIcons = new StackPanel { Orientation = Orientation.Horizontal };
        var updatesBtn = new Button
        {
            Content = AppIcon.Get("updates"), Width = 44, Height = 44,
            ToolTip = "업데이트 내역",
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle")
        };
        updatesBtn.Click += (_, _) => UpdatesRequested?.Invoke();
        var keysBtn = new Button
        {
            Content = AppIcon.Get("key"), Width = 44, Height = 44,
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

        _listHost = new StackPanel { Margin = new Thickness(16) };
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
            Background = ThemeManager.ToBrush(t.ChatChrome);
            BorderBrush = ThemeManager.ToBrush(t.Border);
            bottomWrap.BorderBrush = ThemeManager.ToBrush(t.Border);
            settingsBtn.Foreground = ThemeManager.ToBrush(t.TextMain);
        }

        ApplyColors();
        _app.Theme.ThemeChanged += () => Dispatcher.InvokeAsync(() => { ApplyColors(); Render(); });
    }

    public void UpdateData(List<JsonObject> sessions, List<JsonObject> friends, int requests, bool more,
        HashSet<string> unread, JsonObject active, bool running)
    {
        _sessions = sessions;
        _friendSessions = friends;
        _pendingFriendRequests = requests;
        _hasMore = more;
        _unread = unread;
        SetActiveSession(active, running);
    }

    public void SetActiveSession(JsonObject active, bool running)
    {
        _active = active;
        _running = running;
        _unread.Remove(SessionId(active));
        Render();
    }

    public void Clear()
    {
        _active = new();
        _expanded.Clear();
        _unread.Clear();
        _tags.Clear();
        _listHost.Children.Clear();
    }

    private TextBlock Label(string text, double size, bool bold = false) => new()
    {
        Text = text, FontSize = size, VerticalAlignment = VerticalAlignment.Center,
        FontWeight = bold ? FontWeights.SemiBold : FontWeights.Normal,
        Foreground = MainInk, TextTrimming = TextTrimming.CharacterEllipsis
    };

    private Border Badge(string text, bool primary)
    {
        var t = _app.Theme.Current;
        var label = Label(text, 12, true);
        label.Foreground = ThemeManager.ToBrush(primary ? t.ApprovalEmphasis : t.SecondarySoftReadable);
        return new Border
        {
            Child = label, CornerRadius = new CornerRadius(14), Padding = new Thickness(8, 3, 8, 3),
            Background = ThemeManager.ToBrush(primary ? t.PrimarySoft : t.SecondarySoft),
            VerticalAlignment = VerticalAlignment.Center
        };
    }

    private void Heading(string text, FrameworkElement? action = null, bool title = false)
    {
        var row = new DockPanel { Margin = title ? new Thickness(0, 0, 0, 12) : new Thickness(0, 14, 0, 6) };
        if (action != null)
        {
            DockPanel.SetDock(action, Dock.Right);
            row.Children.Add(action);
        }
        row.Children.Add(Label(text, title ? _app.Prefs.FontSize + 4 : _app.Prefs.FontSize * .9, true));
        _listHost.Children.Add(row);
    }

    private TextBlock Empty(string message) => new()
    {
        Text = message, Foreground = Muted, FontSize = 14, Margin = new Thickness(6, 6, 0, 8)
    };

    private Button ActionButton(string name, Action action)
    {
        var b = new Button { Content = name, Style = StyleFor("PlainTextButtonStyle"), FontSize = 14 };
        b.Click += (_, _) => action();
        return b;
    }

    private void Render()
    {
        _listHost.Children.Clear();
        _tags = _app.Prefs.ReadTags();
        var t = _app.Theme.Current;
        Heading("대화 세션", Badge("일반", true), true);
        var start = new Button
        {
            Content = AppIcon.Label("chat", "＋ 새 대화 시작"), Style = StyleFor("TrayMenuItemStyle"),
            HorizontalContentAlignment = HorizontalAlignment.Center, Background = ThemeManager.ToBrush(t.BgSubtle),
            FontSize = _app.Prefs.FontSize, FontWeight = FontWeights.SemiBold, MinHeight = 46,
            Margin = new Thickness(0, 0, 0, 12)
        };
        start.Click += (_, _) => NewChatRequested?.Invoke();
        _listHost.Children.Add(start);

        var sections = ConversationData.Sections(_sessions, _active);
        if (sections.Pinned.Count != 0)
        {
            Heading("고정된 세션");
            foreach (var s in sections.Pinned) _listHost.Children.Add(SessionRow(s));
        }

        var friends = _friendSessions.Select(ConversationData.SharedSession)
            .Where(f => SessionId(f).Length > 0).ToList();
        Heading("태그");
        if (_tags.Count == 0) _listHost.Children.Add(Empty("등록된 태그가 없습니다."));
        var all = sections.Pinned.Concat(sections.Regular).Concat(friends).DistinctBy(SessionId).ToList();
        foreach (var tag in _tags) AddFolder(tag, all.Where(s => tag.Members.Contains(SessionId(s))).ToList());

        var manage = _pendingFriendRequests > 0 ? $"친구 관리 ({_pendingFriendRequests})" : "친구 관리";
        Heading("친구 공유 대화", ActionButton(manage, () => FriendsManageRequested?.Invoke()));
        if (friends.Count == 0) _listHost.Children.Add(Empty("친구가 없습니다."));
        foreach (var friend in friends) _listHost.Children.Add(SessionRow(friend));

        Heading("일반 세션");
        if (sections.Regular.Count == 0) _listHost.Children.Add(Empty("저장된 대화가 없습니다."));
        foreach (var s in sections.Regular) _listHost.Children.Add(SessionRow(s));
        if (_hasMore) _listHost.Children.Add(ActionButton("더 보기", () => MoreRequested?.Invoke()));
    }

    private FrameworkElement TagLabel(SessionTag tag)
    {
        var row = new DockPanel();
        var icon = AppIcon.Get("tag_filled", 16);
        TextElement.SetForeground(icon, ThemeManager.ToBrush(RgbColor.Parse(tag.Color)));
        icon.Margin = new Thickness(0, 0, 10, 0);
        row.Children.Add(icon);
        row.Children.Add(Label(tag.Name, _app.Prefs.FontSize));
        return row;
    }

    private void AddFolder(SessionTag tag, List<JsonObject> members)
    {
        var row = new DockPanel();
        var arrow = AppIcon.Get("chevron_small", 16);
        arrow.RenderTransformOrigin = new Point(.5, .5);
        DockPanel.SetDock(arrow, Dock.Right);
        row.Children.Add(arrow);
        var count = Label(members.Count.ToString(), 13);
        count.Foreground = Muted;
        count.Margin = new Thickness(6, 0, 8, 0);
        DockPanel.SetDock(count, Dock.Right);
        row.Children.Add(count);
        row.Children.Add(TagLabel(tag));
        var toggle = new Button { Style = StyleFor("TrayMenuItemStyle"), Content = row, MinHeight = 44 };
        var group = new StackPanel();
        void Draw()
        {
            bool open = _expanded.Contains(tag.Name);
            arrow.RenderTransform = new RotateTransform(open ? 90 : 0);
            AutomationProperties.SetName(toggle, $"{tag.Name} {members.Count}개 " + (open ? "펼침" : "접힘"));
            group.Children.Clear();
            if (!open) return;
            if (members.Count == 0) group.Children.Add(Empty("포함된 대화가 없습니다."));
            foreach (var s in members) group.Children.Add(SessionRow(s));
        }
        toggle.Click += (_, _) => { if (!_expanded.Add(tag.Name)) _expanded.Remove(tag.Name); Draw(); };
        Draw();
        _listHost.Children.Add(toggle);
        _listHost.Children.Add(group);
    }

    private Border SessionRow(JsonObject session)
    {
        var t = _app.Theme.Current;
        string sid = SessionId(session);
        bool active = sid == SessionId(_active);
        string name = Str(session, "name").Trim();
        if (name.Length == 0) name = "이름 없는 대화";
        var row = new DockPanel();
        var more = new Button { Style = StyleFor("PlainIconButtonStyle"), Content = AppIcon.Get("more"), Width = 44, Height = 44, ToolTip = name + " 더보기" };
        AutomationProperties.SetName(more, name + " 더보기");
        more.Click += (_, _) => Actions(more, session, name);
        DockPanel.SetDock(more, Dock.Right);
        row.Children.Add(more);
        var content = new DockPanel();
        var age = Label(active && _running ? "응답 중" : _unread.Contains(sid) ? "답변 완료" :
            ConversationData.Age(session, DateTimeOffset.Now), 12);
        age.Foreground = Muted;
        DockPanel.SetDock(age, Dock.Right);
        content.Children.Add(age);
        if (active)
        {
            var badge = Badge("열림", false);
            badge.Margin = new Thickness(0, 0, 6, 0);
            DockPanel.SetDock(badge, Dock.Right);
            content.Children.Add(badge);
        }
        foreach (var tag in _tags.Where(t => t.Members.Contains(sid)).Take(3).Reverse())
        {
            var dot = new Border { Width = 7, Height = 7, CornerRadius = new CornerRadius(4), ToolTip = tag.Name,
                Margin = new Thickness(0, 0, 4, 0), Background = ThemeManager.ToBrush(RgbColor.Parse(tag.Color)) };
            DockPanel.SetDock(dot, Dock.Right);
            content.Children.Add(dot);
        }
        var title = Label(name, _app.Prefs.FontSize, active);
        title.Margin = new Thickness(0, 0, 8, 0);
        content.Children.Add(title);
        var select = new Button { Content = content, Style = StyleFor("TrayMenuItemStyle"), ToolTip = name,
            Padding = new Thickness(8, 0, 0, 0), MinHeight = 50 };
        AutomationProperties.SetName(select, name);
        select.Click += (_, _) => SessionSelected?.Invoke(sid);
        row.Children.Add(select);
        return new Border
        {
            Child = row, CornerRadius = new CornerRadius(12),
            Background = active ? ThemeManager.ToBrush(t.PrimarySoft) : Brushes.Transparent,
            BorderThickness = new Thickness(active ? 3 : 0, 0, 0, 0), BorderBrush = ThemeManager.ToBrush(t.Primary)
        };
    }

    private void Actions(Button anchor, JsonObject session, string name)
    {
        string sid = SessionId(session);
        bool pinned = ConversationData.Pinned(session), shared = session["shared"] != null;
        var gateway = _app.Gateway;
        var bar = new StackPanel { Orientation = Orientation.Horizontal };
        var popup = new Popup
        {
            PlacementTarget = anchor, Placement = PlacementMode.Bottom, StaysOpen = false,
            AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade,
            Child = new Border { Style = StyleFor("DropdownSurface"), Child = bar }
        };
        void Icon(string icon, string label, Action action, Brush? color = null)
        {
            var button = new Button { Content = AppIcon.Get(icon), ToolTip = label, Style = StyleFor("PlainIconButtonStyle"),
                Width = 42, Height = 42, Foreground = color ?? MainInk };
            AutomationProperties.SetName(button, label);
            button.Click += (_, _) =>
            {
                popup.IsOpen = false;
                if (_app.Gateway == gateway) action();
            };
            bar.Children.Add(button);
        }
        async Task Change(Func<Task> update, Action? success = null)
        {
            try
            {
                await update();
                if (_app.Gateway != gateway) return;
                success?.Invoke();
                RefreshRequested?.Invoke();
            }
            catch (Exception ex) { Report(ex); }
        }
        if (CanSplit && sid != SessionId(_active)) Icon("split", "화면 분할", () => SplitSessionRequested?.Invoke(sid));
        string path = $"{GatewayClient.SessionsPath}/{sid}";
        Icon(pinned ? "pinned" : "pin", pinned ? "고정 해제" : "상단에 고정",
            () => _ = Change(() => gateway.PatchAsync(path, Obj("pinned", !pinned))),
            pinned ? ThemeManager.ToBrush(_app.Theme.Current.Primary) : MainInk);
        Icon("tag", "태그", () => EditTags(sid));
        Icon("edit", "이름 변경", () => _ = RenameSessionAsync(sid, name));
        if (shared)
            Icon("reload", "대화 초기화", () =>
            {
                if (Confirm($"{name}의 공유 대화 기록과 AI 문맥을 모두 초기화할까요?", "초기화"))
                    _ = Change(() => gateway.PostAsync($"/v1/friends/sessions/{Uri.EscapeDataString(sid)}/reset", Obj()),
                        () => SharedReset?.Invoke(sid));
            });
        else
            Icon("remove_item", "삭제", () =>
            {
                if (Confirm($"{name}의 대화 기록, 첨부 원본과 생성 파일, 임시 비밀값이 삭제됩니다. 예약과 예약 실행 내역은 유지됩니다.", "삭제"))
                    _ = Change(() => gateway.DeleteAsync(path), () => Removed?.Invoke(sid));
            }, ThemeManager.ToBrush(_app.Theme.Current.Danger));
        popup.Opened += (_, _) => bar.Children[0].Focus();
        popup.PreviewKeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Escape) popup.IsOpen = false; };
        popup.IsOpen = true;
    }

    private void Report(Exception ex) => Notice?.Invoke("대화 목록 변경 실패: " + ex.Message);

    private bool Confirm(string message, string action) =>
        MaruiDialog.Show(Window.GetWindow(this), message, action, MessageBoxButton.YesNo, MessageBoxImage.Warning) == MessageBoxResult.Yes;

    private Window Dialog(Window owner, string title, StackPanel body, WrapPanel actions)
    {
        var panel = new DockPanel { Margin = new Thickness(18) };
        var heading = Label(title, 18, true);
        heading.Margin = new Thickness(0, 0, 0, 12);
        DockPanel.SetDock(heading, Dock.Top);
        panel.Children.Add(heading);
        actions.HorizontalAlignment = HorizontalAlignment.Right;
        actions.Margin = new Thickness(0, 12, 0, 0);
        DockPanel.SetDock(actions, Dock.Bottom);
        panel.Children.Add(actions);
        panel.Children.Add(new ScrollViewer { Content = body, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled });
        return new Window
        {
            Title = title, Owner = owner, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Width = Math.Min(390, owner.ActualWidth), MaxHeight = Math.Min(600, SystemParameters.WorkArea.Height * .85),
            SizeToContent = SizeToContent.Height, Background = ThemeManager.ToBrush(_app.Theme.Current.BgBase),
            Foreground = MainInk, FontFamily = _app.Theme.CurrentFont, FontSize = _app.Prefs.FontSize, Content = panel
        };
    }

    private void EditTags(string sid)
    {
        var tags = _app.Prefs.ReadTags();
        var body = new StackPanel();
        var actions = new WrapPanel();
        var win = Dialog(Window.GetWindow(this), "태그 설정", body, actions);
        void Draw()
        {
            body.Children.Clear();
            foreach (var tag in tags)
            {
                var row = new DockPanel { Margin = new Thickness(0, 6, 0, 6) };
                var edit = ActionButton("편집", () => { EditTag(win, tags, tag, sid); Draw(); });
                DockPanel.SetDock(edit, Dock.Right);
                row.Children.Add(edit);
                var toggle = new CheckBox { Style = StyleFor("ToggleSwitchStyle"), IsChecked = tag.Members.Contains(sid) };
                AutomationProperties.SetName(toggle, tag.Name);
                toggle.Checked += (_, _) => tag.Members.Add(sid);
                toggle.Unchecked += (_, _) => tag.Members.Remove(sid);
                DockPanel.SetDock(toggle, Dock.Right);
                row.Children.Add(toggle);
                var name = new Button { Content = TagLabel(tag), Style = StyleFor("TrayMenuItemStyle") };
                name.Click += (_, _) => toggle.IsChecked = !toggle.IsChecked;
                row.Children.Add(name);
                body.Children.Add(row);
            }
            body.Children.Add(ActionButton("＋ 새 태그 만들기", () => { EditTag(win, tags, null, sid); Draw(); }));
        }
        Draw();
        actions.Children.Add(ActionButton("취소", win.Close));
        actions.Children.Add(ActionButton("적용", () =>
        {
            try { _app.Prefs.SaveTags(tags); }
            catch (Exception ex)
            {
                MaruiDialog.Show(win, "태그를 저장하지 못했습니다. " + ex.Message, "태그 설정");
                return;
            }
            win.Close();
            Render();
        }));
        win.ShowDialog();
    }

    private void EditTag(Window owner, List<SessionTag> tags, SessionTag? old, string sid)
    {
        var body = new StackPanel();
        var actions = new WrapPanel();
        var win = Dialog(owner, "태그 편집", body, actions);
        var field = new TextBox { Text = old?.Name ?? "", MaxLength = 30, Padding = new Thickness(8),
            Margin = new Thickness(0, 6, 0, 14) };
        var colors = new ComboBox { Margin = new Thickness(0, 6, 0, 8) };
        foreach (var item in SessionTag.Palette) colors.Items.Add(item.Name);
        int index = Array.FindIndex(SessionTag.Palette, c => string.Equals(c.Hex, old?.Color, StringComparison.OrdinalIgnoreCase));
        colors.SelectedIndex = index >= 0 ? index : tags.Count % SessionTag.Palette.Length;
        var preview = new Border { Width = 20, Height = 20, CornerRadius = new CornerRadius(10),
            HorizontalAlignment = HorizontalAlignment.Left };
        void Paint() => preview.Background = ThemeManager.ToBrush(RgbColor.Parse(SessionTag.Palette[colors.SelectedIndex].Hex));
        colors.SelectionChanged += (_, _) => Paint();
        Paint();
        var error = Label("", 13);
        error.Foreground = ThemeManager.ToBrush(_app.Theme.Current.Danger);
        body.Children.Add(Label("이름", 14));
        body.Children.Add(field);
        body.Children.Add(Label("색상", 14));
        body.Children.Add(colors);
        body.Children.Add(preview);
        body.Children.Add(error);
        if (old != null)
        {
            var remove = ActionButton("삭제", () =>
            {
                if (MaruiDialog.Show(win, "모든 대화에서 이 태그를 삭제할까요?", "삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                tags.Remove(old);
                win.Close();
            });
            remove.Foreground = error.Foreground;
            actions.Children.Add(remove);
        }
        actions.Children.Add(ActionButton("취소", win.Close));
        actions.Children.Add(ActionButton("저장", () =>
        {
            var name = field.Text.Trim();
            if (name.Length == 0 || tags.Any(x => x != old && x.Name == name))
            {
                error.Text = "비어 있지 않은 새 이름을 입력하세요.";
                return;
            }
            var tag = new SessionTag(name, SessionTag.Palette[colors.SelectedIndex].Hex, old?.Members ?? new() { sid });
            if (old is null) tags.Add(tag);
            else tags[tags.IndexOf(old)] = tag;
            win.Close();
        }));
        win.ShowDialog();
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
        catch (Exception ex) { Report(ex); }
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
