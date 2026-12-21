import asyncio
import json
from types import SimpleNamespace

import pytest

from app import skill_files, tool_development as dev, tool_policy, tool_testing, vault, key_runner
from app.sheets_mcp_client import SheetsMcpError
from app.skill_bridge import SkillBridge
from test_gateway import server
from test_tool_development import context, ARGS
from test_vault import candidate, modify


def ref(handle):
    return {k:handle[k] for k in ("tool_id","version")}


async def checked(flow, action, handle, error=None, **kw):
    ok, raw = await flow.call(dict(ref(handle),action=action,**kw))
    data = json.loads(raw)
    assert ok == (error is None),raw
    if error:
        assert data["error"]==error,raw
    return data


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_session_repair_and_management(server,monkeypatch,channel):
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    checks=[]
    async def verify(runtime,owner,item):
        checks.append(item.entry["tests"])
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    first=await flow.handle(dict(ARGS,scope="session"))
    # Legacy sessions have no history or settings.
    await db.run("DELETE FROM session_tool_history")
    await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
    await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('next',?,'running',1,'next')",(sid,))
    fresh=dev.Development(server.gateway,flow.turn|dict(turn_id="next"),asyncio.Event())
    tools=(await fresh.handle({"action":"search"}))["tools"]
    actions=next(i["actions"] for i in tools if i["tool_id"]==first["tool_id"])
    assert {"repair","source","diagnose","run","restore","history","usage","promote"}<=set(actions)
    code=ARGS["source"]+"\n# v2"
    extra=[{"input":{"n":4},"expected":{"sum":6}}]
    updated=await checked(fresh,"repair",first,source=code,tests=extra)
    assert updated["scope"]=="session" and updated["verified"] and not updated["executed"]
    assert updated["version"]!=first["version"] and updated["tool_id"]==first["tool_id"]
    assert checks==[ARGS["tests"],ARGS["tests"],extra]
    await checked(flow,"run",first,"tool_not_allowed",arguments={"n":2})
    await checked(fresh,"source",first,"tool_version_changed")
    await checked(fresh,"run",first,"tool_version_changed",arguments={"n":2})
    assert (await checked(fresh,"source",updated))["source"]==code
    assert (await checked(fresh,"diagnose",updated))["status"]=="passed"
    assert (await checked(fresh,"diagnosis",updated))["status"]=="passed"
    assert (await checked(fresh,"usage",updated))["mode"]=="on_demand"
    assert [i["version"] for i in (await checked(fresh,"history",updated))["items"]]==[updated["version"],first["version"]]
    fresh.turn["artifact_output"]=SimpleNamespace(add=lambda name,data,encoding:name.endswith(".zip") and bool(data))
    assert (await checked(fresh,"export",updated))["attachment"].endswith(".zip")
    await checked(fresh,"archive",updated)
    await checked(fresh,"run",updated,"tool_disabled",arguments={"n":2})
    await checked(fresh,"configure",updated,mode="always")
    ch=channel if channel!="service" else "service:rid"
    dispatch=tool_policy.Dispatch(db,"first",ch,await tool_policy.settings(db,"first"),[dev.SPEC],authoring=fresh)
    await dispatch.load_session_tools()
    direct=json.loads((await dispatch.call("tool_search",dict(scope="direct",query="add_two"),None))[1])["tools"]
    assert len(direct)==1
    async def run(item,permanent,arguments,channel):
        assert not permanent and item.version==updated["version"]
        return {"sum":arguments["n"]+2}
    monkeypatch.setattr(fresh,"run",run)
    ok,raw=await dispatch.call(direct[0]["direct_name"],{"n":3},None)
    assert ok and json.loads(raw)=={"sum":5}
    restored=await checked(fresh,"restore",updated,target_version=first["version"])
    assert ref(restored)==ref(first)
    assert not (await dispatch.call(direct[0]["direct_name"],{"n":3},None))[0]
    assert (await checked(fresh,"diagnosis",first))["status"]=="unchecked"
    assert not (await skill_files.load(db,"first"))["revision"]
    assert not await db.one("SELECT 1 FROM tool_jobs")
    await db.run("DELETE FROM session_tools")
    assert not await db.one("SELECT 1 FROM session_tool_history")
    assert not await db.one("SELECT 1 FROM session_tool_settings")


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_local_network_repair_vault_and_approval(server,monkeypatch,channel):
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    service=channel=="service"
    ch="service:rid" if service else "chat"
    flow.bridge=SkillBridge(db,flow.gateway.memory,{},flow.gateway.session_lock,"first","rid",flow.turn,None,None)
    flow.bridge.gateway=flow.gateway
    monkeypatch.setattr(key_runner,"available",lambda *args:True)
    async def approve(*a,**kw):
        return True
    async def verify(*a):pass
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    args=candidate()
    item=await flow.handle(dict(args,action="build",scope="session"))
    assert item["scope"]=="session"
    fields=dict(scope=ch,target="fixture",mode="auto")
    await modify(db,"first","bind",**ref(item),**fields,label="test",values={"username":"fixture","password":"dummy"})
    change=dict(tests=args["tests"],source=args["source"]+"\n# updated")
    if service:
        async def unexpected(*a,**kw):
            pytest.fail("Service session repair must not prompt for source approval")
        monkeypatch.setattr(flow.gateway.approvals,"request",unexpected)
    new=await checked(flow,"repair",item,**change)
    assert new["vault_review_required"] and new["next"]=="review_vault"
    link,=(await vault.catalog(db,"first"))["links"]
    assert link["review"] and link["mode"]=="auto" and link["scope"]==ch
    await checked(flow,"run",new,"vault_review_required",arguments={"device":"fixture"})
    assert not await db.one("SELECT 1 FROM tool_jobs")
    await modify(db,"first","bind",**ref(new),**fields,item=link["item"])
    async def wait(*a,**kw):return {"ok":True}
    monkeypatch.setattr(db.tool_runtime,"wait",wait)
    with monkeypatch.context() as patches:
        patches.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        if service:
            script=(await flow._stored_scripts(ch))[0]
            bound=flow.bridge.bind(script.skill["id"],["gateway.network"])
            assert script.skill["id"] in json.loads((await bound.active_service())["skill_ids"])
        assert await checked(flow,"run",new,arguments={"device":"fixture"})=={"ok":True}
    job,=await db.all("SELECT * FROM tool_jobs")
    assert job["version"]==new["version"] and job["channel"]==("service:rid" if service else channel)
    if service:
        await checked(flow,"repair",new,"tool_in_use",**change)
    else:
        updated=await checked(flow,"repair",new,**dict(change,source=change["source"]+"\n# v3"))
        assert updated["version"]!=job["version"]
        from app.skill_versions import bound
        prior,local=await bound(db,"first",flow.turn["session_id"],job["tool_id"],job["version"],channel)
        assert local and prior.version==job["version"]


