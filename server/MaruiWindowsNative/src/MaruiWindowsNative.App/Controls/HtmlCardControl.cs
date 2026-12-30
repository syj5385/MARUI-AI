using System.Net;
using System.Text;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Assets;
using MaruiWindowsNative.Core.Services;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

/// <summary>
/// Isolated WebView2 visualization card matching Android HtmlPreview.java:
/// - Transparent background + themed border + CardGlow while preparing
/// - Outside top-right "펼치기" text button
/// - Sandboxed iframe with all external network requests blocked (only local fonts allowed)
/// - Collapsible "첨부 파일" drawer below the card (collapsed by default) without reloading the card
/// - Theme updates sent live via PostWebMessageAsJson without losing user input state
/// </summary>
public sealed class HtmlCardControl : StackPanel, IDisposable
{
    private const string PreviewOrigin = "https://preview.marui.invalid";
    private readonly GatewayClient _gateway;
    private readonly ThemeManager _theme;
    private readonly string _artifactPath;
    private readonly JsonObject _artifactFile;
    private readonly IReadOnlyList<JsonObject> _attachments;
    private readonly bool _interactive;
    private long _revision;
    private readonly Dictionary<string, string> _attempts = new();
    private readonly CardGlowBorder _frameBorder;
    private readonly Grid _webHost;
    private readonly TextBlock _statusText;
    private readonly Button _retryBtn;
    private readonly Button _expandBtn;
    private readonly StackPanel _attachmentListPanel;
    private readonly Button _attachmentToggleBtn;
    private WebView2CompositionControl? _webView;
    private Window? _expanded;
    private string? _cachedHtml;
    private bool _loaded;
    private bool _disposed;
    private bool _attachmentsExpanded;

    public event Action<string>? NoticeRequested;

    public HtmlCardControl(
        GatewayClient gateway,
        ThemeManager theme,
        JsonObject artifactFile,
        IReadOnlyList<JsonObject>? attachments = null)
    {
        _gateway = gateway;
        _theme = theme;
        _artifactFile = artifactFile;
        _artifactPath = Str(artifactFile, "url");
        _attachments = attachments ?? Array.Empty<JsonObject>();
        _interactive = Bool(artifactFile, "inline") || Bool(artifactFile, "interactive") || Child(artifactFile, "controls").Count > 0;

        Orientation = Orientation.Vertical;
        Margin = new Thickness(0, 6, 0, 8);

        // Top action row: "펼치기" placed outside top-right (per 2026-12-28 changelog)
        var topRow = new DockPanel { Margin = new Thickness(0, 0, 0, 3) };
        _expandBtn = new Button
        {
            Content = "펼치기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            FontSize = Math.Max(11.5, _theme.Prefs.FontSize * 0.82),
            Padding = new Thickness(6, 2, 2, 2)
        };
        _expandBtn.Click += (_, _) => OpenExpandedWindow();
        DockPanel.SetDock(_expandBtn, Dock.Right);
        topRow.Children.Add(_expandBtn);

        _statusText = new TextBlock
        {
            Text = "미리보기 준비 중…",
            Foreground = ThemeManager.ToBrush(_theme.Current.TextMuted),
            FontSize = Math.Max(11, _theme.Prefs.FontSize * 0.78),
            VerticalAlignment = VerticalAlignment.Center
        };
        topRow.Children.Add(_statusText);
        Children.Add(topRow);

        _webHost = new Grid { MinHeight = 140 };
        _retryBtn = new Button
        {
            Content = "다시 시도",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Visibility = Visibility.Collapsed,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center
        };
        _retryBtn.Click += (_, _) => _ = LoadAsync();
        _webHost.Children.Add(_retryBtn);

        _frameBorder = new CardGlowBorder(_theme)
        {
            Padding = new Thickness(8),
            Child = _webHost
        };
        _frameBorder.SetGlowing(true);
        Children.Add(_frameBorder);

        // Collapsible attachments section below card (collapsed by default per AGENTS.md)
        _attachmentToggleBtn = new Button
        {
            Content = $"첨부 파일 ({_attachments.Count})",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Left,
            FontSize = Math.Max(11.5, _theme.Prefs.FontSize * 0.82),
            Margin = new Thickness(0, 4, 0, 0),
            Visibility = _attachments.Count > 0 ? Visibility.Visible : Visibility.Collapsed
        };
        _attachmentListPanel = new StackPanel
        {
            Orientation = Orientation.Vertical,
            Visibility = Visibility.Collapsed,
            Margin = new Thickness(6, 2, 0, 4)
        };
        _attachmentToggleBtn.Click += (_, _) =>
        {
            _attachmentsExpanded = !_attachmentsExpanded;
            _attachmentListPanel.Visibility = _attachmentsExpanded ? Visibility.Visible : Visibility.Collapsed;
        };
        foreach (var att in _attachments)
        {
            var attName = Str(att, "name", "첨부");
            var attUrl = Str(att, "url");
            var btn = new Button
            {
                Content = attName, ToolTip = Str(att, "purpose", attName),
                Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
                HorizontalAlignment = HorizontalAlignment.Left,
                FontSize = Math.Max(11.5, _theme.Prefs.FontSize * 0.82),
                Padding = new Thickness(4, 2, 4, 2)
            };
            btn.Click += async (_, _) => await DownloadAttachmentAsync(attUrl, attName);
            _attachmentListPanel.Children.Add(btn);
        }
        Children.Add(_attachmentToggleBtn);
        Children.Add(_attachmentListPanel);

        _theme.ThemeChanged += OnThemeChanged;
        Loaded += (_, _) =>
        {
            if (!_loaded) _ = LoadAsync();
        };
    }

