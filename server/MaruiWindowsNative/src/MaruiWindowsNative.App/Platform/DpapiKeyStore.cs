using System.Security.Cryptography;
using System.Text;
using MaruiWindowsNative.Core.Services;

namespace MaruiWindowsNative.App.Platform;

/// <summary>
/// Encrypts and stores the Gateway key using Windows DPAPI (CurrentUser scope).
/// </summary>
public sealed class DpapiKeyStore
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("kr.marui.chat.windows.dpapi.v1");
    private readonly object _lock = new();
    private readonly string _filePath;

    public DpapiKeyStore(string rootDir)
    {
        Directory.CreateDirectory(rootDir);
        _filePath = Path.Combine(rootDir, "gateway.cred");
    }

    public bool HasKey
    {
        get
        {
            lock (_lock) return File.Exists(_filePath);
        }
    }

    public GatewayLogin? Read()
    {
        lock (_lock)
        {
            if (!File.Exists(_filePath)) return null;
            try
            {
                var encrypted = File.ReadAllBytes(_filePath);
                var plain = ProtectedData.Unprotect(encrypted, Entropy, DataProtectionScope.CurrentUser);
                return GatewayLogin.Decode(Encoding.UTF8.GetString(plain));
            }
            catch
            {
                return null;
            }
        }
    }

    public void Save(GatewayLogin login)
    {
        lock (_lock)
        {
            var plain = Encoding.UTF8.GetBytes(login.Encode());
            var encrypted = ProtectedData.Protect(plain, Entropy, DataProtectionScope.CurrentUser);
            var tmp = _filePath + ".tmp";
            File.WriteAllBytes(tmp, encrypted);
            File.Move(tmp, _filePath, overwrite: true);
        }
    }

    public void Clear()
    {
        lock (_lock)
        {
            try
            {
                if (File.Exists(_filePath)) File.Delete(_filePath);
            }
            catch
            {
                // Ignore cleanup failure
            }
        }
    }
}
