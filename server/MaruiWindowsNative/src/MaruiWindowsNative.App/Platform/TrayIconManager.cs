using System.Windows;
using System.Windows.Threading;
using Microsoft.Win32;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.Core.Services;
using Drawing = System.Drawing;
using WinForms = System.Windows.Forms;

namespace MaruiWindowsNative.App.Platform;

public sealed class TrayIconManager : IDisposable
{
    private readonly WinForms.NotifyIcon _notifyIcon;
    private readonly Func<bool> _isOnline;
    private readonly Func<bool> _isAlwaysOnTop;
    private readonly Func<bool> _isNotifyEnabled;
    private TrayPopupWindow? _activePopup;
    private readonly Dispatcher _dispatcher = Application.Current.Dispatcher;
    private readonly DispatcherTimer _restoreTimer = new() { Interval = TimeSpan.FromSeconds(1) };
    private bool _disposed;
    private int _request;

    public event Action? OpenRequested;
    public event Action? TogglePinRequested;
    public event Action? ToggleNotifyRequested;
    public event Action<bool>? AutoStartChanged;
    public event Action? UpdateRequested;
    private bool _newVersion;
    internal void UpdateBadge(bool available)
    {
        _newVersion = available;
        _activePopup?.SetUpdateAvailable(available);
    }
    public event Action? ExitRequested;

    public TrayIconManager(
        Func<bool> isOnline,
        Func<bool> isAlwaysOnTop,
        Func<bool> isNotifyEnabled)
    {
        _isOnline = isOnline;
        _isAlwaysOnTop = isAlwaysOnTop;
        _isNotifyEnabled = isNotifyEnabled;

        _notifyIcon = new WinForms.NotifyIcon
        {
            Text = "마루이 AI",
            Visible = true,
            Icon = LoadAppIcon()
        };

        // MouseClick can be suppressed after a double-click. The shell still
        // delivers the button release, including when the app is hidden.
        _notifyIcon.MouseUp += OnMouseUp;
        _restoreTimer.Tick += RestoreIcon;
        SystemEvents.PowerModeChanged += PowerChanged;
        SystemEvents.SessionSwitch += SessionChanged;
    }

    private void PowerChanged(object sender, PowerModeChangedEventArgs e)
    {
        if (e.Mode == PowerModes.Resume) ScheduleRestore();
    }

    private void SessionChanged(object sender, SessionSwitchEventArgs e)
    {
        if (e.Reason is SessionSwitchReason.SessionUnlock or SessionSwitchReason.RemoteConnect)
            ScheduleRestore();
    }

    private void ScheduleRestore() => _dispatcher.InvokeAsync(() =>
    {
        if (_disposed) return;
        _restoreTimer.Stop();
        _restoreTimer.Start();
    });

    // NotifyIcon already handles TaskbarCreated. Re-register after the shell
    // settles on resume/unlock, unless a click already proved the icon works.
    internal void RestoreIcon(object? sender, EventArgs e)
    {
        _restoreTimer.Stop();
        if (_disposed) return;
        _notifyIcon.Visible = false;
        _notifyIcon.Visible = true;
    }

    internal void OnMouseUp(object? sender, WinForms.MouseEventArgs e)
    {
        if (_disposed) return;
        _restoreTimer.Stop();
        if (e.Button == WinForms.MouseButtons.Left)
        {
            ++_request;
            ClosePopup();
            _dispatcher.InvokeAsync(() => { if (!_disposed) OpenRequested?.Invoke(); });
            return;
        }
        if (e.Button != WinForms.MouseButtons.Right) return;

        // Capture the click now, before queued work can change the cursor or
        // monitor. Cancel a pending retry when a newer click supersedes it.
        int request = ++_request;
        Drawing.Point? point = null;
        void Open(bool retry)
        {
            if (_disposed || request != _request) return;
            try
            {
                point ??= WinForms.Cursor.Position;
                ShowCustomTrayMenu(point.Value);
            }
            catch (Exception ex)
            {
                System.Diagnostics.Trace.TraceWarning("Tray menu: {0}", ex);
                ClosePopup();
                if (retry) _dispatcher.InvokeAsync(() => Open(false), DispatcherPriority.ContextIdle);
            }
        }
        Open(true);
    }

