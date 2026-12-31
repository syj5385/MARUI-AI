using System.Text.Json;
using System.Text.RegularExpressions;

namespace MaruiWindowsNative.Core.Services;

/// <summary>Public release traffic uses system HTTPS trust without any Gateway session.</summary>
public sealed class GitHubReleases
{
    public const string Repository = "syj5385/MARUI-AI";
    private static readonly HttpClient Public = new(new SocketsHttpHandler
    {
        UseCookies = false, MaxAutomaticRedirections = 4,
        ConnectTimeout = TimeSpan.FromSeconds(10),
        PooledConnectionLifetime = TimeSpan.FromMinutes(5)
    });
    private readonly HttpClient _client;

    public GitHubReleases(HttpClient? client = null) => _client = client ?? Public;

    private async Task<HttpResponseMessage> GetAsync(Uri url, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get,url);
        req.Headers.UserAgent.ParseAdd("MaruiWindowsNative/1");
        var response = await _client.SendAsync(req,HttpCompletionOption.ResponseHeadersRead,ct);
        if (response.IsSuccessStatusCode) return response;
        using (response) response.EnsureSuccessStatusCode();
        throw new InvalidDataException();
    }

    private async Task<JsonElement> JsonAsync(Uri uri, int limit, CancellationToken ct)
    {
        using var response = await GetAsync(uri,ct);
        await response.Content.LoadIntoBufferAsync(limit).WaitAsync(ct);
        return JsonSerializer.Deserialize<JsonElement>(await response.Content.ReadAsByteArrayAsync(ct));
    }

    public async Task<WindowsUpdate?> CheckAsync(CancellationToken ct)
    {
        const string manifest = "windows-update.json";
        for (int page=1; page<=10; page++)
        {
            var list = await JsonAsync(new Uri($"https://api.github.com/repos/{Repository}/releases?per_page=30&page={page}"),
                4*1024*1024,ct);
            foreach (var release in list.EnumerateArray())
            {
                if (release.GetProperty("draft").GetBoolean() || release.GetProperty("prerelease").GetBoolean()) continue;
                var names = release.GetProperty("assets").EnumerateArray()
                    .Select(a=>a.GetProperty("name").GetString()).ToHashSet(StringComparer.Ordinal);
                if (!names.Contains(manifest)) continue;
                var tag = release.GetProperty("tag_name").GetString()!;
                if (!Regex.IsMatch(tag,@"\A[A-Za-z0-9][A-Za-z0-9_.-]*\z")) throw new InvalidDataException();
                var folder = new Uri($"https://github.com/{Repository}/releases/download/{tag}/");
                var update = WindowsUpdate.Read(await JsonAsync(new Uri(folder,manifest),32768,ct));
                var file = $"MaruiWindowsNative-Setup-{update.Version}.exe";
                if (!names.Contains(file)) throw new InvalidDataException("설치 파일이 누락되었습니다.");
                return update with { Installer = new Uri(folder,file) };
            }
            if (list.GetArrayLength()<30) return null;
        }
        throw new InvalidDataException("Windows 릴리스를 찾지 못했습니다.");
    }

    public async Task DownloadAsync(WindowsUpdate release,string path,IProgress<int> progress,CancellationToken ct)
    {
        using var response = await GetAsync(release.Installer ?? throw new InvalidDataException(),ct);
        await using var output = new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,81920,true);
        await release.SaveAsync(await response.Content.ReadAsStreamAsync(ct),output,progress,ct);
    }
}
