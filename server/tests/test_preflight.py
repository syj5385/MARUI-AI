"""DBs and app-servers in this file are local fixtures, never user services."""
import asyncio
import json
import pytest

from app import instant, schedules, preflight
from app.backend import BackendError, Connection, Codex
from app.keys import rotate
from test_gateway import KEY, OTHER, server

pytestmark = pytest.mark.asyncio
CREATE = {"action":"create","spec":{"title":"물", "kind":"message","content":"물","delay_seconds":600}}


async def setup(server, channel, state="deferred", key=KEY):
    path = "/v1/sessions" + ("/instant" if channel == "instant" else "")
    sid = (await server.post(path, headers=key, json={})).json()["session_id"]
    db = server.gateway.db
    owner = "first" if key == KEY else "second"
    async with db.tx():
        await db.run("INSERT OR REPLACE INTO workspace_setup(owner_id,state,session_id) VALUES(?,?,?)",
                     (owner, state, sid))
    return "/v1/sessions/" + sid


@pytest.mark.parametrize("channel", ["general", "instant"])
@pytest.mark.parametrize("action", ["resume", "create", "cancel", "change", "rotate", "bad_json", "reset", "abort"])
async def test_decisions_overlap_but_changes_wait(server, monkeypatch, channel, action):
    path = await setup(server, channel)
    db = server.gateway.db
    arrived, proceed = asyncio.Event(), asyncio.Event()
    finished = asyncio.Event()
    seen = []
    async def model(service, turn, text, *, instructions):
        data = json.loads(text)
        if 'active' in data:
            await arrived.wait()
            await proceed.wait()
            if action in ("resume", "abort"):
                return json.dumps({"action":"resume", "evidence":data["request"]})
            return '{"action":"none"}'
        if "schedules" not in data:
            return '{"reset_context":false}'
        seen.append(data["documents"]["USER.md"])
        arrived.set()
        if action == "abort":
            try:
                await asyncio.Future()
            finally:
                finished.set()
        if action == "bad_json":
            return "oops"
        if action == "reset":
            return '{"action":"none","reset_context":true}'
        if len(seen)>1 and action=="change":
            return '{"action":"none"}'
        return json.dumps(CREATE)
    monkeypatch.setattr(instant, "auxiliary", model)
    response = await server.post(path+"/chat", headers=KEY, json={"message":"first setup","async":True})
    tid = response.json()["turn_id"]
    status = path + "/turns/" + tid
    await asyncio.wait_for(arrived.wait(), 3)
    try:
        assert not await db.one("SELECT 1 FROM schedules")
        assert not await db.one("SELECT 1 FROM document_resets")
        if action == "cancel":
            await server.post(status+"/cancel",headers=KEY)
        if action == "change":
            db.general_context.write_markdown("first","USER.md",seen[0]+"\nchanged")
        if action == "rotate":
            async with db.tx():
                await rotate(db,"first")
    finally:
        proceed.set()
    async with asyncio.timeout(5):
        while tid in server.gateway.running:
            await asyncio.sleep(.01)
    row=await db.one("SELECT status,context_event FROM turns WHERE turn_id=?",(tid,))
    assert row["status"] == ("cancelled" if action=="cancel" else "completed")
    assert len(await db.all("SELECT * FROM schedules")) == int(action=="create")
    assert bool(row["context_event"]) == (channel=="instant" and action=="reset")
    assert (await db.one("SELECT state FROM workspace_setup"))["state"] == (
        "active" if action in ("resume","abort") else "deferred")
    if action=="change":
        assert len(seen)==2 and seen[-1].endswith("changed")
    if action=="abort":
        assert finished.is_set()


