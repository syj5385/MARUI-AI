"""Compare manifests without touching a real runner, private skills or remote connectors."""
import json
import sqlite3

import pytest

from app import keys, skill_files, tool_library as lib
from app.store import Store, digest
from test_gateway import KEY, OTHER, server, session


def sample(sid="echo", source="raise RuntimeError('must not be imported')"):
    entry = {"path": "scripts/a.py", "input_schema": {"type": "object"},
             "includes": ["scripts/util.py"], "operations": ["context"]}
    return {"id": sid, "name": "Example", "content": "private text", "files": [
        {"path": "scripts.json", "content": json.dumps({"echo":entry})},
        {"path": "scripts/a.py", "content": source},
        {"path": "scripts/util.py", "content": "value = 'not-in-index'"}]}


async def add_owner(db, owner):
    await db.run("""INSERT INTO clients(owner_id,token_hash,role,created_at)
                 VALUES (?,?,'user',0)""", (owner,digest(owner)))


def scripts(report):
    return [t for t in report["tools"] if t["kind"] == "script"]


@pytest.mark.asyncio
async def test_catalog_preserves_defaults_empty_profile_and_key_isolation(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            for key in ("default","empty","a","b"):
                await add_owner(db,key)
            await skill_files.save(db,"empty",1,[])
            for key in ("a","b"):
                await skill_files.save(db,key,7,[sample()])
            await db.run("UPDATE skill_catalogs SET ledger_profile='{}' WHERE owner_id='a'")
        before = await db.all("SELECT * FROM skill_catalogs ORDER BY owner_id")
        await lib.index_existing(db)
        await lib.index_existing(db)
        assert (await lib.inventory(db,"default"))["default_skills"]
        assert scripts(await lib.inventory(db,"default"))[0]["name"]=="terminal_run_code"
        assert not scripts(await lib.inventory(db,"empty"))
        a,b = [scripts(await lib.inventory(db,k))[0] for k in ("a","b")]
        assert a["id"] != b["id"]
        assert before == await db.all("SELECT * FROM skill_catalogs ORDER BY owner_id")
        assert await db.one("SELECT COUNT(*) n FROM tool_library_versions WHERE owner_id='a' AND tool_id=?",
                            (a["id"],)) == {"n":1}
        async with db.tx():
            assert await keys.revoke(db,"a")
        for table in ("tool_library_versions","tool_library_index","tool_library_preferences"):
            assert not await db.one(f"SELECT * FROM {table} WHERE owner_id='a'")
        assert scripts(await lib.inventory(db,"b"))==[b]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_catalog_changes_and_stale_snapshot(tmp_path, monkeypatch):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await add_owner(db,"a")
            await skill_files.save(db,"a",1,[sample()])
        first = scripts(await lib.inventory(db,"a"))[0]
        edited=sample()
        edited["files"][-1]["content"]="value = 7"
        async with db.tx():
            await skill_files.save(db,"a",2,[edited])
        second = scripts(await lib.inventory(db,"a"))[0]
        assert first["id"] == second["id"] and first["version"] != second["version"]
        real = lib.source
        calls=0
        async def race(db,owner):
            nonlocal calls
            calls += 1
            if calls==2:
                await skill_files.save(db,owner,4,[])
            return await real(db,owner)
        monkeypatch.setattr(lib,"source",race)
        async with db.tx():
            await skill_files.save(db,"a",3,[sample()])
        result=await lib.inventory(db,"a")
        assert result["revision"]==4 and not scripts(result)
        assert (await db.one("PRAGMA user_version"))["user_version"]==48
        assert not await db.all("PRAGMA foreign_key_check")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_aliases_and_private_material(server):
    db=server.gateway.db
    async with db.tx():
        blank=dict(id="blank",name="B",content="hello",files=[])
        await skill_files.save(db,"first",3,[sample(), blank])
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,created_at,updated_at)
                     VALUES ('r','first','sample','test',0,0)""")
        await db.run("""INSERT INTO managed_service_profiles(registration_id,skill_ids,mcp_bindings)
                     VALUES ('r','["echo","blank"]','[{"id":"example","connection_ref":"private-ref"}]')""")
    async def check():
        res=await server.get("/v1/tool-library",headers=KEY)
        assert res.status_code==200 and res.headers["cache-control"]=="no-store"
        for private in ("private-ref","not-in-index","must not be imported","private text"):
            assert private not in res.text
        return res.json()
    a=scripts(await check())[0]
    assert a["bindings"][0]["alias"]=="skill_1_echo"
    async with db.tx():
        await db.run("""UPDATE managed_service_profiles SET skill_ids='["blank","echo"]' WHERE registration_id='r'""")
    b=scripts(await check())[0]
    assert b["bindings"][0]["alias"]=="skill_2_echo" and a["id"]==b["id"]
    async with db.tx():
        await db.run("""UPDATE managed_service_profiles SET skill_ids='["gone","echo"]' WHERE registration_id='r'""")
    assert "missing_skill" in {i["code"] for i in (await check())["issues"]}
    assert a["id"] not in (await server.get("/v1/tool-library",headers=OTHER)).text
    assert (await server.get("/v1/tool-library")).status_code==401


@pytest.mark.asyncio
async def test_library_preferences_and_codex_roundtrip(server):
    path=await session(server)
    async def probe(action):
        reply=await server.post(path+"/chat",headers=KEY,json={"message":"library-probe "+action})
        assert reply.status_code==200,reply.text
        return json.loads(reply.json()["message"]["content"])
    async def save(body):
        return await server.put("/v1/tool-library/load",headers=KEY,json=body)
    initial=(await server.get("/v1/tool-library",headers=KEY)).json()["memory_search"]
    assert lib.SEARCH in (await probe("initial"))["names"]
    prefs=initial|{"key":"on_demand","instant":"disabled"}
    changed=await save(prefs)
    assert changed.status_code==200,changed.text
    assert (await save(prefs)).status_code==409
    assert (await save(prefs|{"owner_id":"second"})).status_code==422
    assert (await server.get("/v1/tool-library",headers=OTHER)).json()["memory_search"]==initial
    assert lib.resolve(changed.json(),"instant")=="disabled"
    after=await probe("after")
    assert "library-probe initial" in after["history"]
    assert lib.COMMON_NAMES <= set(after["names"]) and lib.SEARCH not in after["names"]
    assert "entries" in await probe("call")
    assert (await save(changed.json()|{"general":"disabled"})).is_success
    names=(await probe("disabled"))["names"]
    assert not lib.COMMON_NAMES.intersection(names) and lib.SEARCH not in names


def test_no_dynamic_dispatch_by_name_or_stale_version():
    args={"tool_id":lib.SEARCH_ID,"version":lib.SEARCH_VERSION,"arguments":{"query":"demo"}}
    for alteration in ({"tool_id":"terminal_run_code"},{"version":"old"},{"owner":"other"},{"arguments":None}):
        assert lib.common_request("tool_call",args|alteration)[0] is False
    assert lib.common_request("tool_call",args)==(None,args["arguments"])


@pytest.mark.asyncio
async def test_old_v48_backup_restore_and_reindex(tmp_path):
    """Existing schema without the three additive tables, then backup and reopen."""
    db = Store(tmp_path)
    await db.open()
    async with db.tx():
        await add_owner(db, "original")
        await skill_files.save(db, "original", 4, [sample()])
        for table in ("tool_library_versions", "tool_library_index", "tool_library_preferences"):
            await db.run("DROP TABLE " + table)
    await db.close()
    backup = tmp_path / "snapshot"
    backup.mkdir()
    with sqlite3.connect(tmp_path / "gateway.sqlite3") as source, sqlite3.connect(backup / "gateway.sqlite3") as dest:
        source.backup(dest)
    for folder in (tmp_path, backup, tmp_path):
        db = Store(folder)
        await db.open()
        try:
            report = await lib.inventory(db, "original")
            assert report["revision"] == 4 and len(scripts(report)) == 1
            assert (await skill_files.load(db, "original"))["skills"] == [sample()]
            assert await db.one("PRAGMA integrity_check") == {"integrity_check":"ok"}
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_instant_uses_own_mode_and_checks_revocation_at_read(server):
    db = server.gateway.db
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    settings = {"key":"disabled","general":"inherit","instant":"on_demand"}
    await lib.change_preferences(db, "first", 0, settings)
    reply = await server.post("/v1/sessions/" + sid + "/chat", headers=KEY, json={"message":"library-probe call"})
    assert reply.status_code == 200,reply.text
    assert "entries" in json.loads(reply.json()["message"]["content"])
    await lib.change_preferences(db, "first", 1, settings | {"instant":"disabled"})
    import asyncio
    turn = {"owner_id":"first", "instant":True, "instructions_memory":None, "library_search_mode":"on_demand"}
    ok, result = await server.gateway.call_general_memory(turn, asyncio.Event(), lib.SEARCH, {"query":"x"})
    assert not ok and json.loads(result)["error"] == "tool_not_allowed"


@pytest.mark.asyncio
async def test_malformed_manifest_isolated_and_settings_cascade(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        broken = sample("broken")
        broken["files"][0]["content"] = "{"
        async with db.tx():
            await add_owner(db,"a")
            await skill_files.save(db, "a", 1, [broken, sample()])
        report = await lib.inventory(db,"a")
        assert report["issues"] == [{"code":"invalid_manifest","skill_id":"broken"}]
        assert len(scripts(report)) == 1
        await lib.change_preferences(db,"a",0,lib.DEFAULTS | {"key":"disabled"})
        async with db.tx():
            assert await keys.revoke(db, "a")
        assert not await db.all("SELECT * FROM tool_library_preferences")
    finally:
        await db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant", "service:demo"])
async def test_json_reference_loss_rejected_before_invocation(server, channel):
    from app import tool_policy
    db = server.gateway.db
    await lib.change_preferences(db, "first", 0, {"key": "on_demand", "general": "inherit", "instant": "inherit"})
    config = await tool_policy.settings(db, "first")
    dispatch = tool_policy.Dispatch(db, "first", channel, config, [lib.SEARCH_SPEC])
    calls = []
    async def invoke(name, args):
        calls.append((name, args))
        return True, "{}"
    ok, raw = await dispatch.call("tool_describe", {"tool_id": lib.SEARCH_ID}, invoke)
    assert ok and isinstance(raw, str)
    d = json.loads(raw)
    inputs = {"query": "private-input"}
    # JS omits both undefined fields when serializing a reference read from a string.
    ok, raw = await dispatch.call("tool_call", {"arguments": inputs}, invoke)
    result = json.loads(raw)
    assert not ok and result["error"] == "invalid_tool_arguments"
    detail = result["detail"]
    assert detail["missing"] == ["tool_id", "version"] and not detail["invalid"]
    assert detail["stage"] == "request_validation" and detail["executed"] is False
    assert "JSON.parse" in detail["hint"] and "private-input" not in raw
    ref = {"tool_id": d["tool_id"], "version": d["version"]}
    ok, raw = await dispatch.call("tool_call", ref | {"arguments": None, "private-input": 1}, invoke)
    detail = json.loads(raw)["detail"]
    assert not ok and detail["invalid"] == ["arguments"] and detail["unexpected_fields"]
    assert "private-input" not in raw
    ok, raw = await dispatch.call("tool_describe", {}, invoke)
    assert not ok and json.loads(raw)["detail"]["missing"] == ["tool_id"]
    ok, raw = await dispatch.call("tool_call", ref | {"arguments": inputs, "version": "old"}, invoke)
    assert not ok and json.loads(raw) == {"error": "tool_version_changed"}
    assert not calls
    assert (await dispatch.call("tool_call", ref | {"arguments": inputs}, invoke))[0]
    assert calls == [(lib.SEARCH, inputs)]
