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

        return new PointD(Math.Round(left), Math.Round(desiredTop));
    }
}
