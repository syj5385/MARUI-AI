import asyncio
import json
import time
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace

import pytest

from app import schedules,scheduled_tools as direct,tool_testing,tool_history,skill_files
from test_gateway import inbox_details,server,KEY,OTHER,session
from test_tool_execution import setup,save

BASE=schedules.BASE
pytestmark=pytest.mark.asyncio


@pytest.fixture(autouse=True)
def manual_queue(server):
    runtime=server.gateway.db.tool_runtime
    # Drive each scheduler tick explicitly, without a Docker socket or a background worker.
    original=runtime.loop
    runtime.loop=SimpleNamespace(done=lambda:False)
    try:
        yield
    finally:
        runtime.loop=original


async def prepare(server,monkeypatch,**options):
    gateway=server.gateway
    db=gateway.db
    path,tool,cfg=await setup(server)
    # The library registration receipt is independent of the scheduled run below.
    receipt, = (await server.get(BASE+"/inbox",headers=KEY)).json()["data"]
    assert receipt["title"] == "도구 관리"
    assert (await server.post(BASE+"/inbox", headers=KEY,
            json={"action":"delete","ids":[receipt["turn_id"]],"confirm":True})).is_success
    assert (await save(server,cfg,{tool["id"]:{"links":["general"]}})).is_success
    unrelated=(await session(server)).split("/")[-1]
    spec={"kind":"tool","title":"테스트","at":(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),
          "tool":{"tool_id":tool["id"],"version":tool["version"],"arguments":{"n":3},**options}}
    return path,unrelated,spec


async def create(server,path,spec):
    r=await server.post(path+"/schedules",headers=KEY,json=spec)
    assert r.status_code==200,r.text
    return r.json()["schedule_id"]


async def due(server,key):
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?",(time.time()-1,key))
    await schedules.tick(server.gateway)
    return await db.one("SELECT * FROM scheduled_tool_runs WHERE schedule_id=? ORDER BY created DESC LIMIT 1",(key,))


async def finish(server,row):
    db=server.gateway.db
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    assert job and job["priority"] in (1,2)
    await db.tool_runtime.finish(job,"completed",{"total":3,"_attachments":[{"name":"done.txt","content":"ok","purpose":"delivery"}]})
    await schedules.tick(server.gateway)
    await schedules.tick(server.gateway)
    return await db.one("SELECT * FROM scheduled_tool_runs WHERE id=?",(row["id"],))


@pytest.mark.parametrize("mode",["inbox","source","session","failure"])
async def test_delivery(server,monkeypatch,mode):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed",delivery=mode)
    target=unrelated
    if mode=="session":
        spec["tool"]["recipient"]=(await session(server)).split("/")[-1]
    key=await create(server,path,spec)
    row=await due(server,key)
    assert row["state"]=="queued" and not row["expires"]
    db=server.gateway.db
    assert not (await server.get(path+"/tool-jobs",headers=KEY)).json()["jobs"]
    done=await finish(server,row)
    assert (await db.one("SELECT count(*) AS n FROM tool_jobs"))["n"]==1
    assert not await db.one("SELECT * FROM turns WHERE codex_turn_id IS NOT NULL")
    assert not await db.one("SELECT 1 FROM turns WHERE session_id=?",(unrelated,))
    assert done["delivery"]=="sent" and done["target"]!=unrelated
    msg,=await inbox_details(server)
    assert msg["tool_schedule"]["state"]=="completed"
    assert msg["schedule_result"]=={"source_session_id":path.split("/")[-1]}
    file,=msg["message"]["attachments"]
    assert file["purpose"]=="delivery" and (await server.get(file["url"],headers=KEY)).content==b"ok"
    assert (await server.get(BASE+"/runs",headers=KEY)).json()["data"][0]["occurrence"]["version"]==row["version"]


