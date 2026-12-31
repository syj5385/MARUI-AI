import asyncio
import json
import uuid

import pytest
from app import interactive_view, secure_actions, tool_capabilities, tool_policy, tool_testing
from app.artifacts import ArtifactOutput
from app.skill_runtime import tool_spec
from app.store import encoded
from test_gateway import KEY, OTHER, server
from test_tool_development import ARGS, context
from test_tool_execution import setup, save

from app.general_context import journal_name

pytestmark=pytest.mark.asyncio

async def attach(flow,manifest):
    db=flow.db
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
        await db.run("INSERT INTO reply_artifacts(turn_id,position,name,data) VALUES('turn_demo',0,'demo.marui.json',?)",(manifest,))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('turn_demo',0,?)",(interactive_view.MIME,))
    return "/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo/artifacts/0"


def file_candidate():
    from test_vault import candidate
    spec = candidate()
    spec["operations"].append("gateway.file.input")
    spec["mocks"]["gateway.file.input"] = {"encrypted":True}
    return spec


async def install_secret(server, with_file=False):
    from app import tool_development,skill_files,tool_history
    from test_vault import candidate
    db=server.gateway.db
    s=tool_development.make("first",file_candidate() if with_file else candidate())
    async with db.tx():
        await skill_files.save(db,"first",1,[s.skill],notify=False)
        await tool_history.record(db,"first",1,[s.skill],"test")
    cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
    assert (await save(server,cfg,{s.tool_id:{"links":["general"]}})).is_success
    return dict(tool_id=s.tool_id,version=s.version,target="device")