    private void ClosePopup()
    {
        var old = _activePopup;
        _activePopup = null;
        try { old?.Close(); }
        catch (InvalidOperationException) { /* already closing on deactivation */ }
    }

    private static Drawing.Icon LoadAppIcon()
    {
        var icoPath = Path.Combine(AppContext.BaseDirectory, "Assets", "app.ico");
        if (File.Exists(icoPath))
            return new Drawing.Icon(icoPath);
        return Drawing.SystemIcons.Application;
    }

    private void ShowCustomTrayMenu(Drawing.Point pt)
    {
        ClosePopup();
        var popup = new TrayPopupWindow(
            online: _isOnline(),
            alwaysOnTop: _isAlwaysOnTop(),
            notifyEnabled: _isNotifyEnabled(),
            autoStartEnabled: StartupRegistry.IsEnabled());

        popup.OpenRequested += () => OpenRequested?.Invoke();
        popup.TogglePinRequested += () => TogglePinRequested?.Invoke();
        popup.ToggleNotifyRequested += () => ToggleNotifyRequested?.Invoke();
        popup.ToggleAutoStartRequested += () =>
        {
            bool next = !StartupRegistry.IsEnabled();
            StartupRegistry.SetEnabled(next);
            AutoStartChanged?.Invoke(next);
        };
        popup.SetUpdateAvailable(_newVersion);
        popup.UpdateRequested += () => UpdateRequested?.Invoke();
        popup.ExitRequested += () => ExitRequested?.Invoke();
        popup.Closed += (_, _) =>
        {
            if (_activePopup == popup) _activePopup = null;
        };

        _activePopup = popup;

        // Measure desired size before showing so bottom sits directly above the tray icon
        popup.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        double popupW = popup.DesiredSize.Width > 0 ? popup.DesiredSize.Width : 248;
        double popupH = popup.DesiredSize.Height > 0 ? popup.DesiredSize.Height : 230;

        var screen = WinForms.Screen.FromPoint(pt);

        var scale = MonitorArea.Scale(screen);
        double iconCenterX = pt.X / scale;
        double iconCenterY = pt.Y / scale;
        var workArea = MonitorArea.WorkArea(screen);
        popup.MaxWidth = Math.Max(1, workArea.Width - 12);
        popup.MaxHeight = Math.Max(1, workArea.Height - 12);

        // Approximate tray icon bounding box centered on right-click point (24x24 DIP)
        // If click is on bottom taskbar, anchor top of icon right around taskbar top edge.
        double iconTop = Math.Min(iconCenterY - 12, workArea.Bottom);
        var iconRect = new RectD(iconCenterX - 12, iconTop, 24, 24);

        var pos = TrayAnchorCalculator.ComputePopupTopLeft(
            iconRect,
            popupW,
            popupH,
            workArea,
            verticalGap: 4.0,
            edgeMargin: 6.0);

        popup.Left = pos.X;
        popup.Top = pos.Y;
        popup.Show();
        popup.Activate();

        // Re-align using actual rendered height so the bottom edge sits right above the tray icon
        popup.Dispatcher.InvokeAsync(() =>
        {
            if (_activePopup != popup || !popup.IsVisible) return;
            var exact = TrayAnchorCalculator.ComputePopupTopLeft(
                iconRect,
                popup.ActualWidth,
                popup.ActualHeight,
                workArea,
                verticalGap: 4.0,
                edgeMargin: 6.0);
            MonitorArea.Move(popup, exact, scale);
        }, DispatcherPriority.Loaded);
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        SystemEvents.PowerModeChanged -= PowerChanged;
        SystemEvents.SessionSwitch -= SessionChanged;
        _restoreTimer.Stop();
        _restoreTimer.Tick -= RestoreIcon;
        _notifyIcon.MouseUp -= OnMouseUp;
        ClosePopup();
        _notifyIcon.Visible = false;
        _notifyIcon.Dispose();
    }
}
