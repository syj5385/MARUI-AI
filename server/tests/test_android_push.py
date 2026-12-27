import asyncio
import time

import pytest

from app import android_push as push, schedules, schedule_push, keys
from test_gateway import server, session, KEY, OTHER

pytestmark = pytest.mark.asyncio
BASE = push.BASE
PHONE = dict(installation="a"*32, token="a"*120, project="sample-demo", package="kr.marui.chat.nativeapp")
TABLET = dict(installation="b"*32, token="b"*120, project="sample-demo", package="local.llmgateway.marui")


async def register(server, device=PHONE):
    return (await server.put(BASE+"/device",headers=KEY,json=device)).json()["status"]


async def inbox(server, key=KEY, cursor=0):
    return (await server.get(BASE+f"/notifications?after={cursor}",headers=key)).json()


async def settings(server, **cfg):
    response = await server.put(schedules.BASE+"/settings", headers=KEY,json={"quiet":False,**cfg})
    assert response.is_success


async def notice(server, kind="message"):
    sid = (await session(server)).split("/")[-1]
    db = server.gateway.db
    async with db.tx():
        tid = await schedules.insert_turn(server.gateway,dict(owner_id="first",session_id=sid,instant=0),
                                          kind, "private details")
        await db.run("UPDATE automation_messages SET ready=? WHERE turn_id=?", (time.time()-30,tid))
    await schedule_push.send_pending(db)
    return sid,tid


async def test_no_firebase(server):
    server.gateway.android_sender.path = None
    assert await register(server) == "unconfigured"
    assert (await server.put(BASE+"/device",headers=KEY,json={})).status_code==422
    assert (await server.get(BASE+"/notifications?after=-1",headers=KEY)).status_code==422
    assert (await server.get(BASE+"/notifications")).status_code==401
    await settings(server)
    sid,tid = await notice(server)
    page = await inbox(server)
    assert len(page["data"]) == 1 and "private" not in str(page)
    assert not (await inbox(server,OTHER))["data"]
    assert not (await inbox(server,cursor=page["cursor"]))["data"]
    await settings(server, preview=True)
    assert (await inbox(server))["data"][0]["body"] == "private details"
    await settings(server,notify_schedule=False)
    assert not (await inbox(server))["data"]
    await settings(server,quiet=True,quiet_start="00:00",quiet_end="00:00",exception=False)
    assert not (await inbox(server))["data"]
    await settings(server)
    await server.put("/v1/sessions/"+sid+"/schedules",headers=KEY,json={"push":False})
    assert not (await inbox(server))["data"]


async def test_dispatch_and_isolation(server, monkeypatch):
    gateway = server.gateway
    db = gateway.db
    sender = gateway.android_sender
    calls = []
    result = {}
    async def send(token, installation, kind, project=None, package=None):
        calls.append((token,installation,kind))
        return result.get(token,"accepted")
    monkeypatch.setattr(sender,"send",send)
    await settings(server)
    for device in (PHONE,TABLET):
        assert await register(server,device)=="registered"
    assert (await server.put(BASE+"/device",headers=OTHER,json=PHONE)).status_code==409
    async with db.lock:
        assert PHONE["token"].encode() not in (await db.one("SELECT token FROM android_devices WHERE installation=?", (PHONE["installation"],)))["token"]
    body={"installation":PHONE["installation"]}
    assert (await server.post(BASE+"/test",json=body,headers=OTHER)).json()["status"]=="not_registered"
    assert (await server.post(BASE+"/test",json=body,headers=KEY)).json()["status"]=="accepted"
    assert calls[-1][-1] == "test"
    await notice(server)
    calls.clear()
    result[PHONE["token"]]="unavailable"
    sender.path="mock"
    await push.dispatch(gateway,sender)
    await push.dispatch(gateway,sender)
    assert sorted(calls)==sorted((d["token"],d["installation"],"sync") for d in (PHONE,TABLET))
    async with db.tx():
        await db.run("UPDATE android_devices SET retry=0")
    result[PHONE["token"]]="unregistered"
    await push.dispatch(gateway,sender)
    assert len(calls)==3
    assert (await server.post(BASE+"/test",json=body,headers=KEY)).json()["status"]=="not_registered"
    assert await register(server,dict(TABLET,token="c"*100))=="registered"
    async with db.tx():
        assert (await db.one("SELECT count(*) AS n FROM android_devices"))["n"]==1
        await keys.rotate(db,"first")
        assert not await db.one("SELECT 1 FROM android_devices")


