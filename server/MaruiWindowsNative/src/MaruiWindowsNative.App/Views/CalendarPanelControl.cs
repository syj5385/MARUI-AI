using MaruiWindowsNative.App.Controls;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using MaruiWindowsNative.Core.Theme;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed class CalendarPanelControl : Border
{
    private readonly App _app;
    private readonly TextBlock _monthTitle;
    private readonly Grid _daysGrid;
    private readonly TextBlock _agendaDate;
    private readonly StackPanel _agendaHost;
    private readonly TextBlock _statusText;
    private readonly CheckBox _personalFilter;
    private readonly CheckBox _toolsFilter;
    private readonly DispatcherTimer _refreshTimer;

    private DateTime _currentMonth = new(DateTime.Today.Year, DateTime.Today.Month, 1);
    private DateTime _selectedDate = DateTime.Today;
    private List<JsonObject> _events = new();

    public event Action? CloseRequested;
    public event Action<string>? ScheduleRequested;
    public event Action<string>? OpenSessionRequested;

    public CalendarPanelControl(App app)
    {
        _app = app;
        Width = PaneLayout.CalendarWidth;
        BorderThickness = new Thickness(1, 0, 0, 0);

        var dock = new DockPanel { Margin = new Thickness(14) };

        // Header
        var topBar = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        var closeBtn = new Button { Content = AppIcon.Get("close"), ToolTip = "닫기", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle") };
        closeBtn.Click += (_, _) => CloseRequested?.Invoke();
        var addBtn = new Button { Content = AppIcon.Get("add"), ToolTip = "개인 일정 추가", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle") };
        addBtn.ToolTip = "추가";
        addBtn.Click += (_, _) =>
        {
            var list = new StackPanel();
            var close = Inline("추가", list, out var buttons);
            list.Children.Add(MaruiDialog.Button("개인 일정 추가", () => { close(); EditEvent(null, "all"); }));
            list.Children.Add(MaruiDialog.Button("도구 실행 예약", () =>
            {
                close();
                ScheduleRequested?.Invoke(_selectedDate.ToString("yyyy-MM-dd") + "T09:00");
            }));
            buttons.Children.Add(MaruiDialog.Button("취소", close));

        };
        DockPanel.SetDock(closeBtn, Dock.Right);
        DockPanel.SetDock(addBtn, Dock.Right);
        topBar.Children.Add(closeBtn);
        topBar.Children.Add(addBtn);
        topBar.Children.Add(new TextBlock { Text = "캘린더", FontSize = 16, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center });
        DockPanel.SetDock(topBar, Dock.Top);
        dock.Children.Add(topBar);

        var scrollBody = new StackPanel();

        // Month navigation
        var navRow = new DockPanel { Margin = new Thickness(0, 0, 0, 8) };
        var prevBtn = new Button { Content = "‹", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"), Width = 32, Height = 32 };
        var nextBtn = new Button { Content = "›", Style = (Style)Application.Current.FindResource("PlainIconButtonStyle"), Width = 32, Height = 32 };
        var todayBtn = new Button { Content = "오늘", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        todayBtn.SetResourceReference(Control.ForegroundProperty, "ApprovalActionBrush");
        _monthTitle = new TextBlock { FontWeight = FontWeights.Bold, FontSize = 14.5, VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };

        prevBtn.Click += (_, _) => { _currentMonth = _currentMonth.AddMonths(-1); _ = LoadMonthAsync(); };
        nextBtn.Click += (_, _) => { _currentMonth = _currentMonth.AddMonths(1); _ = LoadMonthAsync(); };
        todayBtn.Click += (_, _) => { _currentMonth = new DateTime(DateTime.Today.Year, DateTime.Today.Month, 1); _selectedDate = DateTime.Today; _ = LoadMonthAsync(); };

        DockPanel.SetDock(prevBtn, Dock.Left);
        DockPanel.SetDock(todayBtn, Dock.Right);
        DockPanel.SetDock(nextBtn, Dock.Right);
        navRow.Children.Add(prevBtn);
        navRow.Children.Add(todayBtn);
        navRow.Children.Add(nextBtn);
        navRow.Children.Add(_monthTitle);
        scrollBody.Children.Add(navRow);

        // Filters (borderless toggle switches matching Android layout)
        var filterRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
        _personalFilter = new CheckBox { Content = "개인 일정", IsChecked = true, Style = (Style)Application.Current.FindResource("ToggleSwitchStyle"), Margin = new Thickness(0, 0, 18, 0) };
        _toolsFilter = new CheckBox { Content = "도구 예약", IsChecked = true, Style = (Style)Application.Current.FindResource("ToggleSwitchStyle") };
        async void SaveFilters(object sender, RoutedEventArgs args)
        {
            filterRow.IsEnabled = false;
            try
            {
                await CalendarRequests.SendAsync(_app.Gateway, Obj("action", "filters", "personal",
                    _personalFilter.IsChecked == true, "tools", _toolsFilter.IsChecked == true));
                await LoadMonthAsync();
            }
            catch (Exception ex)
            {
                if (sender is CheckBox box) box.IsChecked = box.IsChecked != true;
                MaruiDialog.Show("표시 항목 저장 실패: " + ex.Message);
            }
            finally { filterRow.IsEnabled = true; }
        }
        _personalFilter.Click += SaveFilters;
        _toolsFilter.Click += SaveFilters;
        filterRow.Children.Add(_personalFilter);
        filterRow.Children.Add(_toolsFilter);
        scrollBody.Children.Add(filterRow);

        _daysGrid = new Grid { Margin = new Thickness(0, 0, 0, 10) };
        for (int c = 0; c < 7; c++) _daysGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        scrollBody.Children.Add(_daysGrid);

        _statusText = new TextBlock { FontSize = 11.5, Margin = new Thickness(0, 0, 0, 8) };
        scrollBody.Children.Add(_statusText);

        _agendaDate = new TextBlock { FontWeight = FontWeights.Bold, FontSize = 14, Margin = new Thickness(0, 4, 0, 6) };
        scrollBody.Children.Add(_agendaDate);
        _agendaHost = new StackPanel();
        scrollBody.Children.Add(_agendaHost);

        dock.Children.Add(new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = scrollBody });
        Child = dock;

        _refreshTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(10) };
        _refreshTimer.Tick += (_, _) =>
        {
            if (Visibility == Visibility.Visible) _ = LoadMonthAsync(silent: true);
        };
        IsVisibleChanged += (_, _) =>
        {
            if (IsVisible) { _refreshTimer.Start(); _ = LoadMonthAsync(); }
            else _refreshTimer.Stop();
        };

        ApplyTheme();
        _app.Theme.ThemeChanged += () => Dispatcher.InvokeAsync(() => { ApplyTheme(); RenderCalendar(); });
    }

    private void ApplyTheme()
    {
        var t = _app.Theme.Current;
        Background = ThemeManager.ToBrush(t.BgBase);
        BorderBrush = ThemeManager.ToBrush(t.Border);
        _statusText.Foreground = ThemeManager.ToBrush(t.TextMuted);
    }

    private UIElement? _calendar;
    private Action? _cancel;
    public bool DismissEditor()
    {
        if (_cancel == null) return false;
        _cancel();
        return true;
    }

    private Action Inline(string title, UIElement body, out WrapPanel actions, Action? dismiss = null)
    {
        _calendar ??= Child;
        var page = new DockPanel { Margin = new Thickness(14), Focusable = true };
        var label = new TextBlock { Text = title, FontSize = 18, FontWeight = FontWeights.Bold, Margin = new Thickness(0, 6, 0, 12) };
        DockPanel.SetDock(label, Dock.Top); page.Children.Add(label);
        actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
        DockPanel.SetDock(actions, Dock.Bottom); page.Children.Add(actions);
        page.Children.Add(new ScrollViewer { Content = body, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        Child = page;
        page.Focus();
        void Close()
        {
            if (Child != page) return;
            Child = _calendar;
            _cancel = null;
            dismiss?.Invoke();
        }
        _cancel = Close;
        return Close;
    }

    private int _monthRequest;
    public void ResetAccount()
    {
        DismissEditor();
        ++_monthRequest;
        _events.Clear();
        _selectedDate = DateTime.Today;
        _currentMonth = new DateTime(_selectedDate.Year, _selectedDate.Month, 1);
        _agendaHost.Children.Clear();
        _daysGrid.Children.Clear();
        _statusText.Text = "";
    }

    public async Task LoadMonthAsync(bool silent = false)
    {
        var version = ++_monthRequest;
        if (!silent) _statusText.Text = "일정 불러오는 중…";
        _monthTitle.Text = $"{_currentMonth:yyyy년 M월}";
        try
        {
            var month = _currentMonth;
            var res = await CalendarRequests.SendAsync(_app.Gateway, CalendarRequests.List(month));
            if (version != _monthRequest || month != _currentMonth) return;
            _events = Rows(res, "items");
            _personalFilter.IsChecked = Bool(res, "personal", true);
            _toolsFilter.IsChecked = Bool(res, "tools", true);
            if (_selectedDate.Month != month.Month || _selectedDate.Year != month.Year) _selectedDate = month;
            _statusText.Text = "";
            RenderCalendar();
        }
        catch (Exception ex)
        {
            if (version != _monthRequest) return;
            if (!silent) _statusText.Text = "일정 조회 실패: " + ex.Message;
            RenderCalendar();
        }
    }

    private void RenderCalendar()
    {
        var t = _app.Theme.Current;
        _daysGrid.Children.Clear();
        _daysGrid.RowDefinitions.Clear();

        string[] weekDays = { "일", "월", "화", "수", "목", "금", "토" };
        _daysGrid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        for (int c = 0; c < 7; c++)
        {
            var tb = new TextBlock
            {
                Text = weekDays[c],
                HorizontalAlignment = HorizontalAlignment.Center,
                FontSize = 11.5,
                FontWeight = FontWeights.SemiBold,
                Margin = new Thickness(0, 0, 0, 6),
                Foreground = c == 0 ? Brushes.IndianRed : c == 6 ? Brushes.RoyalBlue : ThemeManager.ToBrush(t.TextMuted)
            };
            Grid.SetRow(tb, 0);
            Grid.SetColumn(tb, c);
            _daysGrid.Children.Add(tb);
        }

        int firstDow = (int)_currentMonth.DayOfWeek;
        int daysInMonth = DateTime.DaysInMonth(_currentMonth.Year, _currentMonth.Month);
        int rows = (int)Math.Ceiling((firstDow + daysInMonth) / 7.0);
        for (int r = 0; r < rows; r++)
            _daysGrid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(36) });

        var filtered = FilteredEvents();
        for (int day = 1; day <= daysInMonth; day++)
        {
            int idx = firstDow + day - 1;
            int r = 1 + (idx / 7);
            int c = idx % 7;
            var date = new DateTime(_currentMonth.Year, _currentMonth.Month, day);
            string dateIso = date.ToString("yyyy-MM-dd");
            bool selected = date == _selectedDate;
            bool isToday = date == DateTime.Today;
            var fill = selected ? t.Primary : t.PrimarySoft;
            var ink = ThemeCatalog.ContrastingInk(fill);
            bool hasEvent = filtered.Any(e => CalendarRequests.OnDay(e, dateIso));

            var cell = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            cell.Children.Add(new TextBlock
            {
                Text = day.ToString(),
                HorizontalAlignment = HorizontalAlignment.Center,
                FontWeight = selected || isToday ? FontWeights.Bold : FontWeights.Normal,
                Foreground = selected || isToday
                    ? ThemeManager.ToBrush(ink)
                    : c == 0 ? Brushes.IndianRed : c == 6 ? Brushes.RoyalBlue : ThemeManager.ToBrush(t.TextMain)
            });
            if (hasEvent)
            {
                cell.Children.Add(new Border
                {
                    Width = 5,
                    Height = 5,
                    CornerRadius = new CornerRadius(3),
                    Background = ThemeManager.ToBrush(selected || isToday ? ink : t.Secondary),
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 2, 0, 0)
                });
            }

            var btn = new Button
            {
                Content = cell,
                Style = (Style)FindResource("CalendarDayStyle"),
                Background = selected || isToday ? ThemeManager.ToBrush(fill) : Brushes.Transparent,
                BorderThickness = new Thickness(0),
                Cursor = System.Windows.Input.Cursors.Hand,
                Margin = new Thickness(2)
            };
            btn.Click += (_, _) => { _selectedDate = date; RenderCalendar(); };
            Grid.SetRow(btn, r);
            Grid.SetColumn(btn, c);
            _daysGrid.Children.Add(btn);
        }

        RenderAgenda(filtered);
    }

    private List<JsonObject> FilteredEvents()
    {
        bool showPersonal = _personalFilter.IsChecked == true;
        bool showTools = _toolsFilter.IsChecked == true;
        return _events.Where(e =>
        {
            var kind = Str(e, "kind", "personal");
            bool isTool = kind.Contains("tool", StringComparison.OrdinalIgnoreCase) || kind == "schedule";
            return isTool ? showTools : showPersonal;
        }).ToList();
    }

    private void RenderAgenda(List<JsonObject> filtered)
    {
        var t = _app.Theme.Current;
        string iso = _selectedDate.ToString("yyyy-MM-dd");
        _agendaDate.Text = _selectedDate.ToString("M월 d일 (ddd)");
        _agendaHost.Children.Clear();

        var dayItems = filtered.Where(e => CalendarRequests.OnDay(e, iso)).ToList();
        if (dayItems.Count == 0)
        {
            _agendaHost.Children.Add(new TextBlock
            {
                Text = "등록된 일정이 없습니다.",
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                FontSize = 12.5
            });
            return;
        }

        foreach (var item in dayItems)
        {
            var card = new Border
            {
                CornerRadius = new CornerRadius(12),
                Background = ThemeManager.ToBrush(t.BgSurface),
                BorderBrush = ThemeManager.ToBrush(t.Border),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(10, 8, 10, 8),
                Margin = new Thickness(0, 0, 0, 6)
            };
            var sp = new StackPanel();
            sp.Children.Add(new TextBlock { Text = Str(item, "title", Str(item, "name", "일정")), FontWeight = FontWeights.SemiBold, Foreground = ThemeManager.ToBrush(t.TextMain), TextWrapping = TextWrapping.Wrap });
            var timeStr = Bool(Child(item, "event"), "all_day") ? "하루 종일" : Str(item, "start").Replace("T", " ");
            if (!string.IsNullOrEmpty(timeStr))
                sp.Children.Add(new TextBlock { Text = timeStr, FontSize = 11.5, Foreground = ThemeManager.ToBrush(t.TextMuted) });

            var actions = new WrapPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 4, 0, 0) };
            var sid = Str(item, "session_id");
            if (!string.IsNullOrEmpty(sid))
            {
                var openChat = new Button { Content = "대화 열기", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), FontSize = 11.5 };
                openChat.Click += (_, _) => OpenSessionRequested?.Invoke(sid);
                actions.Children.Add(openChat);
            }
            var eventId = Str(item, "id", Str(item, "event_id"));
            if (!string.IsNullOrEmpty(eventId))
            {
                actions.Children.Add(MaruiDialog.Button("수정", async () =>
                {
                    var scope = await PickScope(item, "수정 범위 선택");
                    if (scope is not null) EditEvent(item, scope);
                }));
                var delBtn = new Button { Content = "삭제", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger), FontSize = 11.5 };
                delBtn.Click += async (_, _) =>
                {
                    var scope = await PickScope(item, "삭제 범위 선택");
                    if (scope is null) return;
                    var range = scope == "one" ? "이번 일정만" : scope == "future" ? "이번 일정과 이후" : "전체 일정";
                    if (MaruiDialog.Show(range + " 삭제할까요?", "일정 삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                    {
                        try
                        {
                            await CalendarRequests.SendAsync(_app.Gateway, Obj("action", "delete", "change", CalendarRequests.Change(item, scope)));
                            await LoadMonthAsync();
                        }
                        catch (Exception ex) { _statusText.Text = ex.Message; }
                    }
                };
                actions.Children.Add(delBtn);
            }
            if (actions.Children.Count > 0) sp.Children.Add(actions);
            card.Child = sp;
            _agendaHost.Children.Add(card);
        }
    }

    private Task<string?> PickScope(JsonObject item, string title)
    {
        if (Str(Child(item, "event"), "repeat") == "once") return Task.FromResult<string?>("all");
        var choice = new TaskCompletionSource<string?>(TaskCreationOptions.RunContinuationsAsynchronously);
        var panel = new StackPanel();
        var close = Inline(title, panel, out var actions, () => choice.TrySetResult(null));
        foreach (var (label, value) in new[] { ("이번 일정만", "one"), ("이번 일정과 이후", "future"), ("전체 일정", "all") })
            panel.Children.Add(MaruiDialog.Button(label, () => { choice.TrySetResult(value); close(); }));
        actions.Children.Add(MaruiDialog.Button("취소", close));
        return choice.Task;
    }

    private void EditEvent(JsonObject? item, string scope)
    {
        var definition = Child(item, "event");
        var form = new StackPanel();
        var close = Inline(item is null ? "개인 일정 추가" : "개인 일정 수정", form, out var actions);
        TextBox Field(string label, string text, int max = 80)
        {
            form.Children.Add(new TextBlock { Text = label, Margin = new Thickness(0, 6, 0, 4) });
            var box = new TextBox { Text = text, MaxLength = max, Padding = new Thickness(8) };
            form.Children.Add(box);
            return box;
        }
        string Time(string key, int hour)
        {
            string value = Str(scope == "all" ? definition : item, key);
            return value.Length >= 16 ? value[..16] : _selectedDate.AddHours(hour).ToString("yyyy-MM-ddTHH:mm");
        }
        var title = Field("제목", Str(definition, "title"), 150);
        var allDay = new CheckBox { Content = "하루 종일", IsChecked = Bool(definition, "all_day"), Style = (Style)FindResource("ToggleSwitchStyle") };
        form.Children.Add(allDay);
        var start = Field("시작 (한국 시간 · YYYY-MM-DDTHH:mm)", Time("start", 9));
        var end = Field("종료 (하루 종일은 다음 날 00:00)", Time("end", 10));
        allDay.Checked += (_, _) =>
        {
            if (!DateTime.TryParse(start.Text, out var date)) return;
            start.Text = date.Date.ToString("yyyy-MM-ddTHH:mm");
            end.Text = date.Date.AddDays(1).ToString("yyyy-MM-ddTHH:mm");
        };
        var repeats = new[] { "once", "daily", "weekdays", "weekly", "monthly", "yearly" };
        var repeat = new ComboBox
        {
            ItemsSource = new[] { "한 번", "매일", "평일", "매주", "매월", "매년" },
            SelectedIndex = scope == "one" ? 0 : Array.IndexOf(repeats, Str(definition, "repeat", "once")),
            IsEnabled = scope != "one"
        };
        form.Children.Add(new TextBlock { Text = "반복" });
        form.Children.Add(repeat);
        var until = Field("반복 종료일 (선택)", scope == "one" ? "" : Str(definition, "until"));
        var reminder = Field("알림 (분 전 · 선택)", Str(definition, "reminder"), 5);
        var location = Field("장소", Str(definition, "location"), 300);
        var notes = Field("메모", Str(definition, "notes"), 4000);
        notes.TextWrapping = TextWrapping.Wrap;
        notes.AcceptsReturn = true;
        notes.MinLines = 2;
        actions.Children.Add(MaruiDialog.Button("취소", close));
        var save = MaruiDialog.Button("저장", async () =>
        {
            actions.IsEnabled = false;
            try
            {
                var value = Obj("title", title.Text, "start", start.Text.Trim(), "end", end.Text.Trim(), "all_day", allDay.IsChecked == true,
                    "repeat", repeats[repeat.SelectedIndex], "location", location.Text, "notes", notes.Text);
                if (repeat.SelectedIndex != 0 && !string.IsNullOrWhiteSpace(until.Text)) value["until"] = until.Text.Trim();
                if (!string.IsNullOrWhiteSpace(reminder.Text)) value["reminder"] = int.Parse(reminder.Text);
                var body = Obj("action", item is null ? "create" : "update", "event", value);
                if (item is not null) body["change"] = CalendarRequests.Change(item, scope);
                var result = await _app.Gateway.PostAsync(GatewayClient.CalendarPath, body);
                if (Bool(result, "overlap"))
                {
                    if (MaruiDialog.Show(Str(result, "error") + " 그래도 저장할까요?", "일정 중복", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                    body["allow_overlap"] = true;
                    result = await CalendarRequests.SendAsync(_app.Gateway, body);
                }
                if (Str(result, "event_id").Length == 0) throw new InvalidOperationException(Str(result, "error", "저장 결과를 확인하세요."));
                if (DateTime.TryParse(start.Text, out var selected))
                {
                    _selectedDate = selected.Date;
                    _currentMonth = new DateTime(selected.Year, selected.Month, 1);
                }
                close();
                await LoadMonthAsync();
            }
            catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
            finally { actions.IsEnabled = true; }
        });
        actions.Children.Add(save);

    }
}
