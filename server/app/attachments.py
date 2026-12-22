"""Attachment validation and conversion for session prompts."""
import base64
import binascii
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from . import chat_uploads

IMAGE_LIMIT = 240_000
ATTACHMENT_BODY_LIMIT = 72 * 1024**2  # Legacy JSON, including one Base64 50 MiB file.
CHAT_MEDIA_TYPE = b"application/vnd.marui.chat"
CHAT_METADATA_LIMIT = 4 * 1024**2
REPLY_IMAGE_LIMIT = 8 * 1024 * 1024
IMAGE_RPC_LIMIT = 12 * 1024 * 1024
IMAGE_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
ImageData = Annotated[str, StringConstraints(min_length=8, max_length=IMAGE_LIMIT)]


class Attachment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    kind: Literal["image", "video", "text", "zip", "document", "archive", "audio", "file"]
    name: Annotated[str, StringConstraints(min_length=1, max_length=180)]
    text: Annotated[str, StringConstraints(min_length=1, max_length=chat_uploads.FILE_LIMIT)] | None = None
    data: Annotated[str, StringConstraints(min_length=4, max_length=chat_uploads.ENCODED_LIMIT)] | None = None
    binary_size: Annotated[int, Field(ge=0, le=chat_uploads.TOTAL_LIMIT)] | None = None
    source_size: Annotated[int, Field(ge=0, le=chat_uploads.TOTAL_LIMIT)] | None = None
    frame_sizes: list[Annotated[int, Field(gt=0, le=IMAGE_LIMIT * 3 // 4)]] = Field(default_factory=list, max_length=4)
    frames: list[ImageData] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def validate_payload(self):
        if not self.name.isprintable():
            raise ValueError("Invalid attachment name")
        if self.kind not in ("image", "video"):
            if self.frames or self.frame_sizes or self.source_size is not None or sum(v is not None for v in (self.data,self.text,self.binary_size)) != 1:
                raise ValueError("Expected one attachment payload")
            if self.kind != "text" and (self.text is not None or
                    self.kind != "file" and chat_uploads.file_kind(self.name) != self.kind):
                raise ValueError("Invalid file extension or payload")
            return self
        if self.data is not None or self.binary_size is not None:
            raise ValueError("Expected media frames")
        if self.text is not None or bool(self.frames) == bool(self.frame_sizes):
            raise ValueError("Expected either inline or streamed frames")
        if self.kind == "image" and len(self.frames or self.frame_sizes) != 1:
            raise ValueError("Expected JPEG attachment frames")
        for frame in self.frames:
            try:
                data = base64.b64decode(frame, validate=True)
            except (binascii.Error, ValueError) as error:
                raise ValueError("Invalid image encoding") from error
            if not data.startswith(b"\xff\xd8\xff") or not data.endswith(b"\xff\xd9"):
                raise ValueError("Expected a JPEG image")
        return self


def prompt_blocks(value):
    if isinstance(value, str):
        return [{"type": "text", "text": value}]
    blocks = [{"type": "text", "text": value["message"]}]
    for item in value["attachments"]:
        name = item["name"]
        if "upload_id" in item:
            blocks.append({"type": "text", "text": chat_uploads.prompt(item)})
            continue
        if item["kind"] == "text":
            blocks.append({"type": "text", "text": f"Attached text file: {name}\n\n{item['text']}"})
            continue
        descriptor = "Attached video, sampled frames in chronological order (no audio)" if item["kind"] == "video" else "Attached image"
        blocks.append({"type": "text", "text": f"{descriptor}: {name}"})
        blocks.extend({"type": "image", "mimeType": "image/jpeg", "data": data} for data in item["frames"])
    return blocks


def reply_image(value, mime=None):
    if mime is not None and (not isinstance(mime, str) or mime not in IMAGE_EXTENSIONS):
        return None
    if not isinstance(value, str):
        return None
    if value.startswith("data:"):
        header, _, value = value.partition(",")
        source = header[5:].removesuffix(";base64")
        if header != f"data:{source};base64" or source not in IMAGE_EXTENSIONS or (mime and mime != source):
            return None
        mime = source
    if len(value) > 4 * ((REPLY_IMAGE_LIMIT + 2) // 3):
        return None
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        return None
    return raster_image(data, mime)


def raster_image(data, mime=None):
    if len(data) > REPLY_IMAGE_LIMIT:
        return None
    valid = {
        "image/jpeg": data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR",
        "image/gif": data.startswith((b"GIF87a", b"GIF89a")),
        "image/webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    }
    if mime is None:
        mime = next((kind for kind, matches in valid.items() if matches), None)
    return (mime, data) if valid.get(mime) else None


def image_reference(session_id, turn_id, source, position, name):
    return {"kind": "image", "name": name,
            "url": f"/v1/sessions/{session_id}/turns/{turn_id}/images/{source}/{position}"}


def reply_reference(session_id, turn_id, position, mime):
    name = f"marui-{turn_id[5:13]}-{position + 1}.{IMAGE_EXTENSIONS[mime]}"
    return image_reference(session_id, turn_id, "assistant", position, name)
