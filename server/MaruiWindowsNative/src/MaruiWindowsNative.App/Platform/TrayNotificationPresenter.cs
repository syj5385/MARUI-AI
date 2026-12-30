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
    private Window? _owner;

    private void Observe(Window? owner)
    {
        if (_owner == owner) return;
        if (_owner != null)
        {
            _owner.LocationChanged -= OnOwnerMoved;
            _owner.DpiChanged -= OnDpiChanged;
        }
        _owner = owner;
        if (_owner != null)
        {
            _owner.LocationChanged += OnOwnerMoved;
            _owner.DpiChanged += OnDpiChanged;
        }
    }

    private void OnOwnerMoved(object? sender, EventArgs e) => Arrange();
    private void OnDpiChanged(object sender, DpiChangedEventArgs e) => Arrange();

    public event Action<string, string>? NotificationActivated;

    public TrayNotificationPresenter()
    {
        SystemParameters.StaticPropertyChanged += OnWorkAreaChanged;
        Microsoft.Win32.SystemEvents.DisplaySettingsChanged += OnDisplaysChanged;
    }

    private void OnDisplaysChanged(object? sender, EventArgs args)
    {
        if (!_disposed) Application.Current?.Dispatcher.InvokeAsync(Arrange);
    }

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
        Observe(_pending.Count + _visible.Count > 0 ? Application.Current.MainWindow : null);
        if (_owner == null && _pending.Count + _visible.Count == 0) return;
        var screen = MonitorArea.ForWindow(_owner);
        var area = MonitorArea.WorkArea(screen);
        var scale = MonitorArea.Scale(screen);
        int slots = Math.Clamp((int)((area.Height-12)/TrayNotificationWindow.CardHeight),1,3);
        int count = Math.Max(_visible.Count, Math.Min(slots,_visible.Count + _pending.Count));
        void Position(TrayNotificationWindow card, int index)
        {
            var bounds = TrayAnchorCalculator.NotificationBounds(area,index,count,
                TrayNotificationWindow.CardWidth,TrayNotificationWindow.CardHeight);
            card.Width = bounds.Width;
            card.Height = bounds.Height;
            MonitorArea.Move(card,new PointD(bounds.Left,bounds.Top),scale);
        }
        for(int i=0;i<_visible.Count;i++)Position(_visible[i],i);
        while (_pending.Count > 0 && _visible.Count < slots)
        {
            var item = _pending.Dequeue();
            var next = new TrayNotificationWindow(item);
            Position(next, _visible.Count);
            next.OpenRequested += Open;
            next.Closed += OnClosed;
            _visible.Add(next);
            next.Show();
            Position(next, _visible.Count-1);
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
        Observe(null);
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
        Microsoft.Win32.SystemEvents.DisplaySettingsChanged -= OnDisplaysChanged;
        SystemParameters.StaticPropertyChanged -= OnWorkAreaChanged;
        ClearAll();
    }
}
