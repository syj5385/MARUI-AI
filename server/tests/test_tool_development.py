import asyncio
import base64
import hashlib
import io
import json
import zipfile

import pytest

from app import skill_files, tool_development as dev, tool_history, tool_testing
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY, OTHER, server, session

def test_tool_and_sdk_guidance_follows_exposure():
    from app import development

    reminder = dev.guidance([dev.SPEC])
    assert dev.SDK_BOUNDARY in reminder
    assert dev.SDK_BOUNDARY in dev.SPEC["description"]
    assert dev.SDK_BOUNDARY not in dev.guidance([{"name": "tool_search"}])
    for text in (reminder, dev.SPEC["description"]):
        assert "request_capability" not in text
        assert "registered HTTPS only" not in text and "gateway.http" not in text
        assert "gateway.network" in text and "secret_fields" in text
        assert "linked_channels" in text and "both chats" in text.lower()
        assert "Missing device APIs require" not in text
    assert "Keep device and service actions in tools" in development.AGENT
    from app.tool_library import COMMON_SPECS
    for spec in [*COMMON_SPECS, dev.SPEC]:
        assert "JSON.parse(raw)" in spec["description"]
    assert "request_validation" in development.AGENT
    assert "JSON.parse(raw)" in dev.guidance(COMMON_SPECS)
    assert "JSON.parse(raw)" not in dev.guidance([])


SKILLS="/v1/skills"
CODE="def run(args): return {'sum': args['n']+2}"
ARGS={"action":"build","name":"add_two","source":CODE,"description":"Add two to an integer.",
      "input_schema":{"type":"object","required":["n"],"properties":{"n":{"type":"integer"}}},
      "output_schema":{"type":"object","required":["sum"],"properties":{"sum":{"type":"integer"}}},
      "tests":[{"input":{"n":2},"expected":{"sum":4}}],"reusable":True,"scope":"library"}


@pytest.mark.asyncio
async def test_portable_skill_roundtrip_and_first_use(server, monkeypatch):
    raw=b"\0\xff\xffabc"
    files=[{"path":"SKILL.md","content":"---\nname: 'demo'\ndescription: |\n  Number\n---\nTest\n"},
           {"path":"assets/image.png","content":base64.b64encode(raw).decode(),"encoding":"base64"},
           {"path":"scripts/add.py","content":"def run(args): return {'sum':4}"},
           {"path":"scripts/cli.py","content":"print('not executed')"}]
    body={"source":"folder","name":"demo","files":files}
    preview=await server.post(SKILLS,headers=KEY,json=body)
    assert preview.is_success,preview.text
    item=preview.json()
    android=[f if f.get("encoding") else dict(f,content=base64.b64encode(f["content"].encode()).decode(),encoding="base64") for f in files]
    assert (await server.post(SKILLS,headers=KEY,json=body|{"files":android})).json()==item
    assert item["files"][0]["sha256"]==hashlib.sha256(raw).hexdigest()
    assert not item.get("tools") and len(item["files"])==3
    portable=dict(item)
    item["tools"]={"add":{"path":"scripts/add.py","input_schema":{"type":"object"}}}
    db=server.gateway.db
    assert not await db.one("SELECT * FROM tool_checks")
    saved=await server.put(SKILLS,headers=KEY,json={"revision":0,"skills":[item]})
    assert saved.is_success,saved.text
    skill=saved.json()["skills"][0]
    path=SKILLS+"/export?revision=1&skill_id="+skill["id"]
    assert (await server.get(path,headers=OTHER)).status_code in {404,409}
    bundle=await server.get(path,headers=KEY)
    assert bundle.is_success,bundle.text if not bundle.is_success else ""
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as zip_:
        assert zip_.read("demo/assets/image.png")==raw
        assert zip_.read("demo/SKILL.md").decode()==files[0]["content"]
    assert (await server.post(SKILLS,headers=KEY,json={"source":"zip","name":"demo.zip",
        "archive":base64.b64encode(bundle.content).decode()})).json()==portable
    backup=await server.get(path+"&backup=true",headers=KEY)
    assert backup.is_success
    assert (await server.post(SKILLS,headers=KEY,json={"source":"zip","name":"demo.zip",
        "archive":base64.b64encode(backup.content).decode()})).json()==item
    script=next(tool_history.scripts("first",[skill]))
    single=await server.get(path+"&tool_id="+script.tool_id,headers=KEY)
    assert single.is_success
    with zipfile.ZipFile(io.BytesIO(single.content)) as zip_:
        assert set(zip_.namelist())=={"add/SKILL.md","add/scripts/add.py"}
    calls=[]
    async def check(*args):
        calls.append(1)
        await asyncio.sleep(.01)
    monkeypatch.setattr(tool_testing,"verify",check)
    await asyncio.gather(*(tool_testing.first_use(db.tool_runtime,"first",script) for _ in range(4)))
    assert calls==[1]
    assert (await db.one("SELECT * FROM tool_checks"))["status"]=="verified"
    for bad in ("---\nname: foo\nname: bar\n---\nabc","---\nname: [broken\n---","---\nx: &a [*a]\n---"):
        response=await server.post(SKILLS,headers=KEY,json=body|{"files":[{"path":"SKILL.md","content":bad}]})
        assert response.status_code==422
    item["files"][0]["sha256"]="b"*64
    assert (await server.put(SKILLS,headers=KEY,json={"revision":1,"skills":[item]})).status_code==422


