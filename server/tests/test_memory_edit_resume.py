"""Existing public chat IDs survive a tool-list migration."""
import json
import pytest
from test_gateway import KEY, server, session


@pytest.mark.asyncio
async def test_existing_thread_refreshes_memory_tools_once(server):
    path = await session(server)
    sid = path.split("/")[-1]
    db = server.gateway.db

    async def probe(action):
        reply = await server.post(path+"/chat",headers=KEY,json={"message":"library-probe "+action})
        assert reply.is_success,reply.text
        return json.loads(reply.json()["message"]["content"])

    async def current():
        return await db.one("SELECT codex_thread_id,service_tool_signature FROM sessions WHERE session_id=?",(sid,))

    await probe("before-memory-upgrade")
    old = await current()
    assert ":memory-" in old["service_tool_signature"]
    async with db.tx():
        await db.run("UPDATE sessions SET service_tool_signature=? WHERE session_id=?",
                     ("previous-memory-tool-list",sid))
    after = await probe("after-memory-upgrade")
    assert "general_memory_edit" in after["names"]
    assert "library-probe before-memory-upgrade" in after["history"]
    new = await current()
    assert new["codex_thread_id"] != old["codex_thread_id"]
    await probe("stable")
    assert await current() == new
