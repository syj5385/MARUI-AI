using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using MaruiWindowsNative.Core.Assets;
using MaruiWindowsNative.Core.Services;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class GatewayTrustTests
{
    [Fact]
    public void PemAndDerAreStoredAsOnePublicCertificateBoundToTheLogin()
    {
        using var root = X509Certificate2.CreateFromPem(Encoding.ASCII.GetString(EmbeddedAssets.CaddyRootCaPem));
        foreach (var input in new[] { EmbeddedAssets.CaddyRootCaPem, root.RawData })
        {
            var ca = GatewayTrust.FromFileBytes(input);
            var login = new GatewayLogin("https://gateway.test:5447", "test_key", ca);
            var restored = GatewayLogin.Decode(login.Encode());
            Assert.Equal(root.GetCertHashString(HashAlgorithmName.SHA256), restored.Trust.Fingerprint);
            Assert.Equal("test_key", restored.KeyFor(login.Origin));
            Assert.Null(restored.KeyFor("https://gateway.test:5448"));
        }
    }

    [Fact]
    public void NewLoginsDefaultToWindowsAndOldDefaultServerKeepsBuiltInCa()
    {
        var login = new GatewayLogin(GatewayClient.DefaultOrigin, "test_key");
        Assert.Same(GatewayTrust.Windows, GatewayLogin.Decode(login.Encode()).Trust);
        Assert.Same(GatewayTrust.BuiltIn, GatewayLogin.Decode("test_key").Trust);
        Assert.Same(GatewayTrust.BuiltIn, GatewayLogin.Decode(GatewayClient.DefaultOrigin + "\ntest_key").Trust);
        Assert.Same(GatewayTrust.Windows, GatewayLogin.Decode("https://other.test\ntest_key").Trust);
        Assert.Throws<InvalidDataException>(() => GatewayLogin.Decode("https://other.test\ntest_key\n"));
    }

    [Fact]
    public void RejectsBundlesPrivateKeysAndMalformedFiles()
    {
        var pem = Encoding.ASCII.GetString(EmbeddedAssets.CaddyRootCaPem);
        foreach (var bytes in new[] { Array.Empty<byte>(), new byte[65537], "invalid"u8.ToArray(),
            Encoding.ASCII.GetBytes(pem + "\n" + pem),
            Encoding.ASCII.GetBytes(pem + "\n-----BEGIN PRIVATE KEY-----\n") })
            Assert.Throws<InvalidDataException>(() => GatewayTrust.FromFileBytes(bytes));
    }

    [Theory]
    [InlineData("selected")]
    [InlineData("intermediate")]
    [InlineData("system")]
    [InlineData("different")]
    [InlineData("wrongHost")]
    [InlineData("expired")]
    public async Task LoginValidatesTheActualTlsConnectionBeforeSendingKey(string mode)
    {
        var now = DateTimeOffset.UtcNow;
        using var issuerKey = RSA.Create(2048);
        var ca = new CertificateRequest("CN=Marui Test Root", issuerKey, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        ca.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, false, 0, true));
        ca.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.KeyCertSign, true));
        using var root = ca.CreateSelfSigned(now.AddDays(-5), now.AddDays(10));
        bool shouldLogin = mode is "selected" or "intermediate";
        using var intermediateKey = RSA.Create(2048);
        var intermediary = new CertificateRequest("CN=Marui Intermediate", intermediateKey, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        intermediary.CertificateExtensions.Add(new X509BasicConstraintsExtension(true, true, 0, true));
        intermediary.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.KeyCertSign, true));
        using var issued = intermediary.Create(root, now.AddDays(-4), now.AddDays(5), new byte[] { 2 });
        using var intermediate = issued.CopyWithPrivateKey(intermediateKey);
        Assert.Throws<InvalidDataException>(() => GatewayTrust.FromFileBytes(intermediate.RawData));
        using var key = RSA.Create(2048);
        var request = new CertificateRequest("CN=test", key, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        var san = new SubjectAlternativeNameBuilder();
        san.AddIpAddress(mode == "wrongHost" ? IPAddress.Parse("192.0.2.1") : IPAddress.Loopback);
        request.CertificateExtensions.Add(san.Build());
        request.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
        request.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension(new OidCollection { new("1.3.6.1.5.5.7.3.1") }, false));
        using var leaf = request.Create(mode == "intermediate" ? intermediate : root, now.AddDays(-2), now.AddDays(mode == "expired" ? -1 : 3), new byte[] { 1 });
        Assert.Throws<InvalidDataException>(() => GatewayTrust.FromFileBytes(leaf.RawData));
        // Schannel needs a key container for the test server, not an ephemeral CopyWithPrivateKey handle.
        using var ephemeral = leaf.CopyWithPrivateKey(key);
        using var server = new X509Certificate2(ephemeral.Export(X509ContentType.Pfx));
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var token = timeout.Token;
        bool received = false;
        async Task Serve()
        {
            using var socket = await listener.AcceptTcpClientAsync(token);
            using var tls = new SslStream(socket.GetStream());
            try
            {
                var options = new SslServerAuthenticationOptions();
                if (mode == "intermediate")
                    options.ServerCertificateContext = SslStreamCertificateContext.Create(server,
                        new X509Certificate2Collection { intermediate, root }, offline: true);
                else options.ServerCertificate = server;
                await tls.AuthenticateAsServerAsync(options, token);
                using var reader = new StreamReader(tls);
                while (await reader.ReadLineAsync(token) is { Length: > 0 } line)
                    if (line.Contains("Bearer test_key")) received = true;
                await tls.WriteAsync("HTTP/1.1 200 OK\r\nSet-Cookie: __Host-llm-chat=test; Secure; Path=/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"u8.ToArray(), token);
            }
            catch (Exception ex) when (!shouldLogin && ex is IOException or AuthenticationException) { }
        }
        var serving = Serve();
        var trust = mode switch
        {
            "system" => GatewayTrust.Windows,
            "different" => GatewayTrust.BuiltIn,
            _ => GatewayTrust.FromFileBytes(root.RawData)
        };
        using var client = new GatewayClient($"https://{listener.LocalEndpoint}", trust: trust);
        if (shouldLogin)
        {
            await Task.WhenAll(serving, client.LoginAsync("test_key", token));
        }
        else
        {
            var error = await Assert.ThrowsAsync<IOException>(() => client.LoginAsync("test_key", token));
            Assert.DoesNotContain("test_key", error.Message);
            string expected = mode switch
            {
                "wrongHost" => "서버 주소",
                "expired" => "만료",
                "system" => "Windows에서",
                _ => "선택한 CA"
            };
            Assert.Contains(expected, error.Message);
        }
        await serving;
        Assert.Equal(shouldLogin, client.HasSessionCookie);
        Assert.Equal(shouldLogin, received);
    }
}
