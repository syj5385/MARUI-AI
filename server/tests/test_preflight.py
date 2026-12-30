"""DBs and app-servers in this file are local fixtures, never user services."""
import asyncio
import json
import pytest

from app import auxiliary as helpers, schedules, preflight
from app.backend import BackendError, Connection, Codex
from app.keys import rotate
from test_gateway import KEY, OTHER, server

pytestmark = pytest.mark.asyncio
CREATE = {"action":"create","spec":{"title":"물", "kind":"message","content":"물","delay_seconds":600}}


async def setup(server, channel, state="deferred", key=KEY):
    path = "/v1/sessions"
    sid = (await server.post(path, headers=key, json={})).json()["session_id"]
    db = server.gateway.db
    owner = "first" if key == KEY else "second"
    async with db.tx():
        await db.run("INSERT OR REPLACE INTO workspace_setup(owner_id,state,session_id) VALUES(?,?,?)",
                     (owner, state, sid))
    return "/v1/sessions/" + sid


@pytest.mark.parametrize("channel", ["general"])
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
        if "documents" not in data:
            return '{"action":"none"}'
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
            return '{"action":"none"}'
        if len(seen)>1 and action=="change":
            return '{"action":"none"}'
        return '{"action":"schedule"}'
    monkeypatch.setattr(helpers, "auxiliary", model)
    msg="first setup"
    if channel=="general" and action=="create":
        msg="fixture-schedule "+json.dumps(dict(action="create",specs=[CREATE["spec"]]))
    response = await server.post(path+"/chat", headers=KEY, json={"message":msg,"async":True})
    tid = response.json()["turn_id"]
    status = path + "/turns/" + tid
    await asyncio.wait_for(arrived.wait(), 3)
    try:
        assert not await db.one("SELECT 1 FROM schedules")
        assert not await db.one("SELECT 1 FROM document_resets")
        if action == "cancel":
            await server.post(status+"/cancel",headers=KEY)
        if action == "change":
            db.general_context.write_markdown("first","USER.md","## 예약 관련 선호\nchanged")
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
    assert bool(row["context_event"]) is False
    assert (await db.one("SELECT state FROM workspace_setup"))["state"] == (
        "active" if action in ("resume","abort") else "deferred")
    if action=="change" and channel=="general":
        assert len(seen)==1
    elif action=="change":
        assert len(seen)==2 and seen[-1].endswith("changed")
    if action=="abort":
        assert finished.is_set()


@pytest.mark.parametrize("channel",["general"])
async def test_no_preview_when_disabled_or_finished(server,monkeypatch,channel):
    path=await setup(server,channel)
    calls=[]
    async def model(service,turn,text,*,instructions):
        data=json.loads(text)
        calls.append("setup" if "active" in data else "schedule" if "documents" in data else "other")
        return '{"action":"none"}'
    monkeypatch.setattr(helpers,"auxiliary",model)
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


@pytest.mark.parametrize("channel",["general"])
async def test_process_reuse_only_keeps_general_intent_thread(server,monkeypatch,channel):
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
    assert len(set(x[0] for x in sessions))==2 and len(set(x[1] for x in sessions)) == (3 if channel=="general" else 4)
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


@pytest.mark.parametrize("channel", ["general"])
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
    monkeypatch.setattr(helpers, "auxiliary",model)
    job=asyncio.create_task(server.post(path+"/chat",headers=KEY,json={"message":"메모를 보고 일정을 확인해 줘"}))
    try:
        await asyncio.wait_for(ready.wait(),3)
        assert len(observed)==1 and "testing-private-entry" not in observed[0]
    finally:
        wait.set()
    assert (await job).is_success
    assert len(observed) == 1
    assert all("foreign-private-entry" not in msg for msg in observed)


async def test_concurrent_roles_are_exclusive_and_expire(server, monkeypatch):
    general=await setup(server,"general")
    quick=await setup(server,"general")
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
    assert set(s.classifiers.idle) == {("first","setup"), ("first","schedule",quick.split("/")[-1]),
                                       ("first","schedule",general.split("/")[-1])}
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


