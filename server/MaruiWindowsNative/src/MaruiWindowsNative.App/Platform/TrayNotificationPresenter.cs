using System.ComponentModel;
using System.Windows;
using MaruiWindowsNative.App.Controls;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Platform;

/// <summary>UI-thread owner of the transient notification windows, independent of the hidden main window.</summary>
public sealed class TrayNotificationPresenter : IDisposable
{
    private readonly List<TrayNotificationWindow> _visible = new();
    private readonly Queue<NotificationItem> _pending = new();
    private readonly HashSet<string> _ids = new(StringComparer.Ordinal);
    private bool _disposed;

    public event Action<string, string>? NotificationActivated;

    public TrayNotificationPresenter() => SystemParameters.StaticPropertyChanged += OnWorkAreaChanged;

    public void Show(NotificationItem item)
    {
        Application.Current.Dispatcher.VerifyAccess();
        if (_disposed || !_ids.Add(item.Id)) return;
        _pending.Enqueue(item);
        Arrange();
    }

    public void ShowTest() => Show(new NotificationItem(
        "test-" + Guid.NewGuid().ToString("N"), "", null, "마루이 알림이 이렇게 표시됩니다.", true));

    private void OnWorkAreaChanged(object? sender, PropertyChangedEventArgs args)
    {
        if (args.PropertyName == nameof(SystemParameters.WorkArea) && !_disposed)
            Application.Current.Dispatcher.InvokeAsync(Arrange);
    }

    private void Arrange()
    {
        if (_disposed) return;
        var area = SystemParameters.WorkArea;
        const double gap = 6;
        double bottom = area.Bottom - gap;
        void Position(TrayNotificationWindow card)
        {
            card.Width = Math.Min(TrayNotificationWindow.CardWidth, Math.Max(1, area.Width - 2 * gap));
            card.Left = area.Right - gap - card.Width;
            card.Top = Math.Max(area.Top, bottom - card.Height);
            bottom = card.Top;
        }
        foreach (var card in _visible) Position(card);
        while (_pending.Count > 0 && _visible.Count < 3)
        {
            if (_visible.Count > 0 && bottom - TrayNotificationWindow.CardHeight < area.Top) break;
            var item = _pending.Dequeue();
            var next = new TrayNotificationWindow(item);
            Position(next);
            next.OpenRequested += Open;
            next.Closed += OnClosed;
            _visible.Add(next);
            next.Show();
            if (item.Sound) System.Media.SystemSounds.Asterisk.Play();
        }
    }

    private void Open(NotificationItem item)
    {
        if (!_disposed)
            NotificationActivated?.Invoke(item.IsResultTarget ? "result" : "session", item.NavigationTarget);
    }

    private void OnClosed(object? sender, EventArgs e)
    {
        if (sender is not TrayNotificationWindow card || !_visible.Remove(card)) return;
        _ids.Remove(card.Item.Id);
        Arrange();
    }

    public void ClearAll()
    {
        _pending.Clear();
        _ids.Clear();
        foreach (var card in _visible)
        {
            card.Closed -= OnClosed;
            card.OpenRequested -= Open;
            card.Close();
        }
        _visible.Clear();
    }

    public void Dispose()
    {
        _disposed = true;
        SystemParameters.StaticPropertyChanged -= OnWorkAreaChanged;
        ClearAll();
    }
}
