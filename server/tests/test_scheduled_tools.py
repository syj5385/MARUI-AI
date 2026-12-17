import asyncio
import json
import time
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace

import pytest

from app import schedules,scheduled_tools as direct,tool_testing,tool_history,skill_files
from test_gateway import server,KEY,OTHER,session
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
    assert (await save(server,cfg,{tool["id"]:{"links":["general"]}})).is_success
    instant=(await session(server)).split("/")[-1]
    async with db.tx():
        await db.run("UPDATE sessions SET instant=1 WHERE session_id=?",(instant,))
    spec={"kind":"tool","title":"테스트","at":(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),
          "tool":{"tool_id":tool["id"],"version":tool["version"],"arguments":{"n":3},**options}}
    return path,instant,spec


async def create(server,path,spec):
    r=await server.post(path+"/schedules",headers=KEY,json=spec)
    if r.status_code==409 and r.json()["error"]["code"]=="tool_first_use":
        question=json.loads(r.json()["error"]["message"])
        assert question["schedule"]
        r=await server.post(path+"/schedules",headers=KEY|{"X-Tool-Consent":question["nonce"],"X-Tool-Decision":"auto"},json=spec)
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


@pytest.mark.parametrize("mode",["instant","source","session","failure"])
async def test_delivery(server,monkeypatch,mode):
    path,instant,spec=await prepare(server,monkeypatch,approval="fixed",delivery=mode)
    target=instant if mode=="instant" else path.split("/")[-1]
    if mode=="session":
        target=spec["tool"]["recipient"]=(await session(server)).split("/")[-1]
    key=await create(server,path,spec)
    row=await due(server,key)
    assert row["state"]=="queued" and not row["expires"]
    db=server.gateway.db
    assert not (await server.get(path+"/tool-jobs",headers=KEY)).json()["jobs"]
    done=await finish(server,row)
    assert (await db.one("SELECT count(*) AS n FROM tool_jobs"))["n"]==1
    assert not await db.one("SELECT * FROM turns WHERE codex_turn_id IS NOT NULL")
    messages=await db.all("SELECT * FROM turns WHERE session_id=?",(target,))
    if mode=="failure":
        assert not messages and done["delivery"]=="silent"
    else:
        assert len(messages)==1 and done["delivery"]=="sent"
        assert (await db.one("SELECT data FROM reply_artifacts WHERE turn_id=?",(done["delivery_turn"],)))["data"]==b"ok"
        r=await server.get(BASE+"/messages?sid="+target,headers=KEY)
        assert r.json()["data"][0]["tool_schedule"]["state"]=="completed",r.text
        assert r.json()["data"][0]["message"]["attachments"][0]["purpose"]=="delivery"
    assert (await server.get(BASE+"/runs",headers=KEY)).json()["data"][0]["occurrence"]["version"]==row["version"]


async def test_approval_and_manual(server,monkeypatch):
    path,instant,spec=await prepare(server,monkeypatch)
    spec.update(repeat="daily",limit=2)
    key=await create(server,path,spec)
    db=server.gateway.db
    row=await due(server,key)
    assert row["state"]=="waiting" and row["expires"]==pytest.approx(row["created"]+86400,abs=.001,rel=0)
    endpoint=BASE+"/occurrences/"+row["id"]+"/approve"
    assert (await server.post(endpoint,headers=OTHER)).status_code==409
    assert (await server.post(endpoint,headers=KEY)).status_code==200
    assert (await server.post(endpoint,headers=KEY)).status_code==409
    await schedules.tick(server.gateway)
    before=await db.one("SELECT * FROM schedules WHERE schedule_id=?",(key,))
    for _ in range(2):
        assert (await server.post(path+"/schedules/"+key+"/run",headers=KEY|{"Idempotency-Key":"manual-123"})).is_success
    assert await db.one("SELECT * FROM schedules WHERE schedule_id=?",(key,))==before
    assert len(await db.all("SELECT id FROM scheduled_tool_runs"))==2
    assert len(await db.all("SELECT * FROM tool_jobs"))==1


