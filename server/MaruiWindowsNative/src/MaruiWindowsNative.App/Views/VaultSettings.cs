using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed partial class SettingsWindow
{
    private void ShowVaultSettings() => VaultTab(0);

    private void VaultTab(int index)
    {
        var names = new[] { "비밀값 목록", "도구 연결 관리", "사용 현황" };
        Page("Secret 및 Key", async panel =>
        {
            var tabs = new WrapPanel();
            for (int i = 0; i < names.Length; ++i)
            {
                var tab = i;
                var button = MaruiDialog.Button(names[i], () => { PopPage(); VaultTab(tab); });
                if (tab == index) button.FontWeight = FontWeights.Bold;
                tabs.Children.Add(button);
            }
            panel.Children.Add(tabs);
            var data = await _app.Gateway.GetAsync(GatewayClient.VaultPath);
            var items = Rows(data, "items");
            var links = Rows(data, "links");
            var tools = Rows(data, "tools");
            var schedules = Rows(data, "schedules");
            string ItemName(string id) => Str(items.FirstOrDefault(i => Str(i, "id") == id), "label", "연결 없음");
            string ToolName(string id) => Str(tools.FirstOrDefault(i => Str(i, "id") == id), "name", "사용 불가");
            async Task Submit(JsonObject body)
            {
                body["revision"] = data["revision"]?.DeepClone();
                var result = await _app.Gateway.PostAsync(GatewayClient.VaultPath, body);
                if (!Bool(result, "ok")) throw new IOException("저장 결과를 확인하지 못했습니다. 목록을 새로고침하세요.");
                PopPage(); VaultTab(index);
            }
            if (index == 1)
            {
                foreach (var tool in tools)
                    panel.Children.Add(MaruiDialog.Button(Str(tool, "name") + " · 신규 연결", () => LinkDialog(tool, items, schedules, Submit)));
                foreach (var link in links)
                {
                    var label = ToolName(Str(link, "tool_id")) + " · " + Str(link, "target");
                    var revisions = new[] { Str(link, "revision") };
                    var controls = new WrapPanel();
                    var tool = tools.FirstOrDefault(t => Str(t, "id") == Str(link, "tool_id"));
                    if (tool is not null)
                        controls.Children.Add(MaruiDialog.Button("연결 정보 수정", () => LinkDialog(tool, items, schedules, Submit, link)));
                    controls.Children.Add(SaveAction("연결 해제", async () =>
                    {
                        if (MaruiDialog.Show("연결을 해제하고 관련 예약을 보류할까요?", label, MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                            await Submit(Obj("action", "detach", "links", revisions, "confirm", true));
                    }));
                    panel.Children.Add(MakeCard(_app.Theme.Current, label,
                        Note(ItemName(Str(link, "item")) + " · " + (Bool(link, "review") ? "재승인 필요" : Str(link, "mode"))), controls));
                }
                if (tools.Count == 0 && links.Count == 0) panel.Children.Add(Note("연결할 도구가 없습니다."));
                return;
            }
            if (index == 0) panel.Children.Add(MaruiDialog.Button("비밀값 신규 등록", () => SecretEditor(null, Submit)));
            var query = Field(panel, "검색", "", 80);
            var results = new StackPanel();
            panel.Children.Add(results);
            void Render()
            {
                results.Children.Clear();
                foreach (var item in items)
                {
                    var id = Str(item, "id");
                    var label = Str(item, "label");
                    var category = Str(item, "category");
                    if (!(label + " " + category).Contains(query.Text.Trim(), StringComparison.OrdinalIgnoreCase)) continue;
                    var related = links.Where(l => Str(l, "item") == id).ToList();
                    var affected = schedules.Where(s => Str(s, "item") == id).ToList();
                    var impact = $"연결 {related.Count}개 · 예약 {affected.Count}개";
                    var details = new StackPanel();
                    details.Children.Add(Note(category + " · " + impact));
                    foreach (var link in related) details.Children.Add(Note(ToolName(Str(link, "tool_id")) + " · " + Str(link, "target")));
                    foreach (var plan in affected) details.Children.Add(Note(Str(plan, "title") + " · " + Str(plan, "status")));
                    if (index == 2)
                    {
                        var last = Long(item, "last_use");
                        details.Children.Add(Note(last > 0 ? $"최근 사용 · {DateTimeOffset.FromUnixTimeSeconds(last).LocalDateTime:g}" : "사용 기록 없음"));
                    }
                    else
                    {
                        details.Children.Add(MaruiDialog.Button("상세 정보 및 수정", () => SecretEditor(item, Submit)));
                        details.Children.Add(SaveAction("삭제", async () =>
                        {
                            if (MaruiDialog.Show(impact + "\n삭제하면 연결이 해제되고 관련 예약이 보류됩니다. 삭제한 값은 복구할 수 없습니다.",
                                label + " 삭제", MessageBoxButton.YesNo, MessageBoxImage.Warning) == MessageBoxResult.Yes)
                                await Submit(Obj("action", "delete", "item", id, "confirm", true));
                        }));
                    }
                    results.Children.Add(MakeCard(_app.Theme.Current, label, details));
                }
                if (results.Children.Count == 0) results.Children.Add(Note("표시할 비밀값이 없습니다."));
            }
            query.TextChanged += (_, _) => Render();
            Render();
        });
    }

    private void SecretEditor(JsonObject? item, Func<JsonObject, Task> submit)
    {
        var form = new StackPanel();
        var dialog = MaruiDialog.Create(this, item is null ? "비밀값 신규 등록" : "상세 정보 및 수정", form, out var actions);
        dialog.SourceInitialized += (_, _) => CaptureGuard.Protect(dialog);
        var label = Field(form, "계정 별칭", Str(item, "label"), 80);
        var category = Field(form, "카테고리", Str(item, "category", "일반"), 48);
        form.Children.Add(Note(item is null ? "비밀값은 값 칸에만 입력하세요." : "값을 비우면 기존 값을 유지합니다. 변경하면 연결된 도구의 재승인이 필요할 수 있습니다."));
        var inputs = new List<(TextBox Key, ComboBox Type, PasswordBox Value)>();
        var kinds = new[] { "username", "password", "api_key", "access_token", "ssh_key", "certificate", "custom" };
        void Add(JsonObject? field)
        {
            if (inputs.Count >= 12) return;
            var key = Field(form, "필드 ID", Str(field, "id"), 48);
            var kind = Select(form, "종류", new[] { "사용자 이름", "비밀번호", "API 키", "접근 토큰", "SSH 키", "인증서", "사용자 지정" },
                Array.IndexOf(kinds, Str(field, "kind", "password")));
            key.IsEnabled = kind.IsEnabled = field is null;
            form.Children.Add(Note("값"));
            var box = new PasswordBox { MaxLength = 4096, Padding = new Thickness(8) };
            form.Children.Add(box);
            inputs.Add((key, kind, box));
        }
        if (item is null)
        {
            Add(null);
            actions.Children.Add(MaruiDialog.Button("필드 추가", () => Add(null)));
        }
        else foreach (var field in Rows(item, "fields")) Add(field);
        actions.Children.Add(MaruiDialog.Button("취소", dialog.Close));
        actions.Children.Add(SaveAction("저장", async () =>
        {
            var fields = new JsonArray();
            var values = new JsonObject();
            var seen = new HashSet<string>();
            foreach (var (key, kind, box) in inputs)
            {
                var id = key.Text.Trim();
                if (!System.Text.RegularExpressions.Regex.IsMatch(id, "^[a-z][a-z0-9_]{0,47}$") || !seen.Add(id) || kind.SelectedIndex < 0)
                    throw new ArgumentException("고유한 영문 소문자 필드 ID와 종류를 지정하세요.");
                fields.Add(Obj("id", id, "kind", kinds[kind.SelectedIndex]));
                if (box.Password.Length > 0) values[id] = box.Password;
                else if (item is null) throw new ArgumentException("값을 입력하세요.");
            }
            var body = Obj("action", item is null ? "create" : "replace", "label", label.Text.Trim(), "category", category.Text.Trim(), "values", values);
            if (item is null) body["fields"] = fields;
            else { body["item"] = Str(item, "id"); body["confirm"] = true; }
            await submit(body);
            dialog.Close();
        }));
        dialog.Closed += (_, _) => { foreach (var input in inputs) input.Value.Clear(); CaptureGuard.Release(dialog); };
        dialog.ShowDialog();
    }

    private void LinkDialog(JsonObject tool, List<JsonObject> items, List<JsonObject> schedules,
        Func<JsonObject, Task> submit, JsonObject? old = null)
    {
        if (items.Count == 0) { MaruiDialog.Show("먼저 비밀값을 등록하세요."); return; }
        var form = new StackPanel();
        var dialog = MaruiDialog.Create(this, old is null ? "신규 연결" : "연결 정보 수정", form, out var actions);
        form.Children.Add(Note(Str(tool, "name") + " · 일반 대화"));
        var account = Select(form, "보관함 항목", items.Select(i => Str(i, "label")), old is null ? 0 : items.FindIndex(i => Str(i, "id") == Str(old, "item")));
        var target = Field(form, "대상 ID", Str(old, "target"));
        var fields = new StackPanel();
        form.Children.Add(fields);
        var mapping = new Dictionary<string, ComboBox>();
        void Map()
        {
            mapping.Clear();
            fields.Children.Clear();
            if (account.SelectedIndex < 0) return;
            foreach (var field in Rows(tool, "fields"))
            {
                var id = Str(field, "id");
                var choices = Rows(items[account.SelectedIndex], "fields").Where(f => Str(f, "kind") == Str(field, "kind")).Select(f => Str(f, "id")).ToList();
                mapping[id] = Select(fields, Str(field, "label", id), choices, choices.IndexOf(Str(Child(old, "mapping"), id, id)));
            }
        }
        Map();
        account.SelectionChanged += (_, _) => Map();
        string[] modes = { "ask", "conditional", "auto" };
        var mode = Select(form, "승인 방식", new[] { "사용할 때마다 확인", "조건부 승인", "자동 승인" }, Array.IndexOf(modes, Str(old, "mode", "ask")));
        var conditions = Child(old, "conditions");
        var fieldName = Field(form, "조건 필드", Str(conditions, "field"), 64);
        var expected = Field(form, "일치할 값", Str(conditions, "equals"));
        string[] channels = { "", "general", "schedule" };
        var channel = Select(form, "조건 적용 범위", new[] { "전체", "일반", "예약" }, Array.IndexOf(channels, Str(conditions, "channel")));
        actions.Children.Add(MaruiDialog.Button("취소", dialog.Close));
        actions.Children.Add(SaveAction("저장", async () =>
        {
            if (account.SelectedIndex < 0 || mode.SelectedIndex < 0 || mapping.Values.Any(b => b.SelectedIndex < 0) || string.IsNullOrWhiteSpace(target.Text))
                throw new ArgumentException("계정과 대상 ID, 필드 연결을 확인하세요.");
            var map = new JsonObject();
            foreach (var pair in mapping) map[pair.Key] = pair.Value.SelectedItem!.ToString();
            var rule = new JsonObject();
            if (mode.SelectedIndex == 1)
            {
                rule["field"] = fieldName.Text.Trim();
                rule["equals"] = expected.Text == Str(conditions, "equals") && conditions["equals"] is not null ? conditions["equals"]!.DeepClone() : JsonValue.Create(expected.Text);
                if (channel.SelectedIndex > 0) rule["channel"] = channels[channel.SelectedIndex];
            }
            var affected = schedules.Where(s => Str(s, "tool_id") == Str(tool, "id") &&
                (Str(s, "target") == target.Text || Str(s, "target") == Str(old, "target"))).Select(s => Str(s, "title")).ToArray();
            var warning = $"{account.SelectedItem} · {target.Text} · {mode.SelectedItem}\n연결을 저장할까요?";
            if (affected.Length > 0) warning += "\n계정이나 대상 변경으로 보류될 수 있는 예약\n" + string.Join("\n", affected);
            if (MaruiDialog.Show(warning, "연결 정보 확인", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await submit(Obj("action", "bind", "tool_id", tool["id"], "version", tool["version"], "scope", "chat",
                "edit_link", old?["revision"], "item", items[account.SelectedIndex]["id"], "target", target.Text.Trim(),
                "mapping", map, "mode", modes[mode.SelectedIndex], "conditions", rule, "schedules", new JsonArray(), "confirm", true));
            dialog.Close();
        }));
        dialog.ShowDialog();
    }
}
