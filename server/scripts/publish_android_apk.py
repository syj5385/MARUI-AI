#!/usr/bin/env python3
"""Publish a signed MaruiAndroidNative APK into the gateway release directory.

Examples:
  # Copy directly into a host/mounted release directory
  python3 scripts/publish_android_apk.py MaruiAndroidNative/app/build/outputs/apk/release/app-release.apk \
      --version-code 53 --version-name 1.0.1 --notes "버그 수정 및 성능 개선" \
      --dest /state/gateway/android-releases

  # Copy into a running gateway container's /state/gateway/android-releases volume
  python3 scripts/publish_android_apk.py app-release.apk \
      --version-code 53 --version-name 1.0.1 --notes "긴급 보안 업데이트" \
      --container llm-gateway-gateway-1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_APP_ID = "kr.marui.chat.nativeapp"
CONTAINER_DEST = "/state/gateway/android-releases"
_BADGING_RE = re.compile(
    r"package:\s+name='([^']+)'\s+versionCode='(\d+)'\s+versionName='([^']+)'"
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_apk_metadata(apk_path: Path) -> tuple[str | None, int | None, str | None]:
    aapt2 = shutil.which("aapt2")
    if not aapt2:
        sdk = os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT")
        if sdk:
            candidates = sorted(Path(sdk).glob("build-tools/*/aapt2"), reverse=True)
            if candidates:
                aapt2 = str(candidates[0])
    if not aapt2:
        return None, None, None
    try:
        result = subprocess.run(
            [aapt2, "dump", "badging", str(apk_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except OSError:
        return None, None, None
    match = _BADGING_RE.search(result.stdout or "")
    if not match:
        return None, None, None
    return match.group(1), int(match.group(2)), match.group(3)


def _safe_filename(version_name: str, version_code: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", version_name).strip("-.")
    if not cleaned:
        cleaned = "release"
    return f"marui-native-{cleaned}-{version_code}.apk"


def publish_to_dir(
    apk_path: Path,
    dest_dir: Path,
    *,
    version_code: int,
    version_name: str,
    application_id: str,
    min_supported_version_code: int,
    force_update: bool,
    release_notes: str,
    prune_old: bool,
) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=True)
    apk_filename = _safe_filename(version_name, version_code)
    digest = _sha256(apk_path)
    size_bytes = apk_path.stat().st_size
    if size_bytes <= 0:
        raise ValueError("APK file is empty.")

    target_apk = dest_dir / apk_filename
    tmp_apk = dest_dir / f".{apk_filename}.tmp.{os.getpid()}"
    try:
        shutil.copy2(apk_path, tmp_apk)
        os.chmod(tmp_apk, 0o644)
        os.replace(tmp_apk, target_apk)
    finally:
        if tmp_apk.exists():
            tmp_apk.unlink(missing_ok=True)

    manifest = {
        "application_id": application_id,
        "version_code": version_code,
        "version_name": version_name,
        "min_supported_version_code": min_supported_version_code,
        "force_update": force_update,
        "release_notes": release_notes.strip(),
        "apk_filename": apk_filename,
        "sha256": digest,
        "size_bytes": size_bytes,
        "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    manifest_path = dest_dir / "release.json"
    tmp_manifest = dest_dir / f".release.json.tmp.{os.getpid()}"
    try:
        tmp_manifest.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(tmp_manifest, 0o644)
        os.replace(tmp_manifest, manifest_path)
    finally:
        if tmp_manifest.exists():
            tmp_manifest.unlink(missing_ok=True)

    if prune_old:
        for existing in dest_dir.glob("*.apk"):
            if existing.name != apk_filename:
                existing.unlink(missing_ok=True)

    return manifest


def publish_to_container(
    apk_path: Path,
    container: str,
    container_dir: str,
    *,
    version_code: int,
    version_name: str,
    application_id: str,
    min_supported_version_code: int,
    force_update: bool,
    release_notes: str,
) -> dict:
    with tempfile.TemporaryDirectory() as staging:
        stage_dir = Path(staging)
        manifest = publish_to_dir(
            apk_path,
            stage_dir,
            version_code=version_code,
            version_name=version_name,
            application_id=application_id,
            min_supported_version_code=min_supported_version_code,
            force_update=force_update,
            release_notes=release_notes,
            prune_old=False,
        )
        apk_filename = manifest["apk_filename"]
        subprocess.run(
            ["docker", "exec", container, "mkdir", "-p", container_dir],
            check=True,
        )
        subprocess.run(
            ["docker", "cp", str(stage_dir / apk_filename), f"{container}:{container_dir}/{apk_filename}"],
            check=True,
        )
        subprocess.run(
            ["docker", "cp", str(stage_dir / "release.json"), f"{container}:{container_dir}/release.json"],
            check=True,
        )
        return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Publish a MaruiAndroidNative APK to the Gateway release volume."
    )
    parser.add_argument("apk", type=Path, help="Path to the signed APK file.")
    parser.add_argument("--version-code", type=int, help="Android versionCode (auto-detected if aapt2 is available).")
    parser.add_argument("--version-name", type=str, help="Android versionName (auto-detected if aapt2 is available).")
    parser.add_argument("--app-id", type=str, default=None, help=f"Android applicationId (default: {DEFAULT_APP_ID}).")
    parser.add_argument(
        "--min-version-code",
        type=int,
        default=None,
        help="Minimum supported versionCode (defaults to version-code for mandatory updates).",
    )
    parser.add_argument(
        "--optional",
        action="store_true",
        help="Mark this release as optional instead of mandatory (default is mandatory).",
    )
    parser.add_argument("--notes", type=str, default="", help="Release notes shown in the update dialog.")
    parser.add_argument("--notes-file", type=Path, default=None, help="UTF-8 text file containing release notes.")
    parser.add_argument(
        "--dest",
        type=Path,
        default=Path(os.getenv("ANDROID_RELEASE_DIR", CONTAINER_DEST)),
        help=f"Target release directory (default: {CONTAINER_DEST} or $ANDROID_RELEASE_DIR).",
    )
    parser.add_argument(
        "--container",
        type=str,
        default=None,
        help="Copy into a running Docker container (e.g. llm-gateway-gateway-1) instead of a local path.",
    )
    parser.add_argument(
        "--keep-old",
        action="store_true",
        help="Keep previous APK files in --dest instead of removing them.",
    )
    args = parser.parse_args(argv)

    apk_path = args.apk.expanduser().resolve()
    if not apk_path.is_file():
        parser.error(f"APK file not found: {apk_path}")

    detected_id, detected_code, detected_name = _extract_apk_metadata(apk_path)
    version_code = args.version_code if args.version_code is not None else detected_code
    version_name = args.version_name if args.version_name is not None else detected_name
    application_id = args.app_id or detected_id or DEFAULT_APP_ID

    if version_code is None or version_code < 1:
        parser.error("--version-code is required (aapt2 auto-detection unavailable).")
    if not version_name:
        parser.error("--version-name is required (aapt2 auto-detection unavailable).")

    notes = args.notes
    if args.notes_file is not None:
        notes = args.notes_file.read_text(encoding="utf-8")

    min_code = args.min_version_code if args.min_version_code is not None else version_code
    force_update = not args.optional

    if args.container:
        manifest = publish_to_container(
            apk_path,
            args.container,
            str(args.dest),
            version_code=version_code,
            version_name=version_name,
            application_id=application_id,
            min_supported_version_code=min_code,
            force_update=force_update,
            release_notes=notes,
        )
    else:
        manifest = publish_to_dir(
            apk_path,
            args.dest,
            version_code=version_code,
            version_name=version_name,
            application_id=application_id,
            min_supported_version_code=min_code,
            force_update=force_update,
            release_notes=notes,
            prune_old=not args.keep_old,
        )

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
