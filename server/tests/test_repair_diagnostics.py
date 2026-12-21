"""Failure provenance, offline regression isolation and bounded auto-repair."""
import asyncio
import json
import time

import pytest

from app import tool_development as dev, tool_testing, tool_policy, skill_files
from app.backend import BackendError
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server
from test_session_edit import checked
from test_tool_development import ARGS, context
from test_vault import candidate

pytestmark = pytest.mark.asyncio


async def offline(runtime, owner, payload, wheels):
    assert not payload["bridge"]
    env = {"OperationError": RuntimeError}
    exec(tool_testing.HARNESS, env)
    return env["run"](payload["input"])


@pytest.mark.parametrize("channel",["general","instant","service"])
@pytest.mark.parametrize("fault",["timeout","backend_unavailable","context_unavailable","empty_response"])
async def test_first_failure_survives_repair(server,monkeypatch,channel,fault):
    flow=await context(server,channel)
    await flow.handle({"action":"search"})
    marker="private-test-marker"
    monkeypatch.setattr(tool_testing,"isolated",offline)
    if fault=="timeout":
        monkeypatch.setattr(dev,"REPAIR_TIMEOUT",.025)
    async def broken(*args,**kw):
        # Even a killed repair must leave the original failure in storage.
        row=await flow.db.one("SELECT * FROM tool_check_diagnostics")
        assert json.loads(row["first_failure"])["reason"]=="case_exception"
        if fault=="timeout":
            await asyncio.sleep(5)
        if fault=="backend_unavailable":
            raise BackendError("backend_unavailable",503,marker)
        if fault=="context_unavailable":
            raise KeyError(marker)
        return "   "
    monkeypatch.setattr(dev.instant,"auxiliary",broken)
    ok,raw=await flow.call(dict(ARGS,scope="session",source=f"def run(args): raise ValueError('{marker}')"))
    err=json.loads(raw)
    assert not ok and err["error"]=="tool_test_failed",err
    detail=err["detail"]
    assert detail["reason"]=="case_exception" and detail["exception"]=="ValueError"
    assert detail["path"]=="tests[0]" and detail["suite"]=="declared" and not detail["executed"]
    assert detail["repair"]["status"]==fault and detail["repair"]["attempts"]==1
    report=await flow.db.one("SELECT * FROM tool_check_diagnostics WHERE owner_id='first'")
    assert marker not in str(report)+raw
    assert json.loads(report["repair"])==detail["repair"]
    assert not await flow.db.one("SELECT * FROM tool_check_diagnostics WHERE owner_id='second'")
    assert not await flow.db.one("SELECT * FROM session_tools")
    assert not await flow.db.one("SELECT * FROM tool_jobs")
    async with flow.db.tx():
        await tool_policy.prune(flow.db,time.time()+31*86400)
    assert not await flow.db.one("SELECT * FROM tool_check_diagnostics")


async def test_repaired_code_must_pass_both_suites(server,monkeypatch):
    flow=await context(server,"general")
    first=dev.make(flow.owner,dict(ARGS,source="def run(args): return {'sum':4}"))
    extra=[{"input":{"n":3},"expected":{"sum":5}}]
    calls=[]
    async def verify(rt,owner,payload,wheels):
        calls.append(payload["input"]["inputs"][0]["n"])
        return await offline(rt,owner,payload,wheels)
    results=iter(["def run(args): return {'sum':5}", "  ```python\n"+ARGS["source"]+"\n```\n"])
    async def fix(*args,**kw):
        return next(results)
    monkeypatch.setattr(tool_testing,"isolated",verify)
    monkeypatch.setattr(dev.instant,"auxiliary",fix)
    result=await dev.validate_candidate(flow.gateway,flow.turn,first,2,extra)
    assert calls==[2,3,2,2,3]
    assert result["first_failure"]["suite"]=="regression"
    assert result["repair"]=={"attempts":2,"status":"verified"}
    report=await flow.db.one("SELECT * FROM tool_check_diagnostics")
    assert json.loads(report["first_failure"])["suite"]=="regression"
    assert json.loads(report["latest_failure"])["suite"]=="baseline"
    assert json.loads(report["repair"])==result["repair"]
    assert first.files[first.entry["path"]]==ARGS["source"].strip()
    assert first.entry["tests"]==ARGS["tests"]


