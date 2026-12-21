import copy
import json
import pytest
from app import tool_development as dev, tool_testing, secret_contract, tool_runtime
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server, KEY
from test_repair_diagnostics import offline
from test_tool_development import ARGS, context
from test_vault import candidate

pytestmark=pytest.mark.asyncio


def local():
    return dict(copy.deepcopy(secret_contract.ATTACHMENT),action="build",scope="session",
        name="open_excel_attachment",description="Open a document",source="""def run(job,operation):
    return {"ok":bool(operation("gateway.secret",field="password")["value"]
        and operation("gateway.file.input",name=job["arguments"]["document"])["encrypted"])}
""")


@pytest.mark.parametrize("channel",["general","instant"])
async def test_local_build_and_repair(server,monkeypatch,channel):
    flow=await context(server,channel)
    monkeypatch.setattr(tool_testing,"isolated",offline)
    assert (await flow.handle({"action":"search"}))["attachment_contract"]==secret_contract.ATTACHMENT
    a=local()
    del a["input_schema"]["required"]
    del a["secret_fields"][0]["purpose"]
    a["output_schema"].pop("type")
    ok,raw=await flow.call(a)
    assert ok,raw
    r=json.loads(raw)
    assert r["verified"] and r["development"]["attempts"]==3 and r["development"]["status"]=="verified"
    assert r["development"]["changes"]==["output_schema.type","input_schema.required","secret_fields[0].purpose"]
    script=flow.handles[r["tool_id"]][0]
    assert script.entry["operations"]==["gateway.file.input"]
    assert "required" not in a["input_schema"]
    assert tool_runtime.job_payload({"bridge":True},script,{})["local_private"]
    assert not await flow.db.one("select 1 from tool_jobs")
    assert not await flow.db.one("select 1 from vault_cards")
    notices=(await server.get("/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo",headers=KEY)).json()
    assert any("자동 수정 3/3회 · 검증 통과" in s for s in notices["notices"]),notices


@pytest.mark.parametrize("limit",[0,1,2])
async def test_budget(server,monkeypatch,limit):
    flow=await context(server,"general")
    await flow.db.run("insert into tool_development_settings values('first',?,1)",(limit,))
    await flow.handle({"action":"search"})
    calls=[]
    async def fix(*a,**kw):
        calls.append(True)
        return "def broken("
    monkeypatch.setattr(dev.instant,"auxiliary",fix)
    a=local()
    a["input_schema"]["required"]=[]
    a["source"]="def invalid("
    ok,raw=await flow.call(a)
    assert not ok
    detail=json.loads(raw)["detail"]
    report=detail["development"]
    assert len(calls)==max(0,limit-1)
    assert report["attempts"]==limit and report["status"]==("exhausted" if limit else "disabled")
    assert not await flow.db.one("select 1 from session_tools")
    assert not await flow.db.one("select 1 from tool_jobs")
    record=await flow.db.one("select payload from events where event_type='tool.development_result'")
    assert json.loads(record["payload"])["attempts"]==limit


async def test_no_permission_inference_or_leaks(server,monkeypatch):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    async def fail(*a,**kw):
        pytest.fail("do not ask the model or execute")
    monkeypatch.setattr(dev.instant,"auxiliary",fail)
    monkeypatch.setattr(tool_testing,"isolated",fail)
    for i,path in enumerate(("secret_fields[0]","operations","operations","operations","secret_fields[0].binding"),1):
        a=local()
        if i==1:a["secret_fields"][0]["value"]="hidden-test"
        if i==2:a["secret_fields"][0]["binding"]="tool"
        if i==3:a.update(operations=[],mocks={})
        if i==4:
            a["operations"].append("gateway.ai.infer")
            a["mocks"]["gateway.ai.infer"]={}
        if i==5:a["secret_fields"][0]["binding"]="hidden-test"
        ok,raw=await flow.call(a)
        assert not ok and "hidden-test" not in raw
        d=json.loads(raw)["detail"]
        assert d["path"]==path and d["executed"] is False and d["hint"]
        assert d["development"]["attempts"]==0 and d["development"]["status"]=="review"
    rows=await flow.db.all("select payload from events where event_type='tool.development_result'")
    assert len(rows)==5 and "hidden-test" not in str(rows)
    assert [json.loads(r["payload"])["submission"] for r in rows]==list(range(1,6))


