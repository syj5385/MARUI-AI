using System.Net.Http;
using MaruiWindowsNative.Core.Theme;
using System.Text;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

public partial class ChatPaneControl : UserControl
{
    private readonly App _app;
    private readonly List<JsonObject> _turns = new();
    private ClarificationControl? _clarification;
    private readonly List<LocalAttachment> _pendingFiles = new();
    private readonly Dictionary<string,List<LocalAttachment>> _replyFiles = new(StringComparer.Ordinal);

    private sealed class ReplyEditor : StackPanel
    {
        public Action? Restore { get; set; }
    }

    private sealed class TopicRow(string id, UIElement composer) : Grid
    {
        public string Id { get; } = id;
        public StackPanel Body { get; } = new();
        public StackPanel Answer { get; } = new();
        public UIElement Composer { get; } = composer;
    }
    private readonly Queue<(string Text, List<LocalAttachment> Files, string? IntentParent, string? Clarification)> _queuedMessages = new();
    private readonly Dictionary<string, CancellationTokenSource> _activeStreams = new(StringComparer.Ordinal);
    private readonly Dictionary<string, StringBuilder> _streamPartials = new(StringComparer.Ordinal);
    private readonly Dictionary<string, List<string>> _workHistoryByTurn = new(StringComparer.Ordinal);
    private readonly Dictionary<string, string> _followUpDrafts = new(StringComparer.Ordinal);
    private readonly HashSet<string> _collapsedTopics = new(StringComparer.Ordinal);
    private readonly HashSet<string> _expandedOriginals = new(StringComparer.Ordinal);
    private readonly List<IDisposable> _disposableCards = new();

    private readonly Dictionary<string, TurnProgress> _progress = new();
    private readonly Dictionary<string, LiveProgress> _progressViews = new();
    private readonly HashSet<string> _expandedHistory = new();
    private readonly Dictionary<string, AnswerView> _answers = new();
    private readonly Dictionary<(string Turn, string Url, int Index), HtmlCardControl> _htmlCards = new();
    private readonly List<FrameworkElement> _sizedItems = new();
    private readonly List<(Grid Topic, Border Chip, Border Mark)> _headers = new();
    private bool _topicOpen;
    private bool TopicMode => UsesTopics(_currentSession);
    private bool UsesTopics(JsonObject session) => session["shared"] is not JsonObject &&
        Str(session, "chat_style", SessionId(session).Length == 0 ? "original" : _app.Prefs.LegacyChatStyle) == "intent";
    private int _setupRows;
    private string _olderCursor = "";
    private bool _loadingEarlier;
    private bool _historyTopics;
    private bool AtEnd => ChatScroll.ScrollableHeight - ChatScroll.VerticalOffset < 4;

    private JsonObject _currentSession = new();
    private List<JsonObject> _availableModels = new();
    private JsonObject? _selectedModel;
    private string _selectedReasoning = "";
    private bool _planMode;
    private bool _silentMode;
    private bool _sending;
    private bool _usageAllowed;
    private JsonObject _homeSetup = new();
    private bool _savingSetup;
    private readonly Dictionary<string, (string Text, LocalAttachment[] Files)> _sessionDrafts = new();
    private readonly List<(string Text, List<LocalAttachment> Files, string? Parent)> _failedDrafts = new();
    private int _attachmentLimitMib = 500;
    public void SetAttachmentLimit(int mib)
    {
        _attachmentLimitMib = mib;
        RenderPendingFiles();
    }
    private string? _lastDismissedTurnId;
    private DispatcherTimer? _undoTimer;
    private int _loadGeneration;

    public string CurrentSessionId => SessionId(_currentSession);
    public JsonObject CurrentSession => _currentSession;
    internal bool HasUpdateBlocker => _sending || HasPendingTurn || _queuedMessages.Count > 0 ||
        PromptBox.Text.Length > 0 || _pendingFiles.Count > 0 || _followUpDrafts.Count > 0 ||
        _sessionDrafts.Count > 0 || _failedDrafts.Count > 0 || _replyFiles.Values.Any(files => files.Count > 0);
    public bool HasPendingTurn => _turns.Any(IsRunning);

    public event Action<string>? NoticeRequested;
    public event Action? FirstSetupCompleted;
    public event Action? SessionsListRefreshRequested;
    public event Action<string>? SessionChanged;
    public event Action<double, double>? ReadingScrolled;
    private bool _followingEnd;

    public void SetHeaderOffset(double hidden)
    {
        // The viewport grows by exactly this amount. Preserve the scroll range
        // and the on-screen position of the reader's text in both panes.
        TranscriptHost.Margin = new Thickness(0, hidden, 0, 0);
        PinHeaders();
    }

    public ChatPaneControl(App app)
    {
        _app = app;
        InitializeComponent();

        TrackComposition(PromptBox);
        PhotoItem.Content = AppIcon.Label("photo", "사진·동영상");
        FileItem.Content = AppIcon.Label("document", "모든 파일");
        _app.Theme.ThemeChanged += () => Dispatcher.InvokeAsync(() =>
        {
            RenderPendingFiles();
            RenderQueue();
            UpdateSilentStyle();
            PlanBtn.SetResourceReference(ForegroundProperty, _planMode ? "PrimaryBrush" : "TextMutedBrush");
            RefreshView();
        });
        SizeChanged += (_, _) =>
        {
            ModelBtn.MaxWidth = Math.Clamp(ActualWidth - (SilentBtn.IsVisible ? 300 : 224), 84, 230);
            UpdateWidths();
        };
        ChatScroll.PreviewMouseWheel += RouteTranscriptWheel;
        ChatScroll.ScrollChanged += (_, e) =>
        {
            if (e.OriginalSource != ChatScroll) return;
            if (!_followingEnd && e.VerticalChange != 0 && e.ExtentHeightChange == 0 &&
                e.ViewportHeightChange == 0)
            {
                ReadingScrolled?.Invoke(e.VerticalChange, e.VerticalOffset);
                if (e.VerticalChange < 0 && e.VerticalOffset <= 96) _ = LoadEarlierAsync();
            }
            PinHeaders();
        };
        TranscriptHost.SizeChanged += (_, _) => PinHeaders();
        PreviewDragOver += (_, e) =>
        {
            if (e.Data.GetDataPresent(DataFormats.FileDrop))
            {
                e.Effects = DragDropEffects.Copy;
                e.Handled = true;
            }
        };
        Drop += (_, e) =>
        {
            if (e.Data.GetDataPresent(DataFormats.FileDrop) && e.Data.GetData(DataFormats.FileDrop) is string[] files)
                AddLocalFiles(files, asPhoto: false);
        };
    }

    // Read-only RichTextBoxes and horizontal table viewers otherwise consume
    // wheel events even when there is no vertical range for them to scroll.
    private void RouteTranscriptWheel(object sender, MouseWheelEventArgs e)
    {
        if (e.Handled || e.Delta == 0 || Keyboard.Modifiers != ModifierKeys.None) return;
        var node = e.OriginalSource as DependencyObject;
        while (node != null && node != ChatScroll)
        {
            if (node is ScrollViewer nested && nested.VerticalScrollBarVisibility != ScrollBarVisibility.Disabled &&
                (e.Delta > 0 ? nested.VerticalOffset > 0 : nested.VerticalOffset < nested.ScrollableHeight)) return;
            node = node is Visual or System.Windows.Media.Media3D.Visual3D
                ? VisualTreeHelper.GetParent(node) : LogicalTreeHelper.GetParent(node);
        }
        if (e.Delta > 0 && ChatScroll.VerticalOffset <= 96) _ = LoadEarlierAsync();
        if (ChatScroll.ScrollableHeight <= 0) return;
        var lines = SystemParameters.WheelScrollLines;
        var step = lines < 0 ? ChatScroll.ViewportHeight : lines * 16d;
        ChatScroll.ScrollToVerticalOffset(ChatScroll.VerticalOffset - step * e.Delta / 120d);
        e.Handled = true;
    }

    private double ContentLimit => PaneLayout.CardWidth(
        ActualWidth - ChatScroll.Padding.Left - ChatScroll.Padding.Right,
        TranscriptHost.MaxWidth, TopicMode, _app.Prefs.CardWidthPercent);

    private void UpdateWidths()
    {
        if (FileScroll != null && ActualHeight > 0) FileScroll.MaxHeight = Math.Min(160, ActualHeight / 4);
        double limit = ContentLimit;
        foreach (var item in _sizedItems)
        {
            item.MaxWidth = limit;
            if (!double.IsNaN(item.Width)) item.Width = limit;
        }
    }

    private void PinHeaders()
    {
        foreach (var (topic, chip, mark) in _headers)
        {
            if (!topic.IsVisible || !topic.IsArrangeValid) continue;
            double top = topic.TranslatePoint(new Point(), TranscriptHost).Y;
            double offset = Math.Clamp(ChatScroll.VerticalOffset - TranscriptHost.Margin.Top - top, 0, Math.Max(0, topic.ActualHeight - chip.ActualHeight - 6));
            ((TranslateTransform)chip.RenderTransform).Y = offset;
            ((TranslateTransform)mark.RenderTransform).Y = offset;
        }
    }

    private void ShowComposer(bool open)
    {
        _topicOpen = open;
        bool fold = TopicMode && _turns.Count > 0 && !open;
        ComposerDock.Visibility = fold ? Visibility.Collapsed : Visibility.Visible;
        NewTopicFab.Visibility = fold ? Visibility.Visible : Visibility.Collapsed;
    }

    public void FocusComposer()
    {
        ShowComposer(true);
        PromptBox.Focus();
        PromptBox.CaretIndex = PromptBox.Text.Length;
    }

    public void ResetLogin()
    {
        _olderCursor = "";
        _loadingEarlier = false;
        ++_loadGeneration;
        StopAllStreams();
        DisposeCards();
        _queuedMessages.Clear();
        _failedDrafts.Clear();
        _pendingFiles.Clear();
        _followUpDrafts.Clear();
        _replyFiles.Clear();
        _expandedOriginals.Clear();
        _expandedUsage.Clear();
        _expandedDownloads.Clear();
        _collapsedTopics.Clear();
        _turns.Clear();
        _workHistoryByTurn.Clear();
        _progress.Clear();
        _expandedHistory.Clear();
        _jobs.Clear();
        _currentSession = new JsonObject();
        _sending = false;
        _sessionDrafts.Clear();
        _history.Clear();
        _historyIndex = -1;
        _homeSetup = new();
        FirstSetupHost.Children.Clear();
        _savingSetup = false;
        _selectedModel = null;
        _selectedReasoning = "";
        _undoTimer?.Stop();
        _lastDismissedTurnId = null;
        PromptBox.Clear();
        TranscriptHost.Children.Clear();
        RenderPendingFiles();
        RenderQueue();
    }

    public void ConfigureEnvironment(List<JsonObject> models, JsonObject generalSettings, bool usageAllowed, JsonObject setup)
    {
        _availableModels = models;
        _usageAllowed = usageAllowed;
        _homeSetup = setup;
        _attachmentLimitMib = Int(generalSettings, "attachment_limit_mib", 500);

        if (_selectedModel is null && models.Count > 0)
        {
            var defaultId = Str(generalSettings, "default_model", Str(generalSettings, "model"));
            _selectedModel = models.FirstOrDefault(m => Str(m, "id") == defaultId) ?? models[0];
            _selectedReasoning = Str(generalSettings, "default_reasoning_effort", Str(generalSettings, "reasoning_effort"));
        }
        UpdateModelButtonLabel();
        RenderHomeOverlay();
    }

    internal void SetModelDefaults(JsonObject settings)
    {
        if(CurrentSessionId.Length>0)return;
        _selectedModel=_availableModels.FirstOrDefault(m=>Str(m,"id")==Str(settings,"default_model")&&Str(m,"backend")==Str(settings,"default_backend"))
            ?? _availableModels.FirstOrDefault();
        _selectedReasoning=Str(settings,"default_reasoning_effort");
        UpdateModelButtonLabel();
    }

    private void SwitchDraft(string sessionId)
    {
        if (sessionId == CurrentSessionId) return;
        if (PromptBox.Text.Length > 0 || _pendingFiles.Count > 0)
            _sessionDrafts[CurrentSessionId] = (PromptBox.Text, _pendingFiles.ToArray());
        _pendingFiles.Clear();
        _showFiles = false;
        PromptBox.Clear();
        if (_sessionDrafts.Remove(sessionId, out var draft))
        {
            PromptBox.Text = draft.Text;
            PromptBox.CaretIndex = draft.Text.Length;
            _pendingFiles.AddRange(draft.Files);
            ShowComposer(true);
        }
        RenderPendingFiles();
    }

    private readonly List<(string Id, string Style)> _history = new();
    private int _historyIndex = -1;

    private void RememberSession(int? destination = null)
    {
        if (destination is int index) { _historyIndex = index; return; }
        var next = (CurrentSessionId, TopicMode ? "intent" : "original");
        if (_historyIndex >= 0 && _history[_historyIndex] == next) return;
        _history.RemoveRange(_historyIndex+1, _history.Count-_historyIndex-1);
        _history.Add(next);
        if (_history.Count > 64) _history.RemoveAt(0);
        _historyIndex = _history.Count-1;
    }

    internal bool Traverse(bool forward)
    {
        int index = _historyIndex + (forward ? 1 : -1);
        if (_sending || index < 0 || index >= _history.Count) return false;
        var entry = _history[index];
        _ = OpenSessionAsync(entry.Id, entry.Style, index);
        return true;
    }

    public Task OpenSessionAsync(string sessionId, string newChatStyle = "original") =>
        OpenSessionAsync(sessionId, newChatStyle, null);

