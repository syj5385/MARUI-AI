using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Assets;
using MaruiWindowsNative.Core.Services;
using MaruiWindowsNative.Core.Theme;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

/// <summary>
/// Grouped-card Settings Hub mirroring Android Settings.java (without smartphone data, app icon switcher, or self-updater).
/// </summary>
public sealed partial class SettingsPanel : UserControl
{
    private readonly App _app;
    private readonly List<JsonObject> _models;
    private readonly Grid _contentHost;
    private readonly Stack<(string Title, UIElement Page)> _navStack = new();
    private readonly TextBlock _pageTitle;
    private readonly Button _backBtn;
    private DispatcherTimer? _runnerTimer;

    public event Action? LogoutRequested;
    public event Action<string>? OpenSharedChatRequested;
    public event Action? FriendsChanged;
    public event Action<int>? AttachmentLimitChanged;
    public event Action? DisplaySettingsChanged;

    public SettingsPanel(App app, List<JsonObject> models)
    {
        _app = app;
        _models = models;
        Resources.MergedDictionaries.Add(new ResourceDictionary
        {
            Source = new Uri("pack://application:,,,/MaruiWindowsNative;component/Views/SettingsResources.xaml")
        });
        Focusable = true;
        HorizontalContentAlignment = HorizontalAlignment.Stretch;
        VerticalContentAlignment = VerticalAlignment.Stretch;
        SetResourceReference(FontFamilyProperty, "AppFontFamily");
        SetResourceReference(FontSizeProperty, "AppFontSize");
        SetResourceReference(ForegroundProperty, "TextMainBrush");
        System.Windows.Input.KeyboardNavigation.SetTabNavigation(this, System.Windows.Input.KeyboardNavigationMode.Cycle);
        var layer = new Grid { Background = new SolidColorBrush(Color.FromArgb(102, 0, 0, 0)) };
        Surface = new Border { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        layer.Children.Add(Surface);
        layer.MouseLeftButtonDown += (_, e) => { if (e.OriginalSource == layer) { e.Handled = true; Back(); } };
        SizeChanged += (_, _) => ResizeSurface();
        Content = layer;

        var dock = new DockPanel();

        // Top bar
        var header = new DockPanel { Height = 52, Margin = new Thickness(16, 0, 6, 0) };
        _backBtn = new Button
        {
            Content = AppIcon.Get("back"),
            ToolTip = "뒤로",
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"),
            Visibility = Visibility.Collapsed,
            Margin = new Thickness(0, 0, 6, 0)
        };
        _backBtn.Click += (_, _) => Back();
        PreviewMouseDown += (_, e) =>
        {
            if (e.ChangedButton is not (System.Windows.Input.MouseButton.XButton1 or System.Windows.Input.MouseButton.XButton2)) return;
            MouseNavigate(e.ChangedButton);
            e.Handled = true;
        };
        KeyDown += (_, e) =>
        {
            if (e.Key != System.Windows.Input.Key.Escape || e.Handled) return;
            Back();
            e.Handled = true;
        };
        _pageTitle = new TextBlock { Text = "설정", FontSize = 18, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center };
        var closeBtn = new Button { Content = AppIcon.Get("close"), ToolTip = "닫기", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle") };
        closeBtn.Click += (_, _) => Close();

        DockPanel.SetDock(_backBtn, Dock.Left);
        DockPanel.SetDock(closeBtn, Dock.Right);
        header.Children.Add(_backBtn);
        header.Children.Add(closeBtn);
        header.Children.Add(_pageTitle);

        var headerWrap = new Border { BorderThickness = new Thickness(0, 0, 0, 1), Child = header };
        DockPanel.SetDock(headerWrap, Dock.Top);
        dock.Children.Add(headerWrap);

        _contentHost = new Grid();
        var columns = new DockPanel();
        _rail.BorderBrush = ThemeManager.ToBrush(_app.Theme.Current.Border);
        columns.Children.Add(_rail);
        columns.Children.Add(_contentHost);
        dock.Children.Add(columns);
        Surface.Child = dock;

        void ApplyTheme()
        {
            var t = _app.Theme.Current;
            ResizeSurface();
            Surface.BorderBrush = ThemeManager.ToBrush(t.Border);
            headerWrap.BorderBrush = ThemeManager.ToBrush(t.Border);
            _pageTitle.Foreground = ThemeManager.ToBrush(t.TextMain);
        }

        ApplyTheme();
        void RefreshColors() => Dispatcher.InvokeAsync(ApplyTheme);
        Loaded += (_, _) => { _app.Theme.ThemeChanged += RefreshColors; ApplyTheme(); Focus(); };
        Unloaded += (_, _) => { _app.Theme.ThemeChanged -= RefreshColors; _runnerTimer?.Stop(); };

        ShowHub();
    }

    public Border Surface { get; }
    public event Action? CloseRequested;
    public event Action<int>? UnreadCountChanged;
    private Window Host => Window.GetWindow(this);
    public void Close() => CloseRequested?.Invoke();
    // Only Forward restores a previously exited child. Sibling selections are never ancestors.
    private sealed record Route(string Title, UIElement Page, (string Title, UIElement Page)[] Parents,
        (MenuPage Menu, Button? Selected)[] Selection);
    private readonly Stack<Route> _forward = new();

    private Route CurrentRoute() => new(_pageTitle.Text, _contentHost.Children[0], _navStack.ToArray(),
        _navStack.Select(x=>x.Page).OfType<MenuPage>().Select(m=>(m,m.Selected)).ToArray());

    private void RestoreRoute(Route route)
    {
        _rail.Child = null;
        _contentHost.Children.Clear();
        _navStack.Clear();
        foreach (var parent in route.Parents.Reverse()) _navStack.Push(parent);
        foreach (var (menu, selected) in route.Selection)
        {
            menu.Selected?.ClearValue(BackgroundProperty);
            menu.Selected = selected;
            if (selected != null) selected.Background = ThemeManager.ToBrush(_app.Theme.Current.PrimarySoft);
        }
        _contentHost.Children.Add(route.Page);
        _pageTitle.Text = route.Title;
        _backBtn.Visibility = _navStack.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        ResizeSurface();
    }

    public void Back()
    {
        if (!Surface.IsEnabled || _contentHost.Children.Count == 0) return;
        var current = CurrentRoute();
        // The visible rail and its detail form a single level in a wide window.
        if (_rail.Child != null && _navStack.Count > 0) _navStack.Pop();
        if (_navStack.Count == 0) { Close(); return; }
        _forward.Push(current);
        PopPage();
        if (ShowSettingsRail && _contentHost.Children[0] is MenuPage)
        {
            var pending = _forward.ToArray();
            ResizeSurface();
            _forward.Clear();
            foreach (var entry in pending.Reverse()) _forward.Push(entry);
        }
    }

    internal void MouseNavigate(System.Windows.Input.MouseButton button)
    {
        if (button == System.Windows.Input.MouseButton.XButton1) Back();
        else if (button == System.Windows.Input.MouseButton.XButton2) Forward();
    }

    internal void Forward()
    {
        if (!Surface.IsEnabled || !_forward.TryPop(out var next)) return;
        RestoreRoute(next);
    }

    private readonly Border _rail = new() { BorderThickness = new Thickness(0, 0, 1, 0), Visibility = Visibility.Collapsed };
    private sealed class MenuPage : ScrollViewer
    {
        public MenuPage() => SetResourceReference(StyleProperty, typeof(ScrollViewer));
        public Action? First;
        public Button? Selected;
    }

    private void Choose(MenuPage menu, Button row, Action open)
    {
        if (_rail.Child == menu)
        {
            if (menu.Selected == row) return;
            _rail.Child = null;
            var previous = _navStack.Pop();
            _contentHost.Children.Clear();
            _contentHost.Children.Add(previous.Page);
            _pageTitle.Text = previous.Title;
        }
        if (menu.Selected != null) menu.Selected.ClearValue(BackgroundProperty);
        menu.Selected = row;
        row.Background = ThemeManager.ToBrush(_app.Theme.Current.PrimarySoft);
        open();
    }

    private Button IconAction(string icon, string label, Action action)
    {
        var b = new Button
        {
            Style = (Style)FindResource("PlainIconButtonStyle"),
            Content = AppIcon.Get(icon),
            Width = 44,
            Height = 44,
            ToolTip = label
        };
        System.Windows.Automation.AutomationProperties.SetName(b, label);
        b.Click += (_, _) => action();
        return b;
    }

    private Button MenuRow(string title, Action action)
    {
        var dock = new DockPanel();
        var arrow = Note("›");
        DockPanel.SetDock(arrow, Dock.Right);
        dock.Children.Add(arrow);
        dock.Children.Add(Note(title));
        var button = new Button
        {
            Content = dock,
            Style = (Style)FindResource("TrayMenuItemStyle"),
            Padding = new Thickness(14, 5, 14, 5),
            MinHeight = 50
        };
        System.Windows.Automation.AutomationProperties.SetName(button, title);
        button.SetResourceReference(FontSizeProperty, "AppFontSize");
        button.Click += (_, _) => action();
        return button;
    }

    private void Section(string title, params (string Label, Action Open)[] options)
    {
        var list = new StackPanel();
        var menu = new MenuPage
        {
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            Content = new Border
            {
                Child = list,
                CornerRadius = new CornerRadius(16),
                BorderThickness = new Thickness(1),
                VerticalAlignment = VerticalAlignment.Top,
                BorderBrush = ThemeManager.ToBrush(_app.Theme.Current.Border),
                Margin = new Thickness(16)
            }
        };
        foreach (var (label, open) in options)
        {
            Button row = null!;
            row = MenuRow(label, () => Choose(menu, row, open));
            menu.First ??= () => Choose(menu, row, open);
            if (list.Children.Count > 0) list.Children.Add(new Border { Height = 1, Background = ThemeManager.ToBrush(_app.Theme.Current.Border) });
            list.Children.Add(row);
        }
        PushPage(title, menu);
    }

    private Task<MessageBoxResult> ConfirmAsync(string message, string title, MessageBoxButton buttons,
        MessageBoxImage image = MessageBoxImage.None)
    {
        if (!IsLoaded || !Surface.IsEnabled || buttons != MessageBoxButton.YesNo) return Task.FromResult(MessageBoxResult.No);
        var layer = (Grid)Content;
        var previous = System.Windows.Input.Keyboard.FocusedElement;
        var result = new TaskCompletionSource<MessageBoxResult>(TaskCreationOptions.RunContinuationsAsynchronously);
        var overlay = new Grid { Background = new SolidColorBrush(Color.FromArgb(104, 0, 0, 0)), Focusable = true };
        var card = new Border
        {
            CornerRadius = new CornerRadius(18),
            Margin = new Thickness(16),
            MaxWidth = 480,
            VerticalAlignment = VerticalAlignment.Center,
            Padding = new Thickness(4)
        };
        card.SetResourceReference(Border.BackgroundProperty, "BgSurfaceBrush");
        var body = new StackPanel();
        body.Children.Add(new TextBlock { Text = title, FontWeight = FontWeights.Bold, TextWrapping = TextWrapping.Wrap });
        body.Children.Add(Note(message));
        card.Child = FormHost(body, out var actions);
        overlay.Children.Add(card);
        void Finish(MessageBoxResult answer)
        {
            if (!result.TrySetResult(answer)) return;
            layer.Children.Remove(overlay);
            Surface.IsEnabled = true;
            if (IsLoaded && previous is UIElement { IsVisible: true } target) target.Focus();
        }
        var cancel = MaruiDialog.Button("취소", () => Finish(MessageBoxResult.No));
        var ok = MaruiDialog.Button("확인", () => Finish(MessageBoxResult.Yes));
        if (image == MessageBoxImage.Warning) ok.SetResourceReference(ForegroundProperty, "DangerBrush");
        actions.Children.Add(cancel); actions.Children.Add(ok);
        overlay.KeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Escape) { e.Handled = true; Finish(MessageBoxResult.No); } };
        overlay.Unloaded += (_, _) => Finish(MessageBoxResult.No);
        Surface.IsEnabled = false;
        layer.Children.Add(overlay);
        cancel.Focus();
        return result.Task;
    }

