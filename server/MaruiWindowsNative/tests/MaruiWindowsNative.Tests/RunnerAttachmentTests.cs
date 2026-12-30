using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class RunnerAttachmentTests
{
    [Fact]
    public void RunnerAttachmentRetainsOriginalBytesWithoutTemporaryFile()
    {
        var data = new byte[] { 0, 33, 255 };
        var (header, parts) = AttachmentPacker.PrepareUpload(Obj(), new[] {
            new LocalAttachment { Name = "test.bin", Kind = "file", SizeBytes = 3, Bytes = data }
        });
        Assert.Equal(3, Int(Assert.Single(Rows(header, "attachments")), "binary_size"));
        using var stream = Assert.Single(parts)();
        using var output = new MemoryStream();
        stream.CopyTo(output);
        Assert.Equal(data, output.ToArray());
    }
}
