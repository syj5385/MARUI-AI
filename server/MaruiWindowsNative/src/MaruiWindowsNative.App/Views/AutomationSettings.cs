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
    private const string Automation = GatewayClient.AutomationPath;
    private void ShowAutomationSettings() => Section("예약 및 자동 메시지",
        ("예약 관리", () => ShowSchedules()), ("실행 설정", ExecutionSettings),
        ("예약 실행 내역", () => ShowResults()), ("Gateway 실행 기록", () => RunHistory(0)));

    private CheckBox Toggle(Panel panel, string label, bool value)
    {
        var box = new CheckBox { Content = label, IsChecked = value, Style = (Style)FindResource("SettingsSwitch") };
        panel.Children.Add(box);
        return box;
    }

    private void PickRunnerInput(Action<JsonObject> choose, string path = "", int offset = 0) => Page("Runner 파일 선택", async panel =>
    {
        var data = await _app.Gateway.GetAsync(Runner + "files?channel=general&path=" + Uri.EscapeDataString(path) + "&offset=" + offset);
        if (!Bool(data, "manage")) { panel.Children.Add(Note("파일 접근 권한이 없습니다.")); return; }
        panel.Children.Add(Note("/workspace/" + path));
        if (path.Length > 0) panel.Children.Add(MaruiDialog.Button("상위 폴더", () => RefreshPage(() => PickRunnerInput(choose, path.Contains('/') ? path[..path.LastIndexOf('/')] : ""))));
        var files = Rows(data, "files");
        foreach (var file in files)
        {
            var name = Str(file, "name");
            bool directory = Bool(file, "directory");
            var row = MenuRow(name + (directory ? "/" : " · " + FormatBytes(Long(file, "size"))), () =>
            {
                if (directory) { RefreshPage(() => PickRunnerInput(choose, Str(file, "path"))); return; }
                var form = new StackPanel();
                var view = FormHost(form, out var actions);
                var field = Field(form, "입력 필드", "text", 120);
                var binary = Toggle(form, "바이너리 데이터를 Base64로 전달", false);
                form.Children.Add(Note("실행 시 선택한 버전을 확인하고 파일 내용을 복사합니다."));
                actions.Children.Add(MaruiDialog.Button("취소", PopPage));
                actions.Children.Add(MaruiDialog.Button("선택", () =>
                {
                    if (string.IsNullOrWhiteSpace(field.Text)) return;
                    choose(Obj("path", file["path"], "token", file["token"], "field", field.Text.Trim(), "encoding", binary.IsChecked == true ? "base64" : "text"));
                    PopPage(); PopPage();
                }));
                PushPage(name, view);
            });
            row.IsEnabled = directory || Long(file, "size") <= 96000;
            panel.Children.Add(row);
        }
        if (offset > 0) panel.Children.Add(MaruiDialog.Button("이전 목록", () => RefreshPage(() => PickRunnerInput(choose, path, offset - 100))));
        if (files.Count == 100) panel.Children.Add(MaruiDialog.Button("다음 목록", () => RefreshPage(() => PickRunnerInput(choose, path, offset + 100))));
    });

    private void ExecutionSettings() => Page("실행 설정", async panel =>
    {
        var cfg = Child(await _app.Gateway.GetAsync(Automation + "/overview"), "settings");
        var enabled = Toggle(panel, "예약 메시지 사용", Bool(cfg, "enabled"));
        var chat = Toggle(panel, "대화에서 예약 관리 허용", Bool(cfg, "chat"));
        string[] modes = { "hour", "latest", "skip" };
        var missed = Select(panel, "놓친 예약 처리", new[] { "1시간 이내 한 번 실행", "복구 시 한 번 실행", "건너뛰기" }, Array.IndexOf(modes, Str(cfg, "missed", "hour")));
        var retries = Select(panel, "실행 전 오류 재시도 횟수", Enumerable.Range(0, 6).Select(n => n + "회"), Int(cfg, "retries"));
        var retention = Field(panel, "실행 기록 보관 기간 (일)", Str(cfg, "retention", "30"), 3);
        Footer(panel).Children.Add(SaveAction("저장", async () =>
        {
            if (!int.TryParse(retention.Text, out int days) || days is < 1 or > 365) throw new ArgumentException("1~365일을 입력하세요.");
            var current = Child(await _app.Gateway.GetAsync(Automation + "/overview"), "settings");
            if (current.Count == 0 || !panel.IsLoaded) return;
            if (enabled.IsChecked != Bool(cfg,"enabled")) current["enabled"] = enabled.IsChecked == true;
            if (chat.IsChecked != Bool(cfg,"chat")) current["chat"] = chat.IsChecked == true;
            if (missed.SelectedIndex >= 0 && modes[missed.SelectedIndex] != Str(cfg,"missed","hour"))
                current["missed"] = modes[missed.SelectedIndex];
            if (retries.SelectedIndex != Int(cfg,"retries")) current["retries"] = retries.SelectedIndex;
            if (days != Int(cfg,"retention",30)) current["retention"] = days;
            await _app.Gateway.PutAsync(Automation + "/settings?keep_web_push=true", current);
            if (panel.IsLoaded) Back();
        }));
    });

    private void RunHistory(int filter, long before = 0) => Page("Gateway 실행 기록", async panel =>
    {
        var code = new[] { "all", "scheduled", "failed" }[filter];
        var pick = Select(panel, "필터", new[] { "전체", "예약", "실패 및 재시도" }, filter);
        pick.SelectionChanged += (_, _) => { PopPage(); RunHistory(pick.SelectedIndex); };
        var data = await _app.Gateway.GetAsync(Automation + "/runs?category=" + code + (before > 0 ? "&before=" + before : ""));
        var runs = Rows(data, "data");
        if (runs.Count == 0) panel.Children.Add(Note("실행 기록이 없습니다."));
        foreach (var run in runs)
        {
            var occurrence = Child(run, "occurrence");
            var card = new StackPanel();
            card.Children.Add(Note(Str(run, "status") + " · " + Str(run, "detail")));
            if (Str(occurrence, "delivery") == "failed")
                card.Children.Add(SaveAction("예약 실행 내역에 결과만 다시 전달", async () =>
                {
                    await _app.Gateway.PostAsync(Automation + "/occurrences/" + Str(occurrence, "id") + "/deliver");
                    PopPage(); RunHistory(filter, before);
                }));
            if (!string.IsNullOrEmpty(Str(run, "session_id")))
                card.Children.Add(MaruiDialog.Button("대화 열기", () => { Close(); OpenSharedChatRequested?.Invoke(Str(run, "session_id")); }));
            panel.Children.Add(MakeCard(_app.Theme.Current, Str(run, "title", Str(occurrence, "name", Str(run, "kind"))), card));
        }
        if (runs.Count == 100) panel.Children.Add(MaruiDialog.Button("더 보기", () => RunHistory(filter, Long(runs.Last(), "id"))));
        panel.Children.Add(SaveAction("실행 기록 삭제", async () =>
        {
            if (await ConfirmAsync("모든 Gateway 실행 기록을 삭제할까요?", "실행 기록 삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await _app.Gateway.DeleteAsync(Automation + "/runs");
            PopPage(); RunHistory(0);
        }));
    });

    private void ShowSchedules(string selectedSession = "", int statusIndex = 0) => Page("예약 관리", async panel =>
    {
        var overview = await _app.Gateway.GetAsync(Automation + "/overview");
        var sessions = Rows(overview, "sessions");
        var bar = new DockPanel();
        var add = IconAction("add", "예약 추가", () => ScheduleEditor(null, null, selectedSession));
        var refresh = IconAction("reload", "예약 새로고침", () => RefreshPage(() => ShowSchedules(selectedSession, statusIndex)));
        DockPanel.SetDock(add, Dock.Right);
        DockPanel.SetDock(refresh, Dock.Right);
        bar.Children.Add(add); bar.Children.Add(refresh);
        var filters = new WrapPanel();
        bar.Children.Add(filters);
        panel.Children.Add(bar);
        var sessionFilter = Select(filters, "", new[] { "모든 세션" }.Concat(sessions.Select(s => Str(s, "name"))),
            1 + sessions.FindIndex(s => Str(s, "session_id") == selectedSession));
        sessionFilter.MaxWidth = 190;
        var statusFilter = Select(filters, "", new[] { "모든 상태", "활성", "일시정지" }, statusIndex);
        if (sessions.Count > 0)
        {
            var speech = new StackPanel();
            panel.Children.Add(new Expander { Header = "말로 예약하기", Content = speech });
            var session = Select(speech, "대화 세션", sessions.Select(s => Str(s, "name", Str(s, "session_id"))));
            var command = Field(speech, "예약 내용", "", 2000);
            speech.Children.Add(SaveAction("예약 요청", async () =>
            {
                if (string.IsNullOrWhiteSpace(command.Text)) return;
                var sid = Str(sessions[session.SelectedIndex], "session_id");
                if (await ConfirmAsync(command.Text, "예약 요청", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                var response = await _app.Gateway.PostAsync($"{GatewayClient.SessionsPath}/{sid}/schedules/command", Obj("text", command.Text.Trim()));
                MaruiDialog.Show(Str(response, "message"));
                PopPage(); ShowSchedules();
            }));
        }
        var results = new StackPanel();
        panel.Children.Add(results);
        void Draw()
        {
            results.Children.Clear();
            selectedSession = sessionFilter.SelectedIndex > 0 ? Str(sessions[sessionFilter.SelectedIndex - 1], "session_id") : "";
            statusIndex = statusFilter.SelectedIndex;
            foreach (var item in Rows(overview, "data").OrderBy(i => Str(i, "next_run_at", Str(i, "at"))))
            {
                var sid = Str(item, "session_id");
                if (selectedSession.Length > 0 && sid != selectedSession) continue;
                if (statusIndex > 0 && Str(item, "status") != (statusIndex == 1 ? "active" : "paused")) continue;
                var card = new ScheduleCardControl(_app.Gateway, _app.Theme, sid, item, message => MaruiDialog.Show(message),
                    () => { if (panel.IsLoaded) RefreshPage(() => ShowSchedules(selectedSession, statusIndex)); },
                    showNotificationAction: false);
                var body = (StackPanel)card.Child;
                var detail = new StackPanel();
                var time = Str(item, "next_run_at", Str(item, "at"));
                if (DateTimeOffset.TryParse(time, out var instant)) time = instant.ToOffset(TimeSpan.FromHours(9)).ToString("yyyy-MM-dd HH:mm");
                if (item["notify"] != null && Str(item, "status") is "active" or "paused")
                {
                    var toggle = Toggle(detail, "실행 결과 알림", Bool(item, "notify"));
                    var result = Note("");
                    detail.Children.Add(result);
                    toggle.Click += async (_, _) =>
                    {
                        var enabled = toggle.IsChecked == true;
                        card.IsEnabled = false;
                        try
                        {
                            var saved = await _app.Gateway.PutAsync(
                                $"{GatewayClient.SessionsPath}/{sid}/schedules/{Str(item, "schedule_id")}/notification",
                                Obj("notify", enabled));
                            item["notify"] = Bool(saved, "notify", enabled);
                            result.Text = "저장했습니다.";
                        }
                        catch (Exception ex) { result.Text = "저장 실패 · " + ex.Message; }
                        finally
                        {
                            toggle.IsChecked = Bool(item, "notify");
                            card.IsEnabled = true;
                        }
                    };
                }
                detail.Children.Add(SaveAction("예약 ID 복사", () =>
                {
                    Clipboard.SetText(Str(item, "schedule_id"));
                    return Task.CompletedTask;
                }));
                if (!Bool(sessions.FirstOrDefault(s => Str(s, "session_id") == sid), "detached"))
                    detail.Children.Add(MaruiDialog.Button("대화 열기", () => { Close(); OpenSharedChatRequested?.Invoke(sid); }));
                body.Children.Insert(1, new Expander { Header = (Str(item, "status") == "paused" ? "일시정지 · " : "") + (time.Length == 0 ? "실행 시각 미정" : time + " (한국 시간)"), Content = detail });
                var buttons = (WrapPanel)body.Children[body.Children.Count - 1];
                buttons.Children.Insert(1, MaruiDialog.Button("수정", () => ScheduleEditor(item)));
                results.Children.Add(card);
            }
            if (results.Children.Count == 0) results.Children.Add(Note("등록된 예약이 없습니다."));
        }
        sessionFilter.SelectionChanged += (_, _) => Draw();
        statusFilter.SelectionChanged += (_, _) => Draw();
        Draw();
    });

    public void ScheduleEditor(JsonObject? item, string? calendarAt = null, string selectedSession = "") => Page(item is null ? "예약 추가" : "예약 수정", async panel =>
    {
        var sessions = Rows(await _app.Gateway.GetAsync(Automation + "/overview"), "sessions");
        int index = item is null ? Math.Max(0, sessions.FindIndex(s => Str(s, "session_id") == selectedSession)) : sessions.FindIndex(s => Str(s, "session_id") == Str(item, "session_id"));
        if (sessions.Count == 0 || index < 0) { panel.Children.Add(Note("예약에 사용할 대화 세션이 없습니다.")); return; }
        var session = Select(panel, "대상 세션", sessions.Select(s => Str(s, "name", Str(s, "session_id"))), index);
        session.IsEnabled = item is null;
        string Sid() => Str(sessions[session.SelectedIndex], "session_id");
        var title = Field(panel, "예약 이름", Str(item, "title"), 80);
        bool legacy = item != null && item["notify"] == null;
        var notify = Select(panel, "예약 결과 알림", legacy ? new[] { "받기", "받지 않기", "기존 설정 유지" } : new[] { "받기", "받지 않기" }, legacy ? 2 : Bool(item, "notify", true) ? 0 : 1);
        string[] types = { "message", "ai", "tool" };
        var kind = Select(panel, "실행 유형", new[] { "단순 메시지", "AI 작업", "도구 직접 실행" },
            Array.IndexOf(types, Str(item, "kind", calendarAt is null ? "message" : "tool")));
        var msg = new StackPanel();
        panel.Children.Add(msg);
        string content = Str(item, "content");
        var preview = new MarkdownView(_app.Theme);
        preview.Render(content);
        var label = new DockPanel();
        var edit = IconAction("edit", "예약 내용 편집", () => _ = EditDocument("보낼 메시지 또는 실행할 작업", content, text =>
        {
            if (text.Length > 4000) throw new ArgumentException("4,000자까지 입력하세요.");
            content = text; preview.Render(text); return Task.CompletedTask;
        }));
        DockPanel.SetDock(edit, Dock.Right); label.Children.Add(edit); label.Children.Add(Note("보낼 메시지 또는 실행할 작업"));
        msg.Children.Add(label);
        msg.Children.Add(preview);
        var ai = new StackPanel();
        panel.Children.Add(ai);
        var model = Select(ai, "사용 모델", Array.Empty<string>());
        void UpdateModels(string current)
        {
            model.Items.Clear();
            model.Items.Add("세션 기본 모델");
            foreach (var m in _models.Where(x => Str(x, "backend") == Str(sessions[session.SelectedIndex], "backend"))) model.Items.Add(Str(m, "id"));
            if (current.Length > 0 && !model.Items.Contains(current)) model.Items.Add(current);
            model.SelectedIndex = current.Length == 0 ? 0 : model.Items.IndexOf(current);
        }
        UpdateModels(Str(item, "model"));
        var tools = new StackPanel();
        panel.Children.Add(tools);
        var selected = item?["tool"]?.DeepClone() as JsonObject;
        var toolName = Note(Str(item, "tool_name", "도구를 선택하세요."));
        tools.Children.Add(toolName);
        var args = new TextBox { Text = Str(selected, "arguments", "{}"), MaxLength = 32000, TextWrapping = TextWrapping.Wrap, AcceptsReturn = true, MinLines = 3 };
        var clock = Toggle(tools, "실행 시각을 입력값에 반영", Bool(selected, "clock"));
        var file = selected?["file"]?.DeepClone() as JsonObject;
        var fileLabel = Note("");
        var updates = Toggle(tools, "선택한 경로의 파일 내용이 바뀌어도 허용", Bool(file, "allow_updates"));
        var fileButtons = new WrapPanel();
        var clearFile = MaruiDialog.Button("선택 해제", () => { });
        clearFile.Click += (_, _) => SetFile(null);
        void SetFile(JsonObject? next)
        {
            file = next;
            fileLabel.Text = file == null ? "" : Str(file, "path") + " → " + Str(file, "field") + " (" + Str(file, "encoding") + ")";
            updates.Visibility = clearFile.Visibility = file == null ? Visibility.Collapsed : Visibility.Visible;
            updates.IsChecked = Bool(file, "allow_updates");
        }
        SetFile(file);
        fileButtons.Children.Add(MaruiDialog.Button("Runner 파일 선택", () => PickRunnerInput(SetFile)));
        fileButtons.Children.Add(clearFile);
        var oldReview = Child(selected, "review");
        var steps = Arr(oldReview, "steps").DeepClone().AsArray();
        var followList = new StackPanel();
        bool changedSteps = false;
        void DrawSteps()
        {
            followList.Children.Clear();
            foreach (var step in steps.OfType<JsonObject>())
                followList.Children.Add(MakeCard(_app.Theme.Current, "후속 도구", Note(Str(step, "tool_id")),
                    MaruiDialog.Button("삭제", () => { steps.Remove(step); changedSteps = true; DrawSteps(); })));
        }
        DrawSteps();
        async Task ChooseTool(bool follow)
        {
            var sid = Sid();
            var options = Rows(await _app.Gateway.GetAsync(Automation + "/tools/" + sid), "data");
            if (Sid() != sid) return;
            var list = new StackPanel();
            var picker = FormHost(list, out var buttons);
            var search = Field(list, "도구 찾기", "");
            var matches = new StackPanel();
            list.Children.Add(matches);
            void Filter()
            {
                matches.Children.Clear();
                if (options.Count == 0) matches.Children.Add(Note("사용할 수 있는 도구가 없습니다."));
                foreach (var option in options.Where(x => (Str(x, "category") + Str(x, "name")).Contains(search.Text, StringComparison.OrdinalIgnoreCase)))
                    matches.Children.Add(MenuRow(Str(option, "category") + " · " + Str(option, "name"), () =>
                    {
                        if (follow)
                        {
                            PopPage();
                            _ = EditDocument("후속 도구 입력값 (JSON)", "{}", text =>
                            {
                                var value = JsonNode.Parse(text)?.AsObject() ?? throw new ArgumentException("JSON 객체를 입력하세요.");
                                steps.Add(Obj("tool_id", option["tool_id"], "version", option["version"], "arguments", value));
                                changedSteps = true;
                                DrawSteps();
                                return Task.CompletedTask;
                            });
                            return;
                        }
                        SetFile(null);
                        selected = Obj("tool_id", option["tool_id"], "version", option["version"]);
                        toolName.Text = Str(option, "name") + "\n" + Str(option, "schema");
                        args.Text = "{}";
                        PopPage();
                    }));
            }
            search.TextChanged += (_, _) => Filter();
            Filter();
            buttons.Children.Add(MaruiDialog.Button("취소", PopPage));
            if (panel.IsLoaded) PushPage("도구 선택", picker);
        }
        tools.Children.Add(SaveAction("도구 선택", () => ChooseTool(false)));
        tools.Children.Add(Note("입력값 (JSON) · 연결된 계정으로 별도 승인 없이 실행됩니다. 비밀번호나 인증 키는 입력하지 마세요."));
        args.IsReadOnly = true;
        tools.Children.Add(args);
        tools.Children.Add(MaruiDialog.Button("입력값 편집", () => _ = EditDocument("도구 입력값 (JSON)", args.Text, text =>
        {
            if (JsonNode.Parse(text) is not JsonObject) throw new ArgumentException("JSON 객체를 입력하세요.");
            args.Text = text; return Task.CompletedTask;
        })));
        tools.Children.Add(fileButtons);
        tools.Children.Add(fileLabel);
        var review = Toggle(tools, "모델이 결과 검토 및 재계획", selected?["review"] is JsonObject);
        var reviewBody = new StackPanel();
        tools.Children.Add(reviewBody);
        var goal = Note(Str(oldReview, "goal"));
        reviewBody.Children.Add(goal);
        reviewBody.Children.Add(MaruiDialog.Button("검토 목표 편집", () => _ = EditDocument("검토 목표와 조건", goal.Text, text =>
        {
            if (text.Trim().Length is 0 or > 1600) throw new ArgumentException("검토 목표를 1~1,600자로 입력하세요.");
            goal.Text = text; return Task.CompletedTask;
        })));
        var count = Select(reviewBody, "최대 추가 실행 횟수", Enumerable.Range(0, 6).Select(n => n + "회"), Int(oldReview, "max_steps", 2));
        var followBody = new StackPanel();
        reviewBody.Children.Add(followBody);
        var allowSearch = Toggle(followBody, "연결된 도구로 공개 웹 검색", Bool(oldReview, "allow_search"));
        followBody.Children.Add(followList);
        followBody.Children.Add(SaveAction("후속 도구 추가", async () =>
        {
            if (steps.Count >= 5) throw new ArgumentException("후속 도구는 5개까지 추가할 수 있습니다.");
            await ChooseTool(true);
        }));
        void ReviewState()
        {
            reviewBody.Visibility = review.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
            followBody.Visibility = count.SelectedIndex > 0 ? Visibility.Visible : Visibility.Collapsed;
        }
        count.SelectionChanged += (_, _) => ReviewState();
        review.Click += (_, _) => ReviewState();
        ReviewState();
        session.SelectionChanged += (_, _) =>
        {
            UpdateModels(""); selected = null; toolName.Text = "도구를 선택하세요."; args.Text = "{}"; SetFile(null);
            steps.Clear(); changedSteps = true; DrawSteps(); review.IsChecked = false; ReviewState();
        };
        void Draw()
        {
            msg.Visibility = kind.SelectedIndex == 2 ? Visibility.Collapsed : Visibility.Visible;
            ai.Visibility = kind.SelectedIndex == 1 ? Visibility.Visible : Visibility.Collapsed;
            tools.Visibility = kind.SelectedIndex == 2 ? Visibility.Visible : Visibility.Collapsed;
        }
        kind.SelectionChanged += (_, _) => Draw();
        Draw();
        var start = Field(panel, "첫 실행 시각 (한국 시간)", Str(item, "at", calendarAt ?? DateTimeOffset.UtcNow.ToOffset(TimeSpan.FromHours(9)).AddHours(1).ToString("yyyy-MM-ddTHH:mm")), 40);
        string[] repeats = { "once", "daily", "weekdays", "weekly", "monthly", "last", "custom", "interval" };
        var repeat = Select(panel, "반복", new[] { "한 번", "매일", "평일", "매주", "매월", "매월 말일", "요일 지정", "간격" }, Array.IndexOf(repeats, Str(item, "repeat", "once")));
        var gap = new StackPanel();
        var weekdays = new WrapPanel();
        var limits = new StackPanel();
        panel.Children.Add(gap);
        panel.Children.Add(weekdays);
        panel.Children.Add(limits);
        var interval = Field(gap, "간격 반복 (분)", Str(item, "interval_minutes", "60"), 6);
        var checks = Enumerable.Range(0, 7).Select(i => new CheckBox
        {
            Content = "월화수목금토일"[i].ToString(),
            Margin = new Thickness(5),
            IsChecked = Arr(item, "days").Any(d => d?.ToString() == i.ToString())
        }).ToList();
        foreach (var b in checks) weekdays.Children.Add(b);
        var until = Field(limits, "종료 시각 (선택)", Str(item, "until"), 40);
        var limit = Field(limits, "남은 실행 횟수 (선택)", Str(item, "remaining", Str(item, "limit")), 5);
        void RepeatFields()
        {
            limits.Visibility = repeat.SelectedIndex > 0 ? Visibility.Visible : Visibility.Collapsed;
            gap.Visibility = repeat.SelectedIndex == 7 ? Visibility.Visible : Visibility.Collapsed;
            weekdays.Visibility = repeat.SelectedIndex == 6 ? Visibility.Visible : Visibility.Collapsed;
        }
        repeat.SelectionChanged += (_, _) => RepeatFields();
        RepeatFields();
        Footer(panel).Children.Add(SaveAction("저장", async () =>
        {
            if (string.IsNullOrWhiteSpace(title.Text) || kind.SelectedIndex < 0 || repeat.SelectedIndex < 0) throw new ArgumentException("예약 이름과 유형을 확인하세요.");
            if (kind.SelectedIndex != 2 && string.IsNullOrWhiteSpace(content)) throw new ArgumentException("메시지나 작업 내용을 입력하세요.");
            if (repeat.SelectedIndex == 6 && !checks.Any(b => b.IsChecked == true)) throw new ArgumentException("요일을 선택하세요.");
            var spec = Obj("title", title.Text.Trim(), "kind", types[kind.SelectedIndex], "content", kind.SelectedIndex == 2 ? "" : content,
                "at", start.Text.Trim(), "repeat", repeats[repeat.SelectedIndex]);
            if (repeat.SelectedIndex == 7) spec["interval_minutes"] = int.Parse(interval.Text);
            if (repeat.SelectedIndex == 6) spec["days"] = new JsonArray(Enumerable.Range(0, 7).Where(i => checks[i].IsChecked == true).Select(i => (JsonNode?)JsonValue.Create(i)).ToArray());
            if (repeat.SelectedIndex > 0 && limit.Text.Trim().Length > 0) spec["limit"] = int.Parse(limit.Text);
            if (repeat.SelectedIndex > 0 && until.Text.Trim().Length > 0) spec["until"] = until.Text.Trim();
            if (notify.SelectedIndex is 0 or 1) spec["notify"] = notify.SelectedIndex == 0;
            if (kind.SelectedIndex == 1 && model.SelectedIndex > 0) spec["model"] = model.SelectedItem!.ToString();
            if (kind.SelectedIndex == 2)
            {
                if (selected is null) throw new ArgumentException("도구를 선택하세요.");
                selected["arguments"] = JsonNode.Parse(args.Text)?.AsObject() ?? throw new ArgumentException("입력값을 확인하세요.");
                selected["clock"] = clock.IsChecked == true;
                selected.Remove("file");
                if (file != null)
                {
                    if (Child(selected, "arguments").ContainsKey(Str(file, "field"))) throw new ArgumentException("파일 입력 필드를 JSON에서 빼 주세요.");
                    file["allow_updates"] = updates.IsChecked == true;
                    selected["file"] = file.DeepClone();
                }
                selected.Remove("review");
                if (review.IsChecked == true)
                {
                    if (string.IsNullOrWhiteSpace(goal.Text)) throw new ArgumentException("검토 목표를 입력하세요.");
                    var specReview = Obj("goal", goal.Text, "max_steps", count.SelectedIndex,
                        "allow_search", count.SelectedIndex > 0 && allowSearch.IsChecked == true, "steps", count.SelectedIndex > 0 ? steps : new JsonArray());
                    if (!changedSteps && count.SelectedIndex == 1 && allowSearch.IsChecked != true && oldReview["follow_after_seconds"] != null)
                        specReview["follow_after_seconds"] = oldReview["follow_after_seconds"]!.DeepClone();
                    selected["review"] = specReview;
                }
                if (await ConfirmAsync(toolName.Text + "\n" + args.Text + "\n별도 승인 없이 실행하도록 예약할까요?", "도구 실행 예약", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                spec["tool"] = selected.DeepClone();
            }
            var path = $"{GatewayClient.SessionsPath}/{Sid()}/schedules";
            if (item is null) await _app.Gateway.PostAsync(path, spec);
            else await _app.Gateway.PutAsync(path + "/" + Str(item, "schedule_id"), spec);
            if (calendarAt is not null) { if (panel.IsLoaded) Close(); return; }
            if (panel.IsLoaded) { PopPage(); RefreshPage(() => ShowSchedules(selectedSession)); }
        }));
    });
}