    private void OnThemeChanged()
    {
        if (_disposed) return;
        Dispatcher.InvokeAsync(() =>
        {
            if (_disposed) return;
            _statusText.Foreground = ThemeManager.ToBrush(_theme.Current.TextMuted);
            _frameBorder.BorderBrush = ThemeManager.ToBrush(_theme.Current.Border);
            if (_webView?.CoreWebView2 is not null)
            {
                var msg = _theme.Current.ToCardThemeMessage(_theme.Prefs.FontFamily, _theme.Prefs.CardFontSize);
                _webView.CoreWebView2.PostWebMessageAsJson(msg.ToJsonString());
            }
        });
    }

    public async Task LoadAsync()
    {
        if (_disposed || string.IsNullOrEmpty(_artifactPath)) return;
        _loaded = true;
        _retryBtn.Visibility = Visibility.Collapsed;
        _statusText.Text = "미리보기 준비 중…";
        _frameBorder.SetGlowing(true);

        try
        {
            _cachedHtml ??= await _gateway.FetchHtmlPreviewAsync(_artifactPath);
            if (_disposed) return;

            var webView = new WebView2CompositionControl
            {
                DefaultBackgroundColor = System.Drawing.Color.Transparent,
                Height = 260
            };
            _webView = webView;
            _webHost.Children.Clear();
            _webHost.Children.Add(webView);

            var userData = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "MaruiWindowsNative", "webview2");
            var env = await CoreWebView2Environment.CreateAsync(null, userData);
            await webView.EnsureCoreWebView2Async(env);
            if (_disposed) return;

            ConfigureSandbox(webView.CoreWebView2, webView);
            string document = BuildHostHtml(_cachedHtml, _interactive);
            webView.NavigateToString(document);
        }
        catch (Exception ex)
        {
            _frameBorder.SetGlowing(false);
            _statusText.Text = $"카드를 표시할 수 없습니다. ({ex.Message})";
            _retryBtn.Visibility = Visibility.Visible;
        }
    }

    private void ConfigureSandbox(CoreWebView2 core, WebView2CompositionControl control)
    {
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.IsBuiltInErrorPageEnabled = false;

        core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
        core.WebResourceRequested += (_, e) =>
        {
            var uri = e.Request.Uri;
            if (uri.StartsWith("data:", StringComparison.OrdinalIgnoreCase)
                || uri.Equals("about:blank", StringComparison.OrdinalIgnoreCase)
                || uri.Equals("about:srcdoc", StringComparison.OrdinalIgnoreCase))
            {
                return;
            }
            if (uri.StartsWith(PreviewOrigin + "/fonts/", StringComparison.OrdinalIgnoreCase))
            {
                var fontName = Path.GetFileName(new Uri(uri).AbsolutePath);
                var fontPath = Path.Combine(AppContext.BaseDirectory, "Assets", "Fonts", fontName);
                if (File.Exists(fontPath))
                {
                    var fs = File.OpenRead(fontPath);
                    e.Response = core.Environment.CreateWebResourceResponse(fs, 200, "OK", "Content-Type: font/ttf\r\nAccess-Control-Allow-Origin: *");
                    return;
                }
            }
            e.Response = core.Environment.CreateWebResourceResponse(Stream.Null, 403, "Blocked", "Content-Type: text/plain");
        };

        core.NavigationStarting += (_, e) =>
        {
            if (!e.Uri.StartsWith("data:", StringComparison.OrdinalIgnoreCase)
                && !e.Uri.Equals("about:blank", StringComparison.OrdinalIgnoreCase))
                e.Cancel = true;
        };

        core.WebMessageReceived += async (_, e) =>
        {
            var msg = ParseObject(e.TryGetWebMessageAsString());
            var method = Str(msg, "method");
            if (method == "ready")
            {
                _frameBorder.SetGlowing(false);
                _statusText.Text = "";
                // Apply 50% inline fit mode inside chat timeline while preserving interactive inputs
                core.PostWebMessageAsJson(Obj("type", "marui-fit", "scale", 0.5, "inline", true).ToJsonString());
            }
            else if (method == "height")
            {
                int h = Math.Clamp(Int(msg, "height", 220), 120, 680);
                if (_expanded is null) control.Height = h;
            }
            else if (method == "expand")
            {
                OpenExpandedWindow();
            }
            else if (method is "load" or "save" or "invoke")
            {
                await HandleBridgeCallAsync(core, method, msg);
            }
        };
    }

    private async Task HandleBridgeCallAsync(CoreWebView2 core, string method, JsonObject msg)
    {
        int seq = Int(msg, "sequence");
        var payload = Child(msg, "payload");
        JsonObject result;
        try
        {
            if (!_interactive) throw new InvalidOperationException("invalid_preview_action");
            if (method == "load")
            {
                var state = await _gateway.GetAsync(_artifactPath + "/state");
                _revision = Long(state, "revision");
                result = Obj("value", Child(state, "state"));
            }
            else if (_disposed || !IsVisible || msg["payload"] is not JsonObject)
                result = Obj("error", "cancelled");
            else if (method == "save")
            {
                var saved = await _gateway.PutAsync(_artifactPath + "/state", Obj("state", payload, "revision", _revision));
                _revision = Long(saved, "revision");
                result = Obj("value", true);
            }
            else
            {
                var id = Str(payload, "id");
                var controls = await _gateway.GetAsync(_artifactPath + "/controls");
                var action = Rows(controls, "actions").SingleOrDefault(a => Str(a, "id") == id);
                if (action is null || controls["secure"] is not null || action["connection"] is not null ||
                    payload["inputs"] is not JsonObject inputs || inputs.Count > 12 ||
                    !System.Text.RegularExpressions.Regex.IsMatch(id, "^[a-z][a-z0-9_]{0,47}$"))
                    throw new InvalidOperationException("invalid_preview_action");
                var fields = Rows(action, "inputs");
                if (fields.Count != inputs.Count || fields.Any(f => inputs[Str(f, "id")] is not JsonValue value ||
                    !value.TryGetValue<string>(out var text) || text.Length > 4096))
                    throw new InvalidOperationException("invalid_preview_action");
                var summary = Str(action, "label") + "\n" + string.Join("\n", fields.Select(f => Str(f, "label") + " · " + Str(inputs, Str(f, "id"))));
                if (_disposed || !IsVisible || MaruiDialog.Show(summary, "시각화 카드 실행 확인", MessageBoxButton.YesNo) != MessageBoxResult.Yes || _disposed)
                    result = Obj("error", "cancelled");
                else
                {
                    var key = id + "\n" + inputs.ToJsonString();
                    if (!_attempts.TryGetValue(key, out var requestId)) _attempts[key] = requestId = Guid.NewGuid().ToString("D");
                    var response = await MaruiDialog.InvokeAsync(Window.GetWindow(this), _gateway, _artifactPath + "/actions/" + id, Obj("inputs", inputs, "request_id", requestId));
                    _attempts.Remove(key);
                    result = Obj("value", response);
                }
            }
        }
        catch (Exception ex)
        {
            result = Obj("error", ex.Message);
        }

        if (_disposed) return;
        core.PostWebMessageAsJson(Obj("sequence", seq, "result", result).ToJsonString());
    }

    private string BuildHostHtml(string rawHtml, bool interactive)
    {
        var themeJson = _theme.Current.ToCardThemeMessage(_theme.Prefs.FontFamily, _theme.Prefs.CardFontSize).ToJsonString();
        var shell = EmbeddedAssets.PreviewHtml;
        return shell
            .Replace("__INLINE__", interactive ? "true" : "false", StringComparison.Ordinal)
            .Replace("__THEME__", WebUtility.HtmlEncode(themeJson), StringComparison.Ordinal)
            .Replace("__DOCUMENT__", WebUtility.HtmlEncode(rawHtml), StringComparison.Ordinal);
    }

    private void OpenExpandedWindow()
    {
        if (_expanded is not null) { _expanded.Activate(); return; }
        if (_webView is not { CoreWebView2: { } core } view || _disposed) return;
        var win = new Window
        {
            Title = Str(_artifactFile, "name", "시각화 카드"),
            Width = Math.Min(960, SystemParameters.WorkArea.Width),
            Height = Math.Min(720, SystemParameters.WorkArea.Height),
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Window.GetWindow(this)
        };
        win.SetResourceReference(BackgroundProperty, "BgBaseBrush");
        // Move the existing document. Opening a second document would repeat its initialization.
        double height = view.Height;
        _expanded = win;
        _webHost.Children.Remove(view);
        view.Height = double.NaN;
        win.Content = view;
        try
        {
            core.PostWebMessageAsJson(Obj("type", "marui-fit", "scale", 1, "inline", false).ToJsonString());
            win.ShowDialog();
        }
        finally
        {
            win.Content = null;
            _expanded = null;
            if (!_disposed)
            {
                view.Height = height;
                _webHost.Children.Add(view);
                core.PostWebMessageAsJson(Obj("type", "marui-fit", "scale", .5, "inline", true).ToJsonString());
            }
        }
    }

    private async Task DownloadAttachmentAsync(string url, string name)
    {
        var dest = MediaHelper.PickSaveFile(name);
        if (string.IsNullOrEmpty(dest)) return;
        try
        {
            await _gateway.DownloadToFileAsync(url, dest);
            NoticeRequested?.Invoke($"저장했습니다: {Path.GetFileName(dest)}");
        }
        catch (Exception ex)
        {
            NoticeRequested?.Invoke($"저장 실패: {ex.Message}");
        }
    }

    public void Dispose()
    {
        _disposed = true;
        _expanded?.Close();
        _theme.ThemeChanged -= OnThemeChanged;
        _webView?.Dispose();
    }
}