async def test_last_occurrence_expiration_and_next(server,monkeypatch):
    path,instant,spec=await prepare(server,monkeypatch,hours=48)
    key=await create(server,path,spec|{"repeat":"daily","limit":2})
    db=server.gateway.db
    a=await due(server,key)
    b=await due(server,key)
    assert a["id"]!=b["id"]
    assert (await db.one("SELECT state FROM scheduled_tool_runs WHERE id=?",(a["id"],)))["state"]=="expired"
    assert (await db.one("SELECT next_run_at FROM schedules WHERE schedule_id=?",(key,)))["next_run_at"] is None
    async with db.tx():
        await db.run("UPDATE scheduled_tool_runs SET expires=? WHERE id=?",(time.time(),b["id"]))
    res=await server.post(BASE+"/occurrences/"+b["id"]+"/approve",headers=KEY)
    assert res.status_code==409
    await schedules.tick(server.gateway)
    assert not await db.one("SELECT * FROM scheduled_tool_runs WHERE state='waiting'")
    assert not await db.one("SELECT * FROM tool_jobs")


async def test_delivery_retry_never_repeats_job(server,monkeypatch):
    path,instant,spec=await prepare(server,monkeypatch,approval="scope")
    row=await due(server,await create(server,path,spec))
    db=server.gateway.db
    async with db.tx():
        await db.run("DELETE FROM sessions WHERE session_id=?",(instant,))
    done=await finish(server,row)
    assert done["delivery"]=="failed"
    route=BASE+"/occurrences/"+row["id"]+"/deliver?target="+path.split("/")[-1]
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
    assert (await server.post(BASE+"/occurrences/"+row["id"]+"/approve",headers=KEY)).status_code==409
    assert not await db.one("SELECT * FROM tool_jobs")


async def test_chat_tool_registration(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    async def classify(service,turn,data,**kw):
        assert json.loads(data)["direct_tools"][0]["name"]=="echo"
        return json.dumps({"action":"create","spec":spec})
    monkeypatch.setattr(schedules.instant,"auxiliary",classify)
    result=await server.post(path+"/schedules/command",headers=KEY,json={"text":"도구 직접 실행으로 등록"})
    assert result.is_success,result.text
    assert (await server.get(path+"/schedules",headers=KEY)).json()["data"][0]["kind"]=="tool"


async def test_restart_approval_busy_and_same_card(server,monkeypatch):
    from app.store import Store
    path,_,spec=await prepare(server,monkeypatch,delivery="source")
    key=await create(server,path,spec)
    db=server.gateway.db
    row=await due(server,key)
    reopened=Store(db.path)
    await reopened.open()
    try:
        async with reopened.tx():
            recovered=await direct.get_owned(reopened,"first",row["id"])
            assert recovered["state"]=="waiting" and recovered["expires"]==row["expires"]
            assert await direct.decide(reopened,"first",row["id"],"approve")
    finally:
        await reopened.close()
    await schedules.tick(server.gateway)
    queued=await direct.get_owned(db,"first",row["id"])
    assert queued["state"]=="queued"
    done=await finish(server,queued)
    assert done["delivery_turn"]==row["approval_turn"]
    assert await direct.can_notify(db,"first",done["delivery_turn"],row["session_id"])
    assert len(await db.all("SELECT * FROM turns"))==1
    async with db.tx():
        await db.run("UPDATE runner_channels SET connected=0 WHERE owner_id='first'")
        assert not await direct.can_notify(db,"first",done["delivery_turn"],row["session_id"])


async def test_busy_expiry_and_reject(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    db=server.gateway.db
    key=await create(server,path,spec|{"repeat":"daily"})
    one=await due(server,key)
    assert (await server.post(BASE+"/occurrences/"+one["id"]+"/reject",headers=KEY)).is_success
    async with db.tx():
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at)
                        VALUES('running',?,'running','busy','null',?)""",(one["session_id"],time.time()))
    two=await due(server,key)
    assert two["state"]=="waiting"
    async with db.tx():
        await direct.expire(db,two["expires"])
        assert not await direct.decide(db,"first",two["id"],"approve")
        assert not await db.one("SELECT * FROM tool_jobs")


@pytest.mark.parametrize("policy,updates,expected",[("fixed",False,"failed"),("scope",False,"waiting"),
                                                     ("scope",True,"ready"),("always",False,"waiting")])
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
    if expected=="waiting":
        assert (await server.post(BASE+"/occurrences/"+row["id"]+"/approve",headers=KEY)).is_success
    await direct.advance(server.gateway,files=True)
    job=await db.one("SELECT * FROM tool_jobs")
    assert json.loads(db.key_cipher.decrypt(job["payload"]))=={"n":3,"attachment":"changed"}


async def test_verified_upgrade_next_run_only(server,monkeypatch):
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
        assert await direct.decide(db,"first",first["id"],"approve")
    await schedules.tick(server.gateway)
    assert (await db.one("SELECT version FROM tool_jobs"))["version"]==first["version"]
    second=await due(server,key)
    assert second["upgraded"] and second["version"]==script.version!=first["version"]


async def test_managed_restricted_and_same_target(server,monkeypatch):
    path,instant,spec=await prepare(server,monkeypatch,approval="fixed")
    db=server.gateway.db
    sid=path.split("/")[-1]
    async with db.tx():
        item=tool_history.target("first",await skill_files.load(db,"first"),spec["tool"]["tool_id"])
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,session_id,
                ubuntu_runner,created_at,updated_at) VALUES('rid','first','notes','test',?,1,0,0)""",(sid,))
        await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES('rid',?)",
                     (json.dumps([item.skill["id"]]),))
        await db.run("UPDATE sessions SET managed_service_id='rid' WHERE session_id=?",(sid,))
    assert (await server.post(path+"/schedules",headers=KEY,json=spec)).status_code==422
    spec["tool"]["delivery"]="source"
    row=await due(server,await create(server,path,spec))
    assert row["state"]=="queued" and row["channel"]=="service:rid"
    async with db.tx():
        await db.run("UPDATE managed_service_profiles SET skill_ids='[]' WHERE registration_id='rid'")
    done=await finish(server,row)
    assert done["delivery"]=="failed" and not await db.one("SELECT * FROM turns")
    assert (await server.post(BASE+"/occurrences/"+row["id"]+"/deliver?target="+instant,headers=KEY)).status_code==409


