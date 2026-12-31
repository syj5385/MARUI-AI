using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed partial class SettingsPanel
{
    private static readonly string[] VaultNames = { "비밀값 목록", "도구 연결 관리", "사용 현황" };
    private void ShowVaultSettings() => Section("Secret 및 Key",
        (VaultNames[0], () => VaultTab(0)), (VaultNames[1], () => VaultTab(1)), (VaultNames[2], () => VaultTab(2)));

    private void VaultTab(int index)
    {
        Page(VaultNames[index], async panel =>
        {
            var page = _contentHost.Children[0];
            var bar = new DockPanel();
            var reload = IconAction("reload", "보관함 새로고침", () => RefreshPage(() => VaultTab(index)));
            DockPanel.SetDock(reload, Dock.Right);
            bar.Children.Add(reload);
            panel.Children.Add(bar);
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
                if (!IsLoaded) return;
                if (_navStack.TryPeek(out var entry) && entry.Page == page) PopPage();
                if (_contentHost.Children.Contains(page)) RefreshPage(() => VaultTab(index));
            }
            if (index == 1)
            {
                var create = IconAction("add", "신규 연결", () =>
                {
                    var choices = new StackPanel { Margin = new Thickness(16) };
                    foreach (var tool in tools.Where(t => Rows(t, "scopes").Count > 0))
                        choices.Children.Add(MenuRow(Str(tool, "name"), () => { PopPage(); LinkDialog(tool, items, schedules, Submit); }));
                    if (choices.Children.Count == 0) choices.Children.Add(Note("비밀값을 사용할 수 있는 도구가 없습니다."));
                    PushPage("신규 연결", new ScrollViewer { Content = choices, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
                });
                DockPanel.SetDock(create, Dock.Right);
                bar.Children.Add(create);
                bar.Children.Add(Note("도구 연결 관리"));
                var filter = Field(panel, "연결 검색 · 도구, 대상 ID 또는 계정", "");
                var selected = new HashSet<JsonObject>();
                var actions = new WrapPanel();
                var list = new StackPanel();
                panel.Children.Add(actions);
                panel.Children.Add(list);
                void EditBatch(bool detach)
                {
                    var affected = selected.ToList();
                    var form = new StackPanel();
                    var view = FormHost(form, out var buttons);
                    var title = detach ? "연결 해제" : "승인 방식 변경";
                    foreach (var link in affected)
                    {
                        form.Children.Add(Note(ToolName(Str(link, "tool_id")) + " · " + Str(link, "target") + " · " + ItemName(Str(link, "item"))));
                        foreach (var plan in schedules.Where(s => Str(s, "target") == Str(link, "target") && Str(s, "tool_id") == Str(link, "tool_id")))
                            form.Children.Add(Note("예약 · " + Str(plan, "title")));
                    }
                    if (detach) form.Children.Add(Note("관련 예약은 보류되며 보관함의 값은 유지됩니다."));
                    var policy = detach ? null : Policy(form, affected.Count == 1 ? affected[0] : null);
                    buttons.Children.Add(MaruiDialog.Button("취소", PopPage));
                    buttons.Children.Add(SaveAction(detach ? title : "적용", async () =>
                    {
                        var body = policy?.Invoke() ?? new JsonObject();
                        body["action"] = detach ? "detach" : "policy";
                        body["links"] = new JsonArray(affected.Select(l => l["revision"]?.DeepClone()).ToArray());
                        body["confirm"] = true;
                        await Submit(body);
                    }));
                    PushPage(title, view);
                }
                var policyButton = MaruiDialog.Button("승인 방식 변경", () => EditBatch(false));
                actions.Children.Add(MaruiDialog.Button("연결 해제", () => EditBatch(true)));
                actions.Children.Add(policyButton);
                void DrawLinks()
                {
                    selected.Clear();
                    actions.IsEnabled = false;
                    list.Children.Clear();
                    foreach (var link in links)
                    {
                        var name = ToolName(Str(link, "tool_id")) + " · " + Str(link, "target");
                        var account = ItemName(Str(link, "item"));
                        if (!(name + " " + account).Contains(filter.Text.Trim(), StringComparison.OrdinalIgnoreCase)) continue;
                        var tool = tools.FirstOrDefault(t => Str(t, "id") == Str(link, "tool_id"));
                        var line = new DockPanel();
                        var check = new CheckBox { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 8, 0) };
                        System.Windows.Automation.AutomationProperties.SetName(check, name + " 선택");
                        check.Click += (_, _) =>
                        {
                            if (check.IsChecked == true) selected.Add(link); else selected.Remove(link);
                            actions.IsEnabled = selected.Count > 0;
                            policyButton.IsEnabled = !selected.Any(v => Bool(v, "review"));
                        };
                        line.Children.Add(check);
                        if (tool != null && Rows(tool, "scopes").Any(s => Str(s, "id") == Str(link, "scope")))
                        {
                            var edit = IconAction("edit", "연결 정보 수정", () => LinkDialog(tool, items, schedules, Submit, link));
                            DockPanel.SetDock(edit, Dock.Right);
                            line.Children.Add(edit);
                        }
                        var mode = Bool(link, "review") ? "재승인 필요" : Str(link, "mode") switch { "auto" => "자동 승인", "conditional" => "조건부 승인", _ => "수동 승인" };
                        var info = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                        info.Children.Add(new TextBlock { Text = name, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap });
                        var status = Note(account + " · " + mode);
                        status.Margin = new Thickness(0,2,0,0);
                        status.FontSize = _app.Prefs.FontSize * .89;
                        status.SetResourceReference(ForegroundProperty, "TextMutedBrush");
                        info.Children.Add(status);
                        line.Children.Add(info);
                        list.Children.Add(ListCard(line));
                    }
                    if (list.Children.Count == 0) list.Children.Add(Note("표시할 연결이 없습니다."));
                }
                filter.TextChanged += (_, _) => DrawLinks();
                DrawLinks();
                return;
            }
            if (index == 0)
            {
                var create = IconAction("add", "비밀값 신규 등록", () => SecretEditor(null, Submit));
                DockPanel.SetDock(create, Dock.Right);
                bar.Children.Add(create);
            }
            bar.Children.Add(Note(VaultNames[index]));
            if (index == 2) panel.Children.Add(Note("마지막 사용은 도구에 값을 전달한 시각입니다. 인증 성공 여부는 도구의 실행 결과에서 확인하세요."));
            if (index == 0) panel.Children.Add(Note("저장한 원문은 다시 표시하지 않습니다."));
            var query = Field(panel, "계정 검색 · 별칭 또는 카테고리", "", 128);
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
                    var row = new DockPanel();
                    var text = new StackPanel();
                    var name = Note(label);
                    name.FontWeight = FontWeights.SemiBold;
                    text.Children.Add(name);
                    if (index == 2)
                    {
                        var last = Long(item,"last_use");
                        text.Children.Add(Note(last>0 ? $"최근 사용 · {DateTimeOffset.FromUnixTimeSeconds(last).LocalDateTime:g}" : "사용 기록 없음"));
                        foreach (var plan in affected)
                            text.Children.Add(Note(Str(plan,"title")+" · "+(Bool(plan,"blocked") ? "계정 연결 필요" : Str(plan,"status")=="paused" ? "일시정지" : "예약됨")));
                    }
                    else
                    {
                        var kinds = Rows(item,"fields").Select(f=>Str(f,"kind") switch
                        {
                            "username"=>"사용자 이름","password"=>"비밀번호","api_key"=>"API 키",
                            "access_token"=>"액세스 토큰","ssh_key"=>"SSH 키","certificate"=>"인증서",_=>"사용자 지정"
                        });
                        var sub = Note(category+" · "+(kinds.Any()?string.Join(", ",kinds):impact));
                        sub.FontSize = _app.Prefs.FontSize * .89;
                        sub.SetResourceReference(ForegroundProperty,"TextMutedBrush");
                        text.Children.Add(sub);
                        var edit=IconAction("edit",label+" 편집",()=>SecretEditor(item,Submit));
                        var delete=IconAction("remove_item",label+" 삭제",()=>{});
                        delete.SetResourceReference(ForegroundProperty,"DangerBrush");
                        delete.Click+=async (_,_) =>
                        {
                            delete.IsEnabled=false;
                            try
                            {
                                var affectedNames = related.Select(l=>ToolName(Str(l,"tool_id"))).Concat(affected.Select(s=>Str(s,"title")));
                                var warning = string.Join("\n",new[]{impact}.Concat(affectedNames))+"\n삭제하면 연결이 해제되고 관련 예약이 보류됩니다. 삭제한 값은 복구할 수 없습니다.";
                                if(await ConfirmAsync(warning,label+" 삭제",MessageBoxButton.YesNo,MessageBoxImage.Warning)==MessageBoxResult.Yes)
                                    await Submit(Obj("action","delete","item",id,"confirm",true));
                            }
                            catch(Exception ex){MaruiDialog.Show(ex.Message);}
                            finally{delete.IsEnabled=true;}
                        };
                        DockPanel.SetDock(delete,Dock.Right);
                        DockPanel.SetDock(edit,Dock.Right);
                        row.Children.Add(delete);
                        row.Children.Add(edit);
                    }
                    row.Children.Add(text);
                    results.Children.Add(ListCard(row));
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
        var editor = FormHost(form, out var actions);
        var owner = Host;
        editor.Loaded += (_, _) => CaptureGuard.Protect(owner);
        var label = Field(form, "계정 별칭", Str(item, "label"), 80);
        var category = Field(form, "카테고리", Str(item, "category", "일반"), 48);
        form.Children.Add(Note(item is null ? "비밀값은 값 칸에만 입력하세요." : "값을 비우면 기존 값을 유지합니다. 변경하면 연결된 도구의 재승인이 필요할 수 있습니다."));
        var inputs = new List<(TextBox Key, ComboBox Type, PasswordBox Value)>();
        var kinds = new[] { "username", "password", "api_key", "access_token", "ssh_key", "certificate", "custom" };
        void Add(JsonObject? field)
        {
            if (inputs.Count >= 12) return;
            var group = new StackPanel();
            form.Children.Add(group);
            string initial = inputs.Count == 0 ? "username" : "password";
            var defaultKey = initial;
            for (int i = 2; inputs.Any(f => f.Key.Text == defaultKey); i++) defaultKey = initial + "_" + i;
            var key = Field(group, "필드 ID", Str(field, "id", defaultKey), 48);
            var kind = Select(group, "종류", new[] { "사용자 이름", "비밀번호", "API 키", "액세스 토큰", "SSH 키", "인증서", "사용자 지정" },
                Array.IndexOf(kinds, Str(field, "kind", initial)));
            key.IsEnabled = kind.IsEnabled = field is null;
            group.Children.Add(Note("값"));
            var box = new PasswordBox { MaxLength = 4096, Padding = new Thickness(8) };
            group.Children.Add(box);
            if (field == null)
            {
                kind.SelectionChanged += (_, _) =>
                {
                    if (kind.SelectedIndex < 0) return;
                    var basis = kinds[kind.SelectedIndex];
                    var candidate = basis;
                    for (int i = 2; inputs.Any(f => f.Key != key && f.Key.Text == candidate); i++) candidate = basis + "_" + i;
                    key.Text = candidate;
                    box.Clear();
                };
                group.Children.Add(IconAction("remove_item", "필드 삭제", () =>
                {
                    if (inputs.Count <= 1) return;
                    box.Clear();
                    inputs.RemoveAll(f => f.Key == key);
                    form.Children.Remove(group);
                }));
            }
            inputs.Add((key, kind, box));
        }
        if (item is null)
        {
            Add(null); Add(null);
            actions.Children.Add(MaruiDialog.Button("필드 추가", () => Add(null)));
        }
        else foreach (var field in Rows(item, "fields")) Add(field);
        actions.Children.Add(MaruiDialog.Button("취소", PopPage));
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

        }));
        editor.Unloaded += (_, _) => { foreach (var input in inputs) input.Value.Clear(); CaptureGuard.Release(owner); };
        PushPage(item is null ? "비밀값 신규 등록" : "상세 정보 및 수정", editor);
    }

    private Func<JsonObject> Policy(StackPanel form, JsonObject? old)
    {
        string[] modes = { "ask", "conditional", "auto" };
        var mode = Select(form, "승인 방식", new[] { "수동 승인", "조건부 승인", "자동 승인" }, Array.IndexOf(modes, Str(old, "mode", "ask")));
        var conditions = Child(old, "conditions");
        var group = new StackPanel();
        form.Children.Add(group);
        var field = Field(group, "입력 필드", Str(conditions, "field"), 64);
        var expected = Field(group, "허용할 값", Str(conditions, "equals"));
        string[] channels = { "", "general", "schedule" };
        var channel = Select(group, "적용 범위", new[] { "전체", "일반", "예약" }, Array.IndexOf(channels, Str(conditions, "channel")));
        void Update() => group.Visibility = mode.SelectedIndex == 1 ? Visibility.Visible : Visibility.Collapsed;
        mode.SelectionChanged += (_, _) => Update();
        Update();
        form.Children.Add(Note("자동 승인은 비밀값 사용 시 매번 확인하지 않습니다."));
        return () =>
        {
            if (mode.SelectedIndex < 0) throw new ArgumentException("승인 방식을 선택하세요.");
            var rule = new JsonObject();
            if (mode.SelectedIndex == 1)
            {
                if (string.IsNullOrWhiteSpace(field.Text) || channel.SelectedIndex < 0) throw new ArgumentException("조건을 확인하세요.");
                rule["field"] = field.Text.Trim();
                rule["equals"] = expected.Text == Str(conditions, "equals") && conditions["equals"] != null ? conditions["equals"]!.DeepClone() : JsonValue.Create(expected.Text);
                if (channel.SelectedIndex > 0) rule["channel"] = channels[channel.SelectedIndex];
            }
            return Obj("mode", modes[mode.SelectedIndex], "conditions", rule);
        };
    }

    private void LinkDialog(JsonObject tool, List<JsonObject> items, List<JsonObject> schedules,
        Func<JsonObject, Task> submit, JsonObject? old = null)
    {
        if (items.Count == 0) { MaruiDialog.Show("먼저 비밀값을 등록하세요."); return; }
        var form = new StackPanel();
        var editor = FormHost(form, out var actions);
        var scopes = Rows(tool, "scopes");
        var scope = Select(form, "사용 범위", scopes.Select(s => Str(s, "name")), old == null ? 0 : scopes.FindIndex(s => Str(s, "id") == Str(old, "scope")));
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
        var readPolicy = Policy(form, old);
        var plans = new StackPanel();
        form.Children.Add(plans);
        var checkedPlans = new HashSet<string>();
        void UpdatePlans()
        {
            plans.Children.Clear(); checkedPlans.Clear();
            if (scope.SelectedIndex < 0 || Str(scopes[scope.SelectedIndex], "id") != "chat") return;
            foreach (var plan in schedules.Where(s => Str(s, "tool_id") == Str(tool, "id") && Str(s, "target") == target.Text.Trim()))
            {
                var check = new CheckBox { Content = "예약에 적용 · " + Str(plan, "title") };
                check.Click += (_, _) => { if (check.IsChecked == true) checkedPlans.Add(Str(plan, "id")); else checkedPlans.Remove(Str(plan, "id")); };
                plans.Children.Add(check);
            }
        }
        scope.SelectionChanged += (_, _) => UpdatePlans();
        target.TextChanged += (_, _) => UpdatePlans();
        UpdatePlans();
        actions.Children.Add(MaruiDialog.Button("취소", PopPage));
        actions.Children.Add(SaveAction("저장", async () =>
        {
            if (account.SelectedIndex < 0 || scope.SelectedIndex < 0 || mapping.Values.Any(b => b.SelectedIndex < 0) || string.IsNullOrWhiteSpace(target.Text))
                throw new ArgumentException("계정과 대상 ID, 필드 연결을 확인하세요.");
            var map = new JsonObject();
            foreach (var pair in mapping) map[pair.Key] = pair.Value.SelectedItem!.ToString();
            var policy = readPolicy();
            var affected = schedules.Where(s => Str(s, "tool_id") == Str(tool, "id") &&
                (Str(s, "target") == target.Text || Str(s, "target") == Str(old, "target"))).Select(s => Str(s, "title")).ToArray();
            var policyLabel = Str(policy, "mode") switch { "auto" => "자동 승인", "conditional" => "조건부 승인", _ => "수동 승인" };
            var warning = $"{account.SelectedItem} · {target.Text} · {policyLabel}\n연결을 저장할까요?";
            if (affected.Length > 0) warning += "\n계정이나 대상 변경으로 보류될 수 있는 예약\n" + string.Join("\n", affected);
            if (await ConfirmAsync(warning, "연결 정보 확인", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await submit(Obj("action", "bind", "tool_id", tool["id"], "version", tool["version"], "scope", scopes[scope.SelectedIndex]["id"],
                "edit_link", old?["revision"], "item", items[account.SelectedIndex]["id"], "target", target.Text.Trim(),
                "mapping", map, "mode", policy["mode"], "conditions", policy["conditions"], "schedules", checkedPlans.ToArray(), "confirm", true));

        }));
        PushPage(old is null ? "신규 연결" : "연결 정보 수정", editor);
    }
}