async def test_approval_and_manual(server,monkeypatch):
    path,unrelated,spec=await prepare(server,monkeypatch)
    spec.update(repeat="daily",limit=2)
    key=await create(server,path,spec)
    db=server.gateway.db
    row=await due(server,key)
    assert row["state"]=="queued" and not row["expires"] and not row["approval_turn"]
    assert not await db.all("SELECT * FROM automation_messages WHERE kind='tool_approval'")
    endpoint=BASE+"/occurrences/"+row["id"]+"/approve"
    for headers in (KEY,OTHER):
        assert (await server.post(endpoint,headers=headers)).status_code==404
    before=await db.one("SELECT * FROM schedules WHERE schedule_id=?",(key,))
    for _ in range(2):
        assert (await server.post(path+"/schedules/"+key+"/run",headers=KEY|{"Idempotency-Key":"manual-123"})).is_success
    assert await db.one("SELECT * FROM schedules WHERE schedule_id=?",(key,))==before
    assert len(await db.all("SELECT id FROM scheduled_tool_runs"))==2
    assert len(await db.all("SELECT * FROM tool_jobs"))==1


async def test_existing_definition_runs_automatically(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    key=await create(server,path,spec|{"repeat":"daily","limit":2})
    db=server.gateway.db
    async with db.tx():
        await db.run("""UPDATE schedules SET spec=json_set(spec,'$.tool.approval','always','$.tool.hours',24)
                        WHERE schedule_id=?""",(key,))
    item=(await server.get(path+"/schedules",headers=KEY)).json()["data"][0]
    assert not {"approval","hours"}.intersection(item["tool"])
    a=await due(server,key)
    await finish(server,a)
    b=await due(server,key)
    assert a["id"]!=b["id"] and a["state"]==b["state"]=="queued"
    assert (await db.one("SELECT next_run_at FROM schedules WHERE schedule_id=?",(key,)))["next_run_at"] is None
    assert not await db.one("SELECT * FROM scheduled_tool_runs WHERE state='waiting'")


async def test_delivery_survives_deleted_destination(server,monkeypatch):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed")
    db=server.gateway.db
    async with db.tx():
        await db.run("DELETE FROM sessions WHERE session_id=?",(unrelated,))
    key=await create(server,path,spec)
    async with db.tx():
        await db.run("""UPDATE schedules SET spec=json_set(spec,'$.tool.delivery','failure','$.target',session_id)
                        WHERE schedule_id=?""",(key,))
    row=await due(server,key)
    assert (await finish(server,row))["delivery"]=="sent"
    assert len(await inbox_details(server))==1
    target=(await server.post("/v1/sessions",json={},headers=KEY)).json()["session_id"]
    for _ in range(2):
        await schedules.tick(server.gateway)
    inbox=(await server.get(BASE+"/messages?sid="+target,headers=KEY)).json()["data"]
    assert not any(item.get("schedule_result") for item in inbox)
    card,=await inbox_details(server)
    assert card["schedule_result"]["source_session_id"]==path.split("/")[-1]
    assert len(await db.all("SELECT * FROM tool_jobs"))==1


async def test_delivery_retry_never_repeats_job(server,monkeypatch):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="scope")
    row=await due(server,await create(server,path,spec))
    db=server.gateway.db
    with monkeypatch.context() as patch:
        async def unavailable(*args, **kwargs):
            raise ValueError("inbox unavailable")
        patch.setattr(direct,"deliver",unavailable)
        done=await finish(server,row)
    assert done["delivery"]=="failed" and not await db.one("SELECT 1 FROM turns")
    route=BASE+"/occurrences/"+row["id"]+"/deliver"
    assert (await server.post(route+"?target="+path.split("/")[-1],headers=KEY)).status_code==409
    assert (await server.post(route,headers=OTHER)).status_code==409
    assert (await server.post(route,headers=KEY)).status_code==200
    assert (await server.post(route,headers=KEY)).status_code==409
    assert len(await db.all("SELECT * FROM tool_jobs"))==len(await db.all("SELECT * FROM turns"))==1


