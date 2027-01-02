import base64
import json
import time
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import mobile_data
from test_gateway import KEY, OTHER, server, session

pytestmark = pytest.mark.asyncio


def signed(endpoint, key=None, **fields):
    key = key or ec.generate_private_key(ec.SECP256R1())
    raw = json.dumps(dict(session=endpoint.split("/")[-1], nonce=str(uuid4()), time=int(time.time()),
                          goal=fields.pop("goal","today"), **fields))
    public = key.public_key().public_bytes(serialization.Encoding.DER,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return dict(payload=raw, public=base64.b64encode(public).decode(),
                signature=base64.b64encode(key.sign(raw.encode(),ec.ECDSA(hashes.SHA256()))).decode())


async def test_private_approval_and_replay(server,monkeypatch):
    path = await session(server)
    headers = dict(KEY, **{"X-Marui-Client":"android-native"})
    body = signed(path, action="bind")
    url = path+"/mobile"
    assert (await server.post(url,headers=KEY,json=body)).status_code==403
    assert (await server.post(url,headers=headers,json={**body,"payload":body["payload"]+" "})).status_code==403
    assert (await server.post(url,headers={**headers,**OTHER},json=body)).status_code==403
    res = await server.post(url,headers=headers,json=body)
    assert res.status_code == 200, res.text
    assert (await server.post(url,headers=headers,json=body)).status_code==403
    stale = signed(path, action="plan",revision="stale")
    assert (await server.post(url,headers=headers,json=stale)).status_code==409
    async def mock(service,turn,text,*,instructions):
        if instructions==mobile_data.PLAN:
            return '{"calls":[{"name":"sms_list","arguments":{"limit":2}}]}'
        assert "synthetic-private-source" in text
        return "1건"
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",mock)
    k=ec.generate_private_key(ec.SECP256R1())
    reply=await server.post(url,headers=headers,json=signed(path,key=k,action="plan"))
    assert reply.json()["calls"][0]["arguments"]["limit"]==2
    review=dict(action="review",ticket=reply.json()["ticket"],
                results=[{"name":"sms_list","rows":["synthetic-private-source"]}])
    assert (await server.post(url,headers=headers,json=signed(path,**review))).status_code==404
    res=await server.post(url,headers=headers,json=signed(path,key=k,**review))
    assert (await server.post(url,headers=headers,json=signed(path,key=k,**review))).status_code==403
    assert res.json()["answer"]=="1건"
    db=server.gateway.db
    async with db.lock:
        for table in ("turns","tool_jobs","scheduled_tool_runs"):
            assert not await db.one(f"SELECT 1 FROM {table}")


async def test_invalid_plans():
    for call in ({"name":"sms_delete","arguments":{}},
                 {"name":"sms_list","arguments":{"limit":10000}},
                 {"name":"sms_list","arguments":{"admin":True}}):
        with pytest.raises(ValueError):
            mobile_data.parse_plan(json.dumps({"calls":[call]}),{"sms_list"})


async def test_reject_shared_and_disabled_tools(server,monkeypatch):
    path=await session(server)
    sid=path.split("/")[-1]
    db=server.gateway.db
    headers=dict(KEY, **{"X-Marui-Client":"android-native"})
    async with db.tx():
        await db.run("INSERT INTO friendships VALUES(?,?,?,?,?,?,?,?)",
                     ("friend","first","second","accepted",sid,1,1,1))
    url=path+"/mobile"
    assert (await server.post(url,headers=headers,json=signed(path,action="bind"))).status_code==403
    async with db.tx():
        await db.run("DELETE FROM friendships")
        await db.run("INSERT INTO tool_rules VALUES(?,?,?)",("first",1,json.dumps({
            "gateway.sms_list":{"key":"disabled"}})))
    assert (await server.post(url,headers=headers,json=signed(path,action="bind",
            scheduled=True,kind="sms"))).status_code==403


async def test_skill_cannot_restore_disabled_operation():
    from app.mobile_sdk import presets, expand
    skill={"files":[{"path":"references/mobile-tools.json","content":json.dumps([
        dict(name="mobile_card",operation="sms_list",arguments={"source":"100"},description="issuer")])}]}
    assert not presets(skill,{"notification_list"})
    calls=expand([dict(name="mobile_card",arguments={"source":"200"})],presets(skill,{"sms_list"}))
    assert calls==[dict(name="sms_list",arguments={"source":"100"})]


async def test_installation_separation_and_expiration(server):
    from app import schedules
    path=await session(server)
    headers=dict(KEY, **{"X-Marui-Client":"android-native"})
    k=ec.generate_private_key(ec.SECP256R1())
    url=path+"/mobile"
    req=signed(path,key=k,action="retention",days=60)
    device,_=mobile_data.verify(req,time.time())
    assert (await server.post(url,headers=headers,json=req)).json()=={"days":60}
    db=server.gateway.db
    async with db.tx():
        await db.run("INSERT INTO mobile_results VALUES(?,?,?,?,?)",
                     ("first",device,path.split("/")[-1],1,db.key_cipher.encrypt(b'{"answer":"private"}')))
    assert (await server.post(url,headers=headers,json=signed(path,action="history"))).json()["items"]==[]
    same=await server.post(url,headers=headers,json=signed(path,key=k,action="history"))
    assert same.json()["items"][0]["answer"]=="private"
    async with db.tx():
        await db.run("UPDATE mobile_installations SET seen=0")
    await schedules.tick(server.gateway)
    assert await db.one("SELECT * FROM mobile_results") is None


@pytest.mark.parametrize("initial",[None,"","preserve this"])
async def test_shared_rule_once(tmp_path,initial):
    from app import keys, general_context
    from app.store import Store
    db=Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            owner,_=await keys.issue(db,"test",default_instructions=initial)
            await keys.rotate(db,owner)
    finally:
        await db.close()
    db=Store(tmp_path)
    await db.open()
    try:
        current=db.general_context.instructions(owner)
        assert general_context.MOBILE_RULE not in current
        assert general_context.MOBILE_SCHEDULE_RULE not in current
        assert "phone_edit" not in current
        assert general_context.SYSTEM_POLICY.count("phone_edit")==1
        if initial:
            assert initial in current
    finally:
        await db.close()


async def test_session_transition_and_proof(server,monkeypatch):
    path=await session(server)
    key=ec.generate_private_key(ec.SECP256R1())
    async def model(*args, **kwargs):
        return '{"calls":[{"name":"notification_list","arguments":{}}]}'
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    headers={**KEY,"X-Marui-Client":"android-native"}
    r=await server.post(path+"/mobile",headers=headers,json=signed(path,key=key,action="plan",private=True))
    assert r.status_code==200, r.text
    assert (await server.get(path+"/history",headers=KEY)).status_code==404
    assert (await server.get("/v1/sessions/automation/overview",headers=KEY)).json()["sessions"]==[]
    assert (await server.get("/v1/sessions/automation/tools/"+path.split("/")[-1],headers=KEY)).status_code==404
    assert (await server.get(path,headers=headers)).status_code==404
    assert (await server.get("/v1/sessions",headers=KEY)).json()["data"]==[]
    assert (await server.get("/v1/sessions/latest-general",headers=KEY)).json()["session_id"] is None
    assert (await server.post(path+"/mobile",headers=headers,json=signed(path,action="history"))).status_code==404
    proof=json.dumps(signed(path,key=key,method="GET",path=path))
    h={**KEY,"X-Marui-Proof":proof}
    assert (await server.get(path,headers=h)).status_code==200
    assert (await server.get(path,headers=h)).status_code==404


async def test_scheduled_read_is_device_owned_and_once_only(server, monkeypatch):
    path=await session(server)
    url=path+"/mobile"
    key=ec.generate_private_key(ec.SECP256R1())
    headers={**KEY,"X-Marui-Client":"android-native"}
    schedule=dict(id=str(uuid4()),clock="18:30",hours=6,missed=2,multiple=1,notify=True)
    params=dict(scheduled=True,schedule=schedule,kind="both",due=int(time.time()))
    async def send(action,device=key,**extra):
        return await server.post(url,headers=headers,json=signed(path,key=device,action=action,**params,**extra))
    async def model(service,turn,text,*,instructions):
        if instructions==mobile_data.PLAN:
            assert all(not t["name"].endswith("delete") for t in json.loads(text)["tools"])
            return '{"calls":[{"name":"sms_list","arguments":{}}]}'
        return "1건"
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    assert (await send("plan")).status_code==403
    binding=await send("bind")
    assert binding.status_code==200, binding.text
    params["revision"]=binding.json()["revision"]
    assert (await send("plan",ec.generate_private_key(ec.SECP256R1()))).status_code==403
    reply=await send("plan")
    assert reply.status_code==200,reply.text
    result=await send("review",ticket=reply.json()["ticket"],results=[{"name":"sms_list","rows":[]}])
    assert result.status_code==200,result.text
    assert (await send("plan")).status_code==403
    params["due"]+=1
    schedule["hours"]=10
    assert (await send("plan")).status_code==403
    assert (await send("unbind")).status_code==200
    assert not await server.gateway.db.one("SELECT 1 FROM mobile_schedules")


async def test_cookie_web_cannot_read_private_history(server,monkeypatch):
    path=await session(server)
    web={"Origin":"https://test","X-Chat-Client":"web"}
    login=await server.post("https://test/v1/browser/login",headers={**KEY,**web})
    assert login.status_code==200
    async def model(*args,**kwargs):
        return '{"calls":[{"name":"sms_list","arguments":{}}],"preview":true}'
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    native={**web,"X-Marui-Client":"android-native"}
    response=await server.post("https://test"+path+"/mobile",headers=native,json=signed(path,action="plan"))
    assert response.status_code==200,response.text
    assert (await server.get("https://test"+path+"/history",headers=web)).status_code==404
    assert (await server.get("https://test/v1/sessions",headers=web)).json()["data"]==[]


def native_headers(key, endpoint, method="POST"):
    proof = signed(endpoint, key=key, method=method, path=endpoint, native_chat=1)
    return {**KEY,"X-Marui-Client":"android-native","X-Marui-Proof":json.dumps(proof)}


@pytest.mark.parametrize("analyze",[False,True])
async def test_general_chat_device_tool_round_trip(server,monkeypatch,analyze):
    import asyncio
    key=ec.generate_private_key(ec.SECP256R1())
    path=await session(server, model="test")
    url=path+"/chat"
    async def review(service,session,text,*,instructions):
        assert instructions == mobile_data.REVIEW and "private-marker" in text
        return "summary-only"
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",review)
    args={"analysis":"요약"} if analyze else {}
    resp=await server.post(url,headers=native_headers(key,url),json={"message":"mobile-probe "+json.dumps(args),"async":True})
    assert resp.status_code in (200,202),resp.text
    tid=resp.json()["turn_id"]
    endpoint=path+"/turns/"+tid+"/events"
    stream=asyncio.create_task(server.get(endpoint+"?work=true",headers=native_headers(key,endpoint,"GET")))
    try:
        async with asyncio.timeout(10):
            while True:
                channel=server.gateway.mobile_channels.get(tid)
                if channel and channel.pending:
                    call,future=next(iter(channel.pending.values()))
                    if call.get("sent"):
                        break
                if stream.done():
                    pytest.fail((await stream).text[:500])
                await asyncio.sleep(.02)
        assert call["name"]=="sms_list" and call["analyze"] is analyze
        body=dict(action="chat_result",turn=tid,call=call["call"],result={"count":2,"more":False})
        if analyze:
            body["result"]["rows"]=[{"body":"private-marker"},{"body":"second-marker"}]
        mobile=path+"/mobile"
        headers={**KEY,"X-Marui-Client":"android-native"}
        assert (await server.post(mobile,headers=headers,json=signed(path,**body))).status_code==403
        assert not future.done()
        res=await server.post(mobile,headers=headers,json=signed(path,key=key,**body))
        assert res.status_code==200,res.text
        result=await asyncio.wait_for(stream,10)
        assert result.text.count("event: mobile.call")==1
        assert "turn.completed" in result.text, result.text[-500:]
        assert (await server.get(path+"/history",headers=KEY)).status_code==404
        history=await server.get(path+"/history",headers=native_headers(key,path+"/history","GET"))
        assert "local_records" in history.text, history.text[:500]
        if analyze:
            assert "summary-only" in history.text
            assert "private-marker" not in history.text+result.text
        assert not await server.gateway.db.one("SELECT 1 FROM events WHERE event_type='mobile.call'")
        assert tid not in server.gateway.mobile_channels
    finally:
        stream.cancel()
        await asyncio.gather(stream,return_exceptions=True)





@pytest.mark.parametrize("previous", [True, False])
async def test_mobile_rule_upgrade_preserves_personal_text(server,previous):
    from app import general_context as gc
    db=server.gateway.db
    db.general_context.write_instructions("first","개인 문구\n"+gc.LEGACY_MOBILE_RULE+"\n사용자 설정\n"+(gc.PREVIOUS_SCHEDULE_RULE if previous else gc.LEGACY_SCHEDULE_RULE))
    db.general_context.write_markdown("first",gc.SCHEDULE_DOCUMENT,(gc.PREVIOUS_PHONE_GUIDE if previous else gc.LEGACY_PHONE_GUIDE)+"\n내 예약 메모")
    async with db.tx():
        await db.apply_shared_instructions("first")
        await db.apply_shared_instructions("first")
    value=db.general_context.instructions("first")
    assert value == "개인 문구\n사용자 설정\n"
    assert db.general_context.markdown("first",gc.SCHEDULE_DOCUMENT)==gc.PHONE_DOCUMENT_RULE+"\n내 예약 메모"
    assert gc.SYSTEM_POLICY.count(gc.MOBILE_RULE) == gc.SYSTEM_POLICY.count(gc.MOBILE_SCHEDULE_RULE) == 1


async def test_recheck_mobile_deletion_and_expire_on_cancellation(server):
    import asyncio
    from app import mobile_chat
    path = await session(server)
    sid = path.split("/")[-1]
    service = server.gateway
    key = ec.generate_private_key(ec.SECP256R1())
    device,_ = mobile_data.verify(signed(path,key),time.time())
    turn = dict(turn_id="fixture",owner_id="first",session_id=sid)
    channel = service.mobile_channels["fixture"] = mobile_chat.Channel("first",sid,device)
    for flag in ("automation_kind","archived","read_only_plan"):
        assert not mobile_chat.available(service,dict(turn,**{flag:True}))
    stop = asyncio.Event()
    task = asyncio.create_task(mobile_chat.invoke(service,turn,stop,"sms_delete",{"query":"example"}))
    try:
        async with asyncio.timeout(3):
            while not channel.pending:
                await asyncio.sleep(.02)
        assert channel.next_event("other") is None
        call=channel.next_event(device)
        assert channel.next_event(device) is None
        async with service.db.tx():
            await service.db.run("INSERT INTO tool_rules VALUES(?,?,?)",
                ("first",1,json.dumps({"gateway.sms_delete":{"key":"disabled"}})))
        check=signed(path,key,action="chat_check",turn="fixture",call=call["call"],result={})
        assert (await server.post(path+"/mobile",headers={**KEY,"X-Marui-Client":"android-native"},
                                  json=check)).status_code==403
        assert not await service.db.one("SELECT 1 FROM mobile_sessions")
    finally:
        stop.set()
        ok,feedback=await task
        assert not ok and json.loads(feedback)["retry"] is False
        assert not channel.pending
        service.mobile_channels.pop("fixture")


async def test_shared_session_cannot_call_even_if_channel_survives(server):
    from app import mobile_chat
    path = await session(server)
    sid = path.split("/")[-1]
    db=server.gateway.db
    channel = mobile_chat.Channel("first",sid,"device")
    async with db.tx():
        assert await mobile_chat.allowed(db,channel,"sms_list")
        await db.run("INSERT INTO friendships VALUES(?,?,?,?,?,?,?,?)",
                     ("friend","first","second","accepted",sid,1,1,1))
        assert not await mobile_chat.allowed(db,channel,"sms_list")


async def test_legacy_toggle_cannot_block_normal_chat(server,monkeypatch):
    path=await session(server)
    async def fail(*args,**kwargs):
        pytest.fail("legacy proposal issued an extra model call")
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",fail)
    result = await server.post(path+"/mobile", headers={**KEY,"X-Marui-Client":"android-native"},
                               json=signed(path,action="route"))
    assert result.json()=={"mobile":False}


async def test_schedule_options_require_native_proof_and_allowed_tools(server):
    path = await session(server)
    endpoint = "/v1/sessions/automation/tools/" + path.split("/")[-1]
    key = ec.generate_private_key(ec.SECP256R1())
    web = await server.get(endpoint, headers=KEY)
    assert web.status_code == 200 and "device_tools" not in web.json()
    native = await server.get(endpoint, headers=native_headers(key, endpoint, "GET"))
    assert native.json()["device_tools"] == ["notification", "sms"]
    db = server.gateway.db
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES(?,?,?)",
                     ("first", 1, json.dumps({"gateway.sms_list": {"key": "disabled"}})))
    restricted = await server.get(endpoint, headers=native_headers(key, endpoint, "GET"))
    assert restricted.json()["device_tools"] == ["notification"]
    async with db.tx():
        await db.run("INSERT INTO friendships VALUES(?,?,?,?,?,?,?,?)",
                     ("friend", "first", "second", "accepted", path.split("/")[-1], 1, 1, 1))
    shared = await server.get(endpoint, headers=native_headers(key, endpoint, "GET"))
    assert shared.status_code == 200 and "device_tools" not in shared.json()


