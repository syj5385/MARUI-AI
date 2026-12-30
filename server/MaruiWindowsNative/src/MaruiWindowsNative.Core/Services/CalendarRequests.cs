using System.Globalization;
using System.Text.Json.Nodes;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public static class CalendarRequests
{
    public static JsonObject List(DateTime date) => Obj("action", "list", "month", date.ToString("yyyy-MM", CultureInfo.InvariantCulture));

    public static JsonObject Change(JsonObject item, string scope)
    {
        if (Str(item, "kind") != "personal" || string.IsNullOrEmpty(Str(item, "event_id")) ||
            item["revision"] is null || item["occurrence"] is null || scope is not ("one" or "future" or "all"))
            throw new ArgumentException("변경할 일정을 다시 선택하세요.");
        return Obj("event_id", item["event_id"], "revision", item["revision"], "occurrence", item["occurrence"], "scope", scope);
    }

    public static bool OnDay(JsonObject item, string date)
    {
        var start = Str(item, "start");
        var end = Str(item, "end");
        return start.StartsWith(date, StringComparison.Ordinal) ||
            (string.CompareOrdinal(start, date) < 0 && string.CompareOrdinal(end, date + "T00:00") > 0);
    }

    public static async Task<JsonObject> SendAsync(GatewayClient gateway, JsonObject body)
    {
        var result = await gateway.PostAsync(GatewayClient.CalendarPath, body);
        if (Str(result, "error") is { Length: > 0 } error)
            throw new InvalidOperationException(error);
        return result;
    }
}
