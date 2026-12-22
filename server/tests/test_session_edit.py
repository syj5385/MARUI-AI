import asyncio
import json
from types import SimpleNamespace

import pytest

from app import skill_files, tool_development as dev, tool_policy, tool_testing, vault, key_runner
from app.sheets_mcp_client import SheetsMcpError
from app.skill_bridge import SkillBridge
from test_gateway import server
from test_tool_development import context, ARGS
from test_vault import candidate, modify


def ref(handle):
    return {k:handle[k] for k in ("tool_id","version")}


async def checked(flow, action, handle, error=None, **kw):
    ok, raw = await flow.call(dict(ref(handle),action=action,**kw))
    data = json.loads(raw)
    assert ok == (error is None),raw
    if error:
        assert data["error"]==error,raw
    return data


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_session_repair_and_management(server,monkeypatch,channel):
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    checks=[]
    async def verify(runtime,owner,item):
        checks.append(item.entry["tests"])
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    first=await flow.handle(dict(ARGS,scope="session"))
    # Legacy sessions have no history or settings.
    await db.run("DELETE FROM session_tool_history")
    await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
    await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('next',?,'running',1,'next')",(sid,))
    fresh=dev.Development(server.gateway,flow.turn|dict(turn_id="next"),asyncio.Event())
    tools=(await fresh.handle({"action":"search"}))["tools"]
    actions=next(i["actions"] for i in tools if i["tool_id"]==first["tool_id"])
    assert {"repair","source","diagnose","run","restore","history","usage","promote"}<=set(actions)
    code=ARGS["source"]+"\n# v2"
    extra=[{"input":{"n":4},"expected":{"sum":6}}]
    updated=await checked(fresh,"repair",first,source=code,tests=extra)
    assert updated["scope"]=="session" and updated["verified"] and not updated["executed"]
    assert updated["version"]!=first["version"] and updated["tool_id"]==first["tool_id"]
    assert checks==[ARGS["tests"],ARGS["tests"],extra]
    await checked(flow,"run",first,"tool_not_allowed",arguments={"n":2})
    await checked(fresh,"source",first,"tool_version_changed")
    await checked(fresh,"run",first,"tool_version_changed",arguments={"n":2})
    assert (await checked(fresh,"source",updated))["source"]==code
    assert (await checked(fresh,"diagnose",updated))["status"]=="passed"
    assert (await checked(fresh,"diagnosis",updated))["status"]=="passed"
    assert (await checked(fresh,"usage",updated))["mode"]=="on_demand"
    assert [i["version"] for i in (await checked(fresh,"history",updated))["items"]]==[updated["version"],first["version"]]
    fresh.turn["artifact_output"]=SimpleNamespace(add=lambda name,data,encoding:name.endswith(".zip") and bool(data))
    assert (await checked(fresh,"export",updated))["attachment"].endswith(".zip")
    await checked(fresh,"archive",updated)
    await checked(fresh,"run",updated,"tool_disabled",arguments={"n":2})
    await checked(fresh,"configure",updated,mode="always")
    ch=channel if channel!="service" else "service:rid"
    dispatch=tool_policy.Dispatch(db,"first",ch,await tool_policy.settings(db,"first"),[dev.SPEC],authoring=fresh)
    await dispatch.load_session_tools()
    direct=json.loads((await dispatch.call("tool_search",dict(scope="direct",query="add_two"),None))[1])["tools"]
    assert len(direct)==1
    async def run(item,permanent,arguments,channel):
        assert not permanent and item.version==updated["version"]
        return {"sum":arguments["n"]+2}
    monkeypatch.setattr(fresh,"run",run)
    ok,raw=await dispatch.call(direct[0]["direct_name"],{"n":3},None)
    assert ok and json.loads(raw)=={"sum":5}
    restored=await checked(fresh,"restore",updated,target_version=first["version"])
    assert ref(restored)==ref(first)
    assert not (await dispatch.call(direct[0]["direct_name"],{"n":3},None))[0]
    assert (await checked(fresh,"diagnosis",first))["status"]=="unchecked"
    assert not (await skill_files.load(db,"first"))["revision"]
    assert not await db.one("SELECT 1 FROM tool_jobs")
    await db.run("DELETE FROM session_tools")
    assert not await db.one("SELECT 1 FROM session_tool_history")
    assert not await db.one("SELECT 1 FROM session_tool_settings")


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_local_network_repair_vault_and_approval(server,monkeypatch,channel):
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    service=channel=="service"
    ch="service:rid" if service else "chat"
    flow.bridge=SkillBridge(db,flow.gateway.memory,{},flow.gateway.session_lock,"first","rid",flow.turn,None,None)
    flow.bridge.gateway=flow.gateway
    monkeypatch.setattr(key_runner,"available",lambda *args:True)
    async def approve(*a,**kw):
        return True
    async def verify(*a):pass
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    args=candidate()
    item=await flow.handle(dict(args,action="build",scope="session"))
    assert item["scope"]=="session"
    fields=dict(scope=ch,target="fixture",mode="auto")
    await modify(db,"first","bind",**ref(item),**fields,label="test",values={"username":"fixture","password":"dummy"})
    change=dict(tests=args["tests"],source=args["source"]+"\n# updated")
    async def unexpected(*a,**kw):
        pytest.fail("Unexpected service execution approval")
    async def decline_review(turn,signal,request,**kw):
        assert request["vault_review"]["target"]=="fixture"
        return False
    monkeypatch.setattr(flow.gateway.approvals,"request",decline_review)
    new=await checked(flow,"repair",item,**change)
    assert new["vault_review_required"] and new["next"]=="review_vault"
    link,=(await vault.catalog(db,"first"))["links"]
    assert link["review"] and link["mode"]=="auto" and link["scope"]==ch
    await checked(flow,"run",new,"vault_review_required",arguments={"device":"fixture"})
    assert not await db.one("SELECT 1 FROM tool_jobs")
    await modify(db,"first","bind",**ref(new),**fields,item=link["item"])
    monkeypatch.setattr(flow.gateway.approvals,"request",unexpected if service else approve)
    async def wait(*a,**kw):return {"ok":True}
    monkeypatch.setattr(db.tool_runtime,"wait",wait)
    with monkeypatch.context() as patches:
        patches.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        if service:
            script=(await flow._stored_scripts(ch))[0]
            bound=flow.bridge.bind(script.skill["id"],["gateway.network"])
            assert script.skill["id"] in json.loads((await bound.active_service())["skill_ids"])
        assert await checked(flow,"run",new,arguments={"device":"fixture"})=={"ok":True}
    job,=await db.all("SELECT * FROM tool_jobs")
    assert job["version"]==new["version"] and job["channel"]==("service:rid" if service else channel)
    if service:
        await checked(flow,"repair",new,"tool_in_use",**change)
    else:
        updated=await checked(flow,"repair",new,**dict(change,source=change["source"]+"\n# v3"))
        assert updated["version"]!=job["version"]
        from app.skill_versions import bound
        prior,local=await bound(db,"first",flow.turn["session_id"],job["tool_id"],job["version"],channel)
        assert local and prior.version==job["version"]


