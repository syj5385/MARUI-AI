using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Assets;
using MaruiWindowsNative.Core.Theme;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed record SessionTag(string Name, string Color, HashSet<string> Members)
{
    public static readonly (string Name, string Hex)[] Palette = Rows(ParseObject(EmbeddedAssets.UiJson), "tagColors")
        .Select(x => (Str(x, "name"), Str(x, "hex"))).ToArray();

    // Keep memberships from the first Windows version, even for sessions on later pages.
    internal static List<SessionTag> Read(JsonObject account)
    {
        var tags = new Dictionary<string, SessionTag>(StringComparer.Ordinal);
        SessionTag Ensure(string name, string? color = null)
        {
            if (!tags.TryGetValue(name, out var entry))
            {
                string hex = ThemeCatalog.NormalizeHex(color);
                if (hex.Length == 0) hex = Palette[tags.Count % Palette.Length].Hex;
                entry = new SessionTag(name, hex, new HashSet<string>(StringComparer.Ordinal));
                tags.Add(name, entry);
            }
            return entry;
        }
        var colors = Child(account, "tag-colors");
        foreach (var pair in colors) Ensure(pair.Key, Str(colors, pair.Key));
        var memberships = Child(account, "session-tags");
        foreach (var pair in memberships)
            foreach (string name in Strings(memberships, pair.Key))
                if (!string.IsNullOrWhiteSpace(name)) Ensure(name.Trim()).Members.Add(pair.Key);
        return tags.Values.ToList();
    }

    internal static void Write(JsonObject account, IEnumerable<SessionTag> tags)
    {
        var colors = new JsonObject();
        var memberships = new JsonObject();
        foreach (var tag in tags)
        {
            colors.Add(tag.Name, tag.Color);
            foreach (var sid in tag.Members)
            {
                if (memberships[sid] is not JsonArray names)
                    memberships[sid] = names = new JsonArray();
                names.Add(tag.Name);
            }
        }
        account["tag-colors"] = colors;
        account["session-tags"] = memberships;
    }
}
