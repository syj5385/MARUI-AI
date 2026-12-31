using System.Net;
using System.Text;
using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Services;
using Xunit;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Tests;

public sealed class GatewayAndSseTests
{
    [Fact]
    public async Task KeyManagerUsesOnlyAdminCookieAndEndsItsSession()
    {
        var paths = new List<string>();
        using var handler = new StubHandler(req =>
        {
            var path = req.RequestUri!.AbsolutePath;
            paths.Add(path);
            Assert.Equal("https://gateway.test", req.Headers.GetValues("Origin").Single());
            Assert.Null(req.Headers.Authorization);
            var response = new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{}") };
            if (path == "/v1/admin/login")
            {
                Assert.False(req.Headers.Contains("Cookie"));
                response.Headers.Add("Set-Cookie", "__Host-llm-chat=wrong; Secure; Path=/");
                response.Headers.Add("Set-Cookie", "__Host-llm-admin=example; Secure; Path=/; HttpOnly");
            }
            else Assert.Equal("__Host-llm-admin=example", req.Headers.GetValues("Cookie").Single());
            return response;
        });
        using var client = new GatewayClient("https://gateway.test", handler);
        await client.AdminLoginAsync("example");
        await client.GetAsync("/v1/admin/keys");
        await client.PostAsync("/v1/admin/keys/abc/copy");
        await client.LogoutAsync();
        Assert.False(client.HasSessionCookie);
        Assert.Equal(new[] { "/v1/admin/login", "/v1/admin/keys", "/v1/admin/keys/abc/copy", "/v1/admin/logout" }, paths);
    }

    [Fact]
    public async Task CalendarUsesMonthAndExactOccurrenceAndHandlesApplicationErrors()
    {
        var item = Obj("kind", "personal", "event_id", "evt", "revision", 3, "occurrence", "2026-12-30",
            "start", "2026-12-30T17:00", "end", "2027-01-01T00:00");
        Assert.True(CalendarRequests.OnDay(item, "2026-12-31"));
        Assert.False(CalendarRequests.OnDay(item, "2027-01-01"));
        Assert.Equal(3, Int(CalendarRequests.Change(item, "one"), "revision"));
        Assert.Throws<ArgumentException>(() => CalendarRequests.Change(Obj("kind", "tool"), "all"));
        var list = CalendarRequests.List(new DateTime(2026, 12, 30));
        Assert.Equal("list", Str(list, "action"));
        Assert.Equal("2026-12", Str(list, "month"));
        using var handler = new StubHandler(_ => new HttpResponseMessage(HttpStatusCode.OK)
            { Content = new StringContent("""{"error":"일정이 변경됐습니다."}""") });
        using var gateway = new GatewayClient("https://gateway.test", handler);
        await Assert.ThrowsAsync<InvalidOperationException>(() => CalendarRequests.SendAsync(gateway, list));
    }

    [Theory]
    [InlineData(200)]
    [InlineData(403)]
    [InlineData(405)]
    public async Task PinUsesDedicatedPostAndNeverRetriesForbidden(int status)
    {
        var methods = new List<string>();
        using var handler = new StubHandler(req =>
        {
            methods.Add(req.Method.Method);
            Assert.Equal("/v1/sessions/demo" + (req.Method == HttpMethod.Post ? "/pin" : ""), req.RequestUri!.AbsolutePath);
            Assert.Equal("""{"pinned":true}""", req.Content!.ReadAsStringAsync().GetAwaiter().GetResult());
            return new HttpResponseMessage(req.Method == HttpMethod.Post ? (HttpStatusCode)status : HttpStatusCode.OK)
                { Content = new StringContent("{}") };
        });
        using var gateway = new GatewayClient("https://gateway.test", handler);
        if (status == 403) await Assert.ThrowsAsync<GatewayFailureException>(() => gateway.SetPinnedAsync("demo",true));
        else await gateway.SetPinnedAsync("demo",true);
        Assert.Equal(status == 405 ? new[]{"POST","PATCH"} : new[]{"POST"}, methods);
    }