async def test_incremental_catalog_and_real_reply(server,monkeypatch):
    from test_first_setup import issue
    owner, auth, (path, _) = await issue(server)
    ctx = server.gateway.db.general_context
    seen=[]
    original=Connection.call
    async def record(conn,method,params=None):
        if method=="turn/start" and conn is not server.gateway.codex.connection:
            seen.append((params["threadId"],json.loads(params["input"][0]["text"])))
        return await original(conn,method,params)
    monkeypatch.setattr(Connection,"call",record)

    async def ask(msg):
        r=await server.post(path+"/chat",headers=auth,json={"message":msg})
        assert r.is_success, r.text
        body=r.json()
        aux=body["usage"]["auxiliary"]
        assert (aux["total_tokens"],aux["input_tokens"],aux["output_tokens"])==(108,100,8)
        assert body["token_totals"]=={"input_tokens":103,"output_tokens":10}
        assert body["metrics"]["catalog_sent"]==("topic_catalog" in seen[-1][1])
        return body

    first=await ask("첫 요청")
    assert len(seen[0][1]["topic_catalog"])==8 and seen[0][1]["history"]==[]
    second=await ask("그 다음은?")
    assert second["usage"]["auxiliary"]["cached_input_tokens"]==80
    delta=seen[-1][1]
    # A key with no user skills now has native candidates. Keep their current
    # access-sensitive metadata on follow-ups, but omit unchanged document bodies.
    assert set(delta)=={"now","request","previous_reply","tool_catalog"}
    assert delta["tool_catalog"] == seen[0][1]["tool_catalog"]
    expected = {"calendar_create","calendar_list","calendar_update","calendar_delete"}
    if server.gateway.db.tool_runtime.loop is not None:
        expected.add("tool_develop")
    assert {item["name"] for item in delta["tool_catalog"]} == expected
    assert all(set(item)=={"name","description"} for item in delta["tool_catalog"])
    assert delta["previous_reply"]["assistant"]==first["message"]["content"]
    name="knowledge/sample.md"
    for description in ("식당","도서관"):
        ctx.write_markdown(owner,name,'---\ndescription: "'+description+'"\n---\n비공개 원문')
        await ask("ping")
        assert {"file":name,"metadata":{"description":description}} in seen[-1][1]["topic_catalog"]
        assert "비공개 원문" not in str(seen[-1])
    ctx.markdown_path(owner,name).unlink()
    await ask("ping")
    assert len(seen[-1][1]["topic_catalog"])==8 and name not in str(seen[-1])
    ctx.write_markdown(owner,"USER.md","## 예약 관련 선호\n오전 10시")
    await ask("ping")
    assert seen[-1][1]["documents"]=={"USER.md":"오전 10시"}
    ctx.write_markdown(owner,"USER.md","")
    await ask("ping")
    assert seen[-1][1]["documents"]=={"USER.md":""}
    for _ in range(4):
        await ask("ping")
    assert len({tid for tid, _ in seen})==1 and len(seen)==11
    assert "history" not in seen[-1][1] and "topic_catalog" not in seen[-1][1]


async def wait_for_spare(pool):
    if pool.warming:
        await asyncio.wait_for(asyncio.shield(pool.warming[1]), 5)
    assert pool.spare is not None
    return pool.spare[2]


