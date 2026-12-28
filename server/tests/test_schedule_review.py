import asyncio
import json
import time
from datetime import datetime,timedelta
import pytest
from app import schedule_review as review, scheduled_tools as direct, schedules
from test_gateway import inbox_details, KEY, OTHER, server, session
from test_scheduled_tools import manual_queue, prepare, create, due, finish

pytestmark=pytest.mark.asyncio


def mock_model(monkeypatch,*results):
    seen=[]
    async def model(service,turn,prompt,*,instructions):
        assert instructions==review.INSTRUCTIONS
        seen.append(json.loads(prompt))
        return json.dumps(results[len(seen)-1])
    monkeypatch.setattr(review.auxiliary,"auxiliary",model)
    return seen


async def test_interval_and_clock():
    now=datetime(2026,12,18,0,30,tzinfo=schedules.KST)
    spec=schedules.Spec(title="x",content="x",at=now,repeat="interval",interval_minutes=90)
    assert spec.next_time(now.timestamp())==now.timestamp()+5400
    assert spec.next_time(now.timestamp()+9999)==now.timestamp()+10800
    assert spec.next_time(now.timestamp()-15)==now.timestamp()
    spec.until=now+timedelta(minutes=89)
    assert spec.next_time(now.timestamp()) is None
    assert review.clock_values({"a":["{{date}} {{time}}",1]},now.timestamp())=={"a":["2026-12-18 00:30:00",1]}


@pytest.mark.parametrize("automatic",[True,False])
async def test_conditional_next_and_restart(server,monkeypatch,automatic):
    path,unrelated,spec=await prepare(server,monkeypatch,approval="fixed",delivery="source")
    follow={k:spec["tool"][k] for k in ["tool_id","version"]}
    follow["arguments"]={"n":4}
    spec["tool"]["review"]=dict(goal="결과가 3이면 다음 도구를 실행",steps=[follow] if automatic else [],max_steps=1)
    decision=dict(action="next",step=1) if automatic else dict(action="tool",**follow)
    seen=mock_model(monkeypatch,dict(**decision,summary="조건 충족"),dict(action="done",summary="근거 확인"))
    gw=server.gateway
    db=gw.db
    key=await create(server,path,spec)
    row=await due(server,key)
    pending=await finish(server,row)
    assert pending["delivery"]=="review"
    if automatic:
        from app import skill_files,skill_versions
        assert (follow["tool_id"],follow["version"]) in await skill_versions.references(db,"first")
        catalog=await skill_files.load(db,"first")
        catalog["skills"][0]["files"][0]["content"]+="\n# v2"
        response=await server.put("/v1/skills",headers=KEY,json=catalog)
        assert response.is_success,response.text
    await review.review_pending(gw)
    await review.review_pending(gw)
    assert len(seen)==1 and seen[0]["goal"]=="결과가 3이면 다음 도구를 실행"
    assert json.loads(seen[0]["results"][0]["result"])=={"total":3}
    child=await db.one("select * from scheduled_tool_runs where marker=?",("review:"+row["id"],))
    assert child and child["state"]=="ready" and not child["approval_turn"],child
    await schedules.tick(gw)
    child=await db.one("select * from scheduled_tool_runs where id=?",(child["id"],))
    assert child["state"]=="queued" and child["version"]==follow["version"],child
    await finish(server,child)
    await review.review_pending(gw)
    await schedules.tick(gw)
    assert len(seen)==2 and seen[1]["remaining_steps"]==0
    assert len(await db.all("select * from tool_jobs"))==2
    assert "근거 확인" in (await db.one("select output from turns where output like '%근거 확인%'"))["output"]
    history = await inbox_details(server)
    final, = [item for item in history if item["message"]["content"]=="근거 확인"]
    assert final["schedule_result"]["source_session_id"] == path.split("/")[-1]
    assert (await db.one("select status from schedules where schedule_id=?",(key,)))["status"]=="completed"


