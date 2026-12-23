import json
from types import SimpleNamespace

import pytest

from app import tool_development as dev, tool_testing, skill_files, tool_history
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server
from test_tool_development import context, ARGS
from test_repair_diagnostics import offline

pytestmark=pytest.mark.asyncio
CODE="""def run(job,op):
    n=job["arguments"]["n"]
    op("gateway.runtime")
    if n!=2: return {"sum":"incorrect"}
    return {"sum":n+2}
"""
FIXED=CODE.replace('if n!=2: return {"sum":"incorrect"}','')


async def setup(server,monkeypatch,channel="general",scope="session"):
    flow=await context(server,channel)
    db=flow.db
    runtime=db.tool_runtime
    monkeypatch.setattr(runtime,"gateway",server.gateway,raising=False)
    monkeypatch.setattr(tool_testing,"isolated",offline)
    async def yes(*a,**kw):return True
    monkeypatch.setattr(flow.gateway.approvals,"request",yes)
    flow.bridge=object()
    await flow.handle({"action":"search"})
    a=dict(ARGS,source=CODE,scope=scope,operations=["gateway.runtime"],mocks={"gateway.runtime":{}})
    h=await flow.handle(a)
    values={"n":7835843}
    runtime.loop=SimpleNamespace(done=lambda:False)
    row=await runtime.enqueue(flow.owner,flow.turn["session_id"],h["tool_id"],h["version"],values,
        "sdk-test",turn=flow.turn["turn_id"],background=False,operations=object())
    runtime.loop=None
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    async def current():
        if scope=="library":
            return tool_history.target(flow.owner,await skill_files.load(db,flow.owner),h["tool_id"])
        return (await flow._stored_scripts(job["channel"]))[0]
    return runtime,job,values,current


@pytest.mark.parametrize("channel",["general","instant","service"])
@pytest.mark.parametrize("scope",["session","library"])
async def test_offline_only(server,monkeypatch,channel,scope):
    runtime,j,values,current=await setup(server,monkeypatch,channel,scope)
    calls=[]
    async def correct(g,t,text,**kw):
        assert "7835843" not in text
        assert json.loads(text)["synthetic_probe"]=={"n":1}
        calls.append(True)
        return FIXED
    before=await current()
    monkeypatch.setattr(dev.instant,"auxiliary",correct)
    assert await dev.recover(runtime,j,values,"invalid_skill_response")=="sdk_repair"
    after=await current()
    assert after.version!=before.version and after.entry==before.entry
    assert after.files[after.entry["path"]]==FIXED.strip()
    assert calls==[True]
    assert len(await runtime.db.all("SELECT * FROM tool_jobs"))==1
    row=await runtime.db.one("SELECT payload FROM events WHERE event_type='tool.sdk_recovery'")
    assert json.loads(row["payload"])["replayed"] is False


@pytest.mark.parametrize("mode",["disabled","denial","cancel","protected","changed","no_reproduction","exhausted"])
async def test_fail_closed(server,monkeypatch,mode):
    runtime,j,values,current=await setup(server,monkeypatch)
    db=runtime.db
    original=await current()
    calls=[]
    if mode=="disabled":await db.run("insert into tool_development_settings values('first',0,1)")
    if mode=="denial":await db.run("insert into skill_denials values(?,?)",(j["turn_id"],original.skill["id"]))
    if mode=="cancel":await db.run("UPDATE tool_jobs SET cancel=1")
    if mode=="protected":await db.run("INSERT INTO tool_rules VALUES(?,?,?)",("first",1,json.dumps({j["tool_id"]:{"protected":True}})))
    if mode=="no_reproduction":
        async def passed(*a,**kw):pass
        monkeypatch.setattr(tool_testing,"verify",passed)
    async def correct(*a,**kw):
        calls.append(1)
        if mode=="changed":await db.run("update turns set cancel_requested=1")
        return CODE if mode=="exhausted" else FIXED
    monkeypatch.setattr(dev.instant,"auxiliary",correct)
    for error in ("tool_approval_denied","approval_expired","operation_interrupted","execution_unknown","isolation_failed"):
        assert await dev.recover(runtime,j,values,error) is None
    for prefix in ("card:","scheduled:","live:"):
        assert await dev.recover(runtime,dict(j,request_id=prefix+"demo"),values,"script_exception") is None
    assert not calls
    if mode=="no_reproduction":
        assert await dev.recover(runtime,j,values,"script_exception") is None
    else:
        with pytest.raises(SheetsMcpError):
            await dev.recover(runtime,j,values,"script_exception")
    assert (await current()).version==original.version
    assert len(calls)=={"changed":1,"exhausted":1}.get(mode,0)
    assert len(await db.all("select * from tool_jobs"))==1
