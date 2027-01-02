import asyncio
import json
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from app import mobile_chat, mobile_data, schedules, schedule_contract
from test_mobile import signed, session, KEY, server

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("partial",[True,False])
async def test_phone_edit(server,partial):
    service = server.gateway
    path = await session(server, model="test")
    sid = path.split("/")[-1]
    key = ec.generate_private_key(ec.SECP256R1())
    headers = {**KEY, "X-Marui-Client":"android-native"}
    async def post(action, **fields):
        return await server.post(path+"/mobile",headers=headers,json=signed(path,key,action=action,**fields))
    import time
    device, _ = mobile_data.verify(signed(path,key),int(time.time()))
    turn = dict(turn_id="edit-test", owner_id="first", session_id=sid, input=json.dumps("예약 수정"))
    channel = service.mobile_channels["edit-test"] = mobile_chat.Channel("first",sid,device,scheduling=3)
    def actions():
        return mobile_chat.schedule_spec(service,turn,schedule_contract.GENERAL_SPEC)["inputSchema"]["properties"]["action"]["enum"]
    assert "phone_edit" not in actions()
    channel.scheduling = 4
    assert "phone_edit" in actions()
    jobs = []
    for i in range(2):
        spec = dict(id=str(uuid4()), clock="23:30", hours=6, missed=2, multiple=1, notify=True,
                    automate=True,rule=dict(at="2099-01-01T23:30:00+09:00",repeat="daily",limit=5))
        res = await post("bind",scheduled=True,schedule=spec,kind="notification",skill="")
        assert res.status_code == 200, res.text
        jobs.append(dict(**spec, title=f"예약{i}", session=sid, goal="today", kind="notification", skill="",
                         revision=res.json()["revision"]))
    await service.db.run("UPDATE mobile_recurrences SET remaining=2")
    async def invoke(action, specs):
        return await schedules.agent_tool(service,turn,dict(action=action,specs=specs),signal=asyncio.Event())
    async def event(action, specs):
        task = asyncio.create_task(invoke(action,specs))
        for _ in range(100):
            await asyncio.sleep(.01)
            if task.done():
                pytest.fail(str(task.result()))
            item = channel.next_event(device)
            if item:
                return item,task
        pytest.fail("missing event")
    changes = [dict(id=jobs[0]["id"],goal="new"),dict(id=jobs[1]["id"],title="생활비",notify=False,
               at="2099-01-02T10:30+09:00",repeat="weekly",goal="revised")]
    assert not (await invoke("phone_edit", changes))[0]
    call, task = await event("phone_list", [])
    async def reply(result):
        return await post("chat_result",turn="edit-test",call=call["call"],result=result)
    other=ec.generate_private_key(ec.SECP256R1())
    wrong=signed(path,other,action="chat_result",turn="edit-test",call=call["call"],result=dict(items=jobs))
    assert (await server.post(path+"/mobile",headers=headers,json=wrong)).status_code==403
    assert (await reply(dict(items=jobs))).status_code==200
    ok, raw = await task
    assert ok and len(json.loads(raw)["items"])==2 and "revision" not in raw
    for bad in [[changes[0]]*2,[dict(changes[0],automate=False)],[dict(changes[0],id=str(uuid4()))]]:
        assert not (await invoke("phone_edit",bad))[0]
    await service.db.run("UPDATE mobile_recurrences SET remaining=1")
    assert not (await invoke("phone_edit",changes))[0]
    await service.db.run("UPDATE mobile_recurrences SET remaining=2")
    call, task = await event("phone_edit",changes)
    result = dict(saved=[j["id"] for j in jobs])
    assert (await reply(result)).status_code==403
    for i, item in enumerate(call["arguments"]["items"]):
        if partial and i==1:
            result["saved"].pop()
            break
        args = dict(scheduled=True,schedule=item["schedule"],kind="notification",skill="",turn="edit-test",
                    call=call["call"],goal=changes[i]["goal"],edit=True)
        assert (await post("bind",**dict(args,goal="tampered"))).status_code==403
        res = await post("bind",**args)
        assert res.status_code==200, res.text
        assert (await post("bind",**args)).status_code==403
    assert (await reply(result)).status_code==200
    ok,raw = await task
    assert ok and json.loads(raw)["saved"]==result["saved"]
    assert json.loads(raw)["unconfirmed"]==([jobs[1]["id"]] if partial else [])
    rows=await service.db.all("SELECT id,clock,remaining FROM mobile_schedules JOIN mobile_recurrences USING(owner,device,sid,id)")
    assert len(rows)==2 and {r["clock"] for r in rows}==({"23:30"} if partial else {"23:30","10:30"})
    assert all(r["remaining"]==2 for r in rows)
    assert not await service.db.one("SELECT 1 FROM schedules")


