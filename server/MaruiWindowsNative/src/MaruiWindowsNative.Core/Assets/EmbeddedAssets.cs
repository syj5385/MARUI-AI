using System.Reflection;
using System.Text;

namespace MaruiWindowsNative.Core.Assets;

public static class EmbeddedAssets
{
    private static readonly Assembly CoreAssembly = typeof(EmbeddedAssets).Assembly;

    public static string ReadText(string resourceSuffix)
    {
        var name = $"MaruiWindowsNative.Core.Assets.{resourceSuffix}";
        using var stream = CoreAssembly.GetManifestResourceStream(name)
            ?? throw new FileNotFoundException($"Embedded asset not found: {name}");
        using var reader = new StreamReader(stream, Encoding.UTF8);
        return reader.ReadToEnd();
    }

    public static byte[] ReadBytes(string resourceSuffix)
    {
        var name = $"MaruiWindowsNative.Core.Assets.{resourceSuffix}";
        using var stream = CoreAssembly.GetManifestResourceStream(name)
            ?? throw new FileNotFoundException($"Embedded asset not found: {name}");
        using var ms = new MemoryStream();
        stream.CopyTo(ms);
        return ms.ToArray();
    }

    public static string ThemesJson => ReadText("themes.json");
    public static string UiJson => ReadText("ui.json");
    public static string PreviewHtml => ReadText("preview.html");
    public static byte[] CaddyRootCaPem => ReadBytes("caddy_root_ca.crt");

    public static string FontLicense(string key) => key switch
    {
        "Pretendard" => ReadText("licenses.pretendard.txt"),
        "Noto Sans KR" => ReadText("licenses.noto_sans_kr.txt"),
        "나눔고딕" => ReadText("licenses.nanum_gothic.txt"),
        _ => ""
    };
}
