import sys
import time
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from app import backend as backend_module
from app.backend import Codex
from app.main import CHAT_COOKIE, create_app
from app.service_cache import (
    TTL_TIERS,
    classify_ttl_tier,
    invalidate_service_cache,
    is_mutating_request,
    lookup_service_cache,
    record_service_cache,
    save_cache_settings,
    wants_fresh_lookup,
)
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
                "INSERT INTO clients (owner_id,token_hash,role,enabled,created_at,codex_access,marui_execution) "
                "VALUES ('first',?,'operator',1,0,1,1)",
                (digest("first"),),
            )
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            client.db = db
            client.gateway = app.state.gateway
            yield client


def test_dynamic_ttl_classification_and_guards():
    tier, seconds = classify_ttl_tier("결혼식 장소가 어디야?", "서울 강남구 그랜드 웨딩홀 3층입니다.")
    assert tier == "long"
    assert seconds == TTL_TIERS["long"]

    tier, seconds = classify_ttl_tier("이번 달 지출 내역 알려줘", "총 45만원 지출했습니다.")
    assert tier == "medium"
    assert seconds == TTL_TIERS["medium"]

    tier, seconds = classify_ttl_tier("오늘 거실 온도 몇 도야?", "23도입니다.")
    assert tier == "short"
    assert seconds == TTL_TIERS["short"]

    tier, seconds = classify_ttl_tier("지금 거실 불 켜져 있어?", "켜져 있습니다.")
    assert tier == "none"
    assert seconds == 0

    tier, seconds = classify_ttl_tier("결혼식 장소가 어디야?", "서비스 실행 시간이 초과되었습니다.")
    assert tier == "none"
    assert seconds == 0

    tier, seconds = classify_ttl_tier("API 키 알려줘", "토큰은 gw_abcdefghijklmnopqrstuvwxyz123456 입니다.")
    assert tier == "none"
    assert seconds == 0

    assert is_mutating_request("오늘 점심 12000원 기록해줘")
    assert is_mutating_request("거실 불 꺼줘")
    assert is_mutating_request("조회해줘", route_intent="delete")
    assert is_mutating_request("조회해줘", mutating_tools_used=True)
    assert not is_mutating_request("결혼식 장소가 어디야?")

    assert wants_fresh_lookup("결혼식 장소 최신 정보로 다시 확인해줘")
    assert not wants_fresh_lookup("결혼식 장소 어디야?")


@pytest.mark.asyncio
async def test_service_cache_store_lookup_expiry_and_invalidation(server):
    db = server.db
    now = time.time()
    async with db.tx():
        await db.run(
            """
            INSERT INTO managed_services (
                registration_id, owner_id, service_id, enabled, backend, model, created_at, updated_at
            ) VALUES ('reg_notes', 'first', 'wedding-notes', 1, 'codex', 'test', ?, ?)
            """,
            (now, now),
        )
        await db.run(
            "INSERT INTO managed_service_profiles (registration_id, display_name) VALUES ('reg_notes', '결혼식 메모')",
        )
        saved = await record_service_cache(
            db,
            "first",
            service_id="wedding-notes",
            display_name="결혼식 메모",
            source_type="managed",
            query="결혼식 장소가 어디야?",
            reply="서울 강남구 아모리스 웨딩홀 2층입니다.",
            now=now,
        )
    assert saved is not None
    assert saved["ttl_tier"] == "long"

    # An unplanned read cannot set a TTL or evict unrelated model-selected results.
    async with db.tx():
        assert await record_service_cache(
            db, "first", service_id="wedding-notes", display_name="결혼식 메모",
            source_type="managed", query="예식 시간", reply="오후 2시",
            source_turn_id="unplanned", now=now,
        ) is None

    async with db.lock:
        hits = await lookup_service_cache(db, "first", "예식 결혼식 장소 알려줘", now=now + 60)
    assert len(hits) == 1
    assert "아모리스 웨딩홀" in hits[0]["reply"]

    # Bypass query skips cache
    async with db.lock:
        assert await lookup_service_cache(db, "first", "결혼식 장소 최신으로 다시 확인해줘", now=now + 60) == []

    # Expired entry is not returned
    async with db.lock:
        assert await lookup_service_cache(db, "first", "결혼식 장소 어디야?", now=now + TTL_TIERS["long"] + 1) == []

    # Mutating request invalidates cache for that service
    async with db.tx():
        result = await record_service_cache(
            db,
            "first",
            service_id="wedding-notes",
            display_name="결혼식 메모",
            source_type="managed",
            query="결혼식 장소 변경해줘",
            reply="변경했습니다.",
            now=now + 120,
        )
    assert result is None
    async with db.lock:
        assert await lookup_service_cache(db, "first", "결혼식 장소 어디야?", now=now + 130) == []


