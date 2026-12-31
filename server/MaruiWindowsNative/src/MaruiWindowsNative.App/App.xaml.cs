using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media.Animation;
using System.Windows;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.App.Views;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App;

public partial class App : Application
{
    public LocalPreferences Prefs { get; private set; } = null!;
    public DpapiKeyStore KeyStore { get; private set; } = null!;
    public ThemeManager Theme { get; private set; } = null!;
    public GatewayClient Gateway { get; private set; } = null!;
    public ImageDiskCache ImageCache { get; private set; } = null!;
    public TrayNotificationPresenter TrayNotifications { get; private set; } = null!;
    public BackgroundNotificationService Notifications { get; private set; } = null!;
    public TrayIconManager Tray { get; private set; } = null!;
    public SingleInstanceManager SingleInstance { get; private set; } = null!;

    private MainWindow? _mainWindow;
    private TrayUpdates? _updates;
    internal bool HasUpdateBlocker => _mainWindow?.HasUpdateBlocker == true;
    private bool _exiting;

    public bool IsExiting => _exiting;
    public static new App Current => (App)Application.Current;

    private static void RevealScrollThumb(object sender, ScrollChangedEventArgs e)
    {
        if (sender is not ScrollViewer view || e.OriginalSource != view) return;
        void Show(string part)
        {
            if (view.Template?.FindName(part, view) is not ScrollBar bar || bar.IsMouseOver ||
                bar.Template?.FindName("Grip", bar) is not Thumb thumb) return;
            var fade = new DoubleAnimationUsingKeyFrames { FillBehavior = FillBehavior.Stop };
            fade.KeyFrames.Add(new DiscreteDoubleKeyFrame(.48, TimeSpan.Zero));
            fade.KeyFrames.Add(new LinearDoubleKeyFrame(.48, TimeSpan.FromMilliseconds(650)));
            fade.KeyFrames.Add(new LinearDoubleKeyFrame(0, TimeSpan.FromMilliseconds(950)));
            thumb.BeginAnimation(UIElement.OpacityProperty, fade);
        }
        if (e.VerticalChange != 0) Show("PART_VerticalScrollBar");
        if (e.HorizontalChange != 0) Show("PART_HorizontalScrollBar");
    }

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        EventManager.RegisterClassHandler(typeof(ScrollViewer), ScrollViewer.ScrollChangedEvent,
            new ScrollChangedEventHandler(RevealScrollThumb));

        SingleInstance = new SingleInstanceManager();
        if (!SingleInstance.IsPrimary)
        {
            SingleInstanceManager.SignalPrimary("activate");
            Shutdown(0);
            return;
        }

        Prefs = new LocalPreferences();
        KeyStore = new DpapiKeyStore(Prefs.RootDirectory);
        Theme = new ThemeManager(Prefs);
        Theme.ReloadAndApply();
        Gateway = new GatewayClient();
        ImageCache = new ImageDiskCache();
        _ = Task.Run(() => ImageCache.SweepExpired());

        TrayNotifications = new TrayNotificationPresenter();
        TrayNotifications.NotificationActivated += HandleDeepLink;

        Notifications = new BackgroundNotificationService(Gateway, KeyStore, Prefs, TrayNotifications);

        _mainWindow = new MainWindow(this);
        MainWindow = _mainWindow;

        Tray = new TrayIconManager(
            isOnline: () => _mainWindow?.IsConnected ?? false,
            isAlwaysOnTop: () => _mainWindow?.Topmost ?? Prefs.AlwaysOnTop,
            isNotifyEnabled: () => Prefs.NotificationsEnabled);

        Tray.OpenRequested += RestoreMainWindow;
        Tray.TogglePinRequested += () => _mainWindow?.ToggleAlwaysOnTop();
        Tray.ToggleNotifyRequested += () => Notifications.SetEnabled(!Prefs.NotificationsEnabled);
        Tray.ExitRequested += ExitApplication;
        _updates = new TrayUpdates(this);
        _updates.Start();

        SingleInstance.MessageReceived += msg =>
        {
            Dispatcher.InvokeAsync(() =>
            {
                if (msg.StartsWith("result:", StringComparison.Ordinal))
                    HandleDeepLink("result", msg["result:".Length..]);
                else if (msg.StartsWith("session:", StringComparison.Ordinal))
                    HandleDeepLink("session", msg["session:".Length..]);
                else
                    RestoreMainWindow();
            });
        };
        SingleInstance.StartListening();

        bool startMinimized = e.Args.Any(a => string.Equals(a, "--minimized", StringComparison.OrdinalIgnoreCase));
        if (startMinimized)
        {
            // Keep running in tray on Windows auto-start while initializing auto-login silently
            _mainWindow.InitializeWithoutShowing();
        }
        else
        {
            _mainWindow.Show();
        }
    }

    public async Task ConnectGatewayAsync(GatewayLogin login, bool remember)
    {
        var candidate = new GatewayClient(login.Origin, trust: login.Trust);
        try
        {
            await candidate.LoginAsync(login.Key);
            string account = Prefs.BindAccount(login.Key, login.Origin);
            var cache = new ImageDiskCache(Path.Combine(Prefs.RootDirectory, "cache", account));
            if (remember) KeyStore.Save(login);
            Notifications.Dispose();
            Gateway.Dispose();
            Gateway = candidate;
            _updates?.RefreshBadge();
            ImageCache = cache;
            Notifications = new BackgroundNotificationService(Gateway, KeyStore, Prefs, TrayNotifications);
            _ = Task.Run(() => cache.SweepExpired());
        }
        catch
        {
            candidate.Dispose();
            throw;
        }
    }

    public void RestoreMainWindow()
    {
        if (_mainWindow is null) return;
        if (!_mainWindow.IsVisible) _mainWindow.Show();
        if (_mainWindow.WindowState == WindowState.Minimized)
            _mainWindow.WindowState = WindowState.Normal;
        _mainWindow.Activate();
        _mainWindow.Focus();
    }

    private void HandleDeepLink(string kind, string target)
    {
        RestoreMainWindow();
        if (_mainWindow is null) return;
        if (kind == "result" && !string.IsNullOrEmpty(target))
            _mainWindow.OpenResultFromNotification(target);
        else if (kind == "session" && !string.IsNullOrEmpty(target))
            _mainWindow.OpenSessionFromNotification(target);
    }

    public void ExitApplication()
    {
        if (_exiting) return;
        _exiting = true;
        _updates?.Dispose();
        try { _mainWindow?.SaveWindowBounds(); } catch { }
        try { Notifications.Dispose(); } catch { }
        try { TrayNotifications.Dispose(); } catch { }
        try { Tray.Dispose(); } catch { }
        try { Gateway.Dispose(); } catch { }
        try { SingleInstance.Dispose(); } catch { }
        try { _mainWindow?.Close(); } catch { }
        Shutdown(0);
    }
}