async def test_approval_and_direct_job(server):
    await settings(server)
    sid,tid = await notice(server)
    service = server.gateway
    db = service.db
    future = asyncio.get_running_loop().create_future()
    turn = dict(turn_id=tid,session_id=sid)
    async with db.tx():
        await db.run("DELETE FROM automation_messages WHERE turn_id=?", (tid,))
        await db.event(turn,"approval.requested",approval={"id":"pending","scope":"general"})
        service.approvals.pending[(tid,"pending")]=(future,"general",{})
    assert "승인" in (await inbox(server))["data"][0]["body"]
    future.set_result("deny")
    assert not (await inbox(server))["data"]
    async with db.tx():
        await db.event(turn,"approval.resolved",approval_id="pending")
        for i,request in enumerate(("user","scheduled:1","live:1")):
            await db.run("""INSERT INTO tool_jobs(job_id,owner_id,session_id,turn_id,request_id,tool_id,version,
                name,channel,backend,priority,created,expires,timeout,status,approval,background,bridge)
                VALUES(?,'first',?,?,?,'demo','1','private','general','codex',0,0,1,1,'running','',0,0)""",
                (str(i),sid,tid,request))
        await db.run("UPDATE tool_jobs SET status='failed',finished=?", (time.time(),))
    assert not (await inbox(server))["data"]
    await settings(server,notify_direct=True, failure=False)
    assert not (await inbox(server))["data"]
    await settings(server,notify_direct=True)
    page = await inbox(server)
    assert len(page["data"])==1 and "private" not in str(page)
    assert page["data"][0]["session"]==sid


