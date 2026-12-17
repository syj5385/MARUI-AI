"""One bounded, user-requested frame. No filesystem, URL logging or automatic fallback."""
import base64
import io
import ipaddress
import time
from urllib.parse import quote


def capture(host, path, user, password):
    try:
        import av
        from PIL import Image
    except ImportError:
        return {"ok": False, "reason": "decoder_unavailable"}
    av.logging.set_level(av.logging.PANIC)
    auth = quote(user, safe="") + ":" + quote(password, safe="")
    url = f"rtsp://{auth}@{host}:554/{path}"
    deadline = time.monotonic() + 9
    stage = "stream_unavailable"
    try:
        with av.open(url, "r", format="rtsp", timeout=(4, 3),
                     options={"rtsp_transport": "tcp", "allowed_media_types": "video",
                              "analyzeduration": "1000000", "probesize": "1048576"}) as src:
            if not src.streams.video:
                return {"ok": False, "reason": "no_video"}
            video = src.streams.video[0]
            video.thread_count = 1
            stage = "decode_failed"
            for packet in src.demux(video):
                if time.monotonic() >= deadline:
                    return {"ok": False, "reason": "timeout"}
                frames = packet.decode()
                if frames:
                    frame = frames[0]
                    break
            else:
                return {"ok": False, "reason": "no_frame"}
            scale = min(1, 1280 / frame.width, 960 / frame.height)
            image = frame.reformat(width=max(1, int(frame.width * scale)),
                                   height=max(1, int(frame.height * scale)), format="rgb24").to_image()
        stage = "jpeg_failed"
        for quality in (84, 68, 50):
            with io.BytesIO() as out:
                image.save(out, "JPEG", quality=quality)
                data = out.getvalue()
            if len(data) <= 180 * 1024:
                return {"ok": True, "_attachments": [
                    {"name": "camera.jpg", "encoding": "base64", "purpose": "delivery",
                     "content": base64.b64encode(data).decode("ascii")}]}
        return {"ok": False, "reason": "frame_too_large"}
    except TimeoutError:
        return {"ok": False, "reason": "timeout"}
    except Exception as exc:
        if isinstance(exc, getattr(av.error, "HTTPUnauthorizedError", ())):
            stage = "authentication_failed"
        return {"ok": False, "reason": stage}


def run(job, operation):
    args = job["arguments"]
    try:
        address = ipaddress.IPv4Address(args["device"])
    except ValueError:
        return {"ok": False, "reason": "invalid_target"}
    if not any(address in ipaddress.ip_network(cidr) for cidr in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        return {"ok": False, "reason": "invalid_target"}
    if args["stream"] not in ("stream1", "stream2"):
        return {"ok": False, "reason": "invalid_path"}
    if not operation("gateway.network")["live"]:
        return {"ok": True, "simulated": True}
    try:
        user = operation("gateway.secret", field="username")["value"]
        password = operation("gateway.secret", field="password")["value"]
    except (KeyError, OperationError):
        return {"ok": False, "reason": "credential_unavailable"}
    if not user or not password:
        return {"ok": False, "reason": "credential_unavailable"}
    return capture(str(address), args["stream"], user, password)
