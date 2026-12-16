import asyncio
import json
import uuid

import pytest
from app import interactive_view, secure_actions, tool_capabilities, tool_policy, tool_testing
from app.artifacts import ArtifactOutput
from app.service_tools import tool_spec
from app.store import encoded
from test_gateway import KEY, OTHER, server
from test_tool_development import ARGS, context
from test_tool_execution import setup, save

pytestmark=pytest.mark.asyncio

@pytest.mark.parametrize("channel",["instant","general"])
async def test_delete_topic_requires_fresh_read_and_confirmation(server,monkeypatch,channel):
    flow=await context(server,channel)
    db,turn=flow.db,flow.turn
    turn["instructions_memory"]=None
    ctx=db.general_context
    ctx.remember("first","sample","Example sentence")
    ctx.remember("second","sample","Other entry")
    result=False
    async def approve(t,signal,request,scope):
        assert scope=="general_other" and request["single_use"] and "sample.md" in request["details"]
        return result
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    async def call(name="delete",topic="sample"):
        ok,data=await flow.gateway.call_general_memory(turn,flow.signal,"general_memory_"+name,{"topic":topic})
        return json.loads(data)
    assert (await call())["error"]=="memory_topic_read_required"
    for name in ("memory.md","AGENT.md","../other"):
        assert "error" in await call(topic=name)
    await call("read")
    assert (await call())["error"]=="memory_delete_denied"
    result=True
    await call("read")
    ctx.remember("first","sample","New sentence")
    assert (await call())["error"]=="memory_version_conflict"
    await call("read")
    turn["read_only_plan"]=True
    assert (await call())["error"]=="read_only_phase"
    turn["read_only_plan"]=False
    assert (await call())["deleted"]
    assert "sample" not in ctx.index("first") and "sample" in ctx.index("second")
    assert "sample.md" in (await call("read"))["missing"]


async def attach(flow,manifest):
    db=flow.db
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
        await db.run("INSERT INTO reply_artifacts(turn_id,position,name,data) VALUES('turn_demo',0,'demo.marui.json',?)",(manifest,))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('turn_demo',0,?)",(interactive_view.MIME,))
    return "/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo/artifacts/0"


@pytest.mark.parametrize("mode",["basic","bearer"])
async def test_host_only_secret_delivery(server,monkeypatch,mode):
    flow=await context(server,"instant")
    operator="/v1/admin/keys/first/secure-targets"
    target=dict(connection="sample",scheme=mode,url="https://auth.example.invalid/check")
    assert (await server.put(operator,headers=OTHER,json=target)).status_code==403
    assert (await server.put(operator,headers=KEY,json=target|{"url":"http://a/"})).status_code==422
    assert (await server.put(operator,headers=KEY,json=target)).is_success
    out=flow.turn["artifact_output"]=ArtifactOutput()
    ok,_=await secure_actions.prepare(flow.db,flow.turn,{"connection":"sample"})
    assert ok
    raw=out.files["secure-input.marui.json"]
    assert not interactive_view.parse(encoded(json.loads(raw)|{"html":"untrusted"}))
    path=await attach(flow,raw)
    headers=KEY|{"X-Forwarded-Proto":"https"}
    assert (await server.post(path+"/secure/challenge",headers=KEY)).status_code==403
    assert (await server.get(path+"/controls",headers=OTHER)).status_code==404
    assert (await server.get(path+"/controls",headers=KEY)).json()["secure"]["last"] is None
    nonce=(await server.post(path+"/secure/challenge",headers=headers)).json()["nonce"]
    marker=uuid.uuid4().hex
    body=dict(nonce=nonce,secret=marker,confirm=True)
    if mode=="basic":
        body.update(username="demo")
    calls=[]
    async def check(dest,values):
        assert values.secret.get_secret_value()==marker and dest["url"]==target["url"]
        calls.append(True)
        return "accepted"
    monkeypatch.setattr(secure_actions,"check",check)
    post=lambda body:server.post(path+"/secure/deliver",headers=headers,json=body)
    for denied in (body|{"confirm":False},body|{"url":"https://other.invalid/"},body|{"nonce":"x"*32}):
        res=await post(denied)
        assert not res.is_success and marker not in res.text
    assert calls==[]
    res=await asyncio.gather(post(body),post(body))
    assert sorted(r.status_code for r in res)==[200,409] and calls==[True]
    assert (await server.get(path+"/controls",headers=KEY)).json()["secure"]["last"]=="accepted"
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")
    for table in ("secure_challenges","secure_outcomes","reply_artifacts","events","turns","idempotency"):
        assert marker not in str(await flow.db.all("SELECT * FROM "+table))
    assert (await server.put(operator,headers=KEY,json=target)).is_success
    assert (await server.post(path+"/secure/challenge",headers=headers)).status_code==409


