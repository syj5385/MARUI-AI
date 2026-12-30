using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace MaruiWindowsNative.App.Platform;

/// <summary>
/// Blocks screen capture on Windows during sensitive Vault / Secret inputs
/// using Win32 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE).
/// </summary>
public static class CaptureGuard
{
    private const uint WDA_NONE = 0x00000000;
    private const uint WDA_EXCLUDEFROMCAPTURE = 0x00000011;

    private static readonly Dictionary<IntPtr, int> RefCounts = new();

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetWindowDisplayAffinity(IntPtr hWnd, uint dwAffinity);

    public static void Protect(Window window)
    {
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero) return;
        if (!RefCounts.TryGetValue(hwnd, out var count)) count = 0;
        RefCounts[hwnd] = count + 1;
        if (count == 0)
            SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE);
    }

    public static void Release(Window window)
    {
        var hwnd = new WindowInteropHelper(window).Handle;
        if (hwnd == IntPtr.Zero) return;
        if (!RefCounts.TryGetValue(hwnd, out var count)) return;
        count--;
        if (count <= 0)
        {
            RefCounts.Remove(hwnd);
            SetWindowDisplayAffinity(hwnd, WDA_NONE);
        }
        else
        {
            RefCounts[hwnd] = count;
        }
    }
}