async def test_network_declared_only(server,monkeypatch):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    monkeypatch.setattr(tool_testing,"isolated",offline)
    a=dict(candidate(),action="submit",scope="library")
    del a["mocks"]
    ok,raw=await flow.call(a)
    assert ok,raw
    r=json.loads(raw)
    assert r["development"]["changes"]==["mocks.gateway.network"]
    assert r["status"]=="installed"
    assert not await flow.db.one("select 1 from tool_jobs")


async def test_budget_timeout(server):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    flow.turn["repair_deadline"]=0
    a=local()
    del a["input_schema"]["required"]
    ok,raw=await flow.call(a)
    assert not ok and json.loads(raw)["detail"]["development"]["status"]=="budget_exhausted"


async def test_correct_definition_and_recheck_failure(server,monkeypatch):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    await flow.db.run("insert into tool_development_settings values('first',1,1)")
    a=local()
    del a["secret_fields"][0]["label"]
    del a["secret_fields"][0]["purpose"]
    ok,raw=await flow.call(a)
    assert not ok
    detail=json.loads(raw)["detail"]
    assert detail["path"]=="secret_fields[0].purpose"
    assert detail["repair"]=={"status":"exhausted","attempts":1}
    assert detail["development"]["changes"]==["secret_fields[0].label"]


@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_auto_normalize_definition(server,monkeypatch,channel):
    flow=await context(server,channel)
    monkeypatch.setattr(tool_testing,"isolated",offline)
    await flow.handle({"action":"search"})
    draft=dict(ARGS,scope="session",instructions="---\nname: [broken\n---\nKeep this text.")
    del draft["name"],draft["description"]
    ok,raw=await flow.call(draft)
    assert ok,raw
    result=json.loads(raw)
    assert result["development"]["changes"]==["name","description","instructions"]
    assert "Keep this text." in flow.handles[result["tool_id"]][0].skill["content"]


@pytest.mark.parametrize("kind",["missing","nested","shorthand"])
async def test_infer_draft_schemas(server,monkeypatch,kind):
    flow=await context(server,"general")
    monkeypatch.setattr(tool_testing,"isolated",offline)
    await flow.handle({"action":"search"})
    a=copy.deepcopy(ARGS)
    if kind=="missing":
        del a["input_schema"],a["output_schema"]
    elif kind=="nested":
        a.update(input_schema={"type":"dict","properties":{"n":"int"},"required":"n","additionalProperties":"false"},
                 output_schema={"type":"array","properties":{"sum":{"type":"int"}},"required":"sum"})
    else:
        a.update(input_schema={"n":"int"},output_schema={"sum":"integer"})
    ok,raw=await flow.call(a)
    assert ok,raw
    result=json.loads(raw)
    assert result["development"]["attempts"]==2
    item=flow.handles[result["tool_id"]][0]
    assert item.entry["input_schema"]["properties"]["n"]=={"type":"integer"}
    assert item.entry["input_schema"]["additionalProperties"] is False
    assert item.entry["output_schema"]["type"]=="object"
    assert item.entry["tests"]==ARGS["tests"]