async def test_review_is_not_runtime_authority(server):
    flow=await context(server,"service")
    args=dict(action="request_capability",capability="gateway.demo",name="demo",reason="Read a bounded mock")
    assert not (await flow.call(args|{"reason":"token=sample"}))[0]
    ticket=await flow.handle(args)
    assert ticket==await flow.handle(args)
    assert not (await server.get(tool_capabilities.PATH,headers=OTHER)).json()["requests"]
    path="/v1/admin/tool-requests/"+ticket["id"]+"/reviewed"
    assert (await server.post(path,headers=OTHER)).status_code==403
    assert (await server.post(path,headers=KEY)).is_success
    assert not (await flow.handle({"action":"requests"}))["requests"][0]["available"]
    _,data=await flow.call(ARGS|{"name":"demo","action":"resume","request_id":ticket["id"],"operations":["gateway.demo"]})
    assert json.loads(data)["error"]=="gateway_capability_pending"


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


async def test_review_resume_and_general_sdk(server,monkeypatch):
    flow=await context(server,"instant")
    args=dict(action="request_capability",capability="gateway.runtime",name=ARGS["name"],reason="Read sandbox limits")
    with monkeypatch.context() as m:
        m.delitem(tool_capabilities.SDK,"gateway.runtime")
        ticket=await flow.handle(args)
        assert ticket["status"]=="pending"
        assert (await server.post("/v1/admin/tool-requests/"+ticket["id"]+"/reviewed",headers=KEY)).is_success
    candidate=dict(ARGS,action="resume",request_id=ticket["id"],operations=["gateway.runtime"],
                   mocks={"gateway.runtime":{"memory_mib":256}},
                   source="def run(job,operation): return {'sum':operation('gateway.runtime')['memory_mib']}",
                   tests=[{"input":{"n":1},"expected":{"sum":256}}])
    async def approve(*a,**kw):
        return True
    validated=[]
    async def verify(*a):
        validated.append(a[-1].name)
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    handle=await flow.handle(candidate)
    assert handle["verified"] and validated==[ARGS["name"]]
    assert (await flow.handle({"action":"requests"}))["requests"][0]["status"]=="verified"
    assert not await flow.db.one("SELECT * FROM tool_jobs")
    bound=tool_capabilities.GeneralOperations(flow.gateway,flow.turn,["gateway.runtime","state.get"])
    assert not (await bound("gateway.runtime",{}))["network"]
    from app.sheets_mcp_client import SheetsMcpError
    with pytest.raises(SheetsMcpError):
        await bound("state.get",{})


@pytest.mark.parametrize("status,expected",[(200,"accepted"),(401,"denied"),(302,"unknown"),(503,"unknown")])
async def test_auth_response_never_exposes_content_or_follows_redirect(server,monkeypatch,status,expected):
    class Session:
        def __init__(self,**kw):
            assert not kw["trust_env"]
        async def __aenter__(self):
            return self
        async def __aexit__(self,*a):
            pass
        def get(self,url,headers,allow_redirects):
            assert not allow_redirects and url=="https://example.invalid/check"
            assert headers=={"Authorization":"Bearer demo"}
            self.status=status
            return self
    monkeypatch.setattr(secure_actions.aiohttp,"ClientSession",Session)
    result=await secure_actions.check(dict(scheme="bearer",url="https://example.invalid/check"),
        secure_actions.Delivery(secret="demo",nonce="0"*32,confirm=True))
    assert result==expected


