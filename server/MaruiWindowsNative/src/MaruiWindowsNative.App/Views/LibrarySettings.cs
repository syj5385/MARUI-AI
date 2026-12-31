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
    public string ToolSession { get; init; } = "";
    public event Action<string>? ToolStarted;
    private const string Library = GatewayClient.ToolLibraryPath;

    private ComboBox Select(Panel host, string title, IEnumerable<string> labels, int index = 0)
    {
        if (title.Length > 0) host.Children.Add(Note(title));
        var combo = new ComboBox { Margin = new Thickness(0, 3, 0, 8) };
        foreach (var label in labels) combo.Items.Add(label);
        combo.SelectedIndex = index;
        host.Children.Add(combo);
        return combo;
    }

    private void ShowSkillLibrary() => ShowLibraryTab(0);

    private void ShowLibraryTab(int tab)
    {
        var names = new[] { "내 스킬", "실행 도구", "세션 스킬", "공용 도구", "설치 관리", "검증 및 최적화", "기본 설정" };
        Page("스킬 라이브러리", async panel =>
        {
            var tabs = new StackPanel { Orientation = Orientation.Horizontal };
            var strip = new ScrollViewer
            {
                Content = tabs,
                HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
                VerticalScrollBarVisibility = ScrollBarVisibility.Disabled,
                Padding = new Thickness(0, 0, 0, 6)
            };
            strip.PreviewMouseWheel += (_, e) =>
            {
                if (strip.ScrollableWidth <= 0) return;
                strip.ScrollToHorizontalOffset(strip.HorizontalOffset - e.Delta);
                e.Handled = true;
            };
            for (int i = 0; i < names.Length; i++)
            {
                int next = i;
                var b = MaruiDialog.Button(names[i], () => { if (tab != next) RefreshPage(() => ShowLibraryTab(next)); });
                b.MinHeight = 40;
                b.Margin = new Thickness(4, 0, 4, 0);
                b.SetResourceReference(ForegroundProperty, tab == i ? "PrimaryContrastBrush" : "TextMainBrush");
                var pill = new Border { Child = b, CornerRadius = new CornerRadius(20), Margin = new Thickness(0, 0, 6, 0) };
                pill.SetResourceReference(Border.BackgroundProperty, tab == i ? "PrimaryBrush" : "BgSubtleBrush");
                if (i == tab) b.Loaded += (_, _) => b.BringIntoView();
                tabs.Children.Add(pill);
            }
            panel.Children.Add(strip);
            var toolsBar = new DockPanel();
            var reload = IconAction("reload", "새로고침", () => RefreshPage(() => ShowLibraryTab(tab)));
            DockPanel.SetDock(reload, Dock.Right);
            toolsBar.Children.Add(reload);
            panel.Children.Add(toolsBar);
            var heading = Note(tab == 0 ? "스킬 목록" : names[tab]);
            heading.FontWeight = FontWeights.Bold;
            if (tab != 0) toolsBar.Children.Add(heading);
            if (tab == 0)
            {
                var data = await _app.Gateway.GetAsync(GatewayClient.SkillsPath);
                var add = IconAction("add", "스킬 추가", () =>
                {
                    var list = new StackPanel { Margin = new Thickness(16) };
                    list.Children.Add(MenuRow("새 스킬 작성", () => { PopPage(); SkillEditor(data, null); }));
                    foreach (bool zip in new[] { false, true })
                        list.Children.Add(SaveAction(zip ? "ZIP 파일 선택" : "폴더 선택", async () => { PopPage(); await ImportSkill(data, zip); }));
                    PushPage("스킬 추가", list);
                });
                DockPanel.SetDock(add, Dock.Right);
                toolsBar.Children.Add(add);
                toolsBar.Children.Add(heading);
                var skillGroup = new StackPanel();
                if (Rows(data, "skills").Count > 0) panel.Children.Add(ListCard(skillGroup, true));
                foreach (var skill in Rows(data, "skills"))
                {
                    var info = Child(Child(data, "skill_info"), Str(skill, "id"));
                    var origin = Str(info, "origin") switch { "builtin" => "기본", "imported" or "installed" => "설치", _ => "직접 작성" };
                    var row = MenuRow(Str(skill, "name"), () => SkillEditor(data, skill));
                    var dock = (DockPanel)row.Content;
                    var title = (TextBlock)dock.Children[1];
                    dock.Children.Remove(title);
                    title.FontWeight = FontWeights.SemiBold;
                    var lines = new StackPanel();
                    lines.Children.Add(title);
                    var meta = Note($"{origin} · 실행 도구 {Arr(info, "tools").Count}개 · 파일 {1 + Rows(skill, "files").Count}개");
                    meta.FontSize = 12;
                    meta.SetResourceReference(ForegroundProperty, "TextMutedBrush");
                    lines.Children.Add(meta);
                    dock.Children.Add(lines);
                    AddListRow(skillGroup, row);
                }
                if (Rows(data, "skills").Count == 0) panel.Children.Add(Note("등록된 스킬이 없습니다."));
            }
            else if (tab == 4)
            {
                panel.Children.Add(MaruiDialog.Button("도구 설치 기록", () => Page("도구 설치 기록", p => Catalog(p, "/proposals", "proposals"))));
                panel.Children.Add(MaruiDialog.Button("승인된 패키지", () => Page("승인된 패키지", p => Catalog(p, "/packages", "items"))));
            }
            else if (tab == 5)
            {
                var report = await _app.Gateway.GetAsync(Library);
                foreach (var issue in Rows(report, "issues")) panel.Children.Add(Note(Str(issue, "message", Str(issue, "name"))));
                panel.Children.Add(MaruiDialog.Button("스킬 최적화", ShowOptimization));
                await Catalog(panel, "/diagnostics", "items");
            }
            else if (tab == 6)
            {
                var report = await _app.Gateway.GetAsync(Library);
                var cfg = Child(report, "configuration");
                var count = Select(panel, "자동 수정 횟수", new[] { "자동 수정 안 함", "1회", "2회", "3회", "4회", "5회" }, Int(cfg, "retries"));
                panel.Children.Add(SaveAction("저장", async () =>
                {
                    await _app.Gateway.PutAsync(Library + "/rules", Obj("revision", cfg["revision"], "edits", Obj(), "retries", count.SelectedIndex));
                    PopPage(); ShowLibraryTab(tab);
                }));
                panel.Children.Add(Note("도구 최초 실행 승인"));
                var selected = Strings(report, "first_use").ToHashSet();
                var switches = new StackPanel();
                panel.Children.Add(switches);
                foreach (var key in Strings(report, "sdk_choices"))
                {
                    var toggle = new CheckBox { Content = key, IsChecked = selected.Contains(key), Style = (Style)FindResource("SettingsSwitch") };
                    switches.Children.Add(toggle);
                    toggle.Click += async (_, _) =>
                    {
                        switches.IsEnabled = false;
                        var next = selected.ToHashSet();
                        if (toggle.IsChecked == true) next.Add(key); else next.Remove(key);
                        try { await _app.Gateway.PutAsync(Library + "/first-use", ToNode(next.ToArray())); selected = next; }
                        catch (Exception ex) { toggle.IsChecked = selected.Contains(key); MaruiDialog.Show(ex.Message); }
                        finally { switches.IsEnabled = true; }
                    };
                }
            }
            else await Catalog(panel, tab == 1 ? "" : tab == 2 ? "/sessions" : "/shares", tab == 1 ? "tools" : "items");
        });
    }

    private void ShowGatewaySdk() => Page("Gateway SDK", async panel =>
    {
        var entries = Rows(await _app.Gateway.GetAsync(Library + "/sdk"), "items").Where(e => Str(e, "kind") == "builtin").ToList();
        string Group(JsonObject row) => Str(row, "name").Split('.') is { Length: >= 3 } parts ? parts[1] : "core";
        var query = Field(panel, "SDK 함수 검색", "");
        string? selected = null;
        var filters = new WrapPanel { Margin = new Thickness(0, 8, 0, 8) };
        panel.Children.Add(filters);
        var list = new StackPanel();
        var choices = new List<(string? Key, Border Pill, Button Button)>();
        foreach (string? key in entries.Select(Group).Distinct().Order().Cast<string?>().Prepend(null))
        {
            var button = MaruiDialog.Button(key ?? "전체", () => { selected = key; Draw(); });
            button.MinHeight = 36;
            var pill = new Border { Child = button, CornerRadius = new CornerRadius(18), Margin = new Thickness(0,0,6,4) };
            choices.Add((key, pill, button));
            filters.Children.Add(pill);
        }
        panel.Children.Add(ListCard(list, true));
        void Draw()
        {
            foreach (var (key, pill, button) in choices)
            {
                pill.SetResourceReference(Border.BackgroundProperty, selected == key ? "PrimaryBrush" : "BgSubtleBrush");
                button.SetResourceReference(ForegroundProperty, selected == key ? "PrimaryContrastBrush" : "TextMainBrush");
                System.Windows.Automation.AutomationProperties.SetItemStatus(button, selected == key ? "선택됨" : "");
            }
            list.Children.Clear();
            foreach (var item in entries.Where(e => (selected == null || Group(e) == selected) &&
                (Str(e, "name") + " " + Str(e, "description") + " " + Str(e, "summary")).Contains(query.Text.Trim(), StringComparison.OrdinalIgnoreCase)))
                AddListRow(list, MenuRow(Str(item, "name"), () => Page(Str(item, "name"), detail =>
                {
                    detail.Children.Add(MakeCard(_app.Theme.Current, "설명", Note(Str(item, "description", Str(item, "summary")))));
                    detail.Children.Add(MakeCard(_app.Theme.Current, "지원 채널", Note(string.Join(" · ", Strings(item, "channels")))));
                    foreach (var (key, label) in new[] { ("scope", "적용 범위"), ("policy", "사용 정책"), ("contract", "호출 규격"), ("examples", "예시") })
                        if (item[key] != null) detail.Children.Add(MakeCard(_app.Theme.Current, label, Note(Str(item, key))));
                    if (item["first_use"] != null) detail.Children.Add(Note(Bool(item, "first_use") ? "최초 실행 확인 대상" : "최초 실행 확인 제외"));
                    return Task.CompletedTask;
                })));
            if (list.Children.Count == 0) list.Children.Add(Note("일치하는 함수가 없습니다."));
        }
        query.TextChanged += (_, _) => Draw();
        Draw();
    });

    private void ReviewTool(JsonObject tool) => Page("소스 보기", async panel =>
    {
        var sid = Str(tool, "session_id");
        var request = Obj("version", tool["version"]);
        if (Bool(tool, "instructions_only")) request["skill_id"] = tool["skill_id"]?.DeepClone();
        else request["tool_id"] = Str(tool, "tool_id", Str(tool, "id"));
        if (sid.Length > 0) request["session_id"] = sid;
        var query = string.Join("&", request.Select(p => p.Key + "=" + Uri.EscapeDataString(p.Value!.ToString())));
        var data = await _app.Gateway.GetAsync(Library + "/source?" + query);
        foreach (var file in Rows(data, "files"))
            panel.Children.Add(new Expander { Header = Str(file, "path"), Content = Note(Str(file, "content")) });
        if (sid.Length == 0) return;
        panel.Children.Add(Note("요청 기능 · " + string.Join(", ", Strings(data, "operations"))));
        panel.Children.Add(Note("패키지 · " + string.Join(", ", Strings(data, "dependencies"))));
        if (Bool(data, "direct")) panel.Children.Add(Note("외부 및 LAN에 직접 통신할 수 있습니다."));
        if (Bool(data, "secrets")) panel.Children.Add(Note("연결된 도구와 패키지가 승인한 계정의 원문을 받습니다."));
        var name = Bool(data, "collision") ? Field(panel, "새 스킬 이름", "", 80) : null;
        panel.Children.Add(SaveAction("라이브러리 등록", async () =>
        {
            if (await ConfirmAsync("스킬 전체를 등록하고 원래 세션에서 이동할까요?", "세션 스킬", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            request["confirm"] = true;
            request["state"] = data["state"]?.DeepClone();
            if (name != null) request["name"] = name.Text.Trim();
            await _app.Gateway.PostAsync(Library + "/sessions", request);
            if (panel.IsLoaded) { PopPage(); RefreshPage(() => ShowLibraryTab(2)); }
        }));
    });

    private void ShareActions(StackPanel detail, JsonObject item, bool admin)
    {
        string path = Library + "/shares?id=" + Uri.EscapeDataString(Str(item, "id")) + "&action=";
        bool approved = Bool(item, "approved");
        if (approved) detail.Children.Add(SaveAction("가져오기 및 검토", async () =>
        {
            var catalog = await _app.Gateway.GetAsync(GatewayClient.SkillsPath);
            var archive = await _app.Gateway.PutAsync(path + "import");
            await InstallSkill(catalog, archive);
        }));
        if (admin) detail.Children.Add(SaveAction("코드와 예제 검토", async () =>
        {
            var result = await _app.Gateway.PutAsync(path + "review");
            Page("코드와 예제 검토", p =>
            {
                p.Children.Add(Note(Str(result, "manifest")));
                foreach (var f in Rows(result, "files")) p.Children.Add(MakeCard(_app.Theme.Current, Str(f, "path"), Note(Str(f, "source"))));
                if (!approved) p.Children.Add(SaveAction("검토한 버전 공개 승인", async () =>
                {
                    if (await ConfirmAsync("이 버전을 모든 키에 공개할까요?", "공개 승인", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                    await _app.Gateway.PutAsync(path + "approve");
                    if (p.IsLoaded) { PopPage(); RefreshPage(() => ShowLibraryTab(3)); }
                }));
                return Task.CompletedTask;
            });
        }));
        if (admin || Bool(item, "mine")) detail.Children.Add(SaveAction(approved ? "공유 중단" : "요청 취소·거절", async () =>
        {
            if (await ConfirmAsync("공유 목록에서 제거할까요?", "공용 도구", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await _app.Gateway.PutAsync(path + "remove");
            if (detail.IsLoaded) RefreshPage(() => ShowLibraryTab(3));
        }));
    }

    private async Task Catalog(StackPanel panel, string suffix, string key)
    {
        var data = await _app.Gateway.GetAsync(Library + suffix);
        var items = Rows(data, key);
        var search = Field(panel, suffix == "/sdk" ? "SDK 함수 검색" : "검색", "", 80);
        string Group(JsonObject row)
        {
            var parts = Str(row, "name").Split('.');
            return suffix == "/sdk" ? parts.Length >= 3 ? parts[1] : "core" : Str(row, "kind", Str(row, "status", "기타"));
        }
        if (suffix == "/sdk") items = items.Where(i => Str(i, "kind") == "builtin").ToList();
        var filters = new StackPanel();
        panel.Children.Add(new Expander { Header = "필터 및 정렬", Content = filters });
        var filter = Select(filters, "분류", new[] { "전체" }.Concat(items.Select(Group).Distinct()));
        var sort = Select(filters, "정렬", new[] { "이름순", "최근 사용순", "사용 빈도순", "최근 설치순" });
        var scope = Select(filters, "채널", new[] { "전체 채널", "일반 대화" });
        var state = Select(filters, "상태", new[] { "전체 상태" }.Concat(items.Select(i => Str(i, "check", Str(i, "status"))).Where(s => s.Length > 0).Distinct()));
        var group = Toggle(filters, "출처별 묶음", false);
        filters.Children.Add(MaruiDialog.Button("필터 및 정렬 초기화", () =>
        {
            search.Clear(); sort.SelectedIndex = scope.SelectedIndex = state.SelectedIndex = filter.SelectedIndex = 0; group.IsChecked = false;
        }));
        var counts = Note("");
        panel.Children.Add(counts);
        var selected = new HashSet<string>();
        if (suffix == "")
        {
            var batch = new Expander { Header = "선택한 도구" };
            var config = new StackPanel();
            batch.Content = config;
            var mode = Select(config, "키 기본값", new[] { "항상 로드", "필요시 사용", "비활성화" });
            config.Children.Add(SaveAction("선택 적용", async () =>
            {
                if (selected.Count == 0 || await ConfirmAsync($"{selected.Count}개 도구의 키 기본값을 변경할까요?", "선택 적용", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                var cfg = Child(data, "configuration");
                var edits = new JsonObject();
                foreach (var id in selected)
                {
                    var rule = Child(Child(cfg, "rules"), id).DeepClone().AsObject();
                    rule["key"] = new[] { "always", "on_demand", "disabled" }[mode.SelectedIndex];
                    edits[id] = rule;
                }
                await _app.Gateway.PutAsync(Library + "/rules", Obj("revision", cfg["revision"], "edits", edits));
                PopPage(); ShowLibraryTab(1);
            }));
            config.Children.Add(SaveAction("검증", async () =>
            {
                var targets = new JsonArray();
                foreach (var item in items.Where(i => selected.Contains(Str(i, "id")) && Str(i, "kind") == "script"))
                    targets.Add(Obj("tool_id", item["id"], "version", item["version"]));
                if (targets.Count == 0) throw new ArgumentException("검증할 스크립트를 선택하세요.");
                if (await ConfirmAsync($"{targets.Count}개 도구를 검증할까요?", "검증", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await _app.Gateway.PostAsync(Library + "/diagnostics", Obj("targets", targets));
                PopPage(); ShowLibraryTab(5);
            }));
            panel.Children.Add(batch);
        }
        var results = new StackPanel();
        panel.Children.Add(results);
        void Draw()
        {
            results.Children.Clear();
            var matches = items.Where(i => filter.SelectedIndex == 0 || Group(i) == filter.SelectedItem?.ToString())
                .Where(i => scope.SelectedIndex == 0 || Bool(i, "general_allowed") || Str(i, "channel") == "general" || Str(i, "kind") == "native")
                .Where(i => state.SelectedIndex == 0 || Str(i, "check", Str(i, "status")) == state.SelectedItem?.ToString())
                .Where(i => (Str(i, "name") + " " + Str(i, "title") + " " + Str(i, "description") + " " + Str(i, "source") + " " + Str(i, "id")).Contains(search.Text.Trim(), StringComparison.OrdinalIgnoreCase))
                .OrderBy(i => group.IsChecked == true ? Str(i, "source", Group(i)) : "")
                .ThenByDescending(i => sort.SelectedIndex switch { 1 => Str(Child(i, "stats"), "last"), 2 => Long(Child(i, "stats"), "calls").ToString("D12"), 3 => Str(i, "updated"), _ => "" })
                .ThenBy(i => Str(i, "name")).ToList();
            counts.Text = $"{matches.Count}개 표시 · 전체 {items.Count}개";
            string? last = null;
            foreach (var row in matches)
            {
                if (group.IsChecked == true && last != Str(row, "source", Group(row))) results.Children.Add(Note(last = Str(row, "source", Group(row))));
                var title = Str(row, "name", Str(row, "title", Str(row, "tool_id", Str(row, "id", "상세 보기"))));
                var detail = new StackPanel();
                var expander = new Expander { Header = title, Content = detail, Margin = new Thickness(0, 5, 0, 5) };
                expander.Expanded += (_, _) =>
                {
                    if (detail.Children.Count > 0) return;
                    detail.Children.Add(Note("기본 정보"));
                    foreach (var (field, label) in new[] { ("description", "설명"), ("source", "출처"), ("version", "버전"), ("title", "대화"), ("channel", "채널"), ("mode", "사용 방식"), ("status", "상태"), ("check", "검증"), ("digest", "패키지 식별값"), ("error", "오류"), ("message", "안내") })
                        if (row[field] != null) detail.Children.Add(Note(label + " · " + Str(row, field)));
                    if (suffix == "/shares") ShareActions(detail, row, Bool(data, "operator"));
                    if (suffix == "/sessions" || suffix == "" && Str(row, "kind") == "script")
                        detail.Children.Add(MaruiDialog.Button(suffix == "" ? "소스 보기" : "소스 확인 및 라이브러리 등록", () => ReviewTool(row)));
                    var id = Str(row, "id", Str(row, "tool_id"));
                    if (suffix == "" && Str(row, "kind") == "script")
                        detail.Children.Add(MaruiDialog.Button("버전 관리", () => ToolHistory(id)));
                    if (suffix == "" && row["execution"] is JsonObject execution)
                    {
                        string[] codes = { "inherit", "auto", "conditional", "ask" };
                        var approval = Select(detail, "도구 실행 승인", new[] { "최초 확인 설정", "자동 승인", "조건부 승인", "수동 승인" },
                            Array.IndexOf(codes, Str(execution, "selected")));
                        detail.Children.Add(SaveAction("승인 방식 변경", async () =>
                        {
                            if (await ConfirmAsync("일반 대화의 실행 승인을 변경할까요? 외부·LAN 통신이 가능합니다.", title, MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                            var request = Pick(execution, "stamp revision activation default");
                            request["tool_id"] = id;
                            request["mode"] = codes[approval.SelectedIndex];
                            await _app.Gateway.PutAsync(Library + "/approval", request);
                            PopPage(); ShowLibraryTab(1);
                        }));
                    }
                    if (suffix == "" && ToolSession.Length > 0 && Str(row, "kind") == "script" && Bool(row, "general_allowed"))
                    {
                        detail.Children.Add(Note("실행"));
                        var arguments = Field(detail, "입력값 (JSON)", "{}", 32000);
                        var requestId = Uid();
                        arguments.TextChanged += (_, _) => requestId = Uid();
                        detail.Children.Add(SaveAction("현재 대화에서 실행", async () =>
                        {
                            var inputs = JsonNode.Parse(arguments.Text)?.AsObject() ?? throw new ArgumentException("JSON 객체를 입력하세요.");
                            if (await ConfirmAsync(title + "\n" + inputs + "\n현재 대화에서 이 도구를 실행할까요?", "실행", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                            await MaruiDialog.InvokeAsync(Host, _app.Gateway, $"{GatewayClient.SessionsPath}/{ToolSession}/tool-jobs",
                                Obj("tool_id", id, "version", row["version"], "arguments", inputs, "request_id", requestId));
                            Close();
                            ToolStarted?.Invoke(ToolSession);
                        }));
                    }
                    if (suffix == "" && Bool(row, "configurable"))
                    {
                        var cfg = Child(data, "configuration");
                        var rule = Child(Child(cfg, "rules"), id).DeepClone().AsObject();
                        string[] modes = { "always", "on_demand", "disabled" };
                        detail.Children.Add(Note("사용 설정"));
                        var mode = Select(detail, "키 기본값", new[] { "항상 로드", "필요시 사용", "비활성화" }, Array.IndexOf(modes, Str(rule, "key", "always")));
                        detail.Children.Add(SaveAction("저장", async () =>
                        {
                            rule["key"] = modes[mode.SelectedIndex];
                            await _app.Gateway.PutAsync(Library + "/rules", Obj("revision", cfg["revision"], "edits", Obj(id, rule)));
                            PopPage(); ShowLibraryTab(1);
                        }));
                    }
                };
                var line = new DockPanel();
                if (suffix == "" && Bool(row, "configurable"))
                {
                    var id = Str(row, "id");
                    var pick = new CheckBox { IsChecked = selected.Contains(id), ToolTip = title + " 선택", VerticalAlignment = VerticalAlignment.Center };
                    pick.Click += (_, _) => { if (pick.IsChecked == true) selected.Add(id); else selected.Remove(id); };
                    line.Children.Add(pick);
                }
                line.Children.Add(expander);
                results.Children.Add(line);
            }
            if (results.Children.Count == 0) results.Children.Add(Note("일치하는 항목이 없습니다."));
        }
        foreach (var combo in new[] { filter, sort, scope, state }) combo.SelectionChanged += (_, _) => Draw();
        group.Checked += (_, _) => Draw();
        group.Unchecked += (_, _) => Draw();
        search.TextChanged += (_, _) => Draw();
        Draw();
    }

    private void ShowOptimization() => Page("스킬 최적화", async panel =>
    {
        const string path = Library + "/optimization";
        var snapshot = await _app.Gateway.GetAsync(path);
        var policy = Child(snapshot, "policy");
        var form = new StackPanel();
        panel.Children.Add(form);
        var options = new Dictionary<string, CheckBox>();
        foreach (var (key, label) in new[] { ("weekly", "매주 일요일 오전 4시 실행 (한국 시간)"), ("load", "채널별 자동 로드 조정"),
            ("diagnostics", "격리 검증 시작"), ("review", "미사용·중복 도구 검토"), ("environments", "미사용 환경 정리"),
            ("versions", "이전 버전 정리"), ("trash", "휴지통 7일 후 영구 삭제") })
        {
            var check = new CheckBox { Content = label, IsChecked = Bool(policy, key), Style = (Style)FindResource("SettingsSwitch") };
            form.Children.Add(check);
            options.Add(key, check);
        }
        panel.Children.Add(Note("다음 실행 · " + Str(snapshot, "next_run", "예약 없음")));
        panel.Children.Add(Note("최근 실행 · " + Str(Child(snapshot, "last"), "status", "없음")));
        panel.Children.Add(SaveAction("설정 저장", async () =>
        {
            var next = new JsonObject();
            foreach (var pair in options) next[pair.Key] = pair.Value.IsChecked == true;
            await _app.Gateway.PutAsync(path, next);
            PopPage(); ShowOptimization();
        }));
        var id = Guid.NewGuid().ToString("D");
        panel.Children.Add(SaveAction("지금 실행", async () =>
        {
            if (options.Any(p => p.Value.IsChecked != Bool(policy, p.Key))) throw new InvalidOperationException("변경한 설정을 먼저 저장하세요.");
            if (await ConfirmAsync("저장된 정리 설정으로 최적화를 실행할까요?", "스킬 최적화", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await _app.Gateway.PostAsync(path, Obj("request_id", id));
            PopPage(); ShowOptimization();
        }));
    });

    private void ToolHistory(string id) => Page("버전 관리", async panel =>
    {
        var data = await _app.Gateway.GetAsync(Library + "/history?tool_id=" + Uri.EscapeDataString(id));
        foreach (var row in Rows(data, "items"))
        {
            var version = Str(row, "version");
            panel.Children.Add(Note(version + " · " + Str(row, "changed_at") + " · " + Str(row, "reason")));
            panel.Children.Add(Note("변경 파일 · " + string.Join(", ", Strings(row, "changed_files"))));
            if (!string.IsNullOrEmpty(Str(row, "blocked"))) { panel.Children.Add(Note("복원할 수 없는 버전입니다.")); continue; }
            panel.Children.Add(SaveAction("복원", async () =>
            {
                if (await ConfirmAsync("선택한 버전으로 복원할까요?", "복원", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await _app.Gateway.PostAsync(Library + "/restore", Obj("tool_id", id, "state", data["state"], "version", version));
                PopPage(); PopPage(); ShowLibraryTab(1);
            }));
        }
    });

    private async Task ImportSkill(JsonObject catalog, bool zip)
    {
        JsonObject request;
        if (zip)
        {
            var picker = new Microsoft.Win32.OpenFileDialog { Filter = "ZIP|*.zip" };
            if (picker.ShowDialog(Host) != true) return;
            if (new FileInfo(picker.FileName).Length > 600000) throw new IOException("ZIP 크기를 확인하세요.");
            request = Obj("source", "zip", "name", Path.GetFileName(picker.FileName),
                "archive", Convert.ToBase64String(await File.ReadAllBytesAsync(picker.FileName)));
        }
        else
        {
            var folder = MediaHelper.PickFolder("가져올 스킬 폴더 선택");
            if (string.IsNullOrEmpty(folder)) return;
            request = Obj("source", "folder", "name", Path.GetFileName(folder), "files", MediaHelper.ReadSkillFolderFiles(folder));
        }
        await InstallSkill(catalog, request);
    }

    private async Task InstallSkill(JsonObject catalog, JsonObject request)
    {
        var preview = await _app.Gateway.PostAsync(GatewayClient.SkillsPath, request);
        var match = Rows(catalog, "skills").FindIndex(s => Str(s, "name") == Str(preview, "name"));
        var files = string.Join("\n", Rows(preview, "files").Select(f => Str(f, "path")));
        var warning = match < 0 ? "설치할까요?" : "같은 이름의 스킬과 실행 설정을 교체하고 수정 승인을 초기화할까요?";
        if (await ConfirmAsync(Str(preview, "name") + "\n" + Str(preview, "content") + "\n" + files + "\n" + warning,
            "스킬 검토", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
        var skills = catalog["skills"]!.DeepClone().AsArray();
        if (match < 0) { match = skills.Count; skills.Add(preview); }
        else { preview["id"] = skills[match]!["id"]?.DeepClone(); skills[match] = preview; }
        await _app.Gateway.PutAsync(GatewayClient.SkillsPath, Obj("revision", catalog["revision"], "skills", skills,
            "imported_index", match, "install_request", Guid.NewGuid().ToString("D")));
        PopPage(); ShowSkillLibrary();
    }

    private void SkillEditor(JsonObject catalog, JsonObject? existing) => Page(existing is null ? "새 스킬 작성" : Str(existing, "name"), panel =>
    {
        var skill = existing?.DeepClone().AsObject() ?? Obj("files", new JsonArray());
        var name = Field(panel, "스킬 이름", Str(skill, "name"), 80);
        if (skill["files"] is null) skill["files"] = new JsonArray();
        var files = skill["files"]!.AsArray();
        Button DetailRow(string title, Action open)
        {
            var row = MenuRow(title, open);
            row.Padding = new Thickness(0, 4, 8, 4);
            var arrow = (TextBlock)((DockPanel)row.Content).Children[0];
            arrow.VerticalAlignment = VerticalAlignment.Center;
            arrow.Margin = new Thickness(12, 0, 0, 0);
            arrow.SetResourceReference(ForegroundProperty, "TextMutedBrush");
            return row;
        }
        var heading = Note("파일");
        heading.FontWeight = FontWeights.SemiBold;
        panel.Children.Add(heading);
        var tree = new StackPanel();
        panel.Children.Add(tree);
        void Draw()
        {
            tree.Children.Clear();
            void FileEntry(JsonObject entry, string path)
            {
                tree.Children.Add(DetailRow(path, () =>
                {
                    var view = new StackPanel { Margin = new Thickness(16) };
                    var header = new DockPanel();
                    view.Children.Add(header);
                    if (entry != skill)
                    {
                        var del = MaruiDialog.Button("파일 삭제", () => { files.Remove(entry); PopPage(); Draw(); });
                        del.SetResourceReference(ForegroundProperty, "DangerBrush");
                        DockPanel.SetDock(del, Dock.Right);
                        header.Children.Add(del);
                        var rename = IconAction("edit", "파일 이름 변경", () =>
                        {
                            var form = new StackPanel();
                            var value = Field(form, "파일 경로", path, 180);
                            var editor = FormHost(form, out var actions);
                            actions.Children.Add(MaruiDialog.Button("취소", PopPage));
                            actions.Children.Add(MaruiDialog.Button("변경", () =>
                            {
                                var next = value.Text.Trim();
                                if (next.Length == 0 || next == "SKILL.md" || files.Any(f => Str(f, "path") == next)) return;
                                entry["path"] = next; PopPage(); PopPage(); Draw();
                            }));
                            PushPage("파일 이름 변경", editor);
                        });
                        DockPanel.SetDock(rename, Dock.Right);
                        header.Children.Add(rename);
                    }
                    if (Str(entry, "encoding") == "base64")
                    {
                        view.Children.Add(MaruiDialog.Button("파일 다운로드", () =>
                        {
                            var dest = MediaHelper.PickSaveFile(Path.GetFileName(path));
                            if (!string.IsNullOrEmpty(dest))
                                try { File.WriteAllBytes(dest, Convert.FromBase64String(Str(entry, "content"))); }
                                catch (Exception ex) { MaruiDialog.Show(ex.Message); }
                        }));
                    }
                    else
                    {
                        var preview = new MarkdownView(_app.Theme);
                        preview.Render(Str(entry, "content"));
                        var edit = IconAction("edit", "문서 편집", () => _ = EditDocument(path, Str(entry, "content"), text =>
                        {
                            entry["content"] = text;
                            preview.Render(text);
                            return Task.CompletedTask;
                        }));
                        DockPanel.SetDock(edit, Dock.Right);
                        header.Children.Add(edit);
                        view.Children.Add(preview);
                    }
                    header.Children.Add(Note(path));
                    PushPage(path, new ScrollViewer { Content = view, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
                }));
            }
            FileEntry(skill, "SKILL.md");
            foreach (var entry in files.OfType<JsonObject>()) FileEntry(entry, Str(entry, "path"));
        }
        Draw();
        panel.Children.Add(DetailRow("+ 파일 추가", () =>
        {
            var path = new TextBox { MaxLength = 180, ToolTip = "파일 경로" };
            var editor = FormHost(path, out var actions);
            actions.Children.Add(MaruiDialog.Button("취소", PopPage));
            actions.Children.Add(MaruiDialog.Button("추가", () =>
            {
                var text = path.Text.Trim();
                if (text.Length == 0 || text == "SKILL.md" || files.Any(f => Str(f, "path") == text)) return;
                files.Add(Obj("path", text, "content", ""));
                PopPage(); Draw();
            }));
            PushPage("파일 추가", editor);
        }));
        async Task Save(bool delete)
        {
            var all = catalog["skills"]!.DeepClone().AsArray();
            int index = existing is null ? -1 : Rows(catalog, "skills").FindIndex(s => Str(s, "id") == Str(existing, "id"));
            skill["name"] = name.Text.Trim();
            if (delete)
            {
                if (await ConfirmAsync("이 스킬을 삭제할까요?", "스킬 삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                all.RemoveAt(index);
            }
            else if (index < 0) all.Add(skill.DeepClone());
            else all[index] = skill.DeepClone();
            await _app.Gateway.PutAsync(GatewayClient.SkillsPath, Obj("revision", catalog["revision"], "skills", all));
            PopPage(); PopPage(); ShowSkillLibrary();
        }
        Button Export(string label, bool backup)
        {
            Button row = null!;
            row = DetailRow(label, async () =>
            {
                var dest = MediaHelper.PickSaveFile(Str(existing, "name") + (backup ? "-backup.zip" : ".zip"));
                if (string.IsNullOrEmpty(dest)) return;
                row.IsEnabled = false;
                try
                {
                    await _app.Gateway.DownloadToFileAsync(
                        $"/v1/skills/export?skill_id={Uri.EscapeDataString(Str(existing, "id"))}&revision={Long(catalog, "revision")}&backup={(backup ? "true" : "false")}", dest);
                }
                catch (Exception ex) { MaruiDialog.Show("내보내기 실패: " + ex.Message); }
                finally { row.IsEnabled = true; }
            });
            row.ToolTip = "서버에 저장된 버전을 내보냅니다.";
            return row;
        }
        if (existing is not null)
        {
            panel.Children.Add(Export("표준 ZIP 내보내기", false));
            panel.Children.Add(Export("마루이 백업", true));
            var delete = SaveAction("스킬 삭제", () => Save(true));
            delete.SetResourceReference(ForegroundProperty, "DangerBrush");
            Footer(panel).Children.Add(delete);
        }
        Footer(panel).Children.Add(SaveAction("스킬 저장", () => Save(false)));
        return Task.CompletedTask;
    });
}
