using System.Security.Cryptography;
using System.Text.Json;
using MaruiWindowsNative.Core.Services;
using Xunit;

public class WindowsUpdateTests
{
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
