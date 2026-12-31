using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

public partial class ChatPaneControl
{
    private readonly HashSet<(string Session, string Source)> _expandedDownloads = new();

    private void AddDownloads(Panel host, List<JsonObject> files, string source)
    {
        var key = (CurrentSessionId, source);
        var downloads = new DownloadList(SaveAttachmentAsync, _expandedDownloads.Contains(key), open =>
        {
            if (open) _expandedDownloads.Add(key);
            else _expandedDownloads.Remove(key);
        });
        downloads.Update(files);
        host.Children.Add(downloads);
    }

    private async Task SaveAttachmentAsync(string name, string url)
    {
        var dest = MediaHelper.PickSaveFile(name);
        if (string.IsNullOrWhiteSpace(dest)) return;
        try { await _app.Gateway.DownloadToFileAsync(url, dest); NoticeRequested?.Invoke("저장했습니다."); }
        catch (Exception ex) { NoticeRequested?.Invoke("저장 실패: " + ex.Message); }
    }

    private readonly Dictionary<string, StackPanel> _liveJobViews = new();
    private static bool LiveJob(JsonObject job) => !Bool(job,"background") && !Bool(job,"question_pending")
        && job["question"] == null && Str(job,"status") is "queued" or "running" or "preparing" or "ready";

    private void AddJobs(StackPanel host, JsonObject turn)
    {
        string tid = Str(turn,"turn_id"), sid = CurrentSessionId;
        _liveJobViews[tid] = host;
        var gateway = _app.Gateway;
        foreach (var job in _jobs.Where(j => Str(j,"turn_id")==tid && LiveJob(j)))
        {
            var id = Str(job,"job_id");
            string status = Str(job, "status") switch
            {
                "queued" => "대기 중", "running" => "실행 중", "preparing" => "환경 준비 중", _ => "실행 준비 완료"
            };
            var report = Child(job,"progress");
            if (Str(report,"current").Length != 0) status = TurnProgress.Describe(report);
            if (Bool(job,"cancel")) status = "취소 요청 중";
            var row = new DockPanel();
            var cancel = MaruiDialog.Button("실행 취소", () => {});
            cancel.IsEnabled = !Bool(job,"cancel") && id.Length > 0;
            cancel.Click += async (_,_) =>
            {
                if (CurrentSessionId != sid || gateway != _app.Gateway) return;
                cancel.IsEnabled = false;
                try
                {
                    await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sid}/tool-jobs/{Uri.EscapeDataString(id)}/cancel");
                    cancel.Content = "취소 요청 중";
                }
                catch (Exception ex) { cancel.IsEnabled = true; NoticeRequested?.Invoke(ex.Message); }
            };
            DockPanel.SetDock(cancel,Dock.Right);
            row.Children.Add(cancel);
            row.Children.Add(new TextBlock { Text=Str(job,"name")+" · "+status, TextWrapping=TextWrapping.Wrap,
                Foreground=ThemeManager.ToBrush(_app.Theme.Current.TextMuted), VerticalAlignment=VerticalAlignment.Center });
            host.Children.Add(row);
        }
    }

    private void AddTurnActions(Panel host, JsonObject turn)
    {
        string sid = CurrentSessionId, tid = Str(turn, "turn_id");
        var gateway = _app.Gateway;
        string session = $"{GatewayClient.SessionsPath}/{sid}";
        async Task Send(Panel actions, string path, JsonObject? body)
        {
            if (CurrentSessionId != sid || !actions.IsEnabled || gateway != _app.Gateway) return;
            actions.IsEnabled = false;
            try
            {
                await gateway.PostAsync(path, body);
                if (CurrentSessionId == sid && gateway == _app.Gateway) await OpenSessionAsync(sid);
            }
            catch (Exception ex) { NoticeRequested?.Invoke("대화를 다시 열어 처리 결과를 확인하세요. " + ex.Message); }
        }
        if (turn["plan"] is JsonObject plan && Str(plan, "phase") == "approval")
        {
            var row = new WrapPanel();
            bool amendment = Bool(plan, "amendment");
            void Decide(string action, string note = "") => _ = Send(row, session + "/turns/" + tid + "/plan",
                Obj("action", action, "revision", plan["revision"], "note", note));
            row.Children.Add(MaruiDialog.Button(amendment ? "변경 승인" : "계획대로 실행", () => Decide("approve")));
            if (!amendment) row.Children.Add(MaruiDialog.Button("계획 수정", () =>
            {
                var note = PromptInputDialog("계획 수정", "어떤 부분을 수정할까요?", "");
                if (!string.IsNullOrWhiteSpace(note)) Decide("revise", note.Trim());
            }));
            row.Children.Add(MaruiDialog.Button("취소", () => Decide("cancel")));
            host.Children.Add(row);
        }
        foreach (var link in Rows(turn, "expired_vault_reviews").Where(l => !Bool(l, "renewed")))
        {
            var path = $"{GatewayClient.SessionsPath}/{Str(link, "session_id", sid)}/turns/{Str(link, "turn_id", tid)}/vault-reviews/{Str(link, "id")}";
            host.Children.Add(MaruiDialog.Button("새 재승인 카드 열기", async () =>
            {
                try
                {
                    var challenge = await gateway.PostAsync(path, Obj("action", "open"));
                    var renew = MaruiDialog.Show("이전 작업을 실행하지 않고 연결만 갱신합니다.\n" + Str(challenge, "vault_review"),
                        "연결만 재승인", MessageBoxButton.YesNo) == MessageBoxResult.Yes;
                    await gateway.PostAsync(path, Obj("action", renew ? "renew" : "cancel", "nonce", challenge["nonce"]));
                    if (CurrentSessionId == sid && gateway == _app.Gateway) await OpenSessionAsync(sid);
                }
                catch (Exception ex) { NoticeRequested?.Invoke("재승인 실패: " + ex.Message); }
            }));
        }
        var jobs = _jobs.Where(job => Str(job, "turn_id") == tid).ToList();
        if (turn["job"] is JsonObject direct && !jobs.Any(j => Str(j, "job_id") == Str(direct, "job_id"))) jobs.Add(direct);
        foreach (var job in jobs)
        {
            if (IsRunning(turn) && LiveJob(job) && _jobs.Contains(job)) continue;
            var path = session + "/tool-jobs/" + Str(job, "job_id");
            var row = new WrapPanel();
            row.Children.Add(new TextBlock { Text = Str(job, "name") + " · " + Str(job, "waiting", Str(job, "status")),
                Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMuted), VerticalAlignment = VerticalAlignment.Center });
            if (job["result"] is not null)
                row.Children.Add(MaruiDialog.Button("결과 보기", () => MaruiDialog.Show(Str(job, "result"), "실행 결과")));
            if (Str(job["question"],"kind") == "memory_consent") continue;
            if (job["question"] is JsonObject question)
                row.Children.Add(MaruiDialog.Button("추가 정보 입력", () =>
                {
                    var panel = new StackPanel();
                    var dialog = MaruiDialog.Create(Window.GetWindow(this), "추가 확인", panel, out var buttons);
                    panel.Children.Add(new TextBlock { Text = Str(question, "question"), TextWrapping = TextWrapping.Wrap });
                    var fields = new Dictionary<string, TextBox>();
                    foreach (var field in Rows(question, "fields"))
                    {
                        var id = Str(field, "id");
                        panel.Children.Add(new TextBlock { Text = Str(field, "label", id) });
                        panel.Children.Add(fields[id] = new TextBox { Text = Str(field, "value"), MaxLength = 4096 });
                    }
                    foreach (var choice in Strings(question, "choices"))
                        buttons.Children.Add(MaruiDialog.Button(choice, () =>
                        {
                            var values = new JsonObject();
                            foreach (var pair in fields) values[pair.Key] = pair.Value.Text;
                            dialog.Close();
                            _ = Send(row, path + "/answer", Obj("id", question["id"], "choice", choice, "inputs", values));
                        }));
                    dialog.ShowDialog();
                }));
            if (!Bool(job, "cancel") && Str(job, "status") is "running" or "queued" or "ready" or "preparing")
                row.Children.Add(MaruiDialog.Button("실행 취소", () => _ = Send(row, path + "/cancel", null)));
            host.Children.Add(row);
            var files = Rows(job, "files");
            if (files.Count > 0) AddDownloads(host, files, "job:" + Str(job, "job_id"));
        }
    }

    private bool _pollingConsent;
    private string _consentIds = "";

    private async Task PollMemoryConsent()
    {
        var sid = CurrentSessionId;
        if (_pollingConsent || !IsVisible || string.IsNullOrEmpty(sid) || _currentSession?["shared"] is not null) return;
        var gateway = _app.Gateway;
        _pollingConsent = true;
        try
        {
            var data = await gateway.GetAsync($"{GatewayClient.SessionsPath}/{sid}/tool-jobs?memory_only=true");
            if (sid == CurrentSessionId && gateway == _app.Gateway) ShowMemoryConsent(Rows(data, "jobs"));
        }
        catch (Exception) { /* Existing cards remain actionable during a transient disconnect. */ }
        finally { _pollingConsent = false; }
    }

    private void ShowMemoryConsent(IEnumerable<JsonObject> jobs)
    {
        var pending = jobs.Where(j => Str(j["question"], "kind") == "memory_consent").ToList();
        var ids = string.Join(",", pending.Select(j => Str(j["question"], "id")));
        if (_consentIds == ids) return;
        _consentIds = ids;
        ConsentList.Children.Clear();
        ConsentScroll.Visibility = pending.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
        var sid = CurrentSessionId;
        var gateway = _app.Gateway;
        foreach (var job in pending)
        {
            var question = Child(job, "question");
            var box = new StackPanel();
            var card = new Border { CornerRadius = new CornerRadius(14), Padding = new Thickness(12), Child = box };
            card.SetResourceReference(BackgroundProperty, "BgSubtleBrush");
            box.Children.Add(new TextBlock { Text = Str(question, "question"), TextWrapping = TextWrapping.Wrap });
            var buttons = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
            box.Children.Add(buttons);
            foreach (var choice in Strings(question, "choices"))
            {
                buttons.Children.Add(MaruiDialog.Button(choice, async () =>
                {
                    if (sid != CurrentSessionId || gateway != _app.Gateway || !buttons.IsEnabled) return;
                    buttons.IsEnabled = false;
                    try
                    {
                        await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sid}/tool-jobs/{Str(job,"job_id")}/answer",
                            Obj("id", question["id"], "choice", choice));
                        card.Visibility = Visibility.Collapsed;
                        await PollMemoryConsent();
                    }
                    catch (Exception ex)
                    {
                        buttons.IsEnabled = true;
                        NoticeRequested?.Invoke("승인 결과를 확인하세요. " + ex.Message);
                    }
                }));
            }
            ConsentList.Children.Add(card);
        }
    }

    private List<JsonObject> _jobs = new();
}
