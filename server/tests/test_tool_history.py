"""Restore through the same API and transaction used by chat settings."""
import asyncio
import json

import pytest

from app import keys, tool_history
from test_gateway import KEY, OTHER, server

HISTORY = "/v1/tool-library/history"
RESTORE = "/v1/tool-library/restore"


def skill(number, *, shared=False, operation="context"):
    entry = {"path": "scripts/demo.py", "includes": ["scripts/common.py"],
             "operations": [operation], "input_schema": {"type": "object"}}
    entries = {"demo": entry}
    if shared:
        entries["other"] = dict(entry, path="scripts/other.py")
    return {"name": "Example", "content": "Keep instruction " + str(number), "files": [
        {"path": "scripts.json", "content": json.dumps(entries)},
        {"path": "scripts/demo.py", "content": "raise Exception('never run')\n"},
        {"path": "scripts/common.py", "content": f"value = {number}"},
        {"path": "scripts/other.py", "content": "other = True"},
        {"path": "notes.txt", "content": f"unrelated {number}"},
    ]}


async def save(server, revision, item):
    result = await server.put("/v1/skills", headers=KEY, json={"revision": revision, "skills": [item]})
    assert result.status_code == 200, result.text
    return result.json()["skills"][0]


async def history(server, tid, **params):
    response = await server.get(HISTORY, headers=KEY, params={"tool_id": tid, **params})
    assert response.status_code == 200, response.text
    assert "never run" not in response.text and "value =" not in response.text
    assert "no-store" in response.headers["cache-control"]
    return response.json()


async def setup(server, **options):
    one = await save(server, 0, skill(1, shared=options.get("shared", False)))
    two = await save(server, 1, skill(2, **options))
    tid = tool_history.script_id("first", one["id"], "demo")
    report = await history(server, tid)
    assert len(report["items"]) == 2
    return two, report, {"tool_id": tid, "version": report["items"][1]["version"], "state": report["state"]}


@pytest.mark.asyncio
async def test_scoped_history_restore_and_undo(server):
    two, report, body = await setup(server)
    assert report["items"][1]["changed_files"] == ["scripts/common.py"]
    assert (await server.get(HISTORY, params={"tool_id": body["tool_id"]}, headers=OTHER)).status_code == 404
    assert (await server.post(RESTORE, json=body, headers=OTHER)).status_code == 404
    assert (await server.post(RESTORE, json=body)).status_code == 401
    assert (await server.post(RESTORE, json=body | {"owner": "first"}, headers=KEY)).status_code == 422
    assert (await server.post(RESTORE, json=body | {"version": "a"*64}, headers=KEY)).status_code == 404
    responses = await asyncio.gather(*(server.post(RESTORE, json=body, headers=KEY) for _ in range(2)))
    assert sorted(r.status_code for r in responses) == [200,409]
    restored = (await server.get("/v1/skills", headers=KEY)).json()
    assert restored["revision"] == 3
    two["files"][2]["content"] = "value = 1"
    assert restored["skills"] == [two]
    result = await history(server, body["tool_id"])
    assert result["current"] == body["version"]
    assert [i["reason"] for i in result["items"]] == ["restore", "edit", "edit"]
    undo = body | {"state": result["state"], "version": report["current"]}
    assert (await server.post(RESTORE, json=undo, headers=KEY)).status_code == 200
    db = server.gateway.db
    assert (await db.one("SELECT COUNT(*) n FROM tool_snapshots WHERE tool_id=?", (body["tool_id"],)))["n"] == 2
    assert not await db.one("SELECT sha FROM tool_source_files WHERE content LIKE 'unrelated%'")
    async with db.tx():
        assert await keys.revoke(db, "first")
    for table in ("tool_snapshots", "tool_source_files", "tool_activations"):
        assert not await db.one("SELECT * FROM " + table + " WHERE owner_id='first'")


@pytest.mark.asyncio
@pytest.mark.parametrize(("options","reason"), [({"shared": True}, "shared_source"),
                                              ({"operation":"state.put"}, "contract_changed")])
async def test_block_shared_files_and_permission_changes(server, options, reason):
    two, report, body = await setup(server, **options)
    assert report["items"][1]["blocked"] == reason
    result = await server.post(RESTORE, headers=KEY, json=body)
    assert result.status_code == 409 and result.json()["error"]["code"] == "tool_restore_" + reason
    assert (await server.get("/v1/skills", headers=KEY)).json()["skills"] == [two]


@pytest.mark.asyncio
async def test_connection_changes_and_corrupted_source_fail_closed(server):
    two, _, body = await setup(server)
    db = server.gateway.db
    async with db.tx():
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,created_at,updated_at)
                        VALUES('test','first','service','fake',0,0)""")
        await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES('test',?)",
                     (json.dumps([two["id"]]),))
    assert (await server.post(RESTORE, json=body, headers=KEY)).status_code == 409
    state = await history(server, body["tool_id"])
    assert state["services"] == ["service"]
    async with db.tx():
        await db.run("UPDATE tool_source_files SET content='bad' WHERE content='value = 1'")
    result = await server.post(RESTORE, json=body | {"state": state["state"]}, headers=KEY)
    assert result.json()["error"]["code"] == "tool_restore_snapshot_invalid"
    assert (await server.get("/v1/skills", headers=KEY)).json()["revision"] == 2


@pytest.mark.asyncio
async def test_history_pages_and_noop_edits(server):
    first = await save(server, 0, skill(0))
    tid = tool_history.script_id("first", first["id"], "demo")
    for revision in range(1, 22):
        await save(server, revision, skill(revision))
    await save(server, 22, skill(21) | {"content": "changed instructions only"})
    page = await history(server, tid)
    assert len(page["items"]) == 20
    assert [row["revision"] for row in page["items"] if row["recent"]] == [21, 20, 19, 18, 17]
    older = await history(server, tid, before=page["before"])
    assert [i["revision"] for i in older["items"]] == [2, 1] and older["before"] is None
    assert (await server.get(HISTORY, headers=KEY, params={"tool_id": "gateway.general_memory_search"})).status_code == 422
    await server.put("/v1/skills", headers=KEY, json={"revision": 23, "skills": []})
    assert (await server.get(HISTORY, headers=KEY, params={"tool_id": tid})).status_code == 404


@pytest.mark.asyncio
async def test_restore_rolls_back_if_activation_cannot_be_saved(server, monkeypatch):
    two, report, body = await setup(server)
    original = tool_history.record

    async def interrupt(db, owner, revision, skills, reason):
        await original(db, owner, revision, skills, reason)
        if reason == "restore":
            raise RuntimeError("interrupted restore")

    monkeypatch.setattr(tool_history, "record", interrupt)
    with pytest.raises(RuntimeError, match="interrupted restore"):
        await server.post(RESTORE, headers=KEY, json=body)
    result = (await server.get("/v1/skills", headers=KEY)).json()
    assert result["skills"] == [two] and result["revision"] == 2
    assert await history(server, body["tool_id"]) == report
