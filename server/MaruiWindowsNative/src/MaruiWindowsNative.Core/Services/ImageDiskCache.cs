using System.Security.Cryptography;
using System.Text;

namespace MaruiWindowsNative.Core.Services;

public sealed class ImageDiskCache
{
    public const string BucketThumbs = "img_thumbs";
    public const string BucketFull = "img_full";
    public static readonly TimeSpan Ttl = TimeSpan.FromHours(8);
    public const long ThumbsLimitBytes = 30L * 1024 * 1024;
    public const long FullLimitBytes = 100L * 1024 * 1024;

    private readonly object _lock = new();
    private readonly string _cacheRoot;

    public ImageDiskCache(string? rootDir = null)
    {
        _cacheRoot = rootDir ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "MaruiWindowsNative",
            "cache");
        Directory.CreateDirectory(_cacheRoot);
    }

    public byte[]? Read(string bucket, string key)
    {
        lock (_lock)
        {
            var path = FilePath(bucket, key);
            if (!File.Exists(path)) return null;
            var info = new FileInfo(path);
            if (DateTime.UtcNow - info.LastWriteTimeUtc > Ttl)
            {
                TryDelete(path);
                return null;
            }
            try
            {
                return File.ReadAllBytes(path);
            }
            catch
            {
                TryDelete(path);
                return null;
            }
        }
    }

    public void Write(string bucket, string key, byte[] data, long limitBytes)
    {
        if (data.Length == 0 || data.Length > limitBytes) return;
        lock (_lock)
        {
            var target = FilePath(bucket, key);
            var tmp = target + ".tmp";
            try
            {
                File.WriteAllBytes(tmp, data);
                File.Move(tmp, target, overwrite: true);
                File.SetLastWriteTimeUtc(target, DateTime.UtcNow);
                PruneLocked(bucket, limitBytes);
            }
            catch
            {
                TryDelete(tmp);
            }
        }
    }

    public void SweepExpired()
    {
        lock (_lock)
        {
            PruneLocked(BucketThumbs, ThumbsLimitBytes);
            PruneLocked(BucketFull, FullLimitBytes);
        }
    }

    public void ClearAll()
    {
        lock (_lock)
        {
            foreach (var bucket in new[] { BucketThumbs, BucketFull })
            {
                var dir = Path.Combine(_cacheRoot, bucket);
                if (!Directory.Exists(dir)) continue;
                foreach (var file in Directory.EnumerateFiles(dir))
                    TryDelete(file);
            }
        }
    }

    private string FilePath(string bucket, string key)
    {
        var dir = Path.Combine(_cacheRoot, bucket);
        Directory.CreateDirectory(dir);
        var hash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(key))).ToLowerInvariant();
        return Path.Combine(dir, hash + ".bin");
    }

    private void PruneLocked(string bucket, long limitBytes)
    {
        var dir = Path.Combine(_cacheRoot, bucket);
        if (!Directory.Exists(dir)) return;
        var now = DateTime.UtcNow;
        var alive = new List<FileInfo>();
        long total = 0;

        foreach (var path in Directory.EnumerateFiles(dir))
        {
            var fi = new FileInfo(path);
            if (fi.Name.EndsWith(".tmp", StringComparison.Ordinal) || now - fi.LastWriteTimeUtc > Ttl)
            {
                TryDelete(path);
                continue;
            }
            alive.Add(fi);
            total += fi.Length;
        }

        if (total <= limitBytes) return;
        alive.Sort((a, b) => a.LastWriteTimeUtc.CompareTo(b.LastWriteTimeUtc));
        foreach (var fi in alive)
        {
            if (total <= limitBytes) break;
            long len = fi.Length;
            if (TryDelete(fi.FullName)) total -= len;
        }
    }

    private static bool TryDelete(string path)
    {
        try
        {
            if (File.Exists(path)) File.Delete(path);
            return true;
        }
        catch
        {
            return false;
        }
    }
}
