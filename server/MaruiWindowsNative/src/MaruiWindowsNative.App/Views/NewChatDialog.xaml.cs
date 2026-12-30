using System.Windows;
using System.Windows.Controls;

namespace MaruiWindowsNative.App.Views;

public partial class NewChatDialog : Window
{
    public string? SelectedStyle { get; private set; }

    public NewChatDialog()
    {
        InitializeComponent();
        MaxWidth = SystemParameters.WorkArea.Width - 24;
        MaxHeight = SystemParameters.WorkArea.Height - 24;
    }

    private void Choose(object sender, RoutedEventArgs e)
    {
        SelectedStyle = (string)((Button)sender).Tag;
        DialogResult = true;
    }
}
