namespace MaruiWindowsNative.Core.Services;

/// <summary>Keep the destination and key in a single protected credential.</summary>
public sealed class GatewayLogin
{
    public string Origin { get; }
    public string Key { get; }

    public GatewayTrust Trust { get; }

    public GatewayLogin(string origin, string key, GatewayTrust? trust = null)
    {
        if (!GatewayClient.TryNormalizeOrigin(origin, out var normalized) || normalized != origin ||
            !GatewayClient.IsValidKeyFormat(key))
            throw new ArgumentException("Gateway 주소와 키를 확인하세요.");
        Origin = origin;
        Key = key;
        Trust = trust ?? GatewayTrust.Windows;
    }

    public string Encode() => Origin + "\n" + Key + "\n" + Trust.Encoded;

    public static GatewayLogin Decode(string value)
    {
        string[] fields = value.Split('\n');
        // Key-only credentials and older default-server logins predate the trust picker.
        return fields.Length switch
        {
            1 => new GatewayLogin(GatewayClient.DefaultOrigin, fields[0], GatewayTrust.BuiltIn),
            2 => new GatewayLogin(fields[0], fields[1],
                fields[0] == GatewayClient.DefaultOrigin ? GatewayTrust.BuiltIn : GatewayTrust.Windows),
            3 => new GatewayLogin(fields[0], fields[1], GatewayTrust.Decode(fields[2])),
            _ => throw new InvalidDataException("저장된 로그인 정보를 확인하세요.")
        };
    }

    public string? KeyFor(string origin) => origin == Origin ? Key : null;
}
