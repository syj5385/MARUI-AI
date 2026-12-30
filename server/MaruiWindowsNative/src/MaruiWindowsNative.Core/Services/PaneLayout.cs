namespace MaruiWindowsNative.Core.Services;

public readonly record struct PaneLayout(bool Split, bool DockDrawer, bool DockCalendar)
{
    public const double DrawerWidth = 264, CalendarWidth = 340, MinPane = 400;

    public static PaneLayout Measure(double width, bool splitRequested, bool drawerRequested)
    {
        bool split = splitRequested && width >= 2 * MinPane;
        double available = width - (split ? 2 : 1) * MinPane;
        bool drawer = width >= 900 && available >= DrawerWidth;
        if (drawer && drawerRequested) available -= DrawerWidth;
        return new(split, drawer, width >= 900 && available >= CalendarWidth);
    }
}
