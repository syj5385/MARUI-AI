"""End-to-end agent-facing evidence. No user data or live service calls."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app import skill_outcomes, tool_testing, tool_development as dev, approvals
from test_gateway import server
from test_tool_development import context, ARGS
from test_tool_publication import dispatch
from test_session_edit import checked, ref
from test_repair_diagnostics import offline
from test_vault import candidate

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("channel",["general","instant","service"])
@pytest.mark.parametrize("scope",["session","library"])
async def test_investigate_then_change_only_package(server,monkeypatch,channel,scope):
    flow = await context(server,channel)
    db = flow.db
    async def grant(*a,**kw):
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",grant)
    async def synthetic(rt,owner,payload,wheels,**kw):
        return await offline(rt,owner,payload,wheels)
    monkeypatch.setattr(tool_testing,"isolated",synthetic)
    await flow.handle({"action":"search"})
    first = await flow.handle(dict(ARGS,scope=scope))
    tid = first["tool_id"]
    assert first["test_coverage"][tid]["suites"]["baseline"]["cases"]==1
    policy = await dispatch(flow,"service:rid" if channel=="service" else channel)
    async def invoke(name,args):
        return await flow.call(args)
    async def result(*a,**kw):
        return {"ok":False,"reason":"format_unavailable"}
    monkeypatch.setattr(flow,"run",result)
    ok,out = await policy.call("tool_develop",dict(action="run",arguments={"n":2},**ref(first)),invoke)
    assert ok,out
    data=json.loads(out)
    assert data["reason"]=="format_unavailable"
    review=data["_gateway_review"]
    assert review["test_coverage"]==first["test_coverage"][tid]
    assert not review["replayed"] and "repair" in review["next"]
    await flow.handle({"action":"search"})
    packages={"pip":["demo-package==2.0"]}
    installs=[]
    async def install(method,path,body):
        assert path=="/dependencies" and body["packages"]==packages
        installs.append(bool(body.get("install")))
        return {"ready":installs[-1]}
    monkeypatch.setattr(db.tool_runtime,"api",install)
    new=await checked(flow,"repair",first,source=ARGS["source"],packages=packages,tests=[{"input":{"n":3},"expected":{"sum":5}}])
    assert installs==[False,True] and new["version"]!=first["version"]
    assert set(new["test_coverage"][tid]["suites"])=={"baseline","regression"}
    assert new["test_coverage"][tid]["version"]==new["version"]
    assert await skill_outcomes.previous(db,"different",tid,new["version"]) is None
    assert await skill_outcomes.previous(db,flow.turn["session_id"],tid,"different") is None
    await flow.handle({"action":"search"})
    manifest=json.loads((await checked(flow,"source",new,arguments={"path":"@tool"}))["source"])
    assert manifest["add_two"]["packages"]==packages
    assert not await db.one("SELECT * FROM tool_jobs")


async def test_mock_field_on_rejection_and_no_invalid_probe(monkeypatch):
    monkeypatch.setattr(tool_testing,"isolated",offline)
    args=candidate()
    args["source"]="""def run(job,op):
    if job is None: op('gateway.secret',field='username')
    op('gateway.network')
    if job['arguments']['device']=='other':
        op('gateway.secret',field='password')
        return {'ok':False}
    return {'ok':True}
"""
    args["tests"].append({"input":{"device":"other"},"expected":{"ok":False}})
    item=dev.make("test",args)
    base=await tool_testing.verify(None,"test",item)
    assert base["fields"]=={"username":[],"password":[1]}
    assert base["operations"]=={"gateway.network":[0,1]}
    assert set(skill_outcomes.summary(item,base)["review"])=={"fields.password","fields.username"}
    assert "synthetic-fixture" not in json.dumps(base)
    extra=skill_outcomes.coverage(item.entry,args["tests"][:1],[{"ok":True}],
            [{"operations":["gateway.network","unknown"],"fields":["username","password","private"]}])
    report=skill_outcomes.summary(item,base,extra)
    assert report["review"]==[] and "private" not in str(report) and "unknown" not in str(report)
    assert skill_outcomes.summary(item,None)["review"]==["trace_unavailable"]


@pytest.mark.parametrize("scope",["library","session"])
async def test_old_skills_diagnose(server,monkeypatch,scope):
    flow=await context(server,"general")
    monkeypatch.setattr(tool_testing,"isolated",offline)
    await flow.handle({"action":"search"})
    handle=await flow.handle(dict(ARGS,scope=scope))
    await flow.db.run("DELETE FROM skill_trial_coverage")
    await checked(flow,"diagnose",handle)
    if scope=="library":
        await asyncio.gather(*flow.db.diagnostic_tasks.values())
    result=await checked(flow,"diagnosis",handle)
    assert result["status"]=="passed" and result["test_coverage"]==handle["test_coverage"]


async def test_job_marker_and_dispatch_isolation(server,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    monkeypatch.setattr(tool_testing,"isolated",offline)
    await flow.handle({"action":"search"})
    handle=await flow.handle(dict(ARGS,scope="session"))
    d=await dispatch(flow,"general")
    tid,ver=handle["tool_id"],handle["version"]
    sid=flow.turn["session_id"]
    rt=db.tool_runtime
    rt.loop=SimpleNamespace(done=lambda:False)
    try:
        row=await rt.enqueue(flow.owner,sid,tid,ver,{"n":2},"test",turn=flow.turn["turn_id"],background=False)
    finally:
        rt.loop=None
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    await rt.finish(job,"completed",{"ok":False,"reason":"example"})
    assert (await db.one("SELECT * FROM skill_negative_results"))=={"job_id":job["job_id"]}
    assert (await db.one("SELECT status FROM tool_jobs"))["status"]=="completed"
    flow.turn["turn_id"]="later"
    negative='{"ok":false,"_gateway_review":"tool data"}'
    d.session_direct["test_alias"]=(tid,ver)
    for name,args in [("test_alias",{}),("tool_call",ref(handle)),("tool_develop",dict(action="run",**ref(handle)))]:
        result=json.loads(await skill_outcomes.feedback(d,name,args,negative))
        assert result["_gateway_review"]=="tool data"
        assert result["__gateway_review"]["previous_ok_false_jobs"]==1
    for raw in ('{"ok":true}','{"ok":0}','{"result":false}','{"status":"queued"}'):
        assert await skill_outcomes.feedback(d,"test_alias",{},raw)==raw
    assert await skill_outcomes.feedback(d,"tool_develop",dict(action="repair",**ref(handle)),negative)==negative
    async def scheduled(*a):return True
    monkeypatch.setattr(approvals,"scheduled_turn",scheduled)
    assert await skill_outcomes.feedback(d,"test_alias",{},negative)==negative
    await db.run("DELETE FROM turns WHERE turn_id='turn_demo'")
    assert not await db.one("SELECT * FROM skill_negative_results")
    assert not await db.one("SELECT * FROM skill_trial_coverage")
