using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Media.Imaging;
using MaruiWindowsNative.Core.Services;
using Drawing = System.Drawing;
using Drawing2D = System.Drawing.Drawing2D;
using DrawingImaging = System.Drawing.Imaging;
using Microsoft.Win32;
using WinForms = System.Windows.Forms;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Platform;

public static class MediaHelper
{
    public static string[] PickFiles(bool photosOnly)
    {
        var dlg = new OpenFileDialog
        {
            Multiselect = true,
            Title = photosOnly ? "사진 또는 동영상 선택" : "파일 첨부",
            Filter = photosOnly
                ? "사진 및 동영상|*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp;*.mp4;*.mov;*.m4v;*.webm|모든 파일|*.*"
                : "모든 파일|*.*"
        };
        return dlg.ShowDialog() == true ? dlg.FileNames : Array.Empty<string>();
    }

    public static string? PickSaveFile(string suggestedName)
    {
        var dlg = new SaveFileDialog
        {
            FileName = AttachmentPacker.SanitizeFileName(suggestedName),
            Title = "파일 저장",
            Filter = "모든 파일|*.*"
        };
        return dlg.ShowDialog() == true ? dlg.FileName : null;
    }

    public static string? PickFolder(string description = "스킬 폴더 선택")
    {
        using var dlg = new WinForms.FolderBrowserDialog
        {
            Description = description,
            UseDescriptionForTitle = true
        };
        return dlg.ShowDialog() == WinForms.DialogResult.OK ? dlg.SelectedPath : null;
    }

    public static LocalAttachment PrepareAttachment(string filePath, bool asPhoto)
    {
        var fi = new FileInfo(filePath);
        if (!fi.Exists) throw new FileNotFoundException("파일을 찾을 수 없습니다.", filePath);
        var name = AttachmentPacker.SanitizeFileName(fi.Name);

        if (asPhoto && AttachmentPacker.IsImageFile(name))
        {
            var jpeg = EncodeImageToJpeg(filePath);
            return new LocalAttachment
            {
                Name = name,
                Kind = "image",
                SizeBytes = Math.Max(fi.Length, jpeg.Length),
                JpegFrames = new List<byte[]> { jpeg }
            };
        }

        var kind = AttachmentPacker.ClassifyFileKind(name, fi.Length);
        return new LocalAttachment
        {
            Name = name,
            Kind = kind,
            FilePath = filePath,
            SizeBytes = fi.Length
        };
    }

    public static LocalAttachment? TryPrepareClipboardImage()
    {
        if (!Clipboard.ContainsImage()) return null;
        var src = Clipboard.GetImage();
        if (src is null) return null;

        var encoder = new PngBitmapEncoder();
        encoder.Frames.Add(BitmapFrame.Create(src));
        using var ms = new MemoryStream();
        encoder.Save(ms);
        ms.Position = 0;

        using var bmp = new Drawing.Bitmap(ms);
        var jpeg = EncodeBitmapToJpeg(bmp);
        var name = $"clipboard_{DateTime.Now:yyyyMMdd_HHmmss}.jpg";
        return new LocalAttachment
        {
            Name = name,
            Kind = "image",
            SizeBytes = jpeg.Length,
            JpegFrames = new List<byte[]> { jpeg }
        };
    }

    public static void CopyImageBytesToClipboard(byte[] bytes)
    {
        var bitmap = DecodeWpfBitmap(bytes);
        Clipboard.SetImage(bitmap);
    }

    public static BitmapImage DecodeWpfBitmap(byte[] bytes, int? decodePixelWidth = null)
    {
        var image = new BitmapImage();
        using var ms = new MemoryStream(bytes);
        image.BeginInit();
        image.CacheOption = BitmapCacheOption.OnLoad;
        if (decodePixelWidth.HasValue)
            image.DecodePixelWidth = decodePixelWidth.Value;
        image.StreamSource = ms;
        image.EndInit();
        image.Freeze();
        return image;
    }