@pytest.mark.parametrize("repeat", ["once","daily","interval","automation"])
async def test_chat_schedule_confirmation_and_receipt(server, repeat):
    automate = repeat == "automation"
    if automate:
        repeat = "interval"
    import asyncio
    key = ec.generate_private_key(ec.SECP256R1())
    path = await session(server, model="test")
    url = path+"/chat"
    headers = {**KEY, "X-Marui-Client":"android-native"}
    proof = signed(url, key, method="POST", path=url, native_chat=1, mobile_schedule=3 if automate else 2 if repeat=="interval" else 1)
    args = dict(kind="both", repeat=repeat, clock="23:30", title="하루 요약", goal="today", notify=True)
    if repeat=="once":
        from datetime import datetime, timedelta
        from app.schedules import KST
        args["date"]=(datetime.now(KST)+timedelta(days=1)).date().isoformat()
    request=args
    if repeat=="interval":
        rule=dict(at="2099-01-01T23:30:00+09:00",repeat=repeat,interval_minutes=60,days=[],limit=4)
        request=dict(action="create",specs=[dict(**rule,kind="tool",location="this_phone",title=args["title"],
                                                 tool=dict(kind="both",goal="today"))])
        args.pop("repeat")
        args["rule"]=rule
        if automate:
            request["specs"][0]["tool"]["automate"]=args["automate"]=True
    resp = await server.post(url, headers={**headers,"X-Marui-Proof":json.dumps(proof)},
                             json={"message":"schedule-device-probe "+json.dumps(request),"async":True})
    tid = resp.json()["turn_id"]
    endpoint = path+"/turns/"+tid+"/events"
    stream = asyncio.create_task(server.get(endpoint+"?work=true",headers=native_headers(key,endpoint,"GET")))
    async def post(action, **extra):
        return await server.post(path+"/mobile",headers=headers,json=signed(path,key,action=action,turn=tid,**extra))
    try:
        async with asyncio.timeout(12):
            while True:
                channel = server.gateway.mobile_channels.get(tid)
                if channel and channel.pending:
                    call, future = next(iter(channel.pending.values()))
                    if call.get("sent"):
                        break
                if stream.done():
                    pytest.fail((await stream).text[-800:])
                await asyncio.sleep(.02)
        assert call["name"]=="mobile_schedule" and call["arguments"]==args
        token = call["call"]
        receipt = dict(saved=True,id=call["schedule_id"])
        assert (await post("chat_result",call=token,result=receipt)).status_code==403
        assert not future.done()
        spec = dict(id=receipt["id"],clock="23:30",hours=6,missed=2,multiple=1,notify=True)
        if repeat=="once":
            spec["date"]=args["date"]
        params = dict(scheduled=True,schedule=spec,kind="both")
        if repeat=="interval":
            spec["rule"]=dict(rule,interval_minutes=1)
            assert (await post("bind",call=token,**params)).status_code==403
            spec["rule"]=rule
            if automate:
                assert (await post("bind",call=token,**params)).status_code==403
                spec["automate"]=True
        assert (await post("bind",call="wrong",**params)).status_code==403
        assert (await post("bind",call=token,**dict(params,kind="sms"))).status_code==403
        assert not await server.gateway.db.one("SELECT 1 FROM mobile_schedules")
        binding = await post("bind",call=token,**params)
        assert binding.status_code==200,binding.text
        assert (await post("chat_result",call=token,result=receipt)).status_code==200
        result=await asyncio.wait_for(stream,10)
        assert "turn.completed" in result.text and result.text.count("event: mobile.call")==1
        assert await server.gateway.db.one("SELECT 1 FROM mobile_schedules WHERE clock='23:30'")
        assert not await server.gateway.db.one("SELECT 1 FROM scheduled_tool_runs")
        assert (await server.get(path+"/history",headers=KEY)).status_code==404
        history=await server.get(path+"/history",headers=native_headers(key,path+"/history","GET"))
        assert "this_phone" in history.text and receipt["id"] in history.text
        messages = "/v1/sessions/automation/messages"
        query = messages+"?sid="+path.split("/")[-1]
        ordinary = await server.get(query, headers=native_headers(key,messages,"GET"))
        assert "device_schedule_ids" not in ordinary.json()
        lookup = query+"&device_links=true"
        linked = await server.get(lookup,headers=native_headers(key,messages,"GET"))
        assert linked.json()["device_schedule_ids"] == [receipt["id"]]
        assert not linked.json()["data"]
        other_device = ec.generate_private_key(ec.SECP256R1())
        for blocked in (KEY, OTHER, native_headers(other_device,messages,"GET")):
            assert receipt["id"] not in (await server.get(lookup,headers=blocked)).text
        async with server.gateway.db.tx():
            await server.gateway.db.run("INSERT INTO friendships VALUES(?,?,?,?,?,?,?,?)",
                ("friend","first","second","accepted",path.split("/")[-1],1,1,1))
        assert receipt["id"] not in (await server.get(lookup,headers=native_headers(key,messages,"GET"))).text
    finally:
        stream.cancel()
        await asyncio.gather(stream,return_exceptions=True)


