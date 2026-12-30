using System.Runtime.InteropServices;
using MaruiWindowsNative.Core.Services;
using Screen = System.Windows.Forms.Screen;

namespace MaruiWindowsNative.App.Platform;

internal static class MonitorArea
{
    [DllImport("user32.dll")]
    private static extern IntPtr MonitorFromRect(ref NativeRect rect, uint fallback);

    [DllImport("shcore.dll")]
    private static extern int GetDpiForMonitor(IntPtr monitor, int type, out uint x, out uint y);

    [StructLayout(LayoutKind.Sequential)]
    private struct NativeRect { public int Left, Top, Right, Bottom; }

    public static double Scale(Screen screen)
    {
        var bounds = screen.Bounds;
        var rect = new NativeRect { Left = bounds.Left, Top = bounds.Top, Right = bounds.Right, Bottom = bounds.Bottom };
        var monitor = MonitorFromRect(ref rect, 2);
        return GetDpiForMonitor(monitor, 0, out var dpi, out _) == 0 && dpi > 0 ? dpi / 96.0 : 1;
    }

    public static Screen ForWindow(System.Windows.Window? window)
    {
        var handle = window == null ? IntPtr.Zero : new System.Windows.Interop.WindowInteropHelper(window).Handle;
        return handle != IntPtr.Zero ? Screen.FromHandle(handle) : Screen.PrimaryScreen ?? Screen.AllScreens[0];
    }

    public static RectD ForOwner(System.Windows.Window? owner) => WorkArea(ForWindow(owner));

    [DllImport("user32.dll", SetLastError=true)]
    private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int width, int height, uint flags);

    // Work areas on a mixed-DPI desktop do not have a single common DIP origin.
    // Use physical coordinates for the final move, leaving focus and Z order alone.
    public static void Move(System.Windows.Window window, PointD point, double scale)
    {
        var handle = new System.Windows.Interop.WindowInteropHelper(window).Handle;
        const uint noSize = 1, noZOrder = 4, noActivate = 16, noOwnerZOrder = 512;
        if (handle != IntPtr.Zero && SetWindowPos(handle, IntPtr.Zero,
            (int)Math.Round(point.X*scale), (int)Math.Round(point.Y*scale), 0, 0,
            noSize | noZOrder | noActivate | noOwnerZOrder)) return;
        window.Left = point.X;
        window.Top = point.Y;
    }

    public static RectD WorkArea(Screen screen)
    {
        var bounds = screen.WorkingArea;
        var scale = Scale(screen);
        return new RectD(bounds.Left / scale, bounds.Top / scale, bounds.Width / scale, bounds.Height / scale);
    }
}