async def test_secure_card_via_model_without_runner(server):
    from test_gateway import session
    path=await session(server)
    registration=await server.put("/v1/admin/keys/first/secure-targets",headers=KEY,
        json={"connection":"sample","scheme":"basic","url":"https://example.invalid/check"})
    assert registration.is_success
    reply=await server.post(path+"/chat",headers=KEY,json={"message":"test-secure-native"})
    assert reply.status_code==200,reply.text
    item,=reply.json()["message"]["attachments"]
    assert item["preview"]=="interactive"
    assert (await server.get(item["url"]+"/controls",headers=KEY)).json()["secure"]["scheme"]=="basic"

async def test_management_tools_visible_and_fixed(server):
    data=(await server.get("/v1/tool-library",headers=KEY)).json()
    fixed={t["name"]:t for t in data["tools"] if t.get("management")}
    assert set(fixed)=={"tool_search","tool_call","tool_describe","tool_develop"}
    for name,t in fixed.items():
        assert not t["configurable"] and t["kind"]=="native" and t["id"]=="gateway."+name
    cfg=data["configuration"]
    reply=await server.put("/v1/tool-library/rules",headers=KEY,json={
        "revision":cfg["revision"],"memory_revision":cfg["memory_revision"],
        "edits":{"gateway.tool_develop":tool_policy.DEFAULT}})
    assert reply.status_code==422


@pytest.mark.parametrize("channel",["instant","general","service"])
async def test_install_proposals(server,monkeypatch,channel):
    flow=await context(server,channel)
    decision=False
    async def approve(turn,signal,req,scope):
        assert scope=="general_other" and req["single_use"]
        assert json.loads(req["details"])["source"]==ARGS["source"]
        return decision
    async def verify(*args):
        assert decision
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    monkeypatch.setattr(tool_testing,"verify",verify)
    assert (await flow.handle({"action":"proposals"}))["proposals"]==[]
    await flow.handle({"action":"search"})
    args=ARGS|{"action":"submit"}
    ok,rejected=await flow.call(args)
    assert not ok and json.loads(rejected)["status"]=="rejected"
    decision=True
    ok,result=await flow.call(args)
    assert ok,result
    installed=json.loads(result)
    assert installed["status"]=="installed" and installed["verified"]
    history=(await flow.handle({"action":"proposals"}))["proposals"]
    assert [r["status"] for r in history]==["installed","rejected"]
    assert history[0]["id"]==installed["proposal_id"] and "source" not in str(history)
    assert not (await server.get("/v1/tool-library/requests",headers=OTHER)).json()["proposals"]
    assert (await server.get("/v1/tool-library/requests",headers=KEY)).json()["proposals"]==history
    await flow.handle({"action":"search"})
    ok,duplicate=await flow.call(args)
    assert not ok and json.loads(duplicate)["error"]=="duplicate_skill_tool"

async def test_instant_memory_deletion_via_model_and_http_approval(server):
    sid=(await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
    path="/v1/sessions/"+sid
    ctx=server.gateway.db.general_context
    ctx.remember("first","sample","Example sentence")
    target=ctx.scope("first")/"topics/sample.md"
    for decision in ("deny","allow"):
        async with asyncio.timeout(10):
            task=asyncio.create_task(server.post(path+"/chat",headers=KEY,json={"message":"test-delete-native"}))
            try:
                pending=server.gateway.approvals.pending
                while not pending:
                    assert not task.done(),task.result().text
                    await asyncio.sleep(.01)
                (tid,aid),(_,scope,approval)=next(iter(pending.items()))
                assert scope=="general_other" and approval["single_use"] and target.exists()
                url=path+"/turns/"+tid+"/approvals/"+aid
                assert not (await server.post(url,headers=OTHER,json={"decision":"allow"})).is_success
                assert (await server.post(url,headers=KEY,json={"decision":decision})).is_success
                response=await task
                assert response.is_success,response.text
                assert target.exists()==(decision=="deny")
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
