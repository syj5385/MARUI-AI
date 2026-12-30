using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Platform;

public sealed class BackgroundNotificationService : IDisposable
{
    private readonly GatewayClient _gateway;
    private readonly DpapiKeyStore _keyStore;
    private readonly LocalPreferences _prefs;
    private readonly TrayNotificationPresenter _presenter;
    private readonly NotificationPoller _poller;
    private CancellationTokenSource? _cts;
    private volatile bool _running;

    public string StatusText { get; private set; } = "대기 중";
    public event Action<NotificationItem>? NotificationArrived;

    public BackgroundNotificationService(
        GatewayClient gateway,
        DpapiKeyStore keyStore,
        LocalPreferences prefs,
        TrayNotificationPresenter presenter)
    {
        _gateway = gateway;
        _keyStore = keyStore;
        _prefs = prefs;
        _presenter = presenter;
        _poller = new NotificationPoller(
            gateway,
            () => _keyStore.Read()?.KeyFor(gateway.Origin),
            () => _prefs.NotificationCursor,
            c => _prefs.NotificationCursor = c);
    }

    public void Start()
    {
        if (_running || !_prefs.NotificationsEnabled || !_gateway.HasSessionCookie) return;
        _running = true;
        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        StatusText = "마루이 알림 수신 중 (주기 조회)";

        _ = Task.Run(async () =>
        {
            int retrySec = 18;
            while (!token.IsCancellationRequested && _prefs.NotificationsEnabled)
            {
                try
                {
                    var items = await _poller.PollOnceAsync(token);
                    token.ThrowIfCancellationRequested();
                    StatusText = "마루이 알림 수신 중";
                    retrySec = 18;
                    if (items.Count > 0)
                    {
                        await System.Windows.Application.Current.Dispatcher.InvokeAsync(() =>
                        {
                            if (token.IsCancellationRequested || !_prefs.NotificationsEnabled) return;
                            foreach (var item in items)
                            {
                                _presenter.Show(item);
                                NotificationArrived?.Invoke(item);
                            }
                        }, System.Windows.Threading.DispatcherPriority.Normal, token);
                    }
                    await Task.Delay(TimeSpan.FromSeconds(18), token);
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch (GatewayFailureException ex) when (ex.StatusCode is 401 or 403)
                {
                    StatusText = "인증 만료 · 다시 로그인 필요";
                    break;
                }
                catch
                {
                    StatusText = "알림 서버 재연결 대기 중";
                    try { await Task.Delay(TimeSpan.FromSeconds(retrySec), token); } catch { break; }
                    retrySec = Math.Min(300, retrySec * 2);
                }
            }
            if (!token.IsCancellationRequested) _running = false;
        }, token);
    }

    public void Stop()
    {
        _running = false;
        try { _cts?.Cancel(); } catch { }
        _cts?.Dispose();
        _cts = null;
        _presenter.ClearAll();
        StatusText = "꺼짐";
    }

    public void SetEnabled(bool enabled)
    {
        _prefs.NotificationsEnabled = enabled;
        if (enabled) Start();
        else Stop();
    }

    public void Dispose() => Stop();
}
