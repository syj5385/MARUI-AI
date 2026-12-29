"""Automatic plans, isolated synthetic tools only."""
import asyncio
import json
import time

import pytest
from app import chat_plan, plan_review, plan_evidence, auxiliary as helpers
from app.skill_runtime import Tool as ServiceTool
from app.store import encoded
from test_gateway import KEY, OTHER, server, session
from test_plan_review import wait_plan, start


def test_repeat_and_evidence():
    raw="first"+"x"*8000+"last"
    sample=plan_evidence.excerpt(raw,3500)
    assert sample["result"].startswith("first") and sample["result"].endswith("last")
    assert sample["omitted"]==[1750,len(raw)-1750]
    assert plan_evidence.excerpt(raw,3500,False)=={"result":raw[:3500]}
    tasks=[dict(service_id="general",intent="answer",request="data",after=[])]
    rows={0:dict(status="completed",output=raw)}
    change=dict(step=0,action="revise",mode="analysis",reason="check",request="compare",after=[1],
                missing_requirement="price",new_method="cost",completion_criteria="one table")
    plan_review.decide(change,tasks,rows,[],None)
    with pytest.raises(ValueError):
        plan_review.decide(change,tasks,rows,[],None)
    with pytest.raises(ValueError):
        plan_review.decide(dict(change,request="again",new_method=""),tasks,rows,[],None)
    plan_review.decide(dict(change,request="normalize",new_method="currency conversion"),tasks,rows,[],None)
    assert len(tasks)==3


@pytest.mark.asyncio
@pytest.mark.parametrize("quick",[True,False])
@pytest.mark.parametrize("case",["inspect","wrong_id","bad_offset","stale","double","disabled"])
async def test_limited_review_reads_only_prior_result(server,monkeypatch,quick,case):
    path=("/v1/sessions/"+(await server.post("/v1/sessions",json={},headers=KEY)).json()["session_id"]
          if quick else await session(server))
    g=server.gateway
    real_finish=g.finish
    async def finish(t,*a,**kw):
        if t.get("plan_target")=="general" and t.get("plan_position")==0:
            kw["output"]="start"+"a"*4300+"MIDDLE"+"b"*4800+"end"
        return await real_finish(t,*a,**kw)
    monkeypatch.setattr(g,"finish",finish)
    real=helpers.auxiliary
    contexts=[]
    if case=="disabled":
        monkeypatch.setattr(plan_evidence,"ENABLED",False)
    async def model(s,t,text,**kw):
        if kw.get("instructions")!=plan_review.REVIEW:
            return await real(s,t,text,**kw)
        ctx=json.loads(text)
        contexts.append(ctx)
        if len(contexts)>1 and case!="double":
            return '{"action":"continue"}'
        if case=="stale":
            async with g.db.tx():
                await g.db.run("UPDATE turns SET output='changed' WHERE turn_id IN (SELECT part_turn_id FROM turn_parts WHERE position=0)")
        return json.dumps(dict(action="inspect",step=7 if case=="wrong_id" else 1,
                               offset=0 if case=="bad_offset" else 4200))
    monkeypatch.setattr(helpers,"auxiliary",model)
    url=await start(server,path)
    final=await wait_plan(server,url,"done")
    entry=contexts[0]["data"]["steps"][0]
    assert ("end" in entry['result']) == (case!="disabled")
    assert "MIDDLE" not in entry["result"]
    assert len(contexts)==(2 if case in ("inspect","double") else 1)
    if len(contexts)>1:
        assert "MIDDLE" in contexts[1]["excerpt"]["text"]
    assert final["plan"]["step_statuses"]==["completed"]


def test_time_boundary_and_missing_evidence():
    from app import schedules
    from datetime import datetime,timedelta
    t=datetime(2026,1,1,0,0,59,tzinfo=schedules.KST)
    first=schedules.Classification(t,[],{"now":t.isoformat()},"test")
    later=schedules.Classification(t+timedelta(seconds=1),[],{"now":"later"},"test")
    assert not first.matches(later)
    assert first.matches(first)
