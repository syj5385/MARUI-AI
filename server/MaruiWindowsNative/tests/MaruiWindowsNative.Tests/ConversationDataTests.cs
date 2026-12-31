using System.Net;
using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class ConversationDataTests
{
    [Fact]
    public void ReadsGatewayAnswerWithoutDuplicatingProgress()
    {
        var turn = ParseObject("""{"message":{"content":"확인 중\n\n**답변**","progress":"확인 중"},"output":{"content":"old"}}""");
        Assert.Equal("**답변**", ConversationData.Answer(turn));
        Assert.NotEmpty(MarkdownDocumentParser.Parse(ConversationData.Answer(turn)));
        Assert.Equal("legacy", ConversationData.Answer(Obj("output", Obj("content", "legacy"))));
        Assert.Equal("진행 중", ConversationData.Answer(Obj("message", Obj("content", "진행 중", "progress", "진행 중"))));
    }

    [Fact]
    public async Task StreamUsesRealEventNamesAndPreservesWhitespace()
    {
        var stream = new StringReader("id: 1\nevent: message.delta\ndata: {\"delta\":\"안녕\"}\n\n" +
            "id: 2\nevent: message.delta\ndata: {\"delta\":\" 하세요\"}\n\nid: 3\nevent: turn.completed\ndata: {}\n\n");
        string answer = "";
        bool finished = false;
        await EventStreamParser.ReadAsync(stream, 0, (_, type, raw) =>
        {
            answer += ConversationData.Delta(type, ParseObject(raw));
            finished = ConversationData.Terminal(type);
            return Task.FromResult(!finished);
        });
        Assert.True(finished);
        Assert.Equal("안녕 하세요", answer);
    }

    private sealed class HistoryPages : HttpMessageHandler
    {
        public int Calls;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            Calls++;
            Assert.Equal(HttpMethod.Get, request.Method);
            Assert.Contains("limit=30&recent=topics",request.RequestUri!.Query);
            var page = request.RequestUri.Query.EndsWith("cursor=prior")
                ? """{"data":[{"turn_id":"first"}],"next_cursor":null}"""
                : """{"data":[{"turn_id":"last","message":{"content":"마지막 답변"}}],"next_cursor":"prior"}""";
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(page) });
        }
    }

    [Fact]
    public async Task PagesThroughHistoryAndKeepsPendingTurnsOnce()
    {
        using var handler = new HistoryPages();
        using var gateway = new GatewayClient("https://gateway.test", handler);
        var session = ParseObject("""{"pending_turns":[{"turn_id":"last"},{"turn_id":"new","status":"running"}]}""");
        var latest = await ConversationData.HistoryAsync(gateway,"sess_test",session,true);
        Assert.Equal(1,handler.Calls);
        Assert.Equal(2,latest.Turns.Count);
        Assert.Equal("마지막 답변",ConversationData.Answer(latest.Turns[0]));
        Assert.True(IsRunning(latest.Turns[1]));
        var older = await ConversationData.HistoryAsync(gateway,"sess_test",session,true,latest.Cursor);
        Assert.Single(older.Turns);
        Assert.Empty(older.Cursor);
        Assert.Equal(2,handler.Calls);
    }

    [Fact]
    public void ActivePinnedConversationIsNeverDuplicatedInGeneral()
    {
        var first = Obj("session_id", "a", "pinned_at", "2026-10-03T10:00:00Z");
        var second = Obj("session_id", "b", "pinned_at", "2026-10-04T10:00:00Z");
        var regular = Obj("session_id", "c", "pinned_at", null);
        var shared = ConversationData.SharedSession(Obj("shared_session_id", "d", "friend_name", "친구", "session_name", ""));
        Assert.Equal("d", SessionId(shared));
        Assert.Equal("친구", Str(shared, "name"));
        var sessions = new[] { first, second, regular, shared };
        var list = ConversationData.Sections(sessions, first);
        Assert.Equal(new[] { first, second }, list.Pinned);
        Assert.Same(regular, Assert.Single(list.Regular));
        Assert.Same(second, ConversationData.Sections(sessions, shared).Pinned[0]);
        Assert.Equal("2시간 전", ConversationData.Age(Obj("last_message_at", "2026-12-01T06:30:00Z"),
            DateTimeOffset.Parse("2026-12-01T08:32:00Z")));
    }

    [Fact]
    public void TagColorAndMembershipSurviveRestartAndLegacyMigration()
    {
        var dir = Directory.CreateTempSubdirectory();
        try
        {
            var prefs = new LocalPreferences(dir.FullName);
            prefs.BindAccount("test");
            Assert.Equal(3, prefs.GetFavorites().Count);
            prefs.SetFavorites(new[] { new LocalPreferences.Favorite("요약", "오늘 일정을 요약해 줘") });
            prefs.SetAccount("session-tags", ParseObject("""{"a":["일상"],"b":["일상"]}"""));
            var old = Assert.Single(prefs.ReadTags());
            Assert.Equal(2, old.Members.Count);
            prefs.SaveTags(new[] { old with { Name = "집", Color = "#123456" }, new SessionTag("새 태그", "#888888", new()) });
            var restored = new LocalPreferences(dir.FullName);
            restored.BindAccount("test", "https://other.test");
            Assert.Empty(restored.ReadTags());
            restored.BindAccount("test");
            var shortcut = Assert.Single(restored.GetFavorites());
            Assert.Equal("요약", shortcut.Label);
            Assert.Equal("오늘 일정을 요약해 줘", shortcut.Prompt);
            var tags = restored.ReadTags();
            Assert.Equal(2, tags.Count);
            Assert.Equal("#123456", tags[0].Color);
            Assert.Equal("집", tags[0].Name);
            Assert.True(tags[0].Members.SetEquals(new[] { "a", "b" }));
            restored.SaveTags(tags.Skip(1));
            Assert.Empty(Assert.Single(restored.ReadTags()).Members);
        }
        finally { dir.Delete(true); }
    }
}
