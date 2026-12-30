using System.Text.Json;
using System.Text.Json.Nodes;

namespace MaruiWindowsNative.Core.Json;

public static class JsonHelpers
{
    public static readonly JsonSerializerOptions CompactOptions = new()
    {
        WriteIndented = false
    };

    public static JsonObject Obj(params object?[] pairs)
    {
        var o = new JsonObject();
        for (int i = 0; i + 1 < pairs.Length; i += 2)
        {
            var key = pairs[i]?.ToString();
            if (string.IsNullOrEmpty(key)) continue;
            o[key] = ToNode(pairs[i + 1]);
        }
        return o;
    }

    public static JsonNode? ToNode(object? value) => value switch
    {
        null => null,
        JsonNode n => n.DeepClone(),
        string s => JsonValue.Create(s),
        bool b => JsonValue.Create(b),
        int i => JsonValue.Create(i),
        long l => JsonValue.Create(l),
        double d => JsonValue.Create(d),
        float f => JsonValue.Create(f),
        decimal m => JsonValue.Create(m),
        IEnumerable<string> list => new JsonArray(list.Select(x => (JsonNode?)JsonValue.Create(x)).ToArray()),
        _ => JsonValue.Create(value.ToString())
    };

    public static JsonObject ParseObject(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return new JsonObject();
        try
        {
            var node = JsonNode.Parse(raw);
            if (node is JsonObject o) return o;
            if (node is not null) return new JsonObject { ["data"] = node };
        }
        catch
        {
            // Ignore invalid JSON and return empty object
        }
        return new JsonObject();
    }

    public static string Str(JsonNode? node, string key, string fallback = "")
    {
        if (node is not JsonObject o || !o.TryGetPropertyValue(key, out var val) || val is null)
            return fallback;
        if (val is JsonValue jv)
        {
            if (jv.TryGetValue<string>(out var s)) return s ?? fallback;
            return jv.ToString();
        }
        return val.ToJsonString();
    }

    public static bool Bool(JsonNode? node, string key, bool fallback = false)
    {
        if (node is not JsonObject o || !o.TryGetPropertyValue(key, out var val) || val is not JsonValue jv)
            return fallback;
        if (jv.TryGetValue<bool>(out var b)) return b;
        if (jv.TryGetValue<int>(out var i)) return i != 0;
        if (jv.TryGetValue<string>(out var s) && bool.TryParse(s, out var parsed)) return parsed;
        return fallback;
    }

    public static int Int(JsonNode? node, string key, int fallback = 0)
    {
        if (node is not JsonObject o || !o.TryGetPropertyValue(key, out var val) || val is not JsonValue jv)
            return fallback;
        if (jv.TryGetValue<int>(out var i)) return i;
        if (jv.TryGetValue<long>(out var l)) return (int)Math.Clamp(l, int.MinValue, int.MaxValue);
        if (jv.TryGetValue<double>(out var d)) return (int)Math.Round(d);
        if (jv.TryGetValue<string>(out var s) && int.TryParse(s, out var p)) return p;
        return fallback;
    }

    public static long Long(JsonNode? node, string key, long fallback = 0)
    {
        if (node is not JsonObject o || !o.TryGetPropertyValue(key, out var val) || val is not JsonValue jv)
            return fallback;
        if (jv.TryGetValue<long>(out var l)) return l;
        if (jv.TryGetValue<int>(out var i)) return i;
        if (jv.TryGetValue<double>(out var d)) return (long)Math.Round(d);
        if (jv.TryGetValue<string>(out var s) && long.TryParse(s, out var p)) return p;
        return fallback;
    }

    public static double Double(JsonNode? node, string key, double fallback = 0)
    {
        if (node is not JsonObject o || !o.TryGetPropertyValue(key, out var val) || val is not JsonValue jv)
            return fallback;
        if (jv.TryGetValue<double>(out var d)) return d;
        if (jv.TryGetValue<long>(out var l)) return l;
        if (jv.TryGetValue<string>(out var s) && double.TryParse(s, System.Globalization.CultureInfo.InvariantCulture, out var p)) return p;
        return fallback;
    }

    public static JsonObject Child(JsonNode? node, string key)
    {
        if (node is JsonObject o && o.TryGetPropertyValue(key, out var val) && val is JsonObject child)
            return child;
        return new JsonObject();
    }

    public static JsonArray Arr(JsonNode? node, string key)
    {
        if (node is JsonObject o && o.TryGetPropertyValue(key, out var val) && val is JsonArray arr)
            return arr;
        return new JsonArray();
    }

    public static List<JsonObject> Rows(JsonNode? node, string key) => Rows(Arr(node, key));

    public static List<JsonObject> Rows(JsonArray? arr)
    {
        var list = new List<JsonObject>();
        if (arr is null) return list;
        foreach (var item in arr)
        {
            if (item is JsonObject o) list.Add(o);
        }
        return list;
    }

    public static List<string> Strings(JsonNode? node, string key)
    {
        var list = new List<string>();
        foreach (var item in Arr(node, key))
        {
            if (item is JsonValue jv && jv.TryGetValue<string>(out var s) && !string.IsNullOrEmpty(s))
                list.Add(s);
        }
        return list;
    }

    public static JsonObject Pick(JsonObject source, string spaceSeparatedKeys)
    {
        var result = new JsonObject();
        foreach (var key in spaceSeparatedKeys.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            if (source.TryGetPropertyValue(key, out var val) && val is not null)
                result[key] = val.DeepClone();
        }
        return result;
    }

    public static string Uid() => Guid.NewGuid().ToString("N");

    public static string SessionId(JsonNode? session)
    {
        var id = Str(session, "session_id");
        return string.IsNullOrEmpty(id) ? Str(session, "id") : id;
    }

    public static bool IsRunning(JsonNode? turn)
    {
        var st = Str(turn, "status");
        return st is "queued" or "running" or "pending" or "in_progress";
    }

    public static string FormatBytes(long bytes)
    {
        if (bytes < 0) return "0 B";
        if (bytes < 1024) return $"{bytes} B";
        if (bytes < 1024 * 1024) return $"{bytes / 1024.0:F1} KB";
        if (bytes < 1024L * 1024 * 1024) return $"{bytes / (1024.0 * 1024.0):F1} MB";
        return $"{bytes / (1024.0 * 1024.0 * 1024.0):F2} GB";
    }

    public static string FormatTokenSummary(JsonObject? usage)
    {
        if (usage is null || usage.Count == 0) return "";
        long output = Long(usage, "output_tokens", Long(usage, "completion_tokens", -1));
        long input = Long(usage, "input_tokens", Long(usage, "prompt_tokens", -1));
        if (output < 0 && input < 0) return "";
        long cached = Long(usage, "cached_input_tokens", -1);
        long uncached = input >= 0 && cached > 0 ? Math.Max(0, input - cached) : input;
        string outStr = output >= 0 ? output.ToString("N0") : "-";
        string inStr = uncached >= 0 ? uncached.ToString("N0") : "-";
        if (cached > 0) return $"[↓ {outStr} / ↑ {inStr} / C {cached:N0}]";
        if (cached == 0) return $"[↓ {outStr} / ↑ {inStr}]";
        return $"[↓ {outStr} / ↑ {inStr} / C 미집계]";
    }
}
