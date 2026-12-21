import pytest

from app.main import CHAT_COOKIE
from test_gateway import KEY, OTHER, server, session


@pytest.mark.asyncio
async def test_background_reads_do_not_block_opening_and_sending(server, monkeypatch):
    monkeypatch.setattr("app.main.RATE_LIMIT", 60)
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    path = await session(server)
    login = await server.post("/v1/browser/login", headers=origin | KEY)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    poll = "/v1/sessions/automation/messages"
    # Four visible clients using one key, each refreshing every five seconds.
    for _ in range(48):
        assert (await server.get(poll, headers=browser)).is_success
    for _ in range(5):
        assert (await server.get(path, headers=browser)).is_success
        assert (await server.get(path + "/history", headers=browser)).is_success
    opened = await server.get(path, headers=browser)
    sent = await server.post(path + "/chat", headers=browser, json={"message": "hello"})
    assert (opened.status_code, sent.status_code) == (200, 200)
    for _ in range(12):
        assert (await server.get(poll, headers=browser)).is_success
    limited = await server.get(poll, headers=browser)
    assert limited.status_code == 429 and limited.json()["error"]["code"] == "rate_limit"
    assert 1 <= int(limited.headers["Retry-After"]) <= 60
    assert (await server.get(path + "/history", headers=browser)).is_success
    assert (await server.get(path + "/turns/" + sent.json()["turn_id"], headers=browser)).is_success


@pytest.mark.asyncio
async def test_browser_history_limit_does_not_exhaust_writes_or_other_keys(server, monkeypatch):
    monkeypatch.setattr("app.main.RATE_LIMIT", 4)
    path = await session(server)
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    login = await server.post("/v1/browser/login", headers=origin | KEY)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    for _ in range(4):
        assert (await server.get(path + "/history", headers=browser)).is_success
    limited = await server.get(path, headers=browser)
    assert limited.status_code == 429
    assert 55 <= int(limited.headers["Retry-After"]) <= 60
    assert (await server.post(path + "/chat", headers=browser, json={"message": "ok"})).is_success
    assert (await server.get(path, headers=KEY)).is_success
    assert (await server.get(path, headers=KEY)).status_code == 429
    assert (await server.get("/v1/sessions", headers=OTHER)).is_success
