import asyncio
from datetime import datetime, timedelta
import json
import time
import pytest
from app import schedules, calendar_events as cal
from test_gateway import server, KEY, OTHER, session
from test_scheduled_tools import prepare, create, due, manual_queue

pytestmark = pytest.mark.asyncio
URL = schedules.BASE+"/calendar"
EVENT = dict(title="진료", start="2032-01-31T10:00", end="2032-01-31T11:00",repeat="monthly")


async def call(client,action="list",key=KEY,**kwargs):
    r = await client.post(URL,json=dict(action=action,**kwargs),headers=key)
    assert r.status_code==200, r.text
    return r.json()


async def test_personal(server):
    path = await session(server)
    result = await call(server,"create",event=EVENT,session_id=path.split("/")[-1])
    assert result["event_id"]
    assert "error" in await call(server,"create",event=EVENT)
    assert not (await call(server,month="2032-02",key=OTHER))["items"]
    row, = (await call(server,month="2032-02"))["items"]
    assert row["start"]=="2032-02-29T10:00"
    change = {k:row[k] for k in ("event_id","revision","occurrence")}
    change["scope"]="one"
    assert "error" in await call(server,"delete",key=OTHER,change=change)
    assert "overlap" in await call(server,"create",event={**EVENT,"title":"약속"})
    assert "deleted" in await call(server,"delete",change=change)
    assert not (await call(server,month="2032-02"))["items"]
    assert "error" in await call(server,"delete",change=change)
    assert len((await call(server,month="2032-03"))["items"])==1
    await call(server,"filters",personal=False,tools=True)
    assert not (await call(server))["personal"]
    assert (await call(server,key=OTHER))["personal"]
    db=server.gateway.db
    async with db.tx():
        await db.run("DELETE FROM sessions WHERE session_id=?",(path.split("/")[-1],))
    assert (await call(server,month="2032-01"))["items"][0]["session_id"] is None


async def test_direct(server,monkeypatch,manual_queue):
    path,instant,spec=await prepare(server,monkeypatch)
    key=await create(server,path,{**spec,"repeat":"interval","interval_minutes":1,"limit":3})
    month=cal.stamp(cal.local(time.time()+7200))[:7]
    rows=(await call(server,month=month))["items"]
    assert rows[0]["schedule_id"]==key and rows[0]["count"]<=3
    assert not (await call(server,key=OTHER,month=month))["items"]
    await due(server,key)
    assert any(x.get("history") for x in (await call(server))["items"])


async def test_agent_and_alert(server):
    path = await session(server)
    sid = path.split("/")[-1]
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE sessions SET instant=1 WHERE session_id=?",(sid,))
    turn = dict(await db.one("SELECT * FROM sessions WHERE session_id=?",(sid,)),input=json.dumps("일정 등록해 줘"))
    start = cal.local(time.time()+3600)
    spec = dict(title="병원",start=cal.stamp(start),end=cal.stamp(start+timedelta(hours=1)),reminder=10)
    ok,raw=await server.gateway.call_general_tool(turn,asyncio.Event(),"calendar_create",{"event":spec})
    assert ok,raw
    assert json.loads(raw)["next_alert"]
    async with db.tx():
        await db.run("UPDATE calendar_events SET alert_at=?",(time.time()-2,))
    await schedules.tick(server.gateway)
    await schedules.tick(server.gateway)
    rows = await db.all("SELECT * FROM turns WHERE output LIKE '%일정 알림%'")
    assert len(rows)==1
    assert not (await cal.agent_tool(server.gateway,{**turn,"managed_service_id":"other"},"calendar_list",{}))[0]


async def test_calendar_chat_dispatch(server,monkeypatch):
    async def classify(*args,**kwargs):
        return '{"action":"none"}'
    monkeypatch.setattr(schedules.instant,"auxiliary",classify)
    path=await session(server,model="test")
    r=await server.post(path+"/chat",headers=KEY,json={"message":"calendar-probe "+json.dumps(EVENT)})
    assert r.is_success,r.text
    assert len((await call(server,month="2032-01"))["items"])==1,r.text


async def test_split_and_rollback(server):
    await call(server,"create",event=EVENT)
    old,=(await call(server,month="2032-02"))["items"]
    change={k:old[k] for k in ("event_id","revision","occurrence")}
    change["scope"]="future"
    assert "error" in await call(server,"update",change=change)
    assert (await call(server,month="2032-02"))["items"]==[old]
    event=dict(title="기념일",start="2032-02-29T00:00",end="2032-03-02T00:00",all_day=True,repeat="yearly")
    assert "event_id" in await call(server,"update",change=change,event=event)
    assert (await call(server,month="2032-01"))["items"][0]["title"]=="진료"
    assert (await call(server,month="2032-03"))["items"][0]["title"]=="기념일"
    assert (await call(server,month="2033-02"))["items"][0]["start"]=="2033-02-28T00:00"


async def test_move_reminder_delete_and_filter(server,monkeypatch,manual_queue):
    path,instant,tool=await prepare(server,monkeypatch)
    schedule_id=await create(server,path,tool)
    now=cal.local(time.time())+timedelta(days=3)
    event=dict(title="약속",start=cal.stamp(now),end=cal.stamp(now+timedelta(hours=1)),reminder=30)
    key=(await call(server,"create",event=event))["event_id"]
    month=event["start"][:7]
    row,=[x for x in (await call(server,month=month))["items"] if x["kind"]=="personal"]
    change={k:row[k] for k in ("event_id","revision","occurrence")}
    change["scope"]="all"
    updated={**event,"start":cal.stamp(now+timedelta(minutes=20))}
    r=await call(server,"update",event=updated,change=change)
    assert r["next_alert"]==cal.stamp(now-timedelta(minutes=10))
    assert r["event_id"]==key
    await call(server,"filters",personal=False,tools=False)
    db=server.gateway.db
    assert (await db.one("SELECT alert_at FROM calendar_events"))["alert_at"]
    assert (await db.one("SELECT status FROM schedules"))["status"]=="active"
    # A 20-minute move can cross midnight. Delete the new occurrence.
    change.update(revision=2, occurrence=r["start"][:10])
    assert (await call(server,"delete",change=change))["deleted"]==key
    assert not await db.one("SELECT 1 FROM calendar_events")
    tool_month=cal.stamp(cal.local(time.time()+7200))[:7]
    for verb,status in [("pause","paused"),("resume","active"),("delete",None)]:
        r=await server.post(path+"/schedules/"+schedule_id+"/"+verb,headers=KEY)
        assert r.is_success,r.text
        rows=(await call(server,month=tool_month))["items"]
        if status:
            assert rows[0]["status"]==status
        else:
            assert rows==[]
