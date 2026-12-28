"""Automatic plans, isolated synthetic tools only."""
import asyncio
import json
import time

import pytest
from app import chat_plan, plan_review, plan_lookup, plan_evidence, auxiliary as helpers
from app.service_tools import ServiceTool
from app.store import encoded
from test_gateway import KEY, OTHER, server, session
from test_plan_review import wait_plan, start


def compact():
    turn=dict(turn_id="root",plan_mode=0,input=encoded("read A"),
              service_route_config=encoded([dict(service_id="stock",intents={"dispatch":"read"},read_lookup=True)]))
    item=dict(service_id="stock",intent="dispatch",source="read A",request="read A",cache_tier="long")
    return turn, dict(execution_plan="root",single_lookup=item)


@pytest.mark.parametrize("case",["source","extra","plan","wrong","attachment","disabled","approval","unknown",
                                 "other","repair","additional","intent","tier","developer","document","revise"])
def test_compact_boundary(case,monkeypatch):
    t,d=compact()
    steps,preview=chat_plan.parse(t,encoded(d))
    assert steps[0]["single_lookup"] and steps[0]["cache_tier"]=="long" and not steps[0]["after"]
    assert "{{step" not in preview
    item=d["single_lookup"]
    if case=="source":
        t["plan_source_messages"]=["earlier"]
        item["source"]="earlier"
    if case=="extra":item["tools"]=[]
    if case=="plan":t["plan_mode"]=1
    if case=="wrong":d["execution_plan"]="stale"
    if case=="attachment":t["input"]=encoded({"message":"read A","attachments":[]})
    if case=="disabled":monkeypatch.setattr(plan_lookup,"COMPACT",False)
    if case in ("approval","unknown","developer"):
        config=json.loads(t["service_route_config"])
        if case=="approval":config[0]["pending_task_id"]="waiting"
        if case=="unknown":config[0].pop("read_lookup")
        if case=="developer":config[0]["service_id"]=item["service_id"]="terminal"
        t["service_route_config"]=encoded(config)
    if case=="other":item["service_id"]="x"
    if case=="repair":t["repair_reason"]="invalid"
    if case=="additional":d["tasks"]=[item]
    if case=="intent":item["intent"]="relay"
    if case=="tier":item["cache_tier"]="forever"
    if case=="document":item["document_refs"]=["other"]
    if case=="revise":t["plan_revision_note"]="change"
    with pytest.raises(ValueError):
        chat_plan.parse(t,encoded(d))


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


def test_only_concrete_verified_scalar():
    tool=ServiceTool({},None,("google-sheets","sheets_read_range","test"),True)
    args=dict(spreadsheet_id="test",range="Stock!B2")
    value=dict(args,status="ok",value_render_option="UNFORMATTED_VALUE",values=[[0]])
    assert plan_lookup.cell_observation(tool,args,encoded(value))["value"]=="0"
    for patch in [dict(status="error"),dict(range="E2"),dict(values=[[1,2]]),dict(values=[]),
                  dict(values=[[False]]),dict(values=[["secret"]]),dict(value_render_option="FORMULA"),
                  dict(spreadsheet_id="other"),dict(partial=True)]:
        assert plan_lookup.cell_observation(tool,args,encoded(value|patch)) is None
    assert plan_lookup.cell_observation(ServiceTool({},None),args,encoded(value)) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("quick",[True,False])
@pytest.mark.parametrize("case",["allow","continue","fail","wrong","denied","mismatch","settings",
                                 "expiry","version","approval","disabled","attachment","stale","unbound"])
