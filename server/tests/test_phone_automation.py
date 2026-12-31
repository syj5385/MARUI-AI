import asyncio
import json
import time
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app import mobile_data, mobile_automation, scheduled_tools
from app.recurrence import KST
from test_gateway import KEY, server
from test_mobile import signed
from test_tool_execution import LIB, save
from test_scheduled_tools import prepare, manual_queue

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("mode", ["chain", "echo", "unknown", "unlisted", "pause", "limit", "revoked"])
async def test_phone_review_queue(server, monkeypatch, manual_queue, mode):
    path, _, spec = await prepare(server, monkeypatch)
    db = server.gateway.db
    headers = {**KEY,"X-Marui-Client":"android-native"}
    key = ec.generate_private_key(ec.SECP256R1())
    first = int(time.time()//60)*60+60
    at = datetime.fromtimestamp(first,KST)
    schedule = dict(id=str(uuid4()),clock=at.strftime("%H:%M"),hours=6,missed=2,multiple=1,notify=True,
                    automate=True,rule=dict(at=at.isoformat(),repeat="interval",interval_minutes=60))
    async def send(action, **extra):
        body = signed(path,key,action=action,scheduled=True,schedule=schedule,kind="both",**extra)
        return await server.post(path+"/mobile",headers=headers,json=body)

    body = "private receipt number three"
    calls = []
    async def model(service,turn,text,*,instructions):
        if instructions == mobile_data.PLAN:
            return '{"calls":[{"name":"sms_list","arguments":{}},{"name":"notification_list","arguments":{}}]}'
        if instructions == mobile_automation.EXTRACT:
            return json.dumps({"facts":[{"n":body if mode=="echo" else 3}]})
        assert instructions == mobile_automation.DECIDE and body not in text
        prompt = json.loads(text)
        calls.append(prompt)
        if mode == "revoked":
            cfg = (await server.get(LIB,headers=KEY)).json()["configuration"]
            changed = await save(server,cfg,{spec["tool"]["tool_id"]:{"general":"disabled"}})
            assert changed.is_success
        if mode == "pause":
            await send("pause")
        if len(calls)==3 and mode!="limit":
            return '{"action":"done","summary":"완료"}'
        n = prompt["results"][-1]["arguments"]["n"]+1 if prompt["results"] else 3
        return json.dumps(dict(action="tool",**{**spec["tool"],"arguments":{"n":n},
                         "version":"a"*64 if mode=="unlisted" else spec["tool"]["version"]}))
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    clock = SimpleNamespace(time=lambda:first-10)
    monkeypatch.setattr(scheduled_tools,"time",clock)
    assert (await send("bind")).status_code==200
    refs = [dict(kind=k,id=str(uuid4())) for k in ("sms","notification")]
    rows = [dict(name=r["kind"]+"_list",kind=r["kind"],rows=[dict(body=body)]) for r in refs]
    for i in range(2):
        due = first+3600*i
        clock.time = lambda:due+1
        assert (await send("window")).json()["due"]==due
        schedule.pop("automate")
        assert (await send("plan",due=due)).status_code==403
        schedule["automate"]=True
        ticket = (await send("plan",due=due)).json()["ticket"]
        task = asyncio.create_task(send("review",due=due,ticket=ticket,results=rows,refs=refs))
        async with asyncio.timeout(5):
            while not task.done():
                async with db.lock:
                    job = await db.one("SELECT * FROM tool_jobs WHERE status='queued'")
                if job:
                    assert mode in ("chain","unknown","limit") and not i
                    assert body not in db.key_cipher.decrypt(job["payload"]).decode()
                    if mode=="unknown":
                        await db.tool_runtime.finish(job,"failed",None,"unknown")
                    else:
                        await db.tool_runtime.finish(job,"completed",{"total":len(calls)+2})
                await asyncio.sleep(.01)
        response = await task
        if mode=="pause":
            assert not await db.one("SELECT 1 FROM tool_jobs")
            break
        assert response.status_code==200,response.text
        answer = response.json()["answer"]
        if mode=="limit":
            assert response.json()["failed"] and len(calls)==6 and not calls[-1]["tools"]
            assert len(await db.all("SELECT job_id FROM tool_jobs"))==5
            break
        assert response.json()["failed"] == (mode != "chain" and not i)
        if mode not in ("chain","unknown"):
            assert "중단" in answer and not await db.one("SELECT 1 FROM tool_jobs")
            break
        if not i:
            assert ("완료" if mode=="chain" else "미확인") in answer,answer
        else:
            assert "새로 처리할 기록이 없습니다" in answer
    if mode=="revoked":
        cfg = (await server.get(LIB,headers=KEY)).json()["configuration"]
        assert cfg["rules"][spec["tool"]["tool_id"]]["general"]=="disabled"
        assert not await db.one("SELECT 1 FROM mobile_action_records")
    if mode=="chain":
        assert len(calls)==3 and len(calls[-1]["results"])==2