@pytest.mark.asyncio
async def test_general_settings_api_defaults_per_service_toggle_and_clear(server):
    db = server.db
    now = time.time()
    async with db.tx():
        await db.run(
            """
            INSERT INTO managed_services (
                registration_id, owner_id, service_id, enabled, backend, model, created_at, updated_at
            ) VALUES ('reg_ledger', 'first', 'household-ledger', 1, 'codex', 'test', ?, ?)
            """,
            (now, now),
        )
        await db.run(
            "INSERT INTO managed_service_profiles (registration_id, display_name) VALUES ('reg_ledger', '가계부')",
        )
        await record_service_cache(
            db,
            "first",
            service_id="household-ledger",
            display_name="가계부",
            source_type="managed",
            query="결혼식 예산 총액이 얼마야?",
            reply="결혼식 예산 총액은 3,000만원입니다.",
            now=now,
        )
        await record_service_cache(
            db,
            "first",
            service_id="marui",
            display_name="마루이 서비스",
            source_type="connected",
            query="안방 에어컨 모델명 알려줘",
            reply="LG 휘센 FQ18입니다.",
            now=now,
        )

    # Default is enabled=True, both managed and connected services appear and are enabled
    resp = await server.get("/v1/settings/general", headers=KEY)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["service_cache_enabled"] is True
    assert data["service_session_cache_enabled"] is True
    assert data["disabled_service_ids"] == []
    assert data["total_cached_count"] == 2
    by_id = {item["service_id"]: item for item in data["services"]}
    assert by_id["household-ledger"]["kind"] == "managed"
    assert by_id["household-ledger"]["cache_enabled"] is True
    assert by_id["household-ledger"]["cached_count"] == 1
    assert by_id["marui"]["kind"] == "connected"
    assert by_id["marui"]["cache_enabled"] is True
    assert by_id["marui"]["cached_count"] == 1

    # Disable only household-ledger -> purges its cache, keeps marui cache
    put = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={"service_cache_enabled": True, "disabled_service_ids": ["household-ledger"]},
    )
    assert put.status_code == 200, put.text
    updated = put.json()
    assert updated["service_cache_enabled"] is True
    assert updated["disabled_service_ids"] == ["household-ledger"]
    assert updated["total_cached_count"] == 1
    by_id = {item["service_id"]: item for item in updated["services"]}
    assert by_id["household-ledger"]["cache_enabled"] is False
    assert by_id["household-ledger"]["cached_count"] == 0
    assert by_id["marui"]["cache_enabled"] is True
    assert by_id["marui"]["cached_count"] == 1

    # Clear remaining cache via DELETE endpoint
    cleared = await server.delete("/v1/settings/general/cache", headers=KEY)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["cleared"] == 1
    assert cleared.json()["total_cached_count"] == 0

    # Turn off global toggle
    off = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={"service_cache_enabled": False, "disabled_service_ids": ["household-ledger"]},
    )
    assert off.status_code == 200
    assert off.json()["service_cache_enabled"] is False
    assert off.json()["default_backend"] is None
    assert off.json()["default_model"] is None
    assert off.json()["default_reasoning_effort"] is None

    # Save default model and reasoning effort
    with_defaults = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={
            "service_cache_enabled": True,
            "disabled_service_ids": [],
            "default_backend": "codex",
            "default_model": "gpt-5.4",
            "default_reasoning_effort": "high",
        },
    )
    assert with_defaults.status_code == 200, with_defaults.text
    saved = with_defaults.json()
    assert saved["default_backend"] == "codex"
    assert saved["default_model"] == "gpt-5.4"
    assert saved["default_reasoning_effort"] == "high"

    # Subsequent cache-only update preserves default model/reasoning
    preserved = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={"service_cache_enabled": False, "disabled_service_ids": []},
    )
    assert preserved.status_code == 200
    assert preserved.json()["default_backend"] == "codex"
    assert preserved.json()["default_model"] == "gpt-5.4"
    assert preserved.json()["default_reasoning_effort"] == "high"

    # Clearing default model also clears backend and reasoning effort
    reset = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={
            "service_cache_enabled": True,
            "disabled_service_ids": [],
            "default_backend": None,
            "default_model": None,
            "default_reasoning_effort": None,
        },
    )
    assert reset.status_code == 200
    assert reset.json()["default_backend"] is None
    assert reset.json()["default_model"] is None
    assert reset.json()["default_reasoning_effort"] is None

    # Disabling service_session_cache_enabled persists cleanly
    svc_off = await server.put(
        "/v1/settings/general",
        headers=KEY,
        json={
            "service_cache_enabled": True,
            "service_session_cache_enabled": False,
            "disabled_service_ids": [],
        },
    )
    assert svc_off.status_code == 200
    assert svc_off.json()["service_cache_enabled"] is True
    assert svc_off.json()["service_session_cache_enabled"] is False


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
    assert ">대화 지식 임시 캐시<" in html
    assert ">일반 세션 내 임시 캐시<" in html
    assert ">서비스 세션 내 임시 캐시<" in html
    assert 'id="default-session-model"' in html
    assert 'id="default-session-reasoning"' in html
    assert 'id="service-cache-enabled" class="toggle-switch"' in html
    assert 'id="service-session-cache-enabled" class="toggle-switch"' in html
    assert 'id="service-cache-list"' in html
    assert 'id="clear-service-cache"' in html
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
@pytest.mark.parametrize("choice", ["none", "empty", "selected", "invalid", "expired", "foreign", "failed"])
async def test_chat_cache_requires_model_selection_and_rechecks(server, monkeypatch, choice):
    from app import auxiliary as helpers
    from app.backend import BackendError
    import json

    gateway = server.gateway
    db = gateway.db
    now = time.time()
    async with db.tx():
        await db.run("""INSERT INTO managed_services
            (registration_id,owner_id,service_id,enabled,backend,model,created_at,updated_at)
            VALUES ('reg_notes','first','notes',1,'codex','test',?,?)""", (now, now))
        item = await record_service_cache(db, "first", service_id="notes", display_name="메모",
                                          source_type="managed", query="예식장 위치", reply="합성 주소")
    called = []
    async def select(service, turn, text, **kwargs):
        called.append(1)
        offered, = json.loads(text)["cache"]
        assert "reply" not in offered and "합성 주소" not in text
        assert offered["cache_id"] == item["cache_id"]
        if choice == "expired":
            async with db.tx():
                await invalidate_service_cache(db, "first", "notes")
        if choice == "failed":
            raise BackendError()
        if choice == "invalid":
            return '{"cache_ids":[{}]}'
        ids = [] if choice == "none" else ["foreign"] if choice == "foreign" else [item["cache_id"]]
        return json.dumps({"cache_ids": ids})
    monkeypatch.setattr(helpers, "auxiliary", select)
    turn = dict(owner_id="first", input=json.dumps("식장이 어디였지?"))
    if choice == "empty":
        turn["cache_selection"] = []
    assert bool(await gateway.service_cache_for_turn(turn)) == (choice == "selected")
    assert len(called) == int(choice != "empty")
    turn["input"] = json.dumps("지금 다시 확인해줘")
    assert not await gateway.service_cache_for_turn(turn)
    assert len(called) == int(choice != "empty")


@pytest.mark.asyncio
@pytest.mark.parametrize("partial", [False, True])
async def test_existing_v56_auxiliary_settings_upgrade(tmp_path, monkeypatch, partial):
    monkeypatch.setattr(backend_module, "WORKSPACE", tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    db = Store(tmp_path / "db")
    await db.open()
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
                assert not settings["service_session_cache_enabled"]
                assert settings["disabled_service_ids"] == ["ledger"]
                assert settings["auxiliary_backend"] == ("codex" if partial or restart else None)
                assert settings["auxiliary_model"] == ("test" if partial or restart else None)
                assert settings["auxiliary_reasoning_effort"] == ("low" if restart else None)
                if not restart:
                    saved = await client.put("/v1/settings/general", json={
                        "service_cache_enabled": True, "disabled_service_ids": ["ledger"],
                        "auxiliary_backend": "codex", "auxiliary_model": "test", "auxiliary_reasoning_effort": "low",
                    })
                    assert saved.status_code == 200, saved.text
