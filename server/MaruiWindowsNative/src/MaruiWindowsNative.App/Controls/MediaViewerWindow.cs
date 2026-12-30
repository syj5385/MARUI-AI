using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

/// <summary>
/// Fullscreen / expanded image viewer with Save and Copy-to-Clipboard (replaces Android Share Sheet).
/// </summary>
public sealed class MediaViewerWindow : Window
{
    public MediaViewerWindow(
        GatewayClient gateway,
        ImageDiskCache cache,
        ThemeManager theme,
        string imageUrl,
        string originalUrl,
        string title)
    {
        Title = string.IsNullOrWhiteSpace(title) ? "사진 보기" : title;
        Width = 860;
        Height = 640;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Background = ThemeManager.ToBrush(theme.Current.BgBase);

        var root = new DockPanel { Margin = new Thickness(12) };
        var bar = new StackPanel
        {
            Orientation = Orientation.Horizontal,
            HorizontalAlignment = HorizontalAlignment.Right,
            Margin = new Thickness(0, 8, 0, 0)
        };
        var status = new TextBlock
        {
            Foreground = ThemeManager.ToBrush(theme.Current.TextMuted),
            VerticalAlignment = VerticalAlignment.Center,
            Margin = new Thickness(0, 0, 12, 0)
        };
        var copyBtn = new Button
        {
            Content = "클립보드 복사",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Margin = new Thickness(0, 0, 8, 0)
        };
        var saveBtn = new Button
        {
            Content = "저장",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle")
        };
        bar.Children.Add(status);
        bar.Children.Add(copyBtn);
        bar.Children.Add(saveBtn);
        DockPanel.SetDock(bar, Dock.Bottom);
        root.Children.Add(bar);

        var img = new Image { Stretch = Stretch.Uniform };
        root.Children.Add(new ScrollViewer
        {
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            Content = img
        });
        Content = root;

        byte[]? loadedBytes = null;

        Loaded += async (_, _) =>
        {
            status.Text = "불러오는 중…";
            try
            {
                loadedBytes = cache.Read(ImageDiskCache.BucketFull, imageUrl);
                if (loadedBytes is null)
                {
                    loadedBytes = await gateway.DownloadBytesAsync(imageUrl);
                    cache.Write(ImageDiskCache.BucketFull, imageUrl, loadedBytes, ImageDiskCache.FullLimitBytes);
                }
                img.Source = MediaHelper.DecodeWpfBitmap(loadedBytes);
                status.Text = "";
            }
            catch (Exception ex)
            {
                status.Text = "불러오기 실패: " + ex.Message;
            }
        };

        copyBtn.Click += async (_, _) =>
        {
            try
            {
                var bytes = loadedBytes ?? await gateway.DownloadBytesAsync(originalUrl);
                MediaHelper.CopyImageBytesToClipboard(bytes);
                status.Text = "클립보드에 복사했습니다.";
            }
            catch (Exception ex)
            {
                status.Text = "복사 실패: " + ex.Message;
            }
        };

        saveBtn.Click += async (_, _) =>
        {
            var dest = MediaHelper.PickSaveFile(string.IsNullOrWhiteSpace(title) ? "photo.jpg" : title);
            if (string.IsNullOrEmpty(dest)) return;
            try
            {
                await gateway.DownloadToFileAsync(originalUrl, dest);
                status.Text = "저장했습니다.";
            }
            catch (Exception ex)
            {
                status.Text = "저장 실패: " + ex.Message;
            }
        };
    }
}

/// <summary>
/// Inline video/audio playback card (streams authenticated preview to temp file for WPF MediaElement).
/// </summary>
public sealed class VideoPlayerControl : StackPanel, IDisposable
{
    private readonly GatewayClient _gateway;
    private readonly ThemeManager _theme;
    private readonly string _path;
    private readonly bool _isAudio;
    private readonly Border _playerHost;
    private readonly Button _toggleBtn;
    private readonly TextBlock _statusText;
    private MediaElement? _media;
    private string? _tempFile;
    private readonly CancellationTokenSource _playback = new();

    public VideoPlayerControl(GatewayClient gateway, ThemeManager theme, JsonObject file)
    {
        _gateway = gateway;
        _theme = theme;
        _path = Str(file, "url");
        _isAudio = Str(file, "preview") == "audio";
        Margin = new Thickness(0, 6, 0, 8);

        _statusText = new TextBlock
        {
            Foreground = ThemeManager.ToBrush(theme.Current.TextMuted),
            FontSize = Math.Max(11, theme.Prefs.FontSize * 0.8),
            Margin = new Thickness(0, 0, 0, 4)
        };
        _playerHost = new Border
        {
            CornerRadius = new CornerRadius(12),
            Background = Brushes.Black,
            Visibility = Visibility.Collapsed,
            Height = _isAudio ? 72 : 240,
            ClipToBounds = true
        };
        _toggleBtn = new Button
        {
            Content = _isAudio ? "오디오 재생" : "동영상 재생",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Left
        };
        _toggleBtn.Click += async (_, _) => await TogglePlayAsync();

        Children.Add(_statusText);
        Children.Add(_playerHost);
        Children.Add(_toggleBtn);
    }

