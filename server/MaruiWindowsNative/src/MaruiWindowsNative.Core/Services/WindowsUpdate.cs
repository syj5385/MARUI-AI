using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text.Json;

namespace MaruiWindowsNative.Core.Services;

public sealed record WindowsUpdate(Version Version, long Size, string Sha256, string Notes)
{
    private const string PublicKey = "MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAmthL70GMA/o5A2HUjFSnOhXoiuCNbHyhNcVAQfi8j3pQKnifl+QrANIERgPIKetdnrCuGYKiTW79D4av0Fu7BxfZc/gQxk+LG9RqCcHoCSjoN3zfKUmsbFJsvh9bjiPMrezPcxvuhq/1vcb1S8xrdzfKvnscBTBQoDpahSFvrzkB2yJkKarLuMxEonr1xOc1ZTJfVPjCsge+09WKGK82pnqUb1IQmEDeFo/pwEKVIHi0E+/2+f7YRM55z4YbihAiR2vNzdlHWT465qy4S9qqCWXdEiVy8om8sDMNG7wAJfHAMDuwjKCW7ukcH3k7XVRcRLcDTWtc/1/MHrOv/xwSDwLpobKMgQyy9ZnRmZY+apX2s3Sk9vcILfTg523LRDNfLSJSzx7TLdUUDGxy9Fqr7JYeRjAEnpoeQiJiM+uJ5dqbu1N/NEMUAn+Y7KyVmFRYVM1pSxeJz599RkJ0ih0EQTa/bHJDqhkifGC8jS1YRRoq4beYfXfSYsPz8xDD3Vn1AgMBAAE=";
    public static readonly TimeSpan Interval = TimeSpan.FromHours(6);
    public static bool Due(DateTimeOffset now, DateTimeOffset last) => now < last || now - last >= Interval;

    public static WindowsUpdate Read(JsonElement envelope)
    {
        byte[] payload = envelope.GetProperty("payload").GetBytesFromBase64();
        using var rsa = RSA.Create();
        rsa.ImportSubjectPublicKeyInfo(Convert.FromBase64String(PublicKey), out _);
        if (!rsa.VerifyData(payload, envelope.GetProperty("signature").GetBytesFromBase64(),
                HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
            throw new InvalidDataException("업데이트 서명을 확인할 수 없습니다.");
        var data = JsonSerializer.Deserialize<JsonElement>(payload);
        var version = Version.Parse(data.GetProperty("version").GetString()!);
        long size = data.GetProperty("size").GetInt64();
        string hash = data.GetProperty("sha256").GetString()!;
        if (version.Build < 0 || version.Revision >= 0 || size is <= 0 or > 536870912 ||
            hash.Length != 64 || !hash.All(Uri.IsHexDigit)) throw new InvalidDataException();
        return new(version,size,hash,data.GetProperty("notes").GetString() ?? "");
    }

    public async Task SaveAsync(Stream input, Stream target, IProgress<int> progress, CancellationToken ct)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        var buffer = new byte[81920];
        long total = 0;
        int last = -1;
        while (await input.ReadAsync(buffer, ct) is int n && n > 0)
        {
            total += n;
            if (total > Size) throw new InvalidDataException();
            hash.AppendData(buffer,0,n);
            await target.WriteAsync(buffer.AsMemory(0,n),ct);
            int percent = (int)(total*100/Size);
            if (percent != last) progress.Report(last = percent);
        }
        if (total != Size || !Convert.ToHexString(hash.GetHashAndReset()).Equals(Sha256,StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("다운로드한 파일이 서명된 버전과 일치하지 않습니다.");
    }
}

public sealed partial class GatewayClient
{
    public async Task<WindowsUpdate?> CheckWindowsUpdateAsync(CancellationToken ct)
    {
        using var response = await _http.GetAsync(Origin + "/v1/windows/update",HttpCompletionOption.ResponseHeadersRead,ct);
        response.EnsureSuccessStatusCode();
        await response.Content.LoadIntoBufferAsync(32768).WaitAsync(ct);
        var json = await response.Content.ReadFromJsonAsync<JsonElement>(ct);
        if (json.TryGetProperty("available",out var state) && state.ValueKind == JsonValueKind.False) return null;
        return WindowsUpdate.Read(json);
    }

    public async Task DownloadWindowsUpdateAsync(WindowsUpdate release, string path, IProgress<int> progress, CancellationToken ct)
    {
        using var response = await _http.GetAsync(Origin + "/v1/windows/update/installer",HttpCompletionOption.ResponseHeadersRead,ct);
        response.EnsureSuccessStatusCode();
        await using var output = new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,81920,true);
        await release.SaveAsync(await response.Content.ReadAsStreamAsync(ct),output,progress,ct);
    }
}
