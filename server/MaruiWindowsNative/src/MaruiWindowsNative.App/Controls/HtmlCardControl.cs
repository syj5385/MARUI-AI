using System.Net;
using System.Text;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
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
    private static readonly string FieldSupport = "<script>" + EmbeddedAssets.ReadText("card-input.js") + "</script>";
    private const string PreviewOrigin = "https://preview.marui.invalid";
    private readonly GatewayClient _gateway;
    private readonly ThemeManager _theme;
    private readonly string _artifactPath;
    private readonly JsonObject _artifactFile;
    private readonly DownloadList _downloads;
    private readonly bool _interactive;
    private long _revision;
    private readonly AnswerView? _report;
    private string _reportText = "";
    private string _verifiedPr = "";
    private readonly Dictionary<string, string> _attempts = new();
    private readonly CardGlowBorder _frameBorder;
    private readonly Grid _webHost;
    private readonly TextBlock _statusText;
    private readonly Button _retryBtn;
    private readonly Button _expandBtn;
    private WebView2CompositionControl? _webView;
    private Window? _expanded;
    private string? _cachedHtml;
    private readonly DockPanel _content = new();
    private readonly FrameworkElement _cover;
    private readonly bool _hasHtml;
    private bool _inlineOpen;
    private bool _loaded;
    private double _inlineHeight = 260;
    private bool _disposed;
    internal bool Editing { get; private set; }
    internal event Action<HtmlCardControl>? EditingFinished;

    private void SetEditing(bool editing)
    {
        if (Editing == editing || _disposed) return;
        Editing = editing;
        if (!editing) EditingFinished?.Invoke(this);
    }

    public event Action<string>? NoticeRequested;

    public HtmlCardControl(
        GatewayClient gateway,
        ThemeManager theme,
        JsonObject artifactFile,
        IReadOnlyList<JsonObject>? attachments = null, bool folded = false, Func<Task>? refresh = null,
        string created = "")
    {
        _gateway = gateway;
        _theme = theme;
        _artifactFile = artifactFile;
        _artifactPath = Str(artifactFile, "url");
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
            Text = "",
            Visibility = folded ? Visibility.Collapsed : Visibility.Visible,
            Foreground = ThemeManager.ToBrush(_theme.Current.TextMuted),
            FontSize = Math.Max(11, _theme.Prefs.FontSize * 0.78),
            VerticalAlignment = VerticalAlignment.Center
        };
        topRow.Children.Add(_statusText);
        Children.Add(topRow);

        _webHost = new Grid { MinHeight = 104 };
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
            MinHeight = 124
        };
        _hasHtml = Str(artifactFile, "preview") != "interactive" || Bool(artifactFile, "preview_has_html");
        if (folded && Str(artifactFile, "preview") == "interactive" && !Bool(artifactFile, "inline"))
        {
            var actions = new ScrollViewer { Content = new ArtifactActions(gateway, theme, _artifactPath, refresh),
                VerticalScrollBarVisibility = ScrollBarVisibility.Auto, MaxHeight = 440 };
            DockPanel.SetDock(actions, Dock.Bottom);
            _content.Children.Add(actions);
        }
        if (_hasHtml) _content.Children.Add(_webHost);
        _cover = MakeCover(created);
        _inlineOpen = !folded || Bool(artifactFile, "external_card");
        _frameBorder.Child = _inlineOpen ? _content : _cover;
        _frameBorder.SetGlowing(false, !_inlineOpen);
        Children.Add(_frameBorder);
        if (Bool(artifactFile, "external_card"))
        {
            _report = new AnswerView(_theme) { Visibility = Visibility.Collapsed };
            Children.Add(_report);
        }

        _downloads = new DownloadList((name,url)=>DownloadAttachmentAsync(url,name));
        _downloads.Update(attachments ?? Array.Empty<JsonObject>());
        Children.Add(_downloads);

        _theme.ThemeChanged += OnThemeChanged;
        Loaded += (_, _) =>
        {
            if (_inlineOpen) Start();
        };
    }

    private FrameworkElement MakeCover(string created)
    {
        var label = System.Text.RegularExpressions.Regex.Replace(Str(_artifactFile, "name"),
            @"(?i)(\.marui\.json|\.html?)$", "");
        if (string.IsNullOrWhiteSpace(label)) label = "시각화 카드";
        var cover = new StackPanel { Margin = new Thickness(8, 8, 4, 0) };
        var row = new DockPanel();
        var poster = new System.Windows.Shapes.Path
        {
            Data = Geometry.Parse("M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3ZM7 16L11 11L14 14L16 12L18 16ZM15 7H17V9H15Z"),
            Width = 22, Height = 22, Stroke = Brushes.Black, StrokeThickness = 1.85,
            StrokeLineJoin = PenLineJoin.Round, VerticalAlignment = VerticalAlignment.Center,
            Margin = new Thickness(0, 0, 12, 0)
        };
        row.Children.Add(poster);
        row.Children.Add(new TextBlock { Text = label, TextWrapping = TextWrapping.Wrap,
            Foreground = Brushes.Black, VerticalAlignment = VerticalAlignment.Center });
        cover.Children.Add(row);
        if (DateTimeOffset.TryParse(created, out var date))
        {
            cover.Children.Add(new TextBlock
            {
                Text = date.ToOffset(TimeSpan.FromHours(9)).ToString("M월 d일 tt h:mm",
                    System.Globalization.CultureInfo.GetCultureInfo("ko-KR")),
                Margin = new Thickness(34, 6, 0, 0), TextWrapping = TextWrapping.Wrap,
                Foreground = new SolidColorBrush(Color.FromRgb(96, 96, 96)),
                FontSize = _theme.Prefs.CardFontSize * .84
            });
        }
        cover.SetValue(TextBlock.FontSizeProperty, (double)_theme.Prefs.CardFontSize);
        var open = new Button { Content = "열기", MinHeight = 48, MinWidth = 56, Padding = new Thickness(8,0,8,0),
            Foreground = new SolidColorBrush(Color.FromRgb(7, 94, 170)), HorizontalAlignment = HorizontalAlignment.Right,
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        System.Windows.Automation.AutomationProperties.SetName(open, label + " 열기");
        open.Click += (_, _) =>
        {
            _inlineOpen = true;
            _statusText.Visibility = Visibility.Visible;
            _frameBorder.SetGlowing(false);
            if (_expanded == null) _frameBorder.Child = _content;
            Start();
        };
        cover.Children.Add(open);
        return cover;
    }

    private void Start()
    {
        if (_hasHtml && !_loaded) _ = LoadAsync();
    }

    internal void UpdateFiles(IEnumerable<JsonObject> files) => _downloads.Update(files);

    private void OnThemeChanged()
    {
        if (_disposed) return;
        Dispatcher.InvokeAsync(() =>
        {
            if (_disposed) return;
            _statusText.Foreground = ThemeManager.ToBrush(_theme.Current.TextMuted);
            if (_reportText.Length > 0) _report?.Render(_reportText);
            if (!_inlineOpen) _frameBorder.SetGlowing(false, true);
            else _frameBorder.BorderBrush = ThemeManager.ToBrush(_theme.Current.Border);
            if (_webView?.CoreWebView2 is not null)
            {
                var msg = _theme.Current.ToCardThemeMessage(_theme.Prefs.FontFamily, _theme.Prefs.CardFontSize, _expanded is null);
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
        if (_inlineOpen) _frameBorder.SetGlowing(true);

        try
        {
            _cachedHtml ??= await _gateway.FetchHtmlPreviewAsync(_artifactPath);
            if (_disposed) return;

            var webView = new WebView2CompositionControl
            {
                DefaultBackgroundColor = System.Drawing.Color.Transparent,
                Focusable = true,
                Height = _expanded is null ? _inlineHeight : double.NaN
            };
            webView.IsVisibleChanged += (_, _) => { if (!webView.IsVisible) SetEditing(false); };
            KeepBrowserClick(webView);
            _webView = webView;
            _webHost.Children.Insert(0, webView);

            var userData = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "MaruiWindowsNative", "webview2");
            var env = await CoreWebView2Environment.CreateAsync(null, userData);
            if (_disposed) return;
            await webView.EnsureCoreWebView2Async(env);
            if (_disposed) return;

            ConfigureSandbox(webView.CoreWebView2, webView);
            string document = BuildHostHtml(_cachedHtml, _interactive);
            webView.NavigateToString(document);
        }
        catch (Exception ex)
        {
            _frameBorder.SetGlowing(false, !_inlineOpen);
            if (_disposed) return;
            if (_webView != null)
            {
                _webHost.Children.Remove(_webView);
                _webView.Dispose();
                _webView = null;
            }
            _statusText.Text = $"카드를 표시할 수 없습니다. ({ex.Message})";
            _retryBtn.Visibility = Visibility.Visible;
        }
    }

    internal static void KeepBrowserClick(UIElement browser)
    {
        // WebView2CompositionControl.OnMouseDown focuses its native controller and
        // forwards the click, but leaves the routed event unhandled. An ancestor
        // ScrollViewer then calls Focus() on itself (WebView2Feedback #5098).
        // Handle only the bubble, after WebView2 has seen the real mouse input.
        browser.MouseDown += (_, e) =>
        {
            if (e.ChangedButton == MouseButton.Left) e.Handled = true;
        };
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
                _frameBorder.SetGlowing(false, !_inlineOpen);
                _statusText.Text = "";
                // Apply 50% inline fit mode inside chat timeline while preserving interactive inputs
                FitCard();
            }
            else if (method == "editing")
            {
                SetEditing(Bool(msg,"active") && control.IsVisible);
            }
            else if (method == "height")
            {
                if (_expanded is null) control.Height = _inlineHeight = Math.Clamp(Int(msg, "height", 220), 120, 680);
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
                var reportText = Str(Child(state, "state"), "report");
                if (_report != null && _reportText != reportText)
                {
                    _reportText = reportText;
                    _report.Visibility = reportText.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
                    _report.Render(reportText);
                }
                _verifiedPr = Str(Child(Child(state, "state"), "result"), "url");
                result = Obj("value", Child(state, "state"));
            }
            else if (_disposed || !IsVisible || _webView?.IsVisible != true || msg["payload"] is not JsonObject)
                result = Obj("error", "cancelled");
            else if (method == "save" && Bool(_artifactFile, "external_card") && Str(payload, "action") == "open_pr")
            {
                if (!_artifactPath.EndsWith("/artifacts/1000000000", StringComparison.Ordinal)
                    || _verifiedPr != Str(payload, "url")
                    || !System.Text.RegularExpressions.Regex.IsMatch(_verifiedPr, @"^https://github[.]com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+/pull/[0-9]+\z"))
                    throw new InvalidOperationException("invalid_result_url");
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(_verifiedPr) { UseShellExecute = true });
                result = Obj("value", true);
            }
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
                var owner = _expanded ?? Window.GetWindow(this);
                if (_disposed || !IsVisible ||
                    MaruiDialog.Show(owner, summary, "시각화 카드 실행 확인", MessageBoxButton.YesNo) != MessageBoxResult.Yes ||
                    _disposed || !IsVisible || _webView?.IsVisible != true || owner != (_expanded ?? Window.GetWindow(this)))
                    result = Obj("error", "cancelled");
                else
                {
                    var key = id + "\n" + inputs.ToJsonString();
                    if (!_attempts.TryGetValue(key, out var requestId)) _attempts[key] = requestId = Guid.NewGuid().ToString("D");
                    var response = await MaruiDialog.InvokeAsync(owner, _gateway, _artifactPath + "/actions/" + id, Obj("inputs", inputs, "request_id", requestId));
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
            .Replace("__DOCUMENT__", WebUtility.HtmlEncode(rawHtml + FieldSupport), StringComparison.Ordinal);
    }

    private void FitCard()
    {
        bool compact = _expanded is null;
        _webView?.CoreWebView2?.PostWebMessageAsJson(Obj("type", "marui-fit", "scale", compact ? .5 : 1,
            "inline", compact).ToJsonString());
    }

    private void OpenExpandedWindow()
    {
        if (_expanded is not null) { _expanded.Activate(); return; }
        if (_disposed) return;
        var area = MonitorArea.ForOwner(Window.GetWindow(this));
        var win = new Window
        {
            Title = Str(_artifactFile, "name", "시각화 카드"),
            Width = Math.Min(960, area.Width),
            Height = Math.Min(720, area.Height),
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Window.GetWindow(this)
        };
        win.SetResourceReference(BackgroundProperty, "BgBaseBrush");
        // Move the existing document. Opening a second document would repeat its initialization.
        _expandBtn.IsEnabled = false;
        SetEditing(false);
        _expanded = win;
        if (_inlineOpen) _frameBorder.Child = null;
        if (_webView != null) _webView.Height = double.NaN;
        win.Content = _content;
        void Restore()
        {
            if (_expanded != win) return;
            SetEditing(false);
            win.Content = null;
            _expanded = null;
            if (_disposed) return;
            _expandBtn.IsEnabled = true;
            if (_webView != null) _webView.Height = _inlineHeight;
            _frameBorder.Child = _inlineOpen ? _content : _cover;
            FitCard();
        }
        win.Closed += (_, _) => Restore();
        try
        {
            FitCard();
            // The existing native controller was created under the chat HWND.
            // Keep that window enabled while the same browser is in the owned window.
            win.Show();
            Start();
        }
        catch
        {
            Restore();
            throw;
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
        EditingFinished = null;
        _expanded?.Close();
        _theme.ThemeChanged -= OnThemeChanged;
        _webView?.Dispose();
    }
}