    private sealed class StubHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> _handler;
        public StubHandler(Func<HttpRequestMessage, HttpResponseMessage> handler) => _handler = handler;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct) =>
            Task.FromResult(_handler(request));
    }

    [Fact]
    public async Task FirstSetupAndChipWritesUseGatewayContracts()
    {
        var requests = new List<(HttpMethod Method, string Path, JsonObject Body)>();
        using var handler = new StubHandler(req =>
        {
            requests.Add((req.Method, req.RequestUri!.AbsolutePath,
                JsonNode.Parse(req.Content!.ReadAsStringAsync().GetAwaiter().GetResult())!.AsObject()));
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{}") };
        });
        using var gateway = new GatewayClient("https://gateway.test", handler);
        await gateway.SubmitFirstSetupAsync("demo", false, " 마루이 ", "사용자", "");
        await gateway.SubmitFirstSetupAsync("", true, "ignored", "ignored", "ignored");
        await gateway.EditIntentChipAsync("demo", "turn1", "일정", new[] { "회의" });
        Assert.Equal(3, requests.Count);
        Assert.All(requests.Take(2), r =>
        {
            Assert.Equal(HttpMethod.Post, r.Method);
            Assert.Equal("/v1/settings/first-setup", r.Path);
        });
        Assert.True(JsonNode.DeepEquals(Obj("session_id", "demo", "name", "마루이", "address", "사용자", "personality", ""), requests[0].Body));
        Assert.True(JsonNode.DeepEquals(Obj("later", true), requests[1].Body));
        Assert.Equal(HttpMethod.Put, requests[2].Method);
        Assert.Equal("/v1/sessions/demo/turns/turn1/intent-chip", requests[2].Path);
        Assert.True(JsonNode.DeepEquals(Obj("title", "일정", "keywords", new[] { "회의" }), requests[2].Body));
    }

    [Theory]
    [InlineData(" Chat.Example.com/ ", "https://chat.example.com:5447")]
    [InlineData("https://chat.example.com:443/", "https://chat.example.com")]
    [InlineData("192.168.0.10:8443", "https://192.168.0.10:8443")]
    [InlineData("[::1]:5447", "https://[::1]:5447")]
    public void NormalizesGatewayOrigin(string input, string expected)
    {
        Assert.True(GatewayClient.TryNormalizeOrigin(input, out var origin));
        Assert.Equal(expected, origin);
    }

    [Theory]
    [InlineData("")]
    [InlineData("http://example.com")]
    [InlineData("https://example.com/keys")]
    [InlineData("example.com?key=secret")]
    [InlineData("name@host")]
    [InlineData("example.com#fragment")]
    [InlineData("example.com:0")]
    [InlineData("example.com:65536")]
    [InlineData("example.com:")]
    [InlineData("https://example.com/../")]
    public void RejectsInvalidAddress(string input)
    {
        Assert.False(GatewayClient.TryNormalizeOrigin(input, out _));
    }

    [Fact]
    public void SavedLoginCannotMoveBetweenHosts()
    {
        var original = GatewayLogin.Decode("gw_test");
        Assert.Equal(GatewayClient.DefaultOrigin, original.Origin);
        var custom = new GatewayLogin("https://gateway.example.com", "gw_test");
        var restored = GatewayLogin.Decode(custom.Encode());
        Assert.Equal("gw_test", restored.KeyFor(custom.Origin));
        Assert.Null(original.KeyFor(custom.Origin));
        Assert.Null(restored.KeyFor(original.Origin));
        Assert.Null(restored.KeyFor(custom.Origin + ":5447"));
        var root = Directory.CreateTempSubdirectory();
        try
        {
            var prefs = new LocalPreferences(root.FullName);
            prefs.BindAccount(original.Key);
            prefs.NotificationCursor = 42;
            prefs.BindAccount(custom.Key, custom.Origin);
            Assert.Equal(-1, prefs.NotificationCursor);
            prefs.BindAccount(original.Key, original.Origin);
            Assert.Equal(42, prefs.NotificationCursor);
        }
        finally { root.Delete(true); }
    }

    [Fact]
    public void ValidatesGatewayKeysAndDownloadPaths()
    {
        Assert.True(GatewayClient.IsValidKeyFormat("gw_abc123._~-"));
        Assert.False(GatewayClient.IsValidKeyFormat(""));
        Assert.False(GatewayClient.IsValidKeyFormat("bad key with spaces"));

        Assert.True(GatewayClient.IsArtifactPath("/v1/sessions/sess_0123456789abcdef0123456789abcdef/turns/turn_0123456789abcdef0123456789abcdef/artifacts/0"));
        Assert.False(GatewayClient.IsArtifactPath("/v1/sessions/bad/artifacts/0"));

        Assert.True(GatewayClient.IsAllowedDownloadPath("/conversions/update.md"));
        Assert.False(GatewayClient.IsAllowedDownloadPath("/etc/passwd"));
    }

    [Fact]
    public async Task LoginExtractsHostCookie()
    {
        const string origin = "https://gateway.example.com:8443";
        using var handler = new StubHandler(req =>
        {
            Assert.Equal(origin + "/v1/browser/login", req.RequestUri!.AbsoluteUri);
            Assert.Equal(origin, req.Headers.GetValues("Origin").Single());
            Assert.Equal("Bearer gw_test_key", req.Headers.Authorization?.ToString());
            var resp = new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent("{}") };
            resp.Headers.Add("Set-Cookie", "__Host-llm-chat=tok123; Path=/; HttpOnly; Secure");
            return resp;
        });
        using var client = new GatewayClient(origin, handler);
        Assert.Equal(origin + "/keys", client.KeysUrl);
        Assert.Equal(origin + "/guides", client.GuidesUrl);
        await client.LoginAsync("gw_test_key");
        Assert.True(client.HasSessionCookie);
    }

    [Fact]
    public async Task EventStreamParserHandlesLiveSnapshotsAndCursorDedup()
    {
        var sse = string.Join("\n", new[]
        {
            "event: work.history",
            "data: {\"items\":[{\"title\":\"Step 1\"}]}",
            "",
            "id: 1",
            "event: delta",
            "data: {\"delta\":\"안녕\"}",
            "",
            "id: 1",
            "event: delta",
            "data: {\"delta\":\"중복\"}",
            "",
            "id: 2",
            "event: delta",
            "data: {\"delta\":\"하세요\"}",
            "",
            ""
        });

        var received = new List<(long Id, string Type, string Data)>();
        using var reader = new StringReader(sse);
        long last = await EventStreamParser.ReadAsync(reader, 0, (id, type, data) =>
        {
            received.Add((id, type, data));
            return Task.FromResult(true);
        });

        Assert.Equal(2, last);
        Assert.Equal(3, received.Count);
        Assert.Equal((0L, "work.history"), (received[0].Id, received[0].Type));
        Assert.Equal(1L, received[1].Id);
        Assert.Equal(2L, received[2].Id);
    }

    [Fact]
    public async Task NotificationPollerAdvancesCursorAndParsesResultTarget()
    {
        long cursor = -1;
        using var handler = new StubHandler(req =>
        {
            Assert.Contains("/v1/sessions/automation/android/notifications", req.RequestUri!.AbsolutePath);
            var body = Obj(
                "cursor", 42,
                "more", false,
                "data", new JsonArray(
                    Obj("id", "n1", "session", "sess_0123456789abcdef0123456789abcdef", "result", "turn_0123456789abcdef0123456789abcdef", "body", "예약 완료", "sound", true)));
            return new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new StringContent(body.ToJsonString(), Encoding.UTF8, "application/json")
            };
        });
        using var client = new GatewayClient("https://58.232.206.129:5447", handler);
        var poller = new NotificationPoller(client, () => "gw_test", () => cursor, c => cursor = c);

        var items = await poller.PollOnceAsync();
        Assert.Single(items);
        Assert.Equal(42, cursor);
        Assert.True(items[0].IsResultTarget);
        Assert.Equal("turn_0123456789abcdef0123456789abcdef", items[0].NavigationTarget);
    }

    [Fact]
    public async Task AttachmentPackerBuildsMaruiChatFraming()
    {
        var frame = new byte[] { 0xFF, 0xD8, 0xFF, 0xD9 };
        var att = new LocalAttachment { Name = "photo.jpg", Kind = "image", SizeBytes = 4, JpegFrames = new List<byte[]> { frame } };
        var (header, parts) = AttachmentPacker.PrepareUpload(Obj("message", "hi"), new[] { att });

        Assert.Single(parts);
        Assert.True(Bool(header, "keep_original"));
        var content = AttachmentPacker.BuildMaruiChatContent(header, parts, new long[] { frame.Length });
        Assert.Equal("application/vnd.marui.chat", content.Headers.ContentType?.MediaType);
        var raw = await content.ReadAsByteArrayAsync();
        var nl = Array.IndexOf(raw, (byte)'\n');
        Assert.True(nl > 0);
        Assert.Equal(frame, raw[(nl + 1)..]);
    }
}