    private async Task TogglePlayAsync()
    {
        if (_media is not null)
        {
            StopPlayback();
            return;
        }
        _statusText.Text = "불러오는 중…";
        try
        {
            _tempFile = Path.Combine(Path.GetTempPath(), $"marui_media_{Guid.NewGuid():N}{(_isAudio ? ".mp3" : ".mp4")}");
            _toggleBtn.IsEnabled = false;
            var token = _playback.Token;
            await _gateway.DownloadToFileAsync(_path + "?preview=true", _tempFile, token);
            token.ThrowIfCancellationRequested();
            _media = new MediaElement
            {
                Source = new Uri(_tempFile),
                LoadedBehavior = MediaState.Manual,
                UnloadedBehavior = MediaState.Stop,
                Stretch = Stretch.Uniform
            };
            _media.MediaEnded += (_, _) => StopPlayback();
            _media.MediaFailed += (_, _) =>
            {
                StopPlayback();
                _statusText.Text = "재생할 수 없습니다. 첨부 파일에서 원본을 내려받으세요.";
            };
            _playerHost.Child = _media;
            _playerHost.Visibility = Visibility.Visible;
            _toggleBtn.Content = "재생 닫기";
            _statusText.Text = "";
            _media.Play();
        }
        catch (Exception ex)
        {
            TryDeleteTemp();
            _statusText.Text = "재생 실패: " + ex.Message;
        }
        finally { _toggleBtn.IsEnabled = true; }
    }

    private void StopPlayback()
    {
        try { _media?.Stop(); } catch { }
        _media = null;
        _playerHost.Child = null;
        _playerHost.Visibility = Visibility.Collapsed;
        _toggleBtn.Content = _isAudio ? "오디오 다시 재생" : "동영상 다시 재생";
        TryDeleteTemp();
    }

    private void TryDeleteTemp()
    {
        if (!string.IsNullOrEmpty(_tempFile) && File.Exists(_tempFile))
        {
            try { File.Delete(_tempFile); } catch { }
        }
        _tempFile = null;
    }

    public void Dispose()
    {
        if (_playback.IsCancellationRequested) return;
        _playback.Cancel();
        _playback.Dispose();
        if (_toggleBtn.IsEnabled) StopPlayback();
    }
}

/// <summary>
/// Live JPEG frame viewer for camera / Runner real-time frame previews.
/// </summary>
public sealed class LiveFrameControl : StackPanel, IDisposable
{
    private readonly GatewayClient _gateway;
    private readonly string _path;
    private readonly Image _image;
    private readonly TextBlock _status;
    private readonly DispatcherTimer _timer;
    private bool _busy;

    public LiveFrameControl(GatewayClient gateway, ThemeManager theme, string artifactPath, string title = "실시간 화면")
    {
        _gateway = gateway;
        _path = artifactPath;
        Margin = new Thickness(0, 6, 0, 8);

        _status = new TextBlock
        {
            Text = $"{title} · 연결 중…",
            Foreground = ThemeManager.ToBrush(theme.Current.TextMuted),
            FontSize = Math.Max(11, theme.Prefs.FontSize * 0.8),
            Margin = new Thickness(0, 0, 0, 4)
        };
        _image = new Image { MaxHeight = 300, Stretch = Stretch.Uniform };
        var frame = new Border
        {
            CornerRadius = new CornerRadius(14),
            BorderBrush = ThemeManager.ToBrush(theme.Current.Border),
            BorderThickness = new Thickness(1),
            Background = Brushes.Black,
            Child = _image
        };
        Children.Add(_status);
        Children.Add(frame);

        _timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(900) };
        _timer.Tick += async (_, _) => await RefreshFrameAsync();
        Loaded += (_, _) => _timer.Start();
        Unloaded += (_, _) => _timer.Stop();
    }

    private async Task RefreshFrameAsync()
    {
        if (_busy) return;
        _busy = true;
        try
        {
            var bytes = await _gateway.FetchLiveFrameAsync(_path);
            if (bytes.Length > 0)
            {
                _image.Source = MediaHelper.DecodeWpfBitmap(bytes);
                _status.Text = "실시간 수신 중";
            }
        }
        catch
        {
            _status.Text = "실시간 연결 대기 중…";
        }
        finally
        {
            _busy = false;
        }
    }

    public void Dispose() => _timer.Stop();
}