async def test_unknown_outcome_no_replay_and_prune(server,monkeypatch):
    path,instant,spec=await prepare(server,monkeypatch,approval="fixed",delivery="failure")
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
        assert await db.one("SELECT * FROM turns WHERE session_id=?",(instant,))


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
    manifest=next(f for f in files if f["path"]=="scripts.json")
    data=json.loads(manifest["content"])
    data["echo"]["operations"]=[op]
    manifest["content"]=json.dumps(data)
    manifest.pop("sha256",None)
    code=next(f for f in files if f["path"].endswith(".py"))
    code["content"]="def run(job,operation): return {'total':job['arguments']['n']}"
    code.pop("sha256",None)
    response=await server.put("/v1/skills",headers=KEY,json=catalog)
    assert response.is_success,response.text
    sid=path.split("/")[-1]
    choices=await direct.choices(db,"first",sid)
    assert choices[0]["operations"]==[op]
    spec["tool"]["version"]=choices[0]["version"]
    if op=="gateway.state.get":
        with pytest.raises(ValueError):
            await direct.resolve(db,"first",sid,direct.Direct(**dict(spec["tool"],delivery="instant")))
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
    assert row and row["state"]==("queued" if mode=="auto" else "waiting"),row
    assert await db.one("SELECT 1 FROM vault_runs WHERE id=?",(row["id"],))
    await modify(db,"first","delete",item=item["item"],confirm=True)
    if mode!="auto":
        assert (await db.one("SELECT state FROM scheduled_tool_runs WHERE id=?",(row["id"],)))["state"]=="cancelled"
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(second,)))["status"]=="paused"
    await modify(db,"first","bind",**grant,label="new",values={"username":"dummy2","password":"new-pass"},schedules=[second])
    assert (await db.one("SELECT status FROM schedules WHERE schedule_id=?",(second,)))["status"]=="active"