@pytest.mark.parametrize("field",["source","tests","expected","mocks"])
async def test_fill_missing_only(server,monkeypatch,field):
    flow=await context(server,"instant")
    monkeypatch.setattr(tool_testing,"isolated",offline)
    await flow.handle({"action":"search"})
    a=copy.deepcopy(ARGS)
    if field=="expected":
        value=a["tests"][0].pop("expected")
    elif field=="mocks":
        a.update(operations=["gateway.runtime","gateway.state.get"],
                 mocks={"gateway.state.get":{"value":1},"unrelated":{}},
                 source="def run(job,operation): return {'sum':operation('gateway.runtime')['count']}")
        value={"gateway.runtime":{"count":4}}
    else:
        value=a.pop(field)
    requests=[]
    async def complete(g,t,text,**kwargs):
        requests.append(json.loads(text))
        return json.dumps({field:value})
    monkeypatch.setattr(dev.instant,"auxiliary",complete)
    ok,raw=await flow.call(a)
    assert ok,raw
    result=json.loads(raw)
    assert len(requests)==1 and requests[0]["field"]==field
    assert result["development"]["definition"]==(2 if field=="mocks" else 1)
    item=flow.handles[result["tool_id"]][0]
    assert item.entry["tests"]==ARGS["tests"]
    if field=="mocks":
        assert item.entry["mocks"]=={"gateway.state.get":{"value":1},**value}
    assert not await flow.db.one("select 1 from tool_jobs")


@pytest.mark.parametrize("bad",["operations","secret_fields","packages","scope"])
async def test_reject_capability_changes(server,monkeypatch,bad):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    async def complete(g,t,text,**kwargs):
        return json.dumps({"source":ARGS["source"],bad:["gateway.network"]})
    monkeypatch.setattr(dev.instant,"auxiliary",complete)
    a=copy.deepcopy(ARGS)
    del a["source"]
    ok,raw=await flow.call(a)
    assert not ok and json.loads(raw)["detail"]["development"]["status"]=="invalid_response"
    assert not flow.handles and not await flow.db.one("select 1 from tool_jobs")


@pytest.mark.parametrize("binding",["missing","format","id","kind"])
async def test_local_missing_and_explicit_binding(server,monkeypatch,binding):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    monkeypatch.setattr(tool_testing,"isolated",offline)
    a=local()
    f=a["secret_fields"][0]
    if binding=="missing":del f["binding"]
    elif binding=="format":
        f.update(binding=" ATTACHMENT ",kind="Password")
        a["secret_fields"]=f
    else:del f[binding]
    ok,raw=await flow.call(a)
    assert ok,raw
    h=json.loads(raw)
    assert h["development"]["changes"]==["secret_fields"]
    item=flow.handles[h["tool_id"]][0]
    assert item.entry["secret_fields"]==secret_contract.ATTACHMENT["secret_fields"]
    assert secret_contract.local_file(item.entry)
    assert not await flow.db.one("select 1 from vault_cards")


async def test_draft_dependencies_still_require_approval(server,monkeypatch):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    calls=[]
    async def deny(*a,**kw):
        calls.append("denied")
        return False
    async def status(method,path,body):
        assert body["packages"]=={"pip":["example==1.2"],"npm":["x@1"],"apt":["unzip"]}
        assert "install" not in body and path=="/dependencies"
        calls.append("check")
        return {"ready":False}
    monkeypatch.setattr(flow.gateway.approvals,"request",deny)
    monkeypatch.setattr(flow.db.tool_runtime,"api",status)
    a=dict(ARGS,packages={"PIP":" example == 1.2 ","npm":"x@1","apt":[" unzip "]})
    ok,raw=await flow.call(a)
    assert not ok and json.loads(raw)["error"]=="package_install_declined",raw
    assert json.loads(raw)["detail"]["development"]["changes"]==["packages"]
    assert calls==["check","denied"] and not flow.handles
    for plan in ({"pip":"name>=1"},{"apt":"sudo touch x"},{"shell":"name"},{"pip":"x;cmd"}):
        ok,raw=await flow.call(dict(ARGS,packages=plan))
        assert not ok and "invalid_tool_dependencies" in raw
    assert calls==["check","denied"]


async def test_zero_retries_draft_not_changed(server):
    flow=await context(server,"general")
    await flow.db.run("insert into tool_development_settings values('first',0,1)")
    await flow.handle({"action":"search"})
    a=copy.deepcopy(ARGS)
    del a["output_schema"]
    ok,raw=await flow.call(a)
    assert not ok and json.loads(raw)["detail"]["development"]["status"]=="disabled"
    assert not flow.handles
