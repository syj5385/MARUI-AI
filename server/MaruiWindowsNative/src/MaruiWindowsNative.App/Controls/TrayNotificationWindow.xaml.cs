using System.Windows;
using System.Windows.Automation;
using System.Windows.Input;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Controls;

public partial class TrayNotificationWindow : Window
{
    public const double CardWidth = 376, CardHeight = 144;
    private readonly DispatcherTimer _expiry = new() { Interval = TimeSpan.FromSeconds(7) };

    public NotificationItem Item { get; }
    public event Action<NotificationItem>? OpenRequested;

    public TrayNotificationWindow(NotificationItem item)
    {
        InitializeComponent();
        Width = CardWidth;
        Height = CardHeight;
        Item = item;
        Category.Text = item.Id.StartsWith("test-", StringComparison.Ordinal) ? "테스트" : item.IsResultTarget ? "실행 결과" : "대화";
        Preview.Text = string.IsNullOrWhiteSpace(item.Body) ? "새 알림이 도착했습니다." : item.Body;
        AutomationProperties.SetName(OpenButton, $"{Category.Text} 열기 · {Preview.Text}");
        _expiry.Tick += (_, _) => Close();
        MouseEnter += (_, _) => _expiry.Stop();
        MouseLeave += (_, _) => { if (IsVisible) _expiry.Start(); };
        PreviewKeyDown += (_, e) => { if (e.Key == Key.Escape) Close(); };
        Closed += (_, _) => _expiry.Stop();
        Loaded += (_, _) =>
        {
            if (SystemParameters.ClientAreaAnimation)
            {
                var duration = TimeSpan.FromMilliseconds(180);
                Slide.BeginAnimation(System.Windows.Media.TranslateTransform.YProperty, new DoubleAnimation(10, 0, duration)
                    { EasingFunction = new QuadraticEase { EasingMode = EasingMode.EaseOut } });
                Card.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, duration));
            }
            if (IsVisible && !IsMouseOver) _expiry.Start();
        };
    }

    private void Open_Click(object sender, RoutedEventArgs e)
    {
        Close();
        OpenRequested?.Invoke(Item);
    }

    private void Dismiss_Click(object sender, RoutedEventArgs e) => Close();
}
