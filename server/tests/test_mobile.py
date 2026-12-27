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
                          goal="today", **fields))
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
    monkeypatch.setattr(mobile_data.instant,"auxiliary",mock)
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
        assert current.count(general_context.MOBILE_RULE)==1
        if initial:
            assert initial in current
    finally:
        await db.close()


async def test_session_transition_and_proof(server,monkeypatch):
    path=await session(server)
    key=ec.generate_private_key(ec.SECP256R1())
    async def model(*args, **kwargs):
        return '{"calls":[{"name":"notification_list","arguments":{}}]}'
    monkeypatch.setattr(mobile_data.instant,"auxiliary",model)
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
    monkeypatch.setattr(mobile_data.instant,"auxiliary",model)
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
    monkeypatch.setattr(mobile_data.instant,"auxiliary",model)
    native={**web,"X-Marui-Client":"android-native"}
    response=await server.post("https://test"+path+"/mobile",headers=native,json=signed(path,action="plan"))
    assert response.status_code==200,response.text
    assert (await server.get("https://test"+path+"/history",headers=web)).status_code==404
    assert (await server.get("https://test/v1/sessions",headers=web)).json()["data"]==[]


async def test_router_sees_only_question_and_no_record(server, monkeypatch):
    path=await session(server)
    async def route(service,turn,text,*,instructions):
        assert instructions==mobile_data.ROUTE
        assert json.loads(text)==dict(request="today")
        return '{"mobile":true}'
    monkeypatch.setattr(mobile_data.instant,"auxiliary",route)
    res=await server.post(path+"/mobile",headers={**KEY,"X-Marui-Client":"android-native"},
                          json=signed(path,action="route"))
    assert res.json()=={"mobile":True}
    assert not await server.gateway.db.one("SELECT 1 FROM mobile_sessions")
    assert not await server.gateway.db.one("SELECT 1 FROM mobile_results")