@pytest.mark.parametrize("channel",["general","instant"])
async def test_no_preview_when_disabled_or_finished(server,monkeypatch,channel):
    path=await setup(server,channel)
    calls=[]
    async def model(service,turn,text,*,instructions):
        data=json.loads(text)
        calls.append("setup" if "active" in data else "schedule" if "schedules" in data else "other")
        return '{"action":"none","reset_context":false}'
    monkeypatch.setattr(instant,"auxiliary",model)
    for enabled in (False,True):
        if enabled:
            async with server.gateway.db.tx():
                await server.gateway.db.run("UPDATE workspace_setup SET state='done'")
        assert (await server.put(schedules.BASE+"/settings",headers=KEY,json={"chat":enabled})).is_success
        calls.clear()
        answer=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        assert answer.is_success
        assert calls == (["schedule"] if enabled else ["setup"])
        assert not answer.json()["metrics"].get("parallel")


@pytest.mark.parametrize("channel",["general","instant"])
async def test_process_reuse_never_reuses_a_thread(server,monkeypatch,channel):
    path=await setup(server,channel)
    s=server.gateway
    # Isolate reuse from the intentional second classification across a minute boundary.
    clock=schedules.datetime
    fixed=clock.now(schedules.KST)
    class SameMinute(clock):
        @classmethod
        def now(cls,tz=None):
            return fixed.astimezone(tz)
    monkeypatch.setattr(schedules,"datetime",SameMinute)
    sessions=[]
    original=Connection.call
    async def record(conn,method,params=None):
        result=await original(conn,method,params)
        if method=="thread/start" and params.get("ephemeral") and not params.get("dynamicTools"):
            sessions.append((conn,result["thread"]["id"]))
        return result
    monkeypatch.setattr(Connection,"call",record)
    for repeat in (False, True):
        response=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        assert response.is_success
        metrics=response.json()["metrics"]
        assert metrics["parallel"] and metrics["pre_submit_ms"] >= metrics["main_prepare_ms"]
        assert metrics["setup_reused"] is repeat and metrics["schedule_reused"] is repeat
        assert s.classifiers.active==0
    assert len(set(x[0] for x in sessions))==2 and len(set(x[1] for x in sessions))>=4
    assert all(not c.listeners and not c.tool_handlers and not c.pending for c,_ in sessions)
    other=await setup(server,channel,key=OTHER)
    assert (await server.post(other+"/chat",headers=OTHER,json={"message":"ping"})).is_success
    assert len(set(x[0] for x in sessions))==4
    async with s.db.tx():
        token=await rotate(s.db,"first")
    response=await server.post(path+"/chat",headers={"Authorization":"Bearer "+token},json={"message":"ping"})
    assert response.is_success and not response.json()["metrics"]["setup_reused"]
    assert len(set(x[0] for x in sessions))==6


@pytest.mark.parametrize("failure",["isolation","release","cancel","disconnect","revoked"])
async def test_discard_unsafe_worker(server,monkeypatch,failure):
    path=await setup(server,"general")
    s=server.gateway
    turn=dict(owner_id="first",session_id=path.split("/")[-1],backend="codex",model="test",
              turn_id="fixture",reasoning_effort=None)
    signal=s.cancel_signals["fixture"]=asyncio.Event()
    async def invoke():
        return await preflight.classify(s,turn,"schedule",'{"request":"ping"}',schedules.INSTRUCTIONS)
    await invoke()
    key=("first","schedule")
    original=s.classifiers.idle[key][0]
    if failure=="isolation":
        async def fail(): return False
        monkeypatch.setattr(original,"verify_isolation",fail)
    if failure=="release":
        call=original.connection.call
        async def broken(method,params=None):
            if method=="thread/unsubscribe":
                raise BackendError("backend_disconnected")
            return await call(method,params)
        monkeypatch.setattr(original.connection,"call",broken)
    if failure=="cancel":
        call=original.connection.call
        async def cancel(method,params=None):
            if method=="turn/start":
                signal.set()
            return await call(method,params)
        monkeypatch.setattr(original.connection,"call",cancel)
    if failure=="disconnect":
        await original.stop()
    if failure=="revoked":
        async with s.db.tx():
            await s.db.run("UPDATE clients SET codex_access=0 WHERE owner_id='first'")
    if failure in ("release","disconnect"):
        await invoke()
    else:
        with pytest.raises(BackendError):
            await invoke()
    assert not s.classifiers.active
    if failure!="revoked":
        assert not original.connection.alive
    await s.classifiers.close()
    assert not s.classifiers.idle and not original.connection.alive