@pytest.mark.parametrize("action",["done","stop","retry","search","bogus","next","same","unknown","cancel"])
async def test_review_limits(server,monkeypatch,action):
    path,_,spec=await prepare(server,monkeypatch,approval="fixed",delivery="source",review=dict(goal="평가",max_steps=1))
    gw=server.gateway
    db=gw.db
    item={k:spec["tool"][k] for k in ["tool_id","version","arguments"]}
    if action=="cancel":spec.update(repeat="daily")
    if action=="next":spec["tool"]["review"]["max_steps"]=0
    decision=dict(action=action,summary="검토 결과")
    if action in ("same","unknown","cancel"):
        decision.update(item,action="tool")
        if action!="same":decision["arguments"]={"n":6}
    seen=mock_model(monkeypatch,decision)
    key=await create(server,path,spec)
    row=await due(server,key)
    if action=="unknown":
        job=await db.one("select * from tool_jobs where job_id=?",(row["job_id"],))
        await db.tool_runtime.finish(job,"failed",error="execution_unknown")
        await schedules.tick(gw)
    else:
        await finish(server,row)
    if action=="cancel":
        assert (await server.post(path+"/schedules/"+key+"/pause",headers=KEY)).is_success
    await review.review_pending(gw)
    await schedules.tick(gw)
    assert len(seen)==int(action!="cancel")
    assert len(await db.all("select id from scheduled_tool_runs"))==1
    assert len(await db.all("select job_id from tool_jobs"))==1


@pytest.mark.parametrize("invalid",[True,False])
async def test_atomic_batch_and_restore(server,monkeypatch,invalid):
    path,_,spec=await prepare(server,monkeypatch,delivery="source")
    items=[dict(spec,notify=True,at=(datetime.now(schedules.KST)+timedelta(hours=i)).isoformat(),
                title="환기 "+str(i),tool=dict(spec["tool"],arguments={"n":99 if invalid and i==3 else i})) for i in [1,3]]
    from test_gateway import schedule_model
    schedule_model(monkeypatch,dict(action="create",specs=items))
    result=await server.post(path+"/chat",headers=KEY,json={"message":"환기를 한 시간 뒤 켜고 두 시간 유지해 줘"})
    assert result.is_success,result.text
    stored=(await server.get(path+"/schedules",headers=KEY)).json()["data"]
    if invalid:
        assert not stored
    else:
        assert len(stored)==2 and len(result.json()["schedules"])==2,result.text
        history=(await server.get(path+"/history",headers=KEY)).json()["data"]
        assert [x["title"] for x in history[0]["schedules"]]==["환기 1","환기 3"]
        assert not await server.gateway.db.all("SELECT * FROM tool_jobs")


async def test_agent_tool_after_discovery(server,monkeypatch,tmp_path):
    import test_gateway
    gw=server.gateway
    original=test_gateway.FAKE.read_text()
    injection='''        if text=="prepare-pair":
            assert "schedule_tools" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"schedule_tools",dict(action="list"),pair=True)
            continue
'''
    callback='''        if context.get("pair"):
            assert result["success"]
            t=output["tools"][0]
            pair=[dict(title="part"+str(n),kind="tool",delay_seconds=n*3600,
                  tool=dict(tool_id=t["tool_id"],version=t["version"],arguments={"n":n},delivery="source"))
                  for n in (1,3)]
            pair[1]["notify"]=False
            memory_call(thread,turn,"schedule_tools",dict(action="create",specs=pair),write_reference=True)
            continue
'''
    start='        if text.startswith("fixture-document "):'
    reply='        if context.get("library") == "search" and result["success"]:'
    fake=tmp_path/"test_agent.py"
    fake.write_text(original.replace(start,injection+start).replace(reply,callback+reply))
    gw.codex.command[-1]=str(fake)
    path,_,spec=await prepare(server,monkeypatch)
    async def classify(*args,**kwargs):
        return '{"action":"prepare_tools"}'
    monkeypatch.setattr(schedules.auxiliary,"auxiliary",classify)
    res=await server.post(path+"/chat",headers=KEY,json={"message":"prepare-pair"})
    assert res.is_success,res.text
    result=res.json()
    assert len(result["schedules"])==2,result
    saved=json.loads(result["message"]["content"])["saved"]
    assert [s["notify"] for s in saved]==[True,False]
    a,b=[datetime.fromisoformat(s["next_run_at"]) for s in saved]
    assert (b-a).total_seconds()==7200
    assert not await gw.db.all("SELECT * FROM tool_jobs")


