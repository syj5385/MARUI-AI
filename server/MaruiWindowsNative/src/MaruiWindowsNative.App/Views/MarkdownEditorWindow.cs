using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Platform;

namespace MaruiWindowsNative.App.Views;

/// <summary>
/// Full-screen / large Markdown & long-text editor (per AGENTS.md: 긴 텍스트 편집).
/// </summary>
public sealed class MarkdownEditorWindow : Window
{
    public string? SavedContent { get; private set; }

    public MarkdownEditorWindow(ThemeManager theme, string title, string initialContent, Func<string, Task> onSave, bool protectCapture = false)
    {
        Title = title;
        WindowState = WindowState.Maximized;
        Width = 860;
        Height = 680;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Background = ThemeManager.ToBrush(theme.Current.BgBase);

        var dock = new DockPanel { Margin = new Thickness(16) };

        var header = new TextBlock
        {
            Text = title,
            FontSize = 16,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(theme.Current.TextMain),
            Margin = new Thickness(0, 0, 0, 10)
        };
        DockPanel.SetDock(header, Dock.Top);
        dock.Children.Add(header);

        var footer = new DockPanel { Margin = new Thickness(0, 12, 0, 0) };
        var status = new TextBlock
        {
            Foreground = ThemeManager.ToBrush(theme.Current.TextMuted),
            VerticalAlignment = VerticalAlignment.Center
        };
        var btns = new StackPanel { Orientation = Orientation.Horizontal };
        var cancelBtn = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Margin = new Thickness(0, 0, 8, 0) };
        var saveBtn = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        DockPanel.SetDock(btns, Dock.Right);
        btns.Children.Add(cancelBtn);
        btns.Children.Add(saveBtn);
        footer.Children.Add(btns);
        footer.Children.Add(status);
        DockPanel.SetDock(footer, Dock.Bottom);
        dock.Children.Add(footer);

        var editor = new TextBox
        {
            Text = initialContent,
            AcceptsReturn = true,
            AcceptsTab = true,
            TextWrapping = TextWrapping.Wrap,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            FontFamily = new System.Windows.Media.FontFamily("Consolas, Cascadia Mono, Malgun Gothic"),
            FontSize = Math.Max(13, theme.Prefs.FontSize * 0.95),
            Padding = new Thickness(12),
            Background = ThemeManager.ToBrush(theme.Current.BgSurface),
            Foreground = ThemeManager.ToBrush(theme.Current.TextMain),
            BorderBrush = ThemeManager.ToBrush(theme.Current.Border),
            BorderThickness = new Thickness(1)
        };
        dock.Children.Add(editor);
        Content = dock;

        cancelBtn.Click += (_, _) => Close();
        saveBtn.Click += async (_, _) =>
        {
            saveBtn.IsEnabled = false;
            status.Text = "저장 중…";
            try
            {
                await onSave(editor.Text);
                SavedContent = editor.Text;
                DialogResult = true;
                Close();
            }
            catch (Exception ex)
            {
                status.Text = "저장 실패: " + ex.Message;
                saveBtn.IsEnabled = true;
            }
        };

        if (protectCapture)
        {
            SourceInitialized += (_, _) => CaptureGuard.Protect(this);
            Closed += (_, _) => CaptureGuard.Release(this);
        }
    }
}