@pytest.mark.parametrize("channel", ["general", "instant"])
async def test_memory_body_and_second_pass_are_gated(server,monkeypatch,channel):
    path = await setup(server,channel)
    ctx=server.gateway.db.general_context
    ctx.remember("first","MEMORY","testing-private-entry",["testing"])
    ctx.remember("second","MEMORY","foreign-private-entry",["testing"])
    ready, wait = asyncio.Event(), asyncio.Event()
    observed=[]
    async def model(service, turn, text, *, instructions):
        data=json.loads(text)
        if "active" in data:
            await wait.wait()
            return '{"action":"none"}'
        observed.append(text)
        if "memory" not in data:
            ready.set()
            return '{"action":"read_memory","topics":["MEMORY.md"]}'
        return '{"action":"list"}'
    monkeypatch.setattr(instant, "auxiliary",model)
    job=asyncio.create_task(server.post(path+"/chat",headers=KEY,json={"message":"메모를 보고 일정을 확인해 줘"}))
    try:
        await asyncio.wait_for(ready.wait(),3)
        assert len(observed)==1 and "testing-private-entry" not in observed[0]
    finally:
        wait.set()
    assert (await job).is_success
    assert "testing-private-entry" in observed[-1]
    assert all("foreign-private-entry" not in msg for msg in observed)


async def test_concurrent_roles_are_exclusive_and_expire(server, monkeypatch):
    general=await setup(server,"general")
    quick=await setup(server,"instant")
    s=server.gateway
    blocked, release = asyncio.Event(), asyncio.Event()
    old=Connection.call
    handles=set()
    async def hold(conn,method,params=None):
        if method=="turn/start" and "clientUserMessageId" in params and conn!=s.codex.connection:
            handles.add(conn)
            if len(handles)==4:
                blocked.set()
            await release.wait()
        return await old(conn,method,params)
    monkeypatch.setattr(Connection,"call",hold)
    requests=[asyncio.create_task(server.post(path+"/chat",headers=KEY,json={"message":"ping"}))
              for path in (general,quick)]
    try:
        await asyncio.wait_for(blocked.wait(),5)
        assert len(handles)==4 and not s.classifiers.idle
    finally:
        release.set()
    assert all(r.is_success for r in await asyncio.gather(*requests))
    assert len(s.classifiers.idle)==2
    assert all(len(c.listeners)==0 and not c.tool_handlers for c in handles)
    for key in list(s.classifiers.idle):
        s.classifiers.expire(key)
    await s.classifiers.close()
    assert not any(c.alive for c in handles)


async def test_every_warm_checkout_checks_isolation_and_account(server,monkeypatch):
    path=await setup(server,"general")
    s=server.gateway
    async def ask():
        r=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        assert r.is_success
    await ask()
    leases=[b for b,_,_ in s.classifiers.idle.values()]
    accounts,verified=[],[]
    old=Connection.call
    async def track(c,method,params=None):
        if method=="account/read" and c in [b.connection for b in leases]:
            accounts.append(c)
        return await old(c,method,params)
    async def verify(b):
        verified.append(b)
        return True
    monkeypatch.setattr(Connection,"call",track)
    monkeypatch.setattr(Codex,"verify_isolation",verify)
    await ask()
    assert set(verified)==set(leases) and len(leases)==2
    assert set(accounts)=={b.connection for b in leases}
    monkeypatch.setattr(preflight,"auth_revision",lambda:(2,3,4))
    await ask()
    assert all(not b.connection.alive for b in leases)
