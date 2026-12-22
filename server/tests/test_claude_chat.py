import asyncio
from unittest.mock import AsyncMock

import pytest

from app.backend import BackendError
from app.backend_manager import Claude
from app.main import CHAT_COOKIE
from test_gateway import KEY, OTHER, server


@pytest.mark.asyncio
async def test_claude_chat(server):
    gateway = server.gateway
    mock = AsyncMock()
    mock.status.return_value = {"ready": True}
    calls = []

    async def reply(**kwargs):
        calls.append(kwargs)
        if kwargs["on_delta"]:
            await kwargs["on_delta"]("Claude 응답")
        return {"text": "Claude 응답"}

    mock.prompt.side_effect = reply
    gateway.backends.register("claude", "default", mock)
    assert (await server.get("/v1/claude/models", headers=OTHER)).status_code == 403
    path = "/v1/admin/keys"
    spec = {"purpose": "Claude", "access": ["claude"]}
    created = await server.post(path, headers=KEY, json=spec)
    assert created.status_code == 201, created.text
    key = created.json()
    assert key["backends"] == ["claude"]
    token = {"Authorization": "Bearer " + key["token"]}
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    login = await server.post("/v1/browser/login", headers=origin | token)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    assert (await server.get("/v1/capabilities", headers=browser)).json()["agent_backends"] == ["claude"]
    assert (await server.get("/v1/backend-usage", headers=browser)).json()["data"] == []
    assert (await server.get("/v1/claude/models", headers=browser)).json()["ready"]
    mock.status.assert_awaited_once_with(key["owner_id"])
    assert (await server.post("/v1/sessions", headers=token, json={})).status_code == 403
    invalid = await server.post("/v1/sessions", headers=token, json={"backend":"claude","model":"--help"})
    assert invalid.status_code == 404
    instant = await server.post("/v1/sessions/instant", headers=browser)
    assert instant.json()["backend"] == "claude", instant.text
    session = await server.post("/v1/sessions", headers=browser, json={
        "backend":"claude","model":"opus","instructions":"session rule"})
    assert session.status_code == 201, session.text
    chat = "/v1/sessions/" + session.json()["session_id"] + "/chat"
    assert (await server.post(chat, headers=browser, json={"message":"test", "plan_mode":True})).status_code == 422
    for message in ("first request", "follow up"):
        res = await server.post(chat, headers=browser, json={"message":message, "auto_title":True})
        assert res.status_code == 200 and res.json()["message"]["content"] == "Claude 응답", res.text
    assert calls[0]["model"] == "opus" and "session rule" in calls[0]["instructions"]
    assert "first request" in calls[1]["text"] and "Claude 응답" in calls[1]["text"]
    other = "/v1/sessions/" + instant.json()["session_id"] + "/chat"
    result = await server.post(other, headers=token, json={"message":"instant", "stream":True})
    assert "message.delta" in result.text and "turn.completed" in result.text, result.text
    assert calls[-1]["kind"] == "instant" and "session rule" not in calls[-1]["instructions"]
    assert "first request" not in calls[-1]["text"]
    for access in (["codex","antigravity","claude"], ["codex"]):
        edit = await server.patch(path+"/"+key["owner_id"],headers=KEY,json={**spec,"access":access})
        assert edit.json()["backends"] == access, edit.text
    assert (await server.post(chat,headers=browser,json={"message":"forbidden"})).status_code == 403


@pytest.mark.asyncio
async def test_claude_missing_key_and_cancel(server):
    gateway = server.gateway
    mock = AsyncMock()
    mock.prompt.side_effect = BackendError("claude_login_required")
    gateway.backends.register("claude", "default", mock)
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id='first'")
    result = await server.post("/v1/sessions",headers=KEY,json={"backend":"claude"})
    path = "/v1/sessions/"+result.json()["session_id"]
    reply = await server.post(path+"/chat", headers=KEY, json={"message":"hello"})
    assert "claude_login_required" in reply.text
    started, cancelled = asyncio.Event(), asyncio.Event()
    async def wait(**kwargs):
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            cancelled.set()
    mock.prompt.side_effect = wait
    turn = await server.post(path+"/chat",headers=KEY,json={"message":"waiting","async":True})
    await asyncio.wait_for(started.wait(),3)
    await server.post(path+"/turns/"+turn.json()["turn_id"]+"/cancel",headers=KEY)
    await asyncio.wait_for(cancelled.wait(),3)
