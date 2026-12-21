import json
from copy import deepcopy

import pytest

from app import tool_development as dev, tool_testing as testing, tool_assertions, skill_files
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server
from test_service_library import shared_flow, CODE
from test_session_edit import checked
from test_tool_development import ARGS

TEST = {"input":{"n":2},"assertions":{"sum":{"const":4}}}


def test_diagnostics():
    diff=tool_assertions.differences
    assert diff({"expected":{}},{"spreadsheets":[{"id":"secret"}]})==[
        {"field":"$.spreadsheets","issue":"unexpected"}]
    assert diff({"expected":{"a":[False],"b":3}},{"a":[0],"c":"redacted"})==[
        {"field":"$.a[0]","issue":"type"},{"field":"$.b","issue":"missing"},
        {"field":"$.c","issue":"unexpected"}]
    checks={"assertions":{"entry.tab":{"const":"ledger"},"ids.0":{"type":"string","minLength":2}}}
    assert not diff(checks,{"entry":{"tab":"ledger","more":True},"ids":["abc"]})
    assert [d["issue"] for d in diff(checks,{"entry":{},"ids":["x"]})]==["missing","constraint"]
    assert len(diff({"expected":{}},{str(i):i for i in range(40)}))==8
    for spec in [dev.SPEC,dev.SERVICE_SPEC]:
        assert dev.TEST_GUIDANCE in spec["description"] and dev.TEST_GUIDANCE in dev.guidance([spec])


@pytest.mark.parametrize("bad",[
    {"assertions":{}},{"assertions":{"sum":{}}},{"assertions":{"error":{"const":0}}},
    {"expected":{"sum":4}},{"steps":[]},{"steps":[{"operation":"other","result":0}]},
    {"assertions":{"sum":{"minLength":1,"type":"integer"}}},
    {"assertions":{"a..b":{"const":1}}}])
def test_reject_invalid_tests(bad):
    with pytest.raises(SheetsMcpError):
        dev.make("a",dict(ARGS,tests=[TEST|bad]))


@pytest.mark.asyncio
async def test_steps_and_assertions(monkeypatch):
    async def offline(rt,owner,payload,wheels):
        assert not payload["bridge"]
        namespace={"OperationError":RuntimeError}
        exec(testing.HARNESS,namespace)
        return namespace["run"](payload["input"])
    monkeypatch.setattr(testing,"isolated",offline)
    code="""def run(job,op):
    key=str(job["arguments"]["n"])
    first=op("state.get",key=key)
    op("state.put",key=key,value=first+1)
    return {"sum":op("state.get",key=key)}
"""
    steps=[{"operation":"state.get","arguments":{"key":"2"},"result":3},
           {"operation":"state.put","arguments":{"value":4},"result":{}},
           {"operation":"state.get","result":4}]
    spec=dict(ARGS,source=code,operations=["state.get","state.put"],mocks={"state.get":0,"state.put":{}})
    script=dev.make("a",dict(spec,tests=[dict(TEST,steps=steps)]*2))
    await testing.verify(None,"a",script)
    for change,reason in [(steps[:2],"mock_step_order"),(steps+steps,"mock_step_unused"),
                          (steps[::-1],"mock_step_arguments"),([dict(steps[0],arguments={"key":"x"})]+steps[1:],"mock_step_arguments")]:
        script.entry["tests"]=[dict(TEST,steps=change)]
        with pytest.raises(SheetsMcpError) as err:
            await testing.verify(None,"a",script)
        assert err.value.detail["reason"]==reason
    script.entry["path"]="scripts/x.js"
    with pytest.raises(SheetsMcpError):
        testing.cases(script.entry)


@pytest.mark.asyncio
async def test_fixture_updates_rollback_and_save(server,monkeypatch):
    flow,first,second=await shared_flow(server,monkeypatch)
    before=await skill_files.load(flow.db,flow.owner)
    async def offline(rt,owner,payload,wheels):
        assert not payload["bridge"]
        data=payload["input"]
        assert data["mocks"]["context"]==({"documents":["demo"]} if data["name"]=="first" else {})
        return {"values":[{"sum":4}]}
    monkeypatch.setattr(testing,"isolated",offline)
    opts={"regressions":{"first":{"tests":[dict(TEST,assertions={"sum":{"const":3}})]}},
          "fixture_updates":{"first":{"context":{"documents":["demo"]}}}}
    change={"source":CODE+"\n# changed","arguments":opts,"tests":[dict(TEST,assertions={"sum":{"const":8}})]}
    error=await checked(flow,"repair",second,"tool_test_failed",**change)
    d=error["detail"]
    assert d["suite"]=="regression" and d["tool"]=="first" and d["differences"]==[{"field":"$.sum","issue":"value"}]
    assert d["other_failures"][0]["tool"]=="second" and not d["executed"]
    assert before==await skill_files.load(flow.db,flow.owner)
    for invalid in ({"third":{"context":{}}},{"first":{"unknown":{}}},{"first":{"gateway.secret":{}}}):
        await checked(flow,"repair",second,"invalid_tool_tests",**dict(change,arguments=dict(opts,fixture_updates=invalid)))
    opts["regressions"]["first"]["tests"]=[TEST]
    change["tests"]=[TEST]
    saved=await checked(flow,"repair",second,**change)
    assert saved["updated_fixtures"]==["first"] and not saved["executed"]
    latest=await skill_files.load(flow.db,flow.owner)
    manifest=json.loads(latest["skills"][0]["files"][0]["content"])
    old=json.loads(before["skills"][0]["files"][0]["content"])
    old["first"]["mocks"]["context"]={"documents":["demo"]}
    assert manifest==old
