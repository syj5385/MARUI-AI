using System.Text.Json.Nodes;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public static class ConversationData
{
    public static JsonObject Message(JsonObject turn) => turn["message"] as JsonObject ?? Child(turn, "output");

    public static string Answer(JsonObject turn)
    {
        var message = Message(turn);
        string content = Str(message, "content");
        string progress = Str(message, "progress");
        if (progress.Length > 0 && content.StartsWith(progress, StringComparison.Ordinal)
            && !string.IsNullOrWhiteSpace(content[progress.Length..]))
            return content[progress.Length..].Trim();
        return content;
    }

    public static string Delta(string type, JsonObject data) => type switch
    {
        "message.delta" or "delta" or "output.delta" or "text.delta" =>
            Str(data, "delta", Str(data, "text", Str(data, "content"))),
        _ => ""
    };

    public static bool Terminal(string type) => type is "turn.completed" or "turn.failed" or "turn.cancelled"
        or "turn.timed_out" or "completed" or "failed" or "cancelled" or "done";

    public sealed record HistoryPage(List<JsonObject> Turns, string Cursor);

    public static async Task<HistoryPage> HistoryAsync(GatewayClient gateway, string sessionId, JsonObject session,
        bool topics, string cursor = "", CancellationToken token = default)
    {
        string mode = topics ? "topics" : "turns";
        string query = $"include_incomplete=true&limit=30&recent={mode}";
        if (cursor.Length > 0) query += "&cursor=" + Uri.EscapeDataString(cursor);
        var page = await gateway.GetAsync($"{GatewayClient.SessionsPath}/{sessionId}/history?{query}", token);
        var turns = new List<JsonObject>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        void Add(JsonObject turn)
        {
            string id = Str(turn,"turn_id");
            if (id.Length == 0 || seen.Add(id)) turns.Add(turn);
        }
        foreach (var turn in Rows(page, "data")) Add(turn);
        if (cursor.Length == 0)
            foreach (var turn in Rows(session, "pending_turns")) Add(turn);
        return new(turns, Str(page,"next_cursor"));
    }

    public static bool Pinned(JsonObject session) =>
        !string.IsNullOrEmpty(Str(session, "pinned_at")) || Bool(session, "pinned");

    public static (List<JsonObject> Pinned, List<JsonObject> Regular) Sections(
        IEnumerable<JsonObject> sessions, JsonObject active)
    {
        var items = sessions.Where(s => s["shared"] is null).DistinctBy(SessionId).ToList();
        var id = SessionId(active);
        if (id.Length > 0 && active["shared"] is null && !items.Any(s => SessionId(s) == id))
            items.Insert(0, active);
        return (items.Where(Pinned).OrderByDescending(s => SessionId(s) == id)
                .ThenByDescending(s => Str(s, "pinned_at"), StringComparer.Ordinal).ToList(),
            items.Where(s => !Pinned(s)).OrderByDescending(s => SessionId(s) == id).ToList());
    }

    public static JsonObject SharedSession(JsonObject friend)
    {
        string name = Str(friend, "session_name");
        return Obj("session_id", Str(friend, "shared_session_id", Str(friend, "session_id")),
            "name", string.IsNullOrWhiteSpace(name) ? Str(friend, "friend_name", "친구 공유 대화") : name,
            "pinned_at", friend["pinned_at"], "shared", true,
            "last_message_at", Str(friend, "last_message_at", Str(friend, "accepted_at", Str(friend, "created_at"))));
    }

    public static string Age(JsonObject session, DateTimeOffset now)
    {
        if (!DateTimeOffset.TryParse(Str(session, "last_message_at"), out var time)) return "";
        var age = now - time;
        return age.TotalMinutes < 1 ? "방금 전" : age.TotalHours < 1 ? $"{age.Minutes}분 전" :
            age.TotalDays < 1 ? $"{age.Hours}시간 전" : $"{age.Days}일 전";
    }
}