async def context(server,channel):
    db=server.gateway.db
    sid=(await session(server)).split("/")[-1]
    turn=dict(owner_id="first",turn_id="turn_demo",session_id=sid,model="test",backend="codex")
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        if channel=="service":
            await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at,ubuntu_runner)
                VALUES('rid','first','demo',?,'test',0,0,1)""",(sid,))
            await db.run("INSERT INTO managed_service_profiles(registration_id) VALUES('rid')")
            await db.run("UPDATE sessions SET managed_service_id='rid' WHERE session_id=?",(sid,))
            turn["managed_service_id"]="rid"
        else:
            await db.run("INSERT INTO runner_channels VALUES('first',?,1)",(channel,))
            if channel=="instant":
                await db.run("UPDATE sessions SET instant=1 WHERE session_id=?",(sid,))
                turn["instant"]=True
        await db.run("""INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('turn_demo',?,'running',0,'r1')""",(sid,))
    return dev.Development(server.gateway,turn,asyncio.Event())


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_develop_is_scoped_and_verified(server,monkeypatch,channel):
    flow=await context(server,channel)
    db=flow.db
    async def verify(*args):
        return None
    monkeypatch.setattr(tool_testing,"verify",verify)
    assert not (await flow.call(ARGS))[0]
    await flow.handle({"action":"search"})
    test=await flow.handle({k:v for k,v in ARGS.items() if k!="scope"}|{"reusable":False})
    assert test["scope"]==("turn" if channel=="service" else "session") and (await skill_files.load(db,"first"))["revision"]==0
    check=await flow.handle(ARGS)
    assert check["verified"] and check["scope"]=="library"
    assert (await db.one("SELECT origin FROM tool_checks"))["origin"]=="ai"
    assert check["tool_id"] not in (await server.get("/v1/tool-library",headers=OTHER)).text
    if channel=="service":
        assert check["linked_channels"]==["service:rid"]
        assert not await db.one("SELECT 1 FROM tool_rules WHERE owner_id='first'")
        assert len(json.loads((await db.one("SELECT skill_ids FROM managed_service_profiles"))["skill_ids"]))==1
    else:
        config=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
        assert config["rules"][check["tool_id"]]=={"links":["general","instant"],"key":"on_demand"}
        assert check["linked_channels"]==["general","instant"]
        assert test["linked_channels"]==[]
    await flow.handle({"action":"search"})
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
    assert (await flow.call(ARGS|{"name":"independent"}))[0] == (channel!="service")


@pytest.mark.asyncio
async def test_failed_build_never_publishes(server,monkeypatch):
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    tries=[]
    async def correction(*args,**kwargs):
        tries.append(1)
        return "def broken("
    monkeypatch.setattr(dev.instant,"auxiliary",correction)
    assert not (await flow.call(ARGS|{"source":"def broken("}))[0]
    assert len(tries)==1
    report=await flow.db.one("SELECT repair FROM tool_check_diagnostics")
    assert json.loads(report["repair"])["status"]=="repeated_candidate"
    assert (await skill_files.load(flow.db,"first"))["revision"]==0
    assert not await flow.db.one("SELECT * FROM tool_checks")


@pytest.mark.asyncio
async def test_pending_failure_blocks_real_execution_and_retest(server,monkeypatch):
    db=server.gateway.db
    item=dev.make("first",ARGS)
    async with db.tx():
        await tool_testing.mark(db,"first",item,"user","pending")
    checks=[]
    async def fail(*args):
        checks.append(1)
        raise SheetsMcpError("tool_test_failed")
    monkeypatch.setattr(tool_testing,"verify",fail)
    for _ in range(2):
        with pytest.raises(SheetsMcpError,match="tool_test_failed"):
            await tool_testing.first_use(db.tool_runtime,"first",item)
    assert checks==[1]
    path="/v1/tool-library/retest?tool_id="+item.tool_id+"&version="+item.version
    assert (await server.post(path,headers=OTHER)).status_code==409
    assert (await server.post(path,headers=KEY)).is_success
    assert (await db.one("SELECT status FROM tool_checks"))["status"]=="pending"


@pytest.mark.asyncio
async def test_user_edit_repair_notifies_without_approval(server,monkeypatch):
    flow=await context(server,"general")
    async def verify(*args):
        return None
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    published=await flow.handle(ARGS)
    catalog=await skill_files.load(flow.db,"first")
    skill=catalog["skills"][-1]
    skill["files"][-1]["content"]+="\n# User edit"
    response=await server.put(SKILLS,headers=KEY,json=catalog)
    assert response.is_success,response.text
    script=tool_history.target("first",response.json(),published["tool_id"])
    assert await dev.author(flow.db,"first",script)=="user"
    approvals=[]
    async def deny(*args,**kwargs):
        approvals.append(args[2])
        return False
    monkeypatch.setattr(flow.gateway.approvals,"request",deny)
    await flow.handle({"action":"search"})
    ok,_=await flow.call({"action":"repair","version":script.version,"tool_id":script.tool_id,
                            "source":CODE,"tests":ARGS["tests"]})
    assert ok and not approvals
    assert await flow.db.one("SELECT 1 FROM turn_notices WHERE code LIKE 'library_edit:%'")
    assert (await skill_files.load(flow.db,"first"))["skills"]!=response.json()["skills"]


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_same_turn_run(server,monkeypatch,channel):
    flow=await context(server,channel)
    rt=flow.db.tool_runtime
    calls=[]
    async def approve(*args,**kwargs):
        return True
    async def verify(*args):
        return None
    async def enqueue(*args,**kwargs):
        calls.append(args)
        return {"job_id":"example"}
    async def wait(*args,**kwargs):
        return {"sum":4}
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(rt,"enqueue",enqueue)
    monkeypatch.setattr(rt,"wait",wait)
    await flow.handle({"action":"search"})
    item=await flow.handle(ARGS)
    run=dict(action="run",tool_id=item["tool_id"],version=item["version"],arguments={"n":2})
    assert await flow.handle(run)=={"sum":4}
    assert not (await flow.call(run|{"version":"stale"}))[0]
    assert len(calls)==1


@pytest.mark.asyncio
async def test_inference_is_single_use_and_isolated(server,monkeypatch):
    from app.skill_bridge import SkillBridge
    flow=await context(server,"service")
    service=flow.gateway
    turn=flow.turn
    bridge=SkillBridge(flow.db,service.memory,{},service.session_lock,"first","rid",turn,None,None)
    bridge.gateway=service
    service.cancel_signals["turn_demo"]=flow.signal
    async with flow.db.tx():
        await flow.db.run("""UPDATE managed_service_profiles SET skill_ids='["demo"]' WHERE registration_id='rid'""")
    calls=[]
    async def approve(*args,**kwargs):
        return True
    async def infer(gateway,request,text,*,instructions):
        calls.append(text)
        return "yes"
    monkeypatch.setattr(service.approvals,"request",approve)
    monkeypatch.setattr(dev.instant,"auxiliary",infer)
    op=bridge.bind("demo",["gateway.ai.infer"])
    try:
        assert await op("gateway.ai.infer",{"text":"demo"})=={"text":"yes"}
        with pytest.raises(SheetsMcpError):
            await op("gateway.ai.infer",{"text":"again"})
        assert calls==["demo"]
        assert (await flow.db.one("SELECT calls FROM tool_counts WHERE tool_id='gateway.ai.infer'"))["calls"]==1
    finally:
        service.cancel_signals.pop("turn_demo",None)


@pytest.mark.asyncio
async def test_session_scope_and_public_approval(server,monkeypatch):
    flow=await context(server,"general")
    async def verify(*_):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    item=await flow.handle(ARGS|{"scope":"session"})
    assert item["scope"]=="session"
    fresh=dev.Development(server.gateway,flow.turn,flow.signal)
    assert any(t["tool_id"]==item["tool_id"] and t.get("scope")=="session" for t in (await fresh.handle({"action":"search"}))["tools"])
    assert (await skill_files.load(flow.db,"first"))["revision"]==0
    shared=await fresh.handle(ARGS|{"name":"published"})
    path="/v1/tool-library/shares"
    result=await server.post(path,headers=KEY,params={k:shared[k] for k in ("version","tool_id")})
    assert result.status_code==200,result.text
    row=(await server.get(path,headers=KEY)).json()["items"][0]
    assert not (await server.get(path,headers=OTHER)).json()["items"]
    async def manage(action,key):
        return await server.put(path,headers=key,params={"id":row["id"],"action":action})
    assert (await manage("approve",OTHER)).status_code==403
    assert (await manage("review",KEY)).json()["files"]
    assert (await manage("approve",KEY)).status_code==200
    package=(await manage("import",OTHER)).json()
    assert (await server.post("/v1/skills",headers=OTHER,json=package)).status_code==200
    assert (await manage("remove",KEY)).status_code==200
    assert (await manage("import",OTHER)).status_code==403


@pytest.mark.asyncio
@pytest.mark.parametrize("channel,scope",[("general","turn"),("instant","session"),("service","library")])
async def test_temporary_sdk_preflight_is_offline_and_never_bound(server,monkeypatch,channel,scope):
    from test_vault import candidate
    flow=await context(server,channel)
    if channel=="service":
        flow.bridge=object()
        await flow.db.run("INSERT INTO tool_development_settings VALUES('first',3,0)")
    async def no_approval(*args,**kwargs):
        pytest.fail("offline checks must not request a live grant")
    async def verify(runtime,owner,payload,wheels):
        assert owner=="first" and payload["bridge"] is False
        assert payload["input"]["mocks"]["gateway.network"]=={"live":False}
        assert "password" in payload["input"]["fields"]
        return {"values":[{"ok":True}]}
    monkeypatch.setattr(flow.gateway.approvals,"request",no_approval)
    monkeypatch.setattr(tool_testing,"isolated",verify)
    args=dict(candidate(),action="build",scope=scope,reusable=True)
    assert not (await flow.call(args))[0]
    await flow.handle({"action":"search"})
    ok,raw=await flow.call(args)
    assert ok,raw
    check=json.loads(raw)
    if channel!="service":
        assert check["scope"]==scope and check["verified"] and check["next"]=="run"
        assert check["tool_id"] in flow.handles
        assert not check["linked_channels"]
        assert not (await flow.handle({"action":"proposals"}))["proposals"]
        return
    assert check["status"]=="validated_only" and check["next"]=="submit"
    assert not (check["runnable"] or check["installed"] or check["live"] or check["linked_channels"])
    assert not flow.handles and "tool_id" not in check and "version" not in check
    assert not (await flow.handle({"action":"proposals"}))["proposals"]
    assert (await skill_files.load(flow.db,"first"))["revision"]==0
    for table in ("session_tools","tool_checks","tool_install_receipts"):
        assert not await flow.db.one("SELECT 1 FROM "+table)
    args["tests"][0]["expected"]["ok"]=False
    ok,raw=await flow.call(args)
    assert not ok and json.loads(raw)["error"]=="tool_test_failed" and not flow.handles
    assert json.loads(raw)["detail"]=={"path":"tests[0]","reason":"expected_mismatch",
                                       "executed":False,"tool":"device_check","suite":"declared"}


@pytest.mark.asyncio
async def test_preflight_reports_all_reserved_examples_before_approval(server,monkeypatch):
    from test_vault import candidate
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    async def unexpected(*args,**kwargs):
        pytest.fail("invalid examples must not prompt or run")
    monkeypatch.setattr(flow.gateway.approvals,"request",unexpected)
    monkeypatch.setattr(tool_testing,"isolated",unexpected)
    args=dict(candidate(),action="build",scope="turn")
    args["tests"]=[{"input":{"device":str(i)},"expected":{"ok":True} if i<4 else
                    {"ok":False,"error":"never-echo-this"}} for i in range(9)]
    # A pre-existing invalid fixture must stay discoverable so the owner can repair it.
    legacy=dev.make("first",dict(candidate(),action="build"))
    legacy.entry["tests"]=args["tests"]
    legacy.skill["tools"]={legacy.name:legacy.entry}
    assert list(tool_history.scripts("first",[legacy.skill]))
    with pytest.raises(SheetsMcpError,match="reserved_output_error"):
        await tool_testing.verify(None,"first",legacy)
    for action,scope in [("build","turn"),("submit","library")]:
        ok,raw=await flow.call(dict(args,action=action,scope=scope))
        assert not ok and "never-echo-this" not in raw
        result=json.loads(raw)
        assert result["error"]=="reserved_output_error"
        assert result["detail"]["paths"]==[f"tests[{i}].expected.error" for i in range(4,9)]
        assert ("proposal_id" in result)==(action=="submit")


@pytest.mark.asyncio
async def test_preflight_keeps_operation_restrictions(server):
    from test_vault import candidate
    flow=await context(server,"general")
    await flow.handle({"action":"search"})
    for op,reason in [("gateway.secret","secret_is_local")]:
        args=dict(candidate(),action="build",scope="turn")
        args["operations"].append(op)
        args["mocks"][op]={}
        ok,raw=await flow.call(args)
        assert not ok and json.loads(raw)["error"]=="skill_operation_denied"
        assert json.loads(raw)["detail"]["reason"]==reason
    assert not flow.handles


@pytest.mark.asyncio
async def test_service_developer_requires_mocks_approval_and_binding(server,monkeypatch):
    flow=await context(server,"service")
    calls=[]
    allow=False
    async def question(*args,**kwargs):
        calls.append("approval")
        return allow
    async def verify(runtime,owner,script):
        assert script.entry["mocks"]=={"context":{"sum":4}}
        calls.append("mock")
    async def workflow(self,files,arguments,operations):
        assert self.stamp and operations==["context"] and arguments["entry"]=="add_two"
        calls.append("live")
        return {"sum":4}
    from types import SimpleNamespace
    flow.bridge=SimpleNamespace(bind=lambda skill,ops:ops)
    monkeypatch.setattr(flow.gateway.approvals,"request",question)
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(dev.key_runner.SkillRunner,"workflow",workflow)
    args=ARGS|{"operations":["context"],"source":"def run(job,operation): return operation('context')"}
    await flow.handle({"action":"search"})
    assert not (await flow.call(args))[0]
    args["mocks"]={"context":{"sum":4}}
    assert not (await flow.call(args))[0]
    assert calls==["approval"]
    allow=True
    item=await flow.handle(args)
    assert calls==["approval","approval","mock"]
    result=await flow.handle({"action":"run","arguments":{"n":2},"tool_id":item["tool_id"],"version":item["version"]})
    assert result=={"sum":4} and calls[-1]=="live"


@pytest.mark.asyncio
async def test_initial_validation_lease_across_runtimes(server,monkeypatch):
    from types import SimpleNamespace
    db=server.gateway.db
    script=dev.make("first",ARGS)
    async with db.tx():
        await tool_testing.mark(db,"first",script,"user","pending")
    calls=[]
    async def verify(*args):
        calls.append(1)
        await asyncio.sleep(.05)
    monkeypatch.setattr(tool_testing,"verify",verify)
    await asyncio.gather(*(tool_testing.first_use(SimpleNamespace(db=db,test_locks={}),"first",script)
                           for _ in range(3)))
    assert calls==[1]
    assert not await db.one("SELECT * FROM tool_check_leases")


@pytest.mark.asyncio
@pytest.mark.parametrize("source,target",[("general","instant"),("instant","general")])
async def test_shared_library_migration_discovery_and_manual_unlink(server,monkeypatch,source,target):
    from app import tool_policy as policy
    from test_tool_execution import save
    flow=await context(server,source)
    db=flow.db
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    info=await flow.handle(ARGS)
    tid=info["tool_id"]
    cfg=await policy.settings(db,"first")
    catalog=(await flow.handle({"action":"search"}))["tools"]
    assert next(t for t in catalog if t["tool_id"]==tid)["linked_channels"]==["general","instant"]
    raw=await skill_files.stored_json(db,"first")
    items=policy.linked_scripts("first",raw,cfg,target)
    name,=items
    dispatch=policy.Dispatch(db,"first",target,cfg,[items[name]["spec"]],items)
    assert tid in dispatch.discover and items[name]["spec"] not in dispatch.direct
    called=[]
    async def invoke(alias,arguments):
        called.append(alias)
        return True,"{}"
    ok,result=await dispatch.call("tool_search",{"scope":"on_demand"},invoke)
    assert ok and [t["tool_id"] for t in json.loads(result)["tools"]]==[tid]
    args=dict(tool_id=tid,version=info["version"],arguments={"n":2})
    assert (await dispatch.call("tool_call",args,invoke))[0] and called==[name]
    assert not await db.one("SELECT 1 FROM runner_channels WHERE owner_id='first' AND channel=?",(target,))
    async with db.tx():
        old={tid:{"links":[source],"key":"on_demand"},"skill.unrelated":{"links":[source],"key":"on_demand"}}
        await db.run("UPDATE tool_rules SET rules=? WHERE owner_id='first'",(json.dumps(old),))
        await policy.upgrade_chat_links(db)
        await policy.upgrade_chat_links(db)
    current=await policy.settings(db,"first")
    assert current["revision"]==cfg["revision"]+1
    assert current["rules"][tid]==cfg["rules"][tid]
    assert current["rules"]["skill.unrelated"]==old["skill.unrelated"]
    manual=await save(server,current,{tid:{"links":[source],"key":"on_demand",source:"always"}})
    assert manual.is_success,manual.text
    async with db.tx():
        await policy.upgrade_chat_links(db)
    updated=await policy.settings(db,"first")
    assert updated["revision"]==manual.json()["revision"]
    assert policy.mode(updated,tid,source)=="always"
    assert not policy.linked_scripts("first",raw,updated,target)
    assert not (await dispatch.call("tool_call",args,invoke))[0] and called==[name]


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant", "service"])
async def test_reference_validation_before_diagnostic_or_management(server, channel):
    flow = await context(server, channel)
    for action in ("diagnose", "diagnosis", "history", "usage", "archive", "configure", "export", "repair", "run", "restore"):
        ok, raw = await flow.call({"action": action})
        result = json.loads(raw)
        assert not ok and result["error"] == "invalid_candidate"
        detail = result["detail"]
        assert detail["stage"] == "request_validation" and detail["executed"] is False
        assert detail["missing"][:2] == ["tool_id", "version"]
        assert ("arguments" in detail["missing"]) == (action == "run")
        assert ("target_version" in detail["missing"]) == (action == "restore")
    ok, raw = await flow.call({"action": "diagnose", "tool_id": None, "version": " "})
    assert not ok and json.loads(raw)["detail"]["invalid"] == ["tool_id", "version"]
    assert flow.builds == 0 and not await flow.db.all("SELECT * FROM tool_diagnostics")
    assert (await flow.call({"action": "search"}))[0]
