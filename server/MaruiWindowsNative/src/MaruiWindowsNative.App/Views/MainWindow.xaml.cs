using System.Windows.Controls;
using System.ComponentModel;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Input;
using System.Windows.Shell;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public partial class MainWindow : Window
{
    private readonly App _app;
    private readonly SessionDrawerControl _drawer;
    private readonly CalendarPanelControl _calendar;
    internal bool HasUpdateBlocker => _primaryChat.HasUpdateBlocker || _secondaryChat?.HasUpdateBlocker == true;
    private readonly ChatPaneControl _primaryChat;
    private ChatPaneControl? _secondaryChat;
    private readonly List<JsonObject> _models = new();
    private List<JsonObject> _sessions = new();
    private List<JsonObject> _friendSessions = new();
    private JsonObject _generalSettings = new();
    private int _pendingFriendRequests;
    private int _listGeneration, _nextOffset = -1;
    private HashSet<string> _unread = new();
    private bool _usageAllowed;
    private bool _initialized;
    private DispatcherTimer? _noticeTimer;

    private GatewayTrust _trust = GatewayTrust.Windows;

    public bool IsConnected { get; private set; }

    public MainWindow(App app)
    {
        _app = app;
        InitializeComponent();

        var saved = app.KeyStore.Read();
        GatewayAddressBox.Text = saved?.Origin ?? GatewayClient.DefaultOrigin;
        DisplayTrust(saved?.Trust ?? GatewayTrust.Windows);
        GatewayAddressBox.TextChanged += (_, _) =>
        {
            DisplayTrust(GatewayTrust.Windows);
            GatewayKeyBox.Clear();
        };
        GatewayAddressBox.GotKeyboardFocus += (_, _) => GatewayAddressBox.SelectAll();
        GatewayAddressBox.KeyDown += (_, e) =>
        {
            if (e.Key == Key.Enter) { e.Handled = true; GatewayKeyBox.Focus(); }
        };
        _drawer = new SessionDrawerControl(_app);
        _calendar = new CalendarPanelControl(_app);
        _primaryChat = new ChatPaneControl(_app);
        TrackTopBar(_primaryChat);
        // Keep the window controls reachable without reversing the scroll.
        PreviewMouseMove += (_, e) =>
        {
            if (_hiddenBar > 0 && e.GetPosition(this).Y <= 12) SetHiddenBar(0);
        };
        TitleBar.GotKeyboardFocus += (_, _) => SetHiddenBar(0);

        DrawerHost.Content = _drawer;
        CalendarHost.Content = _calendar;
        PrimaryPaneHost.Content = _primaryChat;

        _primaryChat.FirstSetupCompleted += () => _secondaryChat?.ClearPendingSetup();
        _primaryChat.NoticeRequested += ShowNotice;
        _primaryChat.SessionsListRefreshRequested += () => _ = RefreshSessionsAndFriendsAsync();
        _primaryChat.SessionChanged += _ => _drawer.SetActiveSession(_primaryChat.CurrentSession, _primaryChat.HasPendingTurn);
        _drawer.MoreRequested += () => _ = RefreshSessionsAndFriendsAsync(more: true);
        _drawer.Notice += ShowNotice;
        _drawer.Removed += sid =>
        {
            if (_primaryChat.CurrentSessionId == sid) _ = _primaryChat.OpenSessionAsync("");
            if (_secondaryChat?.CurrentSessionId == sid) _ = _secondaryChat.OpenSessionAsync("");
        };
        _drawer.SharedReset += sid =>
        {
            if (_primaryChat.CurrentSessionId == sid) _ = _primaryChat.OpenSessionAsync(sid);
            if (_secondaryChat?.CurrentSessionId == sid) _ = _secondaryChat.OpenSessionAsync(sid);
        };

        _drawer.SessionSelected += sid => { CloseOverlay(); _ = _primaryChat.OpenSessionAsync(sid); };
        _drawer.NewChatRequested += () => ChooseNewChat(_primaryChat);
        _drawer.SplitSessionRequested += sid => OpenSplitSession(sid);
        _drawer.SettingsRequested += OpenSettings;
        _drawer.KeysRequested += () => OpenKeys(_app.Gateway.Origin);
        _calendar.ScheduleRequested += date => ShowPanel(p => p.ScheduleEditor(null, date));
        _drawer.UpdatesRequested += () => new UpdatesWindow(_app) { Owner = this }.Show();
        _drawer.FriendsManageRequested += OpenFriends;
        _drawer.RefreshRequested += () => _ = RefreshSessionsAndFriendsAsync();

        _calendar.CloseRequested += () => { _calendarOpen = false; ApplyLayout(); };
        _calendar.OpenSessionRequested += sid => { CloseOverlay(); _ = _primaryChat.OpenSessionAsync(sid); };

        RestoreWindowBounds();
        ApplyAlwaysOnTop(_app.Prefs.AlwaysOnTop);

        UpdateMaximizeVisual();
        SizeChanged += (_, _) =>
        {
            bool wide = ActualWidth >= 640;
            Grid.SetColumn(BrandSlot, wide ? 0 : 1);
            Grid.SetColumnSpan(BrandSlot, wide ? 3 : 1);
            ApplyLayout();
        };
        ChatShell.SizeChanged += (_, _) => ApplyLayout();
        PreviewMouseDown += (_, e) =>
        {
            if (!IsConnected || e.ChangedButton is not (MouseButton.XButton1 or MouseButton.XButton2)) return;
            if (SettingsHost.Content is SettingsPanel settings)
            {
                settings.MouseNavigate(e.ChangedButton);
                e.Handled = true;
                return;
            }
            if (Scrim.IsVisible && e.ChangedButton == MouseButton.XButton1)
            {
                CloseOverlay();
                e.Handled = true;
                return;
            }
            var pane = _secondaryChat is { IsVisible:true, IsMouseOver:true } ? _secondaryChat : _primaryChat;
            e.Handled = pane.Traverse(e.ChangedButton == MouseButton.XButton2);
        };
        PreviewKeyDown += (_, e) =>
        {
            if (SettingsHost.Content is SettingsPanel || e.Key is Key.ImeProcessed or Key.DeadCharProcessed) return;
            var shortcut = Shortcut(e.Key, Keyboard.Modifiers, e.IsRepeat, IsConnected);
            if (shortcut != null)
            {
                var pane = _secondaryChat is { IsKeyboardFocusWithin: true } ? _secondaryChat : _primaryChat;
                switch (shortcut)
                {
                    case ShellAction.NewChat: ChooseNewChat(pane); break;
                    case ShellAction.Focus: CloseOverlay(); pane.FocusComposer(); break;
                    case ShellAction.Drawer: MenuBtn_Click(this, e); break;
                    case ShellAction.Settings: CloseOverlay(); OpenSettings(); break;
                }
                e.Handled = true;
                return;
            }
            if (e.Key==Key.Escape && _calendarOpen && _calendar.DismissEditor()) { e.Handled=true; return; }
            if (e.Key == Key.Escape && Scrim.Visibility == Visibility.Visible)
            {
                CloseOverlay();
                e.Handled = true;
            }
        };
        StateChanged += (_, _) => UpdateMaximizeVisual();
        Loaded += (_, _) => StartInitialBoot();
    }

    internal enum ShellAction { NewChat, Focus, Drawer, Settings }
    internal static ShellAction? Shortcut(Key key, ModifierKeys modifiers, bool repeat, bool connected)
    {
        if (!connected || repeat || modifiers != ModifierKeys.Control) return null;
        return key switch
        {
            Key.N => ShellAction.NewChat,
            Key.L => ShellAction.Focus,
            Key.B => ShellAction.Drawer,
            Key.OemComma => ShellAction.Settings,
            _ => null
        };
    }

    public void InitializeWithoutShowing()
    {
        StartInitialBoot();
    }

    private void StartInitialBoot()
    {
        if (_initialized) return;
        _initialized = true;
        if (_app.KeyStore.HasKey)
            _ = ConnectAsync(auto: true);
    }

    private void RestoreWindowBounds()
    {
        var bounds = _app.Prefs.WindowBounds;
        MinHeight = Math.Min(520, SystemParameters.WorkArea.Height);
        MinWidth = Math.Min(400, SystemParameters.WorkArea.Width);
        if (bounds is null)
        {
            Width = Math.Min(Width, SystemParameters.WorkArea.Width);
            Height = Math.Min(Height, SystemParameters.WorkArea.Height);
            WindowStartupLocation = WindowStartupLocation.CenterScreen;
            return;
        }
        var saved = new RectD(bounds.Value.Left, bounds.Value.Top, Math.Max(MinWidth, bounds.Value.Width), Math.Max(MinHeight, bounds.Value.Height));
        var primary = SystemParameters.WorkArea;
        var rect = TrayAnchorCalculator.RestoreWindow(saved,
            System.Windows.Forms.Screen.AllScreens.Select(MonitorArea.WorkArea).ToList(),
            new RectD(primary.Left, primary.Top, primary.Width, primary.Height));
        MinHeight = Math.Min(MinHeight, rect.Height);
        MinWidth = Math.Min(MinWidth, rect.Width);
        Left = rect.Left;
        Top = rect.Top;
        Width = rect.Width;
        Height = rect.Height;
        if (bounds.Value.Maximized) WindowState = WindowState.Maximized;
        UpdateMaximizeVisual();
    }

    public void SaveWindowBounds()
    {
        var rect = WindowState == WindowState.Normal ? new Rect(Left, Top, ActualWidth, ActualHeight) : RestoreBounds;
        if (rect.IsEmpty || rect.Width < MinWidth || rect.Height < MinHeight) return;
        _app.Prefs.WindowBounds = (rect.Left, rect.Top, rect.Width, rect.Height, WindowState == WindowState.Maximized);
    }

    public void ToggleAlwaysOnTop()
    {
        ApplyAlwaysOnTop(!Topmost);
        ShowNotice(Topmost ? "화면 고정을 켰습니다." : "화면 고정을 껐습니다.");
    }

    private void ApplyAlwaysOnTop(bool pinned)
    {
        Topmost = pinned;
        _app.Prefs.AlwaysOnTop = pinned;
        PinBtn.Content = AppIcon.Get(pinned ? "pinned" : "pin", 17);
        PinBtn.Background = pinned ? ThemeManager.ToBrush(_app.Theme.Current.PrimarySoft) : Brushes.Transparent;
    }

    protected override void OnSourceInitialized(EventArgs e)
    {
        base.OnSourceInitialized(e);
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22000)) return;

        // DWMWCP_ROUND is a preference. DWM owns the border, shadow and
        // the decision to square corners for maximized or snapped windows.
        const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        int preference = 2; // DWMWCP_ROUND
        var handle = new System.Windows.Interop.WindowInteropHelper(this).Handle;
        int result = DwmSetWindowAttribute(handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref preference, sizeof(int));
        if (result < 0)
            System.Diagnostics.Trace.WriteLine($"Window corner preference unavailable (0x{result:X8}).");
    }

    [System.Runtime.InteropServices.DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

    private void UpdateMaximizeVisual()
    {
        bool max = WindowState == WindowState.Maximized;
        MaximizeBtn.Content = AppIcon.Get(max ? "restore" : "max", 17);
        MaximizeBtn.ToolTip = max ? "이전 크기로 복원" : "최대화";
        // Keep the client area inside the invisible resize frame when maximized.
        WindowContent.Margin = max ? SystemParameters.WindowResizeBorderThickness : new Thickness(0);
    }

    private void DisplayTrust(GatewayTrust trust)
    {
        _trust = trust;
        TrustName.Text = trust.Label;
        TrustDetails.Text = trust.Fingerprint is string fingerprint
            ? $"이 서버에만 적용됩니다. 관리자에게 받은 지문과 비교하세요.\nSHA-256\n{fingerprint}"
            : "파일을 선택하지 않으면 Windows가 신뢰하는 인증서를 사용합니다.";
        ResetCaBtn.Visibility = trust == GatewayTrust.Windows ? Visibility.Collapsed : Visibility.Visible;
        RetryLoginBtn.Visibility = Visibility.Collapsed;
        LoginStatusText.Text = "";
    }

    private void PickCa_Click(object sender, RoutedEventArgs e)
    {
        if (!TryLoginOrigin(out _)) return;
        var dialog = new Microsoft.Win32.OpenFileDialog
        {
            Title = "서버 관리자가 제공한 공개 루트 CA 선택",
            Filter = "공개 루트 CA (*.crt;*.cer;*.pem)|*.crt;*.cer;*.pem",
            CheckFileExists = true
        };
        if (dialog.ShowDialog(this) != true) return;
        try
        {
            using var file = File.OpenRead(dialog.FileName);
            if (file.Length > GatewayTrust.MaxFileBytes)
                throw new InvalidDataException("64 KB 이하의 공개 루트 CA 파일을 선택하세요.");
            var bytes = new byte[(int)file.Length];
            file.ReadExactly(bytes);
            DisplayTrust(GatewayTrust.FromFileBytes(bytes));
        }
        catch (InvalidDataException ex) { LoginStatusText.Text = ex.Message; }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            LoginStatusText.Text = "인증서 파일을 읽지 못했습니다. 파일과 접근 권한을 확인하세요.";
        }
    }

    private void BuiltInCa_Click(object sender, RoutedEventArgs e)
    {
        if (TryLoginOrigin(out _)) DisplayTrust(GatewayTrust.BuiltIn);
    }

    private void ResetCa_Click(object sender, RoutedEventArgs e) => DisplayTrust(GatewayTrust.Windows);

    private bool TryLoginOrigin(out string origin)
    {
        if (GatewayClient.TryNormalizeOrigin(GatewayAddressBox.Text, out origin)) return true;
        LoginStatusText.Text = "HTTPS 서버 주소를 입력하세요. 예: https://chat.example.com:5447";
        GatewayAddressBox.Focus();
        return false;
    }

    private async Task ConnectAsync(bool auto)
    {
        if (!ConnectBtn.IsEnabled || !TryLoginOrigin(out var origin)) return;
        var entered = GatewayKeyBox.Password.Trim();
        if (!auto && !GatewayClient.IsValidKeyFormat(entered))
        {
            LoginStatusText.Text = "올바른 Gateway 키를 입력하세요.";
            return;
        }

        ConnectBtn.IsEnabled = false;
        RetryLoginBtn.Visibility = Visibility.Collapsed;
        LoginFormPanel.Visibility = auto ? Visibility.Collapsed : Visibility.Visible;
        TrustPanel.IsEnabled = GatewayAddressBox.IsEnabled = GatewayKeyBox.IsEnabled = false;
        LoginStatusText.Text = auto ? "자동 로그인 확인 중…" : "Gateway에 연결 중입니다…";

        try
        {
            var login = auto ? _app.KeyStore.Read() : new GatewayLogin(origin, entered, _trust);
            if (login is null || login.Origin != origin)
                throw new IOException("저장된 주소와 키를 확인할 수 없습니다. 다시 입력하세요.");

            await _app.ConnectGatewayAsync(login, remember: !auto);
            GatewayAddressBox.Text = origin;
            GatewayKeyBox.Clear();
            LoginStatusText.Text = "";
            IsConnected = true;
            OnlineBadge.Text = "온라인";
            LoginOverlay.Visibility = Visibility.Collapsed;
            ChatShell.Visibility = Visibility.Visible;
            ResultInboxWrap.Visibility = Visibility.Visible;
            CalendarBtn.Visibility = Visibility.Visible;
            ApplyLayout();

            await BootstrapWorkspaceAsync();
            _app.Notifications.Start();
        }
        catch (Exception ex)
        {
            IsConnected = false;
            OnlineBadge.Text = "오프라인";
            LoginFormPanel.Visibility = Visibility.Visible;
            RetryLoginBtn.Visibility = auto ? Visibility.Visible : Visibility.Collapsed;
            LoginStatusText.Text = "연결 실패: " + ex.Message;
        }
        finally
        {
            TrustPanel.IsEnabled = GatewayAddressBox.IsEnabled = GatewayKeyBox.IsEnabled = ConnectBtn.IsEnabled = true;
        }
    }

    private async Task BootstrapWorkspaceAsync()
    {
        try
        {
            var caps = await _app.Gateway.GetAsync("/v1/capabilities");
            _models.Clear();
            var backends = Strings(caps, "agent_backends");
            _usageAllowed = backends.Count > 0;

            foreach (var b in backends)
            {
                string route = b switch
                {
                    "codex" => "/v1/models?details=true",
                    "claude" => "/v1/claude/models",
                    "antigravity" => "/v1/antigravity/models?details=true",
                    _ => ""
                };
                if (string.IsNullOrEmpty(route)) continue;
                try
                {
                    var res = await _app.Gateway.GetAsync(route);
                    foreach (var m in Rows(res, "data"))
                    {
                        m["backend"] = b;
                        _models.Add(m);
                    }
                }
                catch { }
            }

            try { _generalSettings = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath); } catch { }
            var setup = Child(_generalSettings, "first_setup");
            try { setup = await _app.Gateway.GetAsync(GatewayClient.FirstSetupPath); }
            catch (Exception ex) { ShowNotice("첫 설정 조회 실패: " + ex.Message); }

            _primaryChat.ConfigureEnvironment(_models, _generalSettings, _usageAllowed, setup);
            await RefreshSessionsAndFriendsAsync();

            // Open most recently active general conversation (matching 0.8.33 behavior)
            var latest = _sessions.Where(s => s["shared"] is null && Str(s, "status") is not ("deleted" or "archived"))
                .OrderByDescending(s => Str(s, "last_message_at", Str(s, "created_at")), StringComparer.Ordinal).FirstOrDefault();
            await _primaryChat.OpenSessionAsync(latest is not null ? SessionId(latest) : "");
        }
        catch (Exception ex)
        {
            ShowNotice("초기 정보 로드 중 일부 오류: " + ex.Message);
        }
    }

    private async Task RefreshSessionsAndFriendsAsync(bool more = false)
    {
        if (!IsConnected || (more && _nextOffset < 0)) return;
        int generation = ++_listGeneration;
        var gateway = _app.Gateway;
        bool Current() => generation == _listGeneration && IsConnected && _app.Gateway == gateway;
        void Draw() => _drawer.UpdateData(_sessions, _friendSessions, _pendingFriendRequests,
            _nextOffset >= 0, _unread, _primaryChat.CurrentSession, _primaryChat.HasPendingTurn);
        try
        {
            int offset = more ? _nextOffset : 0;
            int target = more ? offset + 50 : Math.Max(50, _sessions.Count);
            var rows = more ? new List<JsonObject>(_sessions) : new List<JsonObject>();
            do
            {
                var page = await gateway.GetAsync($"{GatewayClient.SessionsPath}?limit=50&offset={offset}");
                if (!Current()) return;
                rows.AddRange(Rows(page, page["data"] is JsonArray ? "data" : "sessions"));
                int next = Int(page, "next_offset", -1);
                offset = next > offset ? next : -1;
            } while (offset >= 0 && offset < target);
            _sessions = rows.DistinctBy(SessionId).ToList();
            _nextOffset = offset;
            Draw();
        }
        catch (Exception ex) { if (Current()) ShowNotice("대화 목록 조회 실패: " + ex.Message); }
        if (!Current() || more) return;
        try
        {
            var friends = await gateway.GetAsync("/v1/friends");
            if (!Current()) return;
            _friendSessions = Rows(friends, "friends");
            _pendingFriendRequests = Rows(friends, "incoming").Count;
            Draw();
        }
        catch (Exception ex) { if (Current()) ShowNotice("친구 목록 조회 실패: " + ex.Message); }
        if (!Current()) return;
        try
        {
            var messages = await gateway.GetAsync(GatewayClient.AutomationPath + "/messages");
            if (!Current()) return;
            UpdateUnreadBadge(Int(messages, "inbox_unread"));
            _unread = Strings(messages, "unread").ToHashSet(StringComparer.Ordinal);
            Draw();
        }
        catch (GatewayFailureException) { /* Optional automation permission. */ }
        catch (Exception ex) { if (Current()) ShowNotice("알림 조회 실패: " + ex.Message); }
    }

    private void UpdateUnreadBadge(int unread)
    {
        ResultUnreadBadge.Visibility = unread > 0 ? Visibility.Visible : Visibility.Collapsed;
        ResultUnreadText.Text = unread > 99 ? "99+" : unread.ToString();
    }

    private PaneLayout _layout;
    private bool _drawerPinned = true, _drawerOverlay, _calendarOpen, _splitRequested;

    private void DismissOverlay(object sender, MouseButtonEventArgs e) => CloseOverlay();

    private double _hiddenBar;

    private void TrackTopBar(ChatPaneControl pane)
    {
        pane.SessionChanged += _ => SetHiddenBar(0);
        pane.ReadingScrolled += (delta, position) =>
        {
            if (!IsConnected || SettingsHost.Content != null || Scrim.IsVisible || !pane.IsVisible) return;
            SetHiddenBar(PaneLayout.HiddenHeader(_hiddenBar, delta, position, TitleBar.Height));
        };
    }

    private void SetHiddenBar(double hidden)
    {
        if (hidden == _hiddenBar) return;
        _hiddenBar = hidden;
        TitleBar.Margin = new Thickness(0, -hidden, 0, 0);
        // Only the visible caption should drag the window. Leave native resize edges intact.
        var chrome = WindowChrome.GetWindowChrome(this);
        if (chrome.IsFrozen)
        {
            chrome = (WindowChrome)chrome.Clone();
            WindowChrome.SetWindowChrome(this, chrome);
        }
        chrome.CaptionHeight = TitleBar.Height - hidden;
        _primaryChat.SetHeaderOffset(hidden);
        _secondaryChat?.SetHeaderOffset(hidden);
    }

    private void ChooseNewChat(ChatPaneControl pane)
    {
        var dialog = new NewChatDialog { Owner = this };
        if (dialog.ShowDialog() != true || dialog.SelectedStyle is not string style) return;
        CloseOverlay();
        _ = pane.OpenSessionAsync("", style);
        pane.FocusComposer();
    }

    private void CloseOverlay()
    {
        _drawerOverlay = false;
        if (!_layout.DockCalendar) _calendarOpen = false;
        ApplyLayout();
    }

    private void ApplyLayout()
    {
        _layout = PaneLayout.Measure(ChatShell.ActualWidth, _splitRequested, _drawerPinned);
        if (_layout.DockDrawer) _drawerOverlay = false;
        bool left = _layout.DockDrawer && _drawerPinned;
        bool right = _layout.DockCalendar && _calendarOpen;
        _drawer.CanSplit = !_splitRequested && ChatShell.ActualWidth >= 2 * PaneLayout.MinPane;
        _drawer.Width = left ? PaneLayout.DrawerWidth(ChatShell.ActualWidth) : PaneLayout.OverlayWidth(ChatShell.ActualWidth, ChatShell.ActualHeight);
        LeftColumn.Width = new GridLength(left ? _drawer.Width : 0);
        RightColumn.Width = new GridLength(right ? PaneLayout.CalendarWidth : 0);
        Panel.SetZIndex(DrawerHost, left ? 1 : 3);
        Panel.SetZIndex(CalendarHost, right ? 1 : 3);
        SetPanel(DrawerHost, left || _drawerOverlay, left ? 0 : -_drawer.Width);
        SetPanel(CalendarHost, _calendarOpen, right ? 0 : PaneLayout.CalendarWidth);
        Scrim.Visibility = _drawerOverlay || (_calendarOpen && !right) ? Visibility.Visible : Visibility.Collapsed;
        SplitCol.Width = _layout.Split ? new GridLength(1, GridUnitType.Star) : new GridLength(0);
        SecondaryPaneWrap.Visibility = _layout.Split ? Visibility.Visible : Visibility.Collapsed;
    }

    private static void SetPanel(ContentPresenter host, bool visible, double offset)
    {
        bool opening = visible && host.Visibility != Visibility.Visible;
        host.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
        if (!opening || offset == 0 || !SystemParameters.ClientAreaAnimation) return;
        var slide = new TranslateTransform();
        host.RenderTransform = slide;
        slide.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(offset, 0, TimeSpan.FromMilliseconds(175))
        {
            EasingFunction = new QuadraticEase { EasingMode = EasingMode.EaseOut }
        });
    }

    private void OpenSplitSession(string sessionId)
    {
        SetHiddenBar(0);
        if (ChatShell.ActualWidth < 2 * PaneLayout.MinPane)
        {
            CloseOverlay();
            ShowNotice("창을 넓힌 뒤 분할 화면을 열어 주세요.");
            return;
        }
        if (_secondaryChat is null)
        {
            _secondaryChat = new ChatPaneControl(_app);
            TrackTopBar(_secondaryChat);
            _secondaryChat.FirstSetupCompleted += _primaryChat.ClearPendingSetup;
            _secondaryChat.NoticeRequested += ShowNotice;
            _secondaryChat.SessionsListRefreshRequested += () => _ = RefreshSessionsAndFriendsAsync();
            _secondaryChat.ConfigureEnvironment(_models, _generalSettings, _usageAllowed, new JsonObject());
            SecondaryPaneHost.Content = _secondaryChat;
        }
        _splitRequested = true;
        CloseOverlay();
        _ = _secondaryChat.OpenSessionAsync(sessionId);
    }

    private void OpenSettings() => ShowPanel();

    private void HidePanel()
    {
        if (SettingsHost.Content is null) return;
        SettingsHost.Content = null;
        SettingsHost.Visibility = Visibility.Collapsed;
        ChatShell.IsEnabled = MenuBtn.IsEnabled = CalendarBtn.IsEnabled = ResultInboxBtn.IsEnabled = true;
        if (IsConnected) MenuBtn.Focus();
    }

    private void ShowPanel(Action<SettingsPanel>? start = null)
    {
        if (!IsConnected || SettingsHost.Content is not null) return;
        SetHiddenBar(0);
        CloseOverlay();
        var win = new SettingsPanel(_app, _models)
        {
            ToolSession = _primaryChat.CurrentSession["shared"] is null ? _primaryChat.CurrentSessionId : ""
        };
        win.CloseRequested += () =>
        {
            if (SettingsHost.Content != win) return;
            HidePanel();
            if (_calendarOpen) _ = _calendar.LoadMonthAsync();
        };
        win.UnreadCountChanged += UpdateUnreadBadge;
        win.AttachRequested += file =>
        {
            if (_primaryChat.CurrentSessionId != win.ToolSession || SettingsHost.Content != win) return;
            HidePanel();
            _primaryChat.AddPreparedAttachment(file);
        };
        win.ToolStarted += sid =>
        {
            if (_primaryChat.CurrentSessionId == sid) _ = _primaryChat.OpenSessionAsync(sid);
        };
        win.LogoutRequested += async () => await LogoutAsync();
        win.OpenSharedChatRequested += sid => _ = _primaryChat.OpenSessionAsync(sid);
        win.SessionDeleted += async sid =>
        {
            if (_primaryChat.CurrentSessionId==sid)await _primaryChat.OpenSessionAsync("");
            if (_secondaryChat?.CurrentSessionId==sid)await _secondaryChat.OpenSessionAsync("");
            await RefreshSessionsAndFriendsAsync();
        };
        win.ModelsChanged += saved =>
        {
            _generalSettings=saved;
            _primaryChat.SetModelDefaults(saved);
            _secondaryChat?.SetModelDefaults(saved);
        };
        win.FriendsChanged += () => _ = RefreshSessionsAndFriendsAsync();
        win.AttachmentLimitChanged += limit =>
        {
            _generalSettings["attachment_limit_mib"] = limit;
            _primaryChat.SetAttachmentLimit(limit);
            _secondaryChat?.SetAttachmentLimit(limit);
        };
        win.DisplaySettingsChanged += () =>
        {
            ApplyAlwaysOnTop(Topmost);
        };
        ChatShell.IsEnabled = MenuBtn.IsEnabled = CalendarBtn.IsEnabled = ResultInboxBtn.IsEnabled = false;
        SettingsHost.Content = win;
        SettingsHost.Visibility = Visibility.Visible;
        if (start is not null) win.OpenDirect(start);
    }

    private void OpenFriends() => ShowPanel(p => p.ShowFriends());

    public void OpenSessionFromNotification(string sessionId)
    {
        if (!IsConnected) return;
        HidePanel();
        CloseOverlay();
        _ = _primaryChat.OpenSessionAsync(sessionId);
    }

    public void OpenResultFromNotification(string resultId)
    {
        if (!IsConnected) return;
        if (SettingsHost.Content is SettingsPanel panel) panel.ShowResults(resultId);
        else ShowPanel(p => p.ShowResults(resultId));
    }

    private async Task LogoutAsync()
    {
        SetHiddenBar(0);
        IsConnected = false;
        HidePanel();
        _app.Notifications.Stop();
        foreach (Window window in OwnedWindows.Cast<Window>().ToArray()) window.Close();
        _noticeTimer?.Stop();
        NoticeToast.Visibility = Visibility.Collapsed;
        _primaryChat.ResetLogin();
        _secondaryChat?.ResetLogin();
        _splitRequested = _calendarOpen = _drawerOverlay = false;
        _drawerPinned = true;
        ApplyLayout();
        _listGeneration++;
        _nextOffset = -1;
        _drawer.Clear();
        _calendar.ResetAccount();
        _sessions.Clear();
        _friendSessions.Clear();
        _generalSettings = new JsonObject();
        _models.Clear();
        _usageAllowed = false;
        _pendingFriendRequests = 0;
        await _app.Gateway.LogoutAsync();
        _app.KeyStore.Clear();
        _app.Prefs.ClearAccountBinding();
        OnlineBadge.Text = "오프라인";
        GatewayKeyBox.Clear();
        ChatShell.Visibility = Visibility.Collapsed;
        ResultInboxWrap.Visibility = Visibility.Collapsed;
        CalendarBtn.Visibility = Visibility.Collapsed;
        LoginOverlay.Visibility = Visibility.Visible;
        LoginFormPanel.Visibility = Visibility.Visible;
        DisplayTrust(GatewayTrust.Windows);
        LoginStatusText.Text = "로그아웃되었습니다.";
    }

    private void ShowNotice(string text)
    {
        NoticeToastText.Text = text;
        NoticeToast.Visibility = Visibility.Visible;
        _noticeTimer?.Stop();
        _noticeTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3.2) };
        _noticeTimer.Tick += (_, _) =>
        {
            _noticeTimer.Stop();
            NoticeToast.Visibility = Visibility.Collapsed;
        };
        _noticeTimer.Start();
    }

    // Window & Topbar button handlers
    private void MenuBtn_Click(object sender, RoutedEventArgs e)
    {
        SetHiddenBar(0);
        if (!IsConnected) return;
        if (_layout.DockDrawer) _drawerPinned = !_drawerPinned;
        else _drawerOverlay = !_drawerOverlay;
        if (_drawerOverlay) _calendarOpen = false;
        ApplyLayout();
        if (DrawerHost.IsVisible) _ = RefreshSessionsAndFriendsAsync();
    }

    private void BrandArea_MouseRightButtonUp(object sender, MouseButtonEventArgs e)
    {
        if (!IsConnected) return;
        ShowPanel(p => p.ShowFeedback());
    }

    private void ResultInboxBtn_Click(object sender, RoutedEventArgs e) => ShowPanel(p => p.ShowResults());

    private void CalendarBtn_Click(object sender, RoutedEventArgs e)
    {
        SetHiddenBar(0);
        _drawerOverlay = false;
        _calendarOpen = !_calendarOpen;
        ApplyLayout();
    }

    private void PinBtn_Click(object sender, RoutedEventArgs e) => ToggleAlwaysOnTop();
    private void MinimizeBtn_Click(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;

    private void MaximizeBtn_Click(object sender, RoutedEventArgs e)
    {
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    }

    private void CloseBtn_Click(object sender, RoutedEventArgs e)
    {
        // Close minimizes to system tray to keep Marui tray notifications active
        SaveWindowBounds();
        Hide();
    }

    protected override void OnClosing(CancelEventArgs e)
    {
        if (!_app.IsExiting)
        {
            e.Cancel = true;
            SaveWindowBounds();
            Hide();
            return;
        }
        SaveWindowBounds();
        base.OnClosing(e);
    }

    private void ConnectBtn_Click(object sender, RoutedEventArgs e) => _ = ConnectAsync(auto: false);
    private void RetryLoginBtn_Click(object sender, RoutedEventArgs e) => _ = ConnectAsync(auto: true);
    private void IssueKeyBtn_Click(object sender, RoutedEventArgs e)
    {
        if (TryLoginOrigin(out var origin)) OpenKeys(origin);
    }

    internal void OpenKeys(string origin)
    {
        new KeyManagerWindow(origin, _trust) { Owner = this }.ShowDialog();
    }
    private void GuideBtn_Click(object sender, RoutedEventArgs e)
    {
        if (TryLoginOrigin(out var origin)) MarkdownView.OpenExternalUrl(origin + "/guides");
    }

    private void GatewayKeyBox_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter && ConnectBtn.IsEnabled)
            _ = ConnectAsync(auto: false);
    }

    private void CloseSplitBtn_Click(object sender, RoutedEventArgs e)
    {
        _splitRequested = false;
        ApplyLayout();
    }

    private void SwapSplitBtn_Click(object sender, RoutedEventArgs e)
    {
        if (_secondaryChat is null) return;
        var aSid = _primaryChat.CurrentSessionId;
        var bSid = _secondaryChat.CurrentSessionId;
        _ = _primaryChat.OpenSessionAsync(bSid);
        _ = _secondaryChat.OpenSessionAsync(aSid);
    }
}