async def test_verified_only(server,monkeypatch,quick,case):
    g=server.gateway
    db=g.db
    seen=[]
    async def tools(*a):
        return [dict(name=n,inputSchema={"type":"object"}) for n in ("sheets_read_range","sheets_batch_update")]
    async def invoke(owner,ref,method,args):
        seen.append((owner,method))
        return dict(status="ok",values=[[12]],value_render_option="UNFORMATTED_VALUE",**args)
    monkeypatch.setattr(g.sheets_mcp,"list_tools",tools)
    monkeypatch.setattr(g.sheets_mcp,"call_tool",invoke)
    result=await server.post("/v1/managed-services",headers=KEY,json=dict(service_id="stock",display_name="stock",
       model="test",skill_ids=[],mcp_bindings=[dict(id="google-sheets",connection_ref="fixture")]))
    assert result.status_code==201
    path="/v1/sessions/"+(await server.post("/v1/sessions",json={},headers=KEY)).json()["session_id"] if quick else await session(server)
    real=helpers.auxiliary
    offered=[]
    async def review(s,t,text,**kw):
        if kw.get("instructions")!=plan_review.REVIEW:
            return await real(s,t,text,**kw)
        offered.append(json.loads(text)["data"].get("verified_lookup"))
        if case=="fail":raise TimeoutError()
        if case=="continue":return '{"action":"continue"}'
        if case=="wrong":return '{"action":"return_verified_result","step":true}'
        async with db.tx():
            if case=="settings":db.general_context.write_markdown("first","USER.md","바뀐 지침")
            if case=="expiry":await db.run("UPDATE plan_read_proofs SET proof=json_set(proof,'$.observation.observed',0)")
            if case=="version":await db.run("UPDATE tool_remote SET items='[]'")
            if case=="stale":await db.run("UPDATE managed_service_profiles SET revision=revision+1")
            if case=="unbound":await db.run("UPDATE managed_services SET enabled=0")
            if case=="approval":
                await db.run("INSERT INTO events SELECT turn_id,98765,'approval.requested','{}',? FROM plan_read_proofs",(time.time(),))
            if case=="attachment":await db.run("INSERT INTO reply_artifacts SELECT turn_id,1,'a.txt',X'00' FROM plan_read_proofs")
        return '{"action":"return_verified_result","step":1}'
    if case=="disabled":monkeypatch.setattr(plan_lookup,"REUSE",False)
    monkeypatch.setattr(helpers,"auxiliary",review)
    cmd=case if case in ("mismatch","denied") else "cell"
    response=await server.post(path+"/chat",headers=KEY,json={"message":"fixture-lookup:fixture-"+cmd})
    assert response.is_success
    tid=response.json()["turn_id"]
    url=path+"/turns/"+tid
    final=await wait_plan(server,url,"done")
    assert seen==([] if case=="denied" else [("first","sheets_read_range")])
    assert len(offered)==1
    assert bool(offered[0])==(case not in ("mismatch","denied","disabled"))
    assert final["message"]["content"]==("12개" if case=="allow" else "종합 완료")
    assert (await server.get(url,headers=OTHER)).status_code==404
    assert not await db.all("pragma foreign_key_check")
    assert bool(await db.one("SELECT 1 FROM plan_direct_answers"))==(case=="allow")
    assert bool(await db.one("SELECT 1 FROM service_batch_parts WHERE service_id='summary'"))==(case!="allow")
    assert (await server.get(url,headers=KEY)).json()["message"]==final["message"]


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
                await g.db.run("UPDATE turns SET output='changed' WHERE turn_id IN (SELECT part_turn_id FROM service_batch_parts WHERE position=0)")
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


@pytest.mark.asyncio
async def test_scoped_script_read_and_mixed_permissions():
    from app.skill_bridge import SkillBridge
    from app.service_tools import BANK_SKILL_ID, Connector, script_tools
    from app.sheets_mcp_client import SheetsMcpError
    from types import SimpleNamespace
    from asyncio import Lock
    op="mcp.google-sheets.sheets_read_range"
    entry=dict(path="scripts/get.py",input_schema={"type":"object"},operations=[op,"context"])
    skill=dict(id=BANK_SKILL_ID,name="catalog",files=[dict(path="scripts/get.py",content="pass")],
               tools={"read":entry,"write":dict(entry,operations=[op,"state.put"])})
    svc=dict(service_id="notes",ubuntu_runner=True,ledger_ref="test",mcp_connection_ref="mock",mcp_bindings=encoded(
        [{"id":"google-sheets","connection_ref":"mock"}]))
    assert plan_lookup.eligible_service(svc,[skill])
    assert not plan_lookup.eligible_service(svc,[dict(skill,tools={"write":skill["tools"]["write"]})])
    tools=script_tools([skill])
    assert tools["read"].read_only and not tools["write"].read_only
    calls=[]
    async def call(owner,ref,tool,args):
        calls.append((owner,ref,tool))
        return dict(args,status="ok",values=[[17]],value_render_option="UNFORMATTED_VALUE")
    bridge=SkillBridge(None,None,{"google-sheets":Connector(SimpleNamespace(call_tool=call),{"sheets_read_range"})},
        lambda _:Lock(),"owner","reg",{},dict(source_session_id="source"),None)
    bound=bridge.bind(BANK_SKILL_ID,[op,"context"])
    with pytest.raises(SheetsMcpError):
        await bound.mcp(op,dict(spreadsheet_id="other",range="Stock!B2"),svc)
    await bound.mcp(op,dict(spreadsheet_id="test",range="Stock!B2"),svc)
    assert calls==[("owner","mock","sheets_read_range")]
    assert bridge.turn["_cell_reads"][0]["value"]=="17"
    await bound.close()


def test_time_boundary_and_missing_evidence():
    from app import schedules
    from datetime import datetime,timedelta
    t=datetime(2026,1,1,0,0,59,tzinfo=schedules.KST)
    first=schedules.Classification(t,[],{"now":t.isoformat()},"test")
    later=schedules.Classification(t+timedelta(seconds=1),[],{"now":"later"},"test")
    assert not first.matches(later)
    assert first.matches(first)
