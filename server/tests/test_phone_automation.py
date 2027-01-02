import asyncio
import json
import shutil
import sqlite3
import time
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app import mobile_data, mobile_automation, scheduled_tools
from app.recurrence import KST
from app.store import Store
from test_gateway import KEY, server
from test_mobile import signed
from test_tool_execution import LIB, save
from test_scheduled_tools import prepare, manual_queue

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("mode", ["read_error", "chain", "echo", "unknown", "unlisted", "pause", "limit", "revoked", "read_stop", "partial", "denied", "legacy", "negative", "unverified"])
async def test_phone_review_queue(server, monkeypatch, manual_queue, mode, tmp_path):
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
        if instructions == mobile_data.PLAN+"\n"+mobile_automation.PLAN_SCOPE:
            option = json.loads(text)["eligible"][0]
            assert body not in text and option["tool_id"]==spec["tool"]["tool_id"]
            scope = [dict(tool_id=option["tool_id"],version=option["version"],effect=effect,
                          fixed={"n":n},fields=[]) for n,effect in (
                (3,"write" if mode in ("unknown","partial","negative","unverified") else "read"),(4,"write"),
                (5,"read"),(6,"read"),(7,"read"))]
            return json.dumps(dict(calls=[dict(name=k+"_list",arguments={}) for k in ("sms","notification")],
                                   scope=scope))
        if instructions == mobile_automation.EXTRACT:
            records = json.loads(text)["records"]
            assert records[-1]["received_at"].endswith("+09:00")
            return json.dumps({"facts":[{"ref":i,"values":{"n":body if mode=="echo" else 3}}
                                         for i in range(len(records))]})
        assert instructions == mobile_automation.DECIDE and body not in text
        prompt = json.loads(text)
        assert prompt["facts"][-1]["source"]=="app.example"
        assert "01012345678" not in text
        calls.append(prompt)
        if mode=="unverified" and prompt["results"]:
            return '{"action":"done","summary":"완료"}'
        if mode=="read_stop" and len(calls)==2:
            return '{"action":"stop","summary":"조회 후 보류"}'
        if mode=="partial" and prompt["results"]:
            return '{"action":"done","summary":"완료","confirmed":[0]}'
        if mode == "revoked":
            cfg = (await server.get(LIB,headers=KEY)).json()["configuration"]
            changed = await save(server,cfg,{spec["tool"]["tool_id"]:{"general":"disabled"}})
            assert changed.is_success
        if mode == "pause":
            await send("pause")
        if len(prompt["results"])==2 and mode!="limit":
            return '{"action":"done","summary":"완료","confirmed":[0,1]}'
        n = prompt["results"][-1]["arguments"]["n"]+1 if prompt["results"] else 3
        if mode=="denied":
            n = 8
        return json.dumps(dict(action="tool",refs=[0] if mode=="partial" else [0,1],**{**spec["tool"],"arguments":{"n":n},
                         "version":"a"*64 if mode=="unlisted" else spec["tool"]["version"]}))
    monkeypatch.setattr(mobile_data.auxiliary,"auxiliary",model)
    clock = SimpleNamespace(time=lambda:first-10)
    monkeypatch.setattr(scheduled_tools,"time",clock)
    assert (await send("bind")).status_code==200
    refs = [dict(kind=k,id=str(uuid4())) for k in ("sms","notification")]
    rows = [dict(name=r["kind"]+"_list",kind=r["kind"],rows=[dict(body=body,at=first*1000-500,source="app.example" if r["kind"]=="notification" else "01012345678")]) for r in refs]
    if mode=="legacy":
        sid = (await db.one("SELECT sid FROM mobile_executions"))["sid"]
        for ref in refs:
            await db.run("INSERT INTO mobile_action_records VALUES(?,?,?)",
                         (sid,mobile_automation.digest(ref["kind"]+ref["id"]),first-3600))
        # Exercise upgrade on a separate copy without restarting the fixture's running Gateway.
        copy = Store(tmp_path/"upgrade")
        copy.path.mkdir()
        shutil.copytree(db.path/"key-copy",copy.path/"key-copy")
        target = sqlite3.connect(copy.path/"gateway.sqlite3")
        try:
            await db.db.backup(target)
            target.execute("DROP TABLE mobile_action_states")
        finally:
            target.close()
        for _ in range(2):
            await copy.open()
            try:
                for table in ("mobile_schedules","mobile_recurrences","mobile_action_records"):
                    assert await copy.all(f"SELECT * FROM {table}") == await db.all(f"SELECT * FROM {table}")
                assert not await copy.all("SELECT * FROM mobile_action_states")
            finally:
                await copy.close()
    for i in range(2):
        due = first+3600*i
        for batch in rows:
            batch["rows"][0]["at"] = due*1000-500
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
                    assert (mode in ("chain","unknown","limit","negative","unverified") and not i) or mode in ("read_stop","partial","read_error")
                    assert body not in db.key_cipher.decrypt(job["payload"]).decode()
                    if mode=="read_error":
                        await db.tool_runtime.finish(job,"completed",{"ok":False,"status":"missing_total","message":body})
                    elif mode=="negative":
                        await db.tool_runtime.finish(job,"completed",{"total":0,"confirmed":False,"status":"conflict","message":body})
                    elif mode=="unknown":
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
        counts = response.json()["counts"]
        stored = await db.one("SELECT payload FROM mobile_results ORDER BY rowid DESC LIMIT 1")
        saved = json.loads(db.key_cipher.decrypt(stored["payload"]))
        assert saved["counts"] == counts and saved["failed"] == response.json()["failed"]
        assert (await db.one("SELECT next_due FROM mobile_recurrences"))["next_due"]==due+3600
        assert saved["answer"] == answer
        if mode=="read_error":
            assert response.json()["failed"] and counts["unknown"]==0
            assert "missing_total" in answer and body not in answer
            break
        if mode=="negative" and not i:
            assert "conflict" in answer and body not in answer and counts["unknown"]==2
        if mode in ("unknown","negative","unverified"):
            assert counts["unknown"] == (0 if i else 2)
            assert {r["state"] for r in await db.all("SELECT state FROM mobile_action_states")}=={"unknown"}
        if mode=="legacy":
            assert not calls and not counts["eligible"]
            continue
        if mode in ("read_stop","partial"):
            assert counts["eligible"] == (1 if mode=="partial" and i else 2)
            states = await db.all("SELECT state FROM mobile_action_states")
            if mode=="read_stop" and not i:
                assert response.json()["failed"] and {r["state"] for r in states}=={"failed"}
            else:
                assert not response.json()["failed"],answer
                assert counts["confirmed"]==(1 if mode=="partial" else 2)
                assert {r["state"] for r in states}=={"completed"}
            continue
        if mode=="limit":
            assert response.json()["failed"] and len(calls)==6 and not calls[-1]["tools"]
            assert len(await db.all("SELECT job_id FROM tool_jobs"))==5
            break
        assert response.json()["failed"] == (mode != "chain" and not i)
        if mode not in ("chain","unknown","negative","unverified"):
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


