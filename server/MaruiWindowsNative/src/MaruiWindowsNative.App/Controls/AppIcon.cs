using System.Windows;
using System.Windows.Controls;

namespace MaruiWindowsNative.App.Controls;

internal static class AppIcon
{
    public static FrameworkElement Get(string name, double size = 20)
    {
        var icon = (FrameworkElement)Application.Current.FindResource("Icon_" + name);
        icon.Width = icon.Height = size;
        return icon;
    }

    public static StackPanel Label(string name, string text)
    {
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(Get(name));
        row.Children.Add(new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(9, 0, 0, 0) });
        return row;
    }
}
