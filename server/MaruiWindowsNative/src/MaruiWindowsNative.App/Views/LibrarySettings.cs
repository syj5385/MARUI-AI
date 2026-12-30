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
            var tabs = new WrapPanel();
            for (int i = 0; i < names.Length; ++i)
            {
                int next = i;
                var button = MaruiDialog.Button(names[i], () => { PopPage(); ShowLibraryTab(next); });
                if (next == tab) button.FontWeight = FontWeights.Bold;
                tabs.Children.Add(button);
            }
            panel.Children.Add(tabs);
            if (tab == 0)
            {
                var data = await _app.Gateway.GetAsync(GatewayClient.SkillsPath);
                var actions = new WrapPanel();
                actions.Children.Add(MaruiDialog.Button("새 스킬 작성", () => SkillEditor(data, null)));
                actions.Children.Add(SaveAction("폴더에서 가져오기", () => ImportSkill(data, false)));
                actions.Children.Add(SaveAction("ZIP에서 가져오기", () => ImportSkill(data, true)));
                panel.Children.Add(actions);
                foreach (var skill in Rows(data, "skills"))
                {
                    var info = Child(Child(data, "skill_info"), Str(skill, "id"));
                    panel.Children.Add(MakeCard(_app.Theme.Current, Str(skill, "name"), Note(Str(info, "description")),
                        MaruiDialog.Button("상세 보기", () => SkillEditor(data, skill))));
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
                    var toggle = new CheckBox { Content = key, IsChecked = selected.Contains(key), Style = (Style)FindResource("ToggleSwitchStyle") };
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

    private void ShowGatewaySdk() => Page("Gateway SDK", p => Catalog(p, "/sdk", "items"));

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
        var filter = Select(panel, "", new[] { "전체" }.Concat(items.Select(Group).Distinct()));
        var selected = new HashSet<string>();
        if (suffix == "")
        {
            var batch = new Expander { Header = "선택한 도구" };
            var config = new StackPanel();
            batch.Content = config;
            var mode = Select(config, "키 기본값", new[] { "항상 로드", "필요시 사용", "비활성화" });
            config.Children.Add(SaveAction("선택 적용", async () =>
            {
                if (selected.Count == 0 || MaruiDialog.Show($"{selected.Count}개 도구의 키 기본값을 변경할까요?", "선택 적용", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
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
                if (MaruiDialog.Show($"{targets.Count}개 도구를 검증할까요?", "검증", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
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
            foreach (var row in items.Where(i => filter.SelectedIndex == 0 || Group(i) == filter.SelectedItem?.ToString())
                .Where(i => i.ToString().Contains(search.Text.Trim(), StringComparison.OrdinalIgnoreCase)).OrderBy(i => Str(i, "name")))
            {
                var title = Str(row, "name", Str(row, "title", Str(row, "tool_id", Str(row, "id", "상세 보기"))));
                var detail = new StackPanel();
                var expander = new Expander { Header = title, Content = detail, Margin = new Thickness(0, 5, 0, 5) };
                expander.Expanded += (_, _) =>
                {
                    if (detail.Children.Count > 0) return;
                    foreach (var field in row.Where(p => p.Key != "name" && p.Value is not null))
                        detail.Children.Add(Note(field.Key + " · " + Str(row, field.Key)));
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
                            if (MaruiDialog.Show("일반 대화의 실행 승인을 변경할까요? 외부·LAN 통신이 가능합니다.", title, MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                            var request = Pick(execution, "stamp revision activation default");
                            request["tool_id"] = id;
                            request["mode"] = codes[approval.SelectedIndex];
                            await _app.Gateway.PutAsync(Library + "/approval", request);
                            PopPage(); ShowLibraryTab(1);
                        }));
                    }
                    if (suffix == "" && ToolSession.Length > 0 && Str(row, "kind") == "script" && Bool(row, "general_allowed"))
                    {
                        var arguments = Field(detail, "입력값 (JSON)", "{}", 32000);
                        var requestId = Uid();
                        arguments.TextChanged += (_, _) => requestId = Uid();
                        detail.Children.Add(SaveAction("현재 대화에서 실행", async () =>
                        {
                            var inputs = JsonNode.Parse(arguments.Text)?.AsObject() ?? throw new ArgumentException("JSON 객체를 입력하세요.");
                            if (MaruiDialog.Show(title + "\n" + inputs + "\n현재 대화에서 이 도구를 실행할까요?", "실행", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                            await MaruiDialog.InvokeAsync(this, _app.Gateway, $"{GatewayClient.SessionsPath}/{ToolSession}/tool-jobs",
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
        filter.SelectionChanged += (_, _) => Draw();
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
            var check = new CheckBox { Content = label, IsChecked = Bool(policy, key), Style = (Style)FindResource("ToggleSwitchStyle") };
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
            if (MaruiDialog.Show("저장된 정리 설정으로 최적화를 실행할까요?", "스킬 최적화", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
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
            panel.Children.Add(Note(row.ToString()));
            panel.Children.Add(SaveAction("복원", async () =>
            {
                if (MaruiDialog.Show("선택한 버전으로 복원할까요?", "복원", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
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
            if (picker.ShowDialog(this) != true) return;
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
        var preview = await _app.Gateway.PostAsync(GatewayClient.SkillsPath, request);
        var match = Rows(catalog, "skills").FindIndex(s => Str(s, "name") == Str(preview, "name"));
        var files = string.Join("\n", Rows(preview, "files").Select(f => Str(f, "path")));
        var warning = match < 0 ? "설치할까요?" : "같은 이름의 스킬과 실행 설정을 교체하고 수정 승인을 초기화할까요?";
        if (MaruiDialog.Show(Str(preview, "name") + "\n" + Str(preview, "content") + "\n" + files + "\n" + warning,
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
        var tree = new StackPanel();
        panel.Children.Add(tree);
        void Draw()
        {
            tree.Children.Clear();
            void FileEntry(JsonObject entry, string path)
            {
                var row = new DockPanel();
                if (entry != skill)
                {
                    var del = MaruiDialog.Button("삭제", () => { files.Remove(entry); Draw(); });
                    DockPanel.SetDock(del, Dock.Right);
                    row.Children.Add(del);
                }
                row.Children.Add(MaruiDialog.Button(path, () =>
                {
                    if (Str(entry, "encoding") == "base64")
                    {
                        var dest = MediaHelper.PickSaveFile(Path.GetFileName(path));
                        if (!string.IsNullOrEmpty(dest))
                            try { File.WriteAllBytes(dest, Convert.FromBase64String(Str(entry, "content"))); }
                            catch (Exception ex) { MaruiDialog.Show(ex.Message); }
                        return;
                    }
                    new MarkdownEditorWindow(_app.Theme, path, Str(entry, "content"),
                        text => { entry["content"] = text; return Task.CompletedTask; }) { Owner = this }.ShowDialog();
                }));
                tree.Children.Add(row);
            }
            FileEntry(skill, "SKILL.md");
            foreach (var entry in files.OfType<JsonObject>()) FileEntry(entry, Str(entry, "path"));
        }
        Draw();
        panel.Children.Add(MaruiDialog.Button("파일 추가", () =>
        {
            var path = new TextBox { MaxLength = 180, ToolTip = "파일 경로" };
            var dialog = MaruiDialog.Create(this, "파일 추가", path, out var actions);
            actions.Children.Add(MaruiDialog.Button("취소", dialog.Close));
            actions.Children.Add(MaruiDialog.Button("추가", () =>
            {
                var text = path.Text.Trim();
                if (text.Length == 0 || text == "SKILL.md" || files.Any(f => Str(f, "path") == text)) return;
                files.Add(Obj("path", text, "content", ""));
                dialog.Close(); Draw();
            }));
            dialog.ShowDialog();
        }));
        async Task Save(bool delete)
        {
            var all = catalog["skills"]!.DeepClone().AsArray();
            int index = existing is null ? -1 : Rows(catalog, "skills").FindIndex(s => Str(s, "id") == Str(existing, "id"));
            skill["name"] = name.Text.Trim();
            if (delete)
            {
                if (MaruiDialog.Show("이 스킬을 삭제할까요?", "스킬 삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                all.RemoveAt(index);
            }
            else if (index < 0) all.Add(skill.DeepClone());
            else all[index] = skill.DeepClone();
            await _app.Gateway.PutAsync(GatewayClient.SkillsPath, Obj("revision", catalog["revision"], "skills", all));
            PopPage(); PopPage(); ShowSkillLibrary();
        }
        panel.Children.Add(Note("파일 편집을 마친 뒤 이 화면에서 저장하면 서버에 반영됩니다."));
        if (existing is not null)
        {
            panel.Children.Add(SaveAction("내보내기", async () =>
            {
                var dest = MediaHelper.PickSaveFile(Str(existing, "name") + ".zip");
                if (!string.IsNullOrEmpty(dest)) await _app.Gateway.DownloadToFileAsync(
                    $"/v1/skills/export?skill_id={Uri.EscapeDataString(Str(existing, "id"))}&revision={Long(catalog, "revision")}&backup=false", dest);
            }));
            panel.Children.Add(SaveAction("삭제", () => Save(true)));
        }
        panel.Children.Add(SaveAction("저장", () => Save(false)));
        return Task.CompletedTask;
    });
}