async def test_spare_serves_only_a_fresh_thread_and_keeps_account_checks(server, monkeypatch):
    first = await setup(server, "general", "done")
    second = await setup(server, "general", "done")
    pool = server.gateway.classifiers

    async def ask(path):
        response = await server.post(path + "/chat", headers=KEY, json={"message": "ping"})
        assert response.is_success
        return response.json()["metrics"]

    assert not (await ask(first))["schedule_prewarmed"]
    spare = await wait_for_spare(pool)
    assert not spare.loaded and spare.connection.classifier_state is None
    assert (await ask(first))["intent_thread_reused"]
    assert pool.spare[2] is spare
    checks = []
    original_verify = spare.verify_isolation
    original_call = spare.connection.call

    async def verify():
        checks.append("isolation")
        return await original_verify()

    async def call(method, params=None):
        checks.append(method)
        return await original_call(method, params)

    monkeypatch.setattr(spare, "verify_isolation", verify)
    monkeypatch.setattr(spare.connection, "call", call)
    metrics = await ask(second)
    assert metrics["schedule_prewarmed"] and not metrics["intent_thread_reused"]
    assert metrics["catalog_sent"] and "schedule_thread_ms" in metrics
    assert checks[:4] == ["isolation", "account/read", "thread/start", "turn/start"]
    assert pool.idle[("first", "schedule", second.split("/")[-1])][0] is spare


async def test_spare_owner_auth_expiry_and_shutdown(server):
    pool = server.gateway.classifiers
    stamp = ("first", preflight.auth_revision())
    pool.replenish("first", stamp)
    pool.replenish("second", stamp)
    spare = await wait_for_spare(pool)
    assert pool.take_spare("second", stamp) is None
    assert pool.take_spare("first", ("rotated", stamp[1])) is None
    assert pool.spare is None
    pool.replenish("first", stamp)
    pending = await wait_for_spare(pool)
    assert pool.spare[3].when() - asyncio.get_running_loop().time() <= 120
    pool.discard_owner("first")
    assert pool.spare is None
    pool.replenish("first", stamp)
    await pool.close()
    assert not spare.connection.alive and not pending.connection.alive
    assert not pool.spare and not pool.warming and not pool.retiring


async def test_cancelling_connection_start_drops_incomplete_transport(monkeypatch):
    backend = Codex(["unused"])
    entered = asyncio.Event()
    stopped = []

    async def pending(conn):
        entered.set()
        await asyncio.Event().wait()

    async def stop(conn):
        stopped.append(conn)

    monkeypatch.setattr(Connection, "start", pending)
    monkeypatch.setattr(Connection, "stop", stop)
    task = asyncio.create_task(backend.get())
    await asyncio.wait_for(entered.wait(), 3)
    partial = backend.connection
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert backend.connection is None and stopped == [partial]


async def test_unfinished_spare_does_not_block_fresh_request(server, monkeypatch):
    first = await setup(server, "general", "done")
    pool = server.gateway.classifiers
    started = asyncio.Event()
    release = asyncio.Event()
    original_get = Codex.get

    async def delayed_get(backend):
        if pool.warming and asyncio.current_task() is pool.warming[1]:
            started.set()
            await release.wait()
        return await original_get(backend)

    monkeypatch.setattr(Codex, "get", delayed_get)
    pool.replenish("first", ("first", preflight.auth_revision()))
    try:
        await asyncio.wait_for(started.wait(), 5)
        response = await asyncio.wait_for(
            server.post(first + "/chat", headers=KEY, json={"message": "ping"}), 10)
        metrics = response.json()["metrics"]
        assert not metrics["schedule_prewarmed"]
        assert not metrics["intent_thread_reused"]
        assert "schedule_response_ms" in metrics
    finally:
        release.set()


async def test_failed_spare_is_retired_and_replenished(server, monkeypatch):
    pool = server.gateway.classifiers
    stamp = ("first", preflight.auth_revision())

    async def fail(backend):
        raise BackendError("backend_disconnected")

    with monkeypatch.context() as patch:
        patch.setattr(Codex, "get", fail)
        pool.replenish("first", stamp)
        await asyncio.wait_for(pool.warming[1], 5)
    assert not pool.spare and not pool.warming
    pool.replenish("first", stamp)
    assert (await wait_for_spare(pool)).connection.alive


