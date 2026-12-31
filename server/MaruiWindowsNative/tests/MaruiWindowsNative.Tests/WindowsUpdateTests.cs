using System.Security.Cryptography;
using System.Text.Json;
using MaruiWindowsNative.Core.Services;
using Xunit;

public class WindowsUpdateTests
{
    private sealed class Feed : HttpMessageHandler
    {
        public readonly List<string> Paths = [];
        public bool Limit;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage req,CancellationToken ct)
        {
            Assert.Null(req.Headers.Authorization);
            Assert.False(req.Headers.Contains("Cookie"));
            var url=req.RequestUri!;
            Paths.Add(url.AbsoluteUri);
            if (Limit) return Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.TooManyRequests));
            string data;
            if (url.Host=="api.github.com")
            {
                var releases=new List<object>();
                object Row(string tag,string name,bool draft=false,bool prerelease=false) =>
                    new { tag_name=tag, draft, prerelease, assets=new[]{new { name }} };
                if (url.Query.EndsWith("page=1"))
                {
                    releases.Add(Row("test","windows-update.json",true));
                    releases.Add(Row("preview","windows-update.json",false,true));
                    while (releases.Count < 30) releases.Add(Row("v1.0.0","android-update.json"));
                }
                else releases.Add(Row("v1.1.47","windows-update.json"));
                data=JsonSerializer.Serialize(releases);
            }
            else
            {
                Assert.Equal("https://github.com/syj5385/MARUI-AI/releases/download/v1.1.47/windows-update.json",url.AbsoluteUri);
                data=JsonSerializer.Serialize(new { payload=new byte[]{1}, signature=new byte[384] });
            }
            return Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.OK){Content=new StringContent(data)});
        }
    }

    [Fact]
    public async Task WindowsOnlyContactsGitHubAndRejectsInvalidMetadata()
    {
        var feed=new Feed();
        using var client=new HttpClient(feed);
        var releases=new GitHubReleases(client);
        await Assert.ThrowsAsync<InvalidDataException>(()=>releases.CheckAsync(default));
        Assert.Equal(3,feed.Paths.Count);
        feed.Limit=true;
        await Assert.ThrowsAsync<HttpRequestException>(()=>releases.CheckAsync(default));
        Assert.Equal(4,feed.Paths.Count);
    }

    [Fact]
    public void IntervalsAndBadSignature()
    {
        var now=DateTimeOffset.UtcNow;
        Assert.False(WindowsUpdate.Due(now,now.AddMinutes(-359)));
        Assert.True(WindowsUpdate.Due(now,now.AddHours(-6)));
        Assert.True(WindowsUpdate.Due(now,now.AddDays(1)));
        var bad=JsonSerializer.SerializeToElement(new {payload=new byte[]{1},signature=new byte[384]});
        Assert.Throws<InvalidDataException>(()=>WindowsUpdate.Read(bad));
    }

    [Fact]
    public async Task InstallerMustMatchSizeAndDigest()
    {
        byte[] payload=[1,2,3];
        var release=new WindowsUpdate(new Version(2,0,1),3,Convert.ToHexString(SHA256.HashData(payload)),"");
        using var data=new MemoryStream();
        Task Save(byte[] bytes)=>release.SaveAsync(new MemoryStream(bytes),data,new Progress<int>(),CancellationToken.None);
        await Save(payload);
        Assert.Equal(payload,data.ToArray());
        await Assert.ThrowsAsync<InvalidDataException>(()=>Save([1,2]));
        await Assert.ThrowsAsync<InvalidDataException>(()=>Save([1,2,3,4]));
        await Assert.ThrowsAsync<InvalidDataException>(()=>Save([1,2,4]));
    }
}
