using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Controls;

/// <summary>One disclosure per response, job or visualization. Rebinding never opens a file.</summary>
internal sealed class DownloadList : StackPanel
{
    private readonly Button _toggle;
    private readonly StackPanel _rows = new() { Margin = new Thickness(6, 0, 0, 4) };
    private readonly Func<string, string, Task> _save;
    private readonly Action<bool>? _remember;
    private (string Name, string Url, string Purpose)[] _files = [];
    private bool _expanded;

    public DownloadList(Func<string, string, Task> save, bool expanded = false, Action<bool>? remember = null)
    {
        _save = save;
        _remember = remember;
        _expanded = expanded;
        _toggle = MaruiDialog.Button("첨부 파일", Toggle);
        _toggle.HorizontalAlignment = HorizontalAlignment.Left;
        Children.Add(_toggle);
        Children.Add(_rows);
        Visibility = Visibility.Collapsed;
        Paint();
    }

    private void Toggle()
    {
        _expanded = !_expanded;
        _remember?.Invoke(_expanded);
        Paint();
    }

    private void Paint()
    {
        _rows.Visibility = _expanded ? Visibility.Visible : Visibility.Collapsed;
        _toggle.ToolTip = _expanded ? "첨부 파일 접기" : "첨부 파일 펼치기";
        AutomationProperties.SetHelpText(_toggle, $"{_files.Length}개 · {(_expanded ? "펼침" : "접힘")}");
    }

    public void Update(IEnumerable<JsonObject> files)
    {
        var entries = files.Select(f => (Name: Str(f, "name", "첨부 파일"), Url: Str(f, "url"), Purpose: Str(f, "purpose"))).ToArray();
        if (_files.SequenceEqual(entries)) return;
        _files = entries;
        _rows.Children.Clear();
        Visibility = entries.Length == 0 ? Visibility.Collapsed : Visibility.Visible;
        var totals = entries.GroupBy(f => f.Name).ToDictionary(g => g.Key, g => g.Count());
        var seen = new Dictionary<string, int>();
        foreach (var (name, url, purpose) in entries)
        {
            seen[name] = seen.GetValueOrDefault(name) + 1;
            var label = totals[name] > 1 ? $"{name} ({seen[name]}번째 파일)" : name;
            var button = new Button
            {
                Content = new TextBlock { Text = label, TextWrapping = TextWrapping.Wrap },
                Style = (Style)Application.Current.FindResource("TrayMenuItemStyle"),
                MinHeight = 34, Padding = new Thickness(6, 4, 6, 4),
                IsEnabled = !string.IsNullOrWhiteSpace(url),
                ToolTip = purpose switch
                {
                    "temporary" => "임시", "delivery" => "전달용", "cache" => "캐시",
                    "permanent" => "장기 보관용", "reusable" => "재사용", _ => label
                }
            };
            button.SetResourceReference(Control.FontSizeProperty, "AppFontSize");
            AutomationProperties.SetName(button, label + " 다운로드");
            button.Click += async (_, _) =>
            {
                button.IsEnabled = false;
                try { await _save(name, url); }
                finally { button.IsEnabled = true; }
            };
            _rows.Children.Add(button);
        }
        Paint();
    }
}