    private void RefreshPage(Action rebuild)
    {
        _rail.Child = null;
        _contentHost.Children.Clear();
        rebuild();
    }

    private DockPanel FormHost(UIElement body, out WrapPanel actions)
    {
        var host = new DockPanel();
        actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(16, 6, 16, 10) };
        DockPanel.SetDock(actions, Dock.Bottom);
        host.Children.Add(actions);
        host.Children.Add(new ScrollViewer { Content = body, Padding = new Thickness(16), VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        return host;
    }

    private bool ShowSettingsRail => ActualWidth > 640 || (ActualWidth >= 600 && ActualHeight >= 480);

    private void ResizeSurface(bool openDefault = true)
    {
        bool full = ActualWidth <= 640 || _contentHost.Children.OfType<MarkdownEditor>().Any();
        Surface.Width = full ? ActualWidth : Math.Min(1152, ActualWidth - 32);
        Surface.Height = full ? ActualHeight : Math.Min(680, Math.Round(ActualHeight * .85));
        Surface.CornerRadius = new CornerRadius(full ? 0 : 20);
        Surface.BorderThickness = new Thickness(full ? 0 : 1);
        Surface.Background = ThemeManager.ToBrush(full ? _app.Theme.Current.BgBase : _app.Theme.Current.BgSurface);
        var active = _contentHost.Children.OfType<UIElement>().FirstOrDefault();
        var menu = ShowSettingsRail && active is not MarkdownEditor && active is not MenuPage && _navStack.TryPeek(out var prev) ? prev.Page as MenuPage : null;
        // Reserve the overlay thumb's eight visible pixels outside the 16 DIP menu gutter.
        if (active is MenuPage standalone) standalone.Padding = new Thickness(0);
        if (menu != null) menu.Padding = new Thickness(0, 0, 8, 0);
        _rail.Width = 240;
        if (_rail.Child != menu) _rail.Child = menu;
        _rail.Visibility = menu == null ? Visibility.Collapsed : Visibility.Visible;
        if (openDefault && ShowSettingsRail && active is MenuPage landing) landing.First?.Invoke();
    }

    private void PushPage(string title, UIElement page)
    {
        _forward.Clear();
        _runnerTimer?.Stop();
        _rail.Child = null;
        if (_contentHost.Children.Count > 0)
            _navStack.Push((_pageTitle.Text, _contentHost.Children[0]));
        _contentHost.Children.Clear();
        _contentHost.Children.Add(page);
        _pageTitle.Text = title;
        ResizeSurface();
        _backBtn.Visibility = _navStack.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private void PopPage()
    {
        _runnerTimer?.Stop();
        if (_navStack.Count == 0) return;
        _rail.Child = null;
        var prev = _navStack.Pop();
        _contentHost.Children.Clear();
        _contentHost.Children.Add(prev.Page);
        if (prev.Page is MenuPage returned && returned.Selected is Button selected)
        {
            selected.Focus();
            selected.BringIntoView();
        }
        _pageTitle.Text = prev.Title;
        ResizeSurface(false);
        _backBtn.Visibility = _navStack.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    public void OpenDirect(Action<SettingsPanel> open)
    {
        open(this);
        _navStack.Clear();
        _backBtn.Visibility = Visibility.Collapsed;
    }

    public void ShowFriends()
    {
        var friends = new FriendsPage(_app);
        friends.OpenSharedChatRequested += sid => { Close(); OpenSharedChatRequested?.Invoke(sid); };
        friends.FriendsChanged += () => FriendsChanged?.Invoke();
        PushPage("친구 관리", friends);
    }

    public void ShowFeedback()
    {
        var host = new DockPanel { Margin = new Thickness(16, 4, 16, 8) };
        var list = new StackPanel();
        var scroll = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = list };
        int generation = 0;
        var tools = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        tools.Children.Add(IconAction("add", "개선 요구 작성", () => Edit(null)));
        tools.Children.Add(IconAction("reload", "목록 새로고침", () => _ = Load()));
        DockPanel.SetDock(tools, Dock.Top);
        host.Children.Add(tools);
        host.Children.Add(scroll);

        async Task Load(long before = 0)
        {
            int version = ++generation;
            try
            {
                var data = await _app.Gateway.GetAsync(GatewayClient.ImprovementsPath + (before == 0 ? "" : "?before=" + before));
                if (generation != version) return;
                if (before == 0) { list.Children.Clear(); scroll.ScrollToTop(); }
                foreach (var item in Rows(data,"items"))
                {
                    string title = Str(item, "title", Str(item, "content"));
                    var stack = new StackPanel();
                    var label = Note(title);
                    label.FontWeight = FontWeights.SemiBold;
                    stack.Children.Add(label);
                    var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
                    actions.Children.Add(IconAction("edit", title+" 편집", () => Edit(item)));
                    var delete = IconAction("remove_item", title+" 삭제", () => {});
                    delete.SetResourceReference(ForegroundProperty, "DangerBrush");
                    delete.Click += async (_,_) =>
                    {
                        if (await ConfirmAsync("‘"+title+"’ 개선 요구사항을 삭제할까요?", "삭제", MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes) return;
                        actions.IsEnabled = false;
                        try
                        {
                            await _app.Gateway.DeleteAsync(GatewayClient.ImprovementsPath+"/"+Str(item,"id"));
                            await Load();
                        }
                        catch (Exception ex) { MaruiDialog.Show("삭제 실패 · "+ex.Message); }
                        finally { actions.IsEnabled = true; }
                    };
                    actions.Children.Add(delete);
                    stack.Children.Add(actions);
                    list.Children.Add(ListCard(stack));
                }
                if (list.Children.Count == 0) list.Children.Add(Note("아직 등록된 개선 요구사항이 없습니다."));
                if (Long(data,"next_before") is > 0 and var cursor)
                {
                    var more = MaruiDialog.Button("더 보기", () => {});
                    more.Click += async (_,_) => { list.Children.Remove(more); await Load(cursor); };
                    list.Children.Add(more);
                }
            }
            catch (Exception ex)
            {
                if (version == generation) list.Children.Add(Note("불러오기 실패 · " + ex.Message));
            }
        }

        void Edit(JsonObject? item)
        {
            var form = new StackPanel();
            var editor = FormHost(form, out var actions);
            form.Children.Add(Note("다른 사용자도 편집하고 삭제할 수 있습니다. 개인정보나 키는 적지 마세요."));
            var title = Field(form,"제목",Str(item,"title"),50);
            var text = Field(form,"내용",Str(item,"content"),1000);
            text.AcceptsReturn = true; text.TextWrapping = TextWrapping.Wrap; text.MinLines = 8;
            var counter = Note(""); form.Children.Add(counter);
            string id = Guid.NewGuid().ToString("D");
            actions.Children.Add(MaruiDialog.Button("취소", PopPage));
            var submit = SaveAction(item == null ? "등록" : "저장", async () =>
            {
                form.IsEnabled = actions.IsEnabled = false;
                try
                {
                    var body = Obj("title",title.Text.Trim(),"content",text.Text.Trim());
                    if (item == null)
                    {
                        body["request_id"] = id;
                        await _app.Gateway.PostAsync(GatewayClient.ImprovementsPath,body);
                    }
                    else await _app.Gateway.PutAsync(GatewayClient.ImprovementsPath+"/"+Str(item,"id"),body);
                    if (editor.IsLoaded) PopPage();
                }
                finally { form.IsEnabled = actions.IsEnabled = true; }
            });
            void Update()
            {
                counter.Text = $"제목 {title.Text.Length} / 50    내용 {text.Text.Length} / 1,000";
                submit.IsEnabled = !string.IsNullOrWhiteSpace(title.Text) && !string.IsNullOrWhiteSpace(text.Text);
                id = Guid.NewGuid().ToString("D");
            }
            Update();
            title.TextChanged += (_,_) => Update();
            text.TextChanged += (_,_) => Update();
            actions.Children.Add(submit);
            PushPage(item == null ? "개선 요구 작성" : "개선 요구 편집", editor);
        }
        host.Loaded += async (_,_) => await Load();
        PushPage("개선 요구사항", host);
    }

    private Border ListCard(UIElement child, bool group = false) => new()
    {
        Background = ThemeManager.ToBrush(_app.Theme.Current.BgSurface),
        BorderBrush = ThemeManager.ToBrush(_app.Theme.Current.Border),
        BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(16),
        Padding = group ? new Thickness(2) : new Thickness(12,6,12,6),
        Margin = new Thickness(0,0,0,8), Child = child
    };

    private void AddListRow(StackPanel group, UIElement child)
    {
        if (group.Children.Count > 0) group.Children.Add(new Border { Height = 1, Background = ThemeManager.ToBrush(_app.Theme.Current.Border) });
        group.Children.Add(child);
    }

    public void ShowResults(string? id = null)
    {
        var results = new ResultsPage(_app, id);
        results.DetailRequested += (title, view) => PushPage(title, view);
        results.UnreadCountChanged += count => UnreadCountChanged?.Invoke(count);
        PushPage("예약 실행 내역", results);
    }

    private void ShowHub()
    {
        _navStack.Clear();
        var t = _app.Theme.Current;
        var body = new StackPanel { Margin = new Thickness(16, 4, 16, 20) };
        var menu = new MenuPage { Content = body, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };

        void AddSection(string label, params (string Title, Action OnClick)[] rows)
        {
            body.Children.Add(new TextBlock
            {
                Text = label,
                FontSize = 12,
                FontWeight = FontWeights.Bold,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(4, 12, 0, 6)
            });
            var cardStack = new StackPanel();
            for (int i = 0; i < rows.Length; i++)
            {
                var (title, action) = rows[i];
                var dock = new DockPanel();
                var chevron = new TextBlock { Text = "›", FontSize = 16, Foreground = ThemeManager.ToBrush(t.TextMuted), VerticalAlignment = VerticalAlignment.Center };
                DockPanel.SetDock(chevron, Dock.Right);
                dock.Children.Add(chevron);
                dock.Children.Add(new TextBlock { Text = title, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 6, 0), VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMain), FontSize = _app.Prefs.FontSize });
                var btn = new Button
                {
                    Content = dock,
                    Style = (Style)Application.Current.FindResource("TrayMenuItemStyle"),
                    Padding = new Thickness(15, 8, 20, 8),
                    MinHeight = 50
                };
                menu.First ??= () => Choose(menu, btn, action);
                System.Windows.Automation.AutomationProperties.SetName(btn, title);
                btn.Click += (_, _) => Choose(menu, btn, action);
                cardStack.Children.Add(btn);
                if (i < rows.Length - 1)
                    cardStack.Children.Add(new Border { Height = 1, Background = ThemeManager.ToBrush(t.Border) });
            }
            body.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(16),
                Background = ThemeManager.ToBrush(t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(t.Border),
                BorderThickness = new Thickness(1),
                Margin = new Thickness(0, 0, 0, 16),
                Child = cardStack
            });
        }

        AddSection("세션 및 에이전트",
            ("일반 설정", ShowGeneralSettings),
            ("대화 세션", ShowMemorySettings),
            ("예약 및 자동 메시지", ShowAutomationSettings),
            ("알림 설정", ShowNotificationSettings));

        AddSection("화면 및 테마",
            ("일반 옵션", ShowDisplayOptions),
            ("글꼴", ShowFontSettings),
            ("테마", ShowThemeSettings),
            ("채팅창", ShowChatCardSettings));

        AddSection("Tool 및 Secret",
            ("스킬 라이브러리", ShowSkillLibrary),
            ("Secret 및 Key", ShowVaultSettings),
            ("Gateway SDK", ShowGatewaySdk));

        AddSection("실행 환경",
            ("Task Runner", ShowTaskRunner),
            ("Tool Runner", ShowToolRunner));

        AddSection("친구 및 실험실",
            ("친구 관리", ShowFriends),
            ("실험실", ShowLabSettings));

        AddSection("지원 및 피드백",
            ("개선 요구사항", ShowFeedback));

        // Bottom row: Logout (left, red text) & Version (right, gray, no self-updater)
        var bottomRow = new DockPanel { Margin = new Thickness(4, 18, 4, 8) };
        var logoutBtn = new Button
        {
            Content = "로그아웃",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Foreground = ThemeManager.ToBrush(t.Danger),
            FontWeight = FontWeights.Bold
        };
        logoutBtn.Click += async (_, _) =>
        {
            if (await ConfirmAsync("이 PC에 저장된 Gateway 키를 해제하고 로그아웃할까요?", "로그아웃", MessageBoxButton.YesNo, MessageBoxImage.Question) == MessageBoxResult.Yes)
            {
                Close();
                LogoutRequested?.Invoke();
            }
        };
        var versionText = new TextBlock
        {
            Text = $"v{typeof(SettingsPanel).Assembly.GetName().Version!.ToString(3)}",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12.5,
            VerticalAlignment = VerticalAlignment.Center
        };
        DockPanel.SetDock(versionText, Dock.Right);
        bottomRow.Children.Add(versionText);
        bottomRow.Children.Add(logoutBtn);
        body.Children.Add(bottomRow);

        body.Children.Add(new TextBlock
        {
            Text = "© 2026 마루랑 루이. All rights reserved.\nDeveloped by 송영준 (Yeongjun Song)",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 11.5,
            TextAlignment = TextAlignment.Center,
            HorizontalAlignment = HorizontalAlignment.Center,
            Margin = new Thickness(0, 8, 0, 12)
        });

        _contentHost.Children.Clear();
        _contentHost.Children.Add(menu);
        _pageTitle.Text = "설정";
        _backBtn.Visibility = Visibility.Collapsed;
    }