@pytest.mark.parametrize("allowed",[False,True])
async def test_linked_public_search_one_step(server,monkeypatch,allowed):
    from app import skill_files,tool_development,tool_history,execution_approval
    from test_vault import candidate,modify,binding
    from test_tool_execution import save
    path,_,spec=await prepare(server,monkeypatch,delivery="source",approval="fixed",
                              review=dict(goal="공개 자료 보완",max_steps=1,allow_search=True))
    gw=server.gateway
    db=gw.db
    raw=candidate()
    raw.update(name="lookup",description="Search public pages",target_field="account",
        input_schema=dict(type="object",required=["account"],properties={"account":{"type":"string"},
            "action":{"type":"string","enum":["search"]},"query":{"type":"string"}}))
    raw["tests"][0]["input"]={"account":"fixture"}
    script=tool_development.make("first",raw)
    async with db.tx():
        lib=await skill_files.load(db,"first")
        await skill_files.save(db,"first",lib["revision"]+1,lib["skills"]+[script.skill],notify=False)
        await tool_history.record(db,"first",lib["revision"]+1,[script.skill],"test")
    cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
    assert (await save(server,cfg,{script.tool_id:{"links":["general"]}})).is_success
    await modify(db,"first","bind",**binding(script,"demo"),label="test",values={"username":"demo","password":"demo-pass"})
    desc=execution_approval.descriptor(script.tool_id,script.version,script.name,script.entry["operations"])
    async with db.tx():
        await execution_approval.remember(db,"first",desc,await execution_approval.state(db,"first",desc,"ask"))
    seen=[]
    async def model(service,session,text,*,instructions):
        data=json.loads(text)
        assert "demo-pass" not in text
        seen.append(instructions)
        if instructions==review.INSTRUCTIONS:
            return json.dumps(dict(action="search",summary="추가 검색",route=data["search_routes"][0]["name"],query="public query"))
        assert instructions==review.plan_review.CHECK_QUERY and "results" not in data
        return json.dumps({"allowed":allowed})
    monkeypatch.setattr(review.auxiliary,"auxiliary",model)
    key=await create(server,path,spec)
    row=await due(server,key)
    await finish(server,row)
    await review.review_pending(gw)
    await schedules.tick(gw)
    assert len(seen)==2
    child=await db.one("select * from scheduled_tool_runs where marker=?",("review:"+row["id"],))
    assert bool(child)==allowed
    if child:
        assert child["state"]=="queued",child
        assert json.loads(child["spec"])["tool"]["arguments"]=={"account":"demo","action":"search","query":"public query"}


async def test_multiple_direct_without_consent(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch,approval="fixed",delivery="source")
    specs=[dict(spec,notify=True,title=f"동작 {n}",at=(datetime.now(schedules.KST)+timedelta(hours=n)).isoformat(),
                tool=dict(spec["tool"],arguments={"n":n})) for n in [1,3]]
    seen=[]
    async def approve(turn,signal,request,**kwargs):
        seen.append(json.loads(request["details"]))
        return False
    from test_gateway import schedule_model
    monkeypatch.setattr(server.gateway.approvals,"request",approve)
    schedule_model(monkeypatch,dict(action="create",specs=specs))
    result=await server.post(path+"/chat",headers=KEY,json={"message":"도구로 예약"})
    assert result.is_success
    assert len((await server.get(path+"/schedules",headers=KEY)).json()["data"])==2
    assert not seen