async def test_new_failure_does_not_overwrite_first(server,monkeypatch):
    flow=await context(server,"instant")
    item=dev.make(flow.owner,dict(ARGS,source="def run(args): return {'sum':4}"))
    original=item.version
    async def invalid(*a,**kw):
        return "def broken("
    monkeypatch.setattr(dev.instant,"auxiliary",invalid)
    monkeypatch.setattr(tool_testing,"isolated",offline)
    with pytest.raises(SheetsMcpError) as err:
        await dev.validate_candidate(flow.gateway,flow.turn,item,1,[{"input":{"n":3},"expected":{"sum":5}}])
    d=err.value.detail
    assert d["suite"]=="regression" and d["reason"]=="expected_mismatch" and d["path"]=="tests[0]"
    assert d["latest_failure"]["reason"]=="source_invalid"
    assert d["repair"]=={"status":"exhausted","attempts":1}
    assert item.version==original


async def test_time_budget_and_cancel(server,monkeypatch):
    flow=await context(server,"general")
    loop=asyncio.get_running_loop()
    assert dev.repair_limit({},loop.time())==90
    assert 4<dev.repair_limit({},loop.time()-175)<=5
    assert 4<dev.repair_limit({"repair_deadline":loop.time()+25},loop.time())<=5
    item=dev.make(flow.owner,dict(ARGS,source="def broken("))
    async def cancel(*a,**kw):
        raise BackendError("cancelled",409)
    monkeypatch.setattr(dev.instant,"auxiliary",cancel)
    with pytest.raises(SheetsMcpError) as err:
        await dev.validate_candidate(flow.gateway,flow.turn|{"repair_deadline":loop.time()+10},item,3)
    assert err.value.detail["repair"]["status"]=="budget_exhausted"
    with pytest.raises(SheetsMcpError,match="cancelled"):
        await dev.validate_candidate(flow.gateway,flow.turn,item,3)
    assert len(await flow.db.all("SELECT * FROM tool_check_diagnostics"))==2


@pytest.mark.parametrize("channel",["general","instant"])
async def test_extra_file_mock_without_publishing_or_using_secrets(server,monkeypatch,channel):
    flow=await context(server,channel)
    monkeypatch.setattr(tool_testing,"isolated",offline)
    spec=candidate()
    spec["operations"].append("gateway.file.input")
    spec["mocks"]["gateway.file.input"]={"bytes":0}
    spec["source"]="""def run(job,operation):
    if operation('gateway.network')['live']: raise AssertionError()
    return {'ok':operation('gateway.file.input',name='synthetic.txt')['bytes']>0}
"""
    spec["tests"][0]["expected"]["ok"]=False
    await flow.handle({"action":"search"})
    item=await flow.handle(dict(spec,scope="session",action="build"))
    await flow.handle({"action":"search"})
    change=dict(tests=[{"input":{"device":"fixture"},"expected":{"ok":True}}],source=spec["source"])
    count=await flow.db.one("SELECT count(*) n FROM session_tool_history")
    failed=await checked(flow,"repair",item,"tool_test_failed",**change)
    assert failed["detail"]["suite"]=="regression"
    assert "differences" not in failed["detail"]
    for bad in ({"gateway.network":{"live":True}},{"gateway.secret":{}},{"unlisted":{}}):
        await checked(flow,"repair",item,"invalid_tool_tests",mocks=bad,**change)
    success=await checked(flow,"repair",item,mocks={"gateway.file.input":{"bytes":5}},**change)
    assert success["status"]=="unchanged" and success["verified"] and not success["executed"]
    assert count==await flow.db.one("SELECT count(*) n FROM session_tool_history")
    assert not await flow.db.one("SELECT * FROM tool_jobs")
    assert not await flow.db.one("SELECT * FROM vault_jobs")
    change["source"]+="\n# revision"
    fixed=await checked(flow,"repair",item,mocks={"gateway.file.input":{"bytes":5}},**change)
    assert fixed["verified"] and fixed["version"]!=item["version"]
    current,=await flow._stored_scripts(channel)
    assert current.entry["mocks"]==spec["mocks"] and current.entry["tests"]==spec["tests"]