async def test_reject_invalid_or_revoked(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    for override in [{"arguments":{"n":15}},{"arguments":{"n":2,"api_key":"no"}},
                     {"version":"0"*64},{"delivery":"session","recipient":"another"}]:
        result=await server.post(path+"/schedules",headers=KEY,json=spec|{"tool":spec["tool"]|override})
        assert result.status_code==422
    row=await due(server,await create(server,path,spec))
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE runner_channels SET connected=0 WHERE owner_id='first'")
    assert row["state"]=="queued"
    await schedules.tick(server.gateway)
    assert await db.one("SELECT * FROM tool_jobs")


async def test_chat_tool_registration(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    async def classify(service,turn,data,**kw):
        assert json.loads(data)["direct_tools"][0]["name"]=="echo"
        return json.dumps({"action":"create","spec":dict(spec,notify=True)})
    monkeypatch.setattr(schedules.auxiliary,"auxiliary",classify)
    result=await server.post(path+"/schedules/command",headers=KEY,json={"text":"도구 직접 실행으로 등록"})
    assert result.is_success,result.text
    assert (await server.get(path+"/schedules",headers=KEY)).json()["data"][0]["kind"]=="tool"


@pytest.mark.parametrize("expired",[True,False])
async def test_legacy_wait_on_restart(server,monkeypatch,expired):
    from app.store import Store
    path,_,spec=await prepare(server,monkeypatch,approval="always")
    key=await create(server,path,spec)
    db=server.gateway.db
    assert (await server.post(path+"/schedules/"+key+"/run",headers=KEY)).is_success
    async with db.tx():
        row=await db.one("SELECT * FROM scheduled_tool_runs WHERE schedule_id=?",(key,))
        assert row["state"]=="ready"
        tid=await direct.note(db,row["session_id"],"tool_approval","legacy",time.time())
        await db.run("UPDATE scheduled_tool_runs SET state='waiting',approval_turn=?,expires=? WHERE id=?",
                     (tid,time.time()+(-30 if expired else 60),row["id"]))
    reopened=Store(db.path)
    await reopened.open()
    try:
        async with reopened.tx():
            await direct.expire(reopened,time.time())
            await direct.resume_legacy(reopened)
    finally:
        await reopened.close()
    await schedules.tick(server.gateway)
    await schedules.tick(server.gateway)
    queued=await direct.get_owned(db,"first",row["id"])
    assert queued["state"]==("expired" if expired else "queued")
    assert len(await db.all("SELECT * FROM tool_jobs"))==int(not expired)
    assert not await direct.can_notify(db,"first",tid,row["session_id"])
    if not expired:
        done=await finish(server,queued)
        assert done["delivery_turn"]!=tid and done["target"]!=row["session_id"]
        assert await direct.can_notify(db,"first",done["delivery_turn"],done["target"])
        receipt, = (await server.get(path+"/history",headers=KEY)).json()["data"]
        assert "total" not in receipt["message"]["content"]


@pytest.mark.parametrize("policy,updates,expected",[("fixed",False,"failed"),("scope",False,"failed"),
                                                     ("scope",True,"ready"),("always",False,"failed"),("always",True,"ready")])
async def test_file_schedule(server,tmp_path,monkeypatch,policy,updates,expected):
    from test_runner_files import setup as files
    root,call,listing=await files(server,tmp_path,monkeypatch)
    path,_,spec=await prepare(server,monkeypatch,approval=policy)
    (root/"hello").write_text("old")
    ref=(await listing())["hello"]
    spec["tool"]["file"]={"field":"attachment","path":ref["path"],"token":ref["token"],"allow_updates":updates}
    key=await create(server,path,spec|{"repeat":"daily"})
    inspect=await call("inspect",item=ref)
    assert inspect["schedules"]==["테스트"]
    await call("trash",409,item=ref,tree=inspect["tree"])
    (root/"hello").write_text("changed")
    assert (await server.post(path+"/schedules",headers=KEY,json=spec)).status_code==422
    db=server.gateway.db
    row=await due(server,key)
    await direct.advance(server.gateway,files=True)
    row=await direct.get_owned(db,"first",row["id"])
    assert row["state"]==expected,row
    if expected=="failed":
        assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(key,)))["status"]=="paused"
        return
    await direct.advance(server.gateway,files=True)
    job=await db.one("SELECT * FROM tool_jobs")
    assert json.loads(db.key_cipher.decrypt(job["payload"]))=={"n":3,"attachment":"changed"}