async def test_schedule_explanation_is_read_only_and_runs_once(server, monkeypatch):
    path, target, spec = await prepare(server,monkeypatch,approval="fixed")
    gw, db = server.gateway,server.gateway.db
    sid = path.split("/")[-1]
    spec["title"] = "거실 온습도"
    db.general_context.write_instructions("first", "간결하게 알려 줘")
    db.general_context.write_instructions("second", "다른 키 전용")
    async with db.tx():
        await db.run("UPDATE sessions SET instructions='온도를 먼저' WHERE session_id=?", (sid,))
        await db.run("UPDATE sessions SET instructions='수신처 지침' WHERE session_id=?", (target,))
    row = await due(server,await create(server,path,spec))
    job = await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    await db.tool_runtime.finish(job,"completed",{"temperature_c":24.5,"humidity_pct":52,
        "_attachments":[{"name":"report.txt","content":"private attachment"}]})
    calls=[]
    async def model(service,session,text,*,instructions):
        calls.append((session,text,instructions,db.lock.locked()))
        await asyncio.sleep(.05)
        return json.dumps({"summary":"거실 온도는 24.5°C이고 습도는 52%입니다."})
    monkeypatch.setattr(review.auxiliary,"auxiliary",model)
    await asyncio.gather(schedules.tick(gw),schedules.tick(gw))
    await schedules.tick(gw)
    session,text,instructions,locked = calls[0]
    assert len(calls)==1 and not locked and session["session_id"]==sid
    assert instructions==review.EXPLAIN and "Do not return an action" in instructions
    payload=json.loads(text)
    assert payload["session_instructions"]=="온도를 먼저" and payload["key_instructions"]=="간결하게 알려 줘"
    assert json.loads(payload["result"])=={"temperature_c":24.5,"humidity_pct":52}
    assert not any(word in text for word in ("수신처 지침","다른 키 전용","private attachment","_attachments","arguments"))
    msg,=await inbox_details(server)
    assert msg["message"]["content"]=="거실 온도는 24.5°C이고 습도는 52%입니다."
    assert msg["schedule_result"]["source_session_id"]==sid
    assert (await server.get(msg["message"]["attachments"][0]["url"],headers=KEY)).content==b"private attachment"
    assert len(await db.all("SELECT * FROM tool_jobs"))==1
    assert not await db.one("SELECT * FROM schedule_reviews")


@pytest.mark.parametrize("case",["timeout","action","invalid","secret","unverified","denied"])
async def test_schedule_explanation_fallback(server, monkeypatch, case):
    path,target,spec=await prepare(server,monkeypatch,approval="fixed")
    gw,db=server.gateway,server.gateway.db
    row=await due(server,await create(server,path,spec))
    job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
    calls=[]
    async def model(service,session,text,*,instructions):
        calls.append(text)
        if case=="timeout":
            raise TimeoutError
        if case=="denied":
            async with db.tx():
                await db.run("UPDATE sessions SET status='unavailable' WHERE session_id=?",(row["session_id"],))
            return '{"summary":"출력 금지"}'
        if case=="action":
            return '{"summary":"실행했습니다","action":"retry"}'
        return "broken"
    monkeypatch.setattr(review.auxiliary,"auxiliary",model)
    if case=="unverified":
        await db.tool_runtime.finish(job,"failed",error="execution_unknown")
    else:
        result={"token_data":{"api_key":"private-value"}} if case=="secret" else {"total":3}
        await db.tool_runtime.finish(job,"completed",result)
    await schedules.tick(gw)
    await schedules.tick(gw)
    assert len(calls)==int(case not in ("unverified","secret"))
    assert len(await db.all("SELECT * FROM tool_jobs"))==1
    msgs=await inbox_details(server)
    if case=="denied":
        assert not msgs
        assert (await direct.get_owned(db,"first",row["id"]))["delivery"]=="failed"
        return
    msg,=msgs
    text=msg["message"]["content"]
    assert not any(value in text for value in ("private-value","실행했습니다","broken","execution_unknown","{"))
    if case=="unverified":
        assert "결과를 확인하지 못했습니다" in text
    elif case=="secret":
        assert "민감한 정보" in text
    else:
        assert "total · 3" in text

