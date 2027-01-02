#if WINDOWS
using System.Net;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Documents;
using System.Windows.Media;
using Input = System.Windows.Input;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.App.Views;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;
using Xunit;
using DesktopApp = MaruiWindowsNative.App.App;

namespace MaruiWindowsNative.Tests;

public class WindowsViewTests
{
    // Avoid startup services, real credentials and network access in the WPF test host.
    private sealed class TestApp : DesktopApp
    {
        protected override void OnStartup(StartupEventArgs e) { }
    }

    private sealed class TestServer : HttpMessageHandler
    {
        public TaskCompletionSource<HttpResponseMessage> Final { get; } = new();

        public string? CreatedStyle { get; private set; }
        public bool? RequestedIntent { get; private set; }

        private async Task<HttpResponseMessage> NewChat(HttpRequestMessage request, CancellationToken ct)
        {
            var body = ParseObject(await request.Content!.ReadAsStringAsync(ct));
            JsonObject result;
            if (request.RequestUri!.AbsolutePath == "/v1/sessions")
            {
                CreatedStyle = Str(body, "chat_style");
                result = Obj("session_id", "created", "chat_style", CreatedStyle);
            }
            else
            {
                RequestedIntent = Bool(body, "show_intent");
                result = Obj("turn_id", "fresh", "status", "completed", "message", Obj("content", "답변"));
            }
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(result.ToJsonString()) };
        }

