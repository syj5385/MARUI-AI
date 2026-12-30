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
        var summary = Str(approval, "summary", Str(approval, "message", "권한 확인이 필요합니다."));
        var status = Str(approval, "status", "pending");

        stack.Children.Add(new TextBlock
        {
            Text = title,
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
            var kind = Str(approval, "kind");
            var turnId = Str(turn, "turn_id");
            var approvalId = Str(approval, "approval_id", Str(approval, "id"));
            var nonce = Str(approval, "nonce");

            async Task SendDecision(string decision, string? endpointOverride = null)
            {
                try
                {
                    var path = endpointOverride ?? $"{GatewayClient.SessionsPath}/{sessionId}/turns/{turnId}/approval";
                    var body = Obj("approval_id", approvalId, "decision", decision);
                    if (!string.IsNullOrEmpty(nonce))
                        await gateway.ConsentAsync(path, body, nonce, decision);
                    else
                        await gateway.PostAsync(path, body);
                    notify("승인 응답을 전달했습니다.");
                    refreshTurn();
                }
                catch (Exception ex)
                {
                    notify("처리 실패: " + ex.Message);
                }
            }

            if (kind == "time_extension")
            {
                actions.Children.Add(MakePlainAction("종료", t.Danger, () => _ = SendDecision("stop")));
                actions.Children.Add(MakePlainAction("10분 연장", t.Primary, () => _ = SendDecision("extend")));
            }
            else
            {
                actions.Children.Add(MakePlainAction("거절", t.Danger, () => _ = SendDecision("deny")));
                actions.Children.Add(MakePlainAction("이번만 허용", t.Primary, () => _ = SendDecision("approve_once")));
                actions.Children.Add(MakePlainAction("자동 승인", t.Primary, () => _ = SendDecision("approve_always")));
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
/// Inline Vault Secure Input card with automatic Win32 screen-capture protection (WDA_EXCLUDEFROMCAPTURE).
/// </summary>
public sealed class SecureInputControl : Border
{
    private Window? _protectedWindow;

    public SecureInputControl(
        GatewayClient gateway,
        ThemeManager theme,
        string sessionId,
        string turnId,
        JsonObject secureRequest,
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
        stack.Children.Add(new TextBlock
        {
            Text = "🔒 보안 입력 (화면 캡처 자동 차단)",
            FontWeight = FontWeights.Bold,
            Foreground = ThemeManager.ToBrush(t.TextMain)
        });
        stack.Children.Add(new TextBlock
        {
            Text = $"도구: {Str(secureRequest, "tool_name", Str(secureRequest, "tool"))} · 대상: {Str(secureRequest, "target_id", "-")}",
            Foreground = ThemeManager.ToBrush(t.TextMuted),
            FontSize = theme.Prefs.FontSize * 0.85,
            Margin = new Thickness(0, 4, 0, 8)
        });

        var formPanel = new StackPanel { Visibility = Visibility.Collapsed };
        var aliasBox = new TextBox { Margin = new Thickness(0, 4, 0, 6), Padding = new Thickness(8, 6, 8, 6) };
        var secretBox = new PasswordBox { Margin = new Thickness(0, 4, 0, 6), Padding = new Thickness(8, 6, 8, 6) };
        var policyCombo = new ComboBox { Margin = new Thickness(0, 4, 0, 8) };
        policyCombo.Items.Add("수동 승인 (기본)");
        policyCombo.Items.Add("조건부 자동 승인");
        policyCombo.Items.Add("자동 승인");
        policyCombo.SelectedIndex = 0;

        formPanel.Children.Add(new TextBlock { Text = "계정 별칭", Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12 });
        formPanel.Children.Add(aliasBox);
        formPanel.Children.Add(new TextBlock { Text = "비밀값", Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12 });
        formPanel.Children.Add(secretBox);
        formPanel.Children.Add(new TextBlock { Text = "사용 승인 방식", Foreground = ThemeManager.ToBrush(t.TextMuted), FontSize = 12 });
        formPanel.Children.Add(policyCombo);

        var openBtn = new Button
        {
            Content = "보안 입력 열기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Left
        };

        var actionsRow = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var cancelBtn = new Button { Content = "취소", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        var submitBtn = new Button { Content = "저장 및 전달", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
        actionsRow.Children.Add(cancelBtn);
        actionsRow.Children.Add(submitBtn);
        formPanel.Children.Add(actionsRow);

        openBtn.Click += (_, _) =>
        {
            formPanel.Visibility = Visibility.Visible;
            openBtn.Visibility = Visibility.Collapsed;
            var owner = Window.GetWindow(this);
            if (owner is not null && _protectedWindow is null)
            {
                _protectedWindow = owner;
                CaptureGuard.Protect(owner);
            }
        };

        void ReleaseGuardAndClear()
        {
            aliasBox.Clear();
            secretBox.Clear();
            if (_protectedWindow is not null)
            {
                CaptureGuard.Release(_protectedWindow);
                _protectedWindow = null;
            }
        }

        cancelBtn.Click += (_, _) =>
        {
            ReleaseGuardAndClear();
            formPanel.Visibility = Visibility.Collapsed;
            openBtn.Visibility = Visibility.Visible;
        };

        submitBtn.Click += async (_, _) =>
        {
            if (string.IsNullOrWhiteSpace(secretBox.Password))
            {
                notify("비밀값을 입력하세요.");
                return;
            }
            try
            {
                string approvalMode = policyCombo.SelectedIndex switch
                {
                    1 => "conditional",
                    2 => "auto",
                    _ => "manual"
                };
                var payload = Obj(
                    "request_id", Str(secureRequest, "request_id", Str(secureRequest, "id")),
                    "alias", aliasBox.Text.Trim(),
                    "secret", secretBox.Password,
                    "approval_mode", approvalMode);
                await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sessionId}/turns/{turnId}/secure-input", payload);
                ReleaseGuardAndClear();
                notify("보안 입력을 전달했습니다.");
                refreshTurn();
            }
            catch (Exception ex)
            {
                notify("보안 입력 실패: " + ex.Message);
            }
        };

        Unloaded += (_, _) => ReleaseGuardAndClear();

        stack.Children.Add(openBtn);
        stack.Children.Add(formPanel);
        Child = stack;
    }
}

/// <summary>
/// Inline clarification form (user picks options and/or enters comment, submits only on button click).
/// </summary>
public sealed class ClarificationControl : Border
{
    public ClarificationControl(
        ThemeManager theme,
        JsonObject clarification,
        Action<string> submitReply)
    {
        var t = theme.Current;
        CornerRadius = new CornerRadius(14);
        BorderBrush = ThemeManager.ToBrush(t.Border);
        BorderThickness = new Thickness(1);
        Background = ThemeManager.ToBrush(t.BgSurface);
        Padding = new Thickness(12);
        Margin = new Thickness(0, 6, 0, 8);

        var stack = new StackPanel();
        var question = Str(clarification, "question", "추가 확인이 필요합니다.");
        stack.Children.Add(new TextBlock
        {
            Text = question,
            FontWeight = FontWeights.SemiBold,
            TextWrapping = TextWrapping.Wrap,
            Foreground = ThemeManager.ToBrush(t.TextMain),
            Margin = new Thickness(0, 0, 0, 8)
        });

        var checkBoxes = new List<CheckBox>();
        foreach (var opt in Strings(clarification, "options"))
        {
            var cb = new CheckBox
            {
                Content = opt,
                Foreground = ThemeManager.ToBrush(t.TextMain),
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
        stack.Children.Add(commentBox);

        var sendBtn = new Button
        {
            Content = "답변 보내기",
            Style = (Style)Application.Current.FindResource("PlainTextButtonStyle"),
            HorizontalAlignment = HorizontalAlignment.Right
        };
        sendBtn.Click += (_, _) =>
        {
            var picked = checkBoxes.Where(c => c.IsChecked == true).Select(c => c.Content?.ToString() ?? "").Where(s => s.Length > 0).ToList();
            var comment = commentBox.Text.Trim();
            if (picked.Count == 0 && string.IsNullOrEmpty(comment)) return;
            var parts = new List<string>(picked);
            if (!string.IsNullOrEmpty(comment)) parts.Add(comment);
            submitReply(string.Join("\n", parts));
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
        Action refresh)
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
        var summary = Str(schedule, "summary", Str(schedule, "prompt", Str(schedule, "schedule_text")));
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
                try { await op(); refresh(); }
                catch (Exception ex) { notify("요청 실패: " + ex.Message); }
            };
            actions.Children.Add(b);
        }

        AddAction(notifyOn ? "알림: 받기" : "알림: 끄기", t.TextMuted, async () =>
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
            await gateway.PostAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}/run");
            notify("실행을 요청했습니다. 자명종에서 결과를 확인하세요.");
        });
        AddAction("삭제", t.Danger, async () =>
        {
            if (MessageBox.Show("이 예약을 삭제할까요?", "예약 삭제", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
            {
                await gateway.DeleteAsync($"{GatewayClient.SessionsPath}/{sessionId}/schedules/{id}");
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
        Width = 96;
        Height = 96;
    }

    public void UpdateSlots(int used, int total)
    {
        _used = Math.Max(0, used);
        _total = Math.Max(1, total);
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        var t = _theme.Current;
        double cx = ActualWidth / 2;
        double cy = ActualHeight / 2;
        double r = Math.Min(cx, cy) - 8;
        if (r <= 4) return;

        var bgPen = new Pen(ThemeManager.ToBrush(t.BgSubtle), 10);
        dc.DrawEllipse(null, bgPen, new Point(cx, cy), r, r);

        double ratio = Math.Clamp((double)_used / _total, 0, 1);
        if (ratio > 0)
        {
            double angle = ratio >= 0.999 ? 359.5 : ratio * 360.0;
            double startRad = -Math.PI / 2;
            double endRad = startRad + angle * Math.PI / 180.0;
            var startPt = new Point(cx + r * Math.Cos(startRad), cy + r * Math.Sin(startRad));
            var endPt = new Point(cx + r * Math.Cos(endRad), cy + r * Math.Sin(endRad));
            var geom = new StreamGeometry();
            using (var ctx = geom.Open())
            {
                ctx.BeginFigure(startPt, false, false);
                ctx.ArcTo(endPt, new Size(r, r), 0, angle > 180, SweepDirection.Clockwise, true, false);
            }
            dc.DrawGeometry(null, new Pen(ThemeManager.ToBrush(t.Primary), 10) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round }, geom);
        }

        var ft = new FormattedText(
            $"{_used}/{_total}",
            System.Globalization.CultureInfo.CurrentCulture,
            FlowDirection.LeftToRight,
            new Typeface(_theme.CurrentFont, FontStyles.Normal, FontWeights.Bold, FontStretches.Normal),
            16,
            ThemeManager.ToBrush(t.TextMain),
            VisualTreeHelper.GetDpi(this).PixelsPerDip);
        dc.DrawText(ft, new Point(cx - ft.Width / 2, cy - ft.Height / 2));
    }
}
