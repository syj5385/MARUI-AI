using System.Text.Json.Nodes;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed record IntentTopicGroup(
    JsonObject RootTurn,
    string TurnId,
    string Title,
    string IconSymbol,
    IReadOnlyList<string> Keywords,
    IReadOnlyList<JsonObject> FollowUps);

public static class IntentTimelineGrouper
{
    public static string IconSymbol(string? icon) => icon switch
    {
        "calendar" => "▦",
        "home" => "⌂",
        "money" => "₩",
        "document" => "▤",
        "code" => "〈〉",
        "weather" => "☀",
        "travel" => "✈",
        "search" => "⚲",
        _ => "◫"
    };

    public static bool IsFailed(JsonObject turn)
    {
        var st = Str(turn, "status");
        return st is "failed" or "cancelled" or "timed_out" or "unknown";
    }

    public static string FailureReason(JsonObject turn) => Str(turn, "status") switch
    {
        "cancelled" => "응답 중단",
        "timed_out" => "응답 시간 초과",
        "unknown" => "결과 확인 필요",
        _ => "응답 실패"
    };

    public static IReadOnlyList<IntentTopicGroup> GroupTurns(
        IReadOnlyList<JsonObject> turns,
        ISet<string>? dismissedTurnIds = null)
    {
        var roots = new List<JsonObject>();
        var childrenByParent = new Dictionary<string, List<JsonObject>>(StringComparer.Ordinal);
        var rootIds = new HashSet<string>(StringComparer.Ordinal);

        foreach (var turn in turns)
        {
            var tid = Str(turn, "turn_id");
            if (dismissedTurnIds is not null && IsFailed(turn) && dismissedTurnIds.Contains(tid))
                continue;

            var parentId = Str(turn, "intent_parent");
            if (!string.IsNullOrEmpty(parentId) && rootIds.Contains(parentId))
            {
                if (!childrenByParent.TryGetValue(parentId, out var list))
                {
                    list = new List<JsonObject>();
                    childrenByParent[parentId] = list;
                }
                list.Add(turn);
            }
            else
            {
                roots.Add(turn);
                if (!string.IsNullOrEmpty(tid)) rootIds.Add(tid);
            }
        }

        var result = new List<IntentTopicGroup>(roots.Count);
        foreach (var root in roots)
        {
            var tid = Str(root, "turn_id");
            var chip = Child(root, "intent_chip");
            var rawInput = Str(Child(root, "input"), "content").Trim();
            var title = Str(chip, "title").Trim();
            if (string.IsNullOrEmpty(title))
                title = rawInput.Length > 80 ? rawInput[..80] + "…" : (string.IsNullOrEmpty(rawInput) ? "새 질문" : rawInput);

            var keywords = Strings(chip, "keywords").Take(2).ToList();
            var icon = IconSymbol(Str(chip, "icon"));
            childrenByParent.TryGetValue(tid, out var followUps);

            result.Add(new IntentTopicGroup(
                RootTurn: root,
                TurnId: tid,
                Title: title,
                IconSymbol: icon,
                Keywords: keywords,
                FollowUps: followUps ?? (IReadOnlyList<JsonObject>)Array.Empty<JsonObject>()));
        }

        return result;
    }

    public static JsonObject BuildEditChipPayload(string title, IEnumerable<string> keywords)
    {
        var cleanTitle = title.Trim();
        var labels = keywords.Select(k => k.Trim()).Where(k => k.Length > 0).ToArray();
        if (cleanTitle.Length == 0 || cleanTitle.EnumerateRunes().Count() > 40)
            throw new ArgumentException("제목은 1~40자로 입력하세요.");
        if (labels.Length > 2 || labels.Any(k => k.EnumerateRunes().Count() > 16))
            throw new ArgumentException("키워드는 최대 2개, 각 16자까지 입력하세요.");
        if (labels.Distinct(StringComparer.Ordinal).Count() != labels.Length)
            throw new ArgumentException("서로 다른 키워드를 입력하세요.");
        return Obj("title", cleanTitle, "keywords", labels);
    }
}
