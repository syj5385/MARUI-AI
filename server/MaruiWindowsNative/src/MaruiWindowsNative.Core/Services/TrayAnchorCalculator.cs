namespace MaruiWindowsNative.Core.Services;

public readonly record struct RectD(double Left, double Top, double Width, double Height)
{
    public double Right => Left + Width;
    public double Bottom => Top + Height;
}

public readonly record struct PointD(double X, double Y);

/// <summary>
/// Computes the top-left position for the custom rounded tray popup menu so that
/// its bottom edge sits directly above the tray icon (with screen clamping).
/// </summary>
public static class TrayAnchorCalculator
{
    public static RectD RestoreWindow(RectD saved, IReadOnlyList<RectD> screens, RectD primary)
    {
        // A straddling window belongs on the display which showed most of it.
        var area = screens.Where(screen =>
                Math.Min(screen.Right, saved.Right) - Math.Max(screen.Left, saved.Left) >= 96 &&
                saved.Top >= screen.Top && saved.Top + 36 <= screen.Bottom)
            .OrderByDescending(screen =>
                (Math.Min(screen.Right, saved.Right) - Math.Max(screen.Left, saved.Left)) *
                (Math.Min(screen.Bottom, saved.Bottom) - saved.Top))
            .FirstOrDefault();
        bool missing = area.Width <= 0 || area.Height <= 0;
        if (missing) area = primary;
        var width = Math.Min(saved.Width, area.Width);
        var height = Math.Min(saved.Height, area.Height);
        return new RectD(
            missing ? area.Left + (area.Width - width) / 2 : Math.Clamp(saved.Left, area.Left, area.Right - width),
            missing ? area.Top + (area.Height - height) / 2 : Math.Clamp(saved.Top, area.Top, area.Bottom - height),
            width, height);
    }

    public static RectD NotificationBounds(RectD area, int index, int count, double width, double height)
    {
        if (count < 1 || index < 0 || index >= count) throw new ArgumentOutOfRangeException(nameof(index));
        var gap = Math.Min(6d, Math.Min(area.Width, area.Height) / 8);
        width = Math.Min(width, area.Width - 2 * gap);
        height = Math.Min(height, Math.Floor((area.Height - 2 * gap) / count));
        return new RectD(area.Right - gap - width, area.Bottom - gap - (index + 1) * height, width, height);
    }

    public static PointD ComputePopupTopLeft(
        RectD trayIconRect,
        double popupWidth,
        double popupHeight,
        RectD workArea,
        double verticalGap = 8.0,
        double edgeMargin = 8.0)
    {
        // Center horizontally on the tray icon, then clamp inside the monitor work area.
        double iconCenterX = trayIconRect.Left + (trayIconRect.Width / 2.0);
        double left = iconCenterX - (popupWidth / 2.0);
        left = Math.Clamp(left, workArea.Left + edgeMargin, Math.Max(workArea.Left + edgeMargin, workArea.Right - popupWidth - edgeMargin));

        // Place bottom of the popup directly above the tray icon top edge.
        double desiredTop = trayIconRect.Top - verticalGap - popupHeight;

        // If the taskbar is at the top of the screen and there isn't room above, place just below the icon.
        if (desiredTop < workArea.Top + edgeMargin)
        {
            double belowTop = trayIconRect.Bottom + verticalGap;
            if (belowTop + popupHeight <= workArea.Bottom - edgeMargin)
                desiredTop = belowTop;
            else
                desiredTop = Math.Clamp(desiredTop, workArea.Top + edgeMargin, Math.Max(workArea.Top + edgeMargin, workArea.Bottom - popupHeight - edgeMargin));
        }

        // Also clamp so bottom doesn't exceed workArea.Bottom when taskbar is at bottom.
        double maxTop = Math.Max(workArea.Top + edgeMargin, workArea.Bottom - popupHeight - edgeMargin);
        if (trayIconRect.Top >= workArea.Bottom - 2)
        {
            // Tray icon is inside bottom taskbar: anchor right above the tray icon top (or work area bottom)
            desiredTop = Math.Min(trayIconRect.Top - verticalGap - popupHeight, maxTop);
        }

        return new PointD(Math.Round(left), Math.Round(Math.Clamp(desiredTop, workArea.Top + edgeMargin, maxTop)));
    }
}
