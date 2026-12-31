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
    private const string Runner = GatewayClient.RunnerPath;

    public event Action<LocalAttachment>? AttachRequested;

    private void ShowTaskRunner() => Section("Task Runner",
        ("상태 보기", RunnerStatus),
        ("파일 탐색기", () => RunnerChannel(false)),
        ("폴더별 용량", () => RunnerChannel(true)));

    private void RunnerChannel(bool usage) => Page(usage ? "폴더별 용량" : "파일 탐색기", panel =>
    {
        panel.Children.Add(Note("접속 채널"));
        panel.Children.Add(MenuRow("일반 대화", () =>
        {
            if (!usage) { RunnerFiles("", false); return; }
            Page("폴더별 용량", async p =>
            {
                var data = await _app.Gateway.PostAsync(Runner + "files", Obj("action", "usage", "channel", "general"));
                var groups = Child(data, "groups");
                foreach (var pair in groups.OrderByDescending(g => Long(groups, g.Key)))
                {
                    var trash = pair.Key == ".marui-trash";
                    var title = trash ? "휴지통" : pair.Key == "projects" ? "프로젝트" : pair.Key;
                    p.Children.Add(MenuRow(title + " · " + FormatBytes(Long(groups, pair.Key)), () => RunnerFiles(trash ? "" : pair.Key, trash)));
                }
                p.Children.Add(MenuRow("최상위 파일 · " + FormatBytes(Long(data, "other")), () => RunnerFiles("", false)));
            });
        }));
        return Task.CompletedTask;
    });

    private void RunnerStatus() => Page("상태 보기", async panel =>
    {
        var cfg = await _app.Gateway.GetAsync(Runner + "channels");
        var connected = Bool(Child(cfg, "channels"), "general");
        var toggle = new CheckBox
        {
            Style = (Style)FindResource("SettingsSwitch"),
            Content = connected ? "● 연결 켜짐" : "○ 연결 꺼짐",
            Foreground = ThemeManager.ToBrush(connected ? _app.Theme.Current.Primary : _app.Theme.Current.TextMuted),
            IsChecked = connected,
            IsEnabled = Bool(cfg, "enabled")
        };
        toggle.Click += async (_, _) =>
        {
            toggle.IsEnabled = false;
            try
            {
                await _app.Gateway.PutAsync(Runner + "general", Obj("connected", toggle.IsChecked == true));
                if (panel.IsLoaded) RefreshPage(RunnerStatus);
            }
            catch (Exception e) { toggle.IsChecked = connected; MaruiDialog.Show(e.Message); }
            finally { toggle.IsEnabled = true; }
        };
        var theme = _app.Theme.Current;
        System.Windows.Automation.AutomationProperties.SetName(toggle, "일반 대화 연결");
        var connection = new StackPanel();
        connection.Children.Add(Note("일반 대화"));
        connection.Children.Add(toggle);
        panel.Children.Add(ListCard(connection));
        var warning = Note("연결하면 Plan 승인 전에도 셸 명령과 파일 변경을 별도 확인 없이 실행할 수 있습니다.");
        warning.FontSize = 13;
        panel.Children.Add(warning);
        if (!Bool(cfg, "enabled") || !connected)
        {
            panel.Children.Add(Note(Bool(cfg, "enabled") ? "연결하면 저장공간이 표시됩니다." : "키 설정에서 Ubuntu Runner 사용을 허용해 주세요."));
            return;
        }
        var data = await _app.Gateway.GetAsync(Runner + "storage");
        var capacity = Child(data, "capacity");
        long total = Long(capacity, "total"), used = Long(capacity, "used"), free = Long(capacity, "free");
        static string DiskSize(long bytes) => FormatBytes(bytes).Replace(" KB"," KiB").Replace(" MB"," MiB").Replace(" GB"," GiB");
        double ratio = total > 0 ? Math.Clamp((double)used / total, 0, 1) : 0;
        var disk = new StackPanel { Margin = new Thickness(2,0,2,0) };
        var header = new DockPanel();
        var totalLabel = Note("총 " + DiskSize(total));
        totalLabel.VerticalAlignment = VerticalAlignment.Center;
        DockPanel.SetDock(totalLabel,Dock.Right);
        header.Children.Add(totalLabel);
        var percent = Note(total > 0 ? $"{100 * ratio:0.#}%" : "사용량 미확인");
        percent.FontSize = 30;
        header.Children.Add(percent);
        disk.Children.Add(header);
        var fill = new Border { Height=13, CornerRadius=new CornerRadius(7), Background=ThemeManager.ToBrush(theme.Primary),
            Width=0, HorizontalAlignment=HorizontalAlignment.Left };
        var track = new Border { Child=fill, Background=ThemeManager.ToBrush(theme.BgSubtle),
            CornerRadius=new CornerRadius(7), Margin=new Thickness(0,5,0,6) };
        track.SizeChanged += (_,_) => fill.Width = track.ActualWidth * ratio;
        disk.Children.Add(track);
        var stats = new System.Windows.Controls.Primitives.UniformGrid { Columns=2 };
        foreach (var (name, bytes, color) in new[]{("사용 중",used,theme.Primary),("사용 가능",free,theme.Border)})
        {
            var column = new StackPanel();
            var line = new StackPanel { Orientation = Orientation.Horizontal };
            line.Children.Add(new Border { Width=10,Height=10,CornerRadius=new CornerRadius(5),
                Background=ThemeManager.ToBrush(color), Margin=new Thickness(0,0,5,0) });
            line.Children.Add(Note(name));
            column.Children.Add(line);
            column.Children.Add(Note(DiskSize(bytes)));
            stats.Children.Add(column);
        }
        disk.Children.Add(stats);
        var reserved = Note($"시스템 예약 공간 {DiskSize(Math.Max(0, total-used-free))} 제외");
        reserved.FontSize = 13;
        reserved.Margin = new Thickness(0,2,0,1);
        warning.Margin = new Thickness(0,2,0,1);
        disk.Children.Add(reserved);
        panel.Children.Insert(0,ListCard(disk));
        var time = new DockPanel();
        var reload = IconAction("reload","새로고침",()=>RefreshPage(RunnerStatus));
        DockPanel.SetDock(reload,Dock.Right);
        time.Children.Add(reload);
        time.Children.Add(Note($"{DateTime.Now:HH:mm:ss} 기준"));
        panel.Children.Add(time);
        var tools = new System.Windows.Controls.Primitives.UniformGrid { Columns=3 };
        var footer = (WrapPanel)Footer(panel);
        footer.HorizontalAlignment = HorizontalAlignment.Stretch;
        footer.SizeChanged += (_,_) => tools.Width = footer.ActualWidth;
        footer.Children.Add(tools);
        void AddTool(Button button, bool danger)
        {
            var color = ThemeManager.ToBrush(danger ? theme.Danger : theme.Border);
            if (danger) button.Foreground = color;
            button.MinHeight = 42;
            tools.Children.Add(new Border { BorderBrush=color,BorderThickness=new Thickness(1),CornerRadius=new CornerRadius(14),
                Child=button,Margin=new Thickness(3) });
        }
        AddTool(MaruiDialog.Button("파일 관리", () => RunnerFiles("", false)),false);
        if (!Bool(data, "manage")) { tools.Columns=1; return; }
        foreach (var mode in new[] { "empty", "reset" })
        {
            var title = mode == "empty" ? "워크스페이스 비우기" : "러너 완전 초기화";
            AddTool(SaveAction(mode == "empty" ? "비우기" : "완전 초기화", async () =>
            {
                var request = Obj("channel", "general", "mode", mode);
                var snapshot = await _app.Gateway.PostAsync(Runner + "maintenance", request);
                var form = new StackPanel();
                var editor = FormHost(form, out var buttons);
                var phrase = mode == "empty" ? "비우기" : "완전 초기화";
                form.Children.Add(Note($"파일 {Int(snapshot, "count")}개 · {FormatBytes(Long(snapshot, "bytes"))} · 예약 {Int(snapshot, "schedules")}개"));
                form.Children.Add(Note(mode == "reset" ? "러너 데이터를 복구할 수 없습니다. 연결된 예약이 보류됩니다." : "정리 가능한 항목을 휴지통으로 이동합니다."));
                var text = Field(form, $"계속하려면 ‘{phrase}’ 입력", "");
                buttons.Children.Add(MaruiDialog.Button("취소", PopPage));
                buttons.Children.Add(SaveAction(title, async () =>
                {
                    if (text.Text != phrase || snapshot["ticket"] is null) throw new ArgumentException("확인 문구를 확인하세요.");
                    request["ticket"] = snapshot["ticket"]!.DeepClone();
                    request["confirm"] = text.Text;
                    await _app.Gateway.PostAsync(Runner + "maintenance", request);
                    if (editor.IsLoaded) { PopPage(); RefreshPage(RunnerStatus); }
                }));
                if (panel.IsLoaded) PushPage(title, editor);
            }),true);
        }
    });

    private void RunnerFiles(string path, bool trash, int offset = 0, string query = "", int order = 0) => Page(trash ? "휴지통" : "/workspace/" + path, async panel =>
    {
        var url = Runner + "files";
        string[] sorts = { "name", "size", "modified" };
        var filter = Field(panel, "현재 폴더에서 검색", query);
        var sort = Select(panel, "정렬", new[] { "이름순", "큰 파일순", "최근 수정순" }, order);
        var toolbar = new WrapPanel();
        panel.Children.Add(toolbar);
        void Reload(int skip = 0) => RefreshPage(() => RunnerFiles(path, trash, skip, filter.Text, sort.SelectedIndex));
        toolbar.Children.Add(MaruiDialog.Button("검색", () => Reload()));
        toolbar.Children.Add(MaruiDialog.Button("새로고침", () => Reload(offset)));
        if (!trash) toolbar.Children.Add(MaruiDialog.Button("휴지통", () => RunnerFiles("", true)));
        if (path.Length > 0) toolbar.Children.Add(MaruiDialog.Button("상위 폴더", () => RunnerFiles(path.Contains('/') ? path[..path.LastIndexOf('/')] : "", false)));
        var data = await _app.Gateway.GetAsync($"{url}?channel=general&sort={sorts[order]}&q={Uri.EscapeDataString(query)}&path={Uri.EscapeDataString(path)}&offset={offset}&trash={(trash ? "true" : "false")}");
        var files = Rows(data, "files");
        string Join(string name) => path.Length == 0 ? name : path + "/" + name;
        var chosen = new List<JsonObject>();
        var batch = new WrapPanel();
        panel.Children.Add(batch);
        if (Bool(data, "manage"))
        {
            if (!trash)
            {
                toolbar.Children.Add(MaruiDialog.Button("폴더 생성", () => Target("폴더 생성", "", target =>
                    _app.Gateway.PostAsync(url, Obj("channel", "general", "action", "mkdir", "target", Join(target))))));
                toolbar.Children.Add(SaveAction("파일 업로드", async () =>
                {
                    foreach (var local in MediaHelper.PickFiles(false))
                    {
                        if (new FileInfo(local).Length > 16777216) throw new IOException("파일당 16 MiB까지 올릴 수 있습니다.");
                        var bytes = await File.ReadAllBytesAsync(local);
                        await _app.Gateway.PostAsync(Runner + "upload", Obj("channel", "general", "action", "upload",
                            "target", Join(Path.GetFileName(local)), "content", Convert.ToBase64String(bytes)));
                    }
                    if (panel.IsLoaded) Reload();
                }));
            }
            foreach (var op in trash ? new[] { "restore", "purge" } : new[] { "copy", "move", "zip", "trash" })
            {
                var label = op switch { "copy" => "복사", "move" => "이동", "zip" => "ZIP 압축", "restore" => "복원", "purge" => "영구 삭제", _ => "삭제" };
                batch.Children.Add(SaveAction(label, async () =>
                {
                    var entries = chosen.ToArray();
                    if (entries.Length == 0) throw new ArgumentException("파일을 선택하세요.");
                    if (op == "zip")
                    {
                        Target(label, Join("archive.zip"), to => _app.Gateway.PostAsync(url, Obj("channel", "general", "action", "zip", "items", new JsonArray(entries.Select(e => e.DeepClone()).ToArray()), "target", to)));
                        return;
                    }
                    var details = new List<JsonObject>();
                    foreach (var entry in entries)
                    {
                        var check = await _app.Gateway.PostAsync(url, Obj("channel", "general", "action", "inspect", "item", entry));
                        if ((op is "move" or "trash") && check["schedules"] is JsonArray { Count: > 0 }) throw new IOException("연결된 예약을 먼저 확인하세요.");
                        details.Add(check);
                    }
                    if (!panel.IsLoaded) return;
                    var form = new StackPanel();
                    var view = FormHost(form, out var actions);
                    for (var i = 0; i < entries.Length; i++)
                        form.Children.Add(Note($"{Str(entries[i], "path")} · {FormatBytes(Long(details[i], "bytes"))} · 프로젝트 연결 {Int(details[i], "links")}개"));
                    var folder = op is "copy" or "move" ? Field(form, "목적지 폴더 (빈칸은 /workspace)", path) : null;
                    if (op is "move" or "trash") form.Children.Add(Note("경로가 변경되면 연결된 프로젝트의 대화 연결이 해제됩니다."));
                    if (op == "purge") form.Children.Add(Note("영구 삭제한 파일은 복구할 수 없습니다."));
                    actions.Children.Add(MaruiDialog.Button("취소", PopPage));
                    actions.Children.Add(SaveAction(label, async () =>
                    {
                        for (int i = 0; i < entries.Length; i++)
                        {
                            var entry = entries[i];
                            if (!chosen.Contains(entry)) continue;
                            var args = Obj("channel", "general", "action", op, "item", entry, "tree", details[i]["tree"], "unlink", true);
                            if (op == "purge") args["confirm"] = "permanent";
                            if (op == "restore") args["target"] = Str(entry, "path");
                            if (folder != null) args["target"] = (folder.Text.Trim('/').Length == 0 ? "" : folder.Text.Trim('/') + "/") + Path.GetFileName(Str(entry, "path"));
                            await _app.Gateway.PostAsync(url, args);
                            chosen.Remove(entry);
                        }
                        if (view.IsLoaded) { PopPage(); Reload(); }
                    }));
                    PushPage(label, view);
                }));
            }
            batch.IsEnabled = false;
        }
        void Target(string label, string initial, Func<string, Task> save)
        {
            var form = new StackPanel();
            var field = Field(form, "경로", initial);
            var view = FormHost(form, out var actions);
            actions.Children.Add(MaruiDialog.Button("취소", PopPage));
            actions.Children.Add(SaveAction(label, async () =>
            {
                if (string.IsNullOrWhiteSpace(field.Text)) throw new ArgumentException("경로를 입력하세요.");
                await save(field.Text);
                if (view.IsLoaded) { PopPage(); Reload(); }
            }));
            PushPage(label, view);
        }
        if (files.Count == 0) panel.Children.Add(Note("파일이 없습니다."));
        foreach (var file in files)
        {
            var name = Str(file, "name");
            bool directory = Bool(file, "directory");
            var reference = Obj("path", file["path"], "token", file["token"]);
            if (trash) reference["trash"] = file["trash"]?.DeepClone();
            var controls = new WrapPanel();
            Task<JsonObject> Act(string op) => _app.Gateway.PostAsync(url, Obj("action", op, "channel", "general", "item", reference));
            if (Bool(data, "manage"))
            {
                var check = new CheckBox { Content = "선택", VerticalAlignment = VerticalAlignment.Center };
                check.Click += (_, _) => { if (check.IsChecked == true) chosen.Add(reference); else chosen.Remove(reference); batch.IsEnabled = chosen.Count > 0; };
                controls.Children.Add(check);
                controls.Children.Add(SaveAction("상세 정보", async () =>
                {
                    var info = await Act("inspect");
                    Page(name, p =>
                    {
                        p.Children.Add(Note($"{Str(file, "path")} · {FormatBytes(Long(info, "bytes"))} · 파일 {Int(info, "files")}개 · 폴더 {Int(info, "folders")}개"));
                        if (!trash) p.Children.Add(SaveAction(Bool(file, "protected") ? "자동 정리 제외 해제" : "자동 정리에서 제외", async () =>
                        {
                            await _app.Gateway.PostAsync(url, Obj("action", "protect", "channel", "general", "item", reference, "protected", !Bool(file, "protected")));
                            if (p.IsLoaded) { PopPage(); Reload(); }
                        }));
                        return Task.CompletedTask;
                    });
                }));
            }
            if (directory && !trash) controls.Children.Add(MaruiDialog.Button("열기", () => RunnerFiles(Str(file, "path"), false)));
            if (Bool(data, "manage") && !trash && !directory)
            {
                if (!string.IsNullOrEmpty(ToolSession) && Long(file, "size") <= 16777216)
                    controls.Children.Add(SaveAction("현재 대화에 첨부", async () =>
                    {
                        var result = await _app.Gateway.PostAsync(url, Obj("action", "read", "channel", "general", "item", reference, "session", ToolSession));
                        var bytes = Convert.FromBase64String(Str(result, "content"));
                        if (!panel.IsLoaded) return;
                        AttachRequested?.Invoke(new LocalAttachment
                        {
                            Name = AttachmentPacker.SanitizeFileName(name),
                            Kind = AttachmentPacker.ClassifyFileKind(name, bytes.Length),
                            SizeBytes = bytes.Length,
                            Bytes = bytes
                        });
                    }));
                controls.Children.Add(SaveAction("다운로드", async () =>
                {
                    var dest = MediaHelper.PickSaveFile(name);
                    if (!string.IsNullOrEmpty(dest)) await _app.Gateway.DownloadToFileAsync(Str(await Act("download"), "url"), dest);
                }));
                if (Long(file, "size") <= 1048576) controls.Children.Add(SaveAction("텍스트 수정", async () =>
                {
                    var text = new System.Text.UTF8Encoding(false, true).GetString(Convert.FromBase64String(Str(await Act("read"), "content")));
                    var saved = await EditDocument(name, text, async updated =>
                    {
                        await _app.Gateway.PostAsync(url, Obj("action", "edit", "channel", "general", "item", reference, "content", updated));
                    });
                    if (saved) Reload(offset);
                }));
            }
            if (Bool(data, "manage") && !trash && name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
                controls.Children.Add(MaruiDialog.Button("압축 풀기", () => Target("압축 풀기", Join(Path.GetFileNameWithoutExtension(name)),
                    target => _app.Gateway.PostAsync(url, Obj("channel", "general", "action", "unzip", "item", reference, "target", target)))));
            if (Bool(data, "manage") && !trash)
                controls.Children.Add(MaruiDialog.Button("이름 변경", () => Target("이름 변경", name, async value =>
                {
                    if (value.Contains('/') || value.Contains((char)92)) throw new ArgumentException("새 이름만 입력하세요.");
                    var info = await Act("inspect");
                    if (info["schedules"] is JsonArray { Count: > 0 } || Int(info, "links") > 0) throw new IOException("연결된 예약과 프로젝트를 먼저 확인하세요.");
                    await _app.Gateway.PostAsync(url, Obj("action", "move", "channel", "general", "item", reference, "tree", info["tree"], "target", Join(value)));
                })));
            panel.Children.Add(MakeCard(_app.Theme.Current, name, Note(FormatBytes(Long(file, "size"))), controls));
        }
        if (offset > 0) panel.Children.Add(MaruiDialog.Button("이전 목록", () => Reload(Math.Max(0, offset - 100))));
        if (files.Count == 100 && offset < 20000)
            panel.Children.Add(MaruiDialog.Button("더 보기", () => Reload(offset + files.Count)));
    });
}