async def test_failed_read_retry_auto_once(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch,review=dict(goal="안전한 읽기 재시도",max_steps=3))
    gw=server.gateway
    db=gw.db
    mock_model(monkeypatch,*[dict(action="retry",summary="읽기 실패") for _ in range(2)])
    row=await due(server,await create(server,path,spec))
    for n in range(2):
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(row["job_id"],))
        await db.tool_runtime.finish(job,"failed",error="invalid_skill_arguments")
        await schedules.tick(gw)
        await review.review_pending(gw)
        await schedules.tick(gw)
        row=await db.one("SELECT * FROM scheduled_tool_runs WHERE marker=?",("review:"+row["id"],))
        if not n:
            assert row and row["state"]=="queued" and not row["approval_turn"]
        else:
            assert not row
    assert len(await db.all("SELECT * FROM tool_jobs"))==2


async def test_delayed_followup_only_final_notifies(server,monkeypatch):
    from test_android_push import settings,flush_alerts
    path,unrelated,spec=await prepare(server,monkeypatch)
    await settings(server,notify_tool=False,notify_direct=False,preview=True)
    tool=spec["tool"]
    step=dict(tool_id=tool["tool_id"],version=tool["version"],arguments={"n":4})
    tool["review"]=dict(goal="처리 후 확인",steps=[step],max_steps=1,follow_after_seconds=10)
    seen=mock_model(monkeypatch,dict(action="done",summary="보고서 준비 완료"))
    gw=server.gateway
    db=gw.db
    key=await create(server,path,spec)
    row=await due(server,key)
    done=await finish(server,row)
    await review.review_pending(gw)
    await schedules.tick(gw)
    assert not seen
    assert not await flush_alerts(server)
    child=await db.one("SELECT * FROM scheduled_tool_runs WHERE marker=?",("review:"+row["id"],))
    assert child["state"]=="ready" and child["retry_at"]==done["finished"]+10
    assert len(await db.all("SELECT * FROM tool_jobs"))==1
    async with db.tx():
        await db.run("UPDATE scheduled_tool_runs SET retry_at=0 WHERE id=?",(child["id"],))
    await schedules.tick(gw)
    child=await db.one("SELECT * FROM scheduled_tool_runs WHERE id=?",(child["id"],))
    await finish(server,child)
    await review.review_pending(gw)
    await schedules.tick(gw)
    data=await flush_alerts(server)
    assert len(data)==1 and data[0]["body"]=="보고서 준비 완료"
    assert len(seen)==1 and seen[0]["remaining_steps"]==0 and len(seen[0]["results"])==2
    await settings(server,notify_tool=True)
    assert len(await flush_alerts(server))==1


async def test_default_tool_alert_and_legacy_edit(server,monkeypatch):
    path,_,spec=await prepare(server,monkeypatch)
    db=server.gateway.db
    key=await create(server,path,spec)
    assert (await server.get(path+"/schedules",headers=KEY)).json()["data"][0]["notify"] is True
    async with db.tx():
        await db.run("UPDATE schedules SET spec=json_remove(spec,'$.notify') WHERE schedule_id=?", (key,))
    changed=await server.put(path+"/schedules/"+key,headers=KEY,json=dict(spec,title="수정"))
    assert changed.is_success and changed.json()["notify"] is None
    declined=await server.put(path+"/schedules/"+key,headers=KEY,json=dict(spec,notify=False))
    assert declined.json()["notify"] is False
    updated=await server.put(path+"/schedules/"+key,headers=KEY,json=dict(spec,notify=None))
    assert updated.json()["notify"] is False
