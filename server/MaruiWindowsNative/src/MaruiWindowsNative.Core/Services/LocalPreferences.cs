using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Theme;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed class LocalPreferences
{
    private readonly object _lock = new();
    private readonly string _rootDir;
    private readonly string _globalPath;
    private JsonObject _global;
    private string? _accountPath;
    private JsonObject _account = new();

    public string RootDirectory => _rootDir;

    public LocalPreferences(string? customRoot = null)
    {
        _rootDir = customRoot ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "MaruiWindowsNative");
        Directory.CreateDirectory(_rootDir);
        _globalPath = Path.Combine(_rootDir, "prefs.json");
        _global = LoadFile(_globalPath);
    }

    public string BindAccount(string gatewayKey, string origin = GatewayClient.DefaultOrigin)
    {
        lock (_lock)
        {
            string identity = origin == GatewayClient.DefaultOrigin ? gatewayKey : origin + "\n" + gatewayKey;
            var hash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity)))[..24].ToLowerInvariant();
            _accountPath = Path.Combine(_rootDir, $"account_{hash}.json");
            _account = LoadFile(_accountPath);
            return hash;
        }
    }

    public void ClearAccountBinding()
    {
        lock (_lock)
        {
            _accountPath = null;
            _account = new JsonObject();
        }
    }

    // Display settings
    public string ThemeId
    {
        get => GetGlobalString("marui-chat-theme", ThemeCatalog.DefaultThemeId);
        set => SetGlobal("marui-chat-theme", value);
    }

    public string PureWhiteAccent
    {
        get => GetGlobalString("marui-pure-white-accent", ThemeCatalog.PureWhiteDefaultAccent);
        set => SetGlobal("marui-pure-white-accent", ThemeCatalog.NormalizeHex(value));
    }

    public string FontFamily
    {
        get => GetGlobalString("marui-font-family", ThemeCatalog.FontOptions[0]);
        set => SetGlobal("marui-font-family", value);
    }

    public int FontSize
    {
        get => Math.Clamp(GetGlobalInt("marui-font", 16), 14, 22);
        set => SetGlobal("marui-font", Math.Clamp(value, 14, 22));
    }

    public int CardFontSize
    {
        get => Math.Clamp(GetGlobalInt("marui-chat-card-font", FontSize), 12, 24);
        set => SetGlobal("marui-chat-card-font", Math.Clamp(value, 12, 24));
    }

    public int AnswerSpacing
    {
        get => Math.Clamp(GetGlobalInt("marui-chat-answer-spacing", 100), 90, 160);
        set => SetGlobal("marui-chat-answer-spacing", Math.Clamp(value, 90, 160));
    }

    public int RequestSpacing
    {
        get => Math.Clamp(GetGlobalInt("marui-chat-request-spacing", 100), 90, 160);
        set => SetGlobal("marui-chat-request-spacing", Math.Clamp(value, 90, 160));
    }

    public int CardWidthPercent
    {
        get => Math.Clamp(GetGlobalInt("marui-chat-card-width", 80), 40, 100);
        set => SetGlobal("marui-chat-card-width", Math.Clamp(value, 40, 100));
    }

    public const string DefaultChipColor = "#F4F5F7";
    public string ChipColor
    {
        get => ThemeCatalog.NormalizeHex(GetGlobalString("marui-intent-chip-bg", "")) is { Length: 7 } hex
            ? hex : DefaultChipColor;
        set => SetGlobal("marui-intent-chip-bg", ThemeCatalog.NormalizeHex(value));
    }

    public string LegacyChatStyle => GetGlobalString("marui-chat-style", "original");

    public bool AlwaysOnTop
    {
        get => GetGlobalBool("window-always-on-top", false);
        set => SetGlobal("window-always-on-top", value);
    }

    public bool NotificationsEnabled
    {
        get => GetGlobalBool("notifications-enabled", true);
        set => SetGlobal("notifications-enabled", value);
    }

    public long NotificationCursor
    {
        get => GetAccountLong("notification-cursor", -1);
        set => SetAccount("notification-cursor", value);
    }

    public (double Left, double Top, double Width, double Height, bool Maximized)? WindowBounds
    {
        get
        {
            lock (_lock)
            {
                var w = Double(_global, "win-w", 0);
                var h = Double(_global, "win-h", 0);
                if (w < 360 || h < 420) return null;
                return (
                    Double(_global, "win-x", 100),
                    Double(_global, "win-y", 80),
                    w,
                    h,
                    Bool(_global, "win-max", false));
            }
        }
        set
        {
            if (value is null) return;
            lock (_lock)
            {
                _global["win-x"] = value.Value.Left;
                _global["win-y"] = value.Value.Top;
                _global["win-w"] = value.Value.Width;
                _global["win-h"] = value.Value.Height;
                _global["win-max"] = value.Value.Maximized;
                SaveFile(_globalPath, _global);
            }
        }
    }

    // Per-account helpers (tags, favorites, dismissed failed turns, plan mode)
    public List<SessionTag> ReadTags()
    {
        lock (_lock) return SessionTag.Read(_account);
    }

    public void SaveTags(IEnumerable<SessionTag> tags)
    {
        lock (_lock)
        {
            if (_accountPath is null) throw new IOException("로그인한 계정이 없습니다.");
            var updated = (JsonObject)_account.DeepClone();
            SessionTag.Write(updated, tags);
            WriteFile(_accountPath, updated);
            _account = updated;
        }
    }

    public record Favorite(string Label, string Prompt);

    public List<Favorite> GetFavorites()
    {
        lock (_lock)
        {
            if (_account["suggestions"] is JsonArray)
                return Rows(_account, "suggestions").Select(r => new Favorite(Str(r, "label"), Str(r, "prompt"))).Take(3).ToList();
            if (_account.ContainsKey("favorites"))
                return Strings(_account, "favorites").Take(3).Select(p => new Favorite(p, p)).ToList();
            return new()
            {
                new("📝 이번 주 할 일 정리", "이번 주 할 일을 우선순위별로 정리해 줘."),
                new("📅 오늘 일정 · 예약 확인", "오늘 예정된 일정과 예약 내역을 알려줘."),
                new("🖥️ Ubuntu Runner 상태", "현재 Ubuntu Runner 저장공간과 실행 상태를 확인해 줘.")
            };
        }
    }

    public void SetFavorites(IEnumerable<Favorite> favorites)
    {
        lock (_lock)
        {
            var rows = new JsonArray();
            foreach (var entry in favorites.Where(f => !string.IsNullOrWhiteSpace(f.Prompt)).Take(3))
                rows.Add(Obj("label", string.IsNullOrWhiteSpace(entry.Label) ? entry.Prompt : entry.Label.Trim(), "prompt", entry.Prompt.Trim()));
            _account["suggestions"] = rows;
            _account.Remove("favorites");
            SaveAccount();
        }
    }

    public HashSet<string> GetDismissedTurns()
    {
        lock (_lock)
        {
            return new HashSet<string>(Strings(_account, "dismissed-turns"), StringComparer.Ordinal);
        }
    }

    public void SetDismissedTurn(string turnId, bool dismissed)
    {
        lock (_lock)
        {
            var set = new HashSet<string>(Strings(_account, "dismissed-turns"), StringComparer.Ordinal);
            if (dismissed) set.Add(turnId);
            else set.Remove(turnId);
            _account["dismissed-turns"] = ToNode(set);
            SaveAccount();
        }
    }

    public string GetGlobalString(string key, string fallback = "")
    {
        lock (_lock) return Str(_global, key, fallback);
    }

    public int GetGlobalInt(string key, int fallback = 0)
    {
        lock (_lock) return Int(_global, key, fallback);
    }

    public bool GetGlobalBool(string key, bool fallback = false)
    {
        lock (_lock) return Bool(_global, key, fallback);
    }

    public void SetGlobal(string key, object? value)
    {
        lock (_lock)
        {
            _global[key] = ToNode(value);
            SaveFile(_globalPath, _global);
        }
    }

    public long GetAccountLong(string key, long fallback = 0)
    {
        lock (_lock) return Long(_account, key, fallback);
    }

    public void SetAccount(string key, object? value)
    {
        lock (_lock)
        {
            _account[key] = ToNode(value);
            SaveAccount();
        }
    }

    private void SaveAccount()
    {
        if (!string.IsNullOrEmpty(_accountPath))
            SaveFile(_accountPath, _account);
    }

    private static JsonObject LoadFile(string path)
    {
        try
        {
            if (File.Exists(path))
                return ParseObject(File.ReadAllText(path, Encoding.UTF8));
        }
        catch
        {
            // Ignore corrupted file
        }
        return new JsonObject();
    }

    private static void SaveFile(string path, JsonObject obj)
    {
        try { WriteFile(path, obj); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
    }

    private static void WriteFile(string path, JsonObject obj)
    {
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, obj.ToJsonString(new JsonSerializerOptions(JsonSerializerOptions.Default)
            { WriteIndented = true }), Encoding.UTF8);
        File.Move(tmp, path, overwrite: true);
    }
}
