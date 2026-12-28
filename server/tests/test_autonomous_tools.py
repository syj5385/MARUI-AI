import asyncio
import json
import pytest
from app import tool_testing, tool_packages, tool_development, skill_files
from test_gateway import server, KEY
from test_tool_development import context, ARGS
from test_execution_approval import wait_card, decide


@pytest.mark.asyncio
async def test_detached_many_builds_and_retries(server,monkeypatch):
    flow=await context(server,"general")
    async with flow.db.tx():
        await flow.db.run("UPDATE clients SET runner_enabled=0,role='user',service_development_access=0")
        await flow.db.run("DELETE FROM runner_channels")
    config=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
    assert "enabled" not in config and "auto_register" not in config
    url="/v1/tool-library/rules"
    body={k:config[k] for k in ["revision"]}
    assert (await server.put(url,headers=KEY,json=dict(body,retries=6,edits={}))).status_code==422
    assert (await server.put(url,headers=KEY,json=dict(body,retries=5,edits={}))).is_success
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    for i in range(22):
        h=await flow.handle(dict(ARGS,scope="session",source=ARGS["source"]+"\n#"+"x"*20000,description="가"*1000,name="item_"+str(i)))
        assert h["scope"]=="session"
    assert not (await flow.call(dict(ARGS,description="x"*1001)))[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("decision",["replace","rename","deny"])
async def test_collision_is_bound(server,monkeypatch,decision):
    flow=await context(server,"general")
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    h=await flow.handle(ARGS)
    await flow.handle({"action":"search"})
    task=asyncio.create_task(flow.call(ARGS))
    card=await wait_card(flow)
    assert card["collision"]["replace"]
    assert not (await decide(server,flow,card,"allow")).is_success
    route="/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo/approvals/"+card["id"]
    assert (await server.post(route,headers=KEY,json={"decision":decision,"name":"second"})).is_success
    ok,info=await task
    assert ok==(decision!="deny"),info
    if ok: assert json.loads(info)["tool_id"]!=h["tool_id"]
    skills=(await skill_files.load(flow.db,"first"))["skills"]
    assert sum(s["name"]=="second" for s in skills)==int(decision=="rename")
    assert sum(s["name"]==ARGS["name"] for s in skills)==1


@pytest.mark.asyncio
async def test_packages_once_and_sdk_submit_repair(server,monkeypatch):
    flow=await context(server,"general")
    installed=set()
    async def api(method,path,body):
        assert path=="/dependencies"
        key=(body["scope"],tool_packages.fingerprint(body["packages"]))
        if body.get("install"):installed.add(key)
        return {"ready":key in installed}
    async def verify(*a):pass
    async def correct(*a,**kwargs):return "def run(job,operation):return {'sum':job['arguments']['n']+2}"
    monkeypatch.setattr(flow.db.tool_runtime,"api",api)
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(tool_development.auxiliary,"auxiliary",correct)
    await flow.handle({"action":"search"})
    plan=dict(pip=["packaging==24.2"],npm=["is-number@7.0.0"],apt=["jq"])
    request=dict(ARGS,action="submit",source="def broken(",packages=plan,operations=["gateway.runtime"],mocks={"gateway.runtime":{}})
    task=asyncio.create_task(flow.call(request))
    card=await wait_card(flow)
    assert all(v[0] in card["details"] for v in plan.values()) and not installed
    assert (await decide(server,flow,card,"allow")).is_success
    ok,result=await task
    assert ok and len(installed)==1,result
    await flow.handle({"action":"search"})
    h=json.loads(result)
    repair=dict(action="repair",tool_id=h["tool_id"],version=h["version"],source="broken(",tests=ARGS["tests"])
    assert (await asyncio.wait_for(flow.call(repair),3))[0]
    assert len(installed)==1


def test_package_inputs():
    for key in ("pip","apt","npm"):
        for x in ("-r","--help","x;ls","a\nRUN true","../x","file:/tmp"):
            with pytest.raises(ValueError):tool_packages.normalize({key:[x]})
