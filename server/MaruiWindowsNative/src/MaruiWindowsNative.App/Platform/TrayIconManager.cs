using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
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

    public event Action? OpenRequested;
    public event Action? TogglePinRequested;
    public event Action? ToggleNotifyRequested;
    public event Action<bool>? AutoStartChanged;
    public event Action? ExitRequested;

    [StructLayout(LayoutKind.Sequential)]
    private struct POINT
    {
        public int X;
        public int Y;
    }

    [DllImport("user32.dll")]
    private static extern bool GetCursorPos(out POINT lpPoint);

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

        _notifyIcon.MouseClick += (_, e) =>
        {
            if (e.Button == WinForms.MouseButtons.Left)
            {
                Application.Current.Dispatcher.InvokeAsync(() => OpenRequested?.Invoke());
            }
            else if (e.Button == WinForms.MouseButtons.Right)
            {
                Application.Current.Dispatcher.InvokeAsync(ShowCustomTrayMenu);
            }
        };

        _notifyIcon.MouseDoubleClick += (_, e) =>
        {
            if (e.Button == WinForms.MouseButtons.Left)
                Application.Current.Dispatcher.InvokeAsync(() => OpenRequested?.Invoke());
        };
    }

    private static Drawing.Icon LoadAppIcon()
    {
        var icoPath = Path.Combine(AppContext.BaseDirectory, "Assets", "app.ico");
        if (File.Exists(icoPath))
            return new Drawing.Icon(icoPath);
        return Drawing.SystemIcons.Application;
    }

    private void ShowCustomTrayMenu()
    {
        try
        {
            _activePopup?.Close();
        }
        catch { }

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

        GetCursorPos(out var pt);
        var screen = WinForms.Screen.FromPoint(new Drawing.Point(pt.X, pt.Y));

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
            if (!popup.IsLoaded) return;
            var exact = TrayAnchorCalculator.ComputePopupTopLeft(
                iconRect,
                popup.ActualWidth,
                popup.ActualHeight,
                workArea,
                verticalGap: 4.0,
                edgeMargin: 6.0);
            MonitorArea.Move(popup, exact, scale);
        }, System.Windows.Threading.DispatcherPriority.Loaded);
    }

    public void Dispose()
    {
        try { _activePopup?.Close(); } catch { }
        _notifyIcon.Visible = false;
        _notifyIcon.Dispose();
    }
}
