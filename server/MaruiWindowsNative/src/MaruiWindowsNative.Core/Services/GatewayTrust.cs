using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using MaruiWindowsNative.Core.Assets;

namespace MaruiWindowsNative.Core.Services;

/// <summary>One immutable trust choice for a single Gateway client. No OS store writes.</summary>
public sealed class GatewayTrust
{
    public const int MaxFileBytes = 64 * 1024;
    public static GatewayTrust Windows { get; } = new("windows", "Windows 기본 신뢰 저장소", null);
    public static GatewayTrust BuiltIn { get; } = Parse(EmbeddedAssets.CaddyRootCaPem, true);
    public string Label { get; }
    public string? Fingerprint { get; }
    internal string Encoded { get; }
    private readonly byte[]? _der;

    private GatewayTrust(string encoded, string label, byte[]? der)
    {
        Encoded = encoded;
        Label = label;
        _der = der;
        Fingerprint = der is null ? null : Convert.ToHexString(SHA256.HashData(der));
    }

    internal X509Certificate2? OpenRoot() => _der is null ? null : new X509Certificate2(_der);

    internal static GatewayTrust Decode(string data) => data switch
    {
        "windows" => Windows,
        "builtin" => BuiltIn,
        _ => FromFileBytes(Convert.FromBase64String(data))
    };

    public static GatewayTrust FromFileBytes(byte[] bytes) => Parse(bytes, false);

    private static GatewayTrust Parse(byte[] bytes, bool builtIn)
    {
        const string invalid = "공개 루트 CA 인증서 한 개만 선택하세요. 개인 키나 인증서 묶음은 사용할 수 없습니다.";
        if (bytes.Length is 0 or > MaxFileBytes) throw new InvalidDataException(invalid);
        try
        {
            byte[] der = bytes;
            if (bytes[0] != 0x30)
            {
                var pem = Encoding.UTF8.GetString(bytes).TrimStart('\uFEFF').Trim();
                if (!PemEncoding.TryFind(pem, out var fields) || pem[fields.Label] != "CERTIFICATE" ||
                    pem[fields.Location].Length != pem.Length)
                    throw new InvalidDataException(invalid);
                der = Convert.FromBase64String(pem[fields.Base64Data]);
            }
            if (X509Certificate2.GetCertContentType(der) != X509ContentType.Cert)
                throw new InvalidDataException(invalid);
            using var cert = new X509Certificate2(der);
            if (!cert.RawData.AsSpan().SequenceEqual(der) || cert.HasPrivateKey ||
                !cert.SubjectName.RawData.AsSpan().SequenceEqual(cert.IssuerName.RawData) ||
                !cert.Extensions.OfType<X509BasicConstraintsExtension>().Any(e => e.CertificateAuthority) ||
                cert.Extensions.OfType<X509KeyUsageExtension>().Any(e => !e.KeyUsages.HasFlag(X509KeyUsageFlags.KeyCertSign)))
                throw new InvalidDataException(invalid);
            return new GatewayTrust(builtIn ? "builtin" : Convert.ToBase64String(der),
                builtIn ? "기존 서버 내장 CA" : cert.GetNameInfo(X509NameType.SimpleName, false), cert.RawData);
        }
        catch (Exception ex) when (ex is CryptographicException or FormatException or ArgumentException)
        {
            throw new InvalidDataException(invalid, ex);
        }
    }

    internal static SslClientAuthenticationOptions TlsOptions(X509Certificate2? root)
    {
        var options = new SslClientAuthenticationOptions();
        if (root is not null)
        {
            options.CertificateChainPolicy = new X509ChainPolicy
            {
                TrustMode = X509ChainTrustMode.CustomRootTrust,
                CustomTrustStore = { root },
                ApplicationPolicy = { new Oid("1.3.6.1.5.5.7.3.1") }, // TLS server authentication
                DisableCertificateDownloads = true,
                RevocationMode = X509RevocationMode.NoCheck // Local Caddy PKI has no revocation endpoint.
            };
        }
        // Preserve SslStream's name and chain checks. Only translate failures for the login UI.
        options.RemoteCertificateValidationCallback = (_, _, chain, errors) =>
        {
            if (errors == SslPolicyErrors.None) return true;
            string reason = errors switch
            {
                _ when errors.HasFlag(SslPolicyErrors.RemoteCertificateNotAvailable) => "서버가 인증서를 제공하지 않았습니다.",
                _ when errors.HasFlag(SslPolicyErrors.RemoteCertificateNameMismatch) => "서버 주소가 인증서의 이름과 일치하지 않습니다. 접속할 도메인이나 IP를 확인하세요.",
                _ when chain?.ChainStatus.Any(s => s.Status.HasFlag(X509ChainStatusFlags.NotTimeValid)) == true =>
                    "인증서가 만료되었거나 아직 유효하지 않습니다. 기기 시간과 인증서 유효기간을 확인하세요.",
                _ when root is null => "Windows에서 서버 인증서를 검증할 수 없습니다. 자체 발급 서버라면 해당 서버의 공개 루트 CA를 선택하세요.",
                _ => "선택한 CA로 서버 인증서를 검증할 수 없습니다. 루트 CA와 서버의 중간 인증서를 확인하세요."
            };
            throw new GatewayCertificateException(reason);
        };
        return options;
    }
}

internal sealed class GatewayCertificateException(string message) : AuthenticationException(message);
