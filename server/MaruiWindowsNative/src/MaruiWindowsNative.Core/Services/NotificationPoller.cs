using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed record NotificationItem(
    string Id,
    string SessionId,
    string? ResultTurnId,
    string Body,
    bool Sound)
{
    public string NavigationTarget => !string.IsNullOrEmpty(ResultTurnId) ? ResultTurnId : SessionId;
    public bool IsResultTarget => !string.IsNullOrEmpty(ResultTurnId) && ResultTurnId.StartsWith("turn_", StringComparison.Ordinal);
}

public sealed class NotificationPoller
{
    private readonly GatewayClient _gateway;
    private readonly Func<string?> _keyProvider;
    private readonly Func<long> _readCursor;
    private readonly Action<long> _saveCursor;
    private bool _legacyMode;
    private DateTimeOffset _legacyUntil = DateTimeOffset.MinValue;

    public NotificationPoller(
        GatewayClient gateway,
        Func<string?> keyProvider,
        Func<long> readCursor,
        Action<long> saveCursor)
    {
        _gateway = gateway;
        _keyProvider = keyProvider;
        _readCursor = readCursor;
        _saveCursor = saveCursor;
    }

    public async Task<IReadOnlyList<NotificationItem>> PollOnceAsync(CancellationToken ct = default)
    {
        var key = _keyProvider();
        if (string.IsNullOrEmpty(key)) return Array.Empty<NotificationItem>();

        if (_legacyMode && DateTimeOffset.UtcNow >= _legacyUntil)
            _legacyMode = false;

        var collected = new List<NotificationItem>();

        for (int pageIndex = 0; pageIndex < 10; pageIndex++)
        {
            long cursor = _readCursor();
            string feed = _legacyMode
                ? $"{GatewayClient.AutomationPath}/notifications"
                : $"{GatewayClient.AutomationPath}/android/notifications";
            string path = cursor < 0 ? feed : $"{feed}?after={cursor}";

            System.Text.Json.Nodes.JsonObject page;
            try
            {
                page = await _gateway.BearerRequestAsync(HttpMethod.Get, path, key, ct: ct);
            }
            catch (GatewayFailureException ex) when (ex.StatusCode == 404 && !_legacyMode)
            {
                _legacyMode = true;
                _legacyUntil = DateTimeOffset.UtcNow.AddMinutes(5);
                continue;
            }

            foreach (var row in Rows(page, "data"))
            {
                var id = Str(row, "id");
                var session = Str(row, "session");
                var result = Str(row, "result");
                var body = Str(row, "body");
                var sound = Bool(row, "sound", true);
                if (!string.IsNullOrEmpty(id))
                {
                    collected.Add(new NotificationItem(
                        Id: id,
                        SessionId: session,
                        ResultTurnId: string.IsNullOrEmpty(result) ? null : result,
                        Body: body,
                        Sound: sound));
                }
            }

            long nextCursor = Long(page, "cursor", cursor);
            if (nextCursor >= 0 && nextCursor != cursor)
                _saveCursor(nextCursor);

            bool hasMore = Bool(page, "more");
            if (!hasMore) break;
        }

        return collected;
    }
}