@pytest.mark.parametrize("mode",["general"])
async def test_host_only_secret_delivery(server,mode):
    from app.main import CHAT_COOKIE
    flow=await context(server,mode)
    args=await install_secret(server)
    out=flow.turn["artifact_output"]=ArtifactOutput()
    ok,result=await secure_actions.prepare(flow.db,flow.turn,args)
    assert ok,result
    from app.response_stream import ResponseStream
    await server.gateway.emit_generated_delta(flow.turn, ResponseStream(flow.turn), "보안 입력")
    event = await flow.db.one(
        "SELECT payload FROM events WHERE turn_id=? AND event_type='turn.progress'",
        (flow.turn["turn_id"],))
    progress = json.loads(event["payload"])
    assert progress["stage"] == "preview" and progress["secure_input"] is True
    assert not {"target", "tool_id", "binding", "nonce"} & progress.keys()
    raw=out.files["secure-input.marui.json"]
    assert not interactive_view.parse(encoded(json.loads(raw)|{"html":"untrusted"}))
    path=await attach(flow,raw)
    assert (await server.post(path+"/secure/challenge",headers=KEY)).status_code==403
    assert (await server.get(path+"/controls",headers=OTHER)).status_code==404
    headers={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    headers["Cookie"]=f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"
    info=(await server.post(path+"/secure/challenge",headers=headers)).json()
    marker=uuid.uuid4().hex
    body=dict(args,nonce=info["nonce"],revision=info["revision"],action="bind",mode="ask",label="device",
              scope="chat",values={"username":"demo","password":marker},confirm=True)
    post=lambda body:server.post(path+"/secure/deliver",headers=headers,json=body)
    for change in (dict(confirm=False),dict(target="other"),dict(nonce="x"*32),dict(action="replace")):
        res=await post(body|change)
        assert not res.is_success and marker not in res.text
    res=await asyncio.gather(post(body),post(body))
    assert sorted(r.status_code for r in res)==[200,409],res
    assert (await server.get(path+"/controls",headers=headers)).json()["secure"]["stored"]
    assert (await server.post(path+"/secure/challenge",headers=headers)).status_code==409
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")
    for table in ("secure_challenges","vault_items","reply_artifacts","events","turns","idempotency"):
        assert marker not in str(await flow.db.all("SELECT * FROM "+table))
    url="/v1/tool-library/vault"
    snap=await server.get(url,headers=headers)
    assert marker not in snap.text
    edit=dict(action="delete",item=snap.json()["items"][0]["id"],revision=snap.json()["revision"],confirm=True)
    assert (await server.post(url,headers=headers|{"Origin":"https://bad.invalid"},json=edit)).status_code==403
    assert (await server.post(url,headers=headers,json=edit)).is_success
    assert not (await server.get(url,headers=headers)).json()["items"]


async def test_review_is_not_runtime_authority(server):
    flow=await context(server,"general")
    args=dict(action="request_capability",capability="gateway.demo",name="demo",reason="Read a bounded mock")
    assert not (await flow.call(args|{"reason":"token=sample"}))[0]
    assert not (await flow.call(args))[0]
    assert (await server.get("/v1/admin/tool-requests",headers=KEY)).status_code in (404,405)


async def test_extended_describe_and_live_policy(server):
    _,item,cfg=await setup(server)
    tid=item["id"]
    cfg=(await save(server,cfg,{tid:{"links":["general"],"timeout":40}})).json()
    db=server.gateway.db
    dispatch=tool_policy.Dispatch(db,"first","general",cfg,[tool_spec("echo","demo",{"type":"object"})],{"echo":item})
    async def invoke(*a):
        raise AssertionError()
    ok,result=await dispatch.call("tool_search",{"scope":"direct"},invoke)
    assert ok and json.loads(result)["tools"][0]["tool_id"]==tid
    ok,result=await dispatch.call("tool_describe",{"tool_id":tid},invoke)
    details=json.loads(result)
    assert ok and details["output_schema"]["required"]==["total"] and details["constraints"]["timeout"]==40
    await save(server,cfg,{tid:{"general":"disabled"}})
    assert not (await dispatch.call("tool_describe",{"tool_id":tid},invoke))[0]


async def test_registered_card_pins_version_and_uses_job(server,monkeypatch):
    flow=await context(server,"general")
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    info=await flow.handle(ARGS)
    action={"id":"sum","label":"합계","tool_id":info["tool_id"],"version":info["version"],
            "inputs":[{"id":"n","label":"N","kind":"integer"}]}
    assert not interactive_view.parse(encoded({"actions":[action|{"python":"def run(args): pass"}]}))
    path=await attach(flow,encoded({"actions":[action]}).encode())
    rt=flow.db.tool_runtime
    rt.loop=asyncio.create_task(asyncio.sleep(60))
    async def wait(jid,*args,**kwargs):
        job=await flow.db.one("SELECT * FROM tool_jobs WHERE job_id=?",(jid,))
        assert job["version"]==info["version"] and job["request_id"].startswith("card:")
        assert json.loads(flow.db.key_cipher.decrypt(job["payload"]))=={"n":2}
        return {"sum":4}
    monkeypatch.setattr(rt,"wait",wait)
    try:
        body={"inputs":{"n":"2"},"request_id":str(uuid.uuid4())}
        for _ in range(2):
            resp=await server.post(path+"/actions/sum",headers=KEY,json=body)
            assert resp.json()=={"sum":4},resp.text
        assert len(await flow.db.all("SELECT * FROM tool_jobs"))==1
    finally:
        rt.loop.cancel()
        rt.loop=None


async def retry_file(server,path,db,ref,name,calls):
    from test_gateway import session,wait_status
    payload = {"message":"retry-secure-file "+ref}
    for url,body in [((await session(server)),payload),(path,{"message":payload["message"][:-1]+"1"})]:
        response=await server.post(url+"/chat",headers=KEY,json=body)
        assert json.loads(response.json()["message"]["content"])["error"]=="attachment_unavailable"
    for decision in ("deny","allow"):
        r=await server.post(path+"/chat",headers=KEY,json=payload | {"async":True})
        turn=r.json()["turn_id"]
        url=path+"/turns/"+turn
        for _ in range(150):
            pending=server.gateway.approvals.pending_for(turn,scopes=["general_other"])
            if pending:
                break
            await asyncio.sleep(.02)
        assert len(pending)==1, (await server.get(url,headers=KEY)).text[:400]
        approval=pending[0]
        assert approval["vault_confirmation"] and name in approval["details"] and approval["single_use"]
        assert len(calls)==1
        result=await server.post(url+"/approvals/"+approval["id"],headers=KEY,json={"decision":decision})
        assert result.is_success,result.text
        done=await wait_status(server,url,"completed")
        assert len(calls)==1+int(decision=="allow"),done
    assert (await db.one("SELECT count(*) n FROM chat_uploads"))["n"]==1
    assert (await db.one("SELECT count(*) n FROM vault_cards"))["n"]==1
    r=await server.post(path+"/chat",headers=KEY,json=payload | {"attachments":[dict(kind="text",name="new.txt",text="test")]})
    assert json.loads(r.json()["message"]["content"])["error"]=="use_current_attachments"
    async with db.tx():
        await db.run("UPDATE vault_links SET revision='replaced'")
    r=await server.post(path+"/chat",headers=KEY,json=payload)
    assert json.loads(r.json()["message"]["content"])["error"]=="vault_review_required"


async def test_no_chat_sdk_authoring(server):
    flow=await context(server,"general")
    assert not (await flow.call({"action":"resume","request_id":"old"}))[0]
    assert "gateway.sqlite.execute" in (await flow.handle({"action":"requests"}))["sdk"]


async def test_secure_card_via_model_without_runner(server):
    from test_gateway import session
    path=await session(server)
    assert (await server.put("/v1/admin/keys/first/secure-targets",headers=KEY,json={})).status_code in (404,405)
    args=await install_secret(server)
    reply=await server.post(path+"/chat",headers=KEY,json={"message":"test-secure-native "+encoded(args)})
    assert reply.status_code==200,reply.text
    item,=reply.json()["message"]["attachments"]
    assert item["preview"]=="interactive"
    assert (await server.get(item["url"]+"/controls",headers=KEY)).json()["secure"]["target"]=="device"

async def test_management_tools_visible_and_fixed(server):
    data=(await server.get("/v1/tool-library",headers=KEY)).json()
    fixed={t["name"]:t for t in data["tools"] if t.get("management")}
    assert set(fixed)=={"tool_search","tool_call","tool_describe","tool_develop"}
    for name,t in fixed.items():
        assert not t["configurable"] and t["kind"]=="native" and t["id"]=="gateway."+name
    cfg=data["configuration"]
    reply=await server.put("/v1/tool-library/rules",headers=KEY,json={
        "revision":cfg["revision"],
        "edits":{"gateway.tool_develop":tool_policy.DEFAULT}})
    assert reply.status_code==422


@pytest.mark.parametrize("channel",["general"])
async def test_install_proposals(server,monkeypatch,channel):
    flow=await context(server,channel)
    decision=False
    async def approve(turn,signal,req,scope):
        assert scope=="general_other" and req["single_use"]
        if req.get("collision"):
            return "deny"
        assert json.loads(req["details"])["source"]==ARGS["source"]
        return decision
    async def verify(*args):
        assert decision
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    assert (await flow.handle({"action":"proposals"}))["proposals"]==[]
    await flow.handle({"action":"search"})
    args=ARGS|{"action":"submit"}
    if channel=="service":
        ok,rejected=await flow.call(args)
        assert not ok and json.loads(rejected)["status"]=="rejected"
    decision=True
    ok,result=await flow.call(args)
    assert ok,result
    installed=json.loads(result)
    assert installed["status"]=="installed" and installed["verified"]
    assert installed["channel"]==("service:rid" if channel=="service" else channel)
    assert installed["linked_channels"]==(["service:rid"] if channel=="service" else ["general"])
    history=(await flow.handle({"action":"proposals"}))["proposals"]
    assert [r["status"] for r in history]==(["installed","rejected"] if channel=="service" else ["installed"])
    assert history[0]["id"]==installed["proposal_id"] and "source" not in str(history)
    assert not (await server.get("/v1/tool-library/proposals",headers=OTHER)).json()["proposals"]
    assert (await server.get("/v1/tool-library/proposals",headers=KEY)).json()["proposals"]==history
    await flow.handle({"action":"search"})
    ok,duplicate=await flow.call(args)
    assert not ok and json.loads(duplicate)["error"]==("duplicate_skill_tool" if channel=="service" else "tool_not_allowed")


@pytest.fixture(params=["library", "session"])
def secret_scope(request, server):
    runtime = server.gateway.db.tool_runtime
    # Enable the same dynamic development tools as a connected controller.
    with pytest.MonkeyPatch.context() as patch:
        if request.param == "session":
            patch.setattr(runtime, "loop", object())
        yield request.param


@pytest.mark.parametrize("mode,decision", [("general","allow"),("general","deny"),
                                        ("general","auto"),("general","vault_auto"),("general","changed"),("general","rollback")])
async def test_secure_continuation(server,monkeypatch,mode,decision,secret_scope):
    from app.main import CHAT_COOKIE
    from test_gateway import session,wait_status
    from app import vault
    path = (await session(server))
    db=server.gateway.db
    with_file = decision in ("allow","auto","reset")
    if secret_scope == "session":
        from app import tool_development
        from test_vault import candidate
        script = tool_development.make("first", file_candidate() if with_file else candidate())
        args = dict(tool_id=script.tool_id, version=script.version, target="device")
        sid = path.split("/")[-1]
        async with db.tx():
            await db.run("INSERT INTO session_tools VALUES(?,?,?,?)", (sid,mode,script.name,encoded(script.skill)))
            await db.run("INSERT INTO temporary_scripts VALUES(?,?,?,?)", (sid,script.tool_id,script.version,encoded(script.skill)))
    else:
        args=await install_secret(server,with_file)
        cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
        assert (await save(server,cfg,{args["tool_id"]:{"links":["general"],"key":"on_demand"}})).is_success
    calls=[]
    async def enqueue(owner,sid,tid,version,arguments,request_id,**options):
        assert options["secret_proof"]
        if with_file:
            import base64
            from app import tool_io
            from app.sheets_mcp_client import SheetsMcpError
            cb = options["operations"]
            job = dict(owner_id=owner,session_id=sid,channel=mode,tool_id=tid,version=version,turn_id=options["turn"])
            async def read(change=None, **params):
                return await tool_io.operate(db.tool_runtime,job | (change or {}),cb,"gateway.file.input",params)
            if cb.turn.get("secure_resume"):
                message = json.loads(cb.turn["input"])
                info = json.loads(message.split("\n",1)[1])
                assert [f["name"] for f in info["attachments"]] == [name, "note.txt"]
                assert all(secret not in message for secret in (marker,"upload_id","test-private-body"))
                assert (await read(name="note.txt"))["text"]=="test-private-body"
            else:
                assert cb.approved_attachment["ref"] == ref
                with pytest.raises(SheetsMcpError):
                    await read(name="note.txt")
            assert (await read(name=name))["encrypted"]
            for change in ({"tool_id":"other"},{"version":"other"},{"cancel":1},{"turn_id":"other"},
                           {"owner_id":"second"},{"channel":"service:demo"},{"session_id":"other"}):
                with pytest.raises(SheetsMcpError):
                    await read(change,name=name,offset=0)
            for offset in (0,3000):
                chunk = await read(name=name,offset=offset)
                assert base64.b64decode(chunk["content"]) == raw[offset:]
        calls.append((tid,arguments))
        return {"job_id":"test"}
    async def wait(*args,**kwargs):
        return {"ok":True}
    monkeypatch.setattr(db.tool_runtime,"enqueue",enqueue)
    monkeypatch.setattr(db.tool_runtime,"wait",wait)
    original="test-secure-native "+encoded(args)
    payload={"message":original}
    if with_file:
        from test_upload_formats import file, locked_book
        raw, name = locked_book(), "원본.xlsx"
        payload["attachments"]=[file("document",name,raw),dict(kind="text",name="note.txt",text="test-private-body")]
    r=await server.post(path+"/chat",headers=KEY,json=payload)
    assert r.is_success,r.text
    ref=r.json()["turn_id"]+"/upload/0"
    item,=r.json()["message"]["attachments"]
    url=item["url"]
    if mode=="general" and with_file and secret_scope=="session":
        # A plan publishes the general step's card on its root turn.
        root = r.json()["turn_id"]
        async with db.tx():
            await db.run("""INSERT INTO turns(turn_id,session_id,status,created_at,request_id,input)
                VALUES('part',?,'completed',0,'step',?)""",(sid,encoded("pending")))
            await db.run("INSERT INTO chat_plans(turn_id,phase) VALUES(?, 'done')",(root,))
            await db.run("INSERT INTO plan_steps VALUES(?,'part',0,'general','test')",(root,))
            await db.run("UPDATE vault_cards SET turn_id='part' WHERE turn_id=?",(root,))
    headers={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    headers["Cookie"]=f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"
    info=(await server.post(url+"/secure/challenge",headers=headers)).json()
    marker=uuid.uuid4().hex
    body=dict(args,nonce=info["nonce"],revision=info["revision"],action="bind",mode="ask",label="demo",
              scope="chat",values={"username":"user","password":marker},confirm=True)
    if decision=="reset":
        reset=await server.post(path+"/chat",headers=KEY,json={"message":"여기서부터 백지로 가자"})
        assert reset.is_success
    if decision=="auto":
        async with db.tx():
            await db.run("INSERT OR REPLACE INTO first_use_settings VALUES('first','[]')")
        body["mode"]="auto"
    if decision=="changed":
        approve=vault.approve
        async def changed(*a,**kw):
            async with db.tx():
                await db.run("UPDATE vault_links SET revision='replaced'")
            return await approve(*a,**kw)
        monkeypatch.setattr(vault,"approve",changed)
    post=lambda:server.post(url+"/secure/deliver",headers=headers,json=body)
    if decision=="rollback":
        with monkeypatch.context() as m:
            m.setattr("app.main.MAX_QUEUE",0)
            assert (await post()).status_code==429
        assert not await db.one("SELECT 1 FROM vault_links")
        assert not await db.one("SELECT 1 FROM vault_items")
        assert not (await db.one("SELECT used FROM vault_cards"))["used"]
        decision="allow"
    results=await asyncio.gather(post(),post())
    assert sorted(x.status_code for x in results)==[200,409]
    receipt=next(x.json() for x in results if x.is_success)
    if decision=="reset":
        assert receipt=={"outcome":"stored"} and not calls
        assert not await db.one("SELECT * FROM vault_resumes")
        return
    tid=receipt["resume_turn"]
    assert receipt["intent_parent"] == r.json()["turn_id"]
    run=path+"/turns/"+tid
    if decision in ("auto","changed"):
        done=await wait_status(server,run,"completed")
        expected={"ok":True} if decision=="auto" else {"error":"vault_review_required"}
        response = json.loads(done["message"]["content"])
        if secret_scope == "session" and decision == "changed":
            assert response["error"] == expected["error"] and "reason" in response
        else:
            assert response == expected
        assert len(calls)==int(decision=="auto")
        if decision=="auto":
            # A later message in this same conversation must still prompt, even in auto mode.
            await retry_file(server,path,db,ref,name,calls)
        return
    for _ in range(150):
        state=(await server.get(run,headers=KEY)).json()
        if state.get("approvals") or state["status"] not in ("queued","running"):
            break
        await asyncio.sleep(.025)
    assert state.get("approvals"),state
    approval,=state["approvals"]
    assert approval["vault_confirmation"] and not calls
    assert (await server.get(run,headers=OTHER)).status_code==404
    pending,=(await server.get(path,headers=KEY)).json()["pending_turns"]
    assert pending["turn_id"]==tid and pending["input"] is None
    assert pending["intent_parent"] == state["intent_parent"] == receipt["intent_parent"]
    for _ in range(2):
        card=(await server.get(url+"/controls",headers=headers)).json()["secure"]
        assert card["stored"] and card["resume_turn"]==tid
        assert card["intent_parent"] == receipt["intent_parent"]
    if decision=="vault_auto":
        assert approval["vault_auto_available"]
        assert (await server.post(run+"/approvals/"+approval["id"],headers=KEY,json={"decision":decision})).status_code==403
    res=await server.post(run+"/approvals/"+approval["id"],headers=headers if decision=="vault_auto" else KEY,json={"decision":decision})
    if decision=="vault_auto":
        assert res.is_success,res.text
        assert (await db.one("SELECT mode FROM vault_links"))["mode"]=="auto"
        decision="allow"
    assert res.is_success,res.text
    result=await wait_status(server,run,"completed")
    assert calls==([(args["tool_id"],{"device":"device"})] if decision=="allow" else [])
    response = json.loads(result["message"]["content"])
    if secret_scope == "session" and decision == "deny":
        assert response["error"] == "tool_approval_denied" and "reason" in response
    else:
        assert response == ({"ok":True} if decision=="allow" else {"error":"tool_approval_denied"})
    history=(await server.get(path+"/history",headers=KEY)).json()
    assert len(history["data"])==2 and history["data"][0]["input"]["content"]==original
    assert history["data"][1]["turn_id"]==tid and history["data"][1]["input"] is None
    assert (await db.one("SELECT COUNT(*) n FROM vault_resumes"))["n"]==1
    assert not await db.one("SELECT 1 FROM chat_uploads WHERE turn_id=?",(tid,))
    if decision=="allow" and with_file and mode=="general":
        await retry_file(server,path,db,ref,name,calls)
    for table in ("events","turns","vault_resumes","vault_cards","reply_artifacts","vault_items"):
        assert marker not in str(await db.all("SELECT * FROM "+table))


@pytest.mark.parametrize("channel", ["general"])
async def test_session_dispatch_next_turn(server, monkeypatch, channel):
    from app import tool_development as dev
    flow = await context(server, channel)
    db, turn = flow.db, flow.turn
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing, "verify", verify)
    await flow.handle({"action":"search"})
    item = await flow.handle(ARGS | {"scope":"session"})
    transient = await flow.handle(ARGS | {"scope":"turn", "name":"turn_only"})
    assert not item["linked_channels"]
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
        await db.run("""INSERT INTO turns(turn_id,session_id,status,created_at,request_id)
                     VALUES('next',?,'running',1,'next')""",(turn["session_id"],))
    fresh = dev.Development(server.gateway, turn | {"turn_id":"next"}, asyncio.Event())
    cfg = await tool_policy.settings(db, "first")
    ch = "service:rid" if channel == "service" else channel
    stamp = await tool_policy.service_stamp(db,"first","rid") if channel == "service" else None
    dispatch = tool_policy.Dispatch(db,"first",ch,cfg,[dev.SPEC],authoring=fresh)
    async def call(name, args, success=True):
        ok, raw = await dispatch.call(name, args, None)
        assert ok == success, raw
        return json.loads(raw)
    for scope in ("available", "on_demand", "direct"):
        found = (await call("tool_search", {"scope":scope, "query":"add_two"}))["tools"]
        assert [t["tool_id"] for t in found] == ([] if scope=="direct" else [item["tool_id"]])
    ref = {"tool_id":item["tool_id"]}
    detail = await call("tool_describe", ref)
    assert (await call("tool_search", {"query":"add_two", "detail":"execution"}))["tools"] == [detail]
    assert detail["scope"]=="session" and detail["mode"]=="on_demand" and detail["channel"]==ch
    assert detail["input_schema"] == ARGS["input_schema"] and detail["output_schema"] == ARGS["output_schema"]
    assert not detail["constraints"]["direct_schedule"] and "source" not in detail
    assert (await call("tool_describe", {"tool_id":transient["tool_id"]}, False))["error"]=="tool_not_found"
    run = dict(ref, version=item["version"], arguments={"n":3})
    assert (await call("tool_call",run | {"version":"old"}, False))["error"]=="tool_version_changed"
    assert (await call("tool_call",run | {"arguments":{}}, False))["error"]=="invalid_skill_arguments"
    calls=[]
    async def execute(script,permanent,arguments,actual):
        calls.append((script.tool_id,permanent,arguments,actual))
        return {"sum":5}
    monkeypatch.setattr(fresh,"run",execute)
    assert await call("tool_call",run)=={"sum":5}
    assert calls==[(item["tool_id"],False,{"n":3},ch)]
    await db.run("DELETE FROM session_tools WHERE session_id=?",(turn["session_id"],))
    assert (await call("tool_call",run,False))["error"]=="tool_not_found"
    assert len(calls)==1


async def test_session_visibility_and_permissions(server):
    from app import tool_development as dev
    from test_gateway import session
    flow = await context(server,"general")
    db = flow.db
    sid = (await session(server)).split("/")[-1]
    cfg = await tool_policy.settings(db,"first")
    dispatch = tool_policy.Dispatch(db,"first","general",cfg,[dev.SPEC],authoring=flow)
    script=dev.make("first",ARGS)
    ref={"tool_id":script.tool_id}
    async def error():
        ok, raw = await dispatch.call("tool_describe",ref,None)
        assert not ok
        return json.loads(raw)
    await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",(sid,"general",script.name,encoded(script.skill)))
    assert await error()=={"error":"tool_session_mismatch"}
    assert script.tool_id not in (await dispatch.call("tool_search",{},None))[1]
    await db.run("UPDATE sessions SET owner_id='second' WHERE session_id=?",(sid,))
    assert await error()=={"error":"tool_not_found"}
    await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",(flow.turn["session_id"],"general",script.name,encoded(script.skill)))
    await db.run("INSERT INTO tool_rules(owner_id,revision,rules) VALUES('first',1,?)",
                 (encoded({script.tool_id:{"general":"disabled"}}),))
    assert await error()=={"error":"tool_disabled"}
    assert script.tool_id not in (await dispatch.call("tool_search",{},None))[1]
    await db.run("DELETE FROM tool_rules WHERE owner_id='first'")
    flow.turn["read_only_plan"]=True
    assert await error()=={"error":"tool_not_allowed"}
