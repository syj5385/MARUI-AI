using System.Text;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using MaruiWindowsNative.App.Platform;
using Windows.Data.Pdf;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

public partial class ChatPaneControl
{
    private void OpenRequestFile(JsonObject file, string name, string url)
    {
        var gateway = _app.Gateway;
        var theme = _app.Theme;
        string kind = Str(file, "kind");
        Window viewer = kind == "image"
            ? new MediaViewerWindow(gateway, _app.ImageCache, theme, url, url, name)
            : new Window { Title = name, Background = ThemeManager.ToBrush(theme.Current.BgBase),
                Foreground = ThemeManager.ToBrush(theme.Current.TextMain), FontSize = _app.Prefs.FontSize };
        viewer.Owner = Window.GetWindow(this);
        viewer.WindowState = WindowState.Maximized;
        viewer.PreviewKeyDown += (_, e) => { if (e.Key == Key.Escape) viewer.Close(); };
        if (kind == "audio")
        {
            var player = new VideoPlayerControl(gateway, theme, new JsonObject { ["url"] = url, ["preview"] = "audio" });
            viewer.Content = player;
            viewer.Closed += (_, _) => player.Dispose();
        }
        else if (kind != "image")
        {
            var status = new TextBlock { Margin = new Thickness(18), TextWrapping = TextWrapping.Wrap,
                Text = "불러오는 중…" };
            viewer.Content = new ScrollViewer { Content = status };
            var cancel = new CancellationTokenSource();
            viewer.Closed += (_, _) => { cancel.Cancel(); cancel.Dispose(); };
            viewer.Loaded += async (_, _) =>
            {
                try
                {
                    if (kind == "file") { status.Text = "이 파일은 미리볼 수 없습니다."; return; }
                    var data = await gateway.DownloadBytesAsync(url + "?preview=true", 50 << 20, cancel.Token);
                    if (!viewer.IsVisible) return;
                    if (kind == "video")
                        viewer.Content = new Image { Source = MediaHelper.DecodeWpfBitmap(data), ToolTip = "동영상 첫 프레임" };
                    else if (kind == "document" && name.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
                        await ShowPdfAsync(viewer, data);
                    else status.Text = new UTF8Encoding(false, true).GetString(data);
                }
                catch (Exception) { status.Text = "이 파일은 미리볼 수 없습니다."; }
            };
        }
        viewer.Show();
    }

    private static async Task ShowPdfAsync(Window viewer, byte[] data)
    {
        var stream = new MemoryStream(data).AsRandomAccessStream();
        viewer.Closed += (_, _) => stream.Dispose();
        var pdf = await PdfDocument.LoadFromStreamAsync(stream);
        if (!viewer.IsVisible) return;
        var panel = new DockPanel();
        var controls = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
        var image = new Image { Stretch = Stretch.Uniform };
        var number = new TextBlock { Margin = new Thickness(12) };
        uint index = 0;
        var previous = new Button { Content = "이전" };
        var next = new Button { Content = "다음" };
        previous.Click += async (_, _) => await Render(--index);
        next.Click += async (_, _) => await Render(++index);
        controls.Children.Add(previous);
        controls.Children.Add(number);
        controls.Children.Add(next);
        DockPanel.SetDock(controls, Dock.Bottom);
        panel.Children.Add(controls);
        panel.Children.Add(image);
        viewer.Content = panel;
        await Render(index);

        async Task Render(uint pageNumber)
        {
            controls.IsEnabled = false;
            try
            {
                using var page = pdf.GetPage(pageNumber);
                using var buffer = new MemoryStream();
                using var target = buffer.AsRandomAccessStream();
                var scale = 2048 / Math.Max(page.Size.Width, page.Size.Height);
                await page.RenderToStreamAsync(target, new PdfPageRenderOptions {
                    DestinationWidth = (uint)Math.Max(1, page.Size.Width * scale),
                    DestinationHeight = (uint)Math.Max(1, page.Size.Height * scale) });
                image.Source = MediaHelper.DecodeWpfBitmap(buffer.ToArray());
                number.Text = $"{pageNumber + 1} / {pdf.PageCount}";
            }
            catch (Exception) { number.Text = "페이지를 표시할 수 없습니다."; }
            previous.IsEnabled = pageNumber > 0;
            next.IsEnabled = pageNumber + 1 < pdf.PageCount;
            controls.IsEnabled = true;
        }
    }
}
