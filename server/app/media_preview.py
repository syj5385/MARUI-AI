"""Browser-compatible derivatives for private chat attachments."""
import subprocess
import tempfile
from pathlib import Path

OUTPUT_TYPES = {"image/heic": "image/jpeg", "video/quicktime": "video/mp4", "video/x-matroska": "video/mp4"}


def convert(data, mime):
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder, "input")
        source.write_bytes(data)
        if mime == "image/heic":
            output = Path(folder, "preview.jpg")
            command = ["heif-convert", str(source), str(output)]
        else:
            output = Path(folder, "preview.mp4")
            demuxer = "mov" if mime == "video/quicktime" else "matroska"
            command = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1",
                       "-protocol_whitelist", "file", "-f", demuxer, "-i", str(source),
                       "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
                       "-vf", "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                       "-threads", "1", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                       "-c:a", "aac", "-movflags", "+faststart", str(output)]
        try:
            subprocess.run(["prlimit", "--as=805306368", "--cpu=25", "--fsize=8388608", "--", *command],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=32)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Could not convert media") from exc
        if mime == "image/heic" and not output.exists():
            output = next(iter(sorted(Path(folder).glob("preview-*.jpg"))), output)
        return output.read_bytes()