async def test_verified_upgrade_keeps_existing_schedule_pinned(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    db=server.gateway.db
    key=await create(server,path,spec|{"repeat":"daily"})
    first=await due(server,key)
    async with db.tx():
        cat=await skill_files.load(db,"first")
        demo=next(s for s in cat["skills"] if s["name"]=="Demo")
        next(f for f in demo["files"] if f["path"]=="scripts/demo.py")["content"]+="\n# v2"
        await skill_files.save(db,"first",cat["revision"]+1,cat["skills"])
        await tool_history.record(db,"first",cat["revision"]+1,cat["skills"],"test")
        script=tool_history.target("first",cat,spec["tool"]["tool_id"])
        await tool_testing.mark(db,"first",script,"user","verified")
        assert first["state"]=="queued"
    await schedules.tick(server.gateway)
    assert (await db.one("SELECT version FROM tool_jobs"))["version"]==first["version"]
    second=await due(server,key)
    assert not second["upgraded"] and second["version"]==first["version"]!=script.version


@pytest.mark.parametrize("revoke",[True,False])
async def test_managed_tool_delivery_requires_original_access(server,monkeypatch,revoke):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed")
    db=server.gateway.db
    sid=path.split("/")[-1]
    async with db.tx():
        item=tool_history.target("first",await skill_files.load(db,"first"),spec["tool"]["tool_id"])
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,session_id,
                ubuntu_runner,created_at,updated_at) VALUES('rid','first','notes','test',?,1,0,0)""",(sid,))
        await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES('rid',?)",
                     (json.dumps([item.skill["id"]]),))
        await db.run("UPDATE sessions SET managed_service_id='rid' WHERE session_id=?",(sid,))
    row=await due(server,await create(server,path,spec))
    assert row["state"]=="queued" and row["channel"]=="service:rid"
    if not revoke:
        done=await finish(server,row)
        assert done["delivery"]=="sent" and done["target"]!=unrelated
        assert not await db.one("SELECT * FROM turns WHERE session_id=?",(sid,))
        return
    async with db.tx():
        await db.run("UPDATE managed_service_profiles SET skill_ids='[]' WHERE registration_id='rid'")
    done=await finish(server,row)
    assert done["delivery"]=="failed" and not await db.one("SELECT * FROM turns")
    assert (await server.post(BASE+"/occurrences/"+row["id"]+"/deliver?target="+unrelated,headers=KEY)).status_code==409


async def test_unknown_outcome_no_replay_and_prune(server,monkeypatch):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed",delivery="failure")
    db=server.gateway.db
    row=await due(server,await create(server,path,spec))
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    await db.tool_runtime.finish(job,"failed",error="execution_unknown")
    await asyncio.gather(schedules.tick(server.gateway),schedules.tick(server.gateway))
    done=await direct.get_owned(db,"first",row["id"])
    assert done["state"]=="unknown" and done["delivery"]=="sent"
    assert len(await db.all("SELECT * FROM tool_jobs"))==len(await db.all("SELECT * FROM turns"))==1
    async with db.tx():
        await direct.prune(db,done["finished"]+7*86400)
        assert await direct.get_owned(db,"first",row["id"])
        await direct.prune(db,done["finished"]+14*86400+1)
        assert not await direct.get_owned(db,"first",row["id"])
        assert not await db.one("SELECT * FROM automation_runs")
        assert not await db.one("SELECT * FROM turns WHERE session_id=?",(unrelated,))
    card, = await inbox_details(server)
    assert card["schedule_result"]["source_session_id"] == path.split("/")[-1]
    assert "tool_schedule" not in card


async def test_duplicate_due_and_early_validation_failure(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch,approval="fixed")
    key=await create(server,path,spec|{"repeat":"daily","limit":3})
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?",(time.time()-1,key))
    await asyncio.gather(schedules.tick(server.gateway),schedules.tick(server.gateway))
    assert len(await db.all("SELECT * FROM scheduled_tool_runs"))==1
    jobs=await db.all("SELECT * FROM tool_jobs")
    assert len(jobs)==1
    await db.tool_runtime.finish(jobs[0],"failed",error="tool_test_failed")
    await schedules.tick(server.gateway)
    schedule=await db.one("SELECT * FROM schedules WHERE schedule_id=?",(key,))
    assert schedule["remaining"]==2 and schedule["status"]=="paused"


@pytest.mark.parametrize("op",["gateway.runtime","gateway.state.get","gateway.network","gateway.ai.infer","gateway.state.put"])
async def test_sdk_schedule_policy(server,monkeypatch,op):
    from app.sheets_mcp_client import SheetsMcpError
    path,_,spec=await prepare(server,monkeypatch,approval="fixed",delivery="source")
    db=server.gateway.db
    catalog=await skill_files.load(db,"first")
    files=catalog["skills"][0]["files"]
    catalog["skills"][0]["tools"]["echo"]["operations"]=[op]
    code=next(f for f in files if f["path"].endswith(".py"))
    code["content"]="def run(job,operation): return {'total':job['arguments']['n']}"
    code.pop("sha256",None)
    response=await server.put("/v1/skills",headers=KEY,json=catalog)
    assert response.is_success,response.text
    sid=path.split("/")[-1]
    choices=await direct.choices(db,"first",sid)
    assert choices[0]["operations"]==[op]
    spec["tool"]["version"]=choices[0]["version"]
    key=await create(server,path,spec)
    row=await due(server,key)
    assert row["state"]=="queued",row
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    assert job["bridge"]
    bound=db.tool_runtime.callbacks[row["job_id"]]
    if op=="gateway.runtime":
        assert not (await bound(op,{}))["network"]
    with pytest.raises(SheetsMcpError):
        await bound("gateway.http",{})
    await finish(server,row)

@pytest.mark.parametrize("mode",["auto","ask","conditional"])
async def test_direct_credentials(server,mode):
    from test_tool_extensions import install_secret,context
    from test_vault import modify
    flow=await context(server,"general")
    db=flow.db
    args=await install_secret(server)
    path="/v1/sessions/"+flow.turn["session_id"]
    spec={"kind":"tool","title":"Direct","at":(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),
          "tool":{"tool_id":args["tool_id"],"version":args["version"],"arguments":{"device":"device"},
                  "delivery":"source","approval":"fixed"}}
    assert not (await server.post(path+"/schedules",headers=KEY,json=spec)).is_success
    grant=dict(args,scope="chat",mode=mode,conditions={"field":"device","equals":"other"})
    item=await modify(db,"first","bind",**grant,label="test",values={"username":"dummy","password":"dummy-pass"})
    key=await create(server,path,spec)
    second=await create(server,path,spec)
    row=await due(server,key)
    assert row and row["state"]=="queued" and not row["approval_turn"],row
    assert await db.one("SELECT 1 FROM vault_runs WHERE id=?",(row["id"],))
    await modify(db,"first","delete",item=item["item"],confirm=True)
    assert not await db.one("SELECT 1 FROM scheduled_tool_runs WHERE state='waiting'")
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(second,)))["status"]=="paused"
    await modify(db,"first","bind",**grant,label="new",values={"username":"dummy2","password":"new-pass"},schedules=[second])
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(second,)))["status"]=="active"


async def test_vault_target_move_holds_prior_schedule(server):
    from test_tool_extensions import install_secret,context
    from test_vault import modify, vault
    flow=await context(server,"general")
    db=flow.db
    args=await install_secret(server)
    path="/v1/sessions/"+flow.turn["session_id"]
    spec={"kind":"tool","title":"Direct","at":(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),
          "tool":{"tool_id":args["tool_id"],"version":args["version"],"arguments":{"device":"device"},
                  "delivery":"source","approval":"fixed"}}
    grant=dict(args,scope="chat",mode="ask")
    item=await modify(db,"first","bind",**grant,label="test",values={"username":"dummy","password":"dummy-pass"})
    sid=await create(server,path,spec)
    data=await vault.catalog(db,"first")
    revision=data["links"][0]["revision"]
    await modify(db,"first","bind",**dict(grant,target="new",mode="auto"),item=item["item"],edit_link=revision,confirm=True)
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(sid,)))["status"]=="paused"
    data=await vault.catalog(db,"first")
    assert data["schedules"][0]["blocked"] and data["schedules"][0]["target"]=="device"
    assert data["links"][0]["target"]=="new" and data["links"][0]["mode"]=="auto"

async def test_schedule_cannot_override_explicit_denial(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    key=await create(server,path,spec|{"repeat":"daily"})
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='conditional' WHERE owner_id='first'")
        await db.run("INSERT OR REPLACE INTO workspace_permissions VALUES('first',?)",
                     ("```marui-approval\ndeny isolated_tool /echo\n```",))
    assert (await server.post(path+"/schedules",headers=KEY,json=spec)).status_code==422
    assert not await due(server,key)
    assert not await db.one("SELECT 1 FROM tool_jobs")
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(key,)))["status"]=="paused"


async def test_automatic_confirmation_never_supplies_unknown_input(server,monkeypatch):
    from app import job_operations
    from app.sheets_mcp_client import SheetsMcpError
    path,_,spec=await prepare(server,monkeypatch)
    row=await due(server,await create(server,path,spec))
    db=server.gateway.db
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    args={"question":"continue?"}
    assert await job_operations.ask(db.tool_runtime,job,args)=={"approved":True}
    for extra in [{"choices":["one","two"]},{"fields":[{"id":"device","label":"device"}]}]:
        with pytest.raises(SheetsMcpError):
            await job_operations.ask(db.tool_runtime,job,args|extra)
    assert not db.tool_runtime.questions


@pytest.mark.parametrize("operation",["close","delete"])
async def test_standalone_tool_runs_after_ending_chat(server,monkeypatch,operation):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed")
    spec.update(repeat="daily")
    key=await create(server,path,spec)
    response=await (server.post(path+"/close",headers=KEY) if operation=="close" else server.delete(path,headers=KEY))
    assert response.is_success,response.text
    row=await due(server,key)
    assert row["state"]=="queued" and row["session_id"]!=path.split("/")[-1]
    done=await finish(server,row)
    assert done["delivery"]=="sent"
    msg,=await inbox_details(server)
    url=msg["message"]["attachments"][0]["url"]
    assert (await server.get(url,headers=KEY)).content==b"ok"
    assert (await server.get(url,headers=OTHER)).status_code==404
    assert (await server.delete("/v1/sessions/"+unrelated,headers=KEY)).is_success
    assert (await server.get(url,headers=KEY)).content==b"ok"
    assert (await server.post(BASE+"/inbox",headers=KEY,json={"ids":[msg["turn_id"]],"action":"delete","confirm":True})).is_success
    assert (await server.get(url,headers=KEY)).status_code==404
    assert await server.gateway.db.one("SELECT 1 FROM schedules WHERE schedule_id=? AND status='active'",(key,))
