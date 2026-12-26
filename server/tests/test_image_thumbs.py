import io
from types import SimpleNamespace

from app import image_thumbs


def _req(headers=None):
    return SimpleNamespace(headers=headers or {})


def test_web_gets_no_store_and_android_gets_8h_max_age_and_etag():
    payload = b"sample-image-bytes"

    web_headers, web_etag = image_thumbs.cache_headers(_req({}), payload)
    assert web_headers["Cache-Control"] == "private, no-store"
    assert web_headers["Vary"] == "X-Marui-Client"
    assert web_etag is None

    android_headers, android_etag = image_thumbs.cache_headers(
        _req({"x-marui-client": "android-native"}), payload
    )
    assert android_headers["Cache-Control"] == "private, max-age=28800"
    assert android_headers["ETag"] == android_etag
    assert android_headers["Vary"] == "X-Marui-Client"
    assert android_etag and android_etag.startswith('"') and android_etag.endswith('"')

    assert image_thumbs.etag_matches(_req({"if-none-match": android_etag}), android_etag)
    assert image_thumbs.etag_matches(_req({"if-none-match": f'W/{android_etag}'}), android_etag)
    assert not image_thumbs.etag_matches(_req({"if-none-match": '"other"'}), android_etag)


def test_build_thumbnail_resizes_large_image_when_pillow_available():
    if image_thumbs.Image is None:
        raw = b"not-a-real-image"
        out, mime = image_thumbs.build_thumbnail(raw, "image/jpeg")
        assert out == raw and mime == "image/jpeg"
        return

    buf = io.BytesIO()
    image_thumbs.Image.new("RGB", (1200, 900), (40, 120, 200)).save(buf, format="JPEG", quality=95)
    raw = buf.getvalue()

    thumb_bytes, thumb_mime = image_thumbs.build_thumbnail(raw, "image/jpeg")
    assert thumb_mime == "image/jpeg"
    with image_thumbs.Image.open(io.BytesIO(thumb_bytes)) as img:
        assert max(img.size) <= image_thumbs.THUMB_MAX_EDGE
        assert img.size == (480, 360)


def test_build_thumbnail_skips_svg():
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"
    out, mime = image_thumbs.build_thumbnail(svg, "image/svg+xml")
    assert out == svg and mime == "image/svg+xml"
