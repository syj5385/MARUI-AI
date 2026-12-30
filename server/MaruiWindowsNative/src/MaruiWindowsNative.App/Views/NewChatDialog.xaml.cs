using System.Windows;
using System.Windows.Controls;

namespace MaruiWindowsNative.App.Views;

public partial class NewChatDialog : Window
{
    public string? SelectedStyle { get; private set; }

    public NewChatDialog()
    {
        InitializeComponent();
        SourceInitialized += (_,_) =>
        {
            var area = Platform.MonitorArea.ForOwner(Owner);
            MaxWidth = Math.Max(1,area.Width - 24);
            MaxHeight = Math.Max(1,area.Height - 24);
        };
    }

    private void Choose(object sender, RoutedEventArgs e)
    {
        SelectedStyle = (string)((Button)sender).Tag;
        DialogResult = true;
    }
}
