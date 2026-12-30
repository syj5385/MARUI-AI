using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

public sealed class LocalAttachment
{
    public required string Name { get; init; }
    public required string Kind { get; init; }
    public byte[]? Bytes { get; init; }
    public string? FilePath { get; init; }
    public long SizeBytes { get; init; }
    public List<byte[]>? JpegFrames { get; init; }

    public long EffectiveBytes => JpegFrames is not null
        ? Math.Max(SizeBytes, JpegFrames.Sum(f => (long)f.Length))
        : SizeBytes;
}

public static partial class AttachmentPacker
{
    public const long MaxSingleBinaryBytes = 500L << 20;
    public const long MaxClassifiedFileBytes = 50L << 20;

    [GeneratedRegex(@"[\p{Cc}/\\]")]
    private static partial Regex UnsafeNameChars();

    public static string SanitizeFileName(string? raw)
    {
        var name = string.IsNullOrWhiteSpace(raw) ? "첨부" : raw;
        name = UnsafeNameChars().Replace(name, "_");
        if (name.Length > 180) name = name[..180];
        return name;
    }

    public static string ClassifyFileKind(string fileName, long sizeBytes)
    {
        if (sizeBytes <= 0 || sizeBytes > MaxClassifiedFileBytes) return "file";
        var lower = fileName.ToLowerInvariant();
        if (lower.EndsWith(".zip")) return "zip";
        if (lower.EndsWith(".7z") || lower.EndsWith(".rar") || lower.EndsWith(".tar.gz")) return "archive";
        if (Regex.IsMatch(lower, @"\.(pdf|docx?|hwpx?|xlsx?|pptx?)$")) return "document";
        if (Regex.IsMatch(lower, @"\.(mp3|wav|m4a)$")) return "audio";
        if (Regex.IsMatch(lower, @"\.(txt|md|csv|tsv|json|log|ya?ml|xml|py|js|ts|tsx|html|css|java|kt|cs|xaml|sql)$")) return "text";
        return "file";
    }

    public static bool IsImageFile(string fileName) =>
        Regex.IsMatch(fileName.ToLowerInvariant(), @"\.(png|jpe?g|webp|gif|bmp|heic|heif)$");

    public static bool IsVideoFile(string fileName) =>
        Regex.IsMatch(fileName.ToLowerInvariant(), @"\.(mp4|mov|m4v|webm|mkv)$");

    public static (JsonObject HeaderBody, List<Func<Stream>> BinaryParts) PrepareUpload(
        JsonObject payload,
        IReadOnlyList<LocalAttachment> attachments)
    {
        var body = (JsonObject)payload.DeepClone();
        var headerFiles = new JsonArray();
        var parts = new List<Func<Stream>>();

        foreach (var item in attachments)
        {
            if (item.JpegFrames is { Count: > 0 })
            {
                var frameSizes = new JsonArray();
                foreach (var frame in item.JpegFrames)
                {
                    var captured = frame;
                    parts.Add(() => new MemoryStream(captured, writable: false));
                    frameSizes.Add(captured.Length);
                }
                headerFiles.Add(Obj(
                    "kind", item.Kind,
                    "name", item.Name,
                    "source_size", item.EffectiveBytes,
                    "frame_sizes", frameSizes));
            }
            else if (item.Bytes is { } bytes)
            {
                parts.Add(() => new MemoryStream(bytes, writable: false));
                headerFiles.Add(Obj("name",item.Name,"kind",item.Kind,"binary_size",bytes.Length));
            }
            else if (!string.IsNullOrEmpty(item.FilePath))
            {
                var path = item.FilePath;
                parts.Add(() => File.OpenRead(path));
                headerFiles.Add(Obj(
                    "name", item.Name,
                    "kind", item.Kind,
                    "binary_size", item.SizeBytes));
            }
        }

        if (parts.Count > 0)
        {
            body["attachments"] = headerFiles;
            body["keep_original"] = true;
        }

        return (body, parts);
    }

    public static HttpContent BuildMaruiChatContent(
        JsonObject headerBody,
        IReadOnlyList<Func<Stream>> parts,
        IReadOnlyList<long> partLengths)
    {
        byte[] headerBytes = Encoding.UTF8.GetBytes(headerBody.ToJsonString() + "\n");
        long totalLength = headerBytes.Length + partLengths.Sum();
        return new MaruiChatStreamContent(headerBytes, parts, totalLength);
    }

    private sealed class MaruiChatStreamContent : HttpContent
    {
        private readonly byte[] _header;
        private readonly IReadOnlyList<Func<Stream>> _parts;
        private readonly long _totalLength;

        public MaruiChatStreamContent(byte[] header, IReadOnlyList<Func<Stream>> parts, long totalLength)
        {
            _header = header;
            _parts = parts;
            _totalLength = totalLength;
            Headers.TryAddWithoutValidation("Content-Type", "application/vnd.marui.chat");
            Headers.ContentLength = totalLength;
        }

        protected override async Task SerializeToStreamAsync(Stream stream, System.Net.TransportContext? context)
        {
            await stream.WriteAsync(_header);
            foreach (var openPart in _parts)
            {
                await using var partStream = openPart();
                await partStream.CopyToAsync(stream, 65536);
            }
        }

        protected override bool TryComputeLength(out long length)
        {
            length = _totalLength;
            return true;
        }
    }
}
