using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed class GatewayFailureException : IOException
{
    public int StatusCode { get; }
    public string ErrorCode { get; }
    public string Detail { get; }
    public int RetryAfterSeconds { get; }

    public GatewayFailureException(int status, JsonObject error, int retryAfter)
        : base(BuildMessage(status, error))
    {
        StatusCode = status;
        ErrorCode = Str(error, "code");
        Detail = Str(error, "message");
        RetryAfterSeconds = retryAfter;
    }

    private static string BuildMessage(int status, JsonObject error)
    {
        var detail = Str(error, "message");
        return string.IsNullOrWhiteSpace(detail) ? $"Gateway 응답 · HTTP {status}" : detail;
    }
}

public sealed partial class GatewayClient : IDisposable
{
    public const string DefaultOrigin = "https://58.232.206.129:5447";
    public const string SessionsPath = "/v1/sessions";
    public const string AutomationPath = "/v1/sessions/automation";
    public const string GeneralSettingsPath = "/v1/settings/general";
    public const string ToolLibraryPath = "/v1/tool-library";
    public const string SkillsPath = "/v1/skills";
    public const string RunnerPath = "/v1/settings/general/runner/";
    public const string CalendarPath = "/v1/sessions/automation/calendar";
    public const string InboxPath = "/v1/sessions/automation/inbox";
    public const string StoragePath = "/v1/settings/general/storage";
    public const string VaultPath = "/v1/tool-library/vault";
    public const string ImprovementsPath = "/v1/improvements";
    public const string FirstSetupPath = "/v1/settings/first-setup";

    private readonly string _origin;
    private readonly X509Certificate2? _selectedRoot;
    private readonly HttpClient _http;
    private readonly HttpClient _streamHttp;
    private volatile string? _cookie;
    private volatile bool _closed;

    public string Origin => _origin;
    public string ChatUrl => _origin + "/conversions";
    public string KeysUrl => _origin + "/keys";
    public string GuidesUrl => _origin + "/guides";
    public bool HasSessionCookie => !string.IsNullOrEmpty(_cookie);

    [GeneratedRegex(@"^[A-Za-z0-9._~-]{1,256}$")]
    private static partial Regex GatewayKeyPattern();

    [GeneratedRegex(@"^/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}/artifacts/[0-9]+$")]
    private static partial Regex ArtifactPathPattern();

    [GeneratedRegex(@"^(/v1/sessions/sess_[a-f0-9]{32}/turns/turn_[a-f0-9]{32}/(artifacts/[0-9]+(\?save_theme=(light|dark))?|images/(assistant|user)/[0-9]+|uploads/[0-9]+)(\?(preview=true(&thumb=true)?|original_image=true|thumb=true))?|/v1/settings/general/runner/download/[a-f0-9]{32}|/v1/skills/export\?skill_id=[a-zA-Z0-9_-]+&revision=[0-9]+&backup=(true|false)|/conversions/update\.md)$")]
    private static partial Regex DownloadPathPattern();

    public static bool TryNormalizeOrigin(string? value, out string origin)
    {
        origin = "";
        string input = value?.Trim() ?? "";
        bool explicitScheme = input.StartsWith("https://", StringComparison.OrdinalIgnoreCase);
        string authority = explicitScheme ? input[8..] : input;
        if (authority.EndsWith('/')) authority = authority[..^1];
        if (authority.Length == 0 || authority.EndsWith(':') ||
            authority.Any(ch => char.IsWhiteSpace(ch) || char.IsControl(ch) || "/\\@?#%".Contains(ch)) ||
            !Uri.TryCreate("https://" + authority, UriKind.Absolute, out var uri) ||
            uri.HostNameType is not (UriHostNameType.Dns or UriHostNameType.IPv4 or UriHostNameType.IPv6) ||
            uri.Port == 0 || uri.UserInfo.Length != 0 || uri.AbsolutePath != "/")
            return false;
        bool hasPort = authority.LastIndexOf(':') > authority.LastIndexOf(']');
        int port = explicitScheme || hasPort ? uri.Port : 5447;
        origin = new UriBuilder("https", uri.IdnHost, port).Uri.GetLeftPart(UriPartial.Authority);
        return true;
    }

