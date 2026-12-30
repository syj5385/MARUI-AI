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
    private const string Runner = GatewayClient.RunnerPath;

    private void ShowTaskRunner() => Page("Task Runner", async panel =>
    {
        var data = await _app.Gateway.GetAsync(Runner + "storage");
        var connected = Bool(Child(data, "channels"), "general");
        var capacity = Child(data, "capacity");
        var status = !Bool(data, "enabled") ? "사용 권한 없음" : connected ? "연결됨" : "연결 안 됨";
        var line = Note(capacity.Count == 0 ? status :
            $"사용 중 {FormatBytes(Long(capacity, "used"))} / 전체 {FormatBytes(Long(capacity, "total"))} · 남음 {FormatBytes(Long(capacity, "free"))}");
        panel.Children.Add(MakeCard(_app.Theme.Current, "상태 보기", line, MaruiDialog.Button("새로고침", () => { PopPage(); ShowTaskRunner(); })));
        if (!Bool(data, "enabled")) return;
        var toggle = SaveAction(connected ? "연결 해제" : "연결", async () =>
        {
            if (MaruiDialog.Show("일반 대화의 러너 연결 상태를 변경할까요?", "접속 채널", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await _app.Gateway.PutAsync(Runner + "general", Obj("connected", !connected));
            PopPage(); ShowTaskRunner();
        });
        panel.Children.Add(MakeCard(_app.Theme.Current, "접속 채널", Note("일반 · " + status), toggle));
        if (!connected) return;
        panel.Children.Add(MaruiDialog.Button("워크스페이스", () => RunnerFiles("", false)));
        if (!Bool(data, "manage")) return;
        panel.Children.Add(MaruiDialog.Button("휴지통", () => RunnerFiles("", true)));
        panel.Children.Add(MaruiDialog.Button("폴더별 용량", () => Page("폴더별 용량", async p =>
        {
            var usage = await _app.Gateway.PostAsync(Runner + "files", Obj("action", "usage", "channel", "general"));
            var groups = Child(usage, "groups");
            foreach (var pair in groups.OrderByDescending(g => Long(groups, g.Key)))
                p.Children.Add(Note(pair.Key + " · " + FormatBytes(Long(groups, pair.Key))));
            p.Children.Add(Note("기타 · " + FormatBytes(Long(usage, "other"))));
        })));
        foreach (var mode in new[] { "empty", "reset" })
        {
            var title = mode == "empty" ? "워크스페이스 비우기" : "러너 완전 초기화";
            panel.Children.Add(SaveAction(title, async () =>
            {
                var request = Obj("channel", "general", "mode", mode);
                var snapshot = await _app.Gateway.PostAsync(Runner + "maintenance", request);
                var form = new StackPanel();
                var dialog = MaruiDialog.Create(this, title, form, out var buttons);
                var phrase = mode == "empty" ? "비우기" : "완전 초기화";
                form.Children.Add(Note($"파일 {Int(snapshot, "count")}개 · {FormatBytes(Long(snapshot, "bytes"))} · 예약 {Int(snapshot, "schedules")}개"));
                form.Children.Add(Note(mode == "reset" ? "러너 데이터를 복구할 수 없습니다. 연결된 예약이 보류됩니다." : "정리 가능한 항목을 휴지통으로 이동합니다."));
                var text = Field(form, $"계속하려면 ‘{phrase}’ 입력", "");
                buttons.Children.Add(MaruiDialog.Button("취소", dialog.Close));
                buttons.Children.Add(SaveAction(title, async () =>
                {
                    if (text.Text != phrase || snapshot["ticket"] is null) throw new ArgumentException("확인 문구를 확인하세요.");
                    request["ticket"] = snapshot["ticket"]!.DeepClone();
                    request["confirm"] = text.Text;
                    await _app.Gateway.PostAsync(Runner + "maintenance", request);
                    dialog.Close(); PopPage(); ShowTaskRunner();
                }));
                dialog.ShowDialog();
            }));
        }
    });

    private void RunnerFiles(string path, bool trash, int offset = 0) => Page(trash ? "휴지통" : "/workspace/" + path, async panel =>
    {
        var url = Runner + "files";
        var data = await _app.Gateway.GetAsync($"{url}?channel=general&path={Uri.EscapeDataString(path)}&offset={offset}&trash={(trash ? "true" : "false")}");
        var files = Rows(data, "files");
        if (files.Count == 0) panel.Children.Add(Note("파일이 없습니다."));
        foreach (var file in files)
        {
            var name = Str(file, "name");
            if (Bool(file, "directory") && !trash)
            {
                panel.Children.Add(MaruiDialog.Button(name + "/", () => RunnerFiles(Str(file, "path"), false)));
                continue;
            }
            var reference = Obj("path", file["path"], "token", file["token"]);
            if (trash) reference["trash"] = file["trash"]?.DeepClone();
            var controls = new WrapPanel();
            Task<JsonObject> Act(string op) => _app.Gateway.PostAsync(url, Obj("action", op, "channel", "general", "item", reference));
            if (Bool(data, "manage") && !trash)
            {
                controls.Children.Add(SaveAction("다운로드", async () =>
                {
                    var dest = MediaHelper.PickSaveFile(name);
                    if (!string.IsNullOrEmpty(dest)) await _app.Gateway.DownloadToFileAsync(Str(await Act("download"), "url"), dest);
                }));
                if (Long(file, "size") <= 1048576) controls.Children.Add(SaveAction("텍스트 수정", async () =>
                {
                    var text = new System.Text.UTF8Encoding(false, true).GetString(Convert.FromBase64String(Str(await Act("read"), "content")));
                    var editor = new MarkdownEditorWindow(_app.Theme, name, text, async updated =>
                    {
                        await _app.Gateway.PostAsync(url, Obj("action", "edit", "channel", "general", "item", reference, "content", updated));
                    }) { Owner = this };
                    if (editor.ShowDialog() == true) { PopPage(); RunnerFiles(path, trash, offset); }
                }));
            }
            if (trash && Bool(data, "manage")) controls.Children.Add(SaveAction("복원", async () =>
            {
                if (MaruiDialog.Show(name + "을 복원할까요?", "복원", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await Act("restore");
                PopPage(); RunnerFiles(path, true, offset);
            }));
            panel.Children.Add(MakeCard(_app.Theme.Current, name, Note(FormatBytes(Long(file, "size"))), controls));
        }
        if (files.Count == 100 && offset < 20000)
            panel.Children.Add(MaruiDialog.Button("더 보기", () => RunnerFiles(path, trash, offset + files.Count)));
    });
}
