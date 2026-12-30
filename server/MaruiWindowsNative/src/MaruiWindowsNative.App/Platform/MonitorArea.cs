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

    public static RectD WorkArea(Screen screen)
    {
        var bounds = screen.WorkingArea;
        var scale = Scale(screen);
        return new RectD(bounds.Left / scale, bounds.Top / scale, bounds.Width / scale, bounds.Height / scale);
    }
}