    public GatewayClient(string origin = DefaultOrigin, HttpMessageHandler? customHandler = null, GatewayTrust? trust = null)
    {
        if (!TryNormalizeOrigin(origin, out var normalized))
            throw new ArgumentException("올바른 HTTPS 서버 주소를 입력하세요.", nameof(origin));
        _origin = normalized;
        _selectedRoot = (trust ?? GatewayTrust.Windows).OpenRoot();

        HttpMessageHandler MakeHandler()
        {
            if (customHandler is not null) return customHandler;
            var handler = new SocketsHttpHandler
            {
                AllowAutoRedirect = false,
                UseCookies = false,
                ConnectTimeout = TimeSpan.FromSeconds(10),
                PooledConnectionLifetime = TimeSpan.FromMinutes(5),
                SslOptions = GatewayTrust.TlsOptions(_selectedRoot)
            };
            return handler;
        }

        _http = new HttpClient(MakeHandler(), disposeHandler: customHandler is null)
        {
            Timeout = TimeSpan.FromSeconds(180)
        };
        _streamHttp = new HttpClient(MakeHandler(), disposeHandler: customHandler is null)
        {
            Timeout = Timeout.InfiniteTimeSpan
        };
    }

    public static bool IsValidKeyFormat(string? key) =>
        !string.IsNullOrEmpty(key) && GatewayKeyPattern().IsMatch(key);

    public static bool IsArtifactPath(string? path) =>
        !string.IsNullOrEmpty(path) && ArtifactPathPattern().IsMatch(path);

    public static bool IsAllowedDownloadPath(string? path) =>
        !string.IsNullOrEmpty(path) && DownloadPathPattern().IsMatch(path);

    public async Task LoginAsync(string key, CancellationToken ct = default)
    {
        try
        {
            await LoginCoreAsync(key, ct);
        }
        catch (HttpRequestException ex) when (ex.GetBaseException() is GatewayCertificateException certError)
        {
            throw new IOException(certError.Message, ex);
        }
        catch (HttpRequestException ex) when (ex.HttpRequestError == HttpRequestError.SecureConnectionError)
        {
            throw new IOException("TLS 연결에 실패했습니다. 서버의 HTTPS 주소, 포트와 인증서 설정을 확인하세요.", ex);
        }
    }

    private async Task LoginCoreAsync(string key, CancellationToken ct)
    {
        if (!IsValidKeyFormat(key))
            throw new IOException("Gateway 키를 확인하세요.");

        using var req = CreateRequest(HttpMethod.Post, "/v1/browser/login", bearer: key);
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);

