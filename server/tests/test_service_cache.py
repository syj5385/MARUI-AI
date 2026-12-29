import sys
import time
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from app import backend as backend_module
from app.backend import Codex
from app.main import CHAT_COOKIE, create_app
from app.store import Store, digest

KEY = {"Authorization": "Bearer first"}
FAKE = Path(__file__).with_name("fake_app_server.py")


@pytest_asyncio.fixture
async def server(tmp_path, monkeypatch):
    monkeypatch.setattr(backend_module, "WORKSPACE", tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path.resolve() / "codex"))
    db = Store(tmp_path / "db")
    app = create_app(db, Codex([sys.executable, str(FAKE)]))
    async with app.router.lifespan_context(app):
        async with db.tx():
            await db.run(
                "INSERT INTO clients (owner_id,token_hash,role,enabled,created_at,codex_access) "
                "VALUES ('first',?,'operator',1,0,1)",
                (digest("first"),),
            )
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            client.db = db
            client.gateway = app.state.gateway
            yield client


def test_chat_web_contains_general_settings_menu():
    root = Path(__file__).resolve().parent.parent / "app" / "chat_web"
    html = (root / "index.html").read_text(encoding="utf-8")
    updates_html = (root / "updates.html").read_text(encoding="utf-8")
    assert 'id="common-settings-nav"' in html
    assert ">일반 설정<" in html
    assert 'id="common-settings-panel"' in html
    assert ">기본 모델<" in html
    assert 'id="instant-session-model"' not in html
    assert 'id="instant-session-reasoning" class="reasoning-slider" type="range"' not in html
    assert 'id="instant-minutes"' not in html and 'id="instant-limit"' not in html
    assert "서비스 세션" not in html and "service-cache-enabled" not in html
    assert 'id="default-session-model"' in html
    assert 'id="default-session-reasoning"' in html
    assert 'id="show-updates"' in html
    assert 'href="/conversions/updates"' in html
    assert 'id="updates-dialog"' not in html
    assert 'id="updates-back"' in updates_html
    assert 'id="updates-content"' in updates_html