async def test_schedule_unsupported_disabled_and_cancelled(server):
    import asyncio
    from app import mobile_chat
    path=await session(server)
    service=server.gateway
    turn=dict(turn_id="fixture",owner_id="first",session_id=path.split("/")[-1])
    channel=service.mobile_channels["fixture"]=mobile_chat.Channel("first",turn["session_id"],"device")
    signal=asyncio.Event()
    args=dict(title="요약",kind="both",repeat="daily",clock="23:30",goal="review")
    async def invoke(**changes):
        return await mobile_chat.invoke(service,turn,signal,"mobile_schedule",dict(args,**changes))
    assert "mobile_schedule" not in [s["name"] for s in mobile_chat.specs(service,turn)]
    assert not (await invoke())[0]
    channel.scheduling=True
    async with service.db.tx():
        await service.db.run("INSERT INTO automation_settings(owner_id,config) VALUES(?,?)",
                             ("first",json.dumps({"chat":False})))
    assert not (await invoke())[0]
    async with service.db.tx():
        await service.db.run("DELETE FROM automation_settings WHERE owner_id=?",("first",))
    assert not (await invoke(clock="25:30"))[0]
    assert not (await invoke(repeat="once"))[0]
    assert not (await invoke(repeat="once", date="2000-01-01"))[0]
    assert not (await invoke(date="2099-01-01"))[0]
    async with service.db.tx():
        await service.db.run("INSERT INTO tool_rules VALUES(?,?,?)",
                             ("first",1,json.dumps({"gateway.sms_list":{"key":"disabled"}})))
    assert not (await invoke())[0]
    task=asyncio.create_task(invoke(kind="notification"))
    async with asyncio.timeout(3):
        while not channel.pending:
            await asyncio.sleep(.02)
    call=channel.next_event("device")
    async with service.db.tx():
        future, result = await mobile_chat.reply(service,"first",turn["session_id"],"device",
            dict(turn="fixture",call=call["call"],action="chat_result",result=dict(error="mobile_cancelled")))
        future.set_result(result)
    assert not (await task)[0]
    assert not (await invoke(kind="notification"))[0]
    assert not await service.db.one("SELECT 1 FROM mobile_sessions")
    assert not await service.db.one("SELECT 1 FROM mobile_schedules")
    service.mobile_channels.pop("fixture")


