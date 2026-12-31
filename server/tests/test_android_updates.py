import hashlib
import json
from pathlib import Path
import sys

import pytest

from test_gateway import KEY, server

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import publish_android_apk

pytestmark = pytest.mark.asyncio
INFO_URL = "/v1/android/update"
APK_URL = "/v1/android/update/apk"


@pytest.mark.parametrize("code,name,expected", [
    (78, "1.0.26", (79, "1.1.0")),
    (79, "1.1.0", (80, "1.1.1")),
    (80, "1.1.1", (81, "1.1.2")),
    (105, "1.10.0", (106, "1.10.1")),
])
async def test_android_release_series(code, name, expected):
    release = {"available": True, "version_code": code, "version_name": name}
    assert publish_android_apk.next_release_version(release, 79, "1.1.0") == expected


async def test_android_update_absent_and_publish_flow(server, tmp_path):
    # Before any APK is published, endpoint reports unavailable without auth errors.
    info = await server.get(INFO_URL)
    assert info.status_code == 200
    assert info.json() == {"available": False}
    assert info.headers.get("cache-control") == "no-store"

    missing = await server.get(APK_URL)
    assert missing.status_code == 404

    apk_bytes = b"PK\x03\x04fake-signed-marui-apk-payload" * 64
    source_apk = tmp_path / "app-release.apk"
    source_apk.write_bytes(apk_bytes)
    release_dir = server.gateway.db.path / "android-releases"

    rc = publish_android_apk.main(
        [
            str(source_apk),
            "--manifest-out",str(tmp_path / "android-update.json"),
            "--version-code",
            "53",
            "--version-name",
            "1.0.1",
            "--notes",
            "강제 업데이트 테스트\n안정성 개선",
            "--dest",
            str(release_dir),
        ]
    )
    assert rc == 0

    expected_sha = hashlib.sha256(apk_bytes).hexdigest()
    manifest = json.loads((tmp_path/"android-update.json").read_text())
    assert manifest == json.loads((release_dir/"release.json").read_text())
    assert manifest["sha256"] == expected_sha

    # Unauthenticated check & download (before login)
    info = await server.get(INFO_URL)
    assert info.status_code == 200
    data = info.json()
    assert data["available"] is True
    assert data["application_id"] == "kr.marui.chat.nativeapp"
    assert data["version_code"] == 53
    assert data["version_name"] == "1.0.1"
    assert data["min_supported_version_code"] == 53
    assert data["force_update"] is True
    assert data["release_notes"] == "강제 업데이트 테스트\n안정성 개선"
    assert data["sha256"] == expected_sha
    assert data["size_bytes"] == len(apk_bytes)
    assert data["download_path"] == APK_URL

    download = await server.get(APK_URL)
    assert download.status_code == 200
    assert download.headers.get("content-type", "").startswith("application/vnd.android.package-archive")
    assert download.headers.get("x-apk-sha256") == expected_sha
    assert download.content == apk_bytes

    # Authenticated check & download (after login with Bearer key)
    auth_info = await server.get(INFO_URL, headers=KEY)
    assert auth_info.status_code == 200
    assert auth_info.json()["version_code"] == 53
    auth_download = await server.get(APK_URL, headers=KEY)
    assert auth_download.status_code == 200
    assert auth_download.content == apk_bytes

    # Publishing a newer release replaces the manifest and prunes the old APK by default.
    apk_bytes_v2 = b"PK\x03\x04newer-marui-apk-v2" * 32
    source_apk_v2 = tmp_path / "app-release-v2.apk"
    source_apk_v2.write_bytes(apk_bytes_v2)
    rc2 = publish_android_apk.main(
        [
            str(source_apk_v2),
            "--version-code",
            "54",
            "--version-name",
            "1.0.2",
            "--dest",
            str(release_dir),
        ]
    )
    assert rc2 == 0
    assert [p.name for p in release_dir.glob("*.apk")] == ["marui-native-1.0.2-54.apk"]
    assert (await server.get(INFO_URL)).json()["version_code"] == 54


async def test_android_update_rejects_path_traversal(server):
    release_dir = server.gateway.db.path / "android-releases"
    release_dir.mkdir(parents=True, exist_ok=True)
    secret = server.gateway.db.path / "secret.apk"
    secret.write_bytes(b"secret")
    (release_dir / "release.json").write_text(
        json.dumps(
            {
                "version_code": 99,
                "version_name": "9.9.9",
                "apk_filename": "../secret.apk",
                "sha256": hashlib.sha256(b"secret").hexdigest(),
            }
        ),
        encoding="utf-8",
    )

    info = await server.get(INFO_URL)
    assert info.status_code == 200
    assert info.json() == {"available": False}
    assert (await server.get(APK_URL)).status_code == 404
