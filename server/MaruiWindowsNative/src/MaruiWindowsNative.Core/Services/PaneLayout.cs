namespace MaruiWindowsNative.Core.Services;

public readonly record struct PaneLayout(bool Split, bool DockDrawer, bool DockCalendar)
{
    public const double CalendarWidth = 340, MinPane = 400;

    public static double OverlayWidth(double width, double height) =>
        width > height || width >= 600 && 4 * width >= 3 * height ? DrawerWidth(width) : width;

    public static double DrawerWidth(double width) => Math.Min(width * .8, Math.Clamp(width * .35, 320, 384));

    public const double TopicLeftInset = 36, TopicRightInset = 16;

    public static double HiddenHeader(double previous, double delta, double position, double height) =>
        Math.Clamp(previous + delta, 0, Math.Min(height, Math.Max(0, position)));

    public static double CardWidth(double available, double maxTranscript, bool topicMode, int percent)
    {
        double width = Math.Min(available, maxTranscript) - (topicMode ? TopicLeftInset + TopicRightInset : 0);
        return Math.Max(0, width) * percent / 100.0;
    }

    public static PaneLayout Measure(double width, bool splitRequested, bool drawerRequested)
    {
        bool split = splitRequested && width >= 2 * MinPane;
        double available = width - (split ? 2 : 1) * MinPane;
        bool drawer = width >= 900 && available >= DrawerWidth(width);
        if (drawer && drawerRequested) available -= DrawerWidth(width);
        return new(split, drawer, width >= 900 && available >= CalendarWidth);
    }
}