async def test_one_time_schedule_only_accepts_confirmed_kst_occurrence(server,monkeypatch):
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    from app import scheduled_tools
    from app.schedules import KST
    path = await session(server)
    key = ec.generate_private_key(ec.SECP256R1())
    headers = {**KEY,"X-Marui-Client":"android-native"}
    target = (datetime.now(KST)+timedelta(days=1)).replace(hour=1,minute=50,second=0,microsecond=0)
    due = int(target.timestamp())
    params = dict(kind="sms",scheduled=True,schedule=dict(
        id=str(uuid4()),clock="01:50",date=target.date().isoformat(),hours=6,missed=2,multiple=1,notify=True))
    async def post(action, at):
        return await server.post(path+"/mobile",headers=headers,json=signed(
            path,key,action=action,due=at,**params))
    async def model(service,turn,text,*,instructions):
        assert instructions==mobile_data.PLAN
        return '{"calls":[{"name":"sms_list","arguments":{}}],"preview":true}'
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    bound = await post("bind",due)
    assert bound.status_code==200, bound.text
    params["revision"]=bound.json()["revision"]
    monkeypatch.setattr(scheduled_tools,"time",SimpleNamespace(time=lambda:due+86400))
    assert (await post("plan",due-60)).status_code==403
    assert (await post("plan",due)).status_code==200
    assert (await post("plan",due)).status_code==403
    assert (await post("plan",due+86400)).status_code==403


