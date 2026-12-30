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
    public ToastNotifier Toast { get; private set; } = null!;
    public BackgroundNotificationService Notifications { get; private set; } = null!;
    public TrayIconManager Tray { get; private set; } = null!;
    public SingleInstanceManager SingleInstance { get; private set; } = null!;

    private MainWindow? _mainWindow;
    private bool _exiting;

    public bool IsExiting => _exiting;
    public static new App Current => (App)Application.Current;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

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

        Toast = new ToastNotifier();
        Toast.RegisterActivationHandler();
        Toast.NotificationActivated += (kind, target) =>
        {
            Dispatcher.InvokeAsync(() => HandleDeepLink(kind, target));
        };

        Notifications = new BackgroundNotificationService(Gateway, KeyStore, Prefs, Toast);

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
        var candidate = new GatewayClient(login.Origin);
        try
        {
            await candidate.LoginAsync(login.Key);
            string account = Prefs.BindAccount(login.Key, login.Origin);
            var cache = new ImageDiskCache(Path.Combine(Prefs.RootDirectory, "cache", account));
            if (remember) KeyStore.Save(login);
            Notifications.Dispose();
            Gateway.Dispose();
            Gateway = candidate;
            ImageCache = cache;
            Notifications = new BackgroundNotificationService(Gateway, KeyStore, Prefs, Toast);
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
        try { _mainWindow?.SaveWindowBounds(); } catch { }
        try { Notifications.Dispose(); } catch { }
        try { Tray.Dispose(); } catch { }
        try { Gateway.Dispose(); } catch { }
        try { SingleInstance.Dispose(); } catch { }
        try { _mainWindow?.Close(); } catch { }
        Shutdown(0);
    }
}