async def test_wire_payload(monkeypatch):
    sender = push.Sender()
    sender.path="mock"
    monkeypatch.setattr(sender, "load", lambda: ("sample-demo","oauth"))
    class HTTP:
        def __init__(self, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
        def post(self,url,headers,json,**kw):
            assert url=="https://fcm.googleapis.com/v1/projects/sample-demo/messages:send"
            assert headers=={"Authorization":"Bearer oauth"}
            assert json["message"]["data"]=={"installation":"test-id","kind":"sync"}
            assert "notification" not in json["message"] and not json["validate_only"]
            assert not kw["allow_redirects"]
            return self
        status = 404
        async def json(self):
            return {"error":{"details":[{"errorCode":"UNREGISTERED"}]}}
    monkeypatch.setattr(push.aiohttp,"ClientSession",HTTP)
    assert await sender.send("token","test-id","validate","different")=="project_mismatch"
    assert await sender.send("token","test-id","sync")=="unregistered"


async def test_disable_and_old_settings(server, monkeypatch):
    sender = server.gateway.android_sender
    async def send(*args):
        return "accepted"
    monkeypatch.setattr(sender,"send",send)
    assert await register(server)=="registered"
    body={"installation":PHONE["installation"]}
    for key in (OTHER,KEY):
        assert (await server.post(BASE+"/disable",headers=key,json=body)).is_success
        result = (await server.post(BASE+"/test",headers=KEY,json=body)).json()
        assert result["status"]==("accepted" if key==OTHER else "not_registered")
    await settings(server,notify_direct=True,notify_ai=False)
    await settings(server,sound=False)
    cfg=(await server.get(schedules.BASE+"/overview",headers=KEY)).json()["settings"]
    assert cfg["notify_direct"] and not cfg["notify_ai"] and not cfg["sound"]
    await notice(server,"proactive")
    page=await inbox(server)
    assert not page["data"] and page["cursor"]>0


async def test_paginated_filtered_inbox(server):
    await settings(server)
    sid,tid=await notice(server)
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE automation_messages SET seen=1 WHERE turn_id=?",(tid,))
        for i in range(49):
            await db.run("INSERT INTO android_events(session_id,created,approval,turn_id) VALUES(?,?,?,?)",
                         (sid,time.time(),"expired"+str(i),tid))
    sid2,_=await notice(server)
    first=await inbox(server)
    assert not first["data"] and first["more"]
    second=await inbox(server,cursor=first["cursor"])
    assert not second["more"] and second["data"][0]["session"]==sid2


ALERT = {"title": "현관 감지", "body": "사람을 확인했습니다."}


@pytest.mark.parametrize("instant", [False, True])
async def test_notification_chat_to_inbox(server, monkeypatch, instant):
    import json

    async def classify(*args, **kwargs):
        return '{"action":"none"}'

    calls = []
    async def send(*args):
        calls.append(args)
        return "accepted"

    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    sender = server.gateway.android_sender
    monkeypatch.setattr(sender, "send", send)
    sender.path = "mock"
    await settings(server, preview=True, sound=False, notify_direct=False, proactive=False)
    assert await register(server) == "registered"
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server, model="test")
        sid = path.split("/")[-1]
    response = await server.post(path+"/chat", headers=KEY,
                                 json={"message": "notification-probe "+json.dumps(ALERT)})
    assert response.is_success and "queued" in response.text, response.text
    page = await inbox(server)
    assert page["data"] == [{"session":sid, "id":str(page["cursor"]),
                             "body":"현관 감지 · 사람을 확인했습니다.", "sound":False}]
    assert not (await inbox(server, OTHER))["data"]
    assert not (await inbox(server, cursor=page["cursor"]))["data"]
    await push.dispatch(server.gateway, sender)
    assert calls[-1] == (PHONE["token"], PHONE["installation"], "sync")
    await settings(server, preview=False)
    assert (await inbox(server))["data"][0]["body"] == "AI 알림이 도착했습니다."
    await server.put(path+"/schedules",headers=KEY,json={"push":False})
    assert not (await inbox(server))["data"]


