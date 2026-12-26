"""Lightweight Pillow-based thumbnail generation and ETag helpers for private chat images."""
import asyncio
import hashlib
import io
import time

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover - fallback when Pillow is not installed
    Image = None
    ImageOps = None

THUMB_MAX_EDGE = 480
THUMB_JPEG_QUALITY = 80
SMALL_ORIGINAL_BYTES = 80 * 1024
ANDROID_NATIVE_HEADER = "x-marui-client"
ANDROID_NATIVE_VALUE = "android-native"
ANDROID_CACHE_MAX_AGE = 28800  # 8 hours


def is_android_native(request) -> bool:
    if request is None:
        return False
    return (request.headers.get(ANDROID_NATIVE_HEADER) or "").strip().lower() == ANDROID_NATIVE_VALUE


def make_etag(data: bytes) -> str:
    return f'"{hashlib.sha256(data).hexdigest()[:24]}"'


def etag_matches(request, etag: str) -> bool:
    if request is None or not etag:
        return False
    inm = request.headers.get("if-none-match")
    if not inm:
        return False
    for token in inm.split(","):
        cleaned = token.strip()
        if cleaned == "*" or cleaned == etag or cleaned == f"W/{etag}":
            return True
    return False


def cache_headers(request, data: bytes) -> tuple[dict[str, str], str | None]:
    """Return client-appropriate Cache-Control/ETag headers.

    - Web browsers: strict `private, no-store` (zero disk residue; web uses in-memory LRU cache).
    - Android native app: `private, max-age=28800` (8 hours) + `ETag` (app enforces 8h TTL disk cleanup).
    """
    if is_android_native(request):
        etag = make_etag(data)
        return {
            "Cache-Control": f"private, max-age={ANDROID_CACHE_MAX_AGE}",
            "ETag": etag,
            "Vary": "X-Marui-Client",
        }, etag
    return {
        "Cache-Control": "private, no-store",
        "Vary": "X-Marui-Client",
    }, None


def build_thumbnail(data: bytes, mime: str) -> tuple[bytes, str]:
    """Resize an image to at most THUMB_MAX_EDGE px (with EXIF orientation applied).

    Returns `(thumb_bytes, thumb_mime)`. Falls back gracefully to `(data, mime)` for
    non-raster images (e.g. SVG), animated GIFs, or when Pillow is unavailable.
    """
    if not data or not mime or not mime.startswith("image/"):
        return data, mime
    lower_mime = mime.split(";")[0].strip().lower()
    if lower_mime in ("image/svg+xml", "image/gif") or Image is None or ImageOps is None:
        return data, mime
    try:
        with Image.open(io.BytesIO(data)) as raw:
            if getattr(raw, "is_animated", False) and getattr(raw, "n_frames", 1) > 1:
                return data, mime
            img = ImageOps.exif_transpose(raw)
            width, height = img.size
            if max(width, height) <= THUMB_MAX_EDGE and len(data) <= SMALL_ORIGINAL_BYTES and lower_mime in (
                "image/jpeg",
                "image/png",
                "image/webp",
            ):
                return data, mime
            if max(width, height) > THUMB_MAX_EDGE:
                img.thumbnail((THUMB_MAX_EDGE, THUMB_MAX_EDGE), Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[3])
                out_img = bg
            elif img.mode != "RGB":
                out_img = img.convert("RGB")
            else:
                out_img = img
            buf = io.BytesIO()
            out_img.save(buf, format="JPEG", quality=THUMB_JPEG_QUALITY, optimize=True)
            thumb = buf.getvalue()
            if len(thumb) < len(data) or max(width, height) > THUMB_MAX_EDGE:
                return thumb, "image/jpeg"
            return data, mime
    except Exception:
        return data, mime


async def get_or_create_thumbnail(db, cache_key: str, turn_id: str, data: bytes, mime: str) -> tuple[bytes, str]:
    """Return cached thumbnail from SQLite `image_thumbs` or build and persist it once."""
    async with db.lock:
        cached = await db.one(
            "SELECT mime, data FROM image_thumbs WHERE cache_key=?",
            (cache_key,),
        )
    if cached is not None:
        return cached["data"], cached["mime"]
    thumb_data, thumb_mime = await asyncio.to_thread(build_thumbnail, data, mime)
    async with db.tx():
        await db.run(
            """INSERT OR IGNORE INTO image_thumbs (cache_key, turn_id, mime, data, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (cache_key, turn_id, thumb_mime, thumb_data, time.time()),
        )
    return thumb_data, thumb_mime