    public static byte[] EncodeImageToJpeg(string path)
    {
        using var src = new Drawing.Bitmap(path);
        ApplyExifOrientation(src);
        return EncodeBitmapToJpeg(src);
    }

    private static byte[] EncodeBitmapToJpeg(Drawing.Bitmap src)
    {
        var jpegCodec = DrawingImaging.ImageCodecInfo.GetImageEncoders()
            .First(c => c.FormatID == DrawingImaging.ImageFormat.Jpeg.Guid);
        using var encParams = new DrawingImaging.EncoderParameters(1);
        encParams.Param[0] = new DrawingImaging.EncoderParameter(DrawingImaging.Encoder.Quality, 75L);

        foreach (int maxEdge in new[] { 1152, 800, 500 })
        {
            double scale = Math.Min(1.0, maxEdge / (double)Math.Max(src.Width, src.Height));
            int w = Math.Max(1, (int)Math.Round(src.Width * scale));
            int h = Math.Max(1, (int)Math.Round(src.Height * scale));

            using var resized = new Drawing.Bitmap(w, h, DrawingImaging.PixelFormat.Format24bppRgb);
            using (var g = Drawing.Graphics.FromImage(resized))
            {
                g.Clear(Drawing.Color.White);
                g.InterpolationMode = Drawing2D.InterpolationMode.HighQualityBicubic;
                g.DrawImage(src, 0, 0, w, h);
            }

            using var ms = new MemoryStream();
            resized.Save(ms, jpegCodec, encParams);
            var bytes = ms.ToArray();
            if (bytes.Length <= 180_000 || maxEdge == 500)
                return bytes;
        }
        throw new IOException("이미지 프레임 크기가 너무 큽니다.");
    }

    private static void ApplyExifOrientation(Drawing.Bitmap bmp)
    {
        const int OrientationId = 0x0112;
        if (!bmp.PropertyIdList.Contains(OrientationId)) return;
        try
        {
            var prop = bmp.GetPropertyItem(OrientationId);
            if (prop?.Value is null || prop.Value.Length < 2) return;
            int orientation = BitConverter.ToUInt16(prop.Value, 0);
            switch (orientation)
            {
                case 2: bmp.RotateFlip(Drawing.RotateFlipType.RotateNoneFlipX); break;
                case 3: bmp.RotateFlip(Drawing.RotateFlipType.Rotate180FlipNone); break;
                case 4: bmp.RotateFlip(Drawing.RotateFlipType.Rotate180FlipX); break;
                case 5: bmp.RotateFlip(Drawing.RotateFlipType.Rotate90FlipX); break;
                case 6: bmp.RotateFlip(Drawing.RotateFlipType.Rotate90FlipNone); break;
                case 7: bmp.RotateFlip(Drawing.RotateFlipType.Rotate270FlipX); break;
                case 8: bmp.RotateFlip(Drawing.RotateFlipType.Rotate270FlipNone); break;
            }
        }
        catch
        {
            // Ignore malformed EXIF metadata
        }
    }

    public static JsonArray ReadSkillFolderFiles(string folderPath)
    {
        var files = new JsonArray();
        long total = 0;
        foreach (var filePath in Directory.EnumerateFiles(folderPath, "*", new EnumerationOptions { RecurseSubdirectories = true, AttributesToSkip = FileAttributes.ReparsePoint | FileAttributes.Hidden | FileAttributes.System }))
        {
            var rel = Path.GetRelativePath(folderPath, filePath).Replace('\\', '/');
            if (rel.StartsWith('.') || rel.Contains("/.")) continue;
            var bytes = File.ReadAllBytes(filePath);
            total += bytes.Length;
            if (total > 16 * 1024 * 1024)
                throw new IOException("스킬 폴더 전체 크기가 16 MiB를 초과합니다.");
            files.Add(Obj("path", rel, "encoding", "base64", "content", Convert.ToBase64String(bytes)));
        }
        return files;
    }
}
