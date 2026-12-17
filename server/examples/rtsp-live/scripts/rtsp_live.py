"""Read one private IPv4 RTSP feed in a bounded job. No disk, audio, retries or raw diagnostics."""
import base64
import io
import ipaddress
import time
from urllib.parse import quote


def run(job, operation):
    args = job["arguments"]
    try:
        address = ipaddress.IPv4Address(args["device"])
    except ValueError:
        return {"ok": False, "reason": "invalid_target"}
    if not any(address in ipaddress.ip_network(cidr) for cidr in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        return {"ok": False, "reason": "invalid_target"}
    path = args["stream"]
    if path not in ("stream1", "stream2"):
        return {"ok": False, "reason": "invalid_path"}
    if not operation("gateway.network")["live"]:
        return {"ok": True, "simulated": True}
    if not job.get("preview_card"):
        return {"ok": False, "reason": "playback_card_required"}
    try:
        import av
        from PIL import Image
    except ImportError:
        return {"ok": False, "reason": "decoder_unavailable"}
    av.logging.set_level(av.logging.PANIC)
    stage = "credential_unavailable"
    try:
        user = operation("gateway.secret", field="username")["value"]
        password = operation("gateway.secret", field="password")["value"]
        auth = quote(user, safe="") + ":" + quote(password, safe="")
        url = f"rtsp://{auth}@{address}:554/{path}"
        stage = "stream_unavailable"
        deadline = time.monotonic() + 290
        with av.open(url, "r", format="rtsp", timeout=(5, 4),
                     options={"rtsp_transport": "tcp", "allowed_media_types": "video",
                              "analyzeduration": "1000000", "probesize": "1048576"}) as src:
            if not src.streams.video:
                return {"ok": False, "reason": "no_video"}
            video = src.streams.video[0]
            video.thread_count = 1
            stage = "decode_failed"
            due = 0
            sent = 0
            for frame in src.decode(video):
                now = time.monotonic()
                if now >= deadline:
                    break
                if now < due:
                    continue
                due = now + 1/3
                scale = min(1, 800 / frame.width, 600 / frame.height)
                image = frame.reformat(width=max(1, int(frame.width*scale)),
                                       height=max(1, int(frame.height*scale)), format="rgb24").to_image()
                for quality in (74, 55, 36):
                    with io.BytesIO() as out:
                        image.save(out, "JPEG", quality=quality)
                        data = out.getvalue()
                    if len(data) <= 100*1024:
                        break
                else:
                    return {"ok": False, "reason": "frame_too_large"}
                operation("gateway.preview", content=base64.b64encode(data).decode("ascii"))
                sent += 1
            if not sent:
                return {"ok": False, "reason": "no_frame"}
            return {"ok": True, "frames": sent}
    except TimeoutError:
        return {"ok": False, "reason": "timeout"}
    except OperationError:
        return {"ok": False, "reason": "media_unavailable"}
    except Exception as exc:
        if isinstance(exc, getattr(av.error, "HTTPUnauthorizedError", ())):
            stage = "authentication_failed"
        return {"ok": False, "reason": stage}