async def test_main_prefetch_overlaps_intent_without_starting_inference(server, monkeypatch):
    path = await setup(server, "general", "done")
    gateway = server.gateway
    reading, deciding = asyncio.Event(), asyncio.Event()
    read = gateway.recent_user_inputs
    classify = preflight.classify
    calls = 0

    async def history(turn):
        nonlocal calls
        calls += 1
        reading.set()
        await asyncio.wait_for(deciding.wait(), 5)
        return await read(turn)

    async def decision(*args, **kwargs):
        deciding.set()
        await asyncio.wait_for(reading.wait(), 5)
        assert not gateway.codex.loaded
        return await classify(*args, **kwargs)

    monkeypatch.setattr(gateway, "recent_user_inputs", history)
    monkeypatch.setattr(preflight, "classify", decision)
    response = await server.post(path + "/chat", headers=KEY, json={"message": "ping"})
    assert response.is_success and calls == 1
    metrics = response.json()["metrics"]
    assert metrics["main_prefetch_ms"] >= 0 and metrics["main_prefetch_wait_ms"] >= 0
    assert "schedule_response_ms" in metrics


async def test_general_phase_metrics_for_new_and_reused_threads(server):
    path = await setup(server, "general", "done")
    for reused in (False, True):
        response = await server.post(path + "/chat", headers=KEY, json={"message": "ping"})
        assert response.is_success
        metrics = response.json()["metrics"]
        assert metrics["intent_thread_reused"] is reused
        assert ("schedule_thread_ms" in metrics) is not reused
        for phase in ("schedule_input", "classifier_epoch", "schedule_identity",
                      "schedule_connect", "schedule_response", "schedule_parse", "schedule_apply",
                      "main_context", "main_tools", "main_thread", "main_guidance"):
            assert metrics[phase + "_ms"] >= 0
        assert metrics["schedule_ms"] + 0.01 >= metrics["schedule_response_ms"]
        if "schedule_first_delta_ms" in metrics:
            assert abs(metrics["schedule_first_delta_ms"] + metrics["schedule_after_delta_ms"]
                       - metrics["schedule_response_ms"]) < 1
        else:
            assert "schedule_after_delta_ms" not in metrics


async def test_intent_session_isolation_and_retirement(server,monkeypatch):
    a=await setup(server,"general","done")
    b="/v1/sessions/"+(await server.post("/v1/sessions",headers=KEY,json={})).json()["session_id"]
    pool=server.gateway.classifiers
    async def ask(path):
        r=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        assert r.is_success
        return r.json()["metrics"]["intent_thread_reused"]
    def key(path):
        return ("first","schedule",path.split("/")[-1])
    assert not await ask(a) and not await ask(b)
    assert await ask(a)
    backend,_,timer=pool.idle[key(a)]
    assert 1790 < timer.when()-asyncio.get_running_loop().time() <= 1800
    assert backend is not pool.idle[key(b)][0]
    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE sessions SET context_start=1 WHERE session_id=?",(key(a)[2],))
    assert not await ask(a)
    assert not backend.connection.alive
    with monkeypatch.context() as patch:
        patch.setattr(preflight,"CONTEXT_LIMIT",108)
        assert await ask(a)
        assert key(a) not in pool.idle
    assert not await ask(a)
    assert await ask(b)
    assert (await server.post(a+"/close",headers=KEY)).is_success
    assert key(a) not in pool.idle
    assert (await server.delete(b,headers=KEY)).is_success
    assert key(b) not in pool.idle


async def test_intent_rebuild_on_changed_history_and_idle_timeout(server,monkeypatch):
    path=await setup(server,"general","done")
    db=server.gateway.db
    async def ask():
        r=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        return r.json()["metrics"]["intent_thread_reused"]
    assert not await ask()
    assert await ask()
    async with db.tx():
        await db.run("UPDATE turns SET output='revised' WHERE ordinal=(SELECT MIN(ordinal) FROM turns)")
    assert not await ask()
    with monkeypatch.context() as patch:
        patch.setattr(preflight,"IDLE_SECONDS",0.01)
        assert await ask()
        await asyncio.sleep(.05)
        assert not await ask()


