using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

internal sealed class ArtifactActions : StackPanel
{
    private readonly GatewayClient _gateway;
    private readonly ThemeManager _theme;
    private readonly string _path;
    private bool _loaded;

    private readonly Func<Task>? _refreshSession;

    public ArtifactActions(GatewayClient gateway, ThemeManager theme, string path, Func<Task>? refreshSession = null)
    {
        _refreshSession = refreshSession;
        _gateway = gateway;
        _theme = theme;
        _path = path;
        if (!GatewayClient.IsArtifactPath(path))
        {
            Label("잘못된 카드 주소입니다.");
            return;
        }
        Loaded += async (_, _) =>
        {
            if (_loaded) return;
            _loaded = true;
            await LoadControls();
        };
    }

    private TextBlock Label(string text)
    {
        var label = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(_theme.Current.TextMain), Margin = new Thickness(4) };
        Children.Add(label);
        return label;
    }

    private Button ActionButton(string title, Func<Task> action)
    {
        var button = new Button { Content = title, Style = (Style)FindResource("PlainTextButtonStyle") };
        Children.Add(button);
        button.Click += async (_, _) =>
        {
            button.IsEnabled = false;
            try { await action(); }
            catch (Exception ex) { Label("처리 실패: " + ex.Message); }
            finally { button.IsEnabled = true; }
        };
        return button;
    }

    private async Task LoadControls()
    {
        Children.Clear();
        try
        {
            var info = await _gateway.GetAsync(_path + "/controls");
            if (info["secure"] is JsonObject secure)
            {
                Label($"🔒 보안 입력 · {Str(secure, "name")} · {Str(secure, "target")}");
                if (Bool(secure, "stored")) Label("연결 완료");
                else ActionButton("보안 입력 열기", OpenSecure);
                return;
            }
            foreach (var action in Rows(info, "actions")) AddAction(action);
        }
        catch (Exception ex)
        {
            Label("조회 실패: " + ex.Message);
            ActionButton("다시 조회", LoadControls);
        }
    }

    private void AddAction(JsonObject action)
    {
        var fields = new Dictionary<string, TextBox>();
        foreach (var field in Rows(action, "inputs"))
        {
            var id = Str(field, "id");
            Label(Str(field, "label", id));
            var box = new TextBox { MaxLength = 4096, Text = Str(field, "value") };
            fields.Add(id, box);
            Children.Add(box);
        }
        var output = Label(Str(Child(action, "last"), "result"));
        var title = Str(action, "label");
        string previous = "", requestId = "";
        ActionButton(title, async () =>
        {
            var inputs = new JsonObject();
            foreach (var pair in fields) inputs[pair.Key] = pair.Value.Text;
            if (MaruiDialog.Show(title + "\n" + inputs, "시각화 카드 실행 확인", MessageBoxButton.YesNo,
                MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes) return;
            if (previous != inputs.ToJsonString()) requestId = Guid.NewGuid().ToString("D");
            previous = inputs.ToJsonString();
            output.Text = "실행 중…";
            try
            {
                var result = await MaruiDialog.InvokeAsync(Window.GetWindow(this), _gateway, _path + "/actions/" + Uri.EscapeDataString(Str(action, "id")),
                    Obj("inputs", inputs, "request_id", requestId));
                previous = "";
                output.Text = Str(result, "result", result.ToString());
            }
            catch (Exception ex) { output.Text = "실행 결과를 확인하세요. " + ex.Message; }
        });
    }

    private async Task OpenSecure()
    {
        var challenge = await _gateway.PostAsync(_path + "/secure/challenge");
        if (!IsLoaded) return;
        var tool = Child(challenge, "tool");
        var temporary = challenge["temporary"] is JsonObject;
        var accounts = Rows(challenge, "items");
        var form = new StackPanel();
        var dialog = MaruiDialog.Create(Window.GetWindow(this),"보안 입력",form,out var buttons,420);
        dialog.SourceInitialized += (_, _) => CaptureGuard.Protect(dialog);
        dialog.Closing += (_, e) => e.Cancel = !form.IsEnabled;
        var entry = new StackPanel();
        var pick = new ComboBox();
        var alias = new TextBox { MaxLength = 80 };
        var category = new TextBox { Text = "일반", MaxLength = 48 };
        var secrets = new Dictionary<string, PasswordBox>();
        TextBlock Note(string text) => new() { Text = text, TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(_theme.Current.TextMain), Margin = new Thickness(4) };
        form.Children.Add(Note(Str(tool, "name") + " · " + Str(challenge, "target")));
        if (temporary) form.Children.Add(Note(Str(Child(challenge, "temporary"), "name")));
        else
        {
            pick.Items.Add("새 계정 등록");
            foreach (var account in accounts) pick.Items.Add(Str(account, "label"));
            pick.SelectedIndex = 0;
            pick.SelectionChanged += (_, _) => entry.Visibility = pick.SelectedIndex == 0 ? Visibility.Visible : Visibility.Collapsed;
            form.Children.Add(pick);
            entry.Children.Add(Note("계정 별칭"));
            entry.Children.Add(alias);
            entry.Children.Add(Note("카테고리"));
            entry.Children.Add(category);
            form.Children.Add(Note("이 대화에서 사용할 계정과 승인 방식을 선택하세요."));
        }
        form.Children.Add(entry);
        foreach (var field in Rows(tool, "fields"))
        {
            var id = Str(field, "id");
            entry.Children.Add(Note(Str(field, "label", id)));
            var box = new PasswordBox { MaxLength = 4096 };
            secrets.Add(id, box);
            entry.Children.Add(box);
        }
        var readPolicy = temporary ? null : VaultPolicy.Add(form, null);
        var status = Note("");
        form.Children.Add(status);
        var confirm = new Button { Content = temporary ? "임시 연결하고 계속" : "저장하고 이어서 진행",
            Style = (Style)FindResource("PlainTextButtonStyle") };
        buttons.Children.Add(MaruiDialog.Button("취소",dialog.Close));
        buttons.Children.Add(confirm);
        bool sent = false;
        confirm.Click += async (_, _) =>
        {
            var body = Obj("action", temporary ? "temporary" : "bind", "tool_id", tool["id"], "version", tool["version"],
                "target", challenge["target"], "revision", challenge["revision"], "nonce", challenge["nonce"], "confirm", true);
            if (!temporary)
            {
                body["scope"] = "chat";
                JsonObject policy;
                try { policy = readPolicy!(); }
                catch (ArgumentException ex) { status.Text = ex.Message; status.BringIntoView(); return; }
                body["mode"] = Str(policy, "mode");
                body["conditions"] = policy["conditions"]!.DeepClone();
                body["schedules"] = new JsonArray();
                if (pick.SelectedIndex > 0) body["item"] = accounts[pick.SelectedIndex - 1]["id"]?.DeepClone();
                else
                {
                    if (string.IsNullOrWhiteSpace(alias.Text)) { status.Text = "계정 별칭을 입력하세요."; return; }
                    body["label"] = alias.Text.Trim();
                    body["category"] = category.Text.Trim();
                }
            }
            if (body["item"] is null)
            {
                var values = new JsonObject();
                foreach (var field in Rows(tool, "fields"))
                {
                    var id = Str(field, "id");
                    var value = secrets[id].Password;
                    if (value.Length > 0) values[id] = value;
                    else if (Bool(field, "required", true)) { status.Text = "필수 항목을 입력하세요."; return; }
                }
                body["values"] = values;
            }
            buttons.IsEnabled = form.IsEnabled = false;
            foreach (var box in secrets.Values) box.Clear();
            sent = true;
            try { await _gateway.PostAsync(_path + "/secure/deliver", body); }
            catch (Exception)
            {
                // Only re-read state after ambiguous delivery. Never repeat a credential submission.
            }
            finally { body.Clear(); form.IsEnabled = true; dialog.Close(); }
        };
        dialog.Closed += (_, _) =>
        {
            foreach (var box in secrets.Values) box.Clear();
            CaptureGuard.Release(dialog);
        };
        dialog.ShowDialog();
        if (sent)
        {
            await LoadControls();
            if (Children.OfType<Button>().Any(b => Equals(b.Content, "보안 입력 열기")))
                Label("연결이 확인되지 않았습니다. 대상을 확인한 뒤 보안 입력을 다시 여세요.");
            else if (_refreshSession != null) await _refreshSession();
        }
    }
}
