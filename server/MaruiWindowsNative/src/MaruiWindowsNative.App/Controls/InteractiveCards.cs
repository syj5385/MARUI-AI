using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using MaruiWindowsNative.App.Platform;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

/// <summary>
/// Interactive approval card (tool execution, package install, time extension).
/// </summary>
public sealed class ApprovalCardControl : Border
{
    public ApprovalCardControl(
        GatewayClient gateway,
        ThemeManager theme,
        string sessionId,
        JsonObject turn,
        JsonObject approval,
        Action<string> notify,
        Action refreshTurn)
    {
        var t = theme.Current;
        CornerRadius = new CornerRadius(16);
        BorderBrush = ThemeManager.ToBrush(t.Border);
        BorderThickness = new Thickness(1);
        Background = Brushes.Transparent;
        Padding = new Thickness(14);
        Margin = new Thickness(0, 6, 0, 8);

        var stack = new StackPanel();
        var title = Str(approval, "title", Str(approval, "kind") == "time_extension" ? "작업 시간 연장" : "실행 승인 필요");
        var summary = Str(approval, "details", Str(approval, "summary", Str(approval, "message", "권한 확인이 필요합니다.")));
        var status = Str(approval, "status", "pending");

        stack.Children.Add(new TextBlock
        {
            Text = title, TextWrapping = TextWrapping.Wrap,
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            FontSize = theme.Prefs.FontSize * 1.02
        });
        stack.Children.Add(new TextBlock
        {
            Text = summary,
            TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = theme.Prefs.FontSize * 0.9,
            Margin = new Thickness(0, 6, 0, 10)
        });

        if (status == "pending")
        {
            var actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
            var source = Child(turn, "approval_turn");
            var sid = Str(source, "session_id", sessionId);
            var turnId = Str(source, "turn_id", Str(turn, "turn_id"));
            var approvalId = Str(approval, "id", Str(approval, "approval_id"));
            var path = $"{GatewayClient.SessionsPath}/{sid}/turns/{turnId}/approvals/{approvalId}";
            async Task Decide(string decision, JsonObject? fields = null)
            {
                if (!actions.IsEnabled) return;
                actions.IsEnabled = false;
                try
                {
                    var request = fields ?? new JsonObject();
                    request["decision"] = decision;
                    await gateway.PostAsync(path, request);
                    notify("승인 응답을 전달했습니다.");
                    refreshTurn();
                }
                catch (Exception ex)
                {
                    notify("승인 결과를 확인하지 못했습니다. 대화를 다시 열어 확인하세요. " + ex.Message);
                }
            }
            bool time = Str(approval, "scope") == "time_extension";
            bool vault = approval["vault_review"] is JsonObject;
            var details = new Expander { Header = "기술 정보", Foreground = ThemeManager.ToBrush(t.TextMuted),
                Content = new TextBlock { Text = approval.ToString(), TextWrapping = TextWrapping.Wrap } };
            stack.Children.Add(details);
            actions.Children.Add(MakePlainAction(time ? "종료" : "거절", t.Danger, () => _ = Decide("deny")));
            void Offer(string label, string decision) =>
                actions.Children.Add(MakePlainAction(label, t.Primary, () => _ = Decide(decision)));
            if (time) Offer("10분 연장", "extend_time");
            else if (vault) Offer("재승인하고 계속", "vault_renew");
            else if (approval["execution"] is JsonObject execution)
            {
                bool temporary = Bool(approval, "temporary_secret") || approval["temporary_secret"] is JsonObject;
                bool vaultAuto = !temporary && Bool(approval, "vault_auto_available");
                bool toolAuto = !temporary && (!Bool(approval, "vault_confirmation") || Str(execution,"mode") != "auto");
                if (toolAuto || vaultAuto)
                {
                    var hint = toolAuto ? "도구 자동 승인은 이 키의 일반 대화에서 같은 버전의 도구 실행에 적용됩니다. " : "";
                    hint += vaultAuto ? "비밀값 자동 승인은 이 도구와 대상에 연결된 계정에 별도로 적용됩니다." :
                        "비밀값 사용 승인은 별도입니다.";
                    stack.Children.Add(new TextBlock { Text = hint, TextWrapping = TextWrapping.Wrap,
                        Foreground = ThemeManager.ToBrush(t.TextMuted), Margin = new Thickness(0,6,0,6) });
                }
                Offer("이번만 허용", "allow");
                if (toolAuto) Offer(vaultAuto ? "도구 자동 승인" : "자동 승인", "tool_auto");
                if (vaultAuto) Offer("비밀값 자동 승인", "vault_auto");
            }
            else if (approval["collision"] is JsonObject collision)
            {
                var name = new TextBox { MaxLength = 48, ToolTip = "새 도구 이름" };
                stack.Children.Add(name);
                actions.Children.Add(MakePlainAction("새 이름으로 설치", t.Primary, () =>
                {
                    if (System.Text.RegularExpressions.Regex.IsMatch(name.Text.Trim(), "^[a-z][a-z0-9_]{0,47}$"))
                        _ = Decide("rename", Obj("name", name.Text.Trim()));
                    else notify("영문 소문자로 시작하는 소문자·숫자·밑줄 1~48자를 입력하세요.");
                }));
                if (Bool(collision, "replace"))
                    actions.Children.Add(MakePlainAction("기존 스킬 교체 후 설치", t.Danger, () =>
                    {
                        if (MaruiDialog.Show("기존 스킬을 교체할까요?", "교체", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                            _ = Decide("replace");
                    }));
            }
            else if (approval["skill_choices"] is JsonArray)
            {
                var selected = new HashSet<string>();
                foreach (var item in Rows(approval, "skill_choices"))
                {
                    var id = Str(item, "id");
                    var check = new CheckBox { Content = Str(item, "name"), Style = (Style)FindResource("ToggleSwitchStyle") };
                    check.Click += (_, _) => { if (check.IsChecked == true) selected.Add(id); else selected.Remove(id); };
                    stack.Children.Add(check);
                }
                actions.Children.Add(MakePlainAction(Bool(approval, "sdk_expansion") ? "선택한 스킬 수정 및 이후 실행 허용" : "선택한 스킬 수정 허용", t.Primary, () =>
                {
                    if (selected.Count == 0) notify("수정을 허용할 스킬을 선택하세요.");
                    else _ = Decide("skill_choices", Obj("skills", selected.ToArray()));
                }));
            }
            else
            {
                if (!Bool(approval, "temporary_secret") && approval["temporary_secret"] is not JsonObject)
                {
                    if (Bool(approval, "repeat_read")) Offer("이번 요청에서 같은 조회 계속 허용", "read_turn");
                    if (!Bool(approval, "single_use") && Str(approval, "scope") is not ("general" or "general_other"))
                        Offer("이번 요청에서 계속 허용", "allow_turn");
                }
                Offer(approval["packages"] is not null ? "전체 설치 승인" :
                    Bool(approval, "sdk_expansion") ? "수정 및 이후 실행 허용" : approval["skill_edit"] is not null ?
                    "이 세션에서 수정 허용" : "이번만 허용", "allow");
            }
            stack.Children.Add(actions);
        }
        else
        {
            stack.Children.Add(new TextBlock
            {
                Text = status switch
                {
                    "approved" => "승인됨",
                    "denied" or "rejected" => "거절됨",
                    "expired" => "만료됨",
                    _ => status
                },
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                FontSize = theme.Prefs.FontSize * 0.85
            });
        }

        Child = stack;
    }

    private static Button MakePlainAction(string text, Core.Theme.RgbColor color, Action onClick)
    {
        var btn = new Button
        {
            Content = text,
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            Foreground = ThemeManager.ToBrush(color),
            Margin = new Thickness(6, 0, 0, 0)
        };
        btn.Click += (_, _) => onClick();
        return btn;
    }
}

/// <summary>
/// Inline clarification form (user picks options and/or enters comment, submits only on button click).
/// </summary>
public sealed class ClarificationControl : Border
{
    public ClarificationControl(
        JsonObject clarification,
        Func<string, Task> submitReply)
    {
        CornerRadius = new CornerRadius(14);
        SetResourceReference(BorderBrushProperty, "BorderBrush");
        BorderThickness = new Thickness(1);
        SetResourceReference(BackgroundProperty, "BgSurfaceBrush");
        Padding = new Thickness(12);
        Margin = new Thickness(0, 6, 0, 8);

        var stack = new StackPanel();
        var question = Str(clarification, "question", "추가 확인이 필요합니다.");
        var heading = new TextBlock
        {
            Text = question,
            FontWeight = FontWeights.SemiBold,
            TextWrapping = TextWrapping.Wrap,
            Margin = new Thickness(0, 0, 0, 8)
        };
        heading.SetResourceReference(TextBlock.ForegroundProperty, "TextMainBrush");
        stack.Children.Add(heading);

        var checkBoxes = new List<CheckBox>();
        foreach (var opt in Strings(clarification, "options"))
        {
            var cb = new CheckBox
            {
                Content = opt,
                Style = (Style)Application.Current.FindResource("ClarificationChoice"),
                Margin = new Thickness(0, 2, 0, 4)
            };
            checkBoxes.Add(cb);
            stack.Children.Add(cb);
        }

        var commentBox = new TextBox
        {
            Margin = new Thickness(0, 6, 0, 8),
            Padding = new Thickness(8, 6, 8, 6),
            AcceptsReturn = false
        };
        var label = new Label { Content = "추가 의견", Target = commentBox };
        label.SetResourceReference(Label.ForegroundProperty, "TextMutedBrush");
        stack.Children.Add(label);
        stack.Children.Add(commentBox);

        var sendBtn = new Button
        {
            Content = "답변 보내기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Right
        };
        void Update() => sendBtn.IsEnabled = checkBoxes.Any(c => c.IsChecked == true)
            || !string.IsNullOrWhiteSpace(commentBox.Text);
        foreach (var option in checkBoxes)
        {
            option.Checked += (_, _) => Update();
            option.Unchecked += (_, _) => Update();
        }
        commentBox.TextChanged += (_, _) => Update();
        Update();
        sendBtn.Click += async (_, _) =>
        {
            var picked = checkBoxes.Where(c => c.IsChecked == true).Select(c => c.Content?.ToString() ?? "").Where(s => s.Length > 0).ToList();
            var comment = commentBox.Text.Trim();
            if (picked.Count == 0 && string.IsNullOrEmpty(comment)) return;
            var answer = string.Join("\n", picked);
            if (comment.Length > 0) answer += (picked.Count > 0 ? "\n\n추가 의견: " : "") + comment;
            IsEnabled = false;
            try { await submitReply(answer); }
            finally { IsEnabled = true; }
        };
        stack.Children.Add(sendBtn);
        Child = stack;
    }
}

/// <summary>
/// In-chat schedule card (pause/resume, run now, notification toggle, delete).
/// </summary>
public sealed class ScheduleCardControl : Border
{
    public ScheduleCardControl(
        GatewayClient gateway,
        ThemeManager theme,
        string sessionId,
        JsonObject schedule,
        Action<string> notify,
        Action refresh, bool showNotificationAction = true)
    {
        var t = theme.Current;
        CornerRadius = new CornerRadius(14);
        BorderBrush = ThemeManager.ToBrush(t.Border);
        BorderThickness = new Thickness(1);
        Background = ThemeManager.ToBrush(t.BgSurface);
        Padding = new Thickness(12);
        Margin = new Thickness(0, 6, 0, 6);

        var id = Str(schedule, "id", Str(schedule, "schedule_id"));
        var name = Str(schedule, "name", Str(schedule, "title", "예약 작업"));
        var summary = Str(schedule, "repeat_label") + " · " + Str(schedule, "content", Str(schedule, "summary"));
        var paused = Bool(schedule, "paused") || Str(schedule, "status") == "paused";
        var notifyOn = Bool(schedule, "notify", true);

        var stack = new StackPanel();
        stack.Children.Add(new TextBlock
        {
            Text = $"⏰ {name}",
            FontWeight = FontWeights.SemiBold,
            Foreground = ThemeManager.ToBrush(t.TextMain)
        });
        if (!string.IsNullOrWhiteSpace(summary))
        {
            stack.Children.Add(new TextBlock
            {
                Text = summary,
                TextWrapping = TextWrapping.Wrap,
                Foreground = ThemeManager.ToBrush(t.TextMuted),
                FontSize = theme.Prefs.FontSize * 0.86,
                Margin = new Thickness(0, 4, 0, 8)
            });
        }

        var actions = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
        void AddAction(string label, Core.Theme.RgbColor color, Func<Task> op)
        {
            var b = new Button
            {
                Content = label,
                Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
                Foreground = ThemeManager.ToBrush(color),
                FontSize = Math.Max(11.5, theme.Prefs.FontSize * 0.82)
            };
            b.Click += async (_, _) =>
            {
                if (label is "지금 실행" or "재개" or "일시정지" &&
                    MaruiDialog.Show(name + " · " + label + "할까요?", "확인", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                actions.IsEnabled = false;
                try { await op(); refresh(); }
                catch (Exception ex) { notify("요청 실패: " + ex.Message); }
                finally { actions.IsEnabled = true; }
            };
            actions.Children.Add(b);
        }

        if (showNotificationAction) AddAction(notifyOn ? "알림: 받기" : "알림: 끄기", t.TextMuted, async () =>
        {
            await gateway.PutAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}/notification", Obj("notify", !notifyOn));
            notify(!notifyOn ? "예약 결과 알림을 켰습니다." : "예약 결과 알림을 껐습니다.");
        });
        AddAction(paused ? "재개" : "일시정지", t.Primary, async () =>
        {
            await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}/{(paused ? "resume" : "pause")}");
            notify(paused ? "예약을 재개했습니다." : "예약을 일시정지했습니다.");
        });
        AddAction("지금 실행", t.Primary, async () =>
        {
            await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}/run", null, Uid());
            notify("실행을 요청했습니다. 자명종에서 결과를 확인하세요.");
        });
        AddAction("삭제", t.Danger, async () =>
        {
            if (MaruiDialog.Show("이 예약을 삭제할까요?", "예약 삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
            {
                await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}/delete");
                notify("예약을 삭제했습니다.");
            }
        });

        stack.Children.Add(actions);
        Child = stack;
    }
}

/// <summary>
/// Segmented circular ring chart for Tool Runner slot occupancy (mirrors Android SlotRing.java).
/// </summary>
public sealed class SlotRingControl : FrameworkElement
{
    private readonly ThemeManager _theme;
    private int _used;
    private int _total = 1;

    public SlotRingControl(ThemeManager theme, int used, int total)
    {
        _theme = theme;
        _used = Math.Max(0, used);
        _total = Math.Max(1, total);
        MaxWidth = 180;
        Height = 156;
    }

    public void UpdateSlots(int used, int total)
    {
        _used = Math.Max(0, used);
        _total = Math.Max(1, total);
        System.Windows.Automation.AutomationProperties.SetName(this, $"공용 슬롯 {_total}개 중 {_used}개 사용 중");
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        var t = _theme.Current;
        double cx = ActualWidth / 2;
        double cy = ActualHeight / 2;
        double size = Math.Min(ActualWidth, ActualHeight);
        if (size < 24) return;
        double stroke = size * .165;
        double r = (size - stroke) / 2;
        var track = new Pen(ThemeManager.ToBrush(t.Border), stroke);
        var fill = new Pen(ThemeManager.ToBrush(t.Primary), stroke);
        int count = Math.Min(720, _total);
        double slice = 360d / count, gap = Math.Min(1.5, slice * .2);
        Point At(double degrees)
        {
            double rad = degrees * Math.PI / 180;
            return new Point(cx + r * Math.Cos(rad), cy + r * Math.Sin(rad));
        }
        for (int i = 0; i < count; i++)
        {
            double start = -90 + slice * i;
            var geom = new StreamGeometry();
            using (var ctx = geom.Open())
            {
                ctx.BeginFigure(At(start + gap), false, false);
                ctx.ArcTo(At(start + slice), new Size(r, r), 0, slice - gap > 180, SweepDirection.Clockwise, true, false);
            }
            dc.DrawGeometry(null, (double)i / count < (double)_used / _total ? fill : track, geom);
        }

        var ft = new FormattedText(
            $"{_used} / {_total}\n사용 중",
            System.Globalization.CultureInfo.CurrentCulture,
            FlowDirection.LeftToRight,
            new Typeface(_theme.CurrentFont, FontStyles.Normal, FontWeights.Bold, FontStretches.Normal),
            16,
            ThemeManager.ToBrush(t.TextMain),
            VisualTreeHelper.GetDpi(this).PixelsPerDip);
        ft.TextAlignment = TextAlignment.Center;
        if (ft.Width > size * .58) ft.SetFontSize(16 * size * .58 / ft.Width);
        dc.DrawText(ft, new Point(cx, cy - ft.Height / 2));
    }
}
