import asyncio
import json

import pytest
from app import plan_review as review, chat_plan
from test_gateway import KEY, OTHER, server, session


async def wait_plan(server,path,phase):
    async with asyncio.timeout(12):
        while True:
            result = (await server.get(path,headers=KEY)).json()
            if result["plan"]["phase"]==phase:
                return result
            await asyncio.sleep(.04)


def intercept(monkeypatch, decisions):
    real = review.instant.auxiliary
    seen = []
    async def model(gw,turn,text,**kw):
        if kw.get("instructions")==review.REVIEW:
            context = json.loads(text)
            seen.append(context)
            return json.dumps(decisions.pop(0)) if decisions else '{"action":"continue"}'
        if kw.get("instructions")==review.CHECK_QUERY:
            assert "steps" not in json.loads(text)
            return '{"allowed":true}'
        if kw.get("instructions")==review.ANALYSIS:
            return "추가 분석 결과"
        return await real(gw,turn,text,**kw)
    monkeypatch.setattr(review.instant,"auxiliary",model)
    return seen


async def start(server,path):
    res = await server.post(path+"/chat",headers=KEY,json={"message":"test-approved-plan"})
    assert res.is_success,res.text
    return path+"/turns/"+res.json()["turn_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("instant",[False,True])
async def test_review_inserts_search_retries_and_analyzes(server,monkeypatch,instant):
    gw = server.gateway
    db = gw.db
    path = ("/v1/sessions/"+(await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
            if instant else await session(server,instructions="세션 지침 보존"))
    calls = []
    alias = "library_opaque"
    tid = "skill.opaque"
    spec = {"name":alias,"description":"공개 자료 조회","inputSchema":{"type":"object","properties":{
        "action":{"enum":["search","configure"]},"account":{"type":"string"},"query":{"type":"string"}}}}
    script = dict(id=tid,version="v1",spec=spec,operations=["gateway.network"])
    async with db.tx():
        await db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',1,?)",
                     (json.dumps({tid:{"key":"on_demand","links":["general","instant"]}}),))
        await db.run("INSERT INTO vault_items VALUES('first','item','alias','test','[]',X'00','r',NULL)")
        await db.run("INSERT INTO vault_links VALUES('first',?,'chat','default','item','stamp','auto','{}','link1')",(tid,))
    connected = {}
    async def catalog(db,turn):
        # No tools when creating the plan. This alias becomes available only after step 1.
        return connected
    monkeypatch.setattr(review,"catalog",catalog)
    real_finish = gw.finish
    async def finish(turn,*args,**kwargs):
        if turn.get("plan_target")=="general" and turn["plan_position"]==0:
            connected[alias] = script
            db.general_context.write_markdown("first","USER.md","공개 자료는 우선 검색 도구를 사용한다.")
        return await real_finish(turn,*args,**kwargs)
    monkeypatch.setattr(gw,"finish",finish)
    async def linked(turn,signal,script,args,backend):
        calls.append(args)
        return (False,'unavailable') if len(calls)==1 else (True,'{"source":"https://example.org/"}')
    monkeypatch.setattr(gw,"linked_job",linked)
    seen=intercept(monkeypatch,[
        dict(action="search",reason="공개 자료 확인",query="공개 질의",route=alias),
        dict(action="retry",reason="일시적 오류",step=2),
        dict(action="revise",reason="자료 반영",step=0,mode="analysis",request="비교",after=[1,3]),
    ])
    url = await start(server,path)
    result = await wait_plan(server,url,"done")
    assert [r["action"] for r in result["plan"]["changes"]]==["search","retry","revise"]
    assert result["plan"]["step_statuses"]==["completed","failed","completed","completed"]
    assert len(seen)==4 and seen[-1]["data"]["remaining_changes"]==0
    for context in seen:
        assert context["channel"]==("instant" if instant else "general")
        assert context["documents"]["USER.md"]=="공개 자료는 우선 검색 도구를 사용한다."
        assert context["search_routes"][0]["name"]==alias
        assert "link1" not in json.dumps(context["search_routes"])
        assert "public_search" not in context["data"]
    assert seen[-1]["data"]["steps"][-1]["result"]=="추가 분석 결과"
    if not instant:
        assert seen[-1]["session_instructions"]=="세션 지침 보존"
    assert calls==[{"account":"default","action":"search","query":"공개 질의"}]*2
    assert result["plan"]["revision"]==4
    assert len((await server.get(path+"/history",headers=KEY)).json()["data"])==1
    assert (await server.get(url,headers=KEY)).json()["plan"]==result["plan"]
    assert len(calls)==2


@pytest.mark.asyncio
@pytest.mark.parametrize("action",["ask","stop","continue","bogus","search"])
async def test_same_evidence_different_decisions(server,monkeypatch,action):
    seen=intercept(monkeypatch,[dict(action=action,reason="확인 필요",question="어떤 기준인가요?",query="외부 검색")])
    result=await wait_plan(server,await start(server,await session(server)),"done")
    assert len(seen)==1 and seen[0]["data"]["steps"][0]["status"]=="completed"
    assert result["plan"]["step_statuses"]==["completed"]
    if action=="ask":
        assert result["message"]["content"]=="어떤 기준인가요?"
    elif action=="continue":
        assert not result["plan"]["changes"]
    else:
        assert result["plan"]["changes"][0]["action"]==("stop" if action=="stop" else "continue")


@pytest.mark.asyncio
@pytest.mark.parametrize("decision",["approve","cancel"])
async def test_mid_plan_revision_approval_and_no_replay(server,monkeypatch,decision):
    real=chat_plan.parse
    def two(turn,raw):
        tasks,preview=real(turn,raw)
        return tasks+[dict(tasks[0],after=[1],request="기존 2단계")],preview
    monkeypatch.setattr(chat_plan,"parse",two)
    seen=intercept(monkeypatch,[dict(action="revise",reason="두 번째 변경",mode="execute",request="write a short greeting",after=[],step=2)])
    url=await start(server,await session(server))
    result=await wait_plan(server,url,"approval")
    assert result["plan"]["amendment"] and result["plan"]["step_statuses"]==["completed"]
    assert "두 번째 변경" in result["message"]["content"]
    async def post(action,rev=2,key=KEY):
        return (await server.post(url+"/plan",headers=key,json=dict(action=action,revision=rev))).status_code
    assert await post("approve",1)==409
    assert await post("approve",key=OTHER)==404
    assert await post("revise")==409
    assert await post(decision)==200
    assert await post(decision)==409
    final=await wait_plan(server,url,"done" if decision=="approve" else "cancelled")
    assert final["plan"]["step_statuses"]==["completed"]*(2 if decision=="approve" else 1)
    assert len(seen)==len(final["plan"]["step_statuses"])


def test_change_guards():
    a=dict(service_id="general",intent="answer",after=[],request="one",source="one")
    b=dict(a,request="two",after=[1])
    retry=dict(action="retry",step=1,reason="retry")
    failed={0:{"status":"failed"}}
    for state in ["unknown","cancelled","completed","running","awaiting_confirmation"]:
        with pytest.raises(ValueError):
            review.decide(retry,[a],{0:{"status":state}},[],None)
    for protected in [dict(intent="relay"),dict(requires_memory_write=True),dict(document_refs=["r"]),
                      dict(service_id="terminal"),dict(retry_of=2)]:
        with pytest.raises(ValueError):
            review.decide(retry,[dict(a,**protected)],failed,[],None)
    for history in [[retry,retry],[{"action":"search","number":2}]*3]:
        with pytest.raises(ValueError):
            review.decide(retry,[a],failed,history,None)
    steps=[a,b]
    change=review.decide(retry,steps,failed,[],None)
    assert change["approval"] and steps[1]["after"]==[3] and steps[2]["replaces"]==1
    with pytest.raises(ValueError):
        review.decide(retry,steps,failed,[],None)
    with pytest.raises(ValueError):
        review.decide(dict(action="revise",step=0,after=[1],mode="analysis",reason="ok",request="ok"),
                      [a],failed,[],None)


@pytest.mark.asyncio
async def test_public_check_rejects_disclosure(server,monkeypatch):
    real = review.instant.auxiliary
    called = []
    async def model(gw,turn,text,**kw):
        if kw.get("instructions")==review.REVIEW:
            called.append("review")
            return json.dumps({"action":"search","route":"web-search","query":"private data","reason":"metadata"})
        if kw.get("instructions")==review.CHECK_QUERY:
            called.append("check")
            assert "steps" not in json.loads(text)
            return '{"allowed":false}'
        return await real(gw,turn,text,**kw)
    async def available(db,turn):
        return {"web-search":dict(service="web-search",stamp="v1")},{"web-search":dict(name="web-search")}
    monkeypatch.setattr(review,"search_routes",available)
    monkeypatch.setattr(review.instant,"auxiliary",model)
    result=await wait_plan(server,await start(server,await session(server)),"done")
    assert called==["review","check"]
    assert result["plan"]["step_statuses"]==["completed"]
    assert not result["plan"]["deliveries"]
    assert "검색을 보류" in result["plan"]["changes"][0]["reason"]


@pytest.mark.asyncio
async def test_denied_approval_blocks_replay(server,monkeypatch):
    seen=intercept(monkeypatch,[dict(action="revise",reason="변경",mode="analysis",request="재분석",step=0,after=[1])])
    real = server.gateway.finish
    async def finish(turn,*args,**kwargs):
        if turn.get("plan_target")=="general":
            await server.gateway.db.notice(turn,"approval_user_denied")
        return await real(turn,*args,**kwargs)
    monkeypatch.setattr(server.gateway,"finish",finish)
    result=await wait_plan(server,await start(server,await session(server)),"done")
    assert seen[0]["data"]["steps"][0]["approval_declined"]
    assert result["plan"]["step_statuses"]==["completed"]
    assert result["plan"]["changes"][0]["action"]=="continue"


@pytest.mark.asyncio
async def test_managed_search_added_after_first_plan(server,monkeypatch):
    from pathlib import Path
    from app import web_research
    from app.service_tools import skill_package
    from app.builtin_skills.web_search.scripts.public_web import run

    async def workflow(_,files,job,operations):
        return await run(job,lambda action,**kwargs: operations(action,kwargs))

    async def offline(target):
        if target.host == "www.bing.com":
            return str(target),"application/rss+xml","<rss><channel><item><link>https://example.org/contact</link></item></channel></rss>"
        return "https://example.org/contact","text/html","<title>시험 기관</title><p>시험 기관 주소는 서울시 중구입니다.</p>"

    monkeypatch.setattr("app.key_runner.SkillRunner.workflow",workflow)
    monkeypatch.setattr(web_research,"download",offline)
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
    skill=skill_package(None,"web-search",Path(web_research.__file__).parent/"builtin_skills/web_search")
    saved=await server.put("/v1/skills",headers=KEY,json={"revision":0,"skills":[skill]})
    path=await session(server)
    initial=await server.post(path+"/chat",headers=KEY,json={"message":"test-approved-plan","plan_mode":True})
    url=path+"/turns/"+initial.json()["turn_id"]
    plan=await wait_plan(server,url,"approval")
    managed=await server.post("/v1/managed-services",headers=KEY,json={
        "service_id":"web-search","model":"test","display_name":"공개 조회","ubuntu_runner":True,
        "skill_ids":[saved.json()["skills"][0]["id"]]})
    assert managed.status_code==201
    seen=intercept(monkeypatch,[dict(action="search",route="web-search",reason="공개 자료 확인",query="시험 기관 공식 주소 확인")])
    reply=await server.post(url+"/plan",headers=KEY,json={"action":"approve","revision":plan["plan"]["revision"]})
    assert reply.is_success
    result=await wait_plan(server,url,"done")
    assert seen[0]["search_routes"][0]["name"]=="web-search"
    assert result["plan"]["step_statuses"]==["completed","completed"],result
    assert result["plan"]["deliveries"][0]["request"]=="시험 기관 공식 주소 확인"
    assert len(seen)==2


@pytest.mark.asyncio
@pytest.mark.parametrize("changed", ["profile","version","account","disabled","channel","key","session"])
async def test_stale_or_foreign_route_blocked(server,monkeypatch,changed):
    db=server.gateway.db
    turn={"owner_id":"first","instant":False,"instructions":"original"}
    alias="library_opaque"
    tid="skill.opaque"
    schema={"type":"object","properties":{"action":{"enum":["search"]},
            "account":{"type":"string"},"query":{"type":"string"}}}
    script=dict(id=tid,version="v1",operations=["gateway.network"],
                spec=dict(name=alias,description="공개 정보",inputSchema=schema))
    monkeypatch.setattr(review.tool_policy,"linked_scripts",lambda *args: {alias:script})
    async with db.tx():
        await db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',1,?)",
            (json.dumps({tid:{"key":"on_demand","links":["general","instant"]}}),))
        await db.run("INSERT INTO vault_items VALUES('first','item','alias','test','[]',X'00','r',NULL)")
        await db.run("INSERT INTO vault_links VALUES('first',?,'chat','private-account','item','stamp','auto','{}','link1')",(tid,))
        db.general_context.ensure_documents("first")
        db.general_context.ensure_documents("second")
        db.general_context.write_markdown("first","USER.md","공개 정보 조회 지침")
        bindings, specs = await review.search_routes(db,turn)
        assert "private-account" not in json.dumps(specs)
        chosen=dict(bindings[alias],guidance=review.digest(review.encoded(review.guidance(db,turn))))
        assert await review.current_binding(db,turn,chosen)
        if changed=="profile":
            db.general_context.write_markdown("first","USER.md","검색을 금지한다.")
        elif changed=="version":
            script["version"]="v2"
        elif changed=="account":
            await db.run("UPDATE vault_items SET revision='rotated' WHERE owner_id='first'")
        elif changed=="disabled":
            await db.run("UPDATE tool_rules SET rules=? WHERE owner_id='first'",(json.dumps({tid:{"key":"disabled"}}),))
        elif changed=="channel":
            turn["instant"]=True
        elif changed=="key":
            turn["owner_id"]="second"
            assert not (await review.search_routes(db,turn))[0]
        else:
            turn["instructions"]="검색 금지"
        assert not await review.current_binding(db,turn,chosen)


@pytest.mark.asyncio
async def test_review_reloads_user_and_route_after_analysis(server,monkeypatch):
    gw=server.gateway
    path=await session(server)
    db=gw.db
    calls=[]
    real=review.instant.auxiliary
    async def model(gw,turn,text,**kw):
        if kw.get("instructions")==review.ANALYSIS:
            db.general_context.write_markdown("first","USER.md","두 번째 검토부터 검색 금지")
            return "추가 분석"
        if kw.get("instructions")==review.REVIEW:
            calls.append(json.loads(text))
            if len(calls)==1:
                return json.dumps(dict(action="revise",step=0,reason="분석",mode="analysis",request="분석",after=[1]))
            return '{"action":"continue"}'
        return await real(gw,turn,text,**kw)
    monkeypatch.setattr(review.instant,"auxiliary",model)
    result=await wait_plan(server,await start(server,path),"done")
    assert len(calls)==2 and result["plan"]["step_statuses"]==["completed","completed"]
    assert calls[0]["documents"]["USER.md"]!=calls[1]["documents"]["USER.md"]=="두 번째 검토부터 검색 금지"