async def running_chat(server):
    sid = (await session(server)).split("/")[-1]
    db = server.gateway.db
    async with db.tx():
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at)
            VALUES('current',?,'running','alert','"알려줘"',?)""", (sid,time.time()))
    return dict(owner_id="first",session_id=sid,turn_id="current",input='"알려줘"')


async def test_notification_limits_and_private_preview(server):
    import json
    gateway = server.gateway
    turn = await running_chat(server)
    signal = asyncio.Event()
    async def call(args=ALERT, **override):
        ok, raw = await gateway.call_general_tool({**turn,**override},signal,"send_notification",args)
        result = json.loads(raw)
        assert ok == ("error" not in result)
        return result

    await settings(server,quiet=True,quiet_start="00:00",quiet_end="00:00",exception=True)
    assert (await call())["error"] == "quiet_hours"
    await settings(server,preview=False)
    for override in [dict(owner_id="second"),dict(session_id="other"),dict(turn_id="other"),
                     dict(automation_kind="ai"),dict(read_only_plan=True),dict(ephemeral=True),
                     dict(managed_service_id="service"),dict(plan_target="summary")]:
        assert "error" in await call(**override)
    for args in [None,{},dict(ALERT,title="  "),dict(ALERT,body="a"*241),
                 dict(ALERT,body="a\nb"),dict(ALERT,recipient="other")]:
        assert (await call(args))["error"]=="invalid_notification"
    signal.set()
    assert "error" in await call()
    signal.clear()
    path = "/v1/sessions/"+turn["session_id"]+"/schedules"
    await server.put(path,headers=KEY,json={"push":False})
    assert (await call())["error"] == "session_push_disabled"
    await server.put(path,headers=KEY,json={"push":True})
    assert not (await inbox(server))["data"]
    results = await asyncio.gather(call(), call())
    assert {"error":"already_queued_this_turn"} in results
    assert {"status":"inbox_only","preview":False,"delivery_confirmed":False,
            "reason":"no_registered_device"} in results
    await settings(server,preview=True)
    assert (await inbox(server))["data"][0]["body"] == "AI 알림이 도착했습니다."
    async with gateway.db.tx():
        await gateway.db.run("DELETE FROM android_events")
        assert not await gateway.db.one("SELECT * FROM android_chat_alerts")


async def test_notification_on_demand_and_revocation(server):
    import json
    from app import tool_policy, notification_tool
    gateway = server.gateway
    db = gateway.db
    turn = await running_chat(server)
    await settings(server)
    tid = "gateway.send_notification"
    async def set_mode(mode):
        async with db.tx():
            await db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',1,?)",
                         (json.dumps({tid:{"key":mode}}),))
            return await tool_policy.settings(db,"first")

    async def invoke(name, args):
        return await gateway.call_general_tool(turn,asyncio.Event(),name,args)

    dispatch = tool_policy.Dispatch(db,"first","general",await set_mode("on_demand"),[notification_tool.SPEC])
    ok,raw = await dispatch.call("tool_describe",{"tool_id":tid},invoke)
    description = json.loads(raw)
    assert ok and description["constraints"]["approval"]=="none"
    args = dict(tool_id=tid,version=description["version"],arguments=ALERT)
    assert (await dispatch.call("tool_call",args,invoke))[0]
    await set_mode("disabled")
    assert not (await dispatch.call("tool_call",args,invoke))[0]
    assert not (await invoke("send_notification",ALERT))[0]


async def flush_alerts(server):
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE automation_messages SET ready=? WHERE ready IS NOT NULL",(time.time()-15,))
    await schedule_push.send_pending(db)
    await schedule_push.send_pending(db)
    return (await inbox(server))["data"]


@pytest.mark.parametrize("notify", [True,False])
@pytest.mark.parametrize("instant",[True,False])
async def test_schedule_alert_on_by_default_unless_declined(server,monkeypatch,notify,instant):
    import json
    sid=(await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    path="/v1/sessions/"+sid if instant else await session(server,model="test")
    await settings(server,preview=True,notify_schedule=not notify)
    spec=dict(title="보고서",content="완료 보고",delay_seconds=60)
    if not notify:
        spec["notify"]=False
    if instant:
        async def classify(service,turn,text,**kwargs):
            assert "default to notify=true" in kwargs["instructions"]
            return json.dumps(dict(action="create",spec=spec))
        monkeypatch.setattr(schedules.instant,"auxiliary",classify)
    else:
        # General chat classifies intent first, then the main model creates the schedule.
        from test_gateway import schedule_model
        from app.schedule_contract import SPEC
        assert "default to notify=true" in SPEC["description"]
        schedule_model(monkeypatch,dict(action="create",specs=[spec]))
    message="1분 후 보고서" if notify else "1분 후 보고서, 알림은 보내지 마"
    r=await server.post(path+"/chat",headers=KEY,json={"message":message})
    card=r.json()["schedule"]
    assert card["notify"] is notify
    # A client unaware of the new field edits the title. Preserve the prior choice.
    changed=await server.put(path+"/schedules/"+card["schedule_id"],headers=KEY,
        json=dict(title="수정",content="완료 보고",at=card["at"]))
    assert changed.json()["notify"] is notify
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=?",(time.time()-1,))
    for _ in range(2):
        await schedules.tick(server.gateway)
    data=await flush_alerts(server)
    assert len(data)==int(notify)
    if notify:
        assert data[0]["body"]=="완료 보고"
        await settings(server,notify_requested=False)
        assert not (await inbox(server))["data"]
    assert not (await inbox(server,OTHER))["data"]


@pytest.mark.parametrize("same",[True,False])
async def test_requested_scheduled_ai_customizes_one_alert(server,same):
    import json
    await settings(server,preview=True,notify_schedule=False,notify_tool=False,notify_direct=False,
                   quiet=True,quiet_start="00:00",quiet_end="00:00",exception=True)
    sid=(await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
    path="/v1/sessions/"+sid if same else await session(server,model="test")
    spec=dict(title="집계",kind="ai",at="2099-01-01T08:00",
              content="notification-probe "+json.dumps(ALERT))
    r=await server.post(path+"/schedules",headers=KEY,json=spec)
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?",(time.time()-1,r.json()["schedule_id"]))
    async with asyncio.timeout(10):
        while not await db.one("SELECT 1 FROM schedule_results JOIN automation_messages USING(turn_id) WHERE ready IS NOT NULL"):
            await schedules.tick(server.gateway)
            await asyncio.sleep(.05)
    assert not await db.one("SELECT * FROM android_chat_alerts")
    row=await db.one("SELECT output FROM turns JOIN schedule_results USING(turn_id)")
    assert json.loads(row["output"])["status"]=="staged",row
    data=await flush_alerts(server)
    assert len(data)==1 and data[0]["session"]!=sid and data[0]["body"]=="현관 감지 · 사람을 확인했습니다."
    assert (await server.get(schedules.BASE+"/inbox/"+data[0]["result"],headers=KEY)).is_success
    await settings(server,quiet=True,quiet_start="00:00",quiet_end="00:00",exception=False)
    assert not (await inbox(server))["data"]


async def test_requested_switch_and_stale_settings(server):
    turn=await running_chat(server)
    await settings(server,notify_requested=False)
    await settings(server,notify_ai=True)
    ok,raw=await server.gateway.call_general_tool(turn,asyncio.Event(),"send_notification",ALERT)
    assert not ok and "ai_notifications_disabled" in raw
    await settings(server,notify_requested=True,notify_ai=False,notify_direct=False)
    assert (await server.gateway.call_general_tool(turn,asyncio.Event(),"send_notification",ALERT))[0]
    assert len((await inbox(server))["data"])==1


@pytest.mark.parametrize("status",["completed","failed"])
async def test_requested_background_completion(server,status):
    import json
    turn=await running_chat(server)
    gw=server.gateway
    await settings(server,preview=True,notify_direct=False)
    async with gw.db.tx():
        await gw.db.run("""INSERT INTO tool_jobs(job_id,owner_id,session_id,turn_id,request_id,tool_id,version,
            name,channel,backend,priority,created,expires,timeout,status,approval,background,bridge)
            VALUES('bg','first',?,?,'request','demo','1','demo','general','codex',0,0,1,1,'running','',1,0)""",
            (turn["session_id"],turn["turn_id"]))
    async def ask(job):
        return await gw.call_general_tool(turn,asyncio.Event(),"send_notification",dict(ALERT,after_job_id=job))
    assert not (await ask("unknown"))[0]
    ok,raw=await ask("bg")
    assert ok and json.loads(raw)["status"]=="waiting_for_job"
    assert not (await ask("bg"))[0]
    assert not (await inbox(server))["data"]
    async with gw.db.tx():
        await gw.db.run("UPDATE tool_jobs SET status=?,finished=? WHERE job_id='bg'",(status,time.time()))
    data=await inbox(server)
    assert len(data["data"])==1
    assert ("현관 감지" in data["data"][0]["body"])==(status=="completed")
    await settings(server,notify_direct=True)
    assert len((await inbox(server))["data"])==1