@pytest.mark.parametrize("cancel",[False,True])
async def test_signed_chat_edit_and_cancel(server,cancel):
    from test_mobile import native_headers
    key = ec.generate_private_key(ec.SECP256R1())
    path = await session(server, model="test")
    headers = {**KEY, "X-Marui-Client":"android-native"}
    async def post(action, **fields):
        return await server.post(path+"/mobile",headers=headers,json=signed(path,key,action=action,**fields))
    spec=dict(id=str(uuid4()),clock="23:40",hours=6,missed=2,multiple=1,notify=True,
              rule=dict(at="2099-01-01T23:40:00+09:00",repeat="daily"))
    res=await post("bind",scheduled=True,schedule=spec,kind="notification",skill="")
    job=dict(**spec, title="기존", session=path.split("/")[-1],goal="today",kind="notification",skill="",
             revision=res.json()["revision"])
    origin=path
    path=await session(server, model="test")
    url=path+"/chat"
    proof=signed(url,key,method="POST",path=url,native_chat=1,mobile_schedule=3,phone_edits=True)
    change=dict(action="phone_edit",specs=[dict(clock="21:20",notify=False)])
    resp=await server.post(url,headers={**headers,"X-Marui-Proof":json.dumps(proof)},
            json={"message":"phone-edit-probe "+json.dumps(change),"async":True})
    tid=resp.json()["turn_id"]
    endpoint=path+"/turns/"+tid+"/events"
    stream=asyncio.create_task(server.get(endpoint+"?work=true",headers=native_headers(key,endpoint,"GET")))
    try:
        for op in ("phone_list","phone_edit"):
            async with asyncio.timeout(12):
                while not stream.done():
                    channel=server.gateway.mobile_channels.get(tid)
                    call=next((c for c,f in channel.pending.values() if c.get("sent") and c["operation"]==op),None) if channel else None
                    if call:
                        break
                    await asyncio.sleep(.03)
                else:
                    pytest.fail((await stream).text[-700:])
            args=dict(turn=tid,call=call["call"])
            if op=="phone_list":
                result=dict(items=[job])
            elif cancel:
                result=dict(error="mobile_cancelled")
            else:
                item=call["arguments"]["items"][0]
                binding=dict(action="bind",scheduled=True,schedule=item["schedule"],kind="notification",skill="",edit=True,**args)
                wrong=await server.post(path+"/mobile",headers=headers,json=signed(path,key,**binding))
                assert wrong.status_code==403
                res=await server.post(origin+"/mobile",headers=headers,json=signed(origin,key,**binding))
                assert res.status_code==200,res.text
                result=dict(saved=[job["id"]])
            assert (await post("chat_result",result=result,**args)).status_code==200
        text=(await asyncio.wait_for(stream,10)).text
        assert "turn.completed" in text and text.count("event: mobile.call")==2
        history=(await server.get(path+"/history",headers=native_headers(key,path+"/history","GET"))).text
        assert ("mobile_cancelled" if cancel else job["id"]) in history
        assert (await server.gateway.db.all("SELECT clock FROM mobile_schedules"))==[dict(clock="23:40" if cancel else "21:20")]
    finally:
        stream.cancel()
        await asyncio.gather(stream,return_exceptions=True)


async def test_phone_recurrence_edits():
    from app.phone_edits import proposal
    job=dict(id=str(uuid4()),clock="23:30",kind="sms",title="저녁",goal="요약",hours=3,missed=2,
             multiple=1,notify=False,rule=dict(at="2099-01-01T23:30:00+09:00",repeat="daily",limit=5))
    cursor=dict(last_due=0, remaining=3)
    for patch in (dict(clock="25:15"),dict(repeat="custom"),dict(repeat="interval"),dict(goal=" "),
                  dict(automate=True),dict(kind="both"),dict(notify=1),dict(title="x"*81),dict(goal="x"*1601)):
        with pytest.raises(ValueError):
            proposal(job,cursor,patch)
    item=proposal(job,cursor,dict(repeat="custom",days=[0,2,4],clock="15:45"))
    spec=item["schedule"]
    assert spec["rule"]["days"]==[0,2,4] and spec["rule"]["limit"]==3
    assert spec["clock"]=="15:45" and not spec["notify"] and spec["id"]==job["id"]
    assert item["title"]==job["title"] and item["goal"]==job["goal"]
    every=proposal(job,cursor,dict(repeat="interval",interval_minutes=30,limit=None))
    assert every["schedule"]["rule"]["interval_minutes"]==30 and "limit" not in every["schedule"]["rule"]