    private async Task OpenSessionAsync(string sessionId, string newChatStyle, int? destination)
    {
        int gen = ++_loadGeneration;
        _olderCursor = "";
        _loadingEarlier = false;
        bool same = !string.IsNullOrWhiteSpace(sessionId) && sessionId == CurrentSessionId;
        bool follow = !same || AtEnd;
        if (!same)
        {
            StopAllStreams();
            DisposeCards();
            _turns.Clear();
            _clarification = null;
            _jobs.Clear();
            TranscriptHost.Children.Clear();
            _workHistoryByTurn.Clear();
            _progress.Clear();
            _expandedHistory.Clear();
            _queuedMessages.Clear();
            _failedDrafts.Clear();
            RenderQueue();
            ShowComposer(false);
        }

        if (string.IsNullOrWhiteSpace(sessionId))
        {
            SwitchDraft("");
            _currentSession = Obj("chat_style", newChatStyle);
            SilentBtn.Visibility = Visibility.Collapsed;
            _silentMode = false;
            HomeOverlay.Visibility = Visibility.Visible;
            NewTopicFab.Visibility = Visibility.Collapsed;
            ComposerBorder.Visibility = Visibility.Visible;
            ShowComposer(true);
            RenderHomeOverlay();
            RememberSession(destination);
            SessionChanged?.Invoke("");
            return;
        }

        SetComposerStatus("대화를 불러오는 중…");
        try
        {
            var gateway = _app.Gateway;
            var session = await gateway.GetAsync($"{GatewayClient.SessionsPath}/{sessionId}");
            if (gen != _loadGeneration) return;
            var history = await ConversationData.HistoryAsync(gateway, sessionId, session, UsesTopics(session));
            if (gen != _loadGeneration) return;

            var jobs = new List<JsonObject>();
            if (session["shared"] is null)
            {
                try { jobs = Rows(await gateway.GetAsync($"{GatewayClient.SessionsPath}/{sessionId}/tool-jobs"), "jobs"); }
                catch (Exception ex) { if (gen == _loadGeneration) NoticeRequested?.Invoke("작업 조회 실패: " + ex.Message); }
            }
            if (gen != _loadGeneration) return;
            _jobs = jobs;
            SwitchDraft(sessionId);
            _currentSession = session;
            bool isShared = session["shared"] is JsonObject;
            SilentBtn.Visibility = isShared ? Visibility.Visible : Visibility.Collapsed;
            if (!isShared) _silentMode = false;
            UpdateSilentStyle();

            var sModel = Str(session, "model");
            if (!string.IsNullOrEmpty(sModel))
            {
                var found = _availableModels.FirstOrDefault(m => Str(m, "id") == sModel);
                if (found is not null) _selectedModel = found;
            }
            var sReason = Str(session, "reasoning_effort");
            if (!string.IsNullOrEmpty(sReason)) _selectedReasoning = sReason;
            UpdateModelButtonLabel();

            _turns.Clear();
            _historyTopics = UsesTopics(session);
            _olderCursor = history.Cursor;
            _turns.AddRange(history.Turns);

            HomeOverlay.Visibility = _turns.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
            RenderHomeOverlay();
            RefreshView();
            if (follow && (!same || AtEnd)) ScrollToBottom();
            SetComposerStatus("");
            RememberSession(destination);
            SessionChanged?.Invoke(sessionId);

            // Resume SSE watchers for any running turns
            foreach (var turn in _turns.Where(IsRunning).ToArray())
                StartTurnWatcher(Str(turn, "turn_id"));
        }
        catch (Exception ex)
        {
            if (gen != _loadGeneration) return;
            SetComposerStatus("대화 불러오기 실패: " + ex.Message);
        }
    }

    private async Task LoadEarlierAsync()
    {
        if (_loadingEarlier || _olderCursor.Length == 0 || CurrentSessionId.Length == 0) return;
        int generation = _loadGeneration;
        _loadingEarlier = true;
        try
        {
            var page = await ConversationData.HistoryAsync(_app.Gateway, CurrentSessionId,
                _currentSession, _historyTopics, _olderCursor);
            if (generation != _loadGeneration) return;
            var seen = _turns.Select(t=>Str(t,"turn_id")).ToHashSet(StringComparer.Ordinal);
            var older = page.Turns.Where(t=>seen.Add(Str(t,"turn_id"))).ToList();
            _olderCursor = page.Cursor;
            if (older.Count == 0) return;
            if (_turns.Count == 0)
            {
                _turns.AddRange(older);
                RefreshView();
                return;
            }
            // Keep existing editors, selections and live WebViews attached.
            var offset = ChatScroll.VerticalOffset;
            var height = TranscriptHost.ActualHeight;
            _turns.InsertRange(0, older);
            if (_historyTopics) RenderIntentTimeline(null,older);
            else RenderOriginalTimeline(older);
            ChatScroll.UpdateLayout();
            ChatScroll.ScrollToVerticalOffset(offset + TranscriptHost.ActualHeight - height);
        }
        catch (Exception ex)
        {
            if (generation == _loadGeneration) NoticeRequested?.Invoke("이전 대화 불러오기 실패 · " + ex.Message);
        }
        finally { if (generation == _loadGeneration) _loadingEarlier = false; }
    }

    public void RefreshView()
    {
        // Removing the WebView from its parent interrupts typing and closes a native picker.
        var editor = _htmlCards.Values.FirstOrDefault(card => card.Editing);
        if (editor != null)
        {
            editor.EditingFinished -= ResumeCardRefresh;
            editor.EditingFinished += ResumeCardRefresh;
            return;
        }
        // A progress event must not remove the WPF mouse capture mid-drag.
        var active = _answers.FirstOrDefault(pair => pair.Value.IsMouseCaptureWithin || pair.Value.IsKeyboardFocusWithin);
        if (active.Value is { IsMouseCaptureWithin: true } dragging)
        {
            dragging.LostMouseCapture -= ResumeRefresh;
            dragging.LostMouseCapture += ResumeRefresh;
            return;
        }
        var selection = active.Value?.Bookmark();
        if (_clarification?.Parent is Panel oldHost) oldHost.Children.Remove(_clarification);
        if (_clarification != null && (_turns.Count == 0 || _clarification.Tag as string != Str(_turns[^1], "turn_id")))
            _clarification = null;
        // Keep the live WebView and its unsaved form state across restyles.
        foreach (var card in _htmlCards.Values)
            if (card.Parent is Panel parent) parent.Children.Remove(card);
        DisposeCards(keepHtml: true);
        bool intentMode = TopicMode;
        // Leave the focused editor and all its ancestors mounted, including during IME composition.
        var editing = intentMode ? TranscriptHost.Children.OfType<TopicRow>().FirstOrDefault(r => r.Composer.IsKeyboardFocusWithin) : null;
        for (int i = TranscriptHost.Children.Count - 1; i >= 0; i--)
            if (TranscriptHost.Children[i] != editing) TranscriptHost.Children.RemoveAt(i);
        ChatScroll.Padding = intentMode ? new Thickness(15, 8, 15, 8) : new Thickness(16, 10, 16, 16);
        ShowComposer(_topicOpen);
        RenderTimeline(intentMode, editing);
        if (selection != null && _answers.TryGetValue(active.Key, out var restored))
        {
            restored.Restore(selection);
            if (!restored.Selection.IsEmpty) restored.Focus();
        }
        RenderQueue();
        foreach (var key in _htmlCards.Where(kv => kv.Value.Parent is null).Select(kv => kv.Key).ToArray())
        {
            _htmlCards[key].Dispose();
            _htmlCards.Remove(key);
        }
        Dispatcher.InvokeAsync(PinHeaders, DispatcherPriority.Loaded);
    }

    private void ResumeCardRefresh(HtmlCardControl card)
    {
        card.EditingFinished -= ResumeCardRefresh;
        Dispatcher.InvokeAsync(() => { if (card.IsLoaded) RefreshView(); }, DispatcherPriority.Background);
    }

    private void ResumeRefresh(object sender, MouseEventArgs e)
    {
        var view = (AnswerView)sender;
        view.LostMouseCapture -= ResumeRefresh;
        Dispatcher.InvokeAsync(() => { if (view.IsLoaded) RefreshView(); });
    }

    private void RenderTimeline(bool intentMode, TopicRow? editing)
    {

        if (_turns.Count == 0)
        {
            HomeOverlay.Visibility = Visibility.Visible;
            RenderHomeOverlay();
            return;
        }
        HomeOverlay.Visibility = Visibility.Collapsed;
        FirstSetupHost.Children.Clear();

        int beforeSetup = TranscriptHost.Children.Count;
        RenderSetup(TranscriptHost);
        _setupRows = TranscriptHost.Children.Count - beforeSetup;
        if (intentMode)
            RenderIntentTimeline(editing);
        else
            RenderOriginalTimeline();
    }

    private void RenderHomeOverlay()
    {
        FavoritesHost.Children.Clear();
        FirstSetupHost.Children.Clear();

        var t = _app.Theme.Current;
        var favs = _app.Prefs.GetFavorites();
        if (favs.Count == 0)
        {
            var addBtn = new Button
            {
                Content = "＋ 자주 쓰는 요청 추가",
                Style = (Style)Application.Current.FindResource("OutlineButtonStyle"),
                HorizontalAlignment = HorizontalAlignment.Center
            };
            addBtn.Click += (_, _) => EditFavoritePrompt(-1);
            FavoritesHost.Children.Add(addBtn);
        }
        else
        {
            for (int i = 0; i < favs.Count; i++)
            {
                int idx = i;
                var prompt = favs[i];
                var btn = new Button
                {
                    Content = prompt.Label, ToolTip = prompt.Prompt,
                    Style = (Style)Application.Current.FindResource("OutlineButtonStyle"),
                    Margin = new Thickness(0, 0, 0, 8),
                    HorizontalContentAlignment = HorizontalAlignment.Left
                };
                btn.Click += async (_, _) => await SendMessageAsync(prompt.Prompt, null);
                var ctx = new ContextMenu();
                var editItem = new MenuItem { Header = "수정" };
                editItem.Click += (_, _) => EditFavoritePrompt(idx);
                var delItem = new MenuItem { Header = "삭제" };
                delItem.Click += (_, _) =>
                {
                    var list = _app.Prefs.GetFavorites();
                    if (idx < list.Count) list.RemoveAt(idx);
                    _app.Prefs.SetFavorites(list);
                    RenderHomeOverlay();
                };
                var addItem = new MenuItem { Header = "새 요청 추가" };
                addItem.Click += (_, _) => EditFavoritePrompt(-1);
                ctx.Items.Add(editItem);
                ctx.Items.Add(delItem);
                if (favs.Count < 3) ctx.Items.Add(addItem);
                btn.ContextMenu = ctx;
                FavoritesHost.Children.Add(btn);
            }
        }

        RenderSetup(FirstSetupHost);
    }

    public void ClearPendingSetup()
    {
        _homeSetup = new();
        if (_currentSession["first_setup"]?["defaults"] is JsonObject)
            _currentSession.Remove("first_setup");
        RefreshView();
    }