@pytest.mark.asyncio
async def test_repair_failed_and_concurrent(server,monkeypatch):
    flow=await context(server,"general")
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    item=await flow.handle(dict(ARGS,scope="session"))
    await flow.db.run("INSERT INTO tool_development_settings VALUES('first',0,1)")
    change=dict(source=ARGS["source"]+"\n# changed",tests=ARGS["tests"])
    async def fail(*a):
        raise SheetsMcpError("tool_test_failed")
    monkeypatch.setattr(tool_testing,"verify",fail)
    await checked(flow,"repair",item,"tool_test_failed",**change)
    assert (await checked(flow,"source",item))["source"]==ARGS["source"]
    async def race(*a):
        await checked(flow,"configure",item,mode="always")
    monkeypatch.setattr(tool_testing,"verify",race)
    await checked(flow,"repair",item,"tool_binding_changed",**change)
    assert (await checked(flow,"source",item))["source"]==ARGS["source"]
    assert (await flow.db.one("SELECT version FROM local_scripts"))["version"]==item["version"]


@pytest.mark.asyncio
async def test_service_session_capacity_and_legacy_execution(server,monkeypatch):
    flow=await context(server,"service")
    db=flow.db
    async def verify(*a):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    first=None
    for i in range(21):
        fresh=dev.Development(server.gateway,flow.turn,flow.signal)
        await fresh.handle({"action":"search"})
        item=await fresh.handle(dict(ARGS,name=f"test_{i}",scope="session"))
        first=first or item
    await db.run("DELETE FROM temporary_scripts")
    results=await fresh.handle({"action":"search"})
    assert sum(item.get("scope")=="session" for item in results["tools"])==21
    async def wait(*a,**kw):return {"sum":4}
    with monkeypatch.context() as patches:
        patches.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        patches.setattr(db.tool_runtime,"wait",wait)
        assert await checked(fresh,"run",first,arguments={"n":2})=={"sum":4}
    assert (await db.one("SELECT channel FROM tool_jobs"))["channel"]=="service:rid"