async def test_intent_compaction_and_settings_disable(server):
    path=await setup(server,"general","done")
    pool=server.gateway.classifiers
    key=("first","schedule",path.split("/")[-1])
    async def ask():
        response=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        return response.json()["metrics"]
    assert not (await ask())["intent_thread_reused"]
    conn=pool.idle[key][0].connection
    await conn.dispatch(dict(method="thread/contextCompacted",params={"threadId":conn.classifier_state[0]}))
    assert not (await ask())["intent_thread_reused"]
    assert not conn.alive
    assert (await server.put(schedules.BASE+"/settings",headers=KEY,json={"chat":False})).is_success
    assert key not in pool.idle
    assert "intent_thread_reused" not in await ask()


async def test_failed_classifier_does_not_persist_state(server, monkeypatch):
    path=await setup(server,"general","done")
    pool=server.gateway.classifiers
    key=("first","schedule",path.split("/")[-1])
    async def ask():
        r=await server.post(path+"/chat",headers=KEY,json={"message":"ping"})
        assert r.is_success
        return r.json()["metrics"]
    assert not (await ask())["intent_thread_reused"]
    conn=pool.idle[key][0].connection
    original=conn.dispatch
    async def invalid(msg):
        if msg.get("method")=="item/completed" and msg["params"]["item"]["type"]=="agentMessage":
            msg["params"]["item"]["text"]="not valid"
        await original(msg)
    monkeypatch.setattr(conn,"dispatch",invalid)
    assert (await ask())["intent_thread_reused"]
    assert not conn.alive and key not in pool.idle
    assert not (await ask())["intent_thread_reused"]


@pytest.mark.parametrize("kind", ["existing", "default", "custom", "empty"])
async def test_document_rules_sent_once_per_model_thread(server, monkeypatch, kind):
    from app import markdown_edit as md
    from app.keys import issue

    db = server.gateway.db
    headers, owner = KEY, "first"
    if kind == "existing":
        path = await setup(server, "general", "done")
    else:
        async with db.tx():
            owner, token = await issue(db, "test", default_instructions={
                "default": None, "custom": "내 개인 지침", "empty": ""}[kind])
            await db.run("UPDATE workspace_setup SET state='done' WHERE owner_id=?", (owner,))
        headers = {"Authorization": "Bearer " + token}
        session = await server.post("/v1/sessions", headers=headers, json={})
        path = "/v1/sessions/" + session.json()["session_id"]
    db.general_context.ensure_documents(owner)
    saved = db.general_context.instructions(owner)
    calls = []

    async def model(service, turn, text, *, instructions):
        return '{"action":"none"}'

    original = Connection.call
    async def capture(self, method, params=None):
        if method in ("thread/start", "thread/inject_items", "turn/start"):
            calls.append((method, json.dumps(params, ensure_ascii=False)))
        return await original(self, method, params)

    monkeypatch.setattr(helpers, "auxiliary", model)
    monkeypatch.setattr(Connection, "call", capture)
    for index in range(2):
        calls.clear()
        response = await server.post(path+"/chat", headers=headers, json={"message":"ping"})
        assert response.is_success
        assert sum(name == "turn/start" for name, _ in calls) == 1
        # General chat reuses its loaded thread.
        expected = int(index == 0)
        for rule in ("Gateway operating policy.", "Gateway key instructions from AGENTS.md", md.MEMORY_LOOKUP, md.SECTION_GUIDANCE, md.SECTION_WRITING):
            literal = json.dumps(rule, ensure_ascii=False)[1:-1]
            assert sum(raw.count(literal) for _, raw in calls) == expected
    assert db.general_context.instructions(owner) == saved


