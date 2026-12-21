"""The session is the approval and discovery boundary. No live device operations."""
import asyncio
import json
import pytest

from app import (skill_files, session_skills, tool_development as dev, tool_testing,
                 tool_history, tool_runtime, tool_optimization, scheduled_tools)
from app.store import Store, encoded
from app.keys import issue
from test_gateway import server, session, KEY
from test_skill_edits import packages, apply
from test_tool_development import ARGS, context

pytestmark=pytest.mark.asyncio


async def later(flow, sid=None, name="next"):
    sid=sid or flow.turn["session_id"]
    async with flow.db.tx():
        await flow.db.run("UPDATE turns SET status='completed' WHERE turn_id=?",(flow.turn["turn_id"],))
        await flow.db.run("""INSERT INTO turns(turn_id,session_id,status,created_at,request_id)
            VALUES(?,?,'running',1,?)""",(name,sid,name))
    return dev.Development(flow.gateway,dict(flow.turn,session_id=sid,turn_id=name),asyncio.Event())


@pytest.mark.parametrize("channel",["general","instant"])
async def test_grant_across_turns_only_in_source_session(server,monkeypatch,channel):
    flow=await context(server,channel)
    sid=flow.turn["session_id"]
    db=flow.db
    imported,manual=await packages(server,flow,2)
    calls=[]
    async def approve(turn,signal,card,scope):
        assert "세션" in card["details"]
        calls.append(turn["session_id"])
        return len(calls)==1
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    await flow.handle(apply(manual))
    first=await flow.handle(apply(imported))
    fresh=await later(flow)
    saved=await fresh.handle(apply(first,"second","다른 목적"))
    assert calls==[sid]
    other=await later(fresh,(await session(server)).split("/")[-1],"other")
    for content in ("declined","again"):
        ok,raw=await other.call(apply(saved,content))
        assert not ok and json.loads(raw)["error"]=="skill_edit_denied"
    assert len(calls)==2
    async with db.tx():
        if channel=="instant":
            await session_skills.clear(db,"first",sid)
        else:
            await db.run("UPDATE sessions SET status='closed' WHERE session_id=?",(sid,))
    assert not await db.one("SELECT * FROM skill_session_grants")


@pytest.mark.parametrize("channel",["general","instant"])
async def test_package_expansion_and_promotion(server,monkeypatch,channel):
    flow=await context(server,channel)
    db=flow.db
    sid=flow.turn["session_id"]
    calls=[]
    async def verify(rt,owner,item):
        assert await db.one("SELECT 1 FROM turn_notices WHERE code LIKE 'library_edit:%개발%'")
        calls.append(item.name)
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    initial=await flow.handle({k:v for k,v in ARGS.items() if k!="reusable"}|{"instructions":"숫자 처리 안내"})
    assert initial["scope"]=="session"
    assert not await db.one("SELECT * FROM temporary_scripts")
    entry=next(s for s in (await flow.handle({"action":"skill_list"}))["skills"] if s["scope"]=="session")
    raw=await session_skills.load(db,sid,channel)
    assert raw[0]["content"]=="숫자 처리 안내"
    manifest=json.loads(raw[0]["files"][0]["content"])
    manifest["plus"]=dict(manifest[ARGS["name"]],path="scripts/plus.py")
    edit=apply(entry)
    edit["arguments"]["changes"] += [dict(path="scripts.json",content=json.dumps(manifest)),
                                     dict(path="scripts/plus.py",content=ARGS["source"])]
    changed=await flow.handle(edit)
    assert changed["scope"]=="session" and len(changed["affected_versions"])==1
    assert await db.one("SELECT 1 FROM turn_notices WHERE code LIKE 'library_edit:%확장%'")
    fresh=await later(flow)
    tools=[t for t in (await fresh.handle({"action":"search"}))["tools"] if t.get("scope")=="session"]
    assert len(tools)==2
    for t in tools:
        assert await tool_runtime.temporary_target(db,"first",sid,t["tool_id"],t["version"])
        assert not await tool_runtime.temporary_target(db,"second",sid,t["tool_id"],t["version"])
    assert not await scheduled_tools.choices(db,"first",sid)
    ok,raw=await fresh.call(dict(action="promote",tool_id=initial["tool_id"],version=initial["version"]))
    assert ok,raw
    assert await db.one("SELECT 1 FROM turn_notices WHERE turn_id='next' AND code LIKE 'library_edit:%등록%'")
    assert not await db.one("SELECT * FROM session_entries")
    assert {s.tool_id for s in tool_history.scripts("first",(await skill_files.load(db,"first"))["skills"])
            if s.skill["id"]==entry["skill_id"]}=={t["tool_id"] for t in tools}
    assert {t["tool_id"] for t in tools}=={t["tool_id"] for t in await scheduled_tools.choices(db,"first",sid)}
    assert sorted(calls)==sorted(["add_two","plus"]*2)


async def test_import_not_optimized(server):
    from test_tool_optimization import linked,record,run
    tid,_=await linked(server)
    db=server.gateway.db
    await db.run("UPDATE skill_versions SET origin='import'")
    await record(db,tid)
    assert not (await run(server))["changes"]


async def test_upgrade_v53_reopen(tmp_path):
    db=Store(tmp_path/"upgrade")
    await db.open()
    try:
        async with db.tx():
            owner,_=await issue(db,"test")
            await db.run("""INSERT INTO sessions(session_id,owner_id,status,created_at,updated_at,model,last_used_at,ttl_seconds)
                         VALUES('chat',?,'active',0,0,'test',0,3600)""",(owner,))
            first=dev.make(owner,ARGS)
            transient=dev.make(owner,dict(ARGS,name="once"))
            for item in (first,transient):
                await db.run("INSERT INTO temporary_scripts VALUES('chat',?,?,?)",
                             (item.tool_id,item.version,encoded(item.skill)))
            await db.run("INSERT INTO session_tools VALUES('chat','general',?,?)",(first.name,encoded(first.skill)))
            await db.run("PRAGMA user_version=53")
    finally:
        await db.close()
    for _ in range(2):
        db=Store(tmp_path/"upgrade")
        await db.open()
        try:
            assert (await db.one("PRAGMA user_version"))["user_version"]==54
            assert (await session_skills.load(db,"chat","general"))==[first.skill]
            assert len(await db.all("SELECT * FROM temporary_scripts"))==1
            assert len(await db.all("SELECT * FROM session_skill_versions"))==1
            for item in (first,transient):
                assert await tool_runtime.temporary_target(db,owner,"chat",item.tool_id,item.version)
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()
