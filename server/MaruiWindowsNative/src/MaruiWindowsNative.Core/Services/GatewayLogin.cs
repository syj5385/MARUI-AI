namespace MaruiWindowsNative.Core.Services;

/// <summary>Keep the destination and key in a single protected credential.</summary>
public sealed class GatewayLogin
{
    public string Origin { get; }
    public string Key { get; }

    public GatewayLogin(string origin, string key)
    {
        if (!GatewayClient.TryNormalizeOrigin(origin, out var normalized) || normalized != origin ||
            !GatewayClient.IsValidKeyFormat(key))
            throw new ArgumentException("Gateway 주소와 키를 확인하세요.");
        Origin = origin;
        Key = key;
    }

    public string Encode() => Origin + "\n" + Key;

    public static GatewayLogin Decode(string value)
    {
        int split = value.IndexOf('\n');
        // Earlier versions stored only a key and could connect to just one server.
        return split < 0 ? new GatewayLogin(GatewayClient.DefaultOrigin, value)
            : new GatewayLogin(value[..split], value[(split + 1)..]);
    }

    public string? KeyFor(string origin) => origin == Origin ? Key : null;
}