    private void RenderSetup(Panel host)
    {
        if (_currentSession["shared"] is JsonObject) return;
        var setup = _currentSession["first_setup"] as JsonObject ?? _homeSetup;
        if (setup["defaults"] is JsonObject defaults)
            host.Children.Add(BuildFirstSetupCard(defaults));
        else if (Str(setup, "reply") is { Length: > 0 } reply &&
                 (CurrentSessionId.Length == 0 || _currentSession["first_setup"] is JsonObject))
            host.Children.Add(new TextBlock { Text = reply, Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMain),
                TextWrapping = TextWrapping.Wrap, Margin = new Thickness(12) });
    }

    private UIElement BuildFirstSetupCard(JsonObject defaults)
    {
        var t = _app.Theme.Current;
        var card = new Border
        {
            CornerRadius = new CornerRadius(16),
            Background = ThemeManager.ToBrush(t.BgSurface),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            Padding = new Thickness(16)
        };
        var stack = new StackPanel();
        stack.Children.Add(new TextBlock { Text = "안녕하세요, 아래 내용을 알려주세요.", FontWeight = FontWeights.Bold, TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMain) });
        stack.Children.Add(new TextBlock { Text = "빈칸은 기본값으로 저장해요. 다음에 하기를 누르면 모두 기본값으로 시작해요.", TextWrapping = TextWrapping.Wrap, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 0, 0, 10) });

        TextBox Field(string label, string key)
        {
            stack.Children.Add(new TextBlock { Text = label, Foreground = ThemeManager.ToBrush(t.TextMuted) });
            var box = new TextBox { Text = Str(defaults, key), MaxLength = 300, Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8) };
            box.TextChanged += (_, _) => defaults[key] = box.Text;
            stack.Children.Add(box);
            return box;
        }
        var aiBox = Field("저의 이름", "name");
        var userBox = Field("사용자의 이름", "address");
        var toneBox = Field("저의 말투 및 성격", "personality");

        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var skipBtn = new Button { Content = "다음에 하기", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var saveBtn = new Button { Content = "제출", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };

        async Task SubmitSetup(bool skip)
        {
            if (_savingSetup) return;
            var gateway = _app.Gateway;
            var sid = CurrentSessionId;
            _savingSetup = true;
            skipBtn.IsEnabled = saveBtn.IsEnabled = false;
            try
            {
                var result = await gateway.SubmitFirstSetupAsync(sid, skip, aiBox.Text, userBox.Text, toneBox.Text);
                if (gateway != _app.Gateway) return;
                if (result.Count == 0) result = Obj("reply", "다른 대화에서 이미 설정을 마쳤어요.");
                _homeSetup = sid.Length == 0 ? result : new JsonObject();
                FirstSetupCompleted?.Invoke();
                if (sid != CurrentSessionId && _currentSession["first_setup"]?["defaults"] is JsonObject)
                    _currentSession.Remove("first_setup");
                if (sid == CurrentSessionId && sid.Length > 0)
                    _currentSession["first_setup"] = result.DeepClone();
                RefreshView();
            }
            catch (Exception ex)
            {
                if (gateway == _app.Gateway) NoticeRequested?.Invoke("저장 실패: " + ex.Message);
            }
            finally
            {
                if (gateway == _app.Gateway) _savingSetup = false;
                skipBtn.IsEnabled = saveBtn.IsEnabled = true;
            }
        }

        skipBtn.Click += (_, _) => _ = SubmitSetup(true);
        saveBtn.Click += (_, _) => _ = SubmitSetup(false);
        row.Children.Add(skipBtn);
        row.Children.Add(saveBtn);
        stack.Children.Add(row);
        card.Child = stack;
        return card;
    }

    private void EditFavoritePrompt(int index)
    {
        var list = _app.Prefs.GetFavorites();
        var current = list.ElementAtOrDefault(index);
        var panel = new StackPanel();
        var dialog = MaruiDialog.Create(Window.GetWindow(this), current is null ? "자주 쓰는 요청 추가" : "자주 쓰는 요청 편집", panel, out var actions);
        var label = new TextBox { Text = current?.Label ?? "", MaxLength = 60, Margin = new Thickness(0, 5, 0, 12) };
        var request = new TextBox { Text = current?.Prompt ?? "", MaxLength = 1000, AcceptsReturn = true, MinLines = 2,
            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 5, 0, 8) };
        panel.Children.Add(new TextBlock { Text = "버튼 이름 (선택)" });
        panel.Children.Add(label);
        panel.Children.Add(new TextBlock { Text = "요청 내용" });
        panel.Children.Add(request);
        actions.Children.Add(MaruiDialog.Button("취소", dialog.Close));
        actions.Children.Add(MaruiDialog.Button("저장", () =>
        {
            if (string.IsNullOrWhiteSpace(request.Text)) { request.Focus(); return; }
            var entry = new LocalPreferences.Favorite(label.Text.Trim(), request.Text.Trim());
            if (current is null) list.Add(entry);
            else list[index] = entry;
            _app.Prefs.SetFavorites(list);
            dialog.Close();
            RenderHomeOverlay();
        }));
        dialog.ShowDialog();
    }

    private void RenderOriginalTimeline(List<JsonObject>? older = null)
    {
        double maxBubbleW = ContentLimit;

        int index = _setupRows;
        foreach (var turn in older ?? _turns)
        {
            var container = new StackPanel { Orientation = Orientation.Vertical, Margin = new Thickness(0, 0, 0, 14) };
            if (turn["input"] is JsonObject) container.Children.Add(BuildUserBubble(turn));
            if (!Bool(turn, "human_only"))
                container.Children.Add(IntentTimelineGrouper.IsFailed(turn)
                    ? BuildFailureBar(turn) : BuildAssistantArea(turn, maxBubbleW, isFollowUp: false));
            if (older == null) TranscriptHost.Children.Add(container);
            else TranscriptHost.Children.Insert(index++,container);
        }
    }

    private TextBlock ChipTitle(string text, Brush ink) => new()
    {
        Text = text.Replace('\n', ' ').Replace('\r', ' '),
        TextWrapping = TextWrapping.NoWrap, TextTrimming = TextTrimming.CharacterEllipsis,
        FontWeight = FontWeights.Bold, Foreground = ink, FontSize = _app.Prefs.FontSize * 1.04,
        VerticalAlignment = VerticalAlignment.Center
    };

    private Panel ChipHeading(IntentTopicGroup group, UIElement summary, WrapPanel tags, Brush ink, Button? arrow = null)
    {
        var stamp = new TextBlock
        {
            Text = FormatShortTime(Str(group.RootTurn, "created_at")),
            Foreground = ink, VerticalAlignment = VerticalAlignment.Center,
            FontSize = _app.Prefs.FontSize * .82, Margin = new Thickness(8, 0, 0, 0)
        };
        var row = new ChipHeaderPanel(summary, tags, stamp, arrow);
        row.Children.Add(summary);
        row.Children.Add(tags);
        row.Children.Add(stamp);
        if (arrow != null) row.Children.Add(arrow);
        return row;
    }

    private sealed class ChipHeaderPanel(UIElement summary, WrapPanel tags, TextBlock stamp, Button? arrow) : Panel
    {
        private const double Gap = 8;
        private bool _inline;
        private double _rowHeight;

        protected override Size MeasureOverride(Size available)
        {
            // Measure untrimmed content first, including every tag and its margins.
            var natural = new Size(double.PositiveInfinity, double.PositiveInfinity);
            foreach (UIElement child in Children) child.Measure(natural);
            double controls = stamp.DesiredSize.Width + (arrow?.DesiredSize.Width ?? 0);
            double needed = controls + summary.DesiredSize.Width;
            bool hasTags = tags.Visibility == Visibility.Visible;
            if (hasTags) needed += Gap + tags.DesiredSize.Width;
            _inline = hasTags && needed <= available.Width;
            if (!_inline)
            {
                summary.Measure(new Size(Math.Max(0, available.Width - controls), natural.Height));
                tags.Measure(new Size(available.Width, natural.Height));
            }
            _rowHeight = Math.Max(32, Math.Max(summary.DesiredSize.Height, stamp.DesiredSize.Height));
            if (_inline) _rowHeight = Math.Max(_rowHeight, tags.DesiredSize.Height);
            return new Size(Math.Min(needed, available.Width), _rowHeight + (_inline ? 0 : tags.DesiredSize.Height));
        }

        protected override Size ArrangeOverride(Size size)
        {
            double right = size.Width - (arrow?.DesiredSize.Width ?? 0);
            arrow?.Arrange(new Rect(right, 0, arrow.DesiredSize.Width, _rowHeight));
            right -= stamp.DesiredSize.Width;
            stamp.Arrange(new Rect(right, 0, stamp.DesiredSize.Width, _rowHeight));
            if (_inline)
            {
                right -= tags.DesiredSize.Width;
                tags.Arrange(new Rect(right, (_rowHeight - tags.DesiredSize.Height) / 2,
                    tags.DesiredSize.Width, tags.DesiredSize.Height));
                right -= Gap;
            }
            else tags.Arrange(new Rect(0, _rowHeight, size.Width, tags.DesiredSize.Height));
            summary.Arrange(new Rect(0, 0, Math.Max(0, right), _rowHeight));
            return size;
        }
    }

    private static readonly (Brush Fill, Brush Ink)[] TagColors =
    [
        (ThemeManager.ToBrush(RgbColor.Parse("#D6EFE6")), ThemeManager.ToBrush(RgbColor.Parse("#205F50"))),
        (ThemeManager.ToBrush(RgbColor.Parse("#E9E3FA")), ThemeManager.ToBrush(RgbColor.Parse("#58428C")))
    ];

    private void SetChipTags(WrapPanel panel, IEnumerable<string> keywords)
    {
        panel.Children.Clear();
        foreach (var kw in keywords)
        {
            var (fill, ink) = TagColors[panel.Children.Count % TagColors.Length];
            panel.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(20), Background = fill,
                VerticalAlignment = VerticalAlignment.Center,
                Padding = new Thickness(9, 3, 9, 3), Margin = new Thickness(0, 2, 5, 2),
                Child = new TextBlock
                {
                    Text = "#" + kw.TrimStart('#'), TextWrapping = TextWrapping.Wrap,
                    FontSize = _app.Prefs.FontSize * .82, Foreground = ink,
                    FontWeight = FontWeights.SemiBold
                }
            });
        }
        panel.Visibility = panel.Children.Count == 0 ? Visibility.Collapsed : Visibility.Visible;
    }

    private void RenderIntentTimeline(TopicRow? editing, List<JsonObject>? older = null)
    {
        var t = _app.Theme.Current;
        var dismissed = _app.Prefs.GetDismissedTurns();
        int insertAt = _setupRows;
        var groups = IntentTimelineGrouper.GroupTurns(older ?? _turns, dismissed);
        double maxW = ContentLimit;
        var chipColor = RgbColor.Parse(_app.Prefs.ChipColor);
        var ink = ThemeCatalog.CalculateLuminance(chipColor) > .18 ? Brushes.Black : Brushes.White;

        foreach (var group in groups)
        {
            var tid = group.TurnId;
            bool collapsed = _collapsedTopics.Contains(tid);
            bool showOriginal = _expandedOriginals.Contains(tid);

            var topicGrid = editing?.Id == tid ? editing : new TopicRow(tid, BuildFollowUpComposer(tid)) { Margin = new Thickness(0, 0, 0, 12) };
            var bodyStack = topicGrid.Body;
            var answer = topicGrid.Answer;
            if (topicGrid == editing)
            {
                topicGrid.ColumnDefinitions.Clear();
                topicGrid.Children.RemoveRange(0, topicGrid.Children.Count - 1);
                bodyStack.Children.RemoveAt(0);
                answer.Children.RemoveRange(0, answer.Children.Count - 1);
            }
            topicGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(PaneLayout.TopicLeftInset) });
            topicGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            topicGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(PaneLayout.TopicRightInset) });
            var rail = new Border
            {
                Width = 1.5, Background = Brushes.Black,
                HorizontalAlignment = HorizontalAlignment.Left,
                Margin = new Thickness(15, 36, 0, 4)
            };
            topicGrid.Children.Insert(0, rail);
            var mark = new Border
            {
                CornerRadius = new CornerRadius(13), Width = 25, Height = 25,
                BorderThickness = new Thickness(1), BorderBrush = ThemeManager.ToBrush(t.Primary),
                HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(4, 8, 0, 0), IsHitTestVisible = false
            };
            topicGrid.Children.Insert(1, mark);
            var chipStack = new StackPanel();
            var chipCard = new Border
            {
                CornerRadius = new CornerRadius(17),
                Background = ThemeManager.ToBrush(chipColor),
                BorderBrush = Brushes.Black, BorderThickness = new Thickness(1),
                Padding = new Thickness(12, 4, 12, 4), Margin = new Thickness(0, 0, 0, 6),
                Child = chipStack
            };
            var chipStyle = (Style)FindResource("ChipButton");
            var arrow = new Button { Style = chipStyle, Width = 30, Foreground = ink };
            var summary = new Button { Style = chipStyle, Content = ChipTitle(group.Title, ink) };
            var words = new WrapPanel();
            SetChipTags(words, group.Keywords);
            chipStack.Children.Add(ChipHeading(group, summary, words, ink, arrow));
            var input = Child(group.RootTurn, "input");
            var rawPrompt = Str(input, "content");
            var originalBody = new StackPanel();
            double originalSize = _app.Prefs.FontSize * .94 * .8;
            double originalLine = originalSize * _app.Theme.CurrentFont.LineSpacing * _app.Prefs.RequestSpacing / 100;
            if (rawPrompt.Length > 0)
                originalBody.Children.Add(new TextBlock
                {
                    LineHeight = originalLine, LineStackingStrategy = LineStackingStrategy.BlockLineHeight,
                    Text = rawPrompt, TextWrapping = TextWrapping.Wrap, Foreground = ink, FontSize = originalSize
                });
            AddRequestFiles(originalBody, input, originalSize * 1.1, ink, inChip: true);
            var followUpFiles = new List<StackPanel>();
            var original = new Border
            {
                BorderThickness = new Thickness(0, 1, 0, 0), BorderBrush = ThemeManager.ToBrush(t.Border),
                Margin = new Thickness(0, 3, 0, 0), Padding = new Thickness(0, 4, 0, 0),
                Child = new ScrollViewer
                {
                    Content = originalBody, MaxHeight = originalLine * 5, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
                    HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled
                }
            };
            chipStack.Children.Add(original);
            var actionBtns = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
            var copyBtn = MakeChipAction(ink, "원문 복사", () =>
            {
                try { Clipboard.SetText(rawPrompt); NoticeRequested?.Invoke("원문을 복사했습니다."); } catch { }
            });
            var resendBtn = MakeChipAction(ink, "다시 보내기", () =>
            {
                if (PromptBox.Text.Length > 0 && PromptBox.Text != rawPrompt &&
                    MaruiDialog.Show("작성 중인 내용을 이 질문으로 바꿀까요?", "다시 보내기",
                        MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes) return;
                ShowComposer(true);
                PromptBox.Text = rawPrompt;
                PromptBox.Focus();
                PromptBox.CaretIndex = rawPrompt.Length;
            });
            var editBtn = MakeChipAction(ink, "편집", () => OpenEditChipDialog(group));
            actionBtns.Children.Add(copyBtn);
            actionBtns.Children.Add(resendBtn);
            actionBtns.Children.Add(editBtn);
            chipStack.Children.Add(actionBtns);
            Panel.SetZIndex(chipCard, 1);
            chipCard.RenderTransform = new TranslateTransform();
            mark.RenderTransform = new TranslateTransform();
            _headers.Add((topicGrid, chipCard, mark));
            bodyStack.Children.Insert(0,chipCard);
            if (topicGrid != editing)
            {
                bodyStack.Children.Add(answer);
                answer.Children.Add(topicGrid.Composer);
                Grid.SetColumn(bodyStack, 1);
                topicGrid.Children.Add(bodyStack);
            }
            void BeforeComposer(UIElement item) => answer.Children.Insert(answer.Children.Count - 1, item);

            void PaintChip()
            {
                mark.Background = ThemeManager.ToBrush(collapsed ? t.BgSurface : t.Primary);
                mark.Child = AppIcon.Get(collapsed ? "intent_plus" : "intent_minus", 17);
                System.Windows.Documents.TextElement.SetForeground(mark,
                    ThemeManager.ToBrush(collapsed ? t.ApprovalAction : t.PrimaryContrast));
                arrow.Content = AppIcon.Get(showOriginal ? "intent_collapse" : "intent_expand", 18);
                string disclosure = showOriginal ? "원문 접기" : "원문 펼치기";
                arrow.ToolTip = disclosure;
                System.Windows.Automation.AutomationProperties.SetName(arrow, disclosure);
                string replyAction = collapsed ? "AI 답변 펼치기" : "AI 답변 접기";
                summary.ToolTip = replyAction;
                System.Windows.Automation.AutomationProperties.SetName(summary, $"{replyAction} · {group.Title}");
                foreach (var links in followUpFiles)
                    links.Visibility = showOriginal ? Visibility.Visible : Visibility.Collapsed;
                original.Visibility = showOriginal && originalBody.Children.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
                actionBtns.Visibility = showOriginal ? Visibility.Visible : Visibility.Collapsed;
                answer.Visibility = collapsed ? Visibility.Collapsed : Visibility.Visible;
            }
            void ToggleOriginal()
            {
                showOriginal = !showOriginal;
                if (showOriginal) _expandedOriginals.Add(tid); else _expandedOriginals.Remove(tid);
                PaintChip();
            }
            void ToggleAnswer()
            {
                collapsed = !collapsed;
                if (collapsed) _collapsedTopics.Add(tid); else _collapsedTopics.Remove(tid);
                PaintChip();
            }
            arrow.Click += (_, _) => ToggleOriginal();
            summary.Click += (_, _) => ToggleAnswer();

            // Root turn failure or answer
            if (IntentTimelineGrouper.IsFailed(group.RootTurn))
                BeforeComposer(BuildFailureBar(group.RootTurn));
            else
                BeforeComposer(BuildAssistantArea(group.RootTurn, maxW, isFollowUp: false));

            // Follow-up turns under this topic
            foreach (var fu in group.FollowUps)
            {
                if (fu["input"] is JsonObject)
                    BeforeComposer(BuildFollowUpRequest(fu, followUpFiles));
                if (IntentTimelineGrouper.IsFailed(fu))
                    BeforeComposer(BuildFailureBar(fu));
                else
                    BeforeComposer(BuildAssistantArea(fu, maxW, isFollowUp: true));
            }

            PaintChip();
            if (older != null) TranscriptHost.Children.Insert(insertAt++,topicGrid);
            else if (topicGrid == editing) editing = null;
            else if (editing != null) TranscriptHost.Children.Insert(TranscriptHost.Children.IndexOf(editing), topicGrid);
            else TranscriptHost.Children.Add(topicGrid);
        }
        if (editing != null) TranscriptHost.Children.Remove(editing);
    }

    private double RequestLineHeight(double size) => _app.Prefs.RequestSpacing == 100 ? double.NaN :
        size * _app.Theme.CurrentFont.LineSpacing * _app.Prefs.RequestSpacing / 100;

    private UIElement BuildFollowUpRequest(JsonObject turn, List<StackPanel> followUpFiles)
    {
        var t = _app.Theme.Current;
        var input = Child(turn, "input");
        string text = Str(input, "content");
        var body = new StackPanel();
        var meta = new DockPanel { Height = 30 };
        meta.Children.Add(new Border
        {
            CornerRadius = new CornerRadius(5), VerticalAlignment = VerticalAlignment.Center,
            Background = ThemeManager.ToBrush(t.PrimarySoft), Padding = new Thickness(6, 2, 6, 2),
            Child = new TextBlock { Text = "나", FontSize = 13, FontWeight = FontWeights.Bold,
                Foreground = ThemeManager.ToBrush(t.ApprovalEmphasis) }
        });
        var copy = new Button
        {
            Content = AppIcon.Get("copy", 16), Width = 30, Height = 30, Padding = new Thickness(7),
            Style = (Style)FindResource("PlainIconButtonStyle"), Foreground = ThemeManager.ToBrush(t.ApprovalAction),
            ToolTip = "복사", IsEnabled = text.Length > 0
        };
        System.Windows.Automation.AutomationProperties.SetName(copy, "복사");
        copy.Click += (_, _) =>
        {
            try { Clipboard.SetText(text); NoticeRequested?.Invoke("원문을 복사했습니다."); }
            catch { NoticeRequested?.Invoke("복사할 수 없습니다."); }
        };
        DockPanel.SetDock(copy, Dock.Right);
        meta.Children.Add(copy);
        var stamp = MessageDate(Str(turn, "created_at"));
        meta.Children.Add(new TextBlock { Text = stamp, FontSize = 13, TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(t.TextMuted), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8,0,0,0) });
        body.Children.Add(meta);
        if (text.Length > 0)
        {
            var request = new TextBox
            {
                Text = text, IsReadOnly = true, IsReadOnlyCaretVisible = false, TextWrapping = TextWrapping.Wrap,
                BorderThickness = new Thickness(0), Background = Brushes.Transparent, Padding = new Thickness(0),
                FontWeight = FontWeights.Bold, FontSize = _app.Prefs.CardFontSize, FontFamily = _app.Theme.CurrentFont,
                Foreground = ThemeManager.ToBrush(t.TextMain), HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
                VerticalScrollBarVisibility = ScrollBarVisibility.Disabled
            };
            TextBlock.SetLineHeight(request, RequestLineHeight(request.FontSize));
            body.Children.Add(request);
        }
        var links = AddRequestFiles(body, input, _app.Prefs.CardFontSize * 2, ThemeManager.ToBrush(t.TextMain));
        if (links != null) followUpFiles.Add(links);
        return new Border
        {
            BorderBrush = ThemeManager.ToBrush(t.Primary), BorderThickness = new Thickness(3, 0, 0, 0),
            Padding = new Thickness(8, 0, 0, 4), Margin = new Thickness(0, 8, 0, 8), Child = body
        };
    }

    private UIElement BuildFollowUpComposer(string parentTurnId)
    {
        var t = _app.Theme.Current;
        var border = new Border
        {
            CornerRadius = new CornerRadius(24), Style = (Style)FindResource("ComposerOutline"),
            Background = ThemeManager.ToBrush(t.BgSurface),
            Padding = new Thickness(12, 3, 3, 3), Margin = new Thickness(0, 8, 0, 2)
        };
        var dock = new DockPanel();
        var sendBtn = new Button
        {
            Content = new Border { Width = 40, Height = 40, CornerRadius = new CornerRadius(20),
                Background = ThemeManager.ToBrush(t.PrimarySoft), Child = AppIcon.Get("send", 20) },
            Foreground = ThemeManager.ToBrush(t.ApprovalAction), ToolTip = "후속 질문 보내기",
            Style = (Style)FindResource("PlainIconButtonStyle"), Padding = new Thickness(0), Width = 40, Height = 40
        };
        System.Windows.Automation.AutomationProperties.SetName(sendBtn, "후속 질문 보내기");
        DockPanel.SetDock(sendBtn, Dock.Right);
        var box = new TextBox
        {
            Text = _followUpDrafts.TryGetValue(parentTurnId, out var draft) ? draft : "",
            BorderThickness = new Thickness(0), Background = Brushes.Transparent,
            Foreground = ThemeManager.ToBrush(t.TextMain), FontFamily = _app.Theme.CurrentFont,
            FontSize = _app.Prefs.CardFontSize, TextWrapping = TextWrapping.Wrap, AcceptsReturn = true,
            VerticalContentAlignment = VerticalAlignment.Center, MinHeight = 40, MaxHeight = 110,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        };
        var input = new Grid();
        var hint = new TextBlock { Text = "이어서 질문하세요...", IsHitTestVisible = false,
            VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = box.FontSize, Visibility = box.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed };
        input.Children.Add(hint);
        input.Children.Add(box);
        box.TextChanged += (_, _) => hint.Visibility = box.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        box.TextChanged += (_, _) =>
        {
            if (string.IsNullOrEmpty(box.Text)) _followUpDrafts.Remove(parentTurnId);
            else _followUpDrafts[parentTurnId] = box.Text;
        };
        TrackComposition(box);
        var files = new StackPanel();
        var content = new ReplyEditor();
        content.Children.Add(files);
        content.Children.Add(border);
        content.Restore = () =>
        {
            if (box.Text.Length == 0) box.Text = _followUpDrafts.GetValueOrDefault(parentTurnId, "");
            DrawFiles();
        };
        void DrawFiles()
        {
            files.Children.Clear();
            if (!_replyFiles.TryGetValue(parentTurnId, out var pending)) return;
            foreach (var file in pending)
            {
                var row = new DockPanel { Margin = new Thickness(4,2,4,0) };
                var remove = new Button { Content = AppIcon.Get("close",14), ToolTip = "첨부 해제",
                    Style = (Style)FindResource("PlainIconButtonStyle"), Width = 30, Height = 30 };
                System.Windows.Automation.AutomationProperties.SetName(remove, file.Name + " 첨부 해제");
                remove.Click += (_, _) => { pending.Remove(file); DrawFiles(); };
                DockPanel.SetDock(remove, Dock.Right);
                row.Children.Add(remove);
                row.Children.Add(new TextBlock { Text = file.Name, TextTrimming = TextTrimming.CharacterEllipsis,
                    ToolTip = file.Name + " · " + FormatBytes(file.EffectiveBytes), VerticalAlignment = VerticalAlignment.Center,
                    Foreground = ThemeManager.ToBrush(t.TextMain) });
                files.Children.Add(row);
            }
        }
        var attach = new Button { Content = AppIcon.Get("add"), Width = 34, Height = 34, ToolTip = "첨부 추가",
            Style = (Style)FindResource("PlainIconButtonStyle") };
        System.Windows.Automation.AutomationProperties.SetName(attach, "후속 질문 첨부 추가");
        var menu = new ContextMenu { PlacementTarget = attach, Placement = System.Windows.Controls.Primitives.PlacementMode.Top };
        void Choice(string label, string icon, bool photo)
        {
            var option = new MenuItem { Header = label, Icon = AppIcon.Get(icon) };
            option.Click += (_, _) =>
            {
                var paths = MediaHelper.PickFiles(photosOnly: photo);
                if (!content.IsLoaded || !_turns.Any(turn => Str(turn,"turn_id") == parentTurnId)) return;
                AddLocalFiles(paths, photo, parentTurnId);
                DrawFiles();
            };
            menu.Items.Add(option);
        }
        Choice("사진·동영상", "photo", true);
        Choice("모든 파일", "document", false);
        attach.Click += (_, _) => menu.IsOpen = true;
        DockPanel.SetDock(attach,Dock.Left);
        dock.Children.Add(attach);
        dock.Children.Add(sendBtn);
        dock.Children.Add(input);
        border.Child = dock;
        DrawFiles();

        async Task Submit()
        {
            var txt = box.Text.Trim();
            var outgoing = _replyFiles.GetValueOrDefault(parentTurnId) ?? new List<LocalAttachment>();
            if (txt.Length == 0 && outgoing.Count == 0) return;
            _replyFiles.Remove(parentTurnId);
            box.Clear();
            DrawFiles();
            await SendDraftAsync(txt, parentTurnId, null, outgoing);
        }
        box.PreviewKeyDown += async (sender, e) =>
        {
            if (!ShouldSubmit((TextBox)sender!, e.Key, Keyboard.Modifiers, e.IsRepeat)) return;
            e.Handled = true;
            await Submit();
        };
        sendBtn.Click += async (_, _) => await Submit();
        return content;
    }

    private UIElement BuildFailureBar(JsonObject turn)
    {
        var t = _app.Theme.Current;
        var tid = Str(turn, "turn_id");
        var dock = new DockPanel { Margin = new Thickness(0, 4, 0, 6) };
        var btns = new StackPanel { Orientation = Orientation.Horizontal };
        DockPanel.SetDock(btns, Dock.Right);

        var retry = new Button { Content = "재시도", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        retry.Click += async (_, _) =>
        {
            if (MaruiDialog.Show("이미 실행된 작업이 있는지 확인하세요. 원래 요청을 다시 보낼까요?", "재시도", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
            {
                try
                {
                    await _app.Gateway.PostAsync($"{GatewayClient.SessionsPath}/{CurrentSessionId}/turns/{tid}/retry", null, TopicMode ? "retry-" + tid : Uid());
                    await OpenSessionAsync(CurrentSessionId);
                }
                catch (Exception ex) { NoticeRequested?.Invoke("재시도 실패: " + ex.Message); }
            }
        };
        var del = new Button
        {
            Content = "삭제",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Foreground = ThemeManager.ToBrush(t.Danger)
        };
        del.Click += (_, _) => DismissFailedTurn(tid);
        btns.Children.Add(retry);
        var parent = Str(turn, "intent_parent");
        if (TopicMode && parent.Length > 0)
            btns.Children.Add(MaruiDialog.Button("수정", () =>
            {
                if (_followUpDrafts.ContainsKey(parent) && MaruiDialog.Show("작성 중인 초안을 바꿀까요?", "바꾸기", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                _followUpDrafts[parent] = Str(Child(turn, "input"), "content");
                _collapsedTopics.Remove(parent);
                RefreshView();
            }));
        if (TopicMode) btns.Children.Add(del);
        dock.Children.Add(btns);
        dock.Children.Add(new TextBlock
        {
            Text = IntentTimelineGrouper.FailureReason(turn),
            Foreground = ThemeManager.ToBrush(Str(turn, "status") == "failed" ? t.Danger : t.TextMuted),
            FontWeight = FontWeights.SemiBold,
            VerticalAlignment = VerticalAlignment.Center
        });
        var failed = new StackPanel();
        failed.Children.Add(AssistantHeader());
        failed.Children.Add(dock);
        return failed;
    }

    private void DismissFailedTurn(string turnId)
    {
        _lastDismissedTurnId = turnId;
        _app.Prefs.SetDismissedTurn(turnId, true);
        RefreshView();

        UndoBanner.Visibility = Visibility.Visible;
        _undoTimer?.Stop();
        _undoTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(5) };
        _undoTimer.Tick += (_, _) =>
        {
            _undoTimer.Stop();
            UndoBanner.Visibility = Visibility.Collapsed;
            _lastDismissedTurnId = null;
        };
        _undoTimer.Start();
    }

    private void UndoBtn_Click(object sender, RoutedEventArgs e)
    {
        _undoTimer?.Stop();
        UndoBanner.Visibility = Visibility.Collapsed;
        if (!string.IsNullOrEmpty(_lastDismissedTurnId))
        {
            _app.Prefs.SetDismissedTurn(_lastDismissedTurnId, false);
            _lastDismissedTurnId = null;
            RefreshView();
        }
    }

    private void OpenEditChipDialog(IntentTopicGroup group)
    {
        var t = _app.Theme.Current;
        var root = new StackPanel();
        var win = MaruiDialog.Create(Window.GetWindow(this), "요청 칩 편집", root, out var actions, 440);
        var color = RgbColor.Parse(_app.Prefs.ChipColor);
        var ink = ThemeCatalog.CalculateLuminance(color) > .18 ? Brushes.Black : Brushes.White;
        var previewText = ChipTitle("", ink);
        var previewTags = new WrapPanel();
        var previewCard = new Border
        {
            CornerRadius = new CornerRadius(12), Background = ThemeManager.ToBrush(color),
            Padding = new Thickness(12, 4, 12, 4), Margin = new Thickness(0, 0, 0, 12),
            BorderBrush = Brushes.Black, BorderThickness = new Thickness(1),
            Child = ChipHeading(group, previewText, previewTags, ink)
        };
        var titleBox = new TextBox { Text = group.Title, Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8) };
        var keywordBoxes = Enumerable.Range(0, 2).Select(i => new TextBox
        {
            Text = group.Keywords.ElementAtOrDefault(i) ?? "",
            Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8)
        }).ToArray();
        string[] Keywords() => keywordBoxes.Select(b => b.Text.Trim()).Where(k => k.Length > 0).ToArray();
        var countLabel = new TextBlock { FontSize = 11.5, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 0, 0, 12) };

        void UpdatePreview()
        {
            var kws = Keywords();
            previewText.Text = titleBox.Text.Trim();
            SetChipTags(previewTags, kws);
            countLabel.Text = $"제목 {titleBox.Text.Trim().EnumerateRunes().Count()}/40 · 키워드 {kws.Length}/2";
        }
        titleBox.TextChanged += (_, _) => UpdatePreview();
        foreach (var box in keywordBoxes) box.TextChanged += (_, _) => UpdatePreview();
        UpdatePreview();

        var restoreBtn = new Button { Content = "원문 복원", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var cancelBtn = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var saveBtn = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };

        restoreBtn.Click += (_, _) =>
        {
            titleBox.Text = group.Title;
            for (int i = 0; i < keywordBoxes.Length; i++) keywordBoxes[i].Text = group.Keywords.ElementAtOrDefault(i) ?? "";
        };
        cancelBtn.Click += (_, _) => win.Close();
        saveBtn.Click += async (_, _) =>
        {
            var kws = Keywords();
            if (titleBox.Text.Trim().EnumerateRunes().Count() is 0 or >40 || kws.Any(k=>k.EnumerateRunes().Count()>16))
            {
                countLabel.Text="제목은 1~40자, 키워드는 각각 16자까지 입력하세요.";
                countLabel.TextWrapping=TextWrapping.Wrap;
                return;
            }
            saveBtn.IsEnabled = false;
            try
            {
                await _app.Gateway.EditIntentChipAsync(CurrentSessionId, group.TurnId, titleBox.Text, kws);
                win.Close();
                await OpenSessionAsync(CurrentSessionId);
            }
            catch (Exception ex)
            {
                saveBtn.IsEnabled = true;
                countLabel.Text = "칩 편집 저장 실패: " + ex.Message;
                countLabel.TextWrapping = TextWrapping.Wrap;
            }
        };

        actions.Children.Add(restoreBtn);
        actions.Children.Add(cancelBtn);
        actions.Children.Add(saveBtn);

        root.Children.Add(previewCard);
        root.Children.Add(new TextBlock { Text = "제목", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        root.Children.Add(titleBox);
        root.Children.Add(new TextBlock { Text = "키워드 (선택 · 최대 2개, 각 16자)", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        foreach (var box in keywordBoxes) root.Children.Add(box);
        root.Children.Add(countLabel);
        win.Loaded += (_, _) => { titleBox.Focus(); titleBox.SelectAll(); };
        win.ShowDialog();
    }

    private StackPanel? AddRequestFiles(Panel host, JsonObject input, double size, Brush ink, bool inChip = false)
    {
        var files = Rows(input, "attachments");
        if (files.Count == 0) files = Rows(input, "images");
        if (files.Count == 0) return null;
        var list = new StackPanel();
        foreach (var file in files)
        {
            var name = Str(file, "name", "첨부 파일");
            var label = new TextBlock
            {
                Text = name, TextDecorations = TextDecorations.Underline, TextWrapping = TextWrapping.Wrap,
                FontWeight = inChip ? FontWeights.Bold : FontWeights.Normal,
                FontSize = size, Foreground = ink, Margin = new Thickness(0, 4, 0, 0)
            };
            var url = Str(file, "url");
            if (string.IsNullOrWhiteSpace(url)) list.Children.Add(label);
            else
            {
                var link = new Button
                {
                    Style = (Style)FindResource("PlainIconButtonStyle"), Content = label, Padding = new Thickness(0),
                    Width = double.NaN, Height = double.NaN, HorizontalAlignment = HorizontalAlignment.Left,
                    HorizontalContentAlignment = HorizontalAlignment.Left, Cursor = Cursors.Hand
                };
                System.Windows.Automation.AutomationProperties.SetName(link, name);
                if (inChip) link.Click += (_, _) => OpenRequestFile(file, name, url);
                else link.Click += async (_, _) => await SaveAttachmentAsync(name, url);
                list.Children.Add(link);
            }
        }
        host.Children.Add(list);
        return list;
    }

    private UIElement BuildUserBubble(JsonObject turn)
    {
        var t = _app.Theme.Current;
        var input = Child(turn, "input");
        var text = Str(input, "content");
        bool isPeer = Bool(input, "is_peer") || Bool(turn, "from_peer") || !Bool(turn, "is_self", true);

        var wrap = new StackPanel
        {
            Orientation = Orientation.Vertical,
            HorizontalAlignment = isPeer ? HorizontalAlignment.Left : HorizontalAlignment.Right,
            Margin = new Thickness(0, 0, 0, 6)
        };

        var bubble = new Border
        {
            CornerRadius = isPeer ? new CornerRadius(16, 16, 16, 4) : new CornerRadius(16, 16, 4, 16),
            Background = ThemeManager.ToBrush(t.BgSubtle),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            Padding = new Thickness(13, 9, 13, 9),
            Child = new TextBlock
            {
                Text = text,
                TextWrapping = TextWrapping.Wrap,
                Foreground = ThemeManager.ToBrush(t.TextMain),
                FontFamily = _app.Theme.CurrentFont,
                FontSize = _app.Prefs.FontSize
            }
        };
        var body = (TextBlock)bubble.Child;
        body.LineHeight = RequestLineHeight(body.FontSize);
        var content = new StackPanel();
        bubble.Child = content;
        var meta = new DockPanel { Margin = new Thickness(0, 0, 0, 4) };
        var copy = new Button { Content = AppIcon.Get("copy", 16), ToolTip = "원문 복사",
            Style = (Style)FindResource("PlainIconButtonStyle"), Width = 26, Height = 24 };
        copy.Click += (_, _) =>
        {
            try { Clipboard.SetText(text); NoticeRequested?.Invoke("원문을 복사했습니다."); }
            catch { NoticeRequested?.Invoke("복사할 수 없습니다."); }
        };
        DockPanel.SetDock(copy, Dock.Right);
        meta.Children.Add(copy);
        var sentAt = new TextBlock { Text = MessageDate(Str(turn, "created_at")), FontSize = 13,
            Margin = new Thickness(8,0,4,0), VerticalAlignment = VerticalAlignment.Center,
            Foreground = ThemeManager.ToBrush(t.TextMuted), TextWrapping = TextWrapping.Wrap };
        DockPanel.SetDock(sentAt,Dock.Right);
        meta.Children.Add(sentAt);
        meta.Children.Add(new TextBlock { Text = isPeer ? Str(turn, "sender_name", "상대방") : "나", FontSize = 13,
            VerticalAlignment = VerticalAlignment.Center, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        content.Children.Add(meta);
        content.Children.Add(body);
        bubble.Child = content;
        wrap.Children.Add(bubble);

        AddRequestFiles(content, input, body.FontSize * 2, body.Foreground);
        return wrap;
    }

    private StackPanel AssistantHeader()
    {
        var brand = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0,6,0,8) };
        brand.Children.Add(new System.Windows.Shapes.Rectangle
        {
            Width = 28, Height = 20, Margin = new Thickness(0,0,8,0),
            Fill = ThemeManager.ToBrush(_app.Theme.Current.TextMain),
            OpacityMask = (Brush)FindResource("CatMask")
        });
        brand.Children.Add(new TextBlock { Text = "마루이", VerticalAlignment = VerticalAlignment.Center,
            FontSize = _app.Prefs.FontSize * .94, Foreground = ThemeManager.ToBrush(_app.Theme.Current.TextMain) });
        return brand;
    }

    private TurnProgress ProgressFor(JsonObject turn)
    {
        var id = Str(turn,"turn_id");
        if (!_progress.TryGetValue(id, out var state))
        {
            _progress[id] = state = new TurnProgress(turn);
            var report = Rows(turn,"reports").FirstOrDefault(r => Bool(r,"active"));
            if (report != null) state.Report(report);
        }
        return state;
    }

    private UIElement BuildAssistantArea(JsonObject turn, double maxWidth, bool isFollowUp)
    {
        var t = _app.Theme.Current;
        var tid = Str(turn, "turn_id");
        var stack = new StackPanel
        {
            Orientation = Orientation.Vertical,
            Margin = new Thickness(0, 2, 0, 4)
        };

        stack.Children.Add(AssistantHeader());
        // Only embedded cards use the configurable width percentage.
        var cards = new StackPanel();
        _sizedItems.Add(cards);
        cards.HorizontalAlignment = HorizontalAlignment.Left;
        cards.Width = cards.MaxWidth = maxWidth;
        var source = turn["schedule_result"] is not null ? "예약 실행" :
            turn["job"] is not null ? "도구 실행" : Str(turn, "context_event");
        if (source.Length > 0)
            stack.Children.Add(new TextBlock { Text = source, FontWeight = FontWeights.Bold,
                Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 8, 0, 8) });
        bool running = IsRunning(turn);
        var output = ConversationData.Message(turn);
        var clar = output["clarification"] as JsonObject ?? Child(turn, "clarification");
        bool asking = clar.Count > 0 && Str(turn, "status") == "completed"
            && Str(clar, "status", "pending") == "pending" && _turns.LastOrDefault() == turn;
        var assistantText = asking ? "" : ConversationData.Answer(turn);
        if (running && _streamPartials.TryGetValue(tid, out var sb) && sb.Length > 0)
            assistantText = sb.ToString();

        // Work summary + expandable Work History + Token Usage pill
        var tokenSummary = running ? "" : TurnUsage.Summary(turn);
        var workItems = _workHistoryByTurn.TryGetValue(tid, out var wh) ? wh : ExtractStoredWorkHistory(turn);

        if (running || workItems.Count > 0 || !string.IsNullOrEmpty(tokenSummary))
        {
            var summaryRow = new WrapPanel { Margin = new Thickness(0, 0, 0, 4) };
            if (running)
            {
                var state = ProgressFor(turn);
                state.Observe(turn);
                var cancelBtn = new Button
                {
                    Content = "중지",
                    Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
                    Foreground = ThemeManager.ToBrush(t.Danger),
                    FontSize = Math.Max(11.5, _app.Prefs.FontSize * 0.82),
                    Padding = new Thickness(4, 1, 4, 1)
                };
                cancelBtn.Click += async (_, _) =>
                {
                    cancelBtn.IsEnabled = false;
                    try
                    {
                        await _app.Gateway.PostAsync($"{GatewayClient.SessionsPath}/{CurrentSessionId}/turns/{tid}/cancel");
                        state.Stage("cancel");
                        if (_progressViews.TryGetValue(tid, out var active)) active.Update();
                    }
                    catch (Exception ex) { cancelBtn.IsEnabled = true; NoticeRequested?.Invoke(ex.Message); }
                };
                var indicator = new LiveProgress(state,cancelBtn);
                _progressViews[tid] = indicator;
                stack.Children.Add(indicator);
                var activeJobs = new StackPanel();
                AddJobs(activeJobs,turn);
                stack.Children.Add(activeJobs);
            }
            else if (workItems.Count > 0 && tokenSummary.Length == 0)
            {
                summaryRow.Children.Add(new TextBlock
                {
                    Text = "✓ 작업 · 완료",
                    Foreground = ThemeManager.ToBrush(t.TextMuted),
                    FontSize = Math.Max(11.5, _app.Prefs.FontSize * 0.84),
                    Margin = new Thickness(0, 0, 8, 0),
                    VerticalAlignment = VerticalAlignment.Center
                });
            }

            StackPanel? historyBox = null;
            if (workItems.Count > 0)
            {
                historyBox = new StackPanel
                {
                    Visibility = _expandedHistory.Contains(tid) ? Visibility.Visible : Visibility.Collapsed,
                    Margin = new Thickness(6, 2, 0, 6)
                };
                foreach (var entry in workItems)
                {
                    historyBox.Children.Add(new TextBlock
                    {
                        Text = "• " + entry,
                        Foreground = ThemeManager.ToBrush(t.TextMuted),
                        FontSize = Math.Max(11.5, _app.Prefs.FontSize * 0.82),
                        TextWrapping = TextWrapping.Wrap,
                        Margin = new Thickness(0, 1, 0, 1)
                    });
                }
                var historyToggle = new Button
                {
                    Content = $"작업 내역 {workItems.Count}건 ›",
                    Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
                    FontSize = Math.Max(11.5, _app.Prefs.FontSize * 0.82),
                    Padding = new Thickness(4, 1, 6, 1)
                };
                historyToggle.Click += (_, _) =>
                {
                    if (!_expandedHistory.Add(tid)) _expandedHistory.Remove(tid);
                    historyBox.Visibility = _expandedHistory.Contains(tid) ? Visibility.Visible : Visibility.Collapsed;
                };
                summaryRow.Children.Add(historyToggle);
            }

            if (tokenSummary.Length > 0)
            {
                var line = new TextBlock
                {
                    Foreground = ThemeManager.ToBrush(t.SecondarySoftReadable),
                    FontSize = Math.Max(12, _app.Prefs.CardFontSize * .86), FontFamily = _app.Theme.CurrentFont,
                    TextWrapping = TextWrapping.Wrap, TextAlignment = TextAlignment.Left
                };
                var button = new Button { Content = line, Style = (Style)FindResource("TrayMenuItemStyle"),
                    Padding = new Thickness(0, 2, 0, 2), HorizontalContentAlignment = HorizontalAlignment.Left };
                string status = Str(turn, "status") switch
                {
                    "completed" when asking => "• 작업 · 확인 대기",
                    "completed" => "✓ 작업 · 완료", "cancelled" => "• 작업 · 취소", "timed_out" => "⚠ 작업 · 시간 초과",
                    _ => "⚠ 작업 · 처리 실패"
                };
                if (DateTimeOffset.TryParse(Str(turn, "created_at"), out var start) &&
                    DateTimeOffset.TryParse(Str(turn, "completed_at"), out var end) && end > start)
                {
                    var seconds = Math.Round((end - start).TotalSeconds, MidpointRounding.AwayFromZero);
                    if (seconds > 0) status += $" ({seconds}초)";
                }
                void Draw()
                {
                    bool expanded = _expandedUsage.Contains(tid);
                    line.Text = status + " " + tokenSummary + (expanded ? "\n\n" + TurnUsage.Details(turn) : "");
                    button.ToolTip = expanded ? "토큰 사용량 접기" : "토큰 사용량 펼치기";
                    System.Windows.Automation.AutomationProperties.SetName(button, line.Text);
                }
                button.Click += (_, _) => { if (!_expandedUsage.Add(tid)) _expandedUsage.Remove(tid); Draw(); };
                Draw();
                stack.Children.Add(button);
            }

            stack.Children.Add(summaryRow);
            if (historyBox is not null) stack.Children.Add(historyBox);
        }

        // Markdown answer body
        if (running || !string.IsNullOrWhiteSpace(assistantText))
        {
            var md = new AnswerView(_app.Theme, ChatScroll);
            _answers[tid] = md;
            md.Render(assistantText);
            stack.Children.Add(md);
        }

        // Artifacts (HTML Visualization Cards, Videos, Audios, Images, Files)
        var artifacts = Rows(output, output["attachments"] is JsonArray ? "attachments" : "artifacts");
        var downloadFiles = artifacts.Where(a => Str(a, "preview") is not ("html" or "ui" or "interactive")).ToList();
        int cardIndex = 0;
        foreach (var art in artifacts)
        {
            var previewKind = Str(art, "preview");
            bool separate = Str(art, "name") == "secure-input.marui.json" || Bool(art, "tool_stream");
            if (previewKind == "interactive" && !Bool(art, "inline") && separate)
            {
                var sid = CurrentSessionId;
                var gateway = _app.Gateway;
                cards.Children.Add(new ArtifactActions(gateway, _app.Theme, Str(art, "url"),
                    () => sid == CurrentSessionId && gateway == _app.Gateway
                        ? OpenSessionAsync(sid) : Task.CompletedTask));
            }
            if (previewKind is "html" or "ui" || (previewKind == "interactive" && (!separate || Bool(art, "preview_has_html"))))
            {
                var key = (tid, Str(art, "url"), cardIndex++);
                if (!_htmlCards.TryGetValue(key, out var htmlCard))
                {
                    var sid = CurrentSessionId;
                    var gateway = _app.Gateway;
                    htmlCard = new HtmlCardControl(gateway, _app.Theme, art, cardIndex == 1 ? downloadFiles : null,
                        folded: !separate, created: Str(turn, "completed_at", Str(turn, "created_at")),
                        refresh: () => sid == CurrentSessionId && gateway == _app.Gateway
                            ? OpenSessionAsync(sid) : Task.CompletedTask);
                    htmlCard.NoticeRequested += msg => NoticeRequested?.Invoke(msg);
                    _htmlCards.Add(key, htmlCard);
                }
                if (cardIndex == 1) htmlCard.UpdateFiles(downloadFiles);
                cards.Children.Add(htmlCard);
            }
            else if (previewKind is "video" or "audio")
            {
                var player = new VideoPlayerControl(_app.Gateway, _app.Theme, art);
                _disposableCards.Add(player);
                cards.Children.Add(player);
            }
            else if (previewKind == "live")
            {
                var live = new LiveFrameControl(_app.Gateway, _app.Theme, Str(art, "url"), Str(art, "name", "실시간 화면"));
                _disposableCards.Add(live);
                cards.Children.Add(live);
            }
            else if (previewKind == "image")
            {
                cards.Children.Add(BuildImageThumbnail(art, maxWidth * 0.65));
            }
        }

        foreach (var img in Rows(output, "images"))
            cards.Children.Add(BuildImageThumbnail(img, maxWidth * 0.65));

        if (cardIndex == 0 && downloadFiles.Count > 0) AddDownloads(cards, downloadFiles, "turn:" + tid);
        AddTurnActions(cards, turn);
        // Approval cards
        foreach (var appr in Rows(turn, "approvals"))
        {
            cards.Children.Add(new ApprovalCardControl(
                _app.Gateway, _app.Theme, CurrentSessionId, turn, appr,
                msg => NoticeRequested?.Invoke(msg),
                () => _ = OpenSessionAsync(CurrentSessionId)));
        }

        if (asking)
        {
            _clarification ??= new ClarificationControl(clar, reply =>
                SendMessageAsync(reply, intentParent: TopicMode ? Str(turn, "intent_parent", tid) : null,
                    replyToClarification: tid)) { Tag = tid };
            cards.Children.Add(_clarification);
        }

        // Schedule cards
        foreach (var sched in Rows(turn, "schedules"))
        {
            cards.Children.Add(new ScheduleCardControl(
                _app.Gateway, _app.Theme, CurrentSessionId, sched,
                msg => NoticeRequested?.Invoke(msg),
                () => _ = OpenSessionAsync(CurrentSessionId)));
        }

        if (cards.Children.Count > 0) stack.Children.Add(cards);

        // Footer: timestamp + Copy button (clean, no border)
        if (!running && !string.IsNullOrWhiteSpace(assistantText))
        {
            var footer = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 0) };
            var created = Str(turn, "completed_at", Str(turn,"created_at"));
            if (!string.IsNullOrEmpty(created))
            {
                footer.Children.Add(new TextBlock
                {
                    Text = MessageDate(created),
                    Foreground = ThemeManager.ToBrush(t.TextMuted),
                    FontSize = 11,
                    VerticalAlignment = VerticalAlignment.Center,
                    Margin = new Thickness(0, 0, 8, 0)
                });
            }
            var copyAns = new Button
            {
                Content = AppIcon.Get("copy", 16), ToolTip = "답변 복사", Width = 28, Height = 26,
                Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"),
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                FontSize = 11.5,
                Padding = new Thickness(4, 1, 4, 1)
            };
            copyAns.Click += (_, _) =>
            {
                try { Clipboard.SetText(assistantText); NoticeRequested?.Invoke("답변을 복사했습니다."); } catch { }
            };
            footer.Children.Add(copyAns);
            stack.Children.Add(footer);
        }

        return stack;
    }

    private UIElement BuildImageThumbnail(JsonObject file, double maxWidth)
    {
        var t = _app.Theme.Current;
        var path = Str(file, "url");
        var name = Str(file, "name", "사진");
        bool isArtifact = path.Contains("/artifacts/", StringComparison.Ordinal);
        string thumbUrl = path + (isArtifact ? "?preview=true&thumb=true" : "?thumb=true");
        string fullUrl = path + (isArtifact ? "?preview=true" : "");
        string origUrl = path + (isArtifact ? "?original_image=true" : "");

        var img = new Image { MaxWidth = Math.Max(140, maxWidth), MaxHeight = 280, Stretch = Stretch.Uniform, Cursor = Cursors.Hand };
        var border = new Border
        {
            CornerRadius = new CornerRadius(12),
            BorderBrush = ThemeManager.ToBrush(t.Border),
            BorderThickness = new Thickness(1),
            Background = ThemeManager.ToBrush(t.BgSubtle),
            Padding = new Thickness(4),
            Margin = new Thickness(0, 6, 0, 4),
            HorizontalAlignment = HorizontalAlignment.Left,
            Child = img
        };

        if (!string.IsNullOrEmpty(path))
        {
            _ = Task.Run(async () =>
            {
                try
                {
                    var cached = _app.ImageCache.Read(ImageDiskCache.BucketThumbs, thumbUrl);
                    if (cached is null)
                    {
                        cached = await _app.Gateway.DownloadBytesAsync(thumbUrl);
                        _app.ImageCache.Write(ImageDiskCache.BucketThumbs, thumbUrl, cached, ImageDiskCache.ThumbsLimitBytes);
                    }
                    var bmp = MediaHelper.DecodeWpfBitmap(cached, 640);
                    await Dispatcher.InvokeAsync(() => img.Source = bmp);
                }
                catch { }
            });

            img.MouseLeftButtonUp += (_, _) =>
            {
                var viewer = new MediaViewerWindow(_app.Gateway, _app.ImageCache, _app.Theme, fullUrl, origUrl, name)
                {
                    Owner = Window.GetWindow(this)
                };
                viewer.Show();
            };
        }

        return border;
    }

    private readonly HashSet<string> _expandedUsage = new(StringComparer.Ordinal);

    public Task SendMessageAsync(string text, string? intentParent, string? replyToClarification = null)
        => SendDraftAsync(text, intentParent, replyToClarification, null);

    private async Task SendDraftAsync(string text, string? intentParent, string? replyToClarification, List<LocalAttachment>? queuedFiles)
    {
        // A folded new-topic composer may have private files. Never consume them from a follow-up.
        if (replyToClarification != null && (_sending || _turns.Count == 0 ||
            Str(_turns[^1], "turn_id") != replyToClarification)) return;
        bool mainDraft = intentParent is null && replyToClarification is null;
        var filesToSend = queuedFiles ?? (mainDraft ? new List<LocalAttachment>(_pendingFiles) : new List<LocalAttachment>());
        text = text.Trim();
        if (string.IsNullOrEmpty(text) && filesToSend.Count == 0) return;

        // Handle slash commands (/status, /usage)
        if (replyToClarification is null && filesToSend.Count == 0 && text == "/status")
        {
            await ExecuteStatusCommandAsync();
            return;
        }
        if (replyToClarification is null && filesToSend.Count == 0 && text == "/usage")
        {
            await ExecuteUsageCommandAsync();
            return;
        }

        if (mainDraft && queuedFiles is null)
        {
            _pendingFiles.Clear();
            RenderPendingFiles();
        }
        if (_sending)
        {
            _queuedMessages.Enqueue((text, filesToSend, intentParent, replyToClarification));
            RenderQueue();
            return;
        }

        var gateway = _app.Gateway;
        int generation = _loadGeneration;
        _sending = true;
        bool accepted = false;
        SetComposerStatus("전송 중…");

        try
        {
            JsonObject session = _currentSession;
            bool isNew = string.IsNullOrEmpty(CurrentSessionId);
            if (isNew)
            {
                var createBody = Obj(
                    "chat_style", TopicMode ? "intent" : "original",
                    "backend", Str(_selectedModel, "backend", "codex"),
                    "model", Str(_selectedModel, "id"));
                if (!string.IsNullOrEmpty(_selectedReasoning))
                    createBody["reasoning_effort"] = _selectedReasoning;
                session = await gateway.PostAsync(GatewayClient.SessionsPath, createBody, Uid());
                if (generation != _loadGeneration || gateway != _app.Gateway) return;
                _currentSession = session;
                RememberSession();
                SessionsListRefreshRequested?.Invoke();
                SessionChanged?.Invoke(CurrentSessionId);
            }
            else if (Str(session, "status") is "expired" or "closed")
            {
                session = await gateway.PostAsync($"{GatewayClient.SessionsPath}/{CurrentSessionId}/resume");
                if (generation != _loadGeneration || gateway != _app.Gateway) return;
                _currentSession = session;
            }

            string sessionPath = $"{GatewayClient.SessionsPath}/{CurrentSessionId}";
            bool isShared = session["shared"] is JsonObject;
            bool useSilent = isShared && _silentMode && replyToClarification is null;
            var payload = Obj(
                "message", text.Length == 0 ? "첨부한 내용을 설명해 주세요." : text,
                "async", true,
                "plan_mode", mainDraft && !useSilent && _planMode);
            if (useSilent) payload["silent"] = true;
            if (TopicMode) payload["show_intent"] = true;
            if (!string.IsNullOrEmpty(intentParent)) payload["intent_parent"] = intentParent;
            if (isNew) payload["auto_title"] = true;
            if (!string.IsNullOrEmpty(replyToClarification)) payload["reply_to_clarification"] = replyToClarification;

            var turn = await gateway.PostChatAsync(sessionPath, payload, filesToSend, Uid());
            accepted = true;
            if (replyToClarification is null && turn["input"] is not JsonObject)
                turn["input"] = Obj("content", text);

            if (sessionPath != $"{GatewayClient.SessionsPath}/{CurrentSessionId}" || gateway != _app.Gateway) return;
            _turns.Add(turn);
            if (mainDraft && !PromptBox.IsKeyboardFocused && PromptBox.Text.Length == 0 && _pendingFiles.Count == 0) _topicOpen = false;
            RefreshView();
            ScrollToBottom();
            SetComposerStatus("");
            SessionsListRefreshRequested?.Invoke();

            var tid = Str(turn, "turn_id");
            if (!string.IsNullOrEmpty(tid) && IsRunning(turn))
                StartTurnWatcher(tid);
        }
        catch (Exception ex)
        {
            if (gateway != _app.Gateway || generation != _loadGeneration) return;
            if (!accepted && replyToClarification is null)
            {
                if (!RestoreDraft(text, filesToSend, intentParent))
                {
                    _failedDrafts.Add((text, filesToSend, intentParent));
                    RenderQueue();
                }
            }
            string reason = accepted ? "전송 후 화면 갱신 실패: "
                : ex is GatewayFailureException { StatusCode: >= 400 and < 500 and not 408 } ? "전송 실패: "
                : "전송 결과를 확인하지 못했습니다. 다시 보내기 전에 대화를 확인하세요. ";
            SetComposerStatus(reason + ex.Message);
            NoticeRequested?.Invoke(reason + ex.Message);
        }
        finally
        {
            if (gateway == _app.Gateway) _sending = false;
            if (gateway == _app.Gateway && _queuedMessages.Count > 0)
            {
                var next = _queuedMessages.Dequeue();
                RenderQueue();
                _ = SendDraftAsync(next.Text, next.IntentParent, next.Clarification, next.Files);
            }
        }
    }

    private void StartTurnWatcher(string turnId)
    {
        if (turnId.Length == 0 || _activeStreams.ContainsKey(turnId)) return;
        var cts = new CancellationTokenSource();
        _activeStreams.Add(turnId, cts);
        _ = WatchTurnAsync(turnId, cts);
    }

    // All updates resume on the owning pane's dispatcher. A lost stream only triggers reads.
    private async Task WatchTurnAsync(string turnId, CancellationTokenSource cts)
    {
        var token = cts.Token;
        var gateway = _app.Gateway;
        string path = $"{GatewayClient.SessionsPath}/{CurrentSessionId}/turns/{turnId}";
        var partial = _streamPartials[turnId] = new StringBuilder();
        long cursor = 0;
        int Index() => _turns.FindIndex(t => Str(t, "turn_id") == turnId);

        async Task<bool> RefreshTurn()
        {
            var latest = await gateway.GetAsync(path, token);
            int i = Index();
            if (token.IsCancellationRequested || i < 0 || gateway != _app.Gateway) return false;
            if (Str(latest, "turn_id") != turnId) throw new IOException("응답 ID가 일치하지 않습니다.");
            latest["input"] ??= _turns[i]["input"]?.DeepClone();
            latest["intent_parent"] ??= _turns[i]["intent_parent"]?.DeepClone();
            bool follow = AtEnd;
            latest["created_at"] ??= _turns[i]["created_at"]?.DeepClone();
            _turns[i] = latest;
            if (!IsRunning(latest))
            {
                _progress.Remove(turnId);
                if (latest["work_history"] != null) _workHistoryByTurn.Remove(turnId);
                _jobs.RemoveAll(j=>Str(j,"turn_id")==turnId && Bool(j,"_live"));
            }
            else
            {
                var state = ProgressFor(latest);
                state.Observe(latest);
                var report = Rows(latest,"reports").FirstOrDefault(r=>Bool(r,"active"));
                if (report != null) state.Report(report);
            }
            RefreshView();
            if (follow) ScrollToBottom();
            if (!IsRunning(latest)) SessionsListRefreshRequested?.Invoke();
            return IsRunning(latest);
        }

        async Task<bool> OnEvent(long sequence, string type, string raw)
        {
            if (token.IsCancellationRequested || Index() < 0) return false;
            cursor = Math.Max(cursor, sequence);
            if (ConversationData.Terminal(type)) return false;
            var data = ParseObject(raw);
            var state = ProgressFor(_turns[Index()]);
            if (type == "turn.progress") state.Stage(Str(data, "stage"), Bool(data,"secure_input"));
            else if (type == "turn.report") state.Report(Child(data, "report"));
            else if (type == "work.jobs")
            {
                _jobs.RemoveAll(j => Str(j,"turn_id")==turnId && LiveJob(j));
                foreach (var job in Rows(data,"jobs").Where(LiveJob))
                {
                    job["turn_id"] = turnId;
                    job["_live"] = true;
                    _jobs.Add(job);
                }
                if (_liveJobViews.TryGetValue(turnId, out var jobs))
                {
                    jobs.Children.Clear();
                    AddJobs(jobs, _turns[Index()]);
                }
            }
            var chunk = ConversationData.Delta(type, data);
            if (chunk.Length > 0) state.Writing();
            if (_progressViews.TryGetValue(turnId, out var indicator)) indicator.Update();
            if (chunk.Length > 0)
            {
                partial.Append(chunk);
                bool follow = AtEnd;
                if (_answers.TryGetValue(turnId, out var view)) view.Render(partial.ToString());
                if (follow) ScrollToBottom();
            }
            else if (type == "work.history")
            {
                _workHistoryByTurn[turnId] = ExtractStoredWorkHistory(Obj("work_history",data.DeepClone()));
                RefreshView();
            }
            else if (type == "turn.intent" && data["intent_chip"] is JsonObject chip)
            {
                var turn = _turns[Index()];
                if (!Bool(Child(turn, "intent_chip"), "edited")) turn["intent_chip"] = chip.DeepClone();
                if (TopicMode) RefreshView();
            }
            else if (type.StartsWith("approval.", StringComparison.Ordinal)) return await RefreshTurn();
            return true;
        }

        try
        {
            while (!token.IsCancellationRequested)
            {
                try { await gateway.StreamEventsAsync(path, cursor, OnEvent, token); }
                catch (Exception ex) when (ex is HttpRequestException or IOException or OperationCanceledException)
                {
                    token.ThrowIfCancellationRequested();
                }
                if (!await RefreshTurn()) break;
                await Task.Delay(2000, token);
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (Exception ex)
        {
            if (!token.IsCancellationRequested)
                NoticeRequested?.Invoke("응답 확인 실패. 대화를 다시 열어 확인하세요. " + ex.Message);
        }
        finally
        {
            if (_activeStreams.GetValueOrDefault(turnId) == cts)
            {
                _activeStreams.Remove(turnId);
                _streamPartials.Remove(turnId);
            }
            cts.Dispose();
        }
    }

    private async Task ExecuteStatusCommandAsync()
    {
        if (string.IsNullOrEmpty(CurrentSessionId))
        {
            NoticeRequested?.Invoke("열려 있는 세션이 없습니다.");
            return;
        }
        try
        {
            var sid = CurrentSessionId;
            var gateway = _app.Gateway;
            var path = $"{GatewayClient.SessionsPath}/{sid}";
            var s = await gateway.GetAsync(path);
            if (sid != CurrentSessionId || gateway != _app.Gateway) return;
            var panel = new StackPanel();
            var dialog = MaruiDialog.Create(Window.GetWindow(this), "세션 정보", panel, out var actions);
            void Row(string label, string value) => panel.Children.Add(new TextBlock
            {
                Text = label + "    " + value, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 6, 0, 6)
            });
            var name = Str(s, "name", "대화");
            Row("대화", name);
            Row("상태", Str(s, "status") switch { "active" => "사용 중", "idle" => "대기", "closed" => "닫힘", "expired" => "만료", _ => "사용 불가" });
            Row("백엔드", Str(s, "backend"));
            Row("모델", Str(s, "model"));
            Row("추론 수준", Str(s, "reasoning_effort", "기본값"));
            Row("세션 ID", sid);
            Row("사용량", TurnUsage.Session(_turns.LastOrDefault(t => t["usage"] is JsonObject)?["usage"] as JsonObject ?? Child(s, "usage")));
            actions.Children.Add(MaruiDialog.Button("이름 변경", async () =>
            {
                var next = PromptInputDialog("대화 이름 변경", "이름", name);
                if (string.IsNullOrWhiteSpace(next)) return;
                try
                {
                    await gateway.PatchAsync(path, Obj("name", next.Trim()));
                    SessionsListRefreshRequested?.Invoke();
                    dialog.Close();
                }
                catch (Exception ex) { MaruiDialog.Show(ex.Message); }
            }));
            var fork = MaruiDialog.Button("대화 분기", async () =>
            {
                actions.IsEnabled = false;
                try
                {
                    var branch = await gateway.PostAsync(path + "/fork", Obj("name", string.Concat(name.EnumerateRunes().Take(109)) + " (분기)"));
                    if (gateway != _app.Gateway) return;
                    dialog.Close();
                    SessionsListRefreshRequested?.Invoke();
                    await OpenSessionAsync(SessionId(branch));
                }
                catch (Exception ex) { MaruiDialog.Show(ex.Message); }
                finally { actions.IsEnabled = true; }
            });
            fork.IsEnabled = !HasPendingTurn && Str(s, "status") is "active" or "idle";
            actions.Children.Add(fork);
            actions.Children.Add(MaruiDialog.Button("닫기", dialog.Close));
            dialog.ShowDialog();
        }
        catch (Exception ex) { NoticeRequested?.Invoke("상태 조회 실패: " + ex.Message); }
    }

    private async Task ExecuteUsageCommandAsync()
    {
        if (!_usageAllowed)
        {
            NoticeRequested?.Invoke("현재 키에서는 /usage 한도 조회를 지원하지 않습니다.");
            return;
        }
        try
        {
            var panel = new StackPanel();
            var dialog = MaruiDialog.Create(Window.GetWindow(this), "모델 한도", panel, out var actions);
            var mode = new CheckBox { Content = "잔여량", Style = (Style)FindResource("ToggleSwitchStyle") };
            JsonObject data = new();
            void Draw()
            {
                panel.Children.Clear();
                mode.Content = mode.IsChecked == true ? "사용량" : "잔여량";
                panel.Children.Add(mode);
                void Line(string text) => panel.Children.Add(new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap,
                    Margin = new Thickness(0, 9, 0, 4) });
                if (Rows(data, "data").Count == 0) Line("연결된 백엔드가 없습니다.");
                foreach (var provider in Rows(data, "data"))
                {
                    Line(Str(provider, "provider"));
                    if (Rows(provider, "rows").Count == 0) Line("현재 한도를 조회할 수 없습니다.");
                    string group = "";
                    foreach (var row in Rows(provider, "rows"))
                    {
                        if (group != Str(row, "group")) Line(group = Str(row, "group"));
                        var remaining = Math.Clamp(Double(row, "remaining"), 0, 100);
                        var value = mode.IsChecked == true ? 100 - remaining : remaining;
                        var reset = Long(row, "reset");
                        var when = reset > 0 ? $" · {DateTimeOffset.FromUnixTimeSeconds(reset).LocalDateTime:M/d HH:mm} 초기화" : "";
                        Line($"{Str(row, "window")} · {value:F1}%{when}");
                        panel.Children.Add(new ProgressBar { Value = value, Height = 6, Foreground = ThemeManager.ToBrush(_app.Theme.Current.Primary) });
                    }
                }
            }
            async Task Reload()
            {
                actions.IsEnabled = false;
                try { data = await _app.Gateway.GetAsync("/v1/backend-usage"); Draw(); }
                catch (Exception ex) { MaruiDialog.Show("한도 조회 실패: " + ex.Message); }
                finally { actions.IsEnabled = true; }
            }
            mode.Click += (_, _) => Draw();
            actions.Children.Add(MaruiDialog.Button("새로고침", async () => await Reload()));
            actions.Children.Add(MaruiDialog.Button("닫기", dialog.Close));
            await Reload();
            dialog.ShowDialog();
        }
        catch (Exception ex) { NoticeRequested?.Invoke("한도 조회 실패: " + ex.Message); }
    }

    // Track composition per editor. A plain Enter may arrive while the IME
    // still owns the text, before the final TextInput event.
    private static readonly DependencyProperty ComposingProperty =
        DependencyProperty.RegisterAttached("Composing", typeof(bool), typeof(ChatPaneControl), new PropertyMetadata(false));

    private static void TrackComposition(TextBox editor)
    {
        void Begin(object sender, TextCompositionEventArgs args) => editor.SetValue(ComposingProperty, true);
        void Finish(object sender, TextCompositionEventArgs args) => editor.ClearValue(ComposingProperty);
        editor.AddHandler(TextCompositionManager.PreviewTextInputStartEvent, new TextCompositionEventHandler(Begin), true);
        editor.AddHandler(TextCompositionManager.PreviewTextInputUpdateEvent, new TextCompositionEventHandler(Begin), true);
        editor.AddHandler(TextCompositionManager.PreviewTextInputEvent, new TextCompositionEventHandler(Finish), true);
        editor.LostKeyboardFocus += (_, _) => editor.ClearValue(ComposingProperty);
    }

    internal static bool ShouldSubmit(TextBox editor, Key key, ModifierKeys modifiers, bool repeat) =>
        key == Key.Enter && !repeat && modifiers == ModifierKeys.None &&
        !(bool)editor.GetValue(ComposingProperty);

    private void PromptBox_PreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.V && (Keyboard.Modifiers & ModifierKeys.Control) != 0)
        {
            var clipImg = MediaHelper.TryPrepareClipboardImage();
            if (clipImg is not null)
            {
                e.Handled = true;
                AddPreparedAttachment(clipImg);
                return;
            }
        }
        if (ShouldSubmit((TextBox)sender!, e.Key, Keyboard.Modifiers, e.IsRepeat))
        {
            e.Handled = true;
            var text = PromptBox.Text;
            PromptBox.Clear();
            SlashCommandMenu.Visibility = Visibility.Collapsed;
            _ = SendMessageAsync(text, intentParent: null);
        }
        else if (e.Key == Key.Escape)
        {
            if (SlashCommandMenu.Visibility != Visibility.Visible && AttachMenuBorder.Visibility != Visibility.Visible)
                ShowComposer(false);
            e.Handled = true;
            SlashCommandMenu.Visibility = Visibility.Collapsed;
            AttachMenuBorder.Visibility = Visibility.Collapsed;
        }
    }

    private void PromptBox_TextChanged(object sender, TextChangedEventArgs e)
    {
        var txt = PromptBox.Text.TrimStart();
        if (txt.StartsWith('/') && !txt.Contains(' '))
        {
            SlashCommandList.Children.Clear();
            var cmds = new List<(string Cmd, string Desc)> { ("/status", "세션 정보") };
            if (_usageAllowed) cmds.Add(("/usage", "모델 사용량"));
            foreach (var c in cmds.Where(x => x.Cmd.StartsWith(txt, StringComparison.OrdinalIgnoreCase)))
            {
                var btn = new Button
                {
                    Content = $"{c.Cmd}  —  {c.Desc}",
                    Style = (Style)Application.Current.FindResource("TrayMenuItemStyle")
                };
                btn.Click += async (_, _) =>
                {
                    PromptBox.Clear();
                    SlashCommandMenu.Visibility = Visibility.Collapsed;
                    await SendMessageAsync(c.Cmd, null);
                };
                SlashCommandList.Children.Add(btn);
            }
            SlashCommandMenu.Visibility = SlashCommandList.Children.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        }
        else
        {
            SlashCommandMenu.Visibility = Visibility.Collapsed;
        }
    }

    private void SendBtn_Click(object sender, RoutedEventArgs e)
    {
        var text = PromptBox.Text;
        PromptBox.Clear();
        SlashCommandMenu.Visibility = Visibility.Collapsed;
        _ = SendMessageAsync(text, intentParent: null);
    }

    private void AttachBtn_Click(object sender, RoutedEventArgs e)
    {
        AttachMenuBorder.Visibility = AttachMenuBorder.Visibility == Visibility.Visible ? Visibility.Collapsed : Visibility.Visible;
    }

    private void AttachPhoto_Click(object sender, RoutedEventArgs e)
    {
        AttachMenuBorder.Visibility = Visibility.Collapsed;
        AddLocalFiles(MediaHelper.PickFiles(photosOnly: true), asPhoto: true);
    }

    private void AttachFile_Click(object sender, RoutedEventArgs e)
    {
        AttachMenuBorder.Visibility = Visibility.Collapsed;
        AddLocalFiles(MediaHelper.PickFiles(photosOnly: false), asPhoto: false);
    }

    private void AddLocalFiles(string[] paths, bool asPhoto, string? parent = null)
    {
        foreach (var path in paths)
        {
            try
            {
                var att = MediaHelper.PrepareAttachment(path, asPhoto);
                AddPreparedAttachment(att, parent);
            }
            catch (Exception ex)
            {
                NoticeRequested?.Invoke("첨부 실패: " + ex.Message);
            }
        }
    }

    internal void AddPreparedAttachment(LocalAttachment att, string? parent = null)
    {
        var destination = _pendingFiles;
        if (parent != null && !_replyFiles.TryGetValue(parent, out destination))
            destination = _replyFiles[parent] = new();
        long total = destination.Sum(f => f.EffectiveBytes) + att.EffectiveBytes;
        if (total > ((long)_attachmentLimitMib << 20))
        {
            NoticeRequested?.Invoke($"메시지당 첨부 총용량은 {_attachmentLimitMib} MB입니다.");
            return;
        }
        destination.Add(att);
        if (parent != null) return;
        ShowComposer(true);
        RenderPendingFiles();
    }

    private bool _showFiles;
    private void RenderPendingFiles()
    {
        AttachmentsHost.Children.Clear();
        int count = _pendingFiles.Count;
        FileSummary.Visibility = count == 0 ? Visibility.Collapsed : Visibility.Visible;
        if (count <= 3) _showFiles = false;
        var total = _pendingFiles.Sum(f => f.EffectiveBytes);
        FileUsage.Text = $"{count}개 · {total / 1048576d:F2} MB / {_attachmentLimitMib} MB";
        FileUsage.SetResourceReference(TextBlock.ForegroundProperty,
            total > ((long)_attachmentLimitMib << 20) ? "DangerBrush" : "TextMutedBrush");
        FileScroll.MaxHeight = Math.Min(160, ActualHeight > 0 ? ActualHeight / 4 : 160);
        var t = _app.Theme.Current;
        int visible = count > 3 && !_showFiles ? 1 : count;
        for (int i = 0; i < visible; i++)
        {
            var f = _pendingFiles[i];
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            row.Children.Add(new TextBlock
            {
                Text = f.Name, ToolTip = $"{f.Name} · {FormatBytes(f.EffectiveBytes)}", MaxWidth = 185, TextTrimming = TextTrimming.CharacterEllipsis,
                Foreground = ThemeManager.ToBrush(t.TextMain),
                FontSize = 11.5,
                VerticalAlignment = VerticalAlignment.Center
            });
            var rm = new Button
            {
                Content = AppIcon.Get("close", 14), ToolTip = "첨부 해제", Width = 24, Height = 24,
                Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"),
                FontSize = 11,
                Padding = new Thickness(6, 0, 2, 0)
            };
            System.Windows.Automation.AutomationProperties.SetName(rm, f.Name + " 첨부 해제");
            rm.Click += (_, _) => { if (_pendingFiles.Remove(f)) RenderPendingFiles(); };
            row.Children.Add(rm);
            AttachmentsHost.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(999),
                Background = ThemeManager.ToBrush(t.BgSubtle),
                BorderBrush = ThemeManager.ToBrush(t.Border),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(10, 4, 8, 4),
                Margin = new Thickness(0, 0, 6, 4),
                Child = row
            });
        }
        if (count > 3)
        {
            var toggle = MaruiDialog.Button(_showFiles ? "접기" : $"+{count-1}", () =>
            {
                _showFiles = !_showFiles;
                RenderPendingFiles();
                FileScroll.ScrollToTop();
            });
            toggle.ToolTip = _showFiles ? "첨부 파일 접기" : $"나머지 {count-1}개 펼치기";
            AttachmentsHost.Children.Add(toggle);
        }
    }

    private bool RestoreDraft(string text, List<LocalAttachment> files, string? parent)
    {
        if (parent is not null)
        {
            if (_replyFiles.GetValueOrDefault(parent)?.Count > 0 || !_followUpDrafts.TryAdd(parent, text)) return false;
            if (files.Count > 0) _replyFiles[parent] = files;
            RefreshView();
            if (TranscriptHost.Children.OfType<TopicRow>().FirstOrDefault(row => row.Id == parent)?.Composer is ReplyEditor editor)
                editor.Restore?.Invoke();
            return true;
        }
        if (PromptBox.Text.Length != 0 || _pendingFiles.Count != 0) return false;
        PromptBox.Text = text;
        PromptBox.CaretIndex = text.Length;
        _pendingFiles.AddRange(files);
        RenderPendingFiles();
        ShowComposer(true);
        return true;
    }

    private void RenderQueue()
    {
        QueueHost.Children.Clear();
        var t = _app.Theme.Current;
        int n = 1;
        foreach (var draft in _failedDrafts)
        {
            var restore = new Button
            {
                Content = $"초안 복원 · {(draft.Text.Length > 0 ? draft.Text : "첨부 파일")}",
                Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
                HorizontalAlignment = HorizontalAlignment.Left
            };
            restore.Click += (_, _) =>
            {
                if (!RestoreDraft(draft.Text, draft.Files, draft.Parent))
                {
                    NoticeRequested?.Invoke("작성 중인 내용을 비운 뒤 초안을 복원하세요.");
                    return;
                }
                _failedDrafts.Remove(draft);
                RenderQueue();
            };
            QueueHost.Children.Add(restore);
        }
        foreach (var turn in _turns.Where(IsRunning).Skip(1).Where(item => Str(item, "status") == "queued"))
        {
            var sid = CurrentSessionId;
            var row = new DockPanel();
            async Task Command(string verb)
            {
                if (!row.IsEnabled || sid != CurrentSessionId) return;
                row.IsEnabled = false;
                try
                {
                    await _app.Gateway.PostAsync($"{GatewayClient.SessionsPath}/{sid}/turns/{Str(turn, "turn_id")}/{verb}");
                    if (sid == CurrentSessionId) await OpenSessionAsync(sid);
                }
                catch (Exception ex) { NoticeRequested?.Invoke("대기 요청 처리 실패: " + ex.Message); }
                finally { row.IsEnabled = true; }
            }
            foreach (var (label, verb) in new[] { ("대기 취소", "cancel"), ("즉시 보내기", "send-now") })
            {
                var action = MaruiDialog.Button(label, () => _ = Command(verb));
                DockPanel.SetDock(action, Dock.Right);
                row.Children.Add(action);
            }
            var input = Str(Child(turn, "input"), "content");
            row.Children.Add(new TextBlock { Text = $"대기 {n++} · {(input.Length > 0 ? input : "첨부 파일")}",
                TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center,
                Foreground = ThemeManager.ToBrush(t.TextMuted) });
            QueueHost.Children.Add(row);
        }
        foreach (var q in _queuedMessages)
        {
            QueueHost.Children.Add(new Border
            {
                CornerRadius = new CornerRadius(12),
                Background = ThemeManager.ToBrush(t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(t.Border),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(10, 6, 10, 6),
                Margin = new Thickness(0, 0, 0, 4),
                Child = new TextBlock
                {
                    Text = $"대기 {n++} · {q.Text}",
                    Foreground = ThemeManager.ToBrush(t.TextMuted),
                    TextTrimming = TextTrimming.CharacterEllipsis
                }
            });
        }
    }

    private void PlanBtn_Click(object sender, RoutedEventArgs e)
    {
        _planMode = !_planMode;
        var t = _app.Theme.Current;
        PlanBtn.Foreground = ThemeManager.ToBrush(_planMode ? t.Primary : t.TextMuted);
    }

    private void SilentBtn_Click(object sender, RoutedEventArgs e)
    {
        _silentMode = !_silentMode;
        UpdateSilentStyle();
    }

    private void UpdateSilentStyle()
    {
        var t = _app.Theme.Current;
        SilentBtn.Background = ThemeManager.ToBrush(_silentMode ? t.SecondarySoft : Core.Theme.RgbColor.Parse("#FFFFFF").WithAlpha(0));
        SilentBtn.Foreground = ThemeManager.ToBrush(_silentMode ? t.SecondarySoftReadable : t.TextMuted);
    }

    private void ModelBtn_Click(object sender, RoutedEventArgs e)
    {
        if (_availableModels.Count == 0) return;
        var menu = new ContextMenu
        {
            Placement = System.Windows.Controls.Primitives.PlacementMode.Top,
            PlacementTarget = ModelBtn,
            MaxHeight = Math.Max(150, ActualHeight * .65),
            MaxWidth = Math.Min(360, ActualWidth - 28),
            FontFamily = _app.Theme.CurrentFont,
            FontSize = _app.Prefs.FontSize,
            Background = ThemeManager.ToBrush(_app.Theme.Current.BgSurface),
            BorderBrush = ThemeManager.ToBrush(_app.Theme.Current.Border)
        };
        foreach (var m in _availableModels)
        {
            var id = Str(m, "id");
            var label = Str(m, "label", id);
            var item = new MenuItem { Header = label, IsCheckable = true, IsChecked = Str(_selectedModel, "id") == id };
            item.Click += (_, _) =>
            {
                _selectedModel = m;
                UpdateModelButtonLabel();
            };
            menu.Items.Add(item);
        }
        menu.Items.Add(new Separator());
        foreach (var effort in new[] { "low", "medium", "high", "xhigh" })
        {
            var effItem = new MenuItem { Header = $"추론 수준: {effort}", IsCheckable = true, IsChecked = _selectedReasoning == effort };
            effItem.Click += (_, _) =>
            {
                _selectedReasoning = effort;
                UpdateModelButtonLabel();
            };
            menu.Items.Add(effItem);
        }
        menu.IsOpen = true;
    }

    private void UpdateModelButtonLabel()
    {
        var name = Str(_selectedModel, "label", Str(_selectedModel, "id", "모델 선택"));
        var eff = string.IsNullOrEmpty(_selectedReasoning) ? "" : $" · {_selectedReasoning}";
        var row = new DockPanel();
        var arrow = AppIcon.Get("dropdown", 16);
        DockPanel.SetDock(arrow, Dock.Right);
        row.Children.Add(arrow);
        row.Children.Add(new TextBlock { Text = name + eff, TextTrimming = TextTrimming.CharacterEllipsis,
            VerticalAlignment = VerticalAlignment.Center });
        ModelBtn.ToolTip = name + eff;
        ModelBtn.Content = row;
    }

    private void NewTopicFab_Click(object sender, RoutedEventArgs e)
    {
        ShowComposer(true);
        PromptBox.Focus();
    }

    private Button MakeChipAction(Brush ink, string text, Action onClick)
    {
        var btn = new Button
        {
            ToolTip = text, Style = (Style)FindResource("ChipButton"), Foreground = ink,
            Width = 32, Height = 32, Margin = new Thickness(3, 0, 0, 0),
            Content = AppIcon.Get(text switch { "원문 복사" => "copy", "다시 보내기" => "reload", _ => "topic_edit" }, 12)
        };
        System.Windows.Automation.AutomationProperties.SetName(btn, text);
        btn.Click += (_, _) => onClick();
        return btn;
    }

    private static List<string> ExtractStoredWorkHistory(JsonObject turn)
    {
        var list = new List<string>();
        foreach (var item in turn["work_history"] is JsonObject history ? Rows(history, "items") : Rows(turn, "work_history"))
        {
            var summary = Str(item, "summary", Str(item, "title", Str(item, "label")));
            if (!string.IsNullOrEmpty(summary)) list.Add(summary + (Str(item,"status") is { Length: >0 } status ? " · " + status : ""));
        }
        return list;
    }

    internal static string MessageDate(string iso) => DateTimeOffset.TryParse(iso, out var dto)
        ? dto.ToOffset(TimeSpan.FromHours(9)).ToString("yyyy. MM.dd HH:mm", System.Globalization.CultureInfo.InvariantCulture) : "";

    private static string FormatShortTime(string iso)
    {
        if (DateTimeOffset.TryParse(iso, out var dto))
            return dto.ToLocalTime().ToString("HH:mm");
        return iso;
    }

    private void SetComposerStatus(string text)
    {
        ComposerStatus.Text = text;
        ComposerStatus.Visibility = string.IsNullOrWhiteSpace(text) ? Visibility.Collapsed : Visibility.Visible;
    }

    private void ScrollToBottom()
    {
        Dispatcher.InvokeAsync(() =>
        {
            if (_htmlCards.Values.Any(card => card.Editing)) return;
            if (TranscriptHost.IsKeyboardFocusWithin && Keyboard.FocusedElement is TextBox { IsReadOnly: false }) return;
            if (_answers.Values.Any(a => a.IsMouseCaptureWithin || (a.IsKeyboardFocusWithin && !a.Selection.IsEmpty))) return;
            _followingEnd = true;
            ChatScroll.ScrollToEnd();
            Dispatcher.InvokeAsync(() => _followingEnd = false, DispatcherPriority.ContextIdle);
        }, DispatcherPriority.Loaded);
    }

    private void StopAllStreams()
    {
        foreach (var cts in _activeStreams.Values.ToArray())
        {
            try { cts.Cancel(); } catch { }
        }
        _activeStreams.Clear();
        _streamPartials.Clear();
    }

    private void DisposeCards(bool keepHtml = false)
    {
        _answers.Clear();
        _progressViews.Clear();
        _liveJobViews.Clear();
        _sizedItems.Clear();
        _headers.Clear();
        if (!keepHtml)
        {
            foreach (var card in _htmlCards.Values) card.Dispose();
            _htmlCards.Clear();
        }
        foreach (var d in _disposableCards)
        {
            try { d.Dispose(); } catch { }
        }
        _disposableCards.Clear();
    }

    private string? PromptInputDialog(string title, string description, string initial)
    {
        var t = _app.Theme.Current;
        string? result = null;
        var panel = new StackPanel();
        var win = MaruiDialog.Create(Window.GetWindow(this), title, panel, out var row, 400);
        panel.Children.Add(new TextBlock { Text = description, Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0, 0, 0, 8), TextWrapping = TextWrapping.Wrap });
        var tb = new TextBox { Text = initial, Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 0, 0, 12) };
        var cancel = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var ok = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        cancel.Click += (_, _) => win.Close();
        ok.Click += (_, _) => { result = tb.Text; win.Close(); };
        row.Children.Add(cancel);
        row.Children.Add(ok);
        panel.Children.Add(tb);
        ok.IsDefault = true;
        win.Loaded += (_,_) => { tb.Focus(); tb.SelectAll(); };
        win.ShowDialog();
        return result;
    }
}
