using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace MaruiWindowsNative.App.Controls;

internal static class MaruiDialog
{
    public static MessageBoxResult Show(string message, string caption = "마루이", MessageBoxButton buttons = MessageBoxButton.OK,
        MessageBoxImage image = MessageBoxImage.None, MessageBoxResult defaultResult = MessageBoxResult.None) =>
        Show(Application.Current.Windows.OfType<Window>().FirstOrDefault(w => w.IsActive), message, caption, buttons, image, defaultResult);

    public static MessageBoxResult Show(Window? owner, string message, string caption, MessageBoxButton buttons = MessageBoxButton.OK,
        MessageBoxImage image = MessageBoxImage.None, MessageBoxResult defaultResult = MessageBoxResult.None)
    {
        var body = new TextBox { Text = message, IsReadOnly = true, BorderThickness = new Thickness(0),
            TextWrapping = TextWrapping.Wrap, Background = Brushes.Transparent, IsReadOnlyCaretVisible = false,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = SystemParameters.WorkArea.Height * .52 };
        body.SetResourceReference(Control.ForegroundProperty, "TextMainBrush");
        var dialog = Create(owner, caption, body, out var actions);
        bool choice = buttons == MessageBoxButton.YesNo;
        var result = choice ? MessageBoxResult.No : MessageBoxResult.OK;
        if (choice)
        {
            var cancel = Button("취소", dialog.Close);
            cancel.IsCancel = true;
            actions.Children.Add(cancel);
        }
        var ok = Button("확인", () => { result = choice ? MessageBoxResult.Yes : MessageBoxResult.OK; dialog.Close(); });
        ok.IsDefault = !choice || defaultResult == MessageBoxResult.Yes;
        if (image == MessageBoxImage.Warning) ok.SetResourceReference(Control.ForegroundProperty, "DangerBrush");
        actions.Children.Add(ok);
        dialog.ShowDialog();
        return result;
    }

    internal static Button Button(string label, Action click)
    {
        var button = new Button { Content = label, Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Margin = new Thickness(6, 2, 0, 2), MinHeight = 36 };
        button.Click += (_, _) => click();
        return button;
    }

    internal static Window Create(Window? owner, string title, FrameworkElement body, out WrapPanel actions, double width = 430)
    {
        var work = SystemParameters.WorkArea;
        var dialog = new Window
        {
            Title = title, Owner = owner is { IsVisible: true } ? owner : null,
            WindowStartupLocation = owner is null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner,
            WindowStyle = WindowStyle.None, ResizeMode = ResizeMode.NoResize, ShowInTaskbar = false,
            AllowsTransparency = true, Background = Brushes.Transparent, SizeToContent = SizeToContent.Height,
            Width = Math.Min(width, work.Width - 24), MaxHeight = work.Height - 28
        };
        dialog.SetResourceReference(Control.FontFamilyProperty, "AppFontFamily");
        dialog.SetResourceReference(Control.FontSizeProperty, "AppFontSize");
        dialog.SetResourceReference(Control.ForegroundProperty, "TextMainBrush");
        dialog.PreviewKeyDown += (_, e) => { if (e.Key == Key.Escape) { e.Handled = true; dialog.Close(); } };
        var frame = new Border { CornerRadius = new CornerRadius(18), Padding = new Thickness(20, 18, 20, 12),
            BorderThickness = new Thickness(1) };
        frame.SetResourceReference(Border.BackgroundProperty, "BgSurfaceBrush");
        frame.SetResourceReference(Border.BorderBrushProperty, "BorderBrush");
        var dock = new DockPanel();
        var header = new TextBlock { Text = title, TextWrapping = TextWrapping.Wrap, FontWeight = FontWeights.SemiBold,
            Margin = new Thickness(0, 0, 0, 14) };
        header.SetResourceReference(TextBlock.FontSizeProperty, "AppHeadingFontSize");
        header.MouseLeftButtonDown += (_, e) => { if (e.LeftButton == MouseButtonState.Pressed) dialog.DragMove(); };
        DockPanel.SetDock(header, Dock.Top);
        dock.Children.Add(header);
        actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 12, 0, 0) };
        DockPanel.SetDock(actions, Dock.Bottom);
        dock.Children.Add(actions);
        dock.Children.Add(new ScrollViewer { Content = body, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, MaxHeight = work.Height * .68 });
        frame.Child = dock;
        dialog.Content = frame;
        return dialog;
    }
}
