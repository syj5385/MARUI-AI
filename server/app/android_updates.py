"""Self-hosted Android APK release metadata and file resolution."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

DEFAULT_APPLICATION_ID = "kr.marui.chat.nativeapp"
MANIFEST_NAME = "release.json"
APK_DOWNLOAD_PATH = "/v1/android/update/apk"
UPDATE_INFO_PATH = "/v1/android/update"
_APK_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.apk$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_VERSION_NAME_RE = re.compile(r"^[A-Za-z0-9._+-]{1,64}$")


def release_dir(store_path: Path) -> Path:
    override = os.getenv("ANDROID_RELEASE_DIR", "").strip()
    if override:
        return Path(override)
    return store_path / "android-releases"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_apk_path(directory: Path, filename: str) -> Path | None:
    if not isinstance(filename, str) or not _APK_NAME_RE.fullmatch(filename):
        return None
    root = directory.resolve()
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return candidate


def load_release(store_path: Path) -> tuple[dict[str, Any], Path] | None:
    directory = release_dir(store_path)
    manifest_path = directory / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None

    version_code = raw.get("version_code")
    version_name = raw.get("version_name")
    apk_filename = raw.get("apk_filename")
    sha256 = raw.get("sha256")
    if (
        isinstance(version_code, bool)
        or not isinstance(version_code, int)
        or version_code < 1
        or not isinstance(version_name, str)
        or not _VERSION_NAME_RE.fullmatch(version_name.strip())
        or not isinstance(sha256, str)
        or not _SHA256_RE.fullmatch(sha256.lower())
    ):
        return None

    apk_path = _resolve_apk_path(directory, apk_filename)
    if apk_path is None:
        return None

    size_bytes = apk_path.stat().st_size
    if size_bytes <= 0:
        return None

    min_supported = raw.get("min_supported_version_code", version_code)
    if isinstance(min_supported, bool) or not isinstance(min_supported, int) or min_supported < 1:
        min_supported = version_code

    force_update = raw.get("force_update", True)
    if not isinstance(force_update, bool):
        force_update = True

    application_id = raw.get("application_id")
    if not isinstance(application_id, str) or not application_id.strip():
        application_id = DEFAULT_APPLICATION_ID

    release_notes = raw.get("release_notes", "")
    if not isinstance(release_notes, str):
        release_notes = ""

    published_at = raw.get("published_at", "")
    if not isinstance(published_at, str):
        published_at = ""

    info = {
        "available": True,
        "application_id": application_id.strip(),
        "version_code": version_code,
        "version_name": version_name.strip(),
        "min_supported_version_code": min_supported,
        "force_update": force_update,
        "release_notes": release_notes.strip(),
        "apk_filename": apk_path.name,
        "sha256": sha256.lower(),
        "size_bytes": size_bytes,
        "published_at": published_at.strip(),
        "download_path": APK_DOWNLOAD_PATH,
    }
    return info, apk_path
