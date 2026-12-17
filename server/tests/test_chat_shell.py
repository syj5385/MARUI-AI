import asyncio
import json

import pytest

from app import key_runner
from app.store import Store, digest
from test_gateway import KEY, server, session


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant"])
async def test_chat_shell_without_approval(server, monkeypatch, channel):
    gateway = server.gateway
    db = gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        await db.run("INSERT INTO workspace_permissions VALUES (?,?)",
                     ("first", "\x60\x60\x60marui-approval\ndeny execute\ndeny edit\n\x60\x60\x60"))
    endpoint = "/v1/settings/general/runner/" + channel
    assert (await server.put(endpoint, headers=KEY, json={"connected": True})).is_success
    if channel == "instant":
        path = "/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    else:
        path = await session(server)
    calls = []

    async def execute(db, owner, actual, arguments, signal):
        calls.append((owner, actual, arguments["script"]))
        return {"exit_code": 0, "stdout": "ok"}

    async def unexpected(*args, **kwargs):
        pytest.fail("general shells must not invoke the approvals subsystem")

    with monkeypatch.context() as patch:
        patch.setattr(gateway.approvals, "request", unexpected)
        patch.setattr(key_runner, "execute", execute)
        response = await server.post(path + "/chat", headers=KEY, json={"message": "plan-shell-probe", "plan_mode": True})
        assert response.is_success, response.text
        assert calls == [("first", channel, "pwd"), ("first", channel, "touch demo && cat demo && rm demo")]
        plan = response.json()["plan"]
        assert plan["phase"] == "approval"
        url = path + "/turns/" + response.json()["turn_id"]
        assert (await server.post(url + "/plan", headers=KEY,
                                  json={"action": "approve", "revision": plan["revision"]})).is_success
        async with asyncio.timeout(8):
            while (await server.get(url, headers=KEY)).json()["plan"]["phase"] != "done":
                await asyncio.sleep(.05)
        assert calls[2:] == [("first", channel, "pwd")]
        assert "approval.requested" not in (await server.get(url + "/events", headers=KEY)).text
        turn = {"owner_id": "first", "instant": channel == "instant", "instructions_edit": object(), "read_only_plan": True}
        signal = asyncio.Event()
        assert (await gateway.chat_terminal(turn, signal, {"command": "pwd"}))[0]
        assert calls[-1] == ("first", channel, "pwd")
        for bad in (None, {"script": 1}, {"script": "pwd", "extra": 1}, {}, {"output_files": "a"}):
            assert not (await gateway.chat_shell(turn, signal, bad))[0]
        assert not (await gateway.chat_terminal(turn, signal, {"command": "pwd", "extra": 1}))[0]
        assert len(calls) == 4
    assert (await server.put(endpoint, headers=KEY, json={"connected": False})).is_success
    ok, result = await gateway.chat_terminal(turn, signal, {"command": "pwd"})
    assert not ok and json.loads(result)["error"] == "runner_disconnected"


@pytest.mark.asyncio
@pytest.mark.parametrize("column", ["general_shell_approval_mode", "codex_tool_approval_mode"])
async def test_remove_chat_shell_settings(tmp_path, column):
    db = Store(tmp_path / "db")
    await db.open()
    try:
        async with db.tx():
            await db.run(f"ALTER TABLE clients ADD COLUMN {column} TEXT")
            await db.run(f"""INSERT INTO clients(owner_id,token_hash,role,created_at,{column},general_tool_approval_mode,shell_access)
                             VALUES ('a',?,'user',0,'ask','conditional',1)""", (digest("a"),))
            await db.run("PRAGMA user_version=48")
    finally:
        await db.close()
    for _ in range(2):
        await db.open()
        try:
            row = await db.one("SELECT * FROM clients WHERE owner_id='a'")
            assert "general_shell_approval_mode" not in row and "codex_tool_approval_mode" not in row
            assert row["general_tool_approval_mode"] == "conditional" and row["shell_access"] == 1
        finally:
            await db.close()
