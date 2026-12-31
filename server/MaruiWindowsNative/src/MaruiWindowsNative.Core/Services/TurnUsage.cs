using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

// Mirrors Android WorkProgress and Sessions. Cached input and reasoning output are subsets.
public static class TurnUsage
{
    private static long Count(JsonObject obj, string key) =>
        obj[key] is JsonValue value && value.GetValueKind() == System.Text.Json.JsonValueKind.Number
            ? Long(obj, key, -1) : -1;

    private static string Amount(long value) => value < 0 ? "미집계" : value.ToString("N0", CultureInfo.InvariantCulture);

    private static (long Input, long Output) Pair(JsonObject data) =>
        (Count(data, "input_tokens"), Count(data, "output_tokens"));

    public static string Summary(JsonObject turn)
    {
        var (input, output) = Pair(Child(turn, "token_totals"));
        if (input < 0 || output < 0)
        {
            var usage = Child(turn, "usage");
            var parts = new[] { Pair(usage), Pair(Child(usage, "auxiliary")) }
                .Where(p => p.Input >= 0 && p.Output >= 0).ToArray();
            if (parts.Length == 0) return "";
            input = parts.Sum(p => p.Input);
            output = parts.Sum(p => p.Output);
        }
        var cached = Count(Child(Child(turn, "token_details"), "total"), "cached_input_tokens");
        if (cached < 0 || cached > input)
            return $"[↓ {Amount(output)} / ↑ 전체 {Amount(input)} / C 미집계]";
        var suffix = cached == 0 ? "" : $" / C {Amount(cached)}";
        return $"[↓ {Amount(output)} / ↑ {Amount(input - cached)}{suffix}]";
    }

    public static string Details(JsonObject turn)
    {
        var info = Child(turn, "token_details");
        var text = new StringBuilder("토큰 사용량");
        var models = Strings(info, "models");
        if (models.Count > 0) text.Append("\n모델  ").AppendJoin(", ", models);
        else if (Str(Child(turn, "usage"), "actual_model") is { Length: > 0 } actual)
            text.Append("\n모델  ").Append(actual);
        foreach (var key in new[] { "main", "auxiliary" })
        {
            var part = Child(info, key);
            if (part.Count == 0 && !(key == "auxiliary" && Bool(info, "has_auxiliary"))) continue;
            var (input, output) = Pair(part);
            long cached = Count(part, "cached_input_tokens");
            text.Append(key == "main" ? "\n\n주호출" : "\n\n보조호출")
                .Append($" · 호출 횟수 {Amount(Count(part, "model_calls"))}")
                .Append($"\n일반 입력 {Amount(cached < 0 ? -1 : input - cached)} · 캐시 입력 {Amount(cached)}")
                .Append($"\n출력 {Amount(output)} · 추론 {Amount(Count(part, "reasoning_output_tokens"))}");
        }
        var total = Child(info, "total");
        var (allIn, allOut) = Pair(total);
        if (allIn < 0 || allOut < 0) return text.Append("\n세부 사용량 미집계").ToString();
        long hits = Count(total, "cached_input_tokens");
        var ratio = allIn > 0 && hits >= 0 && hits <= allIn
            ? (100.0 * hits / allIn).ToString("F1", CultureInfo.InvariantCulture) + "%" : "미집계";
        return text.Append($"\n\n전체 입력 {Amount(allIn)} · 전체 출력 {Amount(allOut)}")
            .Append($"\n캐시 적중률 {ratio} · 총 토큰 {Amount(allIn + allOut)}")
            .Append("\n캐시는 입력에, 추론은 출력에 포함됩니다.").ToString();
    }

    public static string Session(JsonObject usage)
    {
        if (usage.ContainsKey("context_used_tokens"))
            return $"컨텍스트 {Long(usage, "context_used_tokens")} / {Long(usage, "context_window_tokens")} 토큰";
        var lines = new List<string>();
        if (usage["total_tokens"] is not null)
        {
            var (input, output) = Pair(usage);
            lines.Add($"최근 응답 {Long(usage, "total_tokens")} 토큰");
            lines.Add($"입력 {Amount(input)} · 출력 {Amount(output)}");
            var cached = Count(usage, "cached_input_tokens");
            if (cached >= 0 && cached <= input) lines.Add($"캐시 재사용 {cached} · 캐시 제외 입력 {input - cached}");
            if (usage["model_calls"] is not null) lines.Add($"모델 호출 {Long(usage, "model_calls")}회");
        }
        if (usage["auxiliary"] is JsonObject aux)
        {
            string extra = $"보조 요청 {Long(aux, "requests")}건";
            if (aux["total_tokens"] is not null) extra += $" · 별도 {Long(aux, "total_tokens")} 토큰";
            if (Long(aux, "unreported") > 0) extra += $" · 미집계 {Long(aux, "unreported")}건";
            lines.Add(extra);
        }
        return lines.Count == 0 ? "서버가 보고한 사용량이 아직 없습니다." : string.Join("\n", lines);
    }
}