async def test_phone_scope_pins_target_operation_version_and_fields():
    tool = dict(tool_id="skill."+"a"*64,version="b"*64)
    props = dict(book={"type":"string"},mode={"enum":["lookup","append"]},row={"type":"array"})
    option = dict(**tool,schema={"properties":props},target_field="book",targets=["main","other"])
    rule = scheduled_tools.PhoneScope(**tool,fixed={"book":"main","mode":"append"},fields=["row"],effect="write")
    choices = scheduled_tools.phone_choices([option],[rule])
    assert choices[0]["targets"]==["main"]
    args = dict(book="main",mode="append",row=["2026-12-31","Example",4800])
    def effect(values):
        return scheduled_tools.phone_effect(scheduled_tools.Direct(**tool,arguments=values),choices)
    assert effect(args)=="write"
    for change in (dict(book="other"),dict(mode="lookup"),dict(extra=1)):
        with pytest.raises(PermissionError):
            effect({**args,**change})
    for field in ("book","mode"):
        with pytest.raises(PermissionError):
            scheduled_tools.phone_choices([option],[rule.model_copy(update={
                "fixed":{k:v for k,v in rule.fixed.items() if k!=field},"fields":[field,"row"]})])
    assert not scheduled_tools.phone_choices([dict(option,version="c"*64)],[rule])
    with pytest.raises(PermissionError):
        scheduled_tools.phone_choices([dict(option,targets=[])],[rule])


async def test_signed_receipt_window_and_minimal_facts():
    end = int(datetime(2026,12,31,23,40,tzinfo=KST).timestamp())
    start = end-86400
    row = dict(kind="notification",source="app.example",at=start*1000,
               body="private 1234-5678-9012-3456 purchase Example 4800")
    rows = mobile_automation.extraction_rows([row],start,end)
    values = dict(merchant="Example",amount=4800,account_match=True,settled=True)
    facts = mobile_automation.validated_facts([dict(ref=0,values=values)],rows)
    assert facts[0]["received_at"]=="2026-12-30T23:40:00+09:00"
    assert facts[0]["source"]=="app.example" and "private" not in json.dumps(facts)
    for at in (start*1000-1,end*1000,None):
        with pytest.raises(ValueError):
            mobile_automation.extraction_rows([dict(row,at=at)],start,end)
    for item in (dict(ref=1,values=values),dict(ref=0,values=dict(n="1234-5678-9012-3456"))):
        with pytest.raises(ValueError):
            mobile_automation.validated_facts([item],rows)


async def test_phone_error_never_echoes_arbitrary_tool_text():
    raw = {"error_code": "private value", "status": ["invalid"], "error": {"secret": True}}
    assert mobile_automation.tool_failure(raw) == "도구가 오류를 반환했습니다."
    assert "invalid_row" in mobile_automation.tool_failure(dict(raw, error_code="invalid_row"))