async def test_auxiliary_preference_isolated_and_rechecked(server, monkeypatch):
    path = "/v1/settings/general"
    body = dict(auxiliary_backend="codex", auxiliary_model="test",
                auxiliary_reasoning_effort="low")
    assert (await server.put(path, headers=KEY, json={**body, "auxiliary_reasoning_effort":"high"})).status_code == 422
    assert (await server.put(path, headers=KEY, json=body)).status_code == 200
    legacy = await server.put(path, headers=KEY, json={})
    assert legacy.json()["auxiliary_reasoning_effort"] == "low"
    assert (await server.get(path, headers=OTHER)).json()["auxiliary_model"] is None
    main = dict(owner_id="first", backend="claude", model="opus", reasoning_effort="high")
    async def inspect(backend, signal, turn, text, instructions):
        return turn["backend"], turn["model"], turn["reasoning_effort"]
    monkeypatch.setattr(helpers, "codex_auxiliary", inspect)
    gateway = server.gateway
    assert await helpers.auxiliary(gateway, main, "summary") == ("codex", "test", "low")
    assert main["model"] == "opus" and main["reasoning_effort"] == "high"
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET codex_access=0, claude_access=1 WHERE owner_id='first'")
    with pytest.raises(BackendError):
        await helpers.auxiliary(gateway, main, "summary")
    body.update(auxiliary_backend="claude", auxiliary_model="sonnet", auxiliary_reasoning_effort="medium")
    assert (await server.put(path, headers=KEY, json=body)).status_code == 200
    from unittest.mock import AsyncMock
    client = AsyncMock()
    client.prompt.return_value = {"text":"ok"}
    monkeypatch.setattr(gateway.backends, "resolve", lambda backend: client)
    assert await helpers.auxiliary(gateway, main, "summary") == "ok"
    assert client.prompt.call_args.kwargs["effort"] == "medium"
    assert client.prompt.call_args.kwargs["model"] == "sonnet"
    assert (await server.put(path, headers=KEY, json=dict(auxiliary_model=None))).status_code == 200
    await helpers.auxiliary(gateway, main, "summary")
    assert client.prompt.call_args.kwargs["model"] == "opus"


async def test_codex_chat_classifies_with_selected_claude_model(server):
    from unittest.mock import AsyncMock
    from test_first_setup import issue
    owner, auth, (path, _) = await issue(server)
    gateway = server.gateway
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id=?", (owner,))
    claude = AsyncMock()
    claude.prompt.return_value = {"text": '{"action":"none","topics":[],"cache_ids":[]}'}
    gateway.backends.register("claude", "default", claude)
    settings = dict(auxiliary_backend="claude", auxiliary_model="opus",
                    auxiliary_reasoning_effort="max")
    saved = await server.put("/v1/settings/general", headers=auth, json=settings)
    assert saved.is_success, saved.text
    answer = await server.post(path+"/chat", headers=auth, json={"message":"ping"})
    assert answer.is_success, answer.text
    calls = [call.kwargs for call in claude.prompt.await_args_list]
    assert any("topic_catalog" in call["text"] for call in calls)
    assert all(call["auxiliary"] and call["model"] == "opus" and call["effort"] == "max" for call in calls)
    assert (await server.get(path, headers=auth)).json()["backend"] == "codex"


async def test_auxiliary_antigravity_configuration(server, monkeypatch):
    from unittest.mock import AsyncMock
    gateway = server.gateway
    ag = gateway.antigravity
    monkeypatch.setattr(ag, "socket", "/fake")
    monkeypatch.setattr(ag, "owner", "first")
    monkeypatch.setattr(ag, "open", AsyncMock(side_effect=[("check", []), ("run", [])]))
    for name in ("configure", "close", "delete"):
        monkeypatch.setattr(ag, name, AsyncMock(return_value=True))
    async def reply(sid, blocks, update, signal, timeout):
        await update({"sessionUpdate":"agent_message_chunk", "content":{"text":"summary"}})
        return "end_turn"
    monkeypatch.setattr(ag, "prompt", reply)
    body = dict(auxiliary_backend="antigravity", auxiliary_model="demo",
                auxiliary_reasoning_effort="high")
    saved = await server.put("/v1/settings/general", headers=KEY, json=body)
    assert saved.is_success, saved.text
    ag.close.assert_awaited_once_with("check")
    turn = dict(owner_id="first", backend="codex", model="test", reasoning_effort="low")
    assert await helpers.auxiliary(gateway, turn, "test") == "summary"
    ag.configure.assert_awaited_with("run", model="demo", reasoning="high")
    ag.delete.assert_awaited_once_with("run")