        ReadSessionCookie(resp, "__Host-llm-chat=");
    }

    public async Task AdminLoginAsync(string password, CancellationToken ct = default)
    {
        if (HasSessionCookie) throw new InvalidOperationException("별도 관리 세션이 필요합니다.");
        using var req = CreateRequest(HttpMethod.Post, "/v1/admin/login",
            new JsonObject { ["password"] = password });
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);
        ReadSessionCookie(resp, "__Host-llm-admin=");
    }

    private void ReadSessionCookie(HttpResponseMessage resp, string prefix)
    {
        if (resp.Headers.TryGetValues("Set-Cookie", out var setCookies))
        {
            foreach (var raw in setCookies)
            {
                if (raw.StartsWith(prefix, StringComparison.Ordinal))
                {
                    _cookie = raw.Split(';', 2)[0];
                    break;
                }
            }
        }

        if (string.IsNullOrEmpty(_cookie))
            throw new IOException("로그인 정보를 확인할 수 없습니다.");
    }

    public async Task LogoutAsync()
    {
        var saved = _cookie;
        _cookie = null;
        if (string.IsNullOrEmpty(saved)) return;
        try
        {
            using var req = CreateRequest(HttpMethod.Post, saved.StartsWith("__Host-llm-admin=", StringComparison.Ordinal)
                ? "/v1/admin/logout" : "/v1/browser/logout");
            req.Headers.TryAddWithoutValidation("Cookie", saved);
            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(5));
            using var resp = await _http.SendAsync(req, cts.Token);
        }
        catch
        {
            // Ignore logout transport errors
        }
    }

    public Task<JsonObject> GetAsync(string path, CancellationToken ct = default) =>
        RequestJsonAsync(HttpMethod.Get, path, null, null, ct);

    public Task<JsonObject> PostAsync(string path, JsonNode? body = null, string? idempotencyKey = null, CancellationToken ct = default) =>
        RequestJsonAsync(HttpMethod.Post, path, body, idempotencyKey, ct);

    public Task<JsonObject> PutAsync(string path, JsonNode? body = null, CancellationToken ct = default) =>
        RequestJsonAsync(HttpMethod.Put, path, body, null, ct);

    public async Task<JsonObject> SetPinnedAsync(string sessionId, bool pinned, CancellationToken ct = default)
    {
        var path = SessionsPath + "/" + Uri.EscapeDataString(sessionId);
        var body = Obj("pinned", pinned);
        try { return await RequestJsonAsync(HttpMethod.Post, path + "/pin", body, null, ct); }
        catch (GatewayFailureException ex) when (ex.StatusCode is 404 or 405)
        {
            return await PatchAsync(path, body, ct);
        }
    }

    public Task<JsonObject> PatchAsync(string path, JsonNode? body = null, CancellationToken ct = default) =>
        RequestJsonAsync(HttpMethod.Patch, path, body, null, ct);

    public Task<JsonObject> DeleteAsync(string path, CancellationToken ct = default) =>
        RequestJsonAsync(HttpMethod.Delete, path, null, null, ct);

    public async Task<JsonObject> BearerRequestAsync(
        HttpMethod method,
        string path,
        string bearerKey,
        JsonNode? body = null,
        CancellationToken ct = default)
    {
        using var req = CreateRequest(method, path, body: body, bearer: bearerKey);
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);
        var text = await resp.Content.ReadAsStringAsync(ct);
        return ParseObject(text);
    }

    public async Task<JsonObject> ConsentAsync(
        string path,
        JsonObject body,
        string nonce,
        string decision,
        CancellationToken ct = default)
    {
        using var req = CreateRequest(HttpMethod.Post, path, body: body);
        req.Headers.TryAddWithoutValidation("X-Tool-Consent", nonce);
        req.Headers.TryAddWithoutValidation("X-Tool-Decision", decision);
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);
        return ParseObject(await resp.Content.ReadAsStringAsync(ct));
    }

    public async Task<JsonObject> SaveDocumentAsync(
        string path,
        string content,
        JsonNode? expectedRevision,
        CancellationToken ct = default)
    {
        var body = Obj("content", content, "expected_revision", expectedRevision);
        byte[] serialized = Encoding.UTF8.GetBytes(body.ToJsonString());
        if (!path.Contains("/documents/", StringComparison.Ordinal) || serialized.Length < 120_000)
            return await PutAsync(path, body, ct);

        string uploadId = Uid();
        byte[] rawBytes = Encoding.UTF8.GetBytes(content);
        string sha256 = Convert.ToHexString(SHA256.HashData(rawBytes)).ToLowerInvariant();
        string uploadPath = path.Replace("/documents/", "/uploads/", StringComparison.Ordinal);

        for (int offset = 0; offset < rawBytes.Length; offset += 48_000)
        {
            int count = Math.Min(48_000, rawBytes.Length - offset);
            var chunkBody = Obj(
                "upload", uploadId,
                "expected_revision", expectedRevision,
                "sha256", sha256,
                "offset", offset,
                "chunk", Convert.ToBase64String(rawBytes, offset, count),
                "final", offset + count == rawBytes.Length);
            var response = await PutAsync(uploadPath, chunkBody, ct);
            if (response.ContainsKey("revision")) return response;
        }
        throw new IOException("문서 저장 결과를 확인하지 못했습니다.");
    }

    public Task<JsonObject> SubmitFirstSetupAsync(string sessionId, bool later, string name, string address, string personality)
    {
        var body = later ? Obj("later", true)
            : Obj("name", name.Trim(), "address", address.Trim(), "personality", personality.Trim());
        if (sessionId.Length > 0) body["session_id"] = sessionId;
        return PostAsync(FirstSetupPath, body);
    }

    public Task<JsonObject> EditIntentChipAsync(string sessionId, string turnId, string title, IEnumerable<string> keywords) =>
        PutAsync($"{SessionsPath}/{sessionId}/turns/{turnId}/intent-chip",
            IntentTimelineGrouper.BuildEditChipPayload(title, keywords));

    public async Task<JsonObject> PostChatAsync(
        string sessionPath,
        JsonObject payload,
        IReadOnlyList<LocalAttachment> attachments,
        string idempotencyKey,
        CancellationToken ct = default)
    {
        var (headerBody, parts) = AttachmentPacker.PrepareUpload(payload, attachments);
        if (parts.Count == 0)
            return await PostAsync(sessionPath + "/chat", headerBody, idempotencyKey, ct);

        var lengths = new List<long>();
        foreach (var item in attachments)
        {
            if (item.JpegFrames is { Count: > 0 })
                lengths.AddRange(item.JpegFrames.Select(f => (long)f.Length));
            else if (item.Bytes is { } bytes)
                lengths.Add(bytes.Length);
            else if (!string.IsNullOrEmpty(item.FilePath))
                lengths.Add(item.SizeBytes);
        }

        using var req = CreateRequest(HttpMethod.Post, sessionPath + "/chat", idempotencyKey: idempotencyKey);
        req.Content = AttachmentPacker.BuildMaruiChatContent(headerBody, parts, lengths);
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);
        return ParseObject(await resp.Content.ReadAsStringAsync(ct));
    }

    public async Task<byte[]> DownloadBytesAsync(string path, int maxBytes = 16 * 1024 * 1024, CancellationToken ct = default)
    {
        if (!IsAllowedDownloadPath(path))
            throw new IOException("올바른 첨부 주소가 아닙니다.");

        using var req = CreateRequest(HttpMethod.Get, path, accept: "*/*");
        using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        await using var stream = await resp.Content.ReadAsStreamAsync(ct);
        return await ReadLimitedAsync(stream, maxBytes, ct);
    }

    public async Task DownloadToFileAsync(string path, string destinationPath, CancellationToken ct = default)
    {
        if (!IsAllowedDownloadPath(path))
            throw new IOException("올바른 첨부 주소가 아닙니다.");

        using var req = CreateRequest(HttpMethod.Get, path, accept: "*/*");
        using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        long? expected = resp.Content.Headers.ContentLength;

        await using var source = await resp.Content.ReadAsStreamAsync(ct);
        await using var dest = File.Create(destinationPath);
        await source.CopyToAsync(dest, 65536, ct);
        await dest.FlushAsync(ct);

        if (expected.HasValue && dest.Length != expected.Value)
            throw new IOException("다운로드가 중단됐습니다.");
    }

    public async Task<string> UpdateNotesAsync(Func<string?> savedKeyProvider, CancellationToken ct = default)
    {
        const string path = "/conversions/update.md";
        const int limit = 8 * 1024 * 1024;
        try
        {
            var bytes = await DownloadBytesAsync(path, limit, ct);
            return Encoding.UTF8.GetString(bytes);
        }
        catch (GatewayFailureException ex) when (ex.StatusCode is 401 or 403)
        {
            var key = savedKeyProvider();
            if (string.IsNullOrEmpty(key)) throw;
            using var req = CreateRequest(HttpMethod.Get, path, bearer: key, accept: "*/*");
            using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
            await EnsureSuccessAsync(resp, ct);
            await using var stream = await resp.Content.ReadAsStreamAsync(ct);
            var bytes = await ReadLimitedAsync(stream, limit, ct);
            return Encoding.UTF8.GetString(bytes);
        }
    }

    public async Task<string> FetchHtmlPreviewAsync(string artifactPath, CancellationToken ct = default)
    {
        if (!IsArtifactPath(artifactPath))
            throw new IOException("잘못된 미리보기 주소입니다.");

        using var req = CreateRequest(HttpMethod.Get, artifactPath + "?preview=true", accept: "text/html,*/*");
        req.Headers.TryAddWithoutValidation("Sec-Fetch-Dest", "iframe");
        using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        var mime = resp.Content.Headers.ContentType?.MediaType?.ToLowerInvariant() ?? "";
        if (mime != "text/html")
            throw new IOException("지원하지 않는 미리보기 형식입니다.");
        await using var stream = await resp.Content.ReadAsStreamAsync(ct);
        var bytes = await ReadLimitedAsync(stream, 4 * 1024 * 1024, ct);
        return Encoding.UTF8.GetString(bytes);
    }

    public async Task<byte[]> FetchLiveFrameAsync(string artifactPath, CancellationToken ct = default)
    {
        if (!IsArtifactPath(artifactPath))
            throw new IOException("잘못된 실시간 미리보기 주소입니다.");

        using var req = CreateRequest(HttpMethod.Post, artifactPath + "/live", accept: "*/*");
        using var resp = await _http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        await using var stream = await resp.Content.ReadAsStreamAsync(ct);
        return await ReadLimitedAsync(stream, 8 * 1024 * 1024, ct);
    }

    public async Task<long> StreamEventsAsync(
        string turnPath,
        long cursor,
        Func<long, string, string, Task<bool>> onEvent,
        CancellationToken ct = default)
    {
        using var req = CreateRequest(HttpMethod.Get, turnPath + "/events?work=true", accept: "text/event-stream");
        if (cursor > 0) req.Headers.TryAddWithoutValidation("Last-Event-ID", cursor.ToString());
        using var resp = await _streamHttp.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        await using var stream = await resp.Content.ReadAsStreamAsync(ct);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        return await EventStreamParser.ReadAsync(reader, cursor, onEvent, ct);
    }

    public async Task StreamReportsAsync(
        string turnPath,
        Func<long, string, string, Task<bool>> onEvent,
        CancellationToken ct = default)
    {
        using var req = CreateRequest(HttpMethod.Get, turnPath + "/progress", accept: "text/event-stream");
        using var resp = await _streamHttp.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, ct);
        await EnsureSuccessAsync(resp, ct);
        await using var stream = await resp.Content.ReadAsStreamAsync(ct);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        await EventStreamParser.ReadAsync(reader, 0, onEvent, ct);
    }

    private async Task<JsonObject> RequestJsonAsync(
        HttpMethod method,
        string path,
        JsonNode? body,
        string? idempotencyKey,
        CancellationToken ct)
    {
        using var req = CreateRequest(method, path, body: body, idempotencyKey: idempotencyKey);
        using var resp = await _http.SendAsync(req, ct);
        await EnsureSuccessAsync(resp, ct);
        var text = await resp.Content.ReadAsStringAsync(ct);
        return ParseObject(text);
    }

    private HttpRequestMessage CreateRequest(
        HttpMethod method,
        string path,
        JsonNode? body = null,
        string? bearer = null,
        string? idempotencyKey = null,
        string accept = "application/json")
    {
        if (_closed || !path.StartsWith('/') || path.StartsWith("//", StringComparison.Ordinal) || path.Contains("..", StringComparison.Ordinal) || path.Contains('\\'))
            throw new IOException("요청이 만료됐거나 올바르지 않은 경로입니다.");

        var req = new HttpRequestMessage(method, _origin + path);
        req.Headers.TryAddWithoutValidation("Origin", _origin);
        req.Headers.TryAddWithoutValidation("X-Chat-Client", "web");
        req.Headers.TryAddWithoutValidation("X-Marui-Client", "windows-native");
        req.Headers.TryAddWithoutValidation("Accept", accept);

        if (!string.IsNullOrEmpty(bearer))
            req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", bearer);
        else if (!string.IsNullOrEmpty(_cookie))
            req.Headers.TryAddWithoutValidation("Cookie", _cookie);

        if (!string.IsNullOrEmpty(idempotencyKey))
            req.Headers.TryAddWithoutValidation("Idempotency-Key", idempotencyKey);

        if (body is not null)
        {
            var json = body.ToJsonString();
            var bytes = Encoding.UTF8.GetBytes(json);
            if (bytes.Length > 72 * 1024 * 1024)
                throw new IOException("첨부 파일을 나누어 보내세요.");
            req.Content = new ByteArrayContent(bytes);
            req.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json") { CharSet = "utf-8" };
        }

        return req;
    }

    private static async Task EnsureSuccessAsync(HttpResponseMessage resp, CancellationToken ct)
    {
        if (resp.IsSuccessStatusCode) return;
        int retryAfter = 0;
        if (resp.Headers.RetryAfter?.Delta is { } delta)
            retryAfter = Math.Clamp((int)delta.TotalSeconds, 0, 60);

        JsonObject errObj = new();
        try
        {
            var raw = await resp.Content.ReadAsStringAsync(ct);
            errObj = Child(ParseObject(raw), "error");
        }
        catch
        {
            // Ignore malformed error body
        }
        throw new GatewayFailureException((int)resp.StatusCode, errObj, retryAfter);
    }

    private static async Task<byte[]> ReadLimitedAsync(Stream stream, int maxBytes, CancellationToken ct)
    {
        using var ms = new MemoryStream();
        var buffer = new byte[16384];
        int n;
        while ((n = await stream.ReadAsync(buffer, ct)) > 0)
        {
            if (ms.Length + n > maxBytes)
                throw new IOException("파일 또는 응답이 허용 크기를 초과합니다.");
            ms.Write(buffer, 0, n);
        }
        return ms.ToArray();
    }

    public void Dispose()
    {
        _closed = true;
        _http.Dispose();
        _streamHttp.Dispose();
        _selectedRoot?.Dispose();
    }
}
