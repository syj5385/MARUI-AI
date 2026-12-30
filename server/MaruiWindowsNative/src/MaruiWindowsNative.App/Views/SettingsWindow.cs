using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Assets;
using MaruiWindowsNative.Core.Services;
using MaruiWindowsNative.Core.Theme;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

/// <summary>
/// Grouped-card Settings Hub mirroring Android Settings.java (without smartphone data, app icon switcher, or self-updater).
/// </summary>
public sealed class SettingsWindow : Window
{
    private readonly App _app;
    private readonly List<JsonObject> _models;
    private readonly Grid _contentHost;
    private readonly Stack<(string Title, UIElement Page)> _navStack = new();
    private readonly TextBlock _pageTitle;
    private readonly Button _backBtn;
    private DispatcherTimer? _runnerTimer;

    public event Action? LogoutRequested;
    public event Action<string>? OpenSharedChatRequested;
    public event Action? FriendsChanged;
    public event Action<int>? AttachmentLimitChanged;
    public event Action? DisplaySettingsChanged;

    public SettingsWindow(App app, List<JsonObject> models)
    {
        _app = app;
        _models = models;
        Title = "설정 · 마루이 AI";
        Width = 680;
        Height = 720;
        MinWidth = 380;
        SourceInitialized += (_, _) =>
        {
            if (Owner is null) return;
            Width = Math.Min(Width, Owner.ActualWidth);
            Height = Math.Min(Height, Owner.ActualHeight);
        };
        MinHeight = 520;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var dock = new DockPanel();

        // Top bar
        var header = new DockPanel { Margin = new Thickness(14, 12, 14, 10) };
        _backBtn = new Button
        {
            Content = AppIcon.Get("back"), ToolTip = "뒤로",
            Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"),
            Visibility = Visibility.Collapsed,
            Margin = new Thickness(0, 0, 6, 0)
        };
        _backBtn.Click += (_, _) => PopPage();
        _pageTitle = new TextBlock { Text = "설정", FontSize = 18, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center };
        var closeBtn = new Button { Content = AppIcon.Get("close"), ToolTip = "닫기", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle") };
        closeBtn.Click += (_, _) => Close();

        DockPanel.SetDock(_backBtn, Dock.Left);
        DockPanel.SetDock(closeBtn, Dock.Right);
        header.Children.Add(_backBtn);
        header.Children.Add(closeBtn);
        header.Children.Add(_pageTitle);

        var headerWrap = new Border { BorderThickness = new Thickness(0, 0, 0, 1), Child = header };
        DockPanel.SetDock(headerWrap, Dock.Top);
        dock.Children.Add(headerWrap);

        _contentHost = new Grid();
        dock.Children.Add(_contentHost);
        Content = dock;

        void ApplyTheme()
        {
            var t = _app.Theme.Current;
            Background = ThemeManager.ToBrush(t.BgBase);
            headerWrap.BorderBrush = ThemeManager.ToBrush(t.Border);
            _pageTitle.Foreground = ThemeManager.ToBrush(t.TextMain);
        }

        ApplyTheme();
        void RefreshColors() => Dispatcher.InvokeAsync(ApplyTheme);
        _app.Theme.ThemeChanged += RefreshColors;
        Closed += (_, _) => _app.Theme.ThemeChanged -= RefreshColors;
        Closed += (_, _) => _runnerTimer?.Stop();

        ShowHub();
    }

    private void PushPage(string title, UIElement page)
    {
        _runnerTimer?.Stop();
        if (_contentHost.Children.Count > 0)
            _navStack.Push((_pageTitle.Text, _contentHost.Children[0]));
        _contentHost.Children.Clear();
        _contentHost.Children.Add(page);
        _pageTitle.Text = title;
        _backBtn.Visibility = _navStack.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private void PopPage()
    {
        _runnerTimer?.Stop();
        if (_navStack.Count == 0) return;
        var prev = _navStack.Pop();
        _contentHost.Children.Clear();
        _contentHost.Children.Add(prev.Page);
        _pageTitle.Text = prev.Title;
        _backBtn.Visibility = _navStack.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
    }

    private void ShowHub()
    {
        _navStack.Clear();
        var t = _app.Theme.Current;
        var body = new StackPanel { Margin = new Thickness(18, 12, 18, 20) };

        void AddSection(string label, params (string Title, Action OnClick)[] rows)
        {
            body.Children.Add(new TextBlock
            {
                Text = label,
                FontSize = 12,
                FontWeight = FontWeights.Bold,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(4, 12, 0, 6)
            });
            var cardStack = new StackPanel();
            for (int i = 0; i < rows.Length; i++)
            {
                var (title, action) = rows[i];
                var dock = new DockPanel();
                var chevron = new TextBlock { Text = "›", FontSize = 16, Foreground = ThemeManager.ToBrush(t.TextMuted), VerticalAlignment = VerticalAlignment.Center };
                DockPanel.SetDock(chevron, Dock.Right);
                dock.Children.Add(chevron);
                dock.Children.Add(new TextBlock { Text = title, VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMain), FontSize = _app.Prefs.FontSize });
                var btn = new Button
                {
                    Content = dock,
                    Style = (Style)Application.Current.FindResource("TrayMenuItemStyle"),
                    Padding = new Thickness(14, 11, 14, 11)
                };
                btn.Click += (_, _) => action();
                cardStack.Children.Add(btn);
                if (i < rows.Length - 1)
                    cardStack.Children.Add(new Border { Height = 1, Background = ThemeManager.ToBrush(t.Border), Margin = new Thickness(14, 0, 14, 0) });
            }
            body.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(16),
                Background = ThemeManager.ToBrush(t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(t.Border),
                BorderThickness = new Thickness(1),
                Child = cardStack
            });
        }

        AddSection("세션 및 에이전트",
            ("일반 설정", ShowGeneralSettings),
            ("대화 세션", ShowMemorySettings),
            ("예약 및 자동 메시지", ShowAutomationSettings),
            ("알림 설정", ShowNotificationSettings));

        AddSection("화면 및 테마",
            ("일반 옵션", ShowDisplayOptions),
            ("글꼴", ShowFontSettings),
            ("테마", ShowThemeSettings),
            ("채팅창", ShowChatStyleSettings));

        AddSection("Tool 및 Secret",
            ("스킬 라이브러리", ShowSkillLibrary),
            ("Secret 및 Key", ShowVaultSettings),
            ("Gateway SDK", ShowGatewaySdk));

        AddSection("실행 환경",
            ("Task Runner", ShowTaskRunner),
            ("Tool Runner", ShowToolRunner));

        AddSection("친구 및 실험실",
            ("친구 관리", () =>
            {
                var fw = new FriendsWindow(_app) { Owner = this };
                fw.OpenSharedChatRequested += sid => { Close(); OpenSharedChatRequested?.Invoke(sid); };
                fw.FriendsChanged += () => FriendsChanged?.Invoke();
                fw.ShowDialog();
            }),
            ("실험실", ShowLabSettings));

        AddSection("지원 및 피드백",
            ("개선 요구사항", () => new ImprovementsWindow(_app) { Owner = this }.ShowDialog()));

        // Bottom row: Logout (left, red text) & Version (right, gray, no self-updater)
        var bottomRow = new DockPanel { Margin = new Thickness(4, 18, 4, 8) };
        var logoutBtn = new Button
        {
            Content = "로그아웃",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Foreground = ThemeManager.ToBrush(t.Danger),
            FontWeight = FontWeights.Bold
        };
        logoutBtn.Click += (_, _) =>
        {
            if (MaruiDialog.Show("이 PC에 저장된 Gateway 키를 해제하고 로그아웃할까요?", "로그아웃", MessageBoxButton.YesNo, MessageBoxImage.Question) == MessageBoxResult.Yes)
            {
                Close();
                LogoutRequested?.Invoke();
            }
        };
        var versionText = new TextBlock
        {
            Text = $"v{typeof(SettingsWindow).Assembly.GetName().Version!.ToString(3)}",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12.5,
            VerticalAlignment = VerticalAlignment.Center
        };
        DockPanel.SetDock(versionText, Dock.Right);
        bottomRow.Children.Add(versionText);
        bottomRow.Children.Add(logoutBtn);
        body.Children.Add(bottomRow);

        body.Children.Add(new TextBlock
        {
            Text = "© 2026 마루랑 루이. All rights reserved.\nDeveloped by 송영준 (Yeongjun Song)",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 11.5,
            TextAlignment = TextAlignment.Center,
            HorizontalAlignment = HorizontalAlignment.Center,
            Margin = new Thickness(0, 8, 0, 12)
        });

        _contentHost.Children.Clear();
        _contentHost.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = body });
        _pageTitle.Text = "설정";
        _backBtn.Visibility = Visibility.Collapsed;
    }

    private void ShowGeneralSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var status = new TextBlock { Text = "설정을 불러오는 중…", Foreground = ThemeManager.ToBrush(t.TextMuted) };
        sp.Children.Add(status);

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
                sp.Children.Clear();

                var modelCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 10) };
                var auxCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 10) };
                auxCombo.Items.Add("(주 모델 따르기)");
                foreach (var m in _models)
                {
                    var id = Str(m, "id");
                    modelCombo.Items.Add(id);
                    auxCombo.Items.Add(id);
                }
                modelCombo.SelectedIndex = _models.FindIndex(m => Str(m, "id") == Str(cfg, "default_model") && Str(m, "backend") == Str(cfg, "default_backend"));
                var auxModel = Str(cfg, "auxiliary_model");
                auxCombo.SelectedIndex = string.IsNullOrEmpty(auxModel) ? 0 : 1 + _models.FindIndex(m => Str(m, "id") == auxModel && Str(m, "backend") == Str(cfg, "auxiliary_backend"));

                var effortCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 10) };
                var auxEffortCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 12) };
                foreach (var e in new[] { "low", "medium", "high", "xhigh" })
                {
                    effortCombo.Items.Add(e);
                    auxEffortCombo.Items.Add(e);
                }
                effortCombo.SelectedItem = Str(cfg, "default_reasoning_effort", "medium");
                auxEffortCombo.SelectedItem = Str(cfg, "auxiliary_reasoning_effort", "low");

                var saveBtn = new Button { Content = "모델 설정 저장", Style = (Style)Application.Current.FindResource("PrimaryButtonStyle"), HorizontalAlignment = HorizontalAlignment.Right };
                saveBtn.Click += async (_, _) =>
                {
                    try
                    {
                        if (modelCombo.SelectedIndex < 0) throw new InvalidOperationException("주 모델을 선택하세요.");
                        var main = _models[modelCombo.SelectedIndex];
                        var aux = auxCombo.SelectedIndex > 0 ? _models[auxCombo.SelectedIndex - 1] : null;
                        var body = Obj("default_backend", Str(main, "backend"), "default_model", Str(main, "id"),
                            "default_reasoning_effort", effortCombo.SelectedItem,
                            "auxiliary_backend", aux is null ? null : Str(aux, "backend"),
                            "auxiliary_model", aux is null ? null : Str(aux, "id"),
                            "auxiliary_reasoning_effort", aux is null ? null : auxEffortCombo.SelectedItem);
                        await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath, body);
                        MaruiDialog.Show("일반 설정을 저장했습니다.", "저장 완료");
                    }
                    catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
                };

                sp.Children.Add(MakeCard(t, "기본 주 모델 및 보조 모델",
                    new TextBlock { Text = "주 모델", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }, modelCombo,
                    new TextBlock { Text = "주 모델 추론 강도", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }, effortCombo,
                    new TextBlock { Text = "보조 모델", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }, auxCombo,
                    new TextBlock { Text = "보조 모델 추론 강도", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }, auxEffortCombo,
                    saveBtn));

                if (Bool(cfg, "manage_network"))
                    sp.Children.Add(MaruiDialog.Button("프록시 및 패키지 저장소", ShowNetwork));

                // Storage management
                var storageBtn = new Button { Content = "저장공간 관리 열기 ›", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Left };
                storageBtn.Click += (_, _) => ShowStorageManagement();
                sp.Children.Add(MakeCard(t, "저장공간 관리",
                    new TextBlock { Text = "대화 기록, 첨부 파일, 생성 결과, 캐시 용량을 확인하고 정리합니다.", TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 0, 0, 8) },
                    storageBtn));
            }
            catch (Exception ex)
            {
                status.Text = "불러오기 실패: " + ex.Message;
            }
        });

        PushPage("일반 설정", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private TextBlock Note(string text) => new() { Text = text, TextWrapping = TextWrapping.Wrap,
        Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMain), Margin = new Thickness(0, 5, 0, 5) };

    private void Page(string title, Func<StackPanel, Task> draw)
    {
        var panel = new StackPanel { Margin = new Thickness(18) };
        PushPage(title, new ScrollViewer { Content = panel, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        async Task Load()
        {
            panel.Children.Clear();
            var status = Note("불러오는 중…");
            panel.Children.Add(status);
            try { await draw(panel); panel.Children.Remove(status); }
            catch (Exception ex)
            {
                status.Text = "조회 실패: " + ex.Message;
                panel.Children.Add(MaruiDialog.Button("다시 시도", () => _ = Load()));
            }
        }
        _ = Load();
    }

    private Button SaveAction(string label, Func<Task> action)
    {
        var button = MaruiDialog.Button(label, () => { });
        button.Click += async (_, _) =>
        {
            button.IsEnabled = false;
            try { await action(); }
            catch (Exception ex) { MaruiDialog.Show("처리 실패: " + ex.Message); }
            finally { button.IsEnabled = true; }
        };
        return button;
    }

    private TextBox Field(Panel panel, string title, string initial, int max = 512)
    {
        panel.Children.Add(Note(title));
        var field = new TextBox { Text = initial, MaxLength = max, Padding = new Thickness(8) };
        panel.Children.Add(field);
        return field;
    }

    private void ShowNetwork() => Page("프록시 및 패키지 저장소", async panel =>
    {
        var path = GatewayClient.GeneralSettingsPath + "/network";
        var cfg = await _app.Gateway.GetAsync(path);
        panel.Children.Add(Note("모든 키에 적용됩니다. 인증 정보 없이 주소만 입력하세요. 비워 두면 배포 기본값을 사용합니다."));
        var fields = new Dictionary<string, TextBox>();
        foreach (var (key, label) in new[] { ("proxy", "프록시 주소"), ("pypi", "Python 패키지 저장소"), ("docker", "Docker 레지스트리 경로"), ("npm", "npm 레지스트리") })
            fields[key] = Field(panel, label, Str(cfg, key));
        panel.Children.Add(Note("새 러너 작업과 패키지 설치에 적용됩니다. 서비스 프록시와 이미지 변경은 다음 호스트 빌드·재배포 때 반영됩니다."));
        panel.Children.Add(SaveAction("저장", async () =>
        {
            var body = new JsonObject();
            foreach (var field in fields) body[field.Key] = field.Value.Text.Trim();
            var saved = await _app.Gateway.PutAsync(path, body);
            MaruiDialog.Show(Bool(saved, "runner_synced") ? "저장했습니다. 러너 설정을 전달했습니다." : "저장했습니다. 러너 연결을 확인하세요.");
            PopPage();
        }));
    });

    private void ShowStorageManagement() => Page("저장공간 관리", async panel =>
    {
        var data = await _app.Gateway.GetAsync(GatewayClient.StoragePath);
        var t = _app.Theme.Current;
        var sessions = new StackPanel();
        foreach (var session in Rows(data, "sessions"))
        {
            var name = Str(session, "name");
            var remove = SaveAction("첨부 파일 정리", async () =>
            {
                if (MaruiDialog.Show($"{name}의 정리 가능한 첨부 파일과 생성 결과를 삭제할까요?", "첨부 파일 정리",
                    MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes) return;
                var result = await _app.Gateway.PostAsync(GatewayClient.StoragePath,
                    Obj("action", "attachments", "session_id", session["session_id"], "confirm", true));
                MaruiDialog.Show($"{Int(result, "removed")}개를 정리했습니다.");
                PopPage();
                ShowStorageManagement();
            });
            remove.IsEnabled = !Bool(session, "busy") && Long(session, "file_bytes") > 0;
            sessions.Children.Add(MakeCard(t, name, Note($"대화 {FormatBytes(Long(session, "text_bytes"))} · 첨부 {FormatBytes(Long(session, "file_bytes"))}"), remove));
        }
        panel.Children.Add(new Expander { Header = "대화 및 첨부 파일 · " + FormatBytes(Long(data, "chat")), Content = sessions });
        panel.Children.Add(MakeCard(t, "생성 결과 및 작업공간",
            MaruiDialog.Button("예약 실행 결과 · " + FormatBytes(Long(data, "results")), () => new ResultCenterWindow(_app) { Owner = this }.ShowDialog()),
            MaruiDialog.Button(data["workspace"] is null ? "Task Runner · 상태 보기" : "Task Runner · 워크스페이스 " + FormatBytes(Long(data, "workspace")), ShowTaskRunner),
            Note("휴지통 · " + FormatBytes(Long(data, "trash")))));
        panel.Children.Add(MakeCard(t, "캐시 및 임시 데이터", Note(FormatBytes(Long(data, "cache"))),
            SaveAction("캐시 비우기", async () =>
            {
                if (MaruiDialog.Show("서버 색인과 이 기기의 이미지 캐시를 비울까요?", "캐시 비우기", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                await _app.Gateway.PostAsync(GatewayClient.StoragePath, Obj("action", "cache", "confirm", true));
                _app.ImageCache.ClearAll();
                PopPage();
                ShowStorageManagement();
            })));
    });

    private void ShowMemorySettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        // Memory language
        var langCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 8) };
        langCombo.Items.Add("영어 (기본값)");
        langCombo.Items.Add("대화 언어");
        langCombo.SelectedIndex = 0;

        var saveLang = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Right };
        saveLang.IsEnabled = false;
        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
                langCombo.SelectedIndex = Str(cfg, "memory_write_language") == "conversation" ? 1 : 0;
                saveLang.IsEnabled = true;
            }
            catch (Exception ex) { MaruiDialog.Show("설정 조회 실패: " + ex.Message); }
        });
        saveLang.Click += async (_, _) =>
        {
            var lang = langCombo.SelectedIndex == 1 ? "conversation" : "english";
            try
            {
                await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath + "/memory-language", Obj("memory_write_language", lang));
                MaruiDialog.Show("새 기억 저장 언어를 저장했습니다.");
            }
            catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
        };

        sp.Children.Add(MakeCard(t, "새 기억 저장 언어",
            new TextBlock { Text = "같은 Gateway 키의 웹·Android·Windows에 함께 적용됩니다.", Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12 },
            langCombo, saveLang));

        var treeHost = new StackPanel();
        sp.Children.Add(MakeCard(t, "기억문서 및 개인 지침 (AGENTS.md)",
            new TextBlock { Text = "AGENTS.md에는 이 키의 개인 지침만 저장되며, 서버 공통 운영 규칙은 별도로 적용됩니다.", TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12, Margin = new Thickness(0, 0, 0, 8) },
            treeHost));

        var permBtn = new Button { Content = "도구 승인과 외부 기억 권한 편집 ›", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Left };
        permBtn.Click += async (_, _) => await OpenRemoteDocumentAsync("/v1/settings/workspace-permissions", "도구 승인과 외부 기억 권한");
        sp.Children.Add(MakeCard(t, "권한 문서", permBtn));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var mem = await _app.Gateway.GetAsync("/v1/settings/memory/documents");
                var docs = Strings(mem, "paths").Where(path => !path.EndsWith('/')).Select(path => Obj("path", path));
                var byFolder = docs.GroupBy(d =>
                {
                    var p = Str(d, "path", Str(d, "name"));
                    int slash = p.IndexOf('/');
                    return slash > 0 ? p[..slash] + "/" : "(루트)";
                });
                foreach (var grp in byFolder)
                {
                    var exp = new Expander { Header = $"{grp.Key} ({grp.Count()})", IsExpanded = grp.Key == "(루트)", Margin = new Thickness(0, 2, 0, 4) };
                    var inner = new StackPanel { Margin = new Thickness(10, 2, 0, 2) };
                    foreach (var doc in grp)
                    {
                        var docPath = Str(doc, "path", Str(doc, "name"));
                        var docUrl = Str(doc, "url", "/v1/settings/memory/documents/" + string.Join("/", docPath.Split('/').Select(Uri.EscapeDataString)));
                        var btn = new Button
                        {
                            Content = "📄 " + docPath,
                            Style = (Style)Application.Current.FindResource("TrayMenuItemStyle")
                        };
                        btn.Click += async (_, _) => await OpenRemoteDocumentAsync(docUrl, docPath);
                        inner.Children.Add(btn);
                    }
                    exp.Content = inner;
                    treeHost.Children.Add(exp);
                }
            }
            catch (Exception ex)
            {
                treeHost.Children.Add(new TextBlock { Text = "문서 목록 조회 실패: " + ex.Message, Foreground = ThemeManager.ToBrush(t.Danger) });
            }
        });

        PushPage("대화 세션", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private async Task OpenRemoteDocumentAsync(string path, string title)
    {
        try
        {
            var doc = await _app.Gateway.GetAsync(path);
            var content = Str(doc, "content");
            var rev = doc["revision"]?.DeepClone();
            var page = new StackPanel { Margin = new Thickness(18) };
            var preview = new MarkdownView(_app.Theme);
            var edit = new Button { Content = AppIcon.Get("edit"), ToolTip = "편집", Style = (Style)FindResource("PlainIconButtonStyle") };
            edit.Click += async (_, _) =>
            {
                var editor = new MarkdownEditorWindow(_app.Theme, title, content, async updated =>
                {
                    await _app.Gateway.SaveDocumentAsync(path, updated, rev);
                }) { Owner = this };
                if (editor.ShowDialog() != true) return;
                try
                {
                    var fresh = await _app.Gateway.GetAsync(path);
                    content = Str(fresh, "content");
                    rev = fresh["revision"]?.DeepClone();
                    preview.Render(content);
                }
                catch (Exception ex)
                {
                    edit.IsEnabled = false;
                    MaruiDialog.Show("저장 후 문서를 다시 열어 확인하세요. " + ex.Message);
                }
            };
            var header = new DockPanel();
            DockPanel.SetDock(edit, Dock.Right);
            header.Children.Add(edit);
            header.Children.Add(Note(title));
            page.Children.Add(header);
            preview.Render(content);
            page.Children.Add(preview);
            PushPage(title, new ScrollViewer { Content = page, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        }
        catch (Exception ex)
        {
            MaruiDialog.Show("문서를 열지 못했습니다: " + ex.Message);
        }
    }

    private void ShowAutomationSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var status = new TextBlock { Text = "예약 목록 불러오는 중…", Foreground = ThemeManager.ToBrush(t.TextMuted) };
        sp.Children.Add(status);

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var ov = await _app.Gateway.GetAsync(GatewayClient.AutomationPath + "/overview");
                sp.Children.Clear();
                var schedules = Rows(ov, "data");
                if (schedules.Count == 0)
                    sp.Children.Add(new TextBlock { Text = "등록된 예약이 없습니다.", Foreground = ThemeManager.ToBrush(t.TextMuted) });
                else
                {
                    foreach (var s in schedules)
                    {
                        sp.Children.Add(MakeCard(t, Str(s, "name", Str(s, "title", "예약")),
                            new TextBlock { Text = Str(s, "repeat_label") + " · " + Str(s, "content"), TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted) }));
                    }
                }
            }
            catch (Exception ex) { status.Text = "불러오기 실패: " + ex.Message; }
        });

        PushPage("예약 및 자동 메시지", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowNotificationSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        var winToggle = new CheckBox
        {
            Content = "이 PC에서 마루이 알림 받기",
            IsChecked = _app.Prefs.NotificationsEnabled,
            Style = (Style)Application.Current.FindResource("ToggleSwitchStyle"),
            Margin = new Thickness(0, 4, 0, 8)
        };
        var statusText = new TextBlock
        {
            Text = $"수신 상태: {_app.Notifications.StatusText}",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12,
            Margin = new Thickness(0, 0, 0, 8)
        };
        winToggle.Click += (_, _) =>
        {
            _app.Notifications.SetEnabled(winToggle.IsChecked == true);
            statusText.Text = $"수신 상태: {_app.Notifications.StatusText}";
        };
        var testBtn = new Button
        {
            Content = "테스트 알림 보내기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Left
        };
        testBtn.Click += (_, _) => _app.TrayNotifications.ShowTest();

        sp.Children.Add(MakeCard(t, "마루이 트레이 알림",
            winToggle, statusText,
            new TextBlock { Text = "현재 테마로 화면 오른쪽 아래에 표시됩니다. Windows 알림 센터에는 남지 않습니다.",
                TextWrapping = TextWrapping.Wrap, FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(0, 0, 0, 6) }, testBtn));

        var serverBox = new StackPanel();
        sp.Children.Add(MakeCard(t, "서버 알림 종류 · 소리 · 방해 금지", serverBox));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var ov = await _app.Gateway.GetAsync(GatewayClient.AutomationPath + "/overview");
                var cfg = Child(ov, "settings");
                void AddToggle(string key, string label, bool def = true)
                {
                    var cb = new CheckBox
                    {
                        Content = label,
                        IsChecked = Bool(cfg, key, def),
                        Style = (Style)Application.Current.FindResource("ToggleSwitchStyle"),
                        Margin = new Thickness(0, 4, 0, 4)
                    };
                    cb.Click += async (_, _) =>
                    {
                        serverBox.IsEnabled = false;
                        var next = cfg.DeepClone().AsObject();
                        next[key] = cb.IsChecked == true;
                        try { cfg = await _app.Gateway.PutAsync(GatewayClient.AutomationPath + "/settings?keep_web_push=true", next); }
                        catch (Exception ex) { cb.IsChecked = Bool(cfg, key, def); MaruiDialog.Show("저장 실패: " + ex.Message); }
                        finally { serverBox.IsEnabled = true; }
                    };
                    serverBox.Children.Add(cb);
                }

                AddToggle("notify_requested", "AI 직접 알림", true);
                AddToggle("notify_schedule", "일정 및 예약 알림", true);
                AddToggle("notify_tool", "예약 도구 실행 결과", true);
                AddToggle("sound", "알림 소리", true);
                AddToggle("preview", "알림 미리보기 표시", true);
                AddToggle("failure", "실패 알림 받기", true);
                AddToggle("quiet", "방해 금지 사용", false);
            }
            catch (Exception ex)
            {
                serverBox.Children.Add(new TextBlock { Text = "서버 알림 설정 조회 실패: " + ex.Message, Foreground = ThemeManager.ToBrush(t.Danger) });
            }
        });

        PushPage("알림 설정", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowDisplayOptions()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        var sizeLabel = new TextBlock { Text = $"화면 글자 크기: {_app.Prefs.FontSize} px", FontWeight = FontWeights.SemiBold };
        var preview = new TextBlock
        {
            Text = "미리보기: 집사야, 오늘 일정과 할 일을 깔끔하게 정리해 뒀어요!",
            TextWrapping = TextWrapping.Wrap,
            FontSize = _app.Prefs.FontSize,
            Padding = new Thickness(10),
            Background = ThemeManager.ToBrush(t.BgSubtle),
            Margin = new Thickness(0, 8, 0, 8)
        };
        var slider = new Slider { Minimum = 14, Maximum = 22, Value = _app.Prefs.FontSize, IsSnapToTickEnabled = true, TickFrequency = 1 };
        slider.ValueChanged += (_, _) =>
        {
            int sz = (int)Math.Round(slider.Value);
            sizeLabel.Text = $"화면 글자 크기: {sz} px";
            preview.FontSize = sz;
            _app.Theme.SetFontSize(sz);
            DisplaySettingsChanged?.Invoke();
        };

        sp.Children.Add(MakeCard(t, "글자 크기", sizeLabel, slider, preview));
        var limit = new Slider { Minimum = 1, Maximum = 500, IsSnapToTickEnabled = true, TickFrequency = 1 };
        var badge = Note("");
        limit.ValueChanged += (_, _) => badge.Text = $"{(int)limit.Value} MiB";
        var save = MaruiDialog.Button("저장", async () =>
        {
            try
            {
                int value = (int)limit.Value;
                await _app.Gateway.PutAsync(GatewayClient.GeneralSettingsPath + "/attachment-limit", Obj("attachment_limit_mib", value));
                AttachmentLimitChanged?.Invoke(value);
                badge.Text = $"{value} MiB · 저장했습니다.";
            }
            catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
        });
        limit.IsEnabled = save.IsEnabled = false;
        sp.Children.Add(MakeCard(t, "메시지당 첨부 총용량", badge, limit, save));
        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var cfg = await _app.Gateway.GetAsync(GatewayClient.GeneralSettingsPath);
                limit.Value = Int(cfg, "attachment_limit_mib", 500);
                badge.Text = $"{(int)limit.Value} MiB";
                limit.IsEnabled = save.IsEnabled = true;
            }
            catch (Exception ex) { badge.Text = ex.Message; }
        });
        PushPage("일반 옵션", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowFontSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        foreach (var fontName in ThemeCatalog.FontOptions)
        {
            var isSelected = _app.Prefs.FontFamily == fontName;
            var family = ThemeManager.ResolveFontFamily(fontName);
            var inner = new StackPanel();
            inner.Children.Add(new TextBlock
            {
                Text = isSelected ? $"✓ {fontName}" : fontName,
                FontWeight = FontWeights.Bold,
                FontFamily = family,
                Foreground = ThemeManager.ToBrush(isSelected ? t.Primary : t.TextMain)
            });
            inner.Children.Add(new TextBlock
            {
                Text = "가나다라마바사 ABCDEFG 0123456789 · 오늘의 일정과 기록",
                FontFamily = family,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                Margin = new Thickness(0, 4, 0, 0)
            });
            var row = new Border
            {
                CornerRadius = new CornerRadius(14),
                Background = ThemeManager.ToBrush(isSelected ? t.PrimarySoft : t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(isSelected ? t.Primary : t.Border),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(14, 10, 14, 10),
                Margin = new Thickness(0, 0, 0, 8),
                Cursor = System.Windows.Input.Cursors.Hand,
                Child = inner
            };
            row.MouseLeftButtonUp += (_, _) =>
            {
                _app.Theme.SetFontFamily(fontName);
                DisplaySettingsChanged?.Invoke();
                PopPage();
                ShowFontSettings();
            };
            sp.Children.Add(row);

            var lic = EmbeddedAssets.FontLicense(fontName);
            if (!string.IsNullOrEmpty(lic))
            {
                var licBtn = new Button { Content = $"{fontName} 라이선스 보기", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), FontSize = 11.5, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(4, -4, 0, 8) };
                licBtn.Click += (_, _) => MaruiDialog.Show(lic, $"{fontName} SIL OFL 라이선스");
                sp.Children.Add(licBtn);
            }
        }

        PushPage("글꼴", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void PickColor(TextBox source, string title)
    {
        var panel = new StackPanel();
        var dialog = MaruiDialog.Create(this, title, panel, out var buttons);
        var sample = new Border { Height = 64, CornerRadius = new CornerRadius(14) };
        panel.Children.Add(sample);
        var hex = Field(panel, "HEX", source.Text, 7);
        var channels = new List<Slider>();
        bool syncing = false;
        foreach (var label in new[] { "빨강 (R)", "초록 (G)", "파랑 (B)" })
        {
            var caption = Note(label);
            var slider = new Slider { Minimum = 0, Maximum = 255, TickFrequency = 1, IsSnapToTickEnabled = true };
            channels.Add(slider);
            panel.Children.Add(caption);
            panel.Children.Add(slider);
            slider.ValueChanged += (_, _) =>
            {
                caption.Text = $"{label} · {slider.Value:0}";
                if (!syncing) hex.Text = "#" + string.Concat(channels.Select(c => ((int)c.Value).ToString("X2")));
            };
        }
        var apply = MaruiDialog.Button("적용", () => { source.Text = ThemeCatalog.NormalizeHex(hex.Text); dialog.Close(); });
        void Sync()
        {
            var norm = ThemeCatalog.NormalizeHex(hex.Text);
            apply.IsEnabled = norm.Length == 7;
            if (!apply.IsEnabled) return;
            syncing = true;
            var rgb = RgbColor.Parse(norm);
            channels[0].Value = rgb.R;
            channels[1].Value = rgb.G;
            channels[2].Value = rgb.B;
            sample.Background = ThemeManager.ToBrush(rgb);
            syncing = false;
        }
        hex.TextChanged += (_, _) => Sync();
        Sync();
        buttons.Children.Add(MaruiDialog.Button("취소", dialog.Close));
        buttons.Children.Add(apply);
        dialog.ShowDialog();
    }

    private void ShowThemeSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        // Pure White accent swatches & custom hex
        var swatchWrap = new WrapPanel { Margin = new Thickness(0, 6, 0, 8) };
        foreach (var (hex, label) in ThemeCatalog.PureWhiteAccents)
        {
            var swatchBtn = new Button
            {
                ToolTip = $"{label} ({hex})",
                Width = 34,
                Height = 34,
                Margin = new Thickness(0, 0, 8, 6),
                Background = ThemeManager.ToBrush(RgbColor.Parse(hex)),
                BorderBrush = ThemeManager.ToBrush(_app.Prefs.PureWhiteAccent.Equals(hex, StringComparison.OrdinalIgnoreCase) ? t.TextMain : t.Border),
                BorderThickness = new Thickness(2),
                Cursor = System.Windows.Input.Cursors.Hand
            };
            swatchBtn.Click += (_, _) =>
            {
                _app.Theme.SetTheme(ThemeCatalog.DefaultThemeId, hex);
                DisplaySettingsChanged?.Invoke();
                PopPage();
                ShowThemeSettings();
            };
            swatchWrap.Children.Add(swatchBtn);
        }

        var hexBox = new TextBox { Text = _app.Prefs.PureWhiteAccent, Width = 110, Padding = new Thickness(8, 5, 8, 5), Margin = new Thickness(0, 0, 8, 0) };
        var applyHex = new Button { Content = "직접 색 적용", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        applyHex.Click += (_, _) =>
        {
            var norm = ThemeCatalog.NormalizeHex(hexBox.Text);
            if (string.IsNullOrEmpty(norm)) { MaruiDialog.Show("예: #2563EB 형식으로 입력하세요."); return; }
            _app.Theme.SetTheme(ThemeCatalog.DefaultThemeId, norm);
            DisplaySettingsChanged?.Invoke();
            PopPage();
            ShowThemeSettings();
        };
        var hexRow = new WrapPanel();
        hexRow.Children.Add(hexBox);
        hexRow.Children.Add(applyHex);
        hexRow.Children.Add(MaruiDialog.Button("포인트 색 직접 선택", () => PickColor(hexBox, "포인트 색 직접 선택")));

        sp.Children.Add(MakeCard(t, "퓨어 화이트 포인트 색", swatchWrap, hexRow));

        var chipHex = new TextBox { Text = _app.Prefs.ChipColor, Width = 108, MaxLength = 7, Padding = new Thickness(8, 5, 8, 5) };
        var sample = new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(10),
            BorderBrush = Brushes.Black, BorderThickness = new Thickness(1), Margin = new Thickness(0, 0, 8, 0),
            Background = ThemeManager.ToBrush(RgbColor.Parse(_app.Prefs.ChipColor)) };
        var chipRow = new WrapPanel();
        chipRow.Children.Add(sample);
        chipRow.Children.Add(chipHex);
        chipRow.Children.Add(MaruiDialog.Button("RGB", () => PickColor(chipHex, "의도칩 배경색")));
        foreach (string label in new[] { "적용", "기본색으로 복원" })
        {
            var action = new Button { Content = label, Style = (Style)FindResource("PlainTextButtonStyle") };
            action.Click += (_, _) =>
            {
                var hex = label == "적용" ? ThemeCatalog.NormalizeHex(chipHex.Text) : LocalPreferences.DefaultChipColor;
                if (hex.Length == 0) { MaruiDialog.Show("6자리 HEX 색상 코드를 입력하세요."); return; }
                chipHex.Text = _app.Prefs.ChipColor = hex;
                sample.Background = ThemeManager.ToBrush(RgbColor.Parse(hex));
                _app.Theme.ReloadAndApply();
            };
            chipRow.Children.Add(action);
        }
        sp.Children.Add(MakeCard(t, "의도칩 배경색", chipRow));

        foreach (var themeDef in _app.Theme.Catalog.Themes)
        {
            bool active = _app.Prefs.ThemeId == themeDef.Id;
            var dock = new DockPanel();
            var dots = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
            dots.Children.Add(new Border { Width = 18, Height = 18, CornerRadius = new CornerRadius(9), Background = ThemeManager.ToBrush(themeDef.Primary), Margin = new Thickness(0, 0, 4, 0) });
            dots.Children.Add(new Border { Width = 18, Height = 18, CornerRadius = new CornerRadius(9), Background = ThemeManager.ToBrush(themeDef.Secondary) });
            DockPanel.SetDock(dots, Dock.Right);
            dock.Children.Add(dots);

            var info = new StackPanel();
            info.Children.Add(new TextBlock { Text = (active ? "✓ " : "") + themeDef.NameKo, FontWeight = FontWeights.Bold, Foreground = ThemeManager.ToBrush(t.TextMain) });
            info.Children.Add(new TextBlock { Text = themeDef.Description, TextWrapping = TextWrapping.Wrap, FontSize = 11.5, Foreground = ThemeManager.ToBrush(t.TextMuted) });
            dock.Children.Add(info);

            var card = new Border
            {
                CornerRadius = new CornerRadius(14),
                Background = ThemeManager.ToBrush(active ? t.PrimarySoft : t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(active ? t.Primary : t.Border),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(14, 10, 14, 10),
                Margin = new Thickness(0, 0, 0, 8),
                Cursor = System.Windows.Input.Cursors.Hand,
                Child = dock
            };
            card.MouseLeftButtonUp += (_, _) =>
            {
                _app.Theme.SetTheme(themeDef.Id);
                DisplaySettingsChanged?.Invoke();
                PopPage();
                ShowThemeSettings();
            };
            sp.Children.Add(card);
        }

        PushPage("테마", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowChatStyleSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };

        var styleCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 10) };
        styleCombo.Items.Add("Original");
        styleCombo.Items.Add("의도 칩");
        styleCombo.SelectedIndex = _app.Prefs.ChatStyle == "intent" ? 1 : 0;

        var widthLabel = new TextBlock { Text = $"대화창 카드 가로 최대 크기 비율: {_app.Prefs.CardWidthPercent}%" };
        var widthSlider = new Slider { Minimum = 40, Maximum = 100, Value = _app.Prefs.CardWidthPercent, IsSnapToTickEnabled = true, TickFrequency = 5, Margin = new Thickness(0, 4, 0, 10) };
        widthSlider.ValueChanged += (_, _) => widthLabel.Text = $"대화창 카드 가로 최대 크기 비율: {(int)widthSlider.Value}%";

        var cardFontLabel = new TextBlock { Text = $"카드 글자 크기: {_app.Prefs.CardFontSize} px" };
        var cardFontSlider = new Slider { Minimum = 12, Maximum = 24, Value = _app.Prefs.CardFontSize, IsSnapToTickEnabled = true, TickFrequency = 1, Margin = new Thickness(0, 4, 0, 12) };
        cardFontSlider.ValueChanged += (_, _) => cardFontLabel.Text = $"카드 글자 크기: {(int)cardFontSlider.Value} px";

        var sample = new TextBlock { Text = "미리보기 · 시각화 카드", TextWrapping = TextWrapping.Wrap,
            Background = ThemeManager.ToBrush(t.BgSubtle), Padding = new Thickness(12), HorizontalAlignment = HorizontalAlignment.Left };
        void Preview()
        {
            sample.Width = Math.Max(0, sp.ActualWidth - 48) * widthSlider.Value / 100;
            sample.FontSize = cardFontSlider.Value;
        }
        sp.SizeChanged += (_, _) => Preview();
        bool following = false;
        void Apply()
        {
            Preview();
            _app.Theme.ReloadAndApply();
            DisplaySettingsChanged?.Invoke();
        }
        widthSlider.ValueChanged += (_, _) => { _app.Prefs.CardWidthPercent = (int)widthSlider.Value; Apply(); };
        cardFontSlider.ValueChanged += (_, _) => { if (!following) { _app.Prefs.CardFontSize = (int)cardFontSlider.Value; Apply(); } };
        styleCombo.SelectionChanged += (_, _) => { _app.Prefs.ChatStyle = styleCombo.SelectedIndex == 1 ? "intent" : "original"; Apply(); };
        var applyBtn = MaruiDialog.Button("화면 글자 크기 따르기", () =>
        {
            following = true;
            _app.Prefs.SetGlobal("marui-chat-card-font", null);
            cardFontSlider.Value = _app.Prefs.FontSize;
            following = false;
            Apply();
        });

        sp.Children.Add(MakeCard(t, "채팅창 스타일 및 크기",
            new TextBlock { Text = "채팅창 스타일", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }, styleCombo,
            new TextBlock
            {
                Text = "의도 칩의 ＋·−, 제목, 화살표로 원문을 열고 닫습니다. 해시태그·시간·여백으로 답변을 따로 접거나 펼칩니다.",
                Foreground = ThemeManager.ToBrush(t.TextMuted), TextWrapping = TextWrapping.Wrap
            },
            widthLabel, widthSlider,
            cardFontLabel, cardFontSlider, sample,
            applyBtn));

        PushPage("채팅창", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowSkillLibrary()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var importFolderBtn = new Button { Content = "📁 폴더에서 스킬 가져오기", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), HorizontalAlignment = HorizontalAlignment.Left };
        importFolderBtn.Click += async (_, _) =>
        {
            var folder = MediaHelper.PickFolder("가져올 스킬 폴더 선택");
            if (string.IsNullOrEmpty(folder)) return;
            try
            {
                var files = MediaHelper.ReadSkillFolderFiles(folder);
                var gateway = _app.Gateway;
                var catalog = await gateway.GetAsync(GatewayClient.SkillsPath);
                var preview = await gateway.PostAsync(GatewayClient.SkillsPath,
                    Obj("source", "folder", "name", Path.GetFileName(folder), "files", files));
                var name = Str(preview, "name");
                var skills = catalog["skills"]!.AsArray();
                var existing = skills.FirstOrDefault(s => Str(s, "name") == name);
                int index = existing is null ? skills.Count : skills.IndexOf(existing);
                var warning = existing is null ? "설치할까요?" : "같은 이름의 스킬과 실행 설정을 교체하고 수정 승인을 초기화할까요?";
                if (MaruiDialog.Show(this, name + "\n" + Str(preview, "content") + "\n" + warning,
                    "스킬 검토", MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes) return;
                if (existing is null) skills.Add(preview);
                else
                {
                    preview["id"] = existing["id"]?.DeepClone();
                    skills[index] = preview;
                }
                await gateway.PutAsync(GatewayClient.SkillsPath, Obj("revision", catalog["revision"],
                    "install_request", Guid.NewGuid().ToString("D"), "imported_index", index, "skills", skills));
                MaruiDialog.Show("스킬을 가져왔습니다.");
                PopPage();
                ShowSkillLibrary();
            }
            catch (Exception ex) { MaruiDialog.Show("스킬 가져오기 실패: " + ex.Message); }
        };
        sp.Children.Add(importFolderBtn);

        var listHost = new StackPanel { Margin = new Thickness(0, 8, 0, 0) };
        sp.Children.Add(listHost);

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var res = await _app.Gateway.GetAsync(GatewayClient.SkillsPath);
                var items = Rows(res, "skills");
                if (items.Count == 0) items = Rows(res, "items");
                foreach (var sk in items)
                {
                    listHost.Children.Add(MakeCard(t, Str(sk, "name", Str(sk, "id", "스킬")),
                        new TextBlock { Text = Str(sk, "description"), TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted) }));
                }
            }
            catch (Exception ex) { listHost.Children.Add(new TextBlock { Text = "스킬 목록 조회 실패: " + ex.Message }); }
        });

        PushPage("스킬 라이브러리", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowVaultSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        CaptureGuard.Protect(this);
        var host = new StackPanel();
        sp.Children.Add(new TextBlock { Text = "🔒 Secret 및 Key 화면에서는 화면 캡처가 자동으로 차단됩니다.", Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12, Margin = new Thickness(0, 0, 0, 10) });
        sp.Children.Add(host);

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var data = await _app.Gateway.GetAsync(GatewayClient.VaultPath);
                var items = Rows(data, "items");
                if (items.Count == 0)
                    host.Children.Add(new TextBlock { Text = "저장된 비밀값이 없습니다.", Foreground = ThemeManager.ToBrush(t.TextMuted) });
                else
                {
                    foreach (var v in items)
                    {
                        var vid = Str(v, "id");
                        var del = new Button { Content = "삭제", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger), HorizontalAlignment = HorizontalAlignment.Right };
                        del.Click += async (_, _) =>
                        {
                            if (MaruiDialog.Show("삭제하면 연결이 해제되고 관련 예약이 보류됩니다. 삭제한 값은 복구할 수 없습니다. 삭제할까요?", "삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                            {
                                await _app.Gateway.PostAsync(GatewayClient.VaultPath, Obj("action", "delete", "item", vid, "revision", data["revision"], "confirm", true));
                                PopPage();
                                ShowVaultSettings();
                            }
                        };
                        host.Children.Add(MakeCard(t, $"{Str(v, "label", "항목")} ({Str(v, "category", "-")})", del));
                    }
                }
            }
            catch (Exception ex) { host.Children.Add(new TextBlock { Text = "조회 실패: " + ex.Message }); }
        });

        var sv = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp };
        sv.Unloaded += (_, _) => CaptureGuard.Release(this);
        PushPage("Secret 및 Key", sv);
    }

    private void ShowGatewaySdk()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var searchBox = new TextBox { Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 0, 0, 10) };
        var host = new StackPanel();
        sp.Children.Add(new TextBlock { Text = "SDK 실시간 검색", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        sp.Children.Add(searchBox);
        sp.Children.Add(host);

        List<JsonObject> all = new();
        void RenderFiltered()
        {
            host.Children.Clear();
            var q = searchBox.Text.Trim();
            foreach (var item in all.Where(x => string.IsNullOrEmpty(q) || x.ToJsonString().Contains(q, StringComparison.OrdinalIgnoreCase)))
            {
                host.Children.Add(MakeCard(t, Str(item, "name", Str(item, "namespace", "SDK")),
                    new TextBlock { Text = Str(item, "description", Str(item, "signature")), TextWrapping = TextWrapping.Wrap, FontFamily = new FontFamily("Consolas"), FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) }));
            }
        }
        searchBox.TextChanged += (_, _) => RenderFiltered();

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var res = await _app.Gateway.GetAsync(GatewayClient.ToolLibraryPath + "/sdk");
                all = Rows(res, "items");
                if (all.Count == 0) all = Rows(res, "namespaces");
                RenderFiltered();
            }
            catch (Exception ex) { host.Children.Add(new TextBlock { Text = "SDK 조회 실패: " + ex.Message }); }
        });

        PushPage("Gateway SDK", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowTaskRunner()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var info = new TextBlock { Text = "Task Runner 상태 불러오는 중…", TextWrapping = TextWrapping.Wrap, FontFamily = new FontFamily("Consolas"), FontSize = 12 };
        sp.Children.Add(MakeCard(t, "Task Runner 상태", info));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var ch = await _app.Gateway.GetAsync(GatewayClient.RunnerPath + "channels");
                var st = await _app.Gateway.GetAsync(GatewayClient.RunnerPath + "storage");
                info.Text = ch.ToJsonString(new System.Text.Json.JsonSerializerOptions { WriteIndented = true })
                    + "\n\n" + st.ToJsonString(new System.Text.Json.JsonSerializerOptions { WriteIndented = true });
            }
            catch (Exception ex) { info.Text = "조회 실패: " + ex.Message; }
        });

        PushPage("Task Runner", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowToolRunner()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var ring = new SlotRingControl(_app.Theme, 0, 1) { HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 8, 0, 8) };
        var desc = new TextBlock { Text = "실행 슬롯 불러오는 중…", HorizontalAlignment = HorizontalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMuted) };
        sp.Children.Add(MakeCard(t, "Tool Runner 슬롯 현황 (10초 자동 갱신)", ring, desc));

        async Task Poll()
        {
            try
            {
                var ex = await _app.Gateway.GetAsync(GatewayClient.RunnerPath + "execution");
                int used = Int(ex, "occupied");
                int total = Math.Max(1, Int(ex, "slots", 1));
                ring.UpdateSlots(used, total);
                desc.Text = $"사용 중 {used} / 전체 {total} · 대기 {Int(ex, "waiting")}건";
            }
            catch (Exception e) { desc.Text = "조회 실패: " + e.Message; }
        }

        _ = Poll();
        _runnerTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(10) };
        _runnerTimer.Tick += (_, _) => _ = Poll();
        _runnerTimer.Start();

        PushPage("Tool Runner", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private void ShowLabSettings()
    {
        var t = _app.Theme.Current;
        var sp = new StackPanel { Margin = new Thickness(18) };
        var cb = new CheckBox
        {
            Content = "AI 응답 시 이전 사람 간 대화(Silent) 맥락 포함",
            Style = (Style)Application.Current.FindResource("ToggleSwitchStyle"),
            Margin = new Thickness(0, 4, 0, 8)
        };
        var desc = new TextBlock
        {
            Text = "켜짐: 직전 AI 응답 이후 Silent 모드로 두 사람이 주고받은 대화를 묶어 마스터 AI 세션에 전달합니다.\n꺼짐: AI에게 보낸 메시지 1건만 AI에 전달합니다.",
            TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = 12
        };
        sp.Children.Add(MakeCard(t, "공유 대화 AI 맥락 전달", cb, desc));

        _ = Dispatcher.InvokeAsync(async () =>
        {
            try
            {
                var data = await _app.Gateway.GetAsync("/v1/settings/lab");
                cb.IsChecked = Bool(data, "shared_ai_include_context", true);
                cb.Click += async (_, _) =>
                {
                    try { await _app.Gateway.PutAsync("/v1/settings/lab", Obj("shared_ai_include_context", cb.IsChecked == true)); }
                    catch { }
                };
            }
            catch { }
        });

        PushPage("실험실", new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = sp });
    }

    private static Border MakeCard(ResolvedTheme t, string title, params UIElement[] children)
    {
        var stack = new StackPanel();
        stack.Children.Add(new TextBlock
        {
            Text = title,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            Margin = new Thickness(0, 0, 0, 8)
        });
        foreach (var ch in children) stack.Children.Add(ch);
        return new Border
        {
            CornerRadius = new CornerRadius(16),
            Background = ThemeManager.ToBrush(t.BgSurface),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            Padding = new Thickness(14),
            Margin = new Thickness(0, 0, 0, 12),
            Child = stack
        };
    }
}
