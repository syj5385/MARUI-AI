using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Automation;
using MaruiWindowsNative.App.Controls;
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
            Width = Math.Clamp(Owner.ActualWidth, MinWidth, 940);
            Height = Math.Clamp(Owner.ActualHeight, MinHeight, 630);
            Login();
        };
        Panes.SizeChanged += (_, _) => {
            bool wide = Panes.ActualWidth >= 684;
            if (_wide != wide) { _wide = wide; ArrangePanes(); }
        };
        Search.TextChanged += (_, _) => RenderList();
        Closing += (_, e) => e.Cancel = _busy;
        Closed += async (_, _) => {
            await _admin.LogoutAsync();
            _admin.Dispose();
        };
    }

    private void ArrangePanes()
    {
        bool list = _signedIn && (_wide || !_detail);
        bool details = !_signedIn || _wide || _detail;
        ListColumn.Width = new GridLength(list ? 4 : 0, GridUnitType.Star);
        DetailColumn.Width = new GridLength(details ? 6 : 0, GridUnitType.Star);
        Sidebar.Visibility = list ? Visibility.Visible : Visibility.Collapsed;
        Details.Visibility = details ? Visibility.Visible : Visibility.Collapsed;
        Sidebar.Margin = new Thickness(0, 0, _wide ? 22 : 0, 0);
        Sidebar.IsEnabled = !_editing;
        if (!_signedIn || _editing) return;
        Actions.Children.Clear();
        if (_wide || !_detail) AddAction("새 키 만들기", () => Edit(null));
        else AddAction("목록", () => Select(_selected, false));
        if (_selected is not { } key || (!_wide && !_detail)) return;
        if (Bool(key, "can_copy")) AddAction("키 복사", () => CopyKey(key));
        if (!Bool(key, "protected")) AddAction("편집", () => Edit(key));
    }

    private void AddAction(string label, Action action) =>
        Actions.Children.Add(MaruiDialog.Button(label, action));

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
        var login = MaruiDialog.Button("로그인", () => Run(async () => {
            string value = password.Password;
            password.Clear();
            if (value.Length == 0) { Status.Text = "비밀번호를 입력하세요."; return; }
            await _admin.AdminLoginAsync(value);
            _keys.AddRange(Rows(await _admin.GetAsync(KeysPath), "data"));
            _signedIn = true;
            Select(_keys.FirstOrDefault(), false);
        }));
        login.IsDefault = true;
        Actions.Children.Add(login);
        password.Focus();
    }

    private void RenderList()
    {
        Items.Children.Clear();
        foreach (var key in _keys)
        {
            string label = Str(key, "purpose") + "\n" + Str(key, "display_name");
            if (!label.Contains(Search.Text.Trim(), StringComparison.OrdinalIgnoreCase)) continue;
            var row = MaruiDialog.Button("", () => Select(key, true));
            row.HorizontalContentAlignment = HorizontalAlignment.Left;
            row.Content = new TextBlock { Text = label.Trim(), TextTrimming = TextTrimming.CharacterEllipsis,
                Margin = new Thickness(8), TextAlignment = TextAlignment.Left };
            AutomationProperties.SetName(row, label);
            var card = new Border { CornerRadius = new CornerRadius(10), Child = row, Margin = new Thickness(0, 3, 0, 3) };
            card.SetResourceReference(Border.BackgroundProperty, key == _selected ? "SecondarySoftBrush" : "BgSubtleBrush");
            Items.Children.Add(card);
        }
        if (Items.Children.Count == 0) Items.Children.Add(new TextBlock { Text = "표시할 키가 없습니다." });
    }

    private void Select(JsonObject? item, bool open)
    {
        _selected = item;
        _detail = open;
        _editing = false;
        ResetView();
        RenderList();
        if (item == null) { Label("새 키를 만들어 시작하세요."); return; }
        Label(Str(item, "purpose"), true);
        Label("이름   " + Str(item, "display_name", "미지정"));
        Label("키 ID   " + Str(item, "owner_id"));
        Label("발급일   " + Str(item, "created_at").Split('T')[0]);
        Label("모델 접근", true);
        Label(string.Join(" · ", Strings(item, "backends").Select(id => Models.GetValueOrDefault(id, id))));
        if (Bool(item, "protected")) Label("보호된 키입니다.");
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
        var box = new TextBox { Text = value, MaxLength = 120, Padding = new Thickness(9) };
        AutomationProperties.SetName(box, title);
        Body.Children.Add(box);
        return box;
    }

    private void Edit(JsonObject? item)
    {
        bool previous = _detail;
        _editing = _detail = true;
        ResetView();
        Label(item == null ? "새 키 만들기" : "키 편집", true);
        var name = Field("이름", Str(item, "display_name"));
        var purpose = Field("사용처", Str(item, "purpose"));
        Label("모델 접근", true);
        var choices = new Dictionary<string, CheckBox>();
        foreach (var (id, title) in Models)
        {
            var box = new CheckBox { Content = title, Margin = new Thickness(0, 7, 0, 7),
                IsChecked = item == null ? id == "codex" : Strings(item, "backends").Contains(id) };
            choices.Add(id, box);
            Body.Children.Add(box);
        }
        AddAction("취소", () => Select(_selected, previous));
        AddAction(item == null ? "키 발급" : "저장", () => Run(async () => {
            var access = new JsonArray();
            foreach (var (id, box) in choices) if (box.IsChecked == true) access.Add(id);
            if (item == null && name.Text.Trim().Length == 0) { Status.Text = "이름을 입력하세요."; return; }
            if (purpose.Text.Trim().Length == 0 || access.Count == 0) { Status.Text = "사용처와 모델을 확인하세요."; return; }
            var body = new JsonObject { ["display_name"] = name.Text.Trim(), ["purpose"] = purpose.Text.Trim(), ["access"] = access };
            var result = item == null ? await _admin.PostAsync(KeysPath, body) : await _admin.PatchAsync(PathFor(item), body);
            if (item == null) _keys.Insert(0, result);
            else _keys[_keys.IndexOf(item)] = result;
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