@pytest.mark.asyncio
async def test_update_notes_endpoint_and_page_require_auth(server):
    # Unauthenticated access is blocked / redirected
    unauth_page = await server.get("/conversions/updates", follow_redirects=False)
    assert unauth_page.status_code == 302
    assert unauth_page.headers["location"] == "/conversions"
    assert (await server.get("/conversions/update.md")).status_code == 401

    # Browser cookie login unlocks both the dedicated page and markdown source
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    logged = await server.post("/v1/browser/login", headers=origin | KEY)
    assert logged.status_code == 200, logged.text
    cookie_headers = {"Cookie": f"{CHAT_COOKIE}={logged.cookies[CHAT_COOKIE]}"}

    page = await server.get("/conversions/updates", headers=cookie_headers)
    assert page.status_code == 200
    assert 'id="updates-back"' in page.text

    resp = await server.get("/conversions/update.md", headers=cookie_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/markdown")
    assert resp.headers["cache-control"] == "no-store"
    assert "## 2026-12-11 (KST)" in resp.text
    assert "서비스 조회 결과 동적 TTL 임시 캐시 및 일반 설정" in resp.text
    assert "웹 채팅 업데이트 내역 전용 페이지" in resp.text

    # Bearer key also allowed for markdown endpoint
    bearer_resp = await server.get("/conversions/update.md", headers=KEY)
    assert bearer_resp.status_code == 200


def test_chat_release_tracks_asset_bytes_only(tmp_path):
    from app.main import chat_assets
    chat, keys = tmp_path / "chat", tmp_path / "keys"
    (chat / "vendor").mkdir(parents=True)
    keys.mkdir()
    (chat / "index.html").write_text("__CHAT_BUILD__")
    for path in [chat/"sw.js", chat/"app.js", chat/"theme.js", chat/"style.css",
                 chat/"vendor"/"markdown-it.js", keys/"style.css", keys/"actions.js"]:
        path.write_text("initial")
    first = chat_assets(chat, keys)
    (chat/"app.js").touch()
    assert chat_assets(chat, keys)==first
    for path in (chat/"app.js",chat/"style.css",chat/"theme.js",keys/"style.css"):
        original=path.read_bytes()
        path.write_text("changed")
        version, html, worker=chat_assets(chat, keys)
        assert version!=first[0] and html==version.encode() and worker!=first[2]
        path.write_bytes(original)
        assert chat_assets(chat, keys)==first


@pytest.mark.asyncio
async def test_pwa_manifest_service_worker_icons_and_html_meta(server):
    manifest_resp = await server.get("/manifest.webmanifest")
    assert manifest_resp.status_code == 200
    assert "application/manifest+json" in manifest_resp.headers["content-type"]
    manifest = manifest_resp.json()
    assert manifest["id"] == "/"
    assert manifest["scope"] == "/"
    assert manifest["start_url"] == "/conversions"
    assert manifest["display"] == "standalone"
    purposes = {icon["purpose"] for icon in manifest["icons"]}
    assert {"any", "maskable"}.issubset(purposes)

    # Alias /manifest.json also works
    assert (await server.get("/manifest.json")).status_code == 200

    # Service worker has root scope header and CSP allows worker-src 'self'
    sw_resp = await server.get("/sw.js")
    assert sw_resp.status_code == 200
    assert sw_resp.headers["service-worker-allowed"] == "/"
    assert "worker-src 'self'" in sw_resp.headers["content-security-policy"]
    assert "manifest-src 'self'" in sw_resp.headers["content-security-policy"]
    assert 'pathname.startsWith("/v1/")' in sw_resp.text

    build=(await server.head("/conversions")).headers["x-marui-chat-build"]
    assert len(build)==20 and ("// chat-release "+build) in sw_resp.text
    for url in ("/conversions","/marui"):
        response=await server.get(url)
        assert response.headers["x-marui-chat-build"]==build
        assert 'name="marui-chat-build" content="'+build+'"' in response.text
        assert "__CHAT_BUILD__" not in response.text and "no-store" in response.headers["cache-control"]
    assert (await server.get("/sw.js")).content==sw_resp.content

    # Offline fallback, helper script, and PNG icons
    assert (await server.get("/offline.html")).status_code == 200
    assert (await server.get("/conversions/pwa.js")).status_code == 200
    for icon_path in ("/conversions/icon-192.png", "/conversions/icon-512.png", "/conversions/icon-maskable-512.png"):
        icon_resp = await server.get(icon_path)
        assert icon_resp.status_code == 200
        assert icon_resp.headers["content-type"] == "image/png"
        assert icon_resp.content.startswith(b"\x89PNG\r\n\x1a\n")

    # All internal HTML pages include manifest, viewport-fit=cover, apple-mobile-web-app-capable, and pwa.js
    root = Path(__file__).resolve().parent.parent / "app"
    for rel in ("chat_web/index.html", "chat_web/updates.html", "key_web/index.html", "home_web/index.html"):
        html = (root / rel).read_text(encoding="utf-8")
        assert 'rel="manifest" href="/manifest.webmanifest"' in html, rel
        assert "viewport-fit=cover" in html, rel
        assert 'name="apple-mobile-web-app-capable" content="yes"' in html, rel
        assert "/conversions/pwa.js" in html, rel


@pytest.mark.asyncio
@pytest.mark.parametrize("partial", [False, True])
async def test_existing_v56_auxiliary_settings_upgrade(tmp_path, monkeypatch, partial):
    monkeypatch.setattr(backend_module, "WORKSPACE", tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    db = Store(tmp_path / "db")
    from legacy_db import open_v57
    await open_v57(db)
    try:
        async with db.tx():
            await db.run("INSERT INTO clients(owner_id,token_hash,role,enabled,created_at,codex_access) "
                         "VALUES ('first',?,'operator',1,0,1)", (digest("first"),))
            await db.run("""INSERT INTO general_cache_settings
                (owner_id,enabled,service_session_cache_enabled,disabled_service_ids,default_backend,
                 default_model,default_reasoning_effort,auxiliary_backend,auxiliary_model,updated_at)
                VALUES ('first',1,0,'["ledger"]','codex','test','low','codex','test',1)""")
            await db.run("ALTER TABLE general_cache_settings DROP COLUMN auxiliary_reasoning_effort")
            if not partial:
                await db.run("ALTER TABLE general_cache_settings DROP COLUMN auxiliary_model")
                await db.run("ALTER TABLE general_cache_settings DROP COLUMN auxiliary_backend")
            await db.run("PRAGMA user_version=56")
    finally:
        await db.close()

    for restart in range(2):
        app = create_app(Store(tmp_path / "db"), Codex([sys.executable, str(FAKE)]))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                         base_url="http://test", headers=KEY) as client:
                result = await client.get("/v1/settings/general")
                assert result.status_code == 200, result.text
                settings = result.json()
                assert settings["default_model"] == "test" and settings["default_reasoning_effort"] == "low"
                assert "service_session_cache_enabled" not in settings
                assert settings["auxiliary_backend"] == ("codex" if partial or restart else None)
                assert settings["auxiliary_model"] == ("test" if partial or restart else None)
                assert settings["auxiliary_reasoning_effort"] == ("low" if restart else None)
                if not restart:
                    saved = await client.put("/v1/settings/general", json={
                        "auxiliary_backend": "codex", "auxiliary_model": "test", "auxiliary_reasoning_effort": "low",
                    })
                    assert saved.status_code == 200, saved.text