        public JsonObject AlertSettings { get; } = Obj("enabled", true, "sound", true, "preview", false, "push", true, "retention", 30);
        public int AlertWrites { get; private set; }
        public TaskCompletionSource? DelayAlert { get; set; }
        public JsonObject? ThreadChat;
        private async Task<HttpResponseMessage> FollowUp(HttpRequestMessage request, CancellationToken ct)
        {
            var data = await request.Content!.ReadAsByteArrayAsync(ct);
            Assert.Equal(data.Length, request.Content.Headers.ContentLength);
            ThreadChat = ParseObject(System.Text.Encoding.UTF8.GetString(data).Split('\n')[0]);
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(
                """{"turn_id":"attached","intent_parent":"root","status":"completed","input":{"content":"첨부 확인"},"message":{"content":"확인했습니다."}}""") };
        }
        public int PlanUpdates { get; private set; }
        public List<string> ApprovalDecisions { get; } = new();
        private async Task<HttpResponseMessage> Approve(HttpRequestMessage request, CancellationToken ct)
        {
            Assert.Equal(HttpMethod.Post,request.Method);
            ApprovalDecisions.Add(Str(ParseObject(await request.Content!.ReadAsStringAsync(ct)), "decision"));
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{}") };
        }
        public int MaintenancePreviews { get; private set; }
        public int MaintenanceChanges { get; private set; }

        private async Task<HttpResponseMessage> Maintenance(HttpRequestMessage request, CancellationToken ct)
        {
            var body = ParseObject(await request.Content!.ReadAsStringAsync(ct));
            if (body.ContainsKey("ticket") || body.ContainsKey("confirm")) MaintenanceChanges++;
            else MaintenancePreviews++;
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent("""{"ticket":"fixture","count":4,"bytes":512,"schedules":2}""")
            };
        }
        public bool RejectSave { get; set; }

        private async Task<HttpResponseMessage> SaveAlerts(HttpRequestMessage request, CancellationToken ct)
        {
            Assert.Equal(HttpMethod.Put, request.Method);
            Assert.Equal("?keep_web_push=true", request.RequestUri!.Query);
            AlertWrites++;
            if (DelayAlert != null) await DelayAlert.Task;
            if (RejectSave) return new HttpResponseMessage(HttpStatusCode.ServiceUnavailable)
                { Content = new StringContent("""{"error":{"message":"일시 장애"}}""") };
            var body = JsonNode.Parse(await request.Content!.ReadAsStringAsync(ct))!.AsObject();
            foreach (var pair in body) AlertSettings[pair.Key] = pair.Value?.DeepClone();
            return new HttpResponseMessage(HttpStatusCode.OK) {Content = new StringContent(AlertSettings.ToJsonString())};
        }

        public List<int> LimitWrites { get; } = new();
        private async Task<HttpResponseMessage> SaveLimit(HttpRequestMessage request, CancellationToken ct)
        {
            var json = await request.Content!.ReadAsStringAsync(ct);
            LimitWrites.Add(Int(JsonNode.Parse(json), "attachment_limit_mib"));
            return new HttpResponseMessage(RejectSave ? HttpStatusCode.ServiceUnavailable : HttpStatusCode.OK)
                { Content = new StringContent(json) };
        }

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            if (request.RequestUri!.AbsolutePath == "/v1/sessions/thread/chat") return FollowUp(request,ct);
            if (request.RequestUri!.AbsolutePath == "/v1/sessions/demo/turns/test/approvals/sample") return Approve(request,ct);
            if (request.Method == HttpMethod.Put && request.RequestUri!.AbsolutePath == "/v1/sessions/demo/schedules/plan1/notification")
            {
                PlanUpdates++;
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK) { Content = request.Content });
            }
            if (request.RequestUri!.AbsolutePath == "/v1/settings/general/runner/maintenance")
                return Maintenance(request, ct);
            if (request.Method == HttpMethod.Put && request.RequestUri!.AbsolutePath == "/v1/settings/general/attachment-limit")
                return SaveLimit(request, ct);
            if (request.RequestUri!.AbsolutePath == "/v1/sessions/automation/settings") return SaveAlerts(request, ct);
            if (request.RequestUri!.AbsolutePath is "/v1/sessions" or "/v1/sessions/created/chat")
                return NewChat(request, ct);
            if (request.RequestUri.AbsolutePath == "/v1/sessions/demo/turns/live") return Final.Task;
            if (request.RequestUri.AbsolutePath == "/v1/sessions/demo/chat")
                return Task.FromResult(new HttpResponseMessage(HttpStatusCode.BadRequest)
                    { Content = new StringContent("""{"error":{"message":"전송 거부"}}""") });
            string body = request.RequestUri.AbsolutePath switch
            {
                "/v1/sessions/automation/calendar" => """{"personal":true,"tools":false,"items":[]}""",
                "/v1/sessions/automation/inbox" => """
                    {"unread":1,"items":[{"id":"one","title":"아침 알림","seen":false,"preview":"읽지 않은 알림"},
                    {"id":"two","title":"어제 알림","seen":true,"preview":"읽은 알림"}]}
                    """,
                "/v1/sessions/automation/overview" => """{"sessions":[{"session_id":"demo","name":"대화"}],"data":[{"schedule_id":"plan1","notify":true,"session_id":"demo","title":"아침 일정","status":"active","next_run_at":"2030-01-01T00:00:00Z","repeat_label":"매일","content":"알림"}],"settings":{"enabled":true}}""",
                "/v1/tool-library/sessions" or "/v1/tool-library/shares" or "/v1/tool-library/diagnostics" => """{"items":[]}""",
                "/v1/tool-library/sdk" => """{"items":[{"kind":"builtin","name":"gateway.demo.read","description":"SDK 예제","channels":["general"],"contract":"read()"},{"kind":"builtin","name":"gateway.files.list","summary":"파일"}]}""",
                "/v1/tool-library" => """{"tools":[{"id":"example","name":"샘플 도구","kind":"script","configurable":true}],"configuration":{"rules":{}}}""",
                "/v1/skills" => """{"revision":2,"skills":[{"name":"분석 스킬","id":"one","content":"# Skill","files":[{"path":"scripts/convert.py","content":"pass"}]}]}""",
                "/v1/tool-library/vault" => """{"items":[{"id":"one","label":"연습 계정","category":"일반","fields":[]}],"links":[{"tool_id":"link","target":"보관함 항목","item":"one","mode":"ask","scope":"general"}],"tools":[{"id":"link","name":"예시 도구","scopes":[{"id":"general"}]}],"revision":"fixture"}""",
                "/v1/settings/general/runner/execution" => """{"slots":6,"occupied":3,"waiting":2,"oldest_seconds":122}""",
                "/v1/settings/general/storage" => """{"chat":42,"sessions":[],"workspace":24}""",
                "/v1/settings/memory/search-folders" => """{"search_folders":[{"path":"meetings/","enabled":false},{"path":"meetings/empty/","enabled":true,"inherited":true}]}""",
                "/v1/settings/memory/documents" => """{"search_folders":[{"path":"meetings/","enabled":true},{"path":"meetings/empty/","enabled":true}],"paths":["AGENTS.md","IDENTITY.md","SOUL.md","USER.md","preferences/user.md","instructions/doc.md","knowledge/history.md","meetings/empty/"]}""",
                "/v1/settings/lab" => """{"shared_ai_include_context":true}""",
                "/v1/improvements" => """{"items":[{"id":1,"title":"예시 제목","content":"예시 의견","created_at":1800000000}]}""",
                "/v1/friends" => """{"me":{"display_name":"테스트"},"incoming":[],"outgoing":[],"friends":[{"friend_name":"연습 친구","friendship_id":"example","is_master":true,"shared_session_id":"peer"}]}""",
                "/v1/settings/general" => """{"attachment_limit_mib":500}""",
                "/v1/settings/general/runner/channels" or "/v1/settings/general/runner/storage" => """{"channels":{"general":true},"enabled":true,"manage":true,"capacity":{"total":2048,"used":1024,"free":1024}}""",
                "/v1/settings/first-setup" => """{"reply":"첫 설정을 저장했어요."}""",
                "/v1/sessions/thread" => """{"session_id":"thread","chat_style":"intent"}""",
                "/v1/sessions/thread/tool-jobs" => """{"jobs":[]}""",
                "/v1/sessions/thread/history" => """
                    {"data":[
                      {"turn_id":"root","status":"completed","intent_chip":{"title":"일정 확인","keywords":["오늘","오후"]},
                       "input":{"content":"일정 알려줘"},"message":{"content":"회의는 2시입니다."},
                       "token_totals":{"input_tokens":1000,"output_tokens":55},
                       "token_details":{"total":{"input_tokens":1000,"cached_input_tokens":900,"output_tokens":55},
                         "main":{"input_tokens":1000,"cached_input_tokens":900,"output_tokens":55,"model_calls":1,"reasoning_output_tokens":5},"models":["Luna"]}},
                      {"turn_id":"reply","intent_parent":"root","status":"completed","created_at":"2026-12-28T15:15:00Z",
                       "input":{"content":"회의 장소와 준비물도 알려줘."},"message":{"content":"회의실에서 진행합니다. 노트북을 준비하세요."}},
                      {"turn_id":"resume","intent_parent":"root","status":"completed","input":null,
                       "message":{"content":"연결 후 응답"}}
                    ]}
                    """,
                "/v1/sessions/pick" => """{"session_id":"pick","chat_style":"original"}""",
                "/v1/sessions/pick/tool-jobs" => """{"jobs":[]}""",
                "/v1/sessions/pick/history" => """
                    {"data":[{"turn_id":"ask","status":"completed","input":{"content":"질문"},
                      "message":{"content":"어느 날인가요?","clarification":{"question":"어느 날인가요?","options":["내일","모레"]}}}]}
                    """,
                "/v1/sessions/pick/chat" => """{"turn_id":"chosen","status":"completed","input":null,"message":{"content":"진행합니다."}}""",
                "/v1/sessions/demo" => """{"session_id":"demo","pending_turns":[{"turn_id":"live","status":"running","input":{"content":"새 질문"}}]}""",
                "/v1/sessions/demo/tool-jobs" => """{"jobs":[{"job_id":"job1","turn_id":"old","status":"completed","name":"데이터 집계","result":"완료"}]}""",
                "/v1/sessions/demo/history" => """{"data":[{"turn_id":"old","created_at":"2026-01-01T00:00:00Z","completed_at":"2026-01-01T00:01:00Z","intent_chip":{"title":"저장된 요청","keywords":["오늘","일정"]},"status":"completed","message":{"content":"저장된 답변"},"input":{"content":"질문","attachments":[{"name":"사진.jpg","kind":"image","url":"/photo"},{"name":"문서.pdf","kind":"file","url":"/pdf"}]}}]}""",
                "/v1/sessions/demo/turns/live/events" => """
                    id: 1
                    event: message.delta
                    data: {"delta":"생성 중"}

                    id: 2
                    event: turn.report
                    data: {"report":{"current":"이전 단계"}}

                    id: 3
                    event: turn.progress
                    data: {"stage":"tool_returned"}

                    event: work.history
                    data: {"revision":1,"items":[{"label":"예제 작업","status":"호출 완료"}]}

                    event: work.jobs
                    data: {"jobs":[{"name":"예제 도구","job_id":"demo-tool","status":"running"}]}

                    id: 4
                    event: turn.completed
                    data: {}


                    """,
                _ => throw new InvalidOperationException(request.RequestUri.AbsolutePath)
            };
            if (request.RequestUri.AbsolutePath == "/v1/sessions/automation/overview")
            {
                var overview = JsonNode.Parse(body)!.AsObject();
                overview["settings"] = AlertSettings.DeepClone();
                body = overview.ToJsonString();
            }
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(body) });
        }
    }

    private static IEnumerable<T> Find<T>(DependencyObject parent) where T : DependencyObject
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(parent); ++i)
        {
            var child = VisualTreeHelper.GetChild(parent, i);
            if (child is T match) yield return match;
            foreach (var other in Find<T>(child)) yield return other;
        }
    }

    [Fact]
    public async Task RendersAnswersDrawerAndRoundedMenus()
    {
        var result = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var thread = new Thread(() =>
        {
            try { CheckViews(); result.TrySetResult(); }
            catch (Exception ex) { result.TrySetException(ex); }
        }) { IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        // The STA renders the full gallery at four DPI levels before exercising tray recovery.
        await result.Task.WaitAsync(TimeSpan.FromMinutes(2));
    }

    // Only render the synthetic fixture subtree, never the desktop or an account window.
    private static void Snapshot(FrameworkElement fixture, string name, int dpi = 96)
    {
        var directory = Environment.GetEnvironmentVariable("MARUI_UI_SNAPSHOTS");
        if (string.IsNullOrWhiteSpace(directory)) return;
        Directory.CreateDirectory(directory);
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(fixture.ActualWidth*dpi/96), (int)Math.Ceiling(fixture.ActualHeight*dpi/96),
            dpi, dpi, PixelFormats.Pbgra32);
        // The fixture is arranged at the origin inside a Viewbox, independent of the runner desktop.
        bitmap.Render(fixture);
        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = File.Create(Path.Combine(directory, name + ".png"));
        encoder.Save(stream);
        if (fixture is Grid or SessionDrawerControl)
        {
            var pixel = new byte[4];
            foreach (var (x, y) in new[] { (1, 1), (bitmap.PixelWidth - 2, bitmap.PixelHeight - 2) })
            {
                bitmap.CopyPixels(new Int32Rect(x, y, 1, 1), pixel, 4, 0);
                Assert.True(pixel[3] == 255, $"{name} clipped at {x},{y}");
            }
        }
    }

    private static void CheckViews()
    {
        var root = Directory.CreateTempSubdirectory();
        var app = new TestApp();
        app.ShutdownMode = ShutdownMode.OnExplicitShutdown;
        app.Resources = new ResourceDictionary
        {
            Source = new Uri("pack://application:,,,/MaruiWindowsNative;component/AppResources.xaml")
        };
        var prefs = new LocalPreferences(root.FullName);
        prefs.BindAccount("test");
        prefs.SaveTags(new[] { new SessionTag("여행", "#356789", new() { "demo" }) });
        var theme = new ThemeManager(prefs);
        using var handler = new TestServer();
        using var gateway = new GatewayClient("https://gateway.test", handler);
        typeof(DesktopApp).GetProperty("Prefs")!.SetValue(app, prefs);
        typeof(DesktopApp).GetProperty("Gateway")!.SetValue(app, gateway);
        typeof(DesktopApp).GetProperty("Theme")!.SetValue(app, theme);
        theme.ReloadAndApply();
        var chat = new ChatPaneControl(app);
        var drawer = new SessionDrawerControl(app);
        var combo = new ComboBox { Items = { "Original", "의도 칩" }, SelectedIndex = 0, Width = 220 };
        var panel = new DockPanel();
        DockPanel.SetDock(combo, Dock.Top);
        // Dock the drawer first so its snapshot starts at (0, 0), above the combo's offset.
        panel.Children.Add(drawer);
        panel.Children.Add(combo);
        panel.Children.Add(chat);
        var window = new Window { Content = panel, Width = 1030, Height = 720, ShowInTaskbar = false };
        try
        {
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(app.Dispatcher));
            window.Show();
            void Flush()
            {
                app.Dispatcher.Invoke(() => { }, DispatcherPriority.ApplicationIdle);
                window.UpdateLayout();
            }
            foreach (string? choice in new string?[] { null, "original", "intent" })
            {
                var picker = new NewChatDialog { Owner = window };
                var choices = new List<Button>();
                picker.ContentRendered += (_, _) =>
                {
                    choices.AddRange(Find<Button>(picker).Where(b => b.Tag is "intent" or "original"));
                    var button = Find<Button>(picker).FirstOrDefault(b =>
                        choice == null ? b.IsCancel : Equals(b.Tag, choice));
                    if (button == null || button.IsCancel) picker.Close();
                    else button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                };
                picker.ShowDialog();
                Assert.Equal(2, choices.Count);
                Assert.Equal(choice, picker.SelectedStyle);
                if (choice is null) Assert.Null(handler.CreatedStyle);
                else
                {
                    var draft = new ChatPaneControl(app);
                    _ = draft.OpenSessionAsync("", choice);
                    var send = draft.SendMessageAsync("질문", null);
                    Flush();
                    Assert.True(send.IsCompletedSuccessfully);
                    Assert.Equal(choice, handler.CreatedStyle);
                    Assert.Equal(choice == "intent", handler.RequestedIntent);
                }
                Assert.All(choices, b => Assert.True(b.ActualWidth > 0 && Math.Abs(b.ActualWidth-b.ActualHeight) <= 1));
            }
            var active = Obj("session_id", "demo", "name", "고정 대화", "pinned_at", "2026-01-01T00:00:00Z");
            drawer.UpdateData(new() { active }, new() { Obj("shared_session_id", "shared", "friend_name", "친구") },
                1, true, new(), active, false);
            Flush();
            foreach (var icon in new[] { "add_item", "card_graph", "clock", "eraser", "filter", "help", "person_add",
                "resume", "schedule_pause", "schedule_run", "selected", "stop", "tag_dot", "work_list" })
                Assert.IsType<Viewbox>(app.FindResource("Icon_" + icon));
            var labels = Find<TextBlock>(drawer).Select(t => t.Text).ToList();
            foreach (string name in new[] { "대화 세션", "고정된 세션", "고정 대화", "열림", "태그", "여행", "친구", "일반 세션" })
                Assert.Contains(name, labels);
            Assert.Single(labels, x => x == "고정 대화");
            var entry = Find<Button>(drawer).Single(b => Equals(b.ToolTip, "설정"));
            Assert.InRange(entry.ActualWidth, 60d, 159d);
            Assert.True(entry.ActualHeight >= 44);
            Assert.True(entry.TranslatePoint(new Point(), drawer).X < 20);
            Snapshot(drawer, "drawer");
            var folder = Find<Button>(drawer).First(b => System.Windows.Automation.AutomationProperties.GetName(b).StartsWith("여행 "));
            folder.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Flush();
            Assert.Equal(2, Find<TextBlock>(drawer).Count(t => t.Text == "고정 대화"));
            Snapshot(drawer, "drawer-expanded");
            var picked = "";
            drawer.SessionSelected += id => picked = id;
            Find<Button>(drawer).Last(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="고정 대화")
                .RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Assert.Equal("demo",picked);
            chat.ConfigureEnvironment(new(), new(), false,
                Obj("defaults", Obj("name", "마루이", "address", "사용자", "personality", "친절하게")));
            Flush();
            _ = chat.OpenSessionAsync("");
            Flush();
            var setupHost = (StackPanel)chat.FindName("FirstSetupHost");
            Assert.Contains(Find<TextBox>(setupHost), field => field.Text == "마루이");
            Find<Button>(setupHost).Single(b => Equals(b.Content, "제출")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Flush();
            Assert.Contains(Find<TextBlock>(setupHost), label => label.Text == "첫 설정을 저장했어요.");
            var pick = chat.OpenSessionAsync("pick");
            Flush();
            Assert.True(pick.IsCompletedSuccessfully);
            var form = Assert.Single(Find<ClarificationControl>(chat));
            var option = Find<CheckBox>(form).First();
            Assert.Equal(2, Find<System.Windows.Shapes.Ellipse>(option).Count());
            var sendChoice = Find<Button>(form).Single(b => Equals(b.Content, "답변 보내기"));
            Assert.False(sendChoice.IsEnabled);
            option.IsChecked = true;
            chat.RefreshView();
            Flush();
            Assert.Same(form, Assert.Single(Find<ClarificationControl>(chat)));
            Assert.True(sendChoice.IsEnabled);
            sendChoice.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Flush();
            Assert.Empty(Find<ClarificationControl>(chat));
            Assert.DoesNotContain(Find<TextBlock>(chat), b => b.Text == "내일");
            Assert.Contains(Find<RichTextBox>(chat), r =>
                new TextRange(r.Document.ContentStart, r.Document.ContentEnd).Text.Trim() == "진행합니다.");
            var load = chat.OpenSessionAsync("demo");
            Flush();
            Assert.True(load.IsCompletedSuccessfully);
            Assert.Contains(Find<RichTextBox>(chat), r =>
                new TextRange(r.Document.ContentStart, r.Document.ContentEnd).Text.Trim() == "생성 중");
            var live = Assert.Single(Find<LiveProgress>(chat));
            Assert.Contains(Find<TextBlock>(chat),b=>b.Text=="마루이");
            Assert.Equal(3,Find<System.Windows.Shapes.Ellipse>(live).Count());
            Assert.Contains(Find<TextBlock>(live),b=>b.Text=="도구 호출 후 모델 응답 대기 중");
            Assert.DoesNotContain(Find<TextBlock>(live),b=>b.Text=="이전 단계");
            Assert.Contains(Find<TextBlock>(chat),b=>b.Text=="예제 도구 · 실행 중");
            Assert.Contains(Find<Button>(chat),b=>Equals(b.Content,"실행 취소"));
            Snapshot(panel, "live-progress");
            handler.Final.SetResult(new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent("""{"turn_id":"live","status":"completed","message":{"content":"완료된 답변"}}""")
            });
            Flush();
            foreach (string mode in new[] { "original", "intent" })
            {
                prefs.SetGlobal("marui-chat-style", mode);
                chat.RefreshView();
                Flush();
                Assert.Empty(Find<LiveProgress>(chat));
                Assert.DoesNotContain(Find<TextBlock>(chat),b=>b.Text=="예제 도구 · 실행 중");
                var answers = Find<RichTextBox>(chat).Where(r => r.IsVisible && r.ActualHeight > 0)
                    .Select(r => new TextRange(r.Document.ContentStart, r.Document.ContentEnd).Text.Trim()).ToList();
                Assert.Contains(Find<Button>(chat), b => Equals(b.Content, "결과 보기"));
                if (mode == "original")
                {
                    Assert.Contains(Find<TextBlock>(chat), t=>t.Text=="2026. 01.01 09:00");
                    Assert.Contains(Find<TextBlock>(chat), t=>t.Text=="2026. 01.01 09:01");
                    var sentFile = Find<TextBlock>(chat).Single(t => t.Text == "문서.pdf");
                    Assert.Equal(prefs.FontSize * 2d, sentFile.FontSize, 4);
                }
                Assert.Contains("저장된 답변", answers);
                Assert.Contains("완료된 답변", answers);
            }
            var summary = Find<Button>(chat).Single(b => b.Content is TextBlock { Text: "저장된 요청" });
            var heading = Assert.IsAssignableFrom<Panel>(summary.Parent);
            var chip = Assert.IsType<StackPanel>(heading.Parent);
            var stamp = Assert.Single(heading.Children.OfType<TextBlock>());
            var arrow = heading.Children.OfType<Button>().Single(b => Equals(b.ToolTip, "원문 펼치기"));
            Assert.Equal(5, stamp.Text.Length);
            Assert.True(summary.TranslatePoint(new Point(summary.ActualWidth, 0), heading).X <
                stamp.TranslatePoint(new Point(), heading).X);
            var title = Assert.IsType<TextBlock>(summary.Content);
            Assert.Equal(TextTrimming.CharacterEllipsis, title.TextTrimming);
            var tag = Find<TextBlock>(chip).Single(t => t.Text == "#오늘");
            var secondTag = Find<TextBlock>(chip).Single(t => t.Text == "#일정");
            foreach (var item in new[] { tag, secondTag })
            {
                var badge = Assert.IsType<Border>(item.Parent);
                var center = badge.TranslatePoint(new Point(0, badge.ActualHeight / 2), heading).Y;
                Assert.InRange(Math.Abs(center - summary.ActualHeight / 2), 0, 1);
                Assert.Equal(item == tag ? "#FFD6EFE6" : "#FFE9E3FA", badge.Background.ToString());
                Assert.Equal(item == tag ? "#FF205F50" : "#FF58428C", item.Foreground.ToString());
            }
            Assert.True(tag.TranslatePoint(new Point(), heading).X >= summary.ActualWidth);
            double singleHeight = heading.ActualHeight;
            heading.Width = 145;
            Flush();
            Assert.True(tag.TranslatePoint(new Point(), chip).Y >= summary.ActualHeight);
            Assert.True(heading.ActualHeight > singleHeight);
            heading.ClearValue(FrameworkElement.WidthProperty);
            Flush();
            Assert.Equal(singleHeight, heading.ActualHeight);
            var plain = Find<Button>(chat).Single(b => b != summary && Equals(b.ToolTip, "AI 답변 접기"));
            var plainRow = Assert.IsAssignableFrom<Panel>(plain.Parent);
            Assert.Equal(plainRow.ActualHeight, Assert.IsType<StackPanel>(plainRow.Parent).ActualHeight);
            var saved = Find<RichTextBox>(chat).Single(r =>
                new TextRange(r.Document.ContentStart, r.Document.ContentEnd).Text.Trim() == "저장된 답변");
            void ClickChip(Button button)
            {
                button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                Flush();
            }
            void AssertRequestHidden() => Assert.DoesNotContain(Find<TextBlock>(chip),
                t => t.IsVisible && (t.Text is "질문" or "사진.jpg" or "문서.pdf"));
            AssertRequestHidden();
            ClickChip(summary);
            Assert.False(saved.IsVisible);
            AssertRequestHidden();
            ClickChip(arrow);
            var raw = Find<TextBlock>(chip).Single(t => t.Text == "질문");
            var files = Find<TextBlock>(chip).Where(t => t.Text is "사진.jpg" or "문서.pdf").ToList();
            Assert.Equal(new[] { "사진.jpg", "문서.pdf" }, files.Select(f => f.Text));
            Assert.True(raw.IsVisible);
            Assert.False(saved.IsVisible);
            Assert.Equal(TextWrapping.NoWrap, title.TextWrapping);
            Assert.Equal(prefs.FontSize * .94 * .8, raw.FontSize, 4);
            var viewport = Find<ScrollViewer>(chip).Single(v => v.Content == raw.Parent);
            Assert.Equal(raw.LineHeight * 5, viewport.MaxHeight, 4);
            Assert.Equal(ScrollBarVisibility.Auto, viewport.VerticalScrollBarVisibility);
            Assert.All(files, file =>
            {
                Assert.True(file.IsVisible);
                Assert.Equal(raw.FontSize * 1.1, file.FontSize, 4);
                Assert.Equal(FontWeights.Bold, file.FontWeight);
                Assert.Contains(file.TextDecorations, d => d.Location == TextDecorationLocation.Underline);
            });
            ClickChip(Find<Button>(chip).Single(b => b.Content == files[0]));
            var viewer = Window.GetWindow(chat).OwnedWindows.OfType<MediaViewerWindow>().Single();
            Assert.Equal(WindowState.Maximized, viewer.WindowState);
            viewer.Close();
            Assert.True(files[1].TranslatePoint(new Point(), chip).Y > files[0].TranslatePoint(new Point(), chip).Y);
            foreach (string label in new[] { "원문 복사", "다시 보내기", "편집" })
            {
                var action = Find<Button>(chip).Single(b => Equals(b.ToolTip, label));
                Assert.True(action.IsVisible);
                Assert.Equal(12d, Assert.IsType<Viewbox>(action.Content).Width);
            }
            ClickChip(summary);
            Assert.True(saved.IsVisible);
            Assert.True(raw.IsVisible);
            ClickChip(arrow);
            Assert.False(raw.IsVisible);
            Assert.All(files, file => Assert.False(file.IsVisible));
            Assert.True(saved.IsVisible);
            var prompt = (TextBox)chat.FindName("PromptBox");
            prompt.Text = "보존할 요청";
            ((Button)chat.FindName("SendBtn")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            Flush();
            Assert.Equal("보존할 요청", prompt.Text);
            Assert.True(prompt.IsVisible);
            _ = chat.OpenSessionAsync("");
            Flush();
            Assert.Empty(prompt.Text);
            combo.IsDropDownOpen = true;
            Flush();
            var popup = Assert.IsType<Popup>(combo.Template.FindName("PART_Popup", combo));
            Assert.True(popup.IsOpen);
            Assert.True(Assert.IsType<Border>(popup.Child).CornerRadius.TopLeft > 0);
            Assert.NotNull(combo.ItemContainerGenerator.ContainerFromIndex(1));
            Assert.Contains(Find<TextBlock>(popup.Child), t => t.Text == "의도 칩");
            combo.SelectedIndex = 1;
            combo.IsDropDownOpen = false;
            var startButton = Find<Button>(drawer).Single(b => System.Windows.Automation.AutomationProperties.GetName(b) == "새 대화 시작");
            var outline = Assert.IsType<Border>(startButton.Template.FindName("Frame", startButton));
            Assert.Equal(12d, outline.CornerRadius.TopLeft);
            Assert.Equal(((SolidColorBrush)app.Resources["PrimaryBrush"]).Color, ((SolidColorBrush)outline.BorderBrush).Color);
            var secretBody = new StackPanel();
            secretBody.Children.Add(new Border { Height = 500 });
            var readApproval = VaultPolicy.Add(secretBody, null);
            var secureWindow = MaruiDialog.Create(window, "보안 입력", secretBody, out var decisions, 360);
            decisions.Children.Add(MaruiDialog.Button("저장하고 이어서 진행", () => {}));
            secureWindow.MaxHeight = 340;
            secureWindow.Show();
            Flush();
            var policyMode = secretBody.Children.OfType<ComboBox>().Single();
            Assert.Equal("ask", Str(readApproval(), "mode"));
            policyMode.BringIntoView();
            Flush();
            policyMode.IsDropDownOpen = true;
            Flush();
            var policyPopup = Assert.IsType<Popup>(policyMode.Template.FindName("PART_Popup", policyMode));
            Assert.True(policyPopup.IsOpen);
            Assert.Contains(Find<TextBlock>(policyPopup.Child), t => t.Text == "자동 승인" && t.IsVisible);
            policyMode.SelectedIndex = 2;
            policyMode.IsDropDownOpen = false;
            Flush();
            Assert.Equal("auto", Str(readApproval(), "mode"));
            policyMode.SelectedIndex = 1;
            Flush();
            Assert.Equal("conditional", Str(readApproval(), "mode"));
            Assert.True(decisions.IsVisible);
            secureWindow.Close();
            Flush();
            var menu = new ContextMenu { PlacementTarget = combo, Items = { new MenuItem { Header = "수정" } } };
            menu.IsOpen = true;
            Flush();
            Assert.Contains(Find<Border>(menu), b => b.CornerRadius.TopLeft == 14);
            menu.IsOpen = false;
            var surface = new Grid { Background = Brushes.White, Width = 390, Height = 844,
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top };
            // A hosted Windows worker can have less than 844 DIPs of vertical space.
            // Arrange the content at its requested logical size and scale only the outer host.
            window.Content = new Viewbox { Child = surface, Stretch = Stretch.Uniform, StretchDirection = StretchDirection.DownOnly };
            ApprovalCardControl Approval(bool temporary, bool account, string mode = "ask")
            {
                var card = new ApprovalCardControl(gateway, theme, "demo", Obj("turn_id","test"),
                    Obj("id","sample","title","검증된 도구 실행 · 예제","single_use",true,
                        "execution",Obj("mode",mode),"temporary_secret",temporary,
                        "vault_confirmation",account,"vault_auto_available",account), _ => {}, () => {});
                surface.Children.Clear();
                surface.Children.Add(card);
                card.VerticalAlignment = VerticalAlignment.Top;
                Flush();
                return card;
            }
            var expansion = new ApprovalCardControl(gateway, theme, "demo", Obj("turn_id","test"),
                Obj("id","sample","skill_edit",true,"sdk_expansion",true,"single_use",true,
                    "details","추가 SDK · gateway.network"), _ => {}, () => {});
            surface.Children.Add(expansion);
            Flush();
            Assert.Contains(Find<Button>(expansion), b => Equals(b.Content,"수정 및 이후 실행 허용"));
            Assert.DoesNotContain(Find<Button>(expansion), b => Equals(b.Content,"이 세션에서 수정 허용"));
            var verified = Approval(false,false);
            Snapshot(surface,"verified-tool");
            ClickChip(Find<Button>(verified).Single(b => Equals(b.Content,"자동 승인")));
            var both = Approval(false,true);
            Assert.Contains(Find<Button>(both), b => Equals(b.Content,"도구 자동 승인"));
            Snapshot(surface,"verified-account");
            ClickChip(Find<Button>(both).Single(b => Equals(b.Content,"비밀값 자동 승인")));
            Assert.Equal(new[]{"tool_auto","vault_auto"},handler.ApprovalDecisions);
            Assert.DoesNotContain(Find<Button>(Approval(true,true)), b => b.Content?.ToString()?.Contains("자동 승인") == true);
            Assert.DoesNotContain(Find<Button>(Approval(false,true,"auto")), b => Equals(b.Content,"도구 자동 승인"));
            surface.Children.Clear();
            CheckMarkdownCopy(surface, theme, Flush);
            var thread = new ChatPaneControl(app);
            surface.Children.Add(thread);
            Flush();
            prefs.SetGlobal("marui-chat-style", "original");
            var loading = thread.OpenSessionAsync("thread");
            Flush();
            Assert.True(loading.IsCompletedSuccessfully);
            var scroll = (ScrollViewer)thread.FindName("ChatScroll");
            var transcript = (StackPanel)thread.FindName("TranscriptHost");
            var pencil = (Button)thread.FindName("NewTopicFab");
            void CheckTopicClearance()
            {
                Assert.True(pencil.IsVisible);
                var top = pencil.TranslatePoint(new Point(), thread).Y;
                Assert.True(scroll.TranslatePoint(new Point(0,scroll.ActualHeight), thread).Y <= top);
                var send = Find<Button>(transcript).Last(b => Equals(b.ToolTip, "후속 질문 보내기"));
                scroll.ScrollToEnd();
                Flush();
                Assert.True(send.TranslatePoint(new Point(0,send.ActualHeight), thread).Y < top);
            }
            CheckTopicClearance();
            surface.Height = 390;
            Flush();
            CheckTopicClearance();
            Snapshot(surface, "thread-bottom");
            surface.Height = 844;
            scroll.ScrollToTop();
            Flush();
            CheckComposition(Find<TextBox>(transcript).First(box => !box.IsReadOnly && box.AcceptsReturn));
            var spacer = new Border { Height = 2000 };
            transcript.Children.Add(spacer);
            Flush();
            var positions = new List<double>();
            thread.ReadingScrolled += (dy, y) => positions.Add(y);
            var wheel = new Input.MouseWheelEventArgs(Input.Mouse.PrimaryDevice, 0, -120)
                { RoutedEvent=Input.Mouse.PreviewMouseWheelEvent };
            Find<RichTextBox>(transcript).First().RaiseEvent(wheel);
            Flush();
            Assert.True(wheel.Handled);
            if (SystemParameters.WheelScrollLines != 0) Assert.True(scroll.VerticalOffset > 0);
            scroll.ScrollToVerticalOffset(26);
            Flush();
            Assert.Equal(26d, scroll.VerticalOffset);
            Assert.NotEmpty(positions);
            thread.SetHeaderOffset(26);
            Flush();
            Assert.Equal(26d, transcript.Margin.Top);
            scroll.ScrollToTop();
            Flush();
            thread.SetHeaderOffset(0);
            transcript.Children.Remove(spacer);
            Flush();
            var question = Find<TextBox>(thread).Single(b => b.Text == "회의 장소와 준비물도 알려줘.");
            var request = Assert.IsType<StackPanel>(question.Parent);
            var requestBox = Assert.IsType<Border>(request.Parent);
            var threadAnswers = Assert.IsType<StackPanel>(requestBox.Parent);
            Assert.Same(requestBox, Assert.Single(threadAnswers.Children.OfType<Border>()));
            Assert.True(threadAnswers.Children.IndexOf(requestBox) + 2 < threadAnswers.Children.Count - 1);
            Assert.True(question.IsVisible && question.IsReadOnly && question.ActualHeight > 0);
            Assert.Equal(FontWeights.Bold, question.FontWeight);
            Assert.Equal((double)prefs.CardFontSize, question.FontSize);
            Assert.Equal(new Thickness(3, 0, 0, 0), requestBox.BorderThickness);
            Assert.Equal(8d, requestBox.Padding.Left);
            Assert.Equal(0d, requestBox.Padding.Right);
            var threadBody = Assert.IsType<StackPanel>(threadAnswers.Parent);
            var threadChip = Assert.IsType<Border>(threadBody.Children[0]);
            var topicGrid = Assert.IsAssignableFrom<Grid>(threadBody.Parent);
            Assert.Equal(36d, topicGrid.ColumnDefinitions[0].Width.Value);
            Assert.Equal(16d, topicGrid.ColumnDefinitions[2].Width.Value);
            Assert.Equal(threadChip.TranslatePoint(new Point(), transcript).X,
                requestBox.TranslatePoint(new Point(), transcript).X, 3);
            Assert.Equal(threadChip.ActualWidth, requestBox.ActualWidth, 3);
            Assert.Equal(threadChip.TranslatePoint(new Point(threadChip.ActualWidth, 0), transcript).X,
                request.TranslatePoint(new Point(request.ActualWidth, 0), transcript).X, 3);
            var author = Find<TextBlock>(request).Single(t => t.Text == "나");
            Assert.True(question.TranslatePoint(new Point(), request).Y > author.TranslatePoint(new Point(), request).Y);
            Assert.Contains(Find<TextBlock>(request), t => t.Text == "2026. 12.29 00:15");
            Assert.Contains(Find<Button>(request), b => Equals(b.ToolTip, "복사"));
            var usage = Find<Button>(thread).Single(b => Equals(b.ToolTip, "토큰 사용량 펼치기"));
            var line = Assert.IsType<TextBlock>(usage.Content);
            Assert.Equal("✓ 작업 · 완료 [↓ 55 / ↑ 100 / C 900]", line.Text);
            Snapshot(surface, "thread-390");
            foreach (var dpi in new[]{120,144,192}) Snapshot(surface,$"thread-390-{dpi}dpi",dpi);
            ClickChip(usage);
            Assert.Contains("총 토큰 1,055", line.Text);
            Assert.Same(window, Window.GetWindow(line));
            Snapshot(surface, "tokens-390");
            ClickChip(usage);
            Assert.DoesNotContain("총 토큰", line.Text);
            using var trays = new TrayNotificationPresenter();
            using var notifications = new BackgroundNotificationService(gateway, new DpapiKeyStore(root.FullName), prefs, trays);
            typeof(DesktopApp).GetProperty("Notifications")!.SetValue(app, notifications);
            var settings = new SettingsPanel(app, new() { Obj("backend","codex","id","demo","reasoning_efforts",new[]{"low","high"}) });
            thread.IsEnabled = false;
            surface.Children.Add(settings);
            Flush();
            var entries = Find<Button>(settings).Where(b => b.Content is DockPanel)
                .Select(System.Windows.Automation.AutomationProperties.GetName).Where(s=>s.Length>0).ToList();
            Assert.Equal(new[] { "일반 설정","대화 세션","예약 및 자동 메시지","알림 설정","일반 옵션","글꼴","테마","채팅창",
                "스킬 라이브러리","Secret 및 Key","Gateway SDK","Task Runner","Tool Runner","친구 관리","실험실","개선 요구사항" }, entries);
            Snapshot(surface, "settings-390");
            surface.Width = 600;
            Flush();
            Assert.Contains(Find<ScrollViewer>(settings), v => v.IsVisible && v.GetType().Name == "MenuPage");
            Assert.Contains(Find<ComboBox>(settings), c => c.IsVisible);
            surface.Width = 640;
            Flush();
            Assert.Equal(640d, settings.Surface.ActualWidth);
            surface.Width = 641;
            Flush();
            Assert.Equal(609d, settings.Surface.ActualWidth);
            surface.Width = 900;
            surface.Height = 600;
            Flush();
            Assert.Same(window, Window.GetWindow(settings));
            Assert.Equal(868d, settings.Surface.ActualWidth);
            Assert.Equal(510d, settings.Surface.ActualHeight);
            Assert.Contains(Find<ComboBox>(settings), c => c.IsVisible);
            Assert.Contains(Find<TextBlock>(settings), b => b.Text == "일반 설정" && b.IsVisible);
            var settingsMenu = Find<ScrollViewer>(settings).Single(v => v.IsVisible && v.GetType().Name == "MenuPage");
            Assert.Equal(8d, settingsMenu.Padding.Right);
            Assert.True(settingsMenu.ScrollableHeight > 0);
            Snapshot(surface, "settings-900");
            foreach (var dpi in new[]{120,144,192}) Snapshot(surface,$"settings-900-{dpi}dpi",dpi);
            Assert.Equal(20d, settings.Surface.CornerRadius.TopLeft);
            Button RailEntry(string title) => Find<Button>(settings).Single(b => b.Content is DockPanel &&
                System.Windows.Automation.AutomationProperties.GetName(b)==title);
            var displayEntry = RailEntry("일반 옵션");
            displayEntry.BringIntoView();
            ClickChip(displayEntry);
            var sizeControl = Find<Slider>(settings).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="화면 글자 크기");
            Assert.True(sizeControl.IsVisible);
            Assert.True(displayEntry.TranslatePoint(new Point(displayEntry.ActualWidth,0), surface).X <
                sizeControl.TranslatePoint(new Point(), surface).X);
            Assert.Single(app.Windows.OfType<Window>(), w=>w.IsVisible);
            Snapshot(surface,"wide-switch");
            void MouseNavigate(Input.MouseButton button)
            {
                var mouse = new Input.MouseButtonEventArgs(Input.Mouse.PrimaryDevice, 0, button) { RoutedEvent=Input.Mouse.PreviewMouseDownEvent };
                settings.RaiseEvent(mouse);
                Flush();
                Assert.True(mouse.Handled);
            }
            foreach (var category in new[]{"Secret 및 Key", "Task Runner"})
            {
                ClickChip(RailEntry(category));
                MouseNavigate(Input.MouseButton.XButton1);
                Assert.True(RailEntry("일반 옵션").IsVisible);
                Assert.False(sizeControl.IsVisible);
                Assert.Contains(Find<ComboBox>(settings), c => c.IsVisible);
                MouseNavigate(Input.MouseButton.XButton2);
                Assert.True(RailEntry(category=="Task Runner" ? "상태 보기" : "비밀값 목록").IsVisible);
                if (category=="Secret 및 Key")
                {
                    ClickChip(RailEntry("도구 연결 관리"));
                    Snapshot(surface, "vault-links");
                    ClickChip(RailEntry("사용 현황"));
                    Snapshot(surface, "vault-usage");
                }
                ClickChip(Find<Button>(settings).Single(b => Equals(b.ToolTip, "뒤로") && b.IsVisible));
                Assert.True(RailEntry("일반 설정").IsVisible);
                Assert.False(sizeControl.IsVisible);
                Assert.Contains(Find<ComboBox>(settings), c => c.IsVisible);
            }
            ClickChip(RailEntry("일반 설정"));
            Assert.False(sizeControl.IsVisible);
            Assert.Contains(Find<ComboBox>(settings),c=>c.IsVisible);
            surface.Width = 390;
            Flush();
            Assert.Equal(390d, settings.Surface.ActualWidth);
            Assert.Equal(600d, settings.Surface.ActualHeight);
            Assert.Equal(0d, settings.Surface.CornerRadius.TopLeft);
            settings.Back();
            Flush();
            void Visit(string menu, params string[] labels)
            {
                var row = Find<Button>(settings).Single(b => b.Content is DockPanel d && d.Children.OfType<TextBlock>().Any(l => l.Text == menu));
                row.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                Flush();
                var visible = Find<TextBlock>(settings).Select(t => t.Text).Concat(Find<Button>(settings).Select(b => b.Content as string)).ToList();
                foreach (var label in labels) Assert.Contains(label, visible);
                Assert.Same(window, Window.GetWindow(settings));
                Assert.Single(app.Windows.OfType<Window>(), w => w.IsVisible);
                var file = menu switch
                {
                    "Task Runner" => "task-runner", "Secret 및 Key" => "vault", "스킬 라이브러리" => "skills",
                    "예약 및 자동 메시지" => "schedule", "알림 설정" => "notifications",
                    "일반 설정"=>"general","대화 세션"=>"memory","일반 옵션"=>"display","글꼴"=>"fonts","테마"=>"themes",
                    "채팅창"=>"conversation","Gateway SDK"=>"sdk","Tool Runner"=>"slots","친구 관리"=>"friends",
                    "실험실"=>"lab","개선 요구사항"=>"feedback",_=>throw new InvalidOperationException(menu)
                };
                surface.Height = 844;
                Flush();
                Snapshot(surface, file + "-390");
                if (menu=="대화 세션")
                {
                    Assert.Contains(Find<Expander>(settings), item=>Equals(item.Header,"meetings/empty (0)"));
                    var search = Find<Expander>(settings).Single(item=>Equals(item.Header,"장기기억 검색 폴더"));
                    search.IsExpanded = true;
                    Flush();
                    var parent = Find<CheckBox>(search).Single(item=>Equals(item.Content,"meetings/"));
                    Assert.True(parent.IsChecked);
                    parent.IsChecked = false;
                    parent.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                    Flush();
                    var child = Find<CheckBox>(search).Single(item=>Equals(item.Content,"meetings/empty/"));
                    Assert.False(child.IsChecked);
                    Assert.False(child.IsEnabled);
                    search.BringIntoView(); Flush();
                    Snapshot(surface, "memory-search-folders");
                    search.IsExpanded = false;
                    Flush();
                    Assert.DoesNotContain(Find<Expander>(settings), item=>item.Header?.ToString()?.Contains("루트")==true);
                    foreach (var doc in new[]{"AGENTS.md","IDENTITY.md","SOUL.md","USER.md"})
                        Assert.True(RailEntry(doc).IsVisible);
                }
                if (menu is "알림 설정" or "스킬 라이브러리" or "실험실")
                    foreach (var dpi in new[]{120,144,192}) Snapshot(surface,$"{file}-390-{dpi}dpi",dpi);
                var expected = menu;
                foreach (int w in new[] { 639, 640, 641, 1220, 390, 900 })
                {
                    surface.Width = w;
                    Flush();
                    Assert.True(settings.Surface.ActualWidth <= w);
                    Assert.Equal(w<=640 ? 0d : 20d,settings.Surface.CornerRadius.TopLeft);
                    if (w==639 && menu is ("Secret 및 Key" or "Task Runner" or "예약 및 자동 메시지"))
                        expected = labels[0];
                    Assert.Contains(Find<TextBlock>(settings), b=>b.IsVisible && b.Text==expected);
                    Assert.Single(app.Windows.OfType<Window>(), win=>win.IsVisible);
                }
                surface.Height = 600;
                Flush();
                if (menu=="Secret 및 Key")
                {
                    Assert.Contains(Find<TextBlock>(settings), x=>x.Text=="연습 계정");
                    var search = Find<TextBox>(settings).Single(b=>b.IsVisible);
                    search.Text="일치하지 않음"; Flush();
                    Assert.Contains(Find<TextBlock>(settings), b=>b.Text=="표시할 비밀값이 없습니다.");
                    search.Text="연습"; Flush();
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.ToolTip,"연습 계정 삭제")));
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"취소")));
                    Assert.True(search.IsVisible);
                    surface.Width=640;
                    Flush();
                    Assert.True(search.IsVisible);
                    surface.Width=900;
                    Flush();
                    Assert.Equal("연습",search.Text);
                    Find<Button>(settings).Single(b=>Equals(b.ToolTip,"비밀값 신규 등록")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    Flush();
                    Assert.Equal(2,Find<PasswordBox>(settings).Count());
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"필드 추가")));
                    Assert.Equal(3, Find<PasswordBox>(settings).Count());
                    ClickChip(Find<Button>(settings).Last(b=>Equals(b.ToolTip,"필드 삭제")));
                    Assert.Equal(2, Find<PasswordBox>(settings).Count());
                    Assert.Single(app.Windows.OfType<Window>(), w => w.IsVisible);
                    settings.Back();
                    Flush();
                }
                if (menu=="Task Runner") Assert.Contains(Find<TextBlock>(settings), x=>x.Text.Contains("50%"));
                Snapshot(surface, file + "-900");
                surface.Width = 390;
                Flush();
                Slider MetricSlider(string label) => Find<Slider>(settings).Single(s =>
                    System.Windows.Automation.AutomationProperties.GetName(s) == label);
                if (menu=="일반 옵션")
                {
                    var limit = MetricSlider("메시지당 첨부 총용량");
                    int applied = 0;
                    settings.AttachmentLimitChanged += value => applied = value;
                    void Release()
                    {
                        limit.RaiseEvent(new System.Windows.Input.MouseEventArgs(
                            System.Windows.Input.Mouse.PrimaryDevice, 0) { RoutedEvent = UIElement.LostMouseCaptureEvent });
                        Flush();
                    }
                    Assert.Empty(handler.LimitWrites);
                    limit.Value = 172;
                    limit.Value = 137;
                    Release();
                    Assert.Equal(137, applied);
                    handler.RejectSave = true;
                    limit.Value = 200;
                    Release();
                    Assert.Equal(137d, limit.Value);
                    Assert.Equal(137, applied);
                    Assert.True(limit.IsEnabled);
                    Assert.Contains(Find<TextBlock>(settings), b=>b.Text.StartsWith("저장하지 못했습니다"));
                    Snapshot(surface, "limit-error");
                    handler.RejectSave = false;
                    limit.Value = 199;
                    Release();
                    Assert.Equal(199, applied);
                    Assert.Equal(new[]{137,200,199},handler.LimitWrites);
                }
                if (menu=="채팅창")
                {
                    var width = MetricSlider("대화창 카드 가로 최대 크기 비율");
                    var size = MetricSlider("카드 글자 크기");
                    MetricSlider("AI 답변 줄간격").Value = 145;
                    MetricSlider("사용자 요청 줄간격").Value = 110;
                    Flush();
                    Assert.Equal(145, prefs.AnswerSpacing);
                    Assert.Equal(110, prefs.RequestSpacing);
                    var spacingAnswer = Find<AnswerView>(thread).First();
                    var paragraph = Assert.IsType<Paragraph>(spacingAnswer.Document.Blocks.FirstBlock);
                    Assert.Equal(paragraph.FontSize * 1.55 * 1.45, paragraph.LineHeight, 3);
                    var questionBox = Find<TextBox>(thread).Single(b => b.Text == "회의 장소와 준비물도 알려줘.");
                    Assert.Equal(questionBox.FontSize * questionBox.FontFamily.LineSpacing * 1.10,
                        TextBlock.GetLineHeight(questionBox), 3);
                    var resetSpacing = Find<Button>(settings).Single(b => Equals(b.Content, "줄간격 초기화"));
                    resetSpacing.BringIntoView();
                    Flush();
                    Snapshot(surface,"chat-spacing");
                    ClickChip(resetSpacing);
                    Assert.Equal(100, prefs.AnswerSpacing);
                    Assert.Equal(100, prefs.RequestSpacing);
                    width.BringIntoView();
                    width.Value = 63;
                    size.Value = 23;
                    Flush();
                    Assert.Equal(63, prefs.CardWidthPercent);
                    Assert.Equal(23, prefs.CardFontSize);
                    Assert.Equal(23d, Find<TextBlock>(settings).Single(x=>x.Text=="펼친 카드의 글자 크기입니다.").FontSize);
                    Snapshot(surface, "card-custom");
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"화면 글자 크기 따르기")));
                    Assert.Equal(prefs.FontSize,prefs.CardFontSize);
                    width.Value = 80;
                }
                if (menu=="글꼴")
                {
                    Button NamedRow(string name) => Find<Button>(settings).Single(b =>
                        System.Windows.Automation.AutomationProperties.GetName(b)==name);
                    Assert.Equal(4, Find<TextBlock>(settings).Count(b=>b.Text=="마루이와 나누는 오늘의 대화 123 ABC"));
                    ClickChip(NamedRow("글꼴 라이선스"));
                    Snapshot(surface, "font-licenses");
                    foreach (string name in new[]{"Pretendard","Noto Sans KR","나눔고딕"})
                    {
                        ClickChip(NamedRow(name));
                        Assert.Contains(Find<TextBlock>(settings),b=>b.Text.Length>500);
                        settings.Back(); Flush();
                    }
                    settings.Back(); Flush();
                }
                if (menu=="테마")
                {
                    var options = theme.Catalog.Themes;
                    var original = prefs.ThemeId;
                    Button Tile(string id) => Find<Button>(settings).Single(b =>
                        System.Windows.Automation.AutomationProperties.GetName(b)==options.Single(x=>x.Id==id).NameKo);
                    var other = options.First(x=>x.Id!=original);
                    Assert.All(options, item => Assert.True(Tile(item.Id).Focusable));
                    ClickChip(Tile(other.Id));
                    Assert.Equal(other.Id, prefs.ThemeId);
                    Assert.Equal("선택됨", System.Windows.Automation.AutomationProperties.GetItemStatus(Tile(other.Id)));
                    ClickChip(Tile(original));
                    Assert.Equal(original, prefs.ThemeId);
                }
                if (menu=="Tool Runner")
                {
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.ToolTip,"새로고침")));
                    Assert.Equal("공용 슬롯 6개 중 3개 사용 중", System.Windows.Automation.AutomationProperties.GetName(
                        Find<SlotRingControl>(settings).Single()));
                    foreach (var label in new[]{"내 대기 작업","최장 대기","2건","2분 2초"})
                        Assert.Contains(Find<TextBlock>(settings), b=>b.Text==label);
                }
                if (menu=="알림 설정")
                {
                    Assert.Contains(Find<TextBlock>(settings),b=>b.Text=="알림 종류");
                    Assert.DoesNotContain(Find<Button>(settings),b=>Equals(b.Content,"저장"));
                    var sound = Find<CheckBox>(settings).Single(c=>Equals(c.Content,"알림 소리"));
                    Assert.Equal(0, handler.AlertWrites);
                    handler.AlertSettings["preview"] = true;
                    handler.AlertSettings["retention"] = 7;
                    handler.RejectSave = true;
                    sound.IsChecked = false;
                    sound.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                    Flush();
                    var submit = Find<Button>(settings).Single(b=>b.IsVisible && Equals(b.Content,"다시 시도"));
                    Assert.Equal(1,handler.AlertWrites);
                    Assert.True(submit.IsEnabled && sound.IsChecked == false);
                    Assert.Contains(Find<TextBlock>(settings), x=>x.Text.Contains("저장되지 않았습니다"));
                    Snapshot(surface,"notifications-retry");
                    handler.RejectSave = false;
                    ClickChip(submit);
                    Assert.Equal(2,handler.AlertWrites);
                    Assert.False(Bool(handler.AlertSettings,"sound"));
                    Assert.True(Bool(handler.AlertSettings,"preview"));
                    Assert.True(Bool(handler.AlertSettings,"push"));
                    Assert.Equal(7,Int(handler.AlertSettings,"retention"));
                    Assert.False(submit.IsVisible);
                    var startField = Find<TextBox>(settings).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="시작 시간");
                    void EnterTime(string text)
                    {
                        startField.Text = text;
                        startField.RaiseEvent(new Input.KeyEventArgs(Input.Keyboard.PrimaryDevice,
                            PresentationSource.FromVisual(startField)!, 0, Input.Key.Enter)
                            { RoutedEvent = Input.Keyboard.PreviewKeyDownEvent });
                        Flush();
                    }
                    EnterTime("25:01");
                    Assert.Equal("23:00",startField.Text);
                    Assert.Equal(2,handler.AlertWrites);
                    EnterTime("21:35");
                    Assert.Equal("21:35",Str(handler.AlertSettings,"quiet_start"));
                    handler.DelayAlert = new TaskCompletionSource();
                    foreach (bool value in new[]{true,false})
                    {
                        sound.IsChecked = value;
                        sound.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                    }
                    Assert.Equal(4,handler.AlertWrites);
                    // An idle dispatcher does not imply that the asynchronous HTTP
                    // continuation has posted the second save back to the UI thread.
                    var completion = new DispatcherFrame();
                    var clock = System.Diagnostics.Stopwatch.StartNew();
                    var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(15) };
                    bool Saved() => Find<TextBlock>(settings).Any(b=>b.Text == "저장했습니다.");
                    timer.Tick += (_,_) =>
                    {
                        if (Saved() || clock.Elapsed > TimeSpan.FromSeconds(5)) completion.Continue = false;
                    };
                    handler.DelayAlert.SetResult();
                    timer.Start();
                    try { Dispatcher.PushFrame(completion); }
                    finally { timer.Stop(); }
                    Assert.True(Saved());
                    Assert.Equal(5,handler.AlertWrites);
                    Assert.False(Bool(handler.AlertSettings,"sound"));
                    startField.BringIntoView(); Flush();
                    Snapshot(surface,"quiet-hours");
                    ClickChip(Find<Button>(settings).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="마루이 트레이 알림"));
                    Assert.Contains(Find<Button>(settings),b=>Equals(b.Content,"테스트 알림 보내기"));
                    Snapshot(surface,"device-alerts");
                    settings.Back(); Flush();
                }
                if (menu=="실험실")
                {
                    var switchLabel=Find<TextBlock>(settings).Single(t=>t.Text.Contains("직전 사람 간 대화"));
                    Assert.Equal(TextWrapping.Wrap,switchLabel.TextWrapping);
                    Assert.True(switchLabel.TranslatePoint(new Point(switchLabel.ActualWidth,0),settings).X<settings.ActualWidth-40);
                }
                if (menu=="개선 요구사항")
                {
                    Assert.DoesNotContain(Find<TextBlock>(settings), t=>t.Text=="예시 의견");
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.ToolTip,"예시 제목 편집")));
                    Assert.Contains(Find<TextBox>(settings), t=>t.Text=="예시 의견" && t.MaxLength==1000);
                    Assert.Contains(Find<TextBox>(settings), t=>t.Text=="예시 제목" && t.MaxLength==50);
                    Snapshot(surface,"feedback-edit");
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"취소")));
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.ToolTip,"개선 요구 작성")));
                    Assert.Single(app.Windows.OfType<Window>(), w=>w.IsVisible);
                    var post = Find<Button>(settings).Single(b=>Equals(b.Content,"등록"));
                    Assert.False(post.IsEnabled);
                    var fields = Find<TextBox>(settings).ToList();
                    fields.Single(b=>b.MaxLength==50).Text="제목만";
                    Assert.False(post.IsEnabled);
                    fields.Single(b=>b.MaxLength==1000).Text="내용";
                    Assert.True(post.IsEnabled);
                    settings.Back();Flush();
                }
                if (menu=="Gateway SDK")
                {
                    var query = Find<TextBox>(settings).Single(b=>b.IsVisible);
                    query.Text = "파일";
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"demo")));
                    Assert.Contains(Find<TextBlock>(settings), b=>b.Text=="일치하는 함수가 없습니다.");
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"전체")));
                    Assert.Contains(Find<TextBlock>(settings), b=>b.Text=="gateway.files.list");
                    query.Text = "";
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"demo")));
                    Assert.DoesNotContain(Find<TextBlock>(settings), b=>b.Text=="gateway.files.list");
                    ClickChip(Find<Button>(settings).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="gateway.demo.read"));
                    Assert.Contains(Find<TextBlock>(settings),b=>b.Text=="read()");
                    settings.Back();Flush();
                }
                if (menu=="스킬 라이브러리")
                {
                    var tabs=Find<Button>(settings).Where(b=>b.Content is string s && labels.Take(7).Contains(s)).ToList();
                    Assert.Equal(7,tabs.Count);
                    Assert.Single(tabs.Select(b=>b.TranslatePoint(new Point(),settings).Y).Distinct());
                    ClickChip(tabs[1]);
                    Assert.Contains(Find<Expander>(settings), b=>Equals(b.Header,"샘플 도구"));
                    Snapshot(surface,"library-tools");
                    foreach (string tab in new[]{"세션 스킬","공용 도구","설치 관리","검증 및 최적화","기본 설정","내 스킬"})
                    {
                        ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,tab)));
                        Assert.DoesNotContain(Find<TextBlock>(settings),b=>b.Text.StartsWith("조회 실패"));
                    }
                    Button SkillRow(string title) => Find<Button>(settings).Single(b =>
                        System.Windows.Automation.AutomationProperties.GetName(b) == title);
                    ClickChip(SkillRow("분석 스킬"));
                    var detailRows = new[] { "SKILL.md", "scripts/convert.py", "+ 파일 추가", "표준 ZIP 내보내기", "마루이 백업" }
                        .Select(SkillRow).ToArray();
                    foreach (int index in new[] { 0, 1 })
                        Assert.Single(detailRows.Select(b => ((DockPanel)b.Content).Children[index]
                            .TranslatePoint(new Point(), settings).X).Distinct());
                    Assert.Contains(Find<Button>(settings), b => Equals(b.Content, "스킬 삭제"));
                    Assert.Contains(Find<Button>(settings), b => Equals(b.Content, "스킬 저장"));
                    Snapshot(surface, "skill-detail");
                    ClickChip(detailRows[1]);
                    Assert.Contains(Find<Button>(settings), b => Equals(b.Content, "파일 삭제"));
                    settings.Back(); Flush();
                    settings.Back(); Flush();
                }
                if (menu=="Task Runner")
                {
                    foreach (var title in new[]{"비우기", "완전 초기화"})
                    {
                        ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,title)));
                        Assert.Contains(Find<TextBlock>(settings),b=>b.Text.Contains("파일 4개"));
                        Snapshot(surface,title=="비우기"?"runner-empty":"runner-reset");
                        ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"취소")));
                    }
                    Assert.Equal(2,handler.MaintenancePreviews);
                    Assert.Equal(0,handler.MaintenanceChanges);
                }
                if (menu is "Task Runner" or "Secret 및 Key") { settings.Back(); Flush(); }
                if (menu == "예약 및 자동 메시지")
                {
                    Flush();
                    var filters = Find<ComboBox>(settings).Where(c=>c.SelectedItem is "모든 상태" or "모든 세션").ToList();
                    Assert.Equal(2,filters.Count);
                    Assert.All(filters,box=>Assert.InRange(box.ActualWidth,140,300));
                    Assert.DoesNotContain(Find<Expander>(settings),x=>Equals(x.Header,"말로 예약하기"));
                    Assert.Contains(Find<TextBlock>(settings), b => b.Text.Contains("아침 일정"));
                    Assert.Contains(Find<Button>(settings), b => Equals(b.Content, "일시정지"));
                    var details = Find<Expander>(settings).Single(b=>b.Header is string s && s.Contains("한국 시간"));
                    details.IsExpanded = true;
                    Flush();
                    var planToggle = Find<CheckBox>(details).Single(c=>Equals(c.Content,"실행 결과 알림"));
                    Assert.True(planToggle.IsChecked);
                    planToggle.IsChecked = false;
                    planToggle.RaiseEvent(new RoutedEventArgs(ButtonBase.ClickEvent));
                    Flush();
                    Assert.Equal(1,handler.PlanUpdates);
                    Assert.Equal(0,handler.AlertWrites);
                    Assert.False(planToggle.IsChecked);
                    planToggle.BringIntoView(); Flush();
                    Snapshot(surface,"schedule-delivery");
                    ClickChip(Find<Button>(settings).Single(b=>Equals(b.ToolTip,"예약 추가")));
                    Assert.Contains(Find<ComboBox>(settings), box=>Equals(box.SelectedItem,"받기"));
                    var repeat=Find<ComboBox>(settings).Single(box=>box.Items.Contains("매월 말일"));
                    repeat.SelectedItem="요일 지정";Flush();
                    foreach (var width in new[]{390,640,641,1220,390})
                    {
                        surface.Width=width; Flush();
                        Assert.True(repeat.IsVisible);
                        Assert.Equal("요일 지정",repeat.SelectedItem);
                    }
                    Assert.Equal(7,Find<CheckBox>(settings).Count(b=>b.IsVisible&&b.Content is string s&&s.Length==1));
                    repeat.BringIntoView(); Flush();
                    Snapshot(surface,"schedule-editor");
                    settings.Back();Flush();
                    Find<Button>(settings).First(b => Equals(b.ToolTip, "뒤로")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    Flush();
                }
                Find<Button>(settings).First(b => Equals(b.ToolTip, "뒤로")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                Flush();
            }
            Visit("스킬 라이브러리", "내 스킬", "실행 도구", "세션 스킬", "공용 도구", "설치 관리", "검증 및 최적화", "기본 설정", "분석 스킬");
            Visit("Secret 및 Key", "비밀값 목록", "도구 연결 관리", "사용 현황");
            Visit("Task Runner", "상태 보기", "파일 탐색기", "폴더별 용량");
            Visit("예약 및 자동 메시지", "예약 관리", "실행 설정", "예약 실행 내역", "Gateway 실행 기록");
            Visit("알림 설정", "마루이 트레이 알림", "알림 조건");
            settings.ShowResults();
            Flush();
            var inbox = Find<ResultsPage>(settings).Single();
            var resultCards = Find<Border>(inbox).Where(b => b.Child is StackPanel && b.CornerRadius.TopLeft == 14).ToArray();
            Assert.Equal(2, resultCards.Length);
            Assert.All(resultCards, b => Assert.Equal(Colors.Black, Assert.IsType<SolidColorBrush>(b.BorderBrush).Color));
            Snapshot(surface, "notification-cards");
            settings.Back();
            Flush();
            Visit("일반 설정","저장공간 관리","기본 모델");
            Visit("대화 세션","새 기억 저장 언어","개인화 Rule");
            Visit("일반 옵션","메시지당 첨부 총용량");
            Visit("글꼴");
            // Navigation alone must not rebuild the transcript. A theme change
            // deliberately restyles it, preserving drafts and expansion state.
            Assert.Same(question, Find<TextBox>(thread).Single(b => b.Text == question.Text));
            var preservedPrompt = (TextBox)thread.FindName("PromptBox");
            preservedPrompt.Text = "작성 중인 질문";
            ClickChip(usage);
            Visit("테마","의도칩 배경색");
            Visit("채팅창","화면 글자 크기 따르기");
            Visit("Gateway SDK","SDK 함수 검색","gateway.demo.read");
            Visit("Tool Runner","공용 실행 슬롯");
            Visit("친구 관리","친구 요청");
            Visit("실험실","공유 대화 AI 맥락 전달");
            Visit("개선 요구사항","예시 제목");
            bool closed = false;
            settings.CloseRequested += () => closed = true;
            ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"로그아웃")));
            Assert.Single(app.Windows.OfType<Window>(),w=>w.IsVisible);
            ClickChip(Find<Button>(settings).Single(b=>Equals(b.Content,"취소")));
            Assert.False(closed);
            settings.Back();
            Assert.True(closed);
            surface.Children.Remove(settings);
            surface.Width = 900;
            thread.IsEnabled = true;
            Flush();
            CheckTopicClearance();
            Snapshot(surface, "thread-900");
            Assert.True(transcript.ActualWidth>776);
            Assert.True(double.IsPositiveInfinity(((StackPanel)thread.FindName("ComposerDock")).MaxWidth));
            var restyled = Find<TextBox>(thread).Single(b => b.Text == "회의 장소와 준비물도 알려줘.");
            Assert.True(restyled.IsVisible && restyled.IsReadOnly);
            Assert.Equal(FontWeights.Bold, restyled.FontWeight);
            Assert.Equal((double)prefs.CardFontSize, restyled.FontSize);
            Assert.Equal("작성 중인 질문", preservedPrompt.Text);
            var expandedUsage = Find<Button>(thread).Single(b => Equals(b.ToolTip, "토큰 사용량 접기"));
            Assert.Contains("총 토큰 1,055", Assert.IsType<TextBlock>(expandedUsage.Content).Text);
            ClickChip(expandedUsage);
            thread.AddPreparedAttachment(new LocalAttachment { Name = "other.txt", Kind = "file", Bytes = new byte[]{65} });
            thread.AddPreparedAttachment(new LocalAttachment { Name = "thread.txt", Kind = "file", Bytes = new byte[]{66} }, "root");
            thread.RefreshView();
            Flush();
            var replyInput = Find<TextBox>(transcript).Single(b => !b.IsReadOnly && b.AcceptsReturn);
            replyInput.Text = "첨부 확인";
            replyInput.Focus();
            replyInput.Select(1,2);
            thread.RefreshView();
            Flush();
            Assert.True(replyInput.IsKeyboardFocused);
            Assert.Equal(1,replyInput.SelectionStart);
            Assert.Equal(2,replyInput.SelectionLength);
            Assert.Contains(Find<Button>(transcript), b => System.Windows.Automation.AutomationProperties.GetName(b) == "후속 질문 첨부 추가");
            scroll.ScrollToEnd();
            Flush();
            Snapshot(surface,"thread-attachment");
            ClickChip(Find<Button>(transcript).Single(b=>Equals(b.ToolTip,"후속 질문 보내기")));
            Assert.NotNull(handler.ThreadChat);
            Assert.Equal("root", Str(handler.ThreadChat,"intent_parent"));
            Assert.Equal("thread.txt",Str(Assert.Single(Rows(handler.ThreadChat,"attachments")),"name"));
            Assert.Equal("작성 중인 질문",preservedPrompt.Text);
            Assert.Contains(Find<TextBlock>((WrapPanel)thread.FindName("AttachmentsHost")), t=>t.Text=="other.txt");
            surface.Children.Clear();
            surface.Width = 390;
            surface.Height = 844;
            var composer = new ChatPaneControl(app);
            surface.Children.Add(composer);
            Flush();
            _ = composer.OpenSessionAsync("thread");
            Flush();
            _ = composer.OpenSessionAsync("");
            Flush();
            Assert.True(composer.Traverse(false));
            Flush();
            Assert.Equal("thread", composer.CurrentSessionId);
            Assert.True(composer.Traverse(true));
            Flush();
            Assert.Equal("", composer.CurrentSessionId);
            var draftField = (TextBox)composer.FindName("PromptBox");
            CheckComposition(draftField);
            draftField.Text = "첨부 확인";
            for (int i=1;i<=3;i++)composer.AddPreparedAttachment(new LocalAttachment { Name=$"자료{i}.txt", Kind="file", SizeBytes=1, Bytes=new byte[]{65} });
            Flush();
            var pending = (WrapPanel)composer.FindName("AttachmentsHost");
            Assert.Equal(3, pending.Children.Count);
            composer.AddPreparedAttachment(new LocalAttachment { Name="자료4.txt", Kind="file", SizeBytes=1, Bytes=new byte[]{66} });
            Flush();
            Assert.Equal(2,pending.Children.Count);
            Assert.Contains(Find<TextBlock>(pending), b=>b.Text=="자료1.txt");
            Snapshot(surface,"draft-files");
            ClickChip(Find<Button>(pending).Single(b=>Equals(b.Content,"+3")));
            Assert.Equal(5,pending.Children.Count);
            ClickChip(Find<Button>(pending).First(b=>Equals(b.ToolTip,"첨부 해제")));
            Assert.Equal(3,pending.Children.Count);
            Assert.Equal("첨부 확인",draftField.Text);
            surface.Children.Clear();
            var sampleFiles=new[]{Obj("name","결과.pdf","url","/first"),Obj("name","결과.pdf","url","/second")};
            var chosenDownload="";
            var list=new DownloadList((name,url)=>{chosenDownload=url;return Task.CompletedTask;});
            list.Update(sampleFiles);
            surface.Children.Add(list);
            Flush();
            var disclosure=Find<Button>(list).Single(b=>Equals(b.Content,"첨부 파일"));
            Assert.Single(Find<Button>(list),b=>b.IsVisible);
            ClickChip(disclosure);
            ClickChip(Find<Button>(list).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="결과.pdf (2번째 파일) 다운로드"));
            Assert.Equal("/second",chosenDownload);
            surface.Children.Clear();
            CheckCardInputFocus(surface, Flush);
            using(var card = new HtmlCardControl(gateway,theme,Obj("name","확인용"),sampleFiles))
            {
                surface.Children.Add(card);
                Flush();
                var button=Find<Button>(card).Single(b=>Equals(b.Content,"첨부 파일"));
                ClickChip(button);
                card.UpdateFiles(sampleFiles.Append(Obj("name","추가.txt","url","/third")));
                Flush();
                Assert.Same(button,Find<Button>(card).Single(b=>Equals(b.Content,"첨부 파일")));
                Assert.True(Find<Button>(card).Single(b=>System.Windows.Automation.AutomationProperties.GetName(b)=="추가.txt 다운로드").IsVisible);
                ClickChip(button);
                Assert.DoesNotContain(Find<Button>(card),b=>b.IsVisible&&System.Windows.Automation.AutomationProperties.GetName(b).EndsWith("다운로드"));
                surface.Children.Clear();
            }
            using (var folded = new HtmlCardControl(gateway, theme, Obj("name","나의 메모.marui.json",
                "url","/invalid","preview","ui"), folded:true, created:"2026-12-30T06:29:00Z"))
            {
                surface.Children.Add(folded);
                Flush();
                var cover = Assert.Single(Find<CardGlowBorder>(folded));
                Assert.Equal(Brushes.Black, cover.BorderBrush);
                Assert.Equal(Brushes.White, cover.Background);
                Assert.Contains(Find<TextBlock>(folded), b => b.Text == "12월 30일 오후 3:29");
                Assert.Equal(HorizontalAlignment.Right,
                    Find<Button>(folded).Single(b => Equals(b.Content, "열기")).HorizontalAlignment);
                Assert.Contains(Find<TextBlock>(folded), b => b.Text == "나의 메모");
                Assert.DoesNotContain(Find<Button>(folded), b => Equals(b.Content, "다시 시도"));
                Snapshot(surface, "preview-folded");
                ClickChip(Find<Button>(folded).Single(b => Equals(b.Content,"펼치기")));
                Flush();
                var expanded = window.OwnedWindows.Cast<Window>().Single(w => w.Title == "나의 메모.marui.json");
                expanded.Close();
                Flush();
                ClickChip(Find<Button>(folded).Single(b => Equals(b.Content,"열기")));
                Flush();
                Assert.DoesNotContain(Find<Button>(folded), b => Equals(b.Content, "열기"));
                Assert.Contains(Find<Button>(folded), b => Equals(b.Content, "다시 시도") && b.IsVisible);
                surface.Children.Clear();
            }
            using (var broken = new HtmlCardControl(gateway, theme, Obj("name","잘못된 경로","url","/invalid")))
            {
                surface.Children.Add(broken);
                Flush();
                var retry = Find<Button>(broken).Single(b=>Equals(b.Content,"다시 시도"));
                Assert.True(retry.IsVisible);
                ClickChip(retry);
                Assert.True(retry.IsVisible);
                Assert.Single(Find<Button>(broken), b=>Equals(b.Content,"다시 시도"));
                surface.Children.Clear();
            }
            var oldFont = prefs.FontSize;
            theme.SetFontSize(22);
            Flush();
            var large = new SettingsPanel(app,new());
            surface.Children.Add(large);
            Flush();
            Snapshot(surface, "settings-text-22", 144);
            var lab = Find<Button>(large).Single(b=> System.Windows.Automation.AutomationProperties.GetName(b)=="실험실");
            ClickChip(lab);
            var labText=Find<TextBlock>(large).Single(b=>b.Text.Contains("직전 사람 간 대화"));
            Assert.True(labText.ActualHeight>22);
            Assert.True(labText.TranslatePoint(new Point(labText.ActualWidth,0),large).X<=large.ActualWidth-42);
            Snapshot(surface,"lab-text-22",144);
            surface.Children.Clear();
            theme.SetFontSize(oldFont);
            Flush();
            CheckTrayNotifications(app, theme, Flush);
            CheckCalendar(surface, app, theme, Flush);
            typeof(DesktopApp).GetProperty("KeyStore")!.SetValue(app, new DpapiKeyStore(root.FullName));
            CheckSystemFrame(app, Flush);
            window.Hide();
            Flush();
            CheckTrayMenu(app, Flush);
        }
        finally
        {
            window.Close();
            app.Shutdown();
            root.Delete(true);
        }
    }

    [Fact]
    public void ShortcutsIgnoreImeRepeatsAndOtherModifiers()
    {
        const System.Windows.Input.ModifierKeys ctrl = System.Windows.Input.ModifierKeys.Control;
        foreach(var (key,action) in new[]{
            (System.Windows.Input.Key.N,MainWindow.ShellAction.NewChat),
            (System.Windows.Input.Key.L,MainWindow.ShellAction.Focus),
            (System.Windows.Input.Key.B,MainWindow.ShellAction.Drawer),
            (System.Windows.Input.Key.OemComma,MainWindow.ShellAction.Settings)})
        {
            Assert.Equal(action,MainWindow.Shortcut(key,ctrl,false,true));
            Assert.Null(MainWindow.Shortcut(key,ctrl,true,true));
            Assert.Null(MainWindow.Shortcut(key,ctrl,false,false));
            Assert.Null(MainWindow.Shortcut(key,ctrl|System.Windows.Input.ModifierKeys.Alt,false,true));
        }
        Assert.Null(MainWindow.Shortcut(System.Windows.Input.Key.ImeProcessed,ctrl,false,true));
        Assert.Null(MainWindow.Shortcut(System.Windows.Input.Key.DeadCharProcessed,ctrl,false,true));
    }

    [System.Runtime.InteropServices.DllImport("dwmapi.dll")]
    private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attribute, out int value, int size);

    private static void CheckSystemFrame(TestApp app, Action flush)
    {
        var main = new MainWindow(app) { ShowInTaskbar = false, Width = 820, Height = 600 };
        main.Show();
        try
        {
            flush();
            var handle = new System.Windows.Interop.WindowInteropHelper(main).Handle;
            var title = Assert.IsType<Border>(main.FindName("TitleBar"));
            var content = Assert.IsType<Grid>(main.FindName("WindowContent"));
            var maximize = Assert.IsType<Button>(main.FindName("MaximizeBtn"));
            foreach (var state in new[] { WindowState.Normal, WindowState.Maximized, WindowState.Normal })
            {
                if (state != main.WindowState)
                {
                    maximize.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    flush();
                }
                Assert.Equal(state, main.WindowState);
                Assert.True(title.IsVisible && maximize.IsVisible && main.UseLayoutRounding);
                Assert.False(main.AllowsTransparency);
                Assert.Equal(new Thickness(0), main.BorderThickness);
                Assert.Same(content, main.Content);
                var chrome = System.Windows.Shell.WindowChrome.GetWindowChrome(main);
                Assert.Equal(new CornerRadius(0), chrome.CornerRadius);
                Assert.True(chrome.GlassFrameThickness.Top > 0);
                Assert.False(chrome.UseAeroCaptionButtons);
                if (state == WindowState.Normal) Assert.Equal(new Thickness(0),content.Margin);
                if (OperatingSystem.IsWindowsVersionAtLeast(10, 0, 22000))
                {
                    var hr = DwmGetWindowAttribute(handle, 33, out var preference, sizeof(int));
                    Console.WriteLine($"DWM frame {state}: HRESULT={hr:X8}, preference={preference}");
                    Assert.Equal(0,hr);
                    Assert.Equal(2,preference);
                }
            }
        }
        finally { main.Hide(); }
    }

    private static void CheckComposition(TextBox editor)
    {
        var original = editor.Text;
        editor.Text = "초안 한글";
        var source = PresentationSource.FromVisual(editor)!;
        var composition = new Input.TextComposition(Input.InputManager.Current, editor, "글");
        void InputEvent(RoutedEvent routed) =>
            editor.RaiseEvent(new Input.TextCompositionEventArgs(Input.Keyboard.PrimaryDevice, composition) { RoutedEvent = routed });
        bool Enter() => ChatPaneControl.ShouldSubmit(editor, Input.Key.Enter, Input.ModifierKeys.None, false);
        Assert.True(Enter());
        InputEvent(Input.TextCompositionManager.PreviewTextInputStartEvent);
        InputEvent(Input.TextCompositionManager.PreviewTextInputUpdateEvent);
        Assert.False(Enter());
        editor.RaiseEvent(new Input.KeyEventArgs(Input.Keyboard.PrimaryDevice, source, 0, Input.Key.Enter)
            { RoutedEvent = Input.Keyboard.PreviewKeyDownEvent });
        Assert.Equal("초안 한글",editor.Text);
        InputEvent(Input.TextCompositionManager.PreviewTextInputEvent);
        Assert.True(Enter());
        Assert.False(ChatPaneControl.ShouldSubmit(editor, Input.Key.ImeProcessed, Input.ModifierKeys.None, false));
        Assert.False(ChatPaneControl.ShouldSubmit(editor, Input.Key.Enter, Input.ModifierKeys.Shift, false));
        Assert.False(ChatPaneControl.ShouldSubmit(editor, Input.Key.Enter, Input.ModifierKeys.Control, false));
        Assert.False(ChatPaneControl.ShouldSubmit(editor, Input.Key.Enter, Input.ModifierKeys.None, true));
        editor.Text = original;
    }

    private sealed class ChatScrollProbe : ScrollViewer
    {
        public int LeftDowns { get; private set; }
        protected override void OnMouseLeftButtonDown(Input.MouseButtonEventArgs e)
        {
            LeftDowns++;
            base.OnMouseLeftButtonDown(e);
        }
    }

    private static void CheckCardInputFocus(Grid surface, Action flush)
    {
        // Model the composition control forwarding the click without consuming it.
        var browser = new Border { Focusable = true, Background = Brushes.White };
        var scroll = new ChatScrollProbe { Content = browser, Focusable = true };
        surface.Children.Add(scroll);
        flush();
        int clicks = 0, rightClicks = 0, wheels = 0;
        browser.MouseDown += (_, e) =>
        {
            if (e.ChangedButton != Input.MouseButton.Left) return;
            clicks++;
            browser.Focus();
        };
        scroll.MouseDown += (_, e) => { if (e.ChangedButton == Input.MouseButton.Right) rightClicks++; };
        scroll.PreviewMouseWheel += (_, _) => wheels++;
        void Press(Input.MouseButton button) =>
            browser.RaiseEvent(new Input.MouseButtonEventArgs(Input.Mouse.PrimaryDevice, Environment.TickCount, button)
                { RoutedEvent = Input.Mouse.MouseDownEvent });

        Press(Input.MouseButton.Left);
        Assert.Equal(1, scroll.LeftDowns);
        HtmlCardControl.KeepBrowserClick(browser);
        Press(Input.MouseButton.Left);
        flush();
        Assert.Equal(2, clicks);
        Assert.Equal(1, scroll.LeftDowns);
        Assert.True(browser.IsKeyboardFocusWithin);
        Press(Input.MouseButton.Right);
        browser.RaiseEvent(new Input.MouseWheelEventArgs(Input.Mouse.PrimaryDevice, Environment.TickCount, -120)
            { RoutedEvent = Input.Mouse.PreviewMouseWheelEvent });
        Assert.Equal(1, rightClicks);
        Assert.Equal(1, wheels);
        surface.Children.Clear();
    }

    private static void CheckTrayMenu(TestApp app, Action flush)
    {
        bool failOnce = false, online = true;
        int opens = 0, pins = 0, attempts = 0;
        bool Online()
        {
            attempts++;
            if (!failOnce) return online;
            failOnce = false;
            throw new InvalidOperationException("Simulated interrupted tray setup");
        }
        using var tray = new TrayIconManager(Online, () => false, () => true);
        tray.OpenRequested += () => opens++;
        tray.TogglePinRequested += () => pins++;
        var right = new System.Windows.Forms.MouseEventArgs(System.Windows.Forms.MouseButtons.Right, 1, 0, 0, 0);
        var left = new System.Windows.Forms.MouseEventArgs(System.Windows.Forms.MouseButtons.Left, 1, 0, 0, 0);
        void RightClick() => tray.OnMouseUp(null, right);
        TrayPopupWindow Menu()
        {
            flush();
            var popup = Assert.Single(app.Windows.OfType<TrayPopupWindow>());
            Assert.True(popup.IsVisible && popup.Topmost && !popup.ShowInTaskbar);
            Assert.True(popup.ActualWidth > 0 && popup.ActualHeight > 0);
            Assert.Equal(online ? "온라인" : "오프라인", ((TextBlock)popup.FindName("StatusBadge")).Text);
            Assert.False(app.MainWindow.IsVisible);
            return popup;
        }
        RightClick();
        var first = Menu();
        var badge=(Border)first.FindName("UpdateBadge");
        Assert.Equal(Visibility.Collapsed,badge.Visibility);
        tray.UpdateBadge(true);
        Assert.Equal(Visibility.Visible,badge.Visibility);
        Snapshot(first, "tray-popup");
        // Simulate Explorer taking activation while the next popup is opening.
        RightClick();
        app.MainWindow.Show();
        app.MainWindow.Activate();
        app.MainWindow.Hide();
        Menu();
        RightClick();
        RightClick();
        var latest = Menu();
        Assert.False(first.IsVisible);
        Assert.Equal(Visibility.Visible, ((Border)latest.FindName("UpdateBadge")).Visibility);
        tray.UpdateBadge(false);
        Assert.Equal(Visibility.Collapsed, ((Border)latest.FindName("UpdateBadge")).Visibility);
        ((Button)latest.FindName("PinBtn")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        flush();
        Assert.Equal(1, pins);
        Assert.Empty(app.Windows.OfType<TrayPopupWindow>());

        online = false;
        tray.RestoreIcon(null, EventArgs.Empty);
        RightClick();
        var restored = Menu();
        restored.RaiseEvent(new Input.KeyEventArgs(Input.Keyboard.PrimaryDevice,
            PresentationSource.FromVisual(restored)!, 0, Input.Key.Escape)
            { RoutedEvent = Input.Keyboard.PreviewKeyDownEvent });
        flush();
        Assert.Empty(app.Windows.OfType<TrayPopupWindow>());

        int previous = attempts;
        failOnce = true;
        RightClick();
        var recovered = Menu();
        Assert.Equal(previous + 2, attempts);
        ((Button)recovered.FindName("OpenBtn")).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        flush();
        Assert.Equal(1,opens);
        tray.OnMouseUp(null,left);
        flush();
        Assert.Equal(2,opens);

        failOnce = true;
        RightClick();
        tray.Dispose();
        RightClick();
        flush();
        Assert.Empty(app.Windows.OfType<TrayPopupWindow>());
    }

    private static void CheckCalendar(Grid surface, DesktopApp app, ThemeManager theme, Action flush)
    {
        surface.Width = 390;
        surface.Height = 600;
        var calendar = new CalendarPanelControl(app);
        surface.Children.Add(calendar);
        flush();
        var filters = Find<CheckBox>(calendar).ToArray();
        Assert.Equal(2, filters.Length);
        var styles = new ResourceDictionary
        {
            Source = new Uri("pack://application:,,,/MaruiWindowsNative;component/Views/SettingsResources.xaml")
        };
        var setting = new CheckBox { Content = "설정", Style = (Style)styles["SettingsSwitch"],
            VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(24,0,24,12) };
        surface.Children.Add(setting);
        static Color Track(CheckBox box, string part) =>
            ((SolidColorBrush)Assert.IsType<Border>(box.Template.FindName(part,box)).Background).Color;
        foreach (var (accent, ink, name) in new[] { ("#102540",Colors.White,"dark"), ("#FFED95",Colors.Black,"light") })
        {
            theme.SetTheme("pure-white",accent);
            setting.IsChecked = ink == Colors.White;
            flush();
            var number = Find<Button>(calendar).Where(b => b.Content is StackPanel)
                .SelectMany(b => ((StackPanel)b.Content).Children.OfType<TextBlock>())
                .Single(t => t.Text == DateTime.Today.Day.ToString());
            Assert.Equal(ink, ((SolidColorBrush)number.Foreground).Color);
            var today = Find<Button>(calendar).Single(b => Equals(b.Content, "오늘"));
            Assert.Equal(ThemeManager.ToBrush(theme.Current.ApprovalAction).Color, ((SolidColorBrush)today.Foreground).Color);
            Assert.Equal(Color.FromRgb(75,85,99),Track(filters[0],"Track"));
            Assert.Equal(Color.FromRgb(229,231,235),Track(filters[1],"Track"));
            Assert.Equal(Track(filters[setting.IsChecked == true ? 0 : 1],"Track"),Track(setting,"Rail"));
            Snapshot(surface,"calendar-" + name);
        }
        surface.Children.Clear();
    }

    private static void CheckMarkdownCopy(Grid surface, ThemeManager theme, Action flush)
    {
        const string source = "## 답변\n\n앞 **강조**\n\n[자료](https://example.org) 뒤\n\n- 첫째\n- 둘째\n\n> 인용\n\n```js\nlet n = 1;\n```\n\n| 항목 | 값 |\n| --- | --- |\n| 예제 | 1 |";
        var answer = new AnswerView(theme) { Margin = new Thickness(12) };
        surface.Children.Add(answer);
        answer.Render(source);
        flush();
        var paragraphs = answer.Document.Blocks.OfType<Paragraph>().ToArray();
        var bold = paragraphs[1].Inlines.OfType<Run>().Single(r => r.Text == "강조");
        var link = paragraphs[2].Inlines.OfType<Run>().Single(r => r.Text == "자료");
        answer.Focus();
        answer.Selection.Select(bold.ContentStart.GetPositionAtOffset(1), link.ContentEnd);
        const string partial = "**조**\n\n[자료](https://example.org)";
        Assert.Equal(partial, answer.SelectedMarkdown());
        answer.Render(source + "\n\n이어서 작성 중");
        flush();
        Assert.Equal(partial, answer.SelectedMarkdown());
        Snapshot(surface,"markdown-selection");
        if (Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true")
        {
            Input.ApplicationCommands.Copy.Execute(null, answer);
            var pasted = new TextBox { AcceptsReturn = true };
            pasted.Paste();
            Assert.Equal(partial, pasted.Text.ReplaceLineEndings("\n"));
            Assert.True(Clipboard.ContainsData("text/markdown"));
        }
        var code = answer.Document.Blocks.OfType<Section>().Last().Blocks.OfType<Paragraph>().Single();
        answer.Selection.Select(code.ContentStart,code.ContentEnd);
        Assert.Equal("```js\nlet n = 1;\n```", answer.SelectedMarkdown());
        answer.SelectAll();
        Assert.Equal(source + "\n\n이어서 작성 중",answer.SelectedMarkdown());
        const string tableSource = "| 항목 | 설명 | 코드 |\n| --- | --- | --- |\n| 강수 | 오후에는 비가 내리고 저녁부터 점차 맑아지겠습니다. | abcdefghijklmnopqrstuvwxyz0123456789 |";
        answer.Render(tableSource);
        var table = answer.Document.Blocks.OfType<Table>().Single();
        var cells = table.RowGroups[0].Rows[1].Cells;
        double Lines(int column)
        {
            var cell = cells[column];
            var first = cell.ContentStart.GetInsertionPosition(LogicalDirection.Forward).GetCharacterRect(LogicalDirection.Forward);
            var last = cell.ContentEnd.GetInsertionPosition(LogicalDirection.Backward).GetCharacterRect(LogicalDirection.Backward);
            Assert.True(first.Left >= 0 && last.Right <= answer.ActualWidth + 1);
            return last.Top - first.Top;
        }
        surface.Width = 320;
        flush();
        double narrow = Lines(1);
        Assert.True(narrow > 0 && Lines(2) > 0);
        Snapshot(surface, "table-narrow");
        surface.Width = 900;
        flush();
        Assert.True(Lines(1) < narrow);
        Snapshot(surface, "table-wide");
        surface.Width = 390;
        flush();
        Assert.True(Lines(2) > 0);
        answer.SelectAll();
        Assert.Equal(tableSource, answer.SelectedMarkdown());
        surface.Children.Remove(answer);
    }

    private static void CheckTrayNotifications(TestApp app, ThemeManager theme, Action flush)
    {
        using var presenter = new TrayNotificationPresenter();
        var opened = new List<(string Kind, string Target)>();
        presenter.NotificationActivated += (kind, target) => opened.Add((kind, target));
        TrayNotificationWindow[] Cards() => app.Windows.OfType<TrayNotificationWindow>().ToArray();
        void Click(TrayNotificationWindow window, string name)
        {
            Assert.IsType<Button>(window.FindName(name)).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            flush();
        }

        var chat = new NotificationItem("1", "sess_chat", null, "대화 알림", false);
        presenter.Show(chat);
        presenter.Show(chat);
        flush();
        var card = Assert.Single(Cards());
        Assert.False(card.ShowActivated);
        Assert.False(card.ShowInTaskbar);
        Assert.True(card.Topmost);
        var owner = app.MainWindow;
        var screens = System.Windows.Forms.Screen.AllScreens;
        Console.WriteLine($"WPF display count = {screens.Length}");
        var initialPosition = new Point(owner.Left,owner.Top);
        var initialSize = new Size(owner.Width,owner.Height);
        owner.Width = 400;
        owner.Height = 420;
        foreach (var screen in screens)
        {
            var area = MonitorArea.WorkArea(screen);
            var scale = MonitorArea.Scale(screen);
            MonitorArea.Move(owner,new PointD(area.Left+10,area.Top+10),scale);
            flush();
            Assert.Equal(screen.DeviceName,MonitorArea.ForWindow(owner).DeviceName);
            Assert.Equal(screen.DeviceName,MonitorArea.ForWindow(card).DeviceName);
            var bottomRight = card.PointToScreen(new Point(card.ActualWidth,card.ActualHeight));
            Assert.InRange(bottomRight.X,screen.WorkingArea.Right-6*scale-3,screen.WorkingArea.Right+1d);
            Assert.InRange(bottomRight.Y,screen.WorkingArea.Bottom-6*scale-3,screen.WorkingArea.Bottom+1d);
        }
        owner.Width = initialSize.Width;
        owner.Height = initialSize.Height;
        owner.Left = initialPosition.X;
        owner.Top = initialPosition.Y;
        flush();
        Assert.True(Assert.IsType<Border>(card.FindName("Card")).CornerRadius.TopLeft > 0);
        Assert.Contains(Find<TextBlock>(card), b => b.Text == "대화 알림");
        var tile = Assert.IsType<Border>(card.FindName("IconTile"));
        var initial = ((SolidColorBrush)tile.Background).Color;
        theme.SetTheme("white-cobalt-pure");
        flush();
        Assert.NotEqual(initial, ((SolidColorBrush)tile.Background).Color);
        Assert.Equal(((SolidColorBrush)app.Resources["PrimaryBrush"]).Color, ((SolidColorBrush)tile.Background).Color);
        Click(card, "DismissButton");
        Assert.Empty(opened);
        Assert.Empty(Cards());

        presenter.Show(chat);
        presenter.Show(new NotificationItem("2", "sess_other", "turn_result", "실행 결과", false));
        presenter.Show(chat with { Id = "3" });
        presenter.Show(chat with { Id = "4" });
        flush();
        Assert.InRange(Cards().Length, 1, 3);
        var visible = Cards().OrderBy(c => c.Top).ToArray();
        for (int i = 1; i < visible.Length; ++i)
            Assert.True(visible[i - 1].Top + visible[i - 1].Height <= visible[i].Top + 1);
        Click(Cards().Single(c => c.Item.Id == "1"), "OpenButton");
        Click(Cards().Single(c => c.Item.Id == "2"), "OpenButton");
        Assert.Equal(new[] { ("session", "sess_chat"), ("result", "turn_result") }, opened);
        presenter.ClearAll();
        Assert.Empty(Cards());
    }
}
#endif
