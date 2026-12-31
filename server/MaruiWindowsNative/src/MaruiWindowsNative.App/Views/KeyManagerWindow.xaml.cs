using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using System.Windows.Media;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public partial class KeyManagerWindow : Window
{
    private const string KeysPath = "/v1/admin/keys";
    private static readonly Dictionary<string, string> Models = new()
    {
        ["codex"] = "Codex", ["antigravity"] = "Antigravity", ["claude"] = "Claude Code"
    };
    private readonly GatewayClient _admin;
    private readonly List<JsonObject> _keys = [];
    private JsonObject? _selected;
    private bool _signedIn, _editing, _detail, _busy, _wide;

    public KeyManagerWindow(string origin, GatewayTrust trust)
    {
        InitializeComponent();
        _admin = new GatewayClient(origin, trust: trust);
        Loaded += (_, _) => {
            Width = Math.Clamp(Owner.ActualWidth, MinWidth, 1100);
            Height = Math.Clamp(Owner.ActualHeight, MinHeight, 650);
            Login();
        };
        Panes.SizeChanged += (_, _) => {
            bool wide = Panes.ActualWidth >= 720;
            if (_wide != wide) { _wide = wide; ArrangePanes(); }
        };
        Create.Click += (_, _) => Edit(null);
        Search.TextChanged += (_, _) => RenderList();
        Closing += (_, e) => e.Cancel = _busy;
        Closed += async (_, _) => {
            await _admin.LogoutAsync();
            _admin.Dispose();
        };
    }

    private Button? _dismiss;
    private const string CopyIcon = "M9 9H21V21H9Z M5 15H3V3H15V5";
    private const string EditIcon = "M4 16L17 3L21 7L8 20L3 21Z M14 6L18 10";
    private const string CloseIcon = "M6 6L18 18M6 18L18 6";

    private void ArrangePanes()
    {
        bool list = _signedIn && (_wide || !_detail);
        bool details = !_signedIn || _wide || _detail;
        ListColumn.Width = new GridLength(list ? 38 : 0, GridUnitType.Star);
        DetailColumn.Width = new GridLength(details ? 62 : 0, GridUnitType.Star);
        Sidebar.Visibility = list ? Visibility.Visible : Visibility.Collapsed;
        PanelHost.Visibility = details ? Visibility.Visible : Visibility.Collapsed;
        Header.Visibility = _signedIn && !_wide && _detail ? Visibility.Collapsed : Visibility.Visible;
        Header.Padding = _wide ? new Thickness(30,25,30,25) : new Thickness(18);
        Sidebar.Padding = _wide ? new Thickness(24) : new Thickness(14,18,14,18);
        PanelHost.Margin = _wide ? new Thickness(36,32,36,32) : new Thickness(19,22,19,22);
        Sidebar.IsEnabled = !_editing;
        Create.Visibility = _signedIn ? Visibility.Visible : Visibility.Collapsed;
        Create.IsEnabled = !_editing;
        if (_dismiss != null) _dismiss.Visibility = _wide ? Visibility.Collapsed : Visibility.Visible;
        RenderList();
    }

    private Brush Ink(string key) => (Brush)FindResource(key + "Brush");
    private static Brush ColorOf(string hex) => (Brush)new BrushConverter().ConvertFromString(hex)!;
    private static FrameworkElement DrawIcon(string path, Brush ink, int size = 18) =>
        new Viewbox { Width = size, Height = size, Child = new Canvas {
            Width = 24, Height = 24, Children = { new System.Windows.Shapes.Path {
                Data = Geometry.Parse(path), Stroke = ink, StrokeThickness = 1.8,
                StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round,
                StrokeLineJoin = PenLineJoin.Round } } } };

    private Button ButtonFor(string label, Action click, string? path = null, bool compact = false, bool primary = false)
    {
        var b = new Button { Style = (Style)FindResource("KeyButton"), Content = label };
        AutomationProperties.SetName(b, label);
        b.Click += (_, _) => click();
        if (compact)
        {
            b.Padding = new Thickness(6);
            b.Background = Brushes.Transparent;
            b.BorderBrush = Brushes.Transparent;
            b.ToolTip = label;
            b.MinWidth = 34;
        }
        if (primary)
        {
            b.Background = Ink("Primary");
            b.Foreground = Ink("PrimaryContrast");
        }
        if (path != null)
        {
            var content = new StackPanel { Orientation = Orientation.Horizontal };
            content.Children.Add(DrawIcon(path, Ink(compact ? "TextMuted" : "TextMain")));
            if (!compact) content.Children.Add(new TextBlock { Text = label, Margin = new Thickness(9,0,0,0) });
            b.Content = content;
        }
        return b;
    }

    private void AddAction(string label, Action click)
    {
        var b = ButtonFor(label, click, primary: label != "취소");
        b.Margin = new Thickness(9,0,0,0);
        Actions.Children.Add(b);
    }

    private void TitleRow(string label, bool active)
    {
        var bar = new DockPanel();
        _dismiss = ButtonFor("닫기", () => Select(_selected, false), CloseIcon, true);
        _dismiss.Visibility = _wide ? Visibility.Collapsed : Visibility.Visible;
        DockPanel.SetDock(_dismiss, Dock.Right);
        bar.Children.Add(_dismiss);
        if (active)
        {
            var badge = new Border { Background = ColorOf("#e5f7f0"), CornerRadius = new CornerRadius(20),
                VerticalAlignment = VerticalAlignment.Center, Padding = new Thickness(10,4,10,4),
                Child = new TextBlock { Text = "●  사용 중", Foreground = ColorOf("#087359"), FontSize = 12 } };
            DockPanel.SetDock(badge, Dock.Right);
            bar.Children.Add(badge);
        }
        bar.Children.Add(new TextBlock { Text = label, FontSize = 19, FontWeight = FontWeights.Bold,
            VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap });
        Body.Children.Add(bar);
    }

    private void ResetView()
    {
        Actions.Children.Clear();
        Body.Children.Clear();
        Details.ScrollToTop();
        Status.Text = "";
        ArrangePanes();
    }

    private void Label(string text, bool heading = false) =>
        Body.Children.Add(new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap,
            FontSize = heading ? 19 : 14, FontWeight = heading ? FontWeights.SemiBold : FontWeights.Normal,
            Margin = new Thickness(0, 12, 0, 8) });

    private void Login()
    {
        _signedIn = _editing = _detail = false;
        _selected = null;
        _keys.Clear();
        Items.Children.Clear();
        Search.Clear();
        ResetView();
        Label("관리자 로그인", true);
        Label(_admin.Origin);
        Label("관리 비밀번호");
        var password = new PasswordBox { MaxLength = 256, Padding = new Thickness(9) };
        AutomationProperties.SetName(password, "관리 비밀번호");
        Body.Children.Add(password);
        var login = ButtonFor("로그인", () => Run(async () => {
            string value = password.Password;
            password.Clear();
            if (value.Length == 0) { Status.Text = "비밀번호를 입력하세요."; return; }
            await _admin.AdminLoginAsync(value);
            _keys.AddRange(Rows(await _admin.GetAsync(KeysPath + "?preview=true"), "data"));
            _signedIn = true;
            Select(_keys.FirstOrDefault(), false);
        }));
        login.IsDefault = true;
        Actions.Children.Add(login);
        password.Focus();
    }

    private static string Suffix(JsonObject key) => Str(key, "token_suffix") is { Length: 4 } value ? value : "••••";

    private static Border Device(string purpose)
    {
        var use = purpose.ToLowerInvariant();
        bool Has(params string[] words) => words.Any(w => use.Contains(w));
        var (path, fill, ink) = Has("폰","phone","android","안드로이드","모바일")
            ? ("M7 2H17Q19 2 19 4V20Q19 22 17 22H7Q5 22 5 20V4Q5 2 7 2M11 18H13","#dff6ee","#137a63")
            : Has("태블릿","패드","tablet","ipad") ? ("M3 4H21V20H3Z M17 11V13","#eee8ff","#7751c5")
            : Has("개발","테스트","dev","test") ? ("M7 7L2 12L7 17M17 7L22 12L17 17M14 4L10 20","#fff0d8","#a76a12")
            : Has("노트북","데스크톱","윈도우","pc","windows","laptop") ? ("M2 4H22V17H2Z M12 17V21M7 21H17","#e4eeff","#2563eb")
            : ("M14 13A6 6 0 1 0 11 10L2 19V22H6V19H9V16H11Z M17 7H17.1","#e4eeff","#2563eb");
        return new Border { Width = 42, Height = 42, CornerRadius = new CornerRadius(12),
            Background = ColorOf(fill), Child = DrawIcon(path, ColorOf(ink), 22), Margin = new Thickness(0,0,12,0) };
    }

    private void RenderList()
    {
        Items.Children.Clear();
        Hint.Visibility = Search.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        foreach (var key in _keys)
        {
            var use = Str(key, "purpose");
            if (!(use + " " + Str(key, "display_name")).Contains(Search.Text.Trim(), StringComparison.OrdinalIgnoreCase)) continue;
            bool selected = _wide && key == _selected;
            var row = new DockPanel();
            void Tool(string name, string path, Action click)
            {
                var button = ButtonFor(name, click, path, true);
                DockPanel.SetDock(button, Dock.Right);
                row.Children.Add(button);
            }
            if (!Bool(key, "protected")) Tool("키 편집", EditIcon, () => Edit(key));
            if (Bool(key, "can_copy")) Tool("키 복사", CopyIcon, () => CopyKey(key));
            var pick = ButtonFor(use, () => Select(key, true), compact: true);
            pick.Padding = new Thickness(0);
            pick.HorizontalContentAlignment = HorizontalAlignment.Stretch;
            var content = new DockPanel();
            content.Children.Add(Device(use));
            var labels = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            labels.Children.Add(new TextBlock { Text = use, FontWeight = FontWeights.SemiBold, FontSize = 15,
                TextTrimming = TextTrimming.CharacterEllipsis });
            labels.Children.Add(new TextBlock { Text = $"•••• {Suffix(key)} · {Strings(key, "backends").Count}개 모델",
                Foreground = Ink("TextMuted"), FontSize = 13, FontWeight = FontWeights.Normal,
                Margin = new Thickness(0,3,0,0), TextWrapping = TextWrapping.Wrap });
            content.Children.Add(labels);
            pick.Content = content;
            row.Children.Add(pick);
            Items.Children.Add(new Border { CornerRadius = new CornerRadius(12), Child = row, Margin = new Thickness(0,0,0,5),
                Padding = new Thickness(9,13,5,13), Background = selected ? Ink("SecondarySoft") : Brushes.Transparent,
                BorderBrush = selected ? ColorOf("#c1d7ff") : _wide ? Brushes.Transparent : Ink("Border"),
                BorderThickness = _wide ? new Thickness(1) : new Thickness(0,0,0,1) });
        }
        CountLabel.Text = $"내 키  {Items.Children.Count}";
        if (Items.Children.Count == 0) Items.Children.Add(new TextBlock { Text = "표시할 키가 없습니다." });
    }

    private void Info(string name, FrameworkElement value)
    {
        var row = new DockPanel();
        row.Children.Add(new TextBlock { Text = name, Width = 92, Foreground = Ink("TextMuted"), VerticalAlignment = VerticalAlignment.Center });
        row.Children.Add(value);
        Body.Children.Add(new Border { Padding = new Thickness(0,15,0,15), BorderBrush = Ink("Border"),
            BorderThickness = new Thickness(0,0,0,1), Child = row });
    }

    private void Select(JsonObject? item, bool open)
    {
        _selected = item;
        _detail = open;
        _editing = false;
        ResetView();
        if (item == null) { Label("새 키를 만들어 시작하세요."); return; }
        TitleRow(Str(item, "purpose"), true);
        var secret = new StackPanel();
        secret.Children.Add(new TextBlock { Text = "Gateway 키", Foreground = Ink("TextMuted"), FontSize = 13 });
        var line = new DockPanel { Margin = new Thickness(0,9,0,0) };
        if (Bool(item, "can_copy"))
        {
            var copy = ButtonFor("키 복사", () => CopyKey(item), CopyIcon);
            DockPanel.SetDock(copy, Dock.Right);
            line.Children.Add(copy);
        }
        line.Children.Add(new TextBlock { Text = "•••• •••• " + Suffix(item), FontSize = 15,
            FontFamily = new FontFamily("Consolas"), VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap });
        secret.Children.Add(line);
        Body.Children.Add(new Border { Background = Ink("BgSubtle"), Padding = new Thickness(16), CornerRadius = new CornerRadius(12),
            Margin = new Thickness(0,24,0,24), Child = secret });
        Info("이름", new TextBlock { Text = Str(item, "display_name", "미지정"), TextWrapping = TextWrapping.Wrap });
        var chips = new WrapPanel();
        foreach (var id in Strings(item, "backends"))
            chips.Children.Add(new Border { Padding = new Thickness(9,4,9,4), CornerRadius = new CornerRadius(6),
                Background = Ink("BgSubtle"), Margin = new Thickness(2),
                Child = new TextBlock { Text = Models.GetValueOrDefault(id,id), FontSize = 13 } });
        Info("모델 접근", chips);
        Info("발급일", new TextBlock { Text = Str(item, "created_at").Split('T')[0].Replace("-", ". ") + "." });
        if (Bool(item, "protected")) Label("보호된 키입니다.");
        else
        {
            var edit = ButtonFor("키 편집", () => Edit(item), EditIcon);
            edit.HorizontalAlignment = HorizontalAlignment.Right;
            edit.Margin = new Thickness(0,24,0,0);
            Body.Children.Add(edit);
        }
        if (!Bool(item, "can_copy")) Label("원본이 없어 복사할 수 없습니다.");
    }

    private static string PathFor(JsonObject item) => KeysPath + "/" + Uri.EscapeDataString(Str(item, "owner_id"));

    private void CopyKey(JsonObject key) => Run(async () => {
        var result = await _admin.PostAsync(PathFor(key) + "/copy");
        var token = Str(result, "token");
        if (token.Length == 0) { Status.Text = "원본을 확인할 수 없습니다."; return; }
        try { Clipboard.SetText(token); Status.Text = "키를 복사했습니다."; }
        catch (System.Runtime.InteropServices.ExternalException) { Status.Text = "클립보드를 사용할 수 없습니다."; }
    });

    private TextBox Field(string title, string value)
    {
        Label(title);
        var box = new TextBox { Text = value, MaxLength = 120, Padding = new Thickness(11),
            Background = Brushes.Transparent, Foreground = Ink("TextMain"), BorderThickness = new Thickness(0) };
        AutomationProperties.SetName(box, title);
        Body.Children.Add(new Border { Child = box, BorderBrush = Ink("Border"),
            BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(9) });
        return box;
    }

    private void Edit(JsonObject? item)
    {
        bool previous = _detail;
        if (item != null) _selected = item;
        _editing = _detail = true;
        ResetView();
        TitleRow(item == null ? "새 키 만들기" : "키 편집", false);
        var name = Field("이름", Str(item, "display_name"));
        var purpose = Field("사용처", Str(item, "purpose"));
        Label("모델 접근", true);
        var choices = new Dictionary<string, CheckBox>();
        var options = new WrapPanel();
        Body.Children.Add(options);
        foreach (var (id, title) in Models)
        {
            var box = new CheckBox { Content = title, Margin = new Thickness(0, 7, 0, 7),
                IsChecked = item == null ? id == "codex" : Strings(item, "backends").Contains(id) };
            choices.Add(id, box);
            var chip = new Border { Child = box, Padding = new Thickness(9,3,9,3),
                Margin = new Thickness(0,0,7,7), CornerRadius = new CornerRadius(9), BorderThickness = new Thickness(1) };
            void Paint()
            {
                chip.BorderBrush = Ink(box.IsChecked == true ? "Secondary" : "Border");
                chip.Background = Ink(box.IsChecked == true ? "SecondarySoft" : "BgSurface");
            }
            Paint();
            box.Checked += (_,_) => Paint();
            box.Unchecked += (_,_) => Paint();
            options.Children.Add(chip);
        }
        AddAction("취소", () => Select(_selected, previous));
        AddAction(item == null ? "키 발급" : "변경 저장", () => Run(async () => {
            var access = new JsonArray();
            foreach (var (id, box) in choices) if (box.IsChecked == true) access.Add(id);
            if (item == null && name.Text.Trim().Length == 0) { Status.Text = "이름을 입력하세요."; return; }
            if (purpose.Text.Trim().Length == 0 || access.Count == 0) { Status.Text = "사용처와 모델을 확인하세요."; return; }
            var body = new JsonObject { ["display_name"] = name.Text.Trim(), ["purpose"] = purpose.Text.Trim(), ["access"] = access };
            var result = item == null ? await _admin.PostAsync(KeysPath + "?preview=true", body) : await _admin.PatchAsync(PathFor(item), body);
            if (item == null) _keys.Insert(0, result);
            else
            {
                result["token_suffix"] = Str(item, "token_suffix");
                _keys[_keys.IndexOf(item)] = result;
            }
            Search.Clear();
            Select(result, true);
            Status.Text = item == null ? "새 키를 발급했습니다." : "저장했습니다.";
        }));
    }

    private async void Run(Func<Task> task)
    {
        if (_busy) return;
        _busy = true;
        IsEnabled = false;
        Status.Text = "처리 중…";
        try { await task(); }
        catch (Exception ex)
        {
            int status = ex is GatewayFailureException failure ? failure.StatusCode : 0;
            if (!_signedIn || status == 401) { await _admin.LogoutAsync(); Login(); }
            Status.Text = status switch {
                401 => "관리 비밀번호를 확인하고 다시 로그인하세요.",
                403 => "키 관리 권한이 없습니다.",
                422 => "입력값과 모델 설정을 확인하세요.",
                429 => "잠시 후 다시 시도하세요.",
                _ => "요청을 확인하지 못했습니다. 키 관리 목록을 다시 확인하세요."
            };
        }
        finally { IsEnabled = true; _busy = false; }
    }
}
