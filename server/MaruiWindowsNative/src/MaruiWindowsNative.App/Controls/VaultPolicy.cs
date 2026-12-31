using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

// The settings editor and secure chat form submit the same vault policy.
internal static class VaultPolicy
{
    private static TextBlock Note(string text)
    {
        var label = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0,5,0,5) };
        label.SetResourceReference(TextBlock.ForegroundProperty, "TextMainBrush");
        return label;
    }

    private static ComboBox Select(Panel host, string title, string[] options, int index)
    {
        host.Children.Add(Note(title));
        var box = new ComboBox { ItemsSource = options, SelectedIndex = index, Margin = new Thickness(0,3,0,8) };
        System.Windows.Automation.AutomationProperties.SetName(box, title);
        host.Children.Add(box);
        return box;
    }

    private static TextBox Field(Panel host, string title, string value, int max = 512)
    {
        host.Children.Add(Note(title));
        var box = new TextBox { Text = value, MaxLength = max, MinHeight = 40,
            Margin = new Thickness(0,0,0,8), Padding = new Thickness(10,8,10,8) };
        System.Windows.Automation.AutomationProperties.SetName(box, title);
        host.Children.Add(box);
        return box;
    }

    internal static Func<JsonObject> Add(StackPanel form, JsonObject? old)
    {
        string[] modes = { "ask", "conditional", "auto" };
        var mode = Select(form, "승인 방식", new[] { "수동 승인", "조건부 승인", "자동 승인" }, Array.IndexOf(modes, Str(old, "mode", "ask")));
        var conditions = Child(old, "conditions");
        var group = new StackPanel();
        form.Children.Add(group);
        var field = Field(group, "입력 필드", Str(conditions, "field", "action"), 64);
        var expected = Field(group, "허용할 값", Str(conditions, "equals"));
        string[] channels = { "", "general", "schedule" };
        var channel = Select(group, "적용 범위", new[] { "전체", "일반", "예약" }, Array.IndexOf(channels, Str(conditions, "channel")));
        void Update() => group.Visibility = mode.SelectedIndex == 1 ? Visibility.Visible : Visibility.Collapsed;
        mode.SelectionChanged += (_, _) => Update();
        Update();
        form.Children.Add(Note("자동 승인은 비밀값 사용 시 매번 확인하지 않습니다."));
        return () =>
        {
            if (mode.SelectedIndex < 0) throw new ArgumentException("승인 방식을 선택하세요.");
            var rule = new JsonObject();
            if (mode.SelectedIndex == 1)
            {
                if (string.IsNullOrWhiteSpace(field.Text) || channel.SelectedIndex < 0) throw new ArgumentException("조건을 확인하세요.");
                rule["field"] = field.Text.Trim();
                rule["equals"] = expected.Text == Str(conditions, "equals") && conditions["equals"] != null ? conditions["equals"]!.DeepClone() : JsonValue.Create(expected.Text);
                if (channel.SelectedIndex > 0) rule["channel"] = channels[channel.SelectedIndex];
            }
            return Obj("mode", modes[mode.SelectedIndex], "conditions", rule);
        };
    }
}