@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
@pytest.mark.parametrize("outcome",["renew","deny","stale","cancel","library","timeout","timeout_changed"])
async def test_repair_pauses_for_browser_vault_decision(server,monkeypatch,channel,outcome):
    from test_gateway import KEY, OTHER, CHAT_COOKIE
    if outcome.startswith("timeout"):
        monkeypatch.setattr("app.approvals.APPROVAL_TIMEOUT",0.5)
    library=outcome=="library"
    if library:outcome="renew"
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    origin={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=origin|KEY)
    headers=origin|{"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    async def verify(*a,**kw):pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(key_runner,"available",lambda *a:True)
    flow.bridge=SkillBridge(db,flow.gateway.memory,{},flow.gateway.session_lock,"first","rid",flow.turn,None,None)
    flow.bridge.gateway=flow.gateway
    await flow.handle({"action":"search"})
    args=candidate()
    async def install(*a,**kw):return True
    with monkeypatch.context() as initial:
        initial.setattr(flow.gateway.approvals,"request",install)
        item=await flow.handle(dict(args,action="build",scope="library" if library else "session",reusable=library))
    scope="service:rid" if channel=="service" else "chat"
    account=await modify(db,"first","create",fields=[dict(id="user",kind="username"),dict(id="key",kind="password")],
        label="테스트 계정",values={"user":"private-login","key":"private-password"})
    await modify(db,"first","bind",**ref(item),scope=scope,target="fixture",mode="conditional",
        conditions={"field":"device","equals":"fixture"},mapping={"username":"user","password":"key"},item=account["item"])
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
    await flow.handle({"action":"search"})
    before=(await vault.catalog(db,"first"))["links"][0]
    change=dict(tests=args["tests"],source=args["source"]+"\n# changed")
    task=asyncio.create_task(checked(flow,"repair",item,**change))
    try:
        for _ in range(200):
            pending=flow.gateway.approvals.pending_for("turn_demo",scopes=("general_other",))
            if pending or task.done():break
            await asyncio.sleep(.01)
        assert pending,task.result() if task.done() else "approval missing"
        request,=pending
        status_url=f"/v1/sessions/{sid}/turns/turn_demo"
        state=(await server.get(status_url,headers=headers)).json()
        assert state["approvals"]==[request] and state["approval_sequence"]>0
        assert "approvals" not in (await server.get(status_url,headers=KEY)).json()
        assert (await server.get(status_url,headers=OTHER)).status_code==404
        review=request["vault_review"]
        assert request["single_use"] and review["version"]!=item["version"]
        assert review["alias"]=="테스트 계정" and review["fields"][1]["source"]=="key"
        assert "private-" not in json.dumps(request)
        if channel=="service":
            assert flow.gateway.approvals.pending_for("turn_demo",scopes=("general",))==[request]
        assert not await db.one("SELECT 1 FROM tool_jobs")
        path=f"/v1/sessions/{sid}/turns/turn_demo/approvals/"+request["id"]
        async def decide(decision="vault_renew",auth=headers):
            return await server.post(path,headers=auth,json={"decision":decision})
        for invalid in ["allow","allow_turn","tool_auto"]:
            assert not (await decide(invalid)).is_success
        for bad in [KEY|origin,OTHER|origin,headers|{"Origin":"https://other.test"},headers|{"X-Forwarded-Proto":"http"}]:
            assert not (await decide(auth=bad)).is_success
        assert not task.done()
        if outcome=="stale":
            await modify(db,"first","replace",item=account["item"],values={"key":"changed"},confirm=True)
            assert (await decide()).status_code==409
        elif outcome=="cancel":
            flow.signal.set()
        elif not outcome.startswith("timeout"):
            response=await decide("deny" if outcome=="deny" else "vault_renew")
            assert response.is_success,response.text
        result=await asyncio.wait_for(task,2)
        assert not (await decide()).is_success
        closed=(await server.get(status_url,headers=headers)).json()
        assert closed["approvals"]==[] and closed["approval_sequence"]>state["approval_sequence"]
        assert "private-" not in json.dumps(result) and "테스트 계정" not in str(result)
        after=(await vault.catalog(db,"first"))["links"][0]
        assert all(after[k]==before[k] for k in ("item","mapping","mode","conditions","scope","target"))
        assert not await db.one("SELECT 1 FROM tool_jobs")
        assert result["vault_review_required"]==after["review"]==(outcome!="renew")
        if outcome=="renew":
            assert result["vault_reapproved"] and result["next"]=="run" and not result["executed"]
            assert after["revision"]!=before["revision"]
            if library:
                from app import tool_history
                script=tool_history.target(flow.owner,await skill_files.load(db,flow.owner),item["tool_id"])
            else:
                script=(await flow._stored_scripts("service:rid" if channel=="service" else channel))[0]
            assert not (await vault.resolve(db,"first",script,{"device":"fixture"},scope))["ask"]
        else:
            assert after["revision"]==before["revision"]
        await db.run("UPDATE turns SET status='completed',output='done' WHERE turn_id='turn_demo'")
        url=status_url+"/vault-reviews/"+request["id"]
        async def post(action="open",nonce=None,auth=headers):
            return await server.post(url,headers=auth,json={"action":action,"nonce":nonce})
        if not outcome.startswith("timeout"):
            assert (await post()).status_code==409
            return
        assert result["vault_review_expired"] and result["next"]=="stop"
        state=(await server.get(status_url,headers=headers)).json()
        card,=state["expired_vault_reviews"]
        assert card["id"]==request["id"] and not card["renewed"]
        assert not (await decide()).is_success
        for bad in [KEY|origin,OTHER|origin,headers|{"Origin":"https://other.test"},headers|{"X-Forwarded-Proto":"http"}]:
            assert not (await post(auth=bad)).is_success
        assert (await post("renew",request["id"])).status_code==409
        fresh=(await post()).json()
        assert fresh["vault_review"]==review and "private-" not in str(fresh)
        assert (await post("cancel",fresh["nonce"])).is_success
        assert (await post("renew",fresh["nonce"])).status_code==409
        expired=(await post()).json()["nonce"]
        await db.run("UPDATE vault_link_reviews SET expires=0")
        assert (await post("renew",expired)).status_code==409
        old=(await post()).json()["nonce"]
        nonce=(await post()).json()["nonce"]
        assert (await post("renew",old)).status_code==409
        login2=await server.post("/v1/browser/login",headers=origin|KEY)
        other_login=origin|{"Cookie":f"{CHAT_COOKIE}={login2.cookies[CHAT_COOKIE]}"}
        assert not (await post("renew",nonce,other_login)).is_success
        if outcome=="timeout_changed":
            await modify(db,"first","replace",item=account["item"],values={"key":"changed"},confirm=True)
            assert (await post("renew",nonce)).status_code==409
            assert (await post()).status_code==409
        else:
            assert (await post("renew",nonce)).json()==dict(renewed=True,executed=False)
            assert (await post("renew",nonce)).status_code==409
            assert (await post()).status_code==409
            assert not (await vault.catalog(db,"first"))["links"][0]["review"]
            assert (await server.get(status_url,headers=headers)).json()["expired_vault_reviews"][0]["renewed"]
        assert not await db.one("SELECT 1 FROM tool_jobs")
        assert not await db.one("SELECT 1 FROM vault_resumes")
        assert await db.all("SELECT turn_id,status FROM turns")==[dict(turn_id="turn_demo",status="completed")]
    finally:
        if not task.done():task.cancel()
        await asyncio.gather(task,return_exceptions=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_blocked_call_continues_once_after_link_renewal(server,monkeypatch,channel):
    from test_gateway import KEY, CHAT_COOKIE
    from test_execution_approval import wait_card, decide
    flow=await context(server,channel)
    db,sid=flow.db,flow.turn["session_id"]
    scope="service:rid" if channel=="service" else "chat"
    flow.bridge=SkillBridge(db,flow.gateway.memory,{},flow.gateway.session_lock,"first","rid",flow.turn,None,None)
    flow.bridge.gateway=flow.gateway
    async def verify(*a,**kw):pass
    async def allow(*a,**kw):return True
    async def wait(*a,**kw):return {"ok":True}
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(key_runner,"available",lambda *a:True)
    await flow.handle({"action":"search"})
    with monkeypatch.context() as initial:
        initial.setattr(flow.gateway.approvals,"request",allow)
        item=await flow.handle(dict(candidate(),action="build",scope="library",reusable=True))
    for target in ("fixture","unrelated"):
        await modify(db,"first","bind",**ref(item),scope=scope,target=target,mode="ask",
                     label=target,values={"username":"private-login","password":"private-password"})
    await db.run("UPDATE vault_links SET stamp='' WHERE owner_id='first'")
    origin={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=origin|KEY)
    web=origin|{"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    with monkeypatch.context() as runtime:
        runtime.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        runtime.setattr(db.tool_runtime,"wait",wait)
        task=asyncio.create_task(checked(flow,"run",item,arguments={"device":"fixture"}))
        try:
            card=await wait_card(flow)
            assert card["vault_review"]["target"]=="fixture" and "unrelated" not in str(card)
            assert (await decide(server,flow,card,"vault_renew",web)).is_success
            execution=await wait_card(flow)
            assert execution["vault_confirmation"] and not execution.get("vault_review")
            assert not await db.one("SELECT 1 FROM tool_jobs")
            assert not (await decide(server,flow,card,"vault_renew",web)).is_success
            assert (await decide(server,flow,execution,"allow",web)).is_success
            assert await asyncio.wait_for(task,3)=={"ok":True}
            job,=await db.all("SELECT * FROM tool_jobs")
            assert job["turn_id"]=="turn_demo" and job["session_id"]==sid
            assert job["version"]==item["version"]
            assert [l["target"] for l in (await vault.catalog(db,"first"))["links"] if l["review"]]==["unrelated"]
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)


def test_vault_renewal_guidance():
    from app import secure_actions, tool_library, development
    from app.general_context import SHARED_RULES
    rule,=[r for r in SHARED_RULES if "vault_reapproved" in r]
    assert "재승인하고 계속" in rule
    for tools in ([dev.SPEC],[dev.SERVICE_SPEC],[secure_actions.SPEC],tool_library.COMMON_SPECS):
        assert "vault_reapproved" in dev.guidance(tools)
        assert any("재승인하고 계속" in s["description"] for s in tools)
    assert "vault_reapproved" in development.AGENT
    expired,=[r for r in SHARED_RULES if "vault_review_expired" in r]
    assert "연결만 재승인" in expired and "별도" in expired
    for tools in ([dev.SPEC],[dev.SERVICE_SPEC],[secure_actions.SPEC],tool_library.COMMON_SPECS):
        assert "연결만 재승인" in dev.guidance(tools)
        assert any("vault_review_expired" in s["description"] for s in tools)
    assert "연결만 재승인" in development.AGENT
    assert len([r for r in SHARED_RULES if "카드의 ‘기술 정보’" in r]) == 1
    assert "기술 정보" in development.AGENT and "새로고침" in development.AGENT
    for tools in ([dev.SPEC],[dev.SERVICE_SPEC],[secure_actions.SPEC],tool_library.COMMON_SPECS):
        assert "기술 정보" in dev.guidance(tools) and "새로고침" in dev.guidance(tools)
        assert any("새로고침 update banner" in s["description"] for s in tools)
        assert any("기술 정보" in s["description"] for s in tools)


@pytest.mark.asyncio
async def test_expired_review_projected_to_service_history(server):
    from test_gateway import session, KEY
    flow=await context(server,"service")
    db=flow.db
    parent=await session(server)
    sid=parent.split("/")[-1]
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id,output) VALUES('parent',?,'completed',100,'r2','done')",(sid,))
        await db.run("""INSERT INTO service_tasks(task_id,owner_id,registration_id,service_id,source_session_id,source_turn_id,
          request_id,service_session_id,message,status,created_at,reply) VALUES('task','first','rid','demo',?,'parent','r2',?,'test','completed',100,'done')""",
          (sid,flow.turn["session_id"]))
        await db.run("UPDATE turns SET service_task_id='task',status='completed',output='done' WHERE turn_id='turn_demo'")
        await db.event(flow.turn,'approval.requested',approval=dict(id='a',vault_review=dict(name='test',target='fixture')))
        await db.event(flow.turn,'approval.resolved',approval_id='a',decision='deny',reason='approval_timed_out')
        await db.notice(flow.turn,'approval_timed_out')
    expected=[dict(id='a',name='test',target='fixture',renewed=False,turn_id='turn_demo',session_id=flow.turn['session_id'])]
    assert (await server.get(parent+'/history',headers=KEY)).json()['data'][0]['expired_vault_reviews']==expected
    assert (await server.get('/v1/services/tasks/task',headers=KEY)).json()['expired_vault_reviews']==expected
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id,output) VALUES('plan',?,'completed',105,'r3','done')",(sid,))
        await db.run("INSERT INTO service_batches VALUES('plan','done')")
        await db.run("INSERT INTO service_batch_parts VALUES('plan','parent',0,'demo','demo')")
        assert await vault.expired_cards(db,'plan')==expected
        await db.run("DELETE FROM events WHERE turn_id='turn_demo'")
        assert await vault.expired_cards(db,'plan')==[]
