using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace MaruiWindowsNative.App.Controls;

public partial class TrayPopupWindow : Window
{
    public event Action? OpenRequested;
    public event Action? TogglePinRequested;
    public event Action? ToggleNotifyRequested;
    public event Action? ToggleAutoStartRequested;
    public event Action? ExitRequested;

    public TrayPopupWindow(bool online, bool alwaysOnTop, bool notifyEnabled, bool autoStartEnabled)
    {
        InitializeComponent();
        StatusBadge.Text = online ? "온라인" : "오프라인";
        UpdateToggleText(PinStateText, alwaysOnTop);
        UpdateToggleText(NotifyStateText, notifyEnabled);
        UpdateToggleText(AutoStartStateText, autoStartEnabled);

        Loaded += (_,_)=>OpenBtn.Focus();
        Deactivated += (_, _) => SafeClose();
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape) { e.Handled=true; SafeClose(); return; }
            if (e.Key is not (Key.Down or Key.Up or Key.Home or Key.End)) return;
            var buttons=new[]{OpenBtn,PinBtn,NotifyBtn,AutoStartBtn,ExitBtn};
            int i=Array.FindIndex(buttons,b=>b.IsKeyboardFocusWithin);
            int next=e.Key switch
            {
                Key.Home=>0, Key.End=>buttons.Length-1,
                Key.Up=>(i+buttons.Length-1)%buttons.Length,
                _=>(i+1)%buttons.Length
            };
            buttons[next].Focus();
            e.Handled=true;
        };
    }

    private void UpdateToggleText(System.Windows.Controls.TextBlock block, bool on)
    {
        block.Text = on ? "ON" : "OFF";
        block.Foreground = (Brush)FindResource(on ? "PrimaryBrush" : "TextMutedBrush");
    }

    private void SafeClose()
    {
        try
        {
            if (IsLoaded) Close();
        }
        catch
        {
            // Ignore double-close
        }
    }

    private void OpenBtn_Click(object sender, RoutedEventArgs e)
    {
        SafeClose();
        OpenRequested?.Invoke();
    }

    private void PinBtn_Click(object sender, RoutedEventArgs e)
    {
        SafeClose();
        TogglePinRequested?.Invoke();
    }

    private void NotifyBtn_Click(object sender, RoutedEventArgs e)
    {
        SafeClose();
        ToggleNotifyRequested?.Invoke();
    }

    private void AutoStartBtn_Click(object sender, RoutedEventArgs e)
    {
        SafeClose();
        ToggleAutoStartRequested?.Invoke();
    }

    private void ExitBtn_Click(object sender, RoutedEventArgs e)
    {
        SafeClose();
        ExitRequested?.Invoke();
    }
}