async def test_phone_interval_cursor_and_completion(server,monkeypatch):
    from datetime import datetime
    from app import scheduled_tools
    from app.recurrence import KST
    path=await session(server)
    headers={**KEY,"X-Marui-Client":"android-native"}
    key=ec.generate_private_key(ec.SECP256R1())
    first=int(time.time()//60)*60+60
    at=datetime.fromtimestamp(first,KST)
    schedule=dict(id=str(uuid4()),clock=at.strftime("%H:%M"),hours=6,missed=2,multiple=1,notify=True,
                  rule=dict(at=at.isoformat(),repeat="interval",interval_minutes=60,limit=2))
    async def send(action,**extra):
        body=signed(path,key,action=action,scheduled=True,schedule=schedule,kind="both",**extra)
        return await server.post(path+"/mobile",headers=headers,json=body)
    async def model(service,turn,text,*,instructions):
        if instructions==mobile_data.PLAN:
            return '{"calls":[{"name":"sms_list","arguments":{}}]}'
        return "검토 완료"
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    from types import SimpleNamespace
    clock=SimpleNamespace(time=lambda:first-10)
    monkeypatch.setattr(scheduled_tools,"time",clock)
    binding=await send("bind")
    assert binding.json()["next"]==first
    assert (await send("window")).json()["due"]==0
    assert (await send("plan",due=first)).status_code==403
    for n in range(2):
        due=first+3600*n
        clock.time=lambda:due+5
        slot=(await send("window")).json()
        assert (slot["start"],slot["due"],slot["next"],slot["remaining"])==(due-3600,due,due+3600 if not n else 0,1-n)
        assert (await send("plan",due=due-1)).status_code==403
        plan=await send("plan",due=due)
        assert plan.status_code==200,plan.text
        result=await send("review",due=due,ticket=plan.json()["ticket"],results=[{"name":"sms_list","rows":[]}])
        assert result.status_code==200,result.text
        assert (await send("plan",due=due)).status_code==403
    assert (await send("window")).json()["next"]==0
    assert (await send("unbind")).status_code==200
    assert not await server.gateway.db.one("SELECT 1 FROM mobile_recurrences")


async def test_phone_missed_slots_and_month_end():
    from app.scheduled_tools import DeviceSchedule,device_window
    from datetime import datetime
    first=int(datetime.fromisoformat("2028-01-31T12:00:00+09:00").timestamp())
    spec=DeviceSchedule(id=str(uuid4()),clock="12:00",hours=6,missed=1,multiple=2,notify=True,
                        rule=dict(at="2028-01-31T12:00",repeat="monthly",until="2028-02-29T12:00"))
    slot=device_window(spec,first,None,first+60*86400)
    assert slot==dict(start=first-86400,due=first+29*86400,next=0,remaining=None)
    spec.rule.repeat="interval"
    spec.rule.interval_minutes=60
    spec.rule.until=None
    spec.missed=2
    now=first+10*3600+1
    for mode,start,due in [(0,4,5),(1,9,10),(2,4,10)]:
        spec.multiple=mode
        assert device_window(spec,first,3,now)==dict(start=first+3600*start,due=first+3600*due,
                                                    next=first+3600*(due+1),remaining=2)


async def test_phone_contract_only_on_supported_private_channel(server):
    import asyncio
    from app import mobile_chat, schedule_contract, schedules
    service=server.gateway
    sid=(await session(server)).split("/")[-1]
    turn=dict(turn_id="shared-rule",owner_id="first",session_id=sid,input=json.dumps("예약"))
    spec=dict(kind="tool",location="this_phone",title="검토",at="2099-02-01T12:00",repeat="interval",
              interval_minutes=60,tool=dict(kind="both",goal="검토"))
    async def rejected(*specs):
        ok,_=await schedules.agent_tool(service,turn,dict(action="create",specs=list(specs)),signal=asyncio.Event())
        assert not ok
    await rejected(spec)
    channel=service.mobile_channels[turn["turn_id"]]=mobile_chat.Channel("first",sid,"phone",scheduling=1)
    await rejected(spec)
    channel.scheduling=2
    guide=mobile_chat.schedule_spec(service,turn,schedule_contract.GENERAL_SPEC)["description"]
    assert "interval_minutes" in guide and "this_phone" in guide and "mobile_schedule" not in guide
    assert "automate=true" not in guide
    await rejected(dict(spec,tool=dict(spec["tool"], automate=True)))
    channel.scheduling=3
    assert "automate=true" in mobile_chat.schedule_spec(service,turn,schedule_contract.GENERAL_SPEC)["description"]
    await rejected(spec,dict(kind="message",content="추가"))
    await rejected(dict(spec,interval_minutes=0))
    await rejected(dict(spec,days=[],repeat="custom",interval_minutes=None))
    await rejected(dict(spec,until="2099-01-01T12:00"))
    assert not channel.pending
    assert not await service.db.one("SELECT 1 FROM mobile_schedules")
    assert not await service.db.one("SELECT 1 FROM schedules")


async def test_migrate_expired_phone_schedule_and_resume_after_deletion(server, monkeypatch):
    from datetime import datetime
    from app import schedules
    from app.recurrence import KST

    path = await session(server)
    origin = path.split("/")[-1]
    key = ec.generate_private_key(ec.SECP256R1())
    headers = {**KEY, "X-Marui-Client":"android-native"}
    job = dict(id=str(uuid4()), clock="23:50", hours=6, missed=2, multiple=1, notify=True,
               rule=dict(at="2026-12-28T23:50", repeat="daily"))
    def body(action, **extra):
        return signed(path, key, action=action, scheduled=True, schedule=job, kind="both", **extra)

    async def send(action, **extra):
        return await server.post(path+"/mobile", headers=headers, json=body(action, **extra))

    device, _ = mobile_data.verify(body("options"), time.time())
    db = server.gateway.db
    due = int(datetime(2026,12,28,23,50,tzinfo=KST).timestamp())
    async with db.tx():
        await db.run("UPDATE sessions SET status='expired',instructions='private' WHERE session_id=?", (origin,))
        await db.run("INSERT INTO mobile_installations VALUES(?,?,0,30)", ("first",device))
        await db.run("INSERT INTO mobile_sessions VALUES(?,?)", (origin,device))
        address = ("first", device, origin, job["id"])
        await db.run("INSERT INTO mobile_schedules VALUES(?,?,?,?,?,?,?)", (*address,"old","23:50",due-86400))
        await db.run("INSERT INTO mobile_recurrences VALUES(?,?,?,?,?,?,?,?)",
                     (*address,json.dumps(job["rule"]),due,3,due))
        await mobile_data.migrate_schedules(db)
        await mobile_data.migrate_schedules(db)
        rows = await db.all("""SELECT s.*,m.binding,m.last_due,r.pending,r.remaining,r.next_due
            FROM mobile_schedules m JOIN mobile_recurrences r USING(owner,device,sid,id)
            JOIN sessions s ON s.session_id=m.sid""")
        assert len(rows)==1
        row = rows[0]
        sid = row["session_id"]
        assert sid != origin and not row["instructions"] and row["status"]=="active"
        assert row["binding"]=="old" and row["last_due"]==due-86400
        assert row["pending"]==row["next_due"]==due and row["remaining"]==3
        await db.run("DELETE FROM sessions WHERE session_id=?", (origin,))
    await schedules.tick(server.gateway)
    assert (await server.get("/v1/sessions/"+sid, headers=KEY)).status_code==404
    assert "sms" in (await send("options")).json()["device_tools"]
    assert (await send("pause")).status_code==200
    assert (await send("window")).status_code==403
    assert (await send("options")).status_code==200
    job["rule"]["limit"]=3
    now=max(int(time.time()),due+60)
    from app import scheduled_tools
    from types import SimpleNamespace
    clock=SimpleNamespace(time=lambda:now)
    monkeypatch.setattr(scheduled_tools,"time",clock)
    first=(await send("bind")).json()["next"]
    assert first>now
    assert (await send("window")).json()["due"]==0
    clock.time=lambda:first+1
    assert (await send("window")).json()["due"]==first

    async def model(service,turn,text,*,instructions):
        assert turn["session_id"]==sid
        assert not json.loads(text)["session_instructions"]
        if instructions==mobile_data.PLAN:
            return '{"calls":[{"name":"notification_list","arguments":{}}]}'
        return "검토 완료"
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    plan=await send("plan",due=first)
    result=await send("review",due=first,ticket=plan.json()["ticket"],
                      results=[{"name":"notification_list","rows":[]}])
    assert result.json()["answer"]=="검토 완료"
    assert (await send("plan",due=first)).status_code==403
    assert (await send("unbind")).status_code==200
    assert not await db.one("SELECT 1 FROM sessions WHERE session_id=?", (sid,))
    assert (await send("options")).json()=={"reconnect":True}
    assert not await db.one("SELECT 1 FROM mobile_executions")
    assert (await send("window", release_completed=True)).status_code==404
    path=await session(server)
    assert (await send("bind")).json()["next"]>first
    assert (await send("pause")).status_code==200
    assert (await send("unbind")).status_code==200
    assert not await db.one("SELECT 1 FROM mobile_executions")
