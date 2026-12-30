using MaruiWindowsNative.App.Controls;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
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
        addBtn.Click += (_, _) => OpenAddEventDialog();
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
        _personalFilter.Click += (_, _) => RenderCalendar();
        _toolsFilter.Click += (_, _) => RenderCalendar();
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

    public async Task LoadMonthAsync(bool silent = false)
    {
        if (!silent) _statusText.Text = "일정 불러오는 중…";
        _monthTitle.Text = $"{_currentMonth:yyyy년 M월}";
        try
        {
            var month = _currentMonth;
            var res = await CalendarRequests.SendAsync(_app.Gateway, CalendarRequests.List(month));
            if (month != _currentMonth) return;
            _events = Rows(res, "items");
            _personalFilter.IsChecked = Bool(res, "personal", true);
            _toolsFilter.IsChecked = Bool(res, "tools", true);
            if (_selectedDate.Month != month.Month || _selectedDate.Year != month.Year) _selectedDate = month;
            _statusText.Text = "";
            RenderCalendar();
        }
        catch (Exception ex)
        {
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
            bool hasEvent = filtered.Any(e => CalendarRequests.OnDay(e, dateIso));

            var cell = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
            cell.Children.Add(new TextBlock
            {
                Text = day.ToString(),
                HorizontalAlignment = HorizontalAlignment.Center,
                FontWeight = selected || isToday ? FontWeights.Bold : FontWeights.Normal,
                Foreground = selected
                    ? ThemeManager.ToBrush(t.PrimaryContrast)
                    : c == 0 ? Brushes.IndianRed : c == 6 ? Brushes.RoyalBlue : ThemeManager.ToBrush(t.TextMain)
            });
            if (hasEvent)
            {
                cell.Children.Add(new Border
                {
                    Width = 5,
                    Height = 5,
                    CornerRadius = new CornerRadius(3),
                    Background = ThemeManager.ToBrush(selected ? t.PrimaryContrast : t.Secondary),
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 2, 0, 0)
                });
            }

            var btn = new Button
            {
                Content = cell,
                Background = selected ? ThemeManager.ToBrush(t.Primary) : isToday ? ThemeManager.ToBrush(t.PrimarySoft) : Brushes.Transparent,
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

            var actions = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 4, 0, 0) };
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
                var delBtn = new Button { Content = "삭제", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"), Foreground = ThemeManager.ToBrush(t.Danger), FontSize = 11.5 };
                delBtn.Click += async (_, _) =>
                {
                    if (MaruiDialog.Show("선택한 회차만 삭제할까요?", "일정 삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                    {
                        try
                        {
                            await CalendarRequests.SendAsync(_app.Gateway, Obj("action", "delete", "change", CalendarRequests.Change(item, "one")));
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

    private void OpenAddEventDialog()
    {
        var t = _app.Theme.Current;
        var win = new Window
        {
            Title = "개인 일정 추가",
            Width = 380,
            SizeToContent = SizeToContent.Height,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Window.GetWindow(this),
            Background = ThemeManager.ToBrush(t.BgBase)
        };
        var sp = new StackPanel { Margin = new Thickness(16) };
        var titleBox = new TextBox { Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8) };
        var dateBox = new TextBox { Text = _selectedDate.ToString("yyyy-MM-dd"), Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8) };
        var timeBox = new TextBox { Text = "09:00", Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 8) };
        var memoBox = new TextBox { Padding = new Thickness(8, 6, 8, 6), Margin = new Thickness(0, 2, 0, 12), AcceptsReturn = true, Height = 64 };

        sp.Children.Add(new TextBlock { Text = "제목", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        sp.Children.Add(titleBox);
        sp.Children.Add(new TextBlock { Text = "날짜 (YYYY-MM-DD)", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        sp.Children.Add(dateBox);
        sp.Children.Add(new TextBlock { Text = "시작 시각 (HH:mm) · 1시간", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        sp.Children.Add(timeBox);
        sp.Children.Add(new TextBlock { Text = "메모", FontSize = 12, Foreground = ThemeManager.ToBrush(t.TextMuted) });
        sp.Children.Add(memoBox);

        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var cancel = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var save = new Button { Content = "저장", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        cancel.Click += (_, _) => win.Close();
        save.Click += async (_, _) =>
        {
            if (string.IsNullOrWhiteSpace(titleBox.Text)) return;
            try
            {
                var start = DateTime.ParseExact(dateBox.Text.Trim() + "T" + timeBox.Text.Trim(), "yyyy-MM-ddTHH:mm", System.Globalization.CultureInfo.InvariantCulture);
                await CalendarRequests.SendAsync(_app.Gateway, Obj("action", "create", "event",
                    Obj("title", titleBox.Text.Trim(), "start", start.ToString("yyyy-MM-ddTHH:mm"),
                        "end", start.AddHours(1).ToString("yyyy-MM-ddTHH:mm"), "notes", memoBox.Text.Trim())));
                win.Close();
                await LoadMonthAsync();
            }
            catch (Exception ex) { MaruiDialog.Show("저장 실패: " + ex.Message); }
        };
        row.Children.Add(cancel);
        row.Children.Add(save);
        sp.Children.Add(row);
        win.Content = sp;
        win.ShowDialog();
    }
}