@pytest.mark.asyncio
async def test_repair_failed_and_concurrent(server,monkeypatch):
    flow=await context(server,"general")
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    item=await flow.handle(dict(ARGS,scope="session"))
    await flow.db.run("INSERT INTO tool_development_settings VALUES('first',0,1)")
    change=dict(source=ARGS["source"]+"\n# changed",tests=ARGS["tests"])
    async def fail(*a):
        raise SheetsMcpError("tool_test_failed")
    monkeypatch.setattr(tool_testing,"verify",fail)
    await checked(flow,"repair",item,"tool_test_failed",**change)
    assert (await checked(flow,"source",item))["source"]==ARGS["source"]
    async def race(*a):
        await checked(flow,"configure",item,mode="always")
    monkeypatch.setattr(tool_testing,"verify",race)
    await checked(flow,"repair",item,"tool_binding_changed",**change)
    assert (await checked(flow,"source",item))["source"]==ARGS["source"]
    assert (await flow.db.one("SELECT version FROM local_scripts"))["version"]==item["version"]


@pytest.mark.asyncio
async def test_service_session_capacity_and_legacy_execution(server,monkeypatch):
    flow=await context(server,"service")
    db=flow.db
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    first=None
    for i in range(21):
        fresh=dev.Development(server.gateway,flow.turn,flow.signal)
        await fresh.handle({"action":"search"})
        item=await fresh.handle(dict(ARGS,name=f"test_{i}",scope="session"))
        first=first or item
    await db.run("DELETE FROM temporary_scripts")
    results=await fresh.handle({"action":"search"})
    assert sum(item.get("scope")=="session" for item in results["tools"])==21
    async def wait(*a,**kw):return {"sum":4}
    with monkeypatch.context() as patches:
        patches.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        patches.setattr(db.tool_runtime,"wait",wait)
        assert await checked(fresh,"run",first,arguments={"n":2})=={"sum":4}
    assert (await db.one("SELECT channel FROM tool_jobs"))["channel"]=="service:rid"