    public event Action<JsonObject>? ModelsChanged;
    public event Action<string>? SessionDeleted;

    private void ShowGeneralSettings() => Page("일반 설정", async panel =>
    {
        var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
        panel.Children.Add(MenuRow("저장공간 관리", ShowStorageManagement));
        if (Bool(cfg, "manage_network")) panel.Children.Add(MenuRow("프록시 및 패키지 저장소", ShowNetwork));
        panel.Children.Add(Note("기본 모델"));
        void Model(string key, string label, string defaultName)
        {
            var body = new StackPanel();
            int initial = _models.FindIndex(m => Str(m, "backend") == Str(cfg, key + "_backend") && Str(m, "id") == Str(cfg, key + "_model")) + 1;
            var choice = Select(body, "", new[] { defaultName }.Concat(_models.Select(m => Str(m, "backend") + " · " + Str(m, "id"))), initial);
            var levels = new List<string>();
            var slider = new Slider { Minimum = 0, TickFrequency = 1, IsSnapToTickEnabled = true, SmallChange = 1, LargeChange = 1 };
            var caption = Note("");
            var info = Note("");
            body.Children.Add(caption); body.Children.Add(slider); body.Children.Add(info);
            panel.Children.Add(MakeCard(_app.Theme.Current, label, body));
            bool rebuilding = false;
            JsonObject? Current() => choice.SelectedIndex > 0 ? _models[choice.SelectedIndex - 1] : null;
            void Caption() => caption.Text = "추론 강도 · " + (slider.Value == 0 ? "자동" : levels[(int)slider.Value - 1]);
            void Reset(string effort)
            {
                rebuilding = true;
                levels = Strings(Current(), "reasoning_efforts");
                slider.Maximum = Math.Max(1, levels.Count);
                slider.IsEnabled = levels.Count > 0;
                slider.Value = levels.IndexOf(effort) + 1;
                Caption();
                rebuilding = false;
            }
            Reset(Str(cfg, key + "_reasoning_effort"));
            var pending = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(300) };
            async Task Save()
            {
                pending.Stop();
                if (rebuilding || !body.IsLoaded || !body.IsEnabled) return;
                body.IsEnabled = false;
                info.Text = "저장 중…";
                var model = Current();
                var change = Obj(key + "_backend", model?["backend"], key + "_model", model?["id"],
                    key + "_reasoning_effort", slider.Value == 0 ? null : levels[(int)slider.Value - 1]);
                try
                {
                    var saved = await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath, change);
                    initial = choice.SelectedIndex;
                    foreach (var pair in change) cfg[pair.Key] = pair.Value?.DeepClone();
                    ModelsChanged?.Invoke(saved);
                    info.Text = "저장했습니다.";
                }
                catch (Exception ex)
                {
                    rebuilding = true; choice.SelectedIndex = initial; Reset(Str(cfg, key + "_reasoning_effort"));
                    info.Text = "저장 실패 · " + ex.Message;
                }
                finally { body.IsEnabled = true; }
            }
            pending.Tick += async (_, _) => await Save();
            choice.SelectionChanged += async (_, _) => { if (rebuilding) return; Reset(""); await Save(); };
            slider.ValueChanged += (_, _) => { if (rebuilding) return; Caption(); pending.Stop(); pending.Start(); };
            slider.PreviewMouseLeftButtonUp += async (_, _) => { if (pending.IsEnabled) await Save(); };
            slider.LostKeyboardFocus += async (_, _) => { if (pending.IsEnabled) await Save(); };
            body.Unloaded += (_, _) => pending.Stop();
        }
        Model("default", "일반 대화", "자동 기본값");
        Model("auxiliary", "보조 모델", "주 모델 따르기");
        if (cfg["development_models"] is JsonObject development)
            AddDevelopmentModels(panel, development);
    });

    private TextBlock Note(string text) => new()
    {
        Text = text,
        TextWrapping = TextWrapping.Wrap,
        Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMain),
        Margin = new Thickness(0, 5, 0, 5)
    };

    private void Page(string title, Func<StackPanel, Task> draw)
    {
        var panel = new StackPanel();
        var view = FormHost(panel, out var actions);
        panel.Tag = actions;
        PushPage(title, view);
        async Task Load()
        {
            panel.Children.Clear();
            actions.Children.Clear();
            var status = Note("불러오는 중…");
            panel.Children.Add(status);
            try { await draw(panel); panel.Children.Remove(status); }
            catch (Exception ex)
            {
                status.Text = "조회 실패: " + ex.Message;
                panel.Children.Add(MaruiDialog.Button("다시 시도", () => _ = Load()));
            }
        }
        _ = Load();
    }

    private static Panel Footer(StackPanel panel) => panel.Tag as Panel ?? panel;

    private Button SaveAction(string label, Func<Task> action)
    {
        var button = MaruiDialog.Button(label, () => { });
        button.Click += async (_, _) =>
        {
            button.IsEnabled = false;
            try { await action(); }
            catch (Exception ex) { MaruiDialog.Show("처리 실패: " + ex.Message); }
            finally { button.IsEnabled = true; }
        };
        return button;
    }

    private TextBox Field(Panel panel, string title, string initial, int max = 512)
    {
        panel.Children.Add(Note(title));
        var field = new TextBox
        {
            Text = initial,
            MaxLength = max,
            Padding = new Thickness(10, 8, 10, 8),
            Margin = new Thickness(0, 0, 0, 8),
            MinHeight = 40
        };
        System.Windows.Automation.AutomationProperties.SetName(field, title);
        panel.Children.Add(field);
        return field;
    }

    private void ShowNetwork() => Page("프록시 및 패키지 저장소", async panel =>
    {
        var path = GatewayClient.GeneralSettingsPath + "/network";
        var cfg = await _app.Gateway.GetAsync(path);
        panel.Children.Add(Note("모든 키에 적용됩니다. 인증 정보 없이 주소만 입력하세요. 비워 두면 배포 기본값을 사용합니다."));
        var fields = new Dictionary<string, TextBox>();
        foreach (var (key, label) in new[] { ("proxy", "프록시 주소"), ("pypi", "Python 패키지 저장소"), ("docker", "Docker 레지스트리 경로"), ("npm", "npm 레지스트리") })
            fields[key] = Field(panel, label, Str(cfg, key));
        panel.Children.Add(Note("새 러너 작업과 패키지 설치에 적용됩니다. 서비스 프록시와 이미지 변경은 다음 호스트 빌드·재배포 때 반영됩니다."));
        Footer(panel).Children.Add(MaruiDialog.Button("취소", PopPage));
        Footer(panel).Children.Add(SaveAction("저장", async () =>
        {
            var body = new JsonObject();
            foreach (var field in fields) body[field.Key] = field.Value.Text.Trim();
            var saved = await _app.Gateway.PutAsync(path, body);
            MaruiDialog.Show(Bool(saved, "runner_synced") ? "저장했습니다. 러너 설정을 전달했습니다." : "저장했습니다. 러너 연결을 확인하세요.");
            PopPage();
        }));
    });

    private void ShowStorageManagement() => Page("저장공간 관리", async panel =>
    {
        var data = await _app.Gateway.GetAsync(GatewayClient.StoragePath);
        var t = _app.Theme.Current;
        long generated = Long(data, "results") + Long(data, "workspace");
        long total = Long(data, "chat") + generated + Long(data, "cache") + Long(data, "trash");
        panel.Children.Add(Note("확인된 데이터 " + FormatBytes(total)));
        void Meter(string label, long size, Action open)
        {
            panel.Children.Add(MenuRow(label + " · " + FormatBytes(size), open));
            panel.Children.Add(new ProgressBar { Height = 5, Maximum = Math.Max(1, total), Value = size, Foreground = ThemeManager.ToBrush(t.Primary) });
        }
        Meter("대화 및 첨부 파일", Long(data, "chat"), () => Page("대화 및 첨부 파일", list =>
        {
            foreach (var session in Rows(data, "sessions"))
            {
                var name = Str(session, "name", "이름 없는 대화");
                var id = Str(session, "session_id");
                list.Children.Add(MenuRow(name + " · " + FormatBytes(Long(session, "bytes")), () => Page(name, detail =>
                {
                    detail.Children.Add(Note($"대화 {Int(session, "turns")}건 · {FormatBytes(Long(session, "text_bytes"))}"));
                    detail.Children.Add(Note("첨부 및 생성 파일 · " + FormatBytes(Long(session, "file_bytes"))));
                    detail.Children.Add(Note($"유지되는 예약 {Int(session, "reservations")}개"));
                    if (Bool(session, "protected") || Bool(session, "busy")) detail.Children.Add(Note("작업 중이거나 보호된 대화입니다."));
                    else
                    {
                        async Task Clean(bool remove)
                        {
                            string text = remove ? "대화 기록과 첨부 파일을 영구 삭제할까요? 예약과 실행 결과는 유지됩니다." : "보호된 입력과 시각화 카드를 제외한 첨부·생성 파일을 삭제할까요?";
                            if (await ConfirmAsync(text, name, MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                            if (remove)
                            {
                                await _app.Gateway.DeleteAsync(GatewayClient.SessionsPath + "/" + Uri.EscapeDataString(id));
                                SessionDeleted?.Invoke(id);
                            }
                            else await _app.Gateway.PostAsync(GatewayClient.StoragePath, Obj("action", "attachments", "session_id", id, "confirm", true));
                            if (detail.IsLoaded) { PopPage(); PopPage(); RefreshPage(ShowStorageManagement); }
                        }
                        if (Long(session, "file_bytes") > 0) Footer(detail).Children.Add(SaveAction("첨부 정리", () => Clean(false)));
                        Footer(detail).Children.Add(SaveAction("대화 삭제", () => Clean(true)));
                    }
                    return Task.CompletedTask;
                })));
            }
            return Task.CompletedTask;
        }));
        Meter("생성 결과 및 작업공간", generated, () => Page("생성 결과 및 작업공간", list =>
        {
            list.Children.Add(MenuRow("예약 실행 결과 · " + FormatBytes(Long(data, "results")), () => ShowResults()));
            list.Children.Add(MenuRow("Task Runner · 워크스페이스 " + FormatBytes(Long(data, "workspace")), ShowTaskRunner));
            return Task.CompletedTask;
        }));
        Meter("캐시 및 임시 데이터", Long(data, "cache"), () => Page("캐시 및 임시 데이터", list =>
        {
            list.Children.Add(SaveAction("캐시 비우기", async () =>
            {
                if (await ConfirmAsync("서버 색인과 이 기기의 이미지 캐시를 비울까요?", "캐시 비우기", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await _app.Gateway.PostAsync(GatewayClient.StoragePath, Obj("action", "cache", "confirm", true));
                _app.ImageCache.ClearAll();
                if (list.IsLoaded) { PopPage(); RefreshPage(ShowStorageManagement); }
            }));
            return Task.CompletedTask;
        }));
        Meter("휴지통", Long(data, "trash"), () => RunnerFiles("", true));
    });

    private void ShowMemorySettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        // Memory language
        var langCombo = new ComboBox { IsEnabled = false, Margin = new Thickness(0, 4, 0, 8) };
        langCombo.Items.Add("영어 (기본값)");
        langCombo.Items.Add("대화 언어");
        langCombo.SelectedIndex = 0;

        var saveLang = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Right };
        saveLang.IsEnabled = false;
        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
                langCombo.SelectedIndex = Str(cfg, "memory_write_language") == "conversation" ? 1 : 0;
                langCombo.IsEnabled = saveLang.IsEnabled = true;
            }
            catch (Exception ex) { MaruiDialog.Show("설정 조회 실패: " + ex.Message); }
        });
        saveLang.Click += async (_, _) =>
        {
            var lang = langCombo.SelectedIndex == 1 ? "conversation" : "english";
            try
            {
                await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath + "/memory-language", Obj("memory_write_language", lang));
                MaruiDialog.Show("새 기억 저장 언어를 저장했습니다.");
            }
            catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
        };

        sp.Children.Add(MakeCard(t, "새 기억 저장 언어",
            new TextBlock { Text = "같은 Gateway 키의 웹·Android·Windows에 함께 적용됩니다.", TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12 },
            langCombo, saveLang));

        var treeHost = new StackPanel();
        sp.Children.Add(MakeCard(t, "개인화 Rule",
            new TextBlock { Text = "AGENTS.md에는 이 키의 개인 지침만 저장되며, 서버 공통 운영 규칙은 별도로 적용됩니다.", TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12, Margin = new Thickness(0, 0, 0, 8) },
            treeHost));

        var permBtn = new Button { Content = "도구 승인과 외부 기억 권한 ›", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Left };
        permBtn.Click += async (_, _) => await OpenRemoteDocumentAsync("/v1/settings/workspace-permissions", "도구 승인과 외부 기억 권한");
        sp.Children.Add(MakeCard(t, "권한 문서", Note("도구 실행에 필요한 승인과 외부 기억의 사용 범위를 설정합니다."), permBtn));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var mem = await _app.Gateway.GetAsync("/v1/settings/memory/documents");
                var paths = Strings(mem, "paths");
                var folders = new StackPanel { Margin = new Thickness(8, 4, 8, 8) };
                void ShowSearchFolders(JsonObject data)
                {
                    folders.Children.Clear();
                    folders.Children.Add(Note("끄면 하위 폴더도 검색에서 제외됩니다. 문서 열기와 편집은 그대로 가능합니다."));
                    foreach (var folder in Rows(data, "search_folders"))
                    {
                        var path = Str(folder, "path");
                        var enabled = Bool(folder, "enabled");
                        var inherited = Bool(folder, "inherited");
                        var toggle = Toggle(folders, path, enabled && !inherited);
                        toggle.IsEnabled = !inherited;
                        toggle.Click += async (_, _) =>
                        {
                            folders.IsEnabled = false;
                            try
                            {
                                var saved = await _app.Gateway.PutAsync("/v1/settings/memory/search-folders",
                                    Obj("path", path, "enabled", toggle.IsChecked == true));
                                ShowSearchFolders(saved);
                            }
                            catch (Exception ex)
                            {
                                toggle.IsChecked = enabled;
                                MaruiDialog.Show("검색 설정 저장 실패: " + ex.Message);
                            }
                            finally { folders.IsEnabled = true; }
                        };
                    }
                }
                if (Rows(mem, "search_folders").Count > 0)
                {
                    ShowSearchFolders(mem);
                    treeHost.Children.Add(new Expander { Header = "장기기억 검색 폴더", Content = folders, Padding = new Thickness(12,6,0,6) });
                }
                Button Document(string path)
                {
                    var url = "/v1/settings/memory/documents/" + string.Join("/", path.Split('/').Select(Uri.EscapeDataString));
                    return MenuRow(path.Split('/').Last(), () => _ = OpenRemoteDocumentAsync(url, path));
                }
                foreach (var path in paths.Where(x => !x.Contains('/')))
                    treeHost.Children.Add(Document(path));
                foreach (var group in paths.Where(x => x.Contains('/')).GroupBy(x => x.EndsWith('/') ? x.TrimEnd('/') : x.Split('/')[0]))
                {
                    var children = new StackPanel { Margin = new Thickness(16, 0, 0, 0) };
                    foreach (var path in group.Where(x=>!x.EndsWith('/')))
                    {
                        var row = Document(path);
                        ((DockPanel)row.Content).Children.OfType<TextBlock>().Last().Text = path[(group.Key.Length+1)..];
                        children.Children.Add(row);
                    }
                    treeHost.Children.Add(new Expander { Header = $"{group.Key} ({children.Children.Count})", Content = children, Padding = new Thickness(12,6,0,6) });
                }
            }
            catch (Exception ex)
            {
                treeHost.Children.Add(new TextBlock { Text = "문서 목록 조회 실패: " + ex.Message, Foreground = ThemeManager.ToBrush(t.Danger) });
            }
        });

        PushPage("대화 세션", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private async Task OpenRemoteDocumentAsync(string path, string title)
    {
        try
        {
            var doc = await _app.Gateway.GetAsync(path);
            var content = Str(doc, "content");
            var rev = doc["revision"]?.DeepClone();
            var page = new StackPanel { Margin = new Thickness(18) };
            var preview = new MarkdownView(_app.Theme);
            var edit = new Button { Content = AppIcon.Get("edit"), ToolTip = "편집", Style = (Style)FindResource("PlainIconButtonStyle") };
            edit.Click += async (_, _) =>
            {
                if (!await EditDocument(title, content, async updated =>
                    await _app.Gateway.SaveDocumentAsync(path, updated, rev))) return;
                try
                {
                    var fresh = await _app.Gateway.GetAsync(path);
                    content = Str(fresh, "content");
                    rev = fresh["revision"]?.DeepClone();
                    preview.Render(content);
                }
                catch (Exception ex)
                {
                    edit.IsEnabled = false;
                    MaruiDialog.Show("저장 후 문서를 다시 열어 확인하세요. " + ex.Message);
                }
            };
            var header = new DockPanel();
            DockPanel.SetDock(edit, Dock.Right);
            header.Children.Add(edit);
            header.Children.Add(Note(title));
            page.Children.Add(header);
            preview.Render(content);
            page.Children.Add(preview);
            PushPage(title, new ScrollViewer { Content = page, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        }
        catch (Exception ex)
        {
            MaruiDialog.Show("문서를 열지 못했습니다: " + ex.Message);
        }
    }

    private void ShowNotificationSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        var winToggle = new CheckBox
        {
            Content = "이 PC에서 마루이 알림 받기",
            IsChecked = _app.Prefs.NotificationsEnabled,
            Style = (Style)FindResource("SettingsSwitch"),
            Margin = new Thickness(0, 4, 0, 8)
        };
        var statusText = new TextBlock
        {
            Text = $"수신 상태: {_app.Notifications.StatusText}",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12,
            Margin = new Thickness(0, 0, 0, 8)
        };
        winToggle.Click += (_, _) =>
        {
            _app.Notifications.SetEnabled(winToggle.IsChecked == true);
            statusText.Text = $"수신 상태: {_app.Notifications.StatusText}";
        };
        var testBtn = new Button
        {
            Content = "테스트 알림 보내기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Left
        };
        testBtn.Click += (_, _) => _app.TrayNotifications.ShowTest();

        var editor = FormHost(sp, out var actions);
        sp.Margin = new Thickness(0);
        sp.Children.Add(Note("알림 수신"));
        var devicePage = new StackPanel { Margin = new Thickness(16) };
        devicePage.Children.Add(MakeCard(t, "이 PC", winToggle, statusText,
            Note("현재 테마로 화면 오른쪽 아래에 표시됩니다. Windows 알림 센터에는 남지 않습니다."), testBtn));
        var viewer = new ScrollViewer { Content = devicePage, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        sp.Children.Add(MenuRow("마루이 트레이 알림", () =>
        {
            PushPage("마루이 트레이 알림", viewer);
        }));
        PushPage("알림 설정", editor);
        var feedback = Note("불러오는 중…");
        sp.Children.Add(feedback);
        async Task Load()
        {
            try
            {
                var cfg = Child(await _app.Gateway.GetAsync(Automation + "/overview"), "settings");
                sp.Children.Remove(feedback);
                var values = new Dictionary<string, CheckBox>();
                StackPanel Group(string title)
                {
                    var group = new StackPanel();
                    sp.Children.Add(MakeCard(t, title, group));
                    return group;
                }
                CheckBox Option(StackPanel target, string key, string label, bool fallback = true)
                {
                    var check = Toggle(target, label, Bool(cfg, key, fallback));
                    check.Margin = new Thickness(0, 7, 0, 7);
                    values.Add(key, check);
                    return check;
                }
                var types = Group("알림 종류");
                Option(types, "notify_requested", "AI 직접 알림");
                Option(types, "notify_shared", "친구 공유 대화");
                Option(types, "notify_schedule", "일정 및 예약 메시지");
                Option(types, "notify_tool", "예약 도구 실행 결과");
                Option(types, "notify_direct", "즉시 실행 도구 결과", false);
                Option(types, "notify_approval", "승인 요청");
                var display = Group("소리와 미리보기");
                Option(display, "sound", "알림 소리");
                Option(display, "preview", "내용 미리보기", false);
                var condition = Group("알림 조건");
                Option(condition, "failure", "실패 알림 포함");
                Option(condition, "skip_open", "확인한 메시지 알림 생략");
                condition.Children.Add(Note("켜면 열어 둔 대화에 표시된 예약 결과와 자동 메시지는 읽음으로 처리돼 알림이 생략될 수 있습니다."));
                var quiet = Group("방해 금지");
                var enabled = Option(quiet, "quiet", "방해 금지 사용");
                var times = new StackPanel();
                quiet.Children.Add(times);
                times.Children.Add(Note("한국 시간 기준으로 예약 실행과 알림을 제한합니다."));
                var start = Field(times, "시작 시간", Str(cfg, "quiet_start", "23:00"), 5);
                var end = Field(times, "종료 시간", Str(cfg, "quiet_end", "07:00"), 5);
                Option(times, "exception", "직접 예약한 작업과 알림 허용");
                void TimeState() => times.Visibility = enabled.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
                TimeState();
                enabled.Click += (_, _) => TimeState();
                times.Children.Add(Note("켜면 이 시간에도 직접 예약한 작업을 실행합니다. ‘확인한 메시지 알림 생략’은 그대로 적용됩니다."));
                var pending = new Dictionary<string, JsonNode?>();
                var gateway = _app.Gateway;
                bool saving = false;
                string savedStart = start.Text, savedEnd = end.Text;
                feedback.Text = "";
                feedback.MaxWidth = 210;
                actions.Children.Add(feedback);
                var retry = MaruiDialog.Button("다시 시도", () => { });
                retry.Click += async (_, _) => await Save();
                retry.Visibility = Visibility.Collapsed;
                actions.Children.Add(retry);

                async Task Save()
                {
                    if (saving || pending.Count == 0) return;
                    saving = true;
                    retry.Visibility = Visibility.Collapsed;
                    feedback.Text = "저장 중…";
                    feedback.ToolTip = null;
                    try
                    {
                        // Re-read shared settings for each batch. A second edit made during
                        // a request stays pending even if the first response arrives later.
                        while (pending.Count > 0 && ReferenceEquals(gateway, _app.Gateway))
                        {
                            var current = Child(await gateway.GetAsync(Automation + "/overview"), "settings");
                            if (current.Count == 0) throw new InvalidOperationException("알림 설정 응답이 비어 있습니다.");
                            if (!ReferenceEquals(gateway, _app.Gateway)) return;
                            var batch = pending.ToArray();
                            foreach (var (key, value) in batch) current[key] = value?.DeepClone();
                            var saved = await gateway.PutAsync(Automation + "/settings?keep_web_push=true", current);
                            foreach (var (key, value) in batch)
                                if (ReferenceEquals(pending[key], value)) pending.Remove(key);
                            foreach (var (key, check) in values)
                                if (!pending.ContainsKey(key) && saved[key] != null)
                                    check.IsChecked = Bool(saved, key);
                            void SyncTime(TextBox field, string key, ref string previous)
                            {
                                var latest = Str(saved, key, Str(current, key, previous));
                                if (!pending.ContainsKey(key) && field.Text == previous) field.Text = latest;
                                previous = latest;
                            }
                            SyncTime(start, "quiet_start", ref savedStart);
                            SyncTime(end, "quiet_end", ref savedEnd);
                            TimeState();
                        }
                        feedback.Text = pending.Count == 0 ? "저장했습니다." : "저장되지 않았습니다.";
                    }
                    catch (Exception ex)
                    {
                        feedback.Text = "저장되지 않았습니다. 다시 시도하세요.";
                        feedback.ToolTip = ex.Message;
                        retry.Visibility = Visibility.Visible;
                    }
                    finally { saving = false; }
                }
                foreach (var (key, check) in values)
                    check.Click += (_, _) =>
                    {
                        pending[key] = JsonValue.Create(check.IsChecked == true);
                        _ = Save();
                    };
                void BindTime(TextBox field, string key, Func<string> previous)
                {
                    void Commit()
                    {
                        if (!TimeOnly.TryParseExact(field.Text, "HH:mm", System.Globalization.CultureInfo.InvariantCulture,
                            System.Globalization.DateTimeStyles.None, out _))
                        {
                            field.Text = pending.TryGetValue(key, out var value) ? value!.ToString() : previous();
                            feedback.Text = "시간을 HH:mm으로 입력하세요.";
                            return;
                        }
                        if (pending.TryGetValue(key, out var queued) ? field.Text == queued!.ToString() : field.Text == previous()) return;
                        pending[key] = JsonValue.Create(field.Text);
                        _ = Save();
                    }
                    field.LostKeyboardFocus += (_, _) => Commit();
                    field.PreviewKeyDown += (_, e) =>
                    {
                        if (e.Key != System.Windows.Input.Key.Enter) return;
                        e.Handled = true;
                        Commit();
                    };
                }
                BindTime(start, "quiet_start", () => savedStart);
                BindTime(end, "quiet_end", () => savedEnd);
            }
            catch (Exception ex) { feedback.Text = "알림 설정 조회 실패 · " + ex.Message; actions.Children.Add(MaruiDialog.Button("다시 시도", () => RefreshPage(ShowNotificationSettings))); }
        }
        _ = Load();
    }

    private Border Metric(string title, Slider slider, TextBlock badge, string unit, params UIElement[] below)
    {
        System.Windows.Automation.AutomationProperties.SetName(slider, title);
        var card = MakeCard(_app.Theme.Current, title);
        var stack = (StackPanel)card.Child;
        var caption = (TextBlock)stack.Children[0];
        stack.Children.Clear();
        var header = new DockPanel();
        badge.FontWeight = FontWeights.SemiBold;
        badge.FontSize = 13;
        badge.Margin = new Thickness(8, 0, 0, 0);
        badge.Padding = new Thickness(8, 3, 8, 3);
        badge.Background = ThemeManager.ToBrush(_app.Theme.Current.BgSubtle);
        DockPanel.SetDock(badge, Dock.Right);
        header.Children.Add(badge);
        header.Children.Add(caption);
        stack.Children.Add(header);
        stack.Children.Add(slider);
        var range = new DockPanel();
        var max = Note($"{slider.Maximum}{unit}");
        DockPanel.SetDock(max, Dock.Right);
        range.Children.Add(max);
        range.Children.Add(Note($"{slider.Minimum}{unit}"));
        stack.Children.Add(range);
        foreach (var child in below) stack.Children.Add(child);
        void Update() => badge.Text = $"{slider.Value:0}{unit}";
        slider.ValueChanged += (_, _) => Update();
        Update();
        return card;
    }

    // Coalesce keyboard changes and commit drags only on release.
    private static void OnSliderCommit(Slider slider, Func<Task> commit)
    {
        var delay = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(300) };
        async void Finish(object? sender, EventArgs e)
        {
            if (!delay.IsEnabled) return;
            delay.Stop();
            await commit();
        }
        delay.Tick += (s,e) => { if (!slider.IsMouseCaptureWithin) Finish(s,e); };
        slider.ValueChanged += (_, _) => { delay.Stop(); delay.Start(); };
        slider.LostMouseCapture += Finish;
        slider.LostKeyboardFocus += Finish;
        slider.Unloaded += Finish;
    }

    private void ShowDisplayOptions()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var preview = Note("미리보기: 집사야, 오늘 일정과 할 일을 깔끔하게 정리해 뒀어요!");
        preview.FontSize = _app.Prefs.FontSize;
        preview.Padding = new Thickness(10);
        preview.Background = ThemeManager.ToBrush(t.BgSubtle);
        var slider = new Slider { Minimum = 14, Maximum = 22, Value = _app.Prefs.FontSize, IsSnapToTickEnabled = true };
        slider.ValueChanged += (_, _) => preview.FontSize = slider.Value;
        OnSliderCommit(slider, () =>
        {
            _app.Theme.SetFontSize((int)slider.Value);
            DisplaySettingsChanged?.Invoke();
            return Task.CompletedTask;
        });
        sp.Children.Add(Metric("화면 글자 크기", slider, Note(""), " px", preview,
            Note("슬라이더를 움직이면 미리보기와 숫자가 바로 바뀝니다. 손을 떼면 전체 화면에 적용됩니다.")));
        var limit = new Slider { Minimum = 1, Maximum = 500, IsSnapToTickEnabled = true, IsEnabled = false };
        var status = Note("불러오는 중…");
        sp.Children.Add(Metric("메시지당 첨부 총용량", limit, Note(""), " MB",
            Note("사진과 동영상을 포함한 한 메시지의 파일 크기 합계이며, 같은 키를 사용하는 기기에 자동 저장됩니다."), status));
        async Task LoadLimit()
        {
            try
            {
                var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
                limit.Value = Int(cfg, "attachment_limit_mib", 500);
                int saved = (int)limit.Value;
                limit.IsEnabled = true;
                status.Text = "";
                OnSliderCommit(limit, async () =>
                {
                    int value = (int)limit.Value;
                    if (value == saved) return;
                    limit.IsEnabled = false;
                    status.Text = "저장 중…";
                    try
                    {
                        await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath + "/attachment-limit", Obj("attachment_limit_mib", value));
                        saved = value;
                        AttachmentLimitChanged?.Invoke(value);
                        status.Text = "저장했습니다.";
                    }
                    catch (Exception ex)
                    {
                        limit.Value = saved;
                        status.Text = "저장하지 못했습니다. 다시 조절해 주세요. " + ex.Message;
                    }
                    finally { limit.IsEnabled = true; }
                });
            }
            catch (Exception ex) { status.Text = ex.Message; }
        }
        PushPage("일반 옵션", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
        _ = LoadLimit();
    }

    private void ShowFontSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        sp.Children.Add(Note("원하는 글꼴을 누르면 이 기기에 바로 적용됩니다."));
        var fonts = new StackPanel();
        sp.Children.Add(new Border { CornerRadius = new CornerRadius(16), BorderThickness = new Thickness(1),
            BorderBrush = ThemeManager.ToBrush(t.Border), Child = fonts, Padding = new Thickness(3) });
        foreach (var fontName in ThemeCatalog.FontOptions)
        {
            if (fonts.Children.Count > 0)
                fonts.Children.Add(new Border { Height = 1, Background = ThemeManager.ToBrush(t.Border) });
            bool selected = _app.Prefs.FontFamily == fontName;
            var inner = new StackPanel();
            inner.Children.Add(new TextBlock { Text = selected ? $"{fontName}   ✓" : fontName,
                FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(selected ? t.Primary : t.TextMain) });
            var sample = Note("마루이와 나누는 오늘의 대화 123 ABC");
            sample.FontFamily = ThemeManager.ResolveFontFamily(fontName);
            inner.Children.Add(sample);
            var choice = new Button { Style = (Style)FindResource("TrayMenuItemStyle"), Padding = new Thickness(13),
                Content = inner, Background = ThemeManager.ToBrush(selected ? t.PrimarySoft : t.BgSurface) };
            choice.SetResourceReference(FontSizeProperty, "AppFontSize");
            System.Windows.Automation.AutomationProperties.SetName(choice, fontName);
            System.Windows.Automation.AutomationProperties.SetItemStatus(choice, selected ? "선택됨" : "");
            choice.Click += (_, _) =>
            {
                _app.Theme.SetFontFamily(fontName);
                DisplaySettingsChanged?.Invoke();
                RefreshPage(ShowFontSettings);
            };
            fonts.Children.Add(choice);
        }
        sp.Children.Add(MenuRow("글꼴 라이선스", () => Page("글꼴 라이선스", panel =>
        {
            foreach (var fontName in ThemeCatalog.FontOptions)
            {
                var license = EmbeddedAssets.FontLicense(fontName);
                if (license.Length == 0) continue;
                panel.Children.Add(MenuRow(fontName, () => Page(fontName, doc =>
                {
                    doc.Children.Add(Note(license));
                    return Task.CompletedTask;
                })));
            }
            return Task.CompletedTask;
        })));

        PushPage("글꼴", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void PickColor(TextBox source, string title)
    {
        var panel = new StackPanel();
        var editor = FormHost(panel, out var buttons);
        var sample = new Border { Height = 64, CornerRadius = new CornerRadius(14) };
        panel.Children.Add(sample);
        var hex = Field(panel, "HEX", source.Text, 7);
        var channels = new List<Slider>();
        bool syncing = false;
        foreach (var label in new[] { "빨강 (R)", "초록 (G)", "파랑 (B)" })
        {
            var caption = Note(label);
            var slider = new Slider { Minimum = 0, Maximum = 255, TickFrequency = 1, IsSnapToTickEnabled = true };
            channels.Add(slider);
            panel.Children.Add(caption);
            panel.Children.Add(slider);
            slider.ValueChanged += (_, _) =>
            {
                caption.Text = $"{label} · {slider.Value:0}";
                if (!syncing) hex.Text = "#" + string.Concat(channels.Select(c => ((int)c.Value).ToString("X2")));
            };
        }
        var apply = MaruiDialog.Button("적용", () => { source.Text = ThemeCatalog.NormalizeHex(hex.Text); PopPage(); });
        void Sync()
        {
            var norm = ThemeCatalog.NormalizeHex(hex.Text);
            apply.IsEnabled = norm.Length == 7;
            if (!apply.IsEnabled) return;
            syncing = true;
            var rgb = RgbColor.Parse(norm);
            channels[0].Value = rgb.R;
            channels[1].Value = rgb.G;
            channels[2].Value = rgb.B;
            sample.Background = ThemeManager.ToBrush(rgb);
            syncing = false;
        }
        hex.TextChanged += (_, _) => Sync();
        Sync();
        buttons.Children.Add(MaruiDialog.Button("취소", PopPage));
        buttons.Children.Add(apply);
        PushPage(title, editor);
    }

    private void ShowThemeSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        // Pure White accent swatches & custom hex
        var swatchWrap = new WrapPanel { Margin = new Thickness(0, 6, 0, 8) };
        foreach (var (hex, label) in ThemeCatalog.PureWhiteAccents)
        {
            var swatchBtn = new Button
            {
                ToolTip = $"{label} ({hex})",
                Width = 34,
                Height = 34,
                Margin = new Thickness(0, 0, 8, 6),
                Style = (Style)FindResource("PlainIconButtonStyle"),
                Padding = new Thickness(0),
                Content = new Border { Width = 32, Height = 32, CornerRadius = new CornerRadius(9),
                    Background = ThemeManager.ToBrush(RgbColor.Parse(hex)),
                    BorderBrush = ThemeManager.ToBrush(_app.Prefs.PureWhiteAccent.Equals(hex, StringComparison.OrdinalIgnoreCase) ? t.TextMain : t.Border),
                    BorderThickness = new Thickness(2) },
                Cursor = System.Windows.Input.Cursors.Hand
            };
            swatchBtn.Click += (_, _) =>
            {
                _app.Theme.SetTheme(ThemeCatalog.DefaultThemeId, hex);
                DisplaySettingsChanged?.Invoke();
                PopPage();
                ShowThemeSettings();
            };
            swatchWrap.Children.Add(swatchBtn);
        }

        var hexBox = new TextBox { Text = _app.Prefs.PureWhiteAccent, Width = 110, Padding = new Thickness(8, 5, 8, 5), Margin = new Thickness(0, 0, 8, 0) };
        var applyHex = new Button { Content = "직접 색 적용", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        applyHex.Click += (_, _) =>
        {
            var norm = ThemeCatalog.NormalizeHex(hexBox.Text);
            if (string.IsNullOrEmpty(norm)) { MaruiDialog.Show("예: #2563EB 형식으로 입력하세요."); return; }
            _app.Theme.SetTheme(ThemeCatalog.DefaultThemeId, norm);
            DisplaySettingsChanged?.Invoke();
            PopPage();
            ShowThemeSettings();
        };
        var hexRow = new WrapPanel();
        hexRow.Children.Add(hexBox);
        var accentActions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0,4,0,0) };
        accentActions.Children.Add(MaruiDialog.Button("포인트 색 직접 선택", () => PickColor(hexBox, "포인트 색 직접 선택")));
        accentActions.Children.Add(applyHex);

        sp.Children.Add(MakeCard(t, "퓨어 화이트 포인트 색", swatchWrap, hexRow, accentActions));

        var chipHex = new TextBox { Text = _app.Prefs.ChipColor, Width = 108, MaxLength = 7, Padding = new Thickness(8, 5, 8, 5) };
        var sample = new Border
        {
            Width = 30,
            Height = 30,
            CornerRadius = new CornerRadius(10),
            BorderBrush = Brushes.Black,
            BorderThickness = new Thickness(1),
            Margin = new Thickness(0, 0, 8, 0),
            Background = ThemeManager.ToBrush(RgbColor.Parse(_app.Prefs.ChipColor))
        };
        var chipRow = new WrapPanel();
        chipRow.Children.Add(sample);
        chipRow.Children.Add(chipHex);
        var chipActions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0,4,0,0) };
        chipActions.Children.Add(MaruiDialog.Button("RGB", () => PickColor(chipHex, "의도칩 배경색")));
        foreach (string label in new[] { "적용", "기본색으로 복원" })
        {
            var action = new Button { Content = label, Style = (Style)FindResource("PlainTextButtonStyle") };
            action.Click += (_, _) =>
            {
                var hex = label == "적용" ? ThemeCatalog.NormalizeHex(chipHex.Text) : LocalPreferences.DefaultChipColor;
                if (hex.Length == 0) { MaruiDialog.Show("6자리 HEX 색상 코드를 입력하세요."); return; }
                chipHex.Text = _app.Prefs.ChipColor = hex;
                sample.Background = ThemeManager.ToBrush(RgbColor.Parse(hex));
                _app.Theme.ReloadAndApply();
            };
            chipActions.Children.Add(action);
        }
        var chipPreview = new Border
        {
            BorderBrush = ThemeManager.ToBrush(t.TextMain), BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(12), Padding = new Thickness(10, 6, 10, 6),
            Margin = new Thickness(0, 8, 0, 0),
            Child = new TextBlock { Text = "오늘의 일정 확인", TextAlignment = TextAlignment.Center, TextWrapping = TextWrapping.Wrap }
        };
        void PreviewChip()
        {
            var hex = ThemeCatalog.NormalizeHex(chipHex.Text);
            if (hex.Length != 7) return;
            var brush = ThemeManager.ToBrush(RgbColor.Parse(hex));
            chipPreview.Background = sample.Background = brush;
            var color = brush.Color;
            ((TextBlock)chipPreview.Child).Foreground =
                (299 * color.R + 587 * color.G + 114 * color.B) >= 128000 ? Brushes.Black : Brushes.White;
        }
        chipHex.TextChanged += (_,_) => PreviewChip();
        PreviewChip();
        sp.Children.Add(MakeCard(t, "의도칩 배경색", chipRow, chipPreview, chipActions));

        var tiles = new System.Windows.Controls.Primitives.UniformGrid { Columns = 2 };
        sp.SizeChanged += (_,_) => tiles.Columns = Math.Clamp((int)(sp.ActualWidth / 156), 1, 4);
        sp.Children.Add(tiles);
        foreach (var themeDef in _app.Theme.Catalog.Themes)
        {
            bool active = _app.Prefs.ThemeId == themeDef.Id;
            var tile = new StackPanel();
            var preview = new DockPanel { Height = 48, Background = ThemeManager.ToBrush(themeDef.BgBase) };
            var rail = new Border { Width = 26, Background = ThemeManager.ToBrush(themeDef.BgSubtle) };
            preview.Children.Add(rail);
            var dots = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right,
                VerticalAlignment = VerticalAlignment.Bottom };
            foreach (var color in new[] { themeDef.Primary, themeDef.Secondary })
                dots.Children.Add(new Border { Width = 16, Height = 16, CornerRadius = new CornerRadius(8),
                    Margin = new Thickness(3), Background = ThemeManager.ToBrush(color) });
            preview.Children.Add(dots);
            tile.Children.Add(preview);
            tile.Children.Add(new TextBlock { Text = (active ? "✓ " : "") + themeDef.NameKo, TextWrapping = TextWrapping.Wrap,
                FontWeight = FontWeights.Bold, Margin = new Thickness(0,6,0,0), Foreground = ThemeManager.ToBrush(t.TextMain) });
            var button = new Button
            {
                Style = (Style)FindResource("TrayMenuItemStyle"), ToolTip = themeDef.Description,
                Padding = new Thickness(8), Content = tile, HorizontalContentAlignment = HorizontalAlignment.Stretch
            };
            System.Windows.Automation.AutomationProperties.SetName(button, themeDef.NameKo);
            System.Windows.Automation.AutomationProperties.SetItemStatus(button, active ? "선택됨" : "");
            button.Click += (_, _) =>
            {
                _app.Theme.SetTheme(themeDef.Id);
                DisplaySettingsChanged?.Invoke();
                RefreshPage(ShowThemeSettings);
            };
            tiles.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(14), Background = ThemeManager.ToBrush(active ? t.PrimarySoft : t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(active ? t.Primary : t.Border), BorderThickness = new Thickness(1),
                Margin = new Thickness(3), Child = button
            });
        }

        PushPage("테마", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowChatCardSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        var widthSlider = new Slider { Minimum = 40, Maximum = 100, Value = _app.Prefs.CardWidthPercent, IsSnapToTickEnabled = true };
        var cardFontSlider = new Slider { Minimum = 12, Maximum = 24, Value = _app.Prefs.CardFontSize, IsSnapToTickEnabled = true };
        var text = Note("펼친 카드의 글자 크기입니다.");
        var graph = new System.Windows.Shapes.Path
        {
            Data = Geometry.Parse("M0,20 L18,10 35,16 52,5 69,12 83,9 100,0"),
            Stroke = ThemeManager.ToBrush(t.Primary), StrokeThickness = 2, Height = 34, Stretch = Stretch.Fill
        };
        var sample = MakeCard(t, "미리보기", text, graph);
        sample.HorizontalAlignment = HorizontalAlignment.Left;
        var host = new Grid();
        host.Children.Add(sample);
        void Preview()
        {
            sample.Width = host.ActualWidth * widthSlider.Value / 100;
            text.FontSize = cardFontSlider.Value;
            ((TextBlock)((StackPanel)sample.Child).Children[0]).FontSize = cardFontSlider.Value * 1.1;
        }
        host.SizeChanged += (_, _) => Preview();
        bool following = false;
        void Apply()
        {
            Preview();
            _app.Theme.ReloadAndApply();
            DisplaySettingsChanged?.Invoke();
        }
        widthSlider.ValueChanged += (_, _) => { _app.Prefs.CardWidthPercent = (int)widthSlider.Value; Apply(); };
        cardFontSlider.ValueChanged += (_, _) => { if (!following) { _app.Prefs.CardFontSize = (int)cardFontSlider.Value; Apply(); } };
        var applyBtn = MaruiDialog.Button("화면 글자 크기 따르기", () =>
        {
            following = true;
            _app.Prefs.SetGlobal("marui-chat-card-font", null);
            cardFontSlider.Value = _app.Prefs.FontSize;
            following = false;
            Apply();
        });

        sp.Children.Add(Metric("대화창 카드 가로 최대 크기 비율", widthSlider, Note(""), "%",
            Note("HTML 카드의 최대 너비를 정합니다. 본문과 차트는 채팅창에서 50%로 줄어들며 펼치면 원래 크기로 보입니다. 입력칸과 버튼은 축소하지 않습니다.")));
        sp.Children.Add(Metric("카드 글자 크기", cardFontSlider, Note(""), " px", host,
            applyBtn, Note("변경한 너비와 글자 크기는 이 기기에 바로 저장됩니다.")));

        Slider Spacing(string label, int initial, Action<int> save)
        {
            var slider = new Slider { Minimum = 90, Maximum = 160, Value = initial, IsSnapToTickEnabled = true };
            slider.ValueChanged += (_, _) => { save((int)slider.Value); Apply(); };
            sp.Children.Add(Metric(label, slider, Note(""), "%"));
            return slider;
        }
        var answer = Spacing("AI 답변 줄간격", _app.Prefs.AnswerSpacing, v => _app.Prefs.AnswerSpacing = v);
        var request = Spacing("사용자 요청 줄간격", _app.Prefs.RequestSpacing, v => _app.Prefs.RequestSpacing = v);
        sp.Children.Add(MaruiDialog.Button("줄간격 초기화", () => { answer.Value = 100; request.Value = 100; }));
        PushPage("채팅창", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowToolRunner()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var ring = new SlotRingControl(_app.Theme, 0, 1) { HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(0, 8, 0, 8) };
        var desc = new TextBlock { Text = "실행 슬롯 불러오는 중…", HorizontalAlignment = HorizontalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMuted) };
        bool polling = false;
        desc.TextWrapping = TextWrapping.Wrap;
        var occupied = Note("");
        var free = Note("");
        var waiting = Note("");
        var oldest = Note("");
        var legend = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        legend.Children.Add(Note("● 사용 중"));
        legend.Children.Add(occupied);
        legend.Children.Add(Note("○ 빈 슬롯"));
        legend.Children.Add(free);
        var chart = new System.Windows.Controls.Primitives.UniformGrid { Columns = 2 };
        chart.Children.Add(ring);
        chart.Children.Add(legend);
        var stats = new System.Windows.Controls.Primitives.UniformGrid { Columns = 2 };
        foreach (var (name, value) in new[] { ("내 대기 작업", waiting), ("최장 대기", oldest) })
        {
            var column = new StackPanel();
            column.Children.Add(Note(name));
            column.Children.Add(value);
            stats.Children.Add(column);
        }
        foreach (var value in new[] { occupied, free, waiting, oldest })
            value.FontWeight = FontWeights.Bold;
        var details = new Border { Child = stats, Padding = new Thickness(12), CornerRadius = new CornerRadius(12),
            BorderBrush = ThemeManager.ToBrush(t.Border), BorderThickness = new Thickness(1), Margin = new Thickness(0,12,0,12) };
        var card = MakeCard(t, "공용 실행 슬롯", chart, details, desc);
        var stack = (StackPanel)card.Child;
        var heading = stack.Children[0];
        stack.Children.RemoveAt(0);
        var header = new DockPanel();
        var refresh = IconAction("reload", "새로고침", () => _ = Poll());
        DockPanel.SetDock(refresh, Dock.Right);
        header.Children.Add(refresh);
        header.Children.Add(heading);
        stack.Children.Insert(0,header);
        sp.Children.Add(card);
        async Task Poll()
        {
            if (polling || !sp.IsLoaded) return;
            polling = true;
            try
            {
                var ex = await _app.Gateway.GetAsync(GatewayClient.RunnerPath + "execution");
                int used = Int(ex, "occupied");
                int total = Math.Max(1, Int(ex, "slots", 1));
                if (!sp.IsLoaded) return;
                ring.UpdateSlots(used, total);
                var age = TimeSpan.FromSeconds(Math.Max(0, Long(ex, "oldest_seconds")));
                occupied.Text = $"{used}개";
                free.Text = $"{Math.Max(0, total - used)}개";
                waiting.Text = $"{Int(ex, "waiting")}건";
                oldest.Text = $"{(int)age.TotalMinutes}분 {age.Seconds}초";
                desc.Text = $"{DateTime.Now:T} 기준 · 10초마다 갱신";
            }
            catch (Exception e) { desc.Text = "조회 실패: " + e.Message; }
            finally { polling = false; }
        }

        PushPage("Tool Runner", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
        _runnerTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(10) };
        _runnerTimer.Tick += (_, _) => _ = Poll();
        var timer = _runnerTimer;
        sp.Loaded += (_, _) => { _ = Poll(); timer.Start(); };
        sp.Unloaded += (_, _) => timer.Stop();
    }

    private void ShowLabSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var cb = new CheckBox
        {
            Content = "AI 응답 시 직전 사람 간 대화(Silent) 맥락 함께 전달",
            IsEnabled = false,
            Style = (Style)FindResource("SettingsSwitch"),
            Margin = new Thickness(0, 4, 0, 8)
        };
        var desc = new TextBlock
        {
            Text = "켜짐: 직전 AI 응답 이후 Silent 모드로 두 사람이 주고받은 대화를 묶어 마스터 AI 세션에 전달합니다.\n꺼짐: AI에게 보낸 메시지 1건만 AI에 전달합니다.",
            TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12
        };
        sp.Children.Add(MakeCard(t, "공유 대화 AI 맥락 전달", cb, desc));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var data = await _app.Gateway.GetAsync("/v1/settings/lab");
                cb.IsChecked = Bool(data, "shared_ai_include_context", true);
                cb.IsEnabled = true;
                cb.Click += async (_, _) =>
                {
                    cb.IsEnabled = false;
                    try { await _app.Gateway.PutAsync("/v1/settings/lab", Obj("shared_ai_include_context", cb.IsChecked == true)); }
                    catch (Exception ex) { cb.IsChecked = cb.IsChecked != true; MaruiDialog.Show("저장 실패: " + ex.Message); }
                    finally { cb.IsEnabled = true; }
                };
            }
            catch (Exception ex) { cb.IsEnabled = false; sp.Children.Add(Note("조회 실패: " + ex.Message)); }
        });

        PushPage("실험실", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private static Border MakeCard(ResolvedTheme t, string title, params UIElement[] children)
    {
        var stack = new StackPanel();
        stack.Children.Add(new TextBlock
        {
            Text = title,
            TextWrapping = TextWrapping.Wrap,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            Margin = new Thickness(0, 0, 0, 8)
        });
        foreach (var ch in children) stack.Children.Add(ch);
        return new Border
        {
            CornerRadius = new CornerRadius(16),
            Background = ThemeManager.ToBrush(t.BgSurface),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            Padding = new Thickness(14),
            Margin = new Thickness(0, 0, 0, 12),
            Child = stack
        };
    }
}
