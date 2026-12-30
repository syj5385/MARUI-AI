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
    private const string Automation = GatewayClient.AutomationPath;
    private void ShowAutomationSettings() => Page("예약 및 자동 메시지", panel =>
    {
        panel.Children.Add(MaruiDialog.Button("예약 관리", ShowSchedules));
        panel.Children.Add(MaruiDialog.Button("실행 설정", ExecutionSettings));
        panel.Children.Add(MaruiDialog.Button("예약 실행 내역", () => new ResultCenterWindow(_app) { Owner = this }.ShowDialog()));
        panel.Children.Add(MaruiDialog.Button("Gateway 실행 기록", () => RunHistory(0)));
        return Task.CompletedTask;
    });

    private CheckBox Toggle(Panel panel, string label, bool value)
    {
        var box = new CheckBox { Content = label, IsChecked = value, Style = (Style)FindResource("ToggleSwitchStyle") };
        panel.Children.Add(box);
        return box;
    }

    private void ExecutionSettings() => Page("실행 설정", async panel =>
    {
        var cfg = Child(await _app.Gateway.GetAsync(Automation + "/overview"), "settings");
        var enabled = Toggle(panel, "예약 메시지 사용", Bool(cfg, "enabled"));
        var chat = Toggle(panel, "대화에서 예약 관리 허용", Bool(cfg, "chat"));
        string[] modes = { "hour", "latest", "skip" };
        var missed = Select(panel, "놓친 예약 처리", new[] { "1시간 이내", "최근 1회", "건너뛰기" }, Array.IndexOf(modes, Str(cfg, "missed")));
        var retries = Select(panel, "실행 전 오류 재시도 횟수", Enumerable.Range(0, 6).Select(n => n + "회"), Int(cfg, "retries"));
        var retention = Field(panel, "실행 기록 보관 기간 (일)", Str(cfg, "retention"), 3);
        panel.Children.Add(SaveAction("저장", async () =>
        {
            if (!int.TryParse(retention.Text, out int days) || days is < 1 or > 365) throw new ArgumentException("1~365일을 입력하세요.");
            var current = Child(await _app.Gateway.GetAsync(Automation + "/overview"), "settings");
            current["enabled"] = enabled.IsChecked == true;
            current["chat"] = chat.IsChecked == true;
            current["missed"] = modes[missed.SelectedIndex];
            current["retries"] = retries.SelectedIndex;
            current["retention"] = days;
            await _app.Gateway.PutAsync(Automation + "/settings?keep_web_push=true", current);
            PopPage();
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
            panel.Children.Add(MakeCard(_app.Theme.Current, Str(run, "title", Str(occurrence, "name", Str(run, "kind"))), card));
        }
        if (runs.Count == 100) panel.Children.Add(MaruiDialog.Button("더 보기", () => RunHistory(filter, Long(runs.Last(), "id"))));
        panel.Children.Add(SaveAction("실행 기록 삭제", async () =>
        {
            if (MaruiDialog.Show("모든 Gateway 실행 기록을 삭제할까요?", "실행 기록 삭제", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
            await _app.Gateway.DeleteAsync(Automation + "/runs");
            PopPage(); RunHistory(0);
        }));
    });

    private void ShowSchedules() => Page("예약 관리", async panel =>
    {
        var overview = await _app.Gateway.GetAsync(Automation + "/overview");
        var sessions = Rows(overview, "sessions");
        panel.Children.Add(MaruiDialog.Button("예약 추가", () => ScheduleEditor(null)));
        if (sessions.Count > 0)
        {
            var session = Select(panel, "대화 세션", sessions.Select(s => Str(s, "name", Str(s, "session_id"))));
            var command = Field(panel, "말로 예약하기", "", 2000);
            panel.Children.Add(SaveAction("예약 요청", async () =>
            {
                if (string.IsNullOrWhiteSpace(command.Text)) return;
                var sid = Str(sessions[session.SelectedIndex], "session_id");
                if (MaruiDialog.Show(command.Text, "예약 요청", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                var response = await _app.Gateway.PostAsync($"{GatewayClient.SessionsPath}/{sid}/schedules/command", Obj("text", command.Text.Trim()));
                MaruiDialog.Show(Str(response, "message"));
                PopPage(); ShowSchedules();
            }));
        }
        var list = Rows(overview, "data");
        if (list.Count == 0) panel.Children.Add(Note("등록된 예약이 없습니다."));
        foreach (var item in list)
        {
            panel.Children.Add(new ScheduleCardControl(_app.Gateway, _app.Theme, Str(item, "session_id"), item,
                message => MaruiDialog.Show(message), () => { PopPage(); ShowSchedules(); }));
            panel.Children.Add(MaruiDialog.Button("예약 수정", () => ScheduleEditor(item)));
        }
    });

    public void ScheduleEditor(JsonObject? item, string? calendarAt = null) => Page(item is null ? "예약 추가" : "예약 수정", async panel =>
    {
        var sessions = Rows(await _app.Gateway.GetAsync(Automation + "/overview"), "sessions");
        int index = item is null ? 0 : sessions.FindIndex(s => Str(s, "session_id") == Str(item, "session_id"));
        if (sessions.Count == 0 || index < 0) { panel.Children.Add(Note("예약에 사용할 대화 세션이 없습니다.")); return; }
        var session = Select(panel, "대화 세션", sessions.Select(s => Str(s, "name", Str(s, "session_id"))), index);
        session.IsEnabled = item is null;
        string Sid() => Str(sessions[session.SelectedIndex], "session_id");
        var title = Field(panel, "예약 이름", Str(item, "title"), 80);
        var notify = Select(panel, "알림", new[] { "기본 설정", "받기", "받지 않기" }, item?["notify"] is null ? 0 : Bool(item, "notify") ? 1 : 2);
        string[] types = { "message", "ai", "tool" };
        var kind = Select(panel, "종류", new[] { "단순 메시지", "AI 작업", "도구 직접 실행" },
            Array.IndexOf(types, Str(item, "kind", calendarAt is null ? "message" : "tool")));
        var msg = new StackPanel();
        panel.Children.Add(msg);
        var content = Field(msg, "내용", Str(item, "content"), 4000);
        content.AcceptsReturn = true;
        content.TextWrapping = TextWrapping.Wrap;
        content.MinLines = 3;
        var ai = new StackPanel();
        panel.Children.Add(ai);
        var model = Field(ai, "모델 (선택)", Str(item, "model"), 120);
        var tools = new StackPanel();
        panel.Children.Add(tools);
        var selected = item?["tool"]?.DeepClone() as JsonObject;
        var toolName = Note(Str(item, "tool_name", "도구를 선택하세요."));
        tools.Children.Add(toolName);
        var args = new TextBox { Text = Str(selected, "arguments", "{}"), MaxLength = 32000, TextWrapping = TextWrapping.Wrap, AcceptsReturn = true, MinLines = 3 };
        var clock = Toggle(tools, "실행 시각을 입력값에 반영", Bool(selected, "clock"));
        tools.Children.Add(SaveAction("도구 선택", async () =>
        {
            var sid = Sid();
            var options = Rows(await _app.Gateway.GetAsync(Automation + "/tools/" + sid), "data");
            if (Sid() != sid) return;
            var list = new StackPanel();
            var picker = MaruiDialog.Create(this, "도구 선택", list, out var buttons);
            if (options.Count == 0) list.Children.Add(Note("사용할 수 있는 도구가 없습니다."));
            foreach (var option in options)
                list.Children.Add(MaruiDialog.Button(Str(option, "name"), () =>
                {
                    selected = Obj("tool_id", option["tool_id"], "version", option["version"]);
                    toolName.Text = Str(option, "name") + "\n" + Str(option, "schema");
                    args.Text = "{}";
                    picker.Close();
                }));
            buttons.Children.Add(MaruiDialog.Button("취소", picker.Close));
            picker.ShowDialog();
        }));
        tools.Children.Add(Note("입력값 (JSON) · 연결된 계정으로 별도 승인 없이 실행됩니다. 비밀번호나 인증 키는 입력하지 마세요."));
        tools.Children.Add(args);
        session.SelectionChanged += (_, _) => { selected = null; toolName.Text = "도구를 선택하세요."; args.Text = "{}"; };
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
        var interval = Field(panel, "간격 반복 (분)", Str(item, "interval_minutes"), 6);
        var days = Field(panel, "요일 지정 (월 0 ~ 일 6, 쉼표로 구분)", string.Join(",", item?["days"]?.AsArray().Select(v => v?.ToString()) ?? Array.Empty<string>()), 13);
        var limit = Field(panel, "실행 횟수 (선택)", Str(item, "limit"), 5);
        var until = Field(panel, "종료 시각 (선택)", Str(item, "until"), 40);
        panel.Children.Add(SaveAction("저장", async () =>
        {
            var spec = Obj("title", title.Text.Trim(), "kind", types[kind.SelectedIndex], "content", kind.SelectedIndex == 2 ? "" : content.Text,
                "at", start.Text.Trim(), "repeat", repeats[repeat.SelectedIndex]);
            if (repeat.SelectedIndex == 7) spec["interval_minutes"] = int.Parse(interval.Text);
            if (repeat.SelectedIndex == 6) spec["days"] = new JsonArray(days.Text.Split(',').Select(d => (JsonNode?)JsonValue.Create(int.Parse(d))).ToArray());
            if (limit.Text.Trim().Length > 0) spec["limit"] = int.Parse(limit.Text);
            if (until.Text.Trim().Length > 0) spec["until"] = until.Text.Trim();
            if (notify.SelectedIndex > 0) spec["notify"] = notify.SelectedIndex == 1;
            if (kind.SelectedIndex == 1 && !string.IsNullOrWhiteSpace(model.Text)) spec["model"] = model.Text.Trim();
            if (kind.SelectedIndex == 2)
            {
                if (selected is null) throw new ArgumentException("도구를 선택하세요.");
                selected["arguments"] = JsonNode.Parse(args.Text)?.AsObject() ?? throw new ArgumentException("입력값을 확인하세요.");
                selected["clock"] = clock.IsChecked == true;
                if (MaruiDialog.Show(toolName.Text + "\n" + args.Text + "\n별도 승인 없이 실행하도록 예약할까요?", "도구 실행 예약", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                spec["tool"] = selected.DeepClone();
            }
            var path = $"{GatewayClient.SessionsPath}/{Sid()}/schedules";
            if (item is null) await _app.Gateway.PostAsync(path, spec);
            else await _app.Gateway.PutAsync(path + "/" + Str(item, "schedule_id"), spec);
            if (calendarAt is not null) { Close(); return; }
            PopPage(); PopPage(); ShowSchedules();
        }));
    });
}
