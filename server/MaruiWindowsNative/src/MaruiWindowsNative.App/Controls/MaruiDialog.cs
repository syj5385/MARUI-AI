using System.Windows;
using MaruiWindowsNative.App.Platform;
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
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = MonitorArea.ForOwner(owner).Height * .52 };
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

    internal static async Task<System.Text.Json.Nodes.JsonObject> InvokeAsync(Window owner,
        Core.Services.GatewayClient gateway, string path, System.Text.Json.Nodes.JsonObject body)
    {
        try { return await gateway.PostAsync(path, body); }
        catch (Core.Services.GatewayFailureException error) when (error.ErrorCode == "tool_first_use")
        {
            var info = Core.Json.JsonHelpers.ParseObject(error.Detail);
            var nonce = Core.Json.JsonHelpers.Str(info, "nonce");
            if (nonce.Length == 0 || !owner.IsVisible) throw new InvalidOperationException("승인 정보를 확인할 수 없습니다.");
            var label = Core.Json.JsonHelpers.Str(info, "name");
            var account = Core.Json.JsonHelpers.Str(info, "account");
            var permissions = string.Join(", ", Core.Json.JsonHelpers.Strings(info, "operations"));
            var text = new TextBlock { Text = $"{label} · {account}\n사용 권한 · {permissions}\n외부·LAN 통신이 가능합니다. 자동 승인은 이후 실행에도 적용됩니다.",
                TextWrapping = TextWrapping.Wrap };
            var dialog = Create(owner, "도구 최초 실행 확인", text, out var actions);
            string? mode = null;
            actions.Children.Add(Button("거절", dialog.Close));
            actions.Children.Add(Button("이번만 허용", () => { mode = "once"; dialog.Close(); }));
            actions.Children.Add(Button("자동 승인", () => { mode = "auto"; dialog.Close(); }));
            dialog.ShowDialog();
            if (mode is null || !owner.IsVisible) throw new OperationCanceledException("실행을 취소했습니다.");
            return await gateway.ConsentAsync(path, body, nonce, mode);
        }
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
        var work = MonitorArea.ForOwner(owner);
        var dialog = new Window
        {
            Title = title, Owner = owner is { IsVisible: true } ? owner : null,
            WindowStartupLocation = owner is null ? WindowStartupLocation.CenterScreen : WindowStartupLocation.CenterOwner,
            WindowStyle = WindowStyle.None, ResizeMode = ResizeMode.NoResize, ShowInTaskbar = false,
            AllowsTransparency = true, Background = Brushes.Transparent, SizeToContent = SizeToContent.Height,
            Width = Math.Min(width, work.Width - 24), MaxHeight = work.Height - 28
        };
        dialog.Resources.MergedDictionaries.Add(new ResourceDictionary {
            Source = new Uri("pack://application:,,,/MaruiWindowsNative;component/Views/SettingsResources.xaml")
        });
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
