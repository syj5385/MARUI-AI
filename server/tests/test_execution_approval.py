"""Exercise real owner boundaries, SQLite preferences, approval routes and runtime dispatch."""
import asyncio
import pytest
from app import tool_testing, execution_approval as policy, tool_capabilities as caps
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server, KEY, OTHER
from test_tool_development import context, ARGS

BASE="/v1/settings/general/tool-approval?scope=tool"
LIB="/v1/tool-library"


async def setup(server,monkeypatch,channel="general",library=False):
    flow=await context(server,channel)
    async def verify(*a): pass
    async def isolated(rt,owner,payload,wheels,**kw):
        return {"sum":payload["input"]["n"]+2}
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(tool_testing,"isolated",isolated)
    inputs={}
    async def enqueue(owner,sid,tid,ver,args,jid,**kwargs):
        inputs[jid]=args
        return {"job_id":jid}
    async def wait(jid,*args,**kwargs):
        return {"sum":inputs.pop(jid)["n"]+2}
    monkeypatch.setattr(flow.db.tool_runtime,"enqueue",enqueue)
    monkeypatch.setattr(flow.db.tool_runtime,"wait",wait)
    await flow.handle({"action":"search"})
    handle=await flow.handle(ARGS|{"reusable":library,"scope":"library" if library else "session"})
    return flow,handle


async def wait_card(flow):
    async with asyncio.timeout(3):
        while True:
            cards=flow.gateway.approvals.pending_for("turn_demo",scopes=("general_other",))
            if cards:
                return cards[0]
            await asyncio.sleep(.01)


async def decide(server,flow,card,decision,key=KEY):
    path="/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo/approvals/"+card["id"]
    return await server.post(path,headers=key,json={"decision":decision})


def run(flow,h,n):
    return flow.handle(dict(action="run",tool_id=h["tool_id"],version=h["version"],arguments={"n":n}))


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant"])
async def test_auto_boundary_14_inputs(server,monkeypatch,channel):
    flow,h=await setup(server,monkeypatch,channel)
    assert (await server.put(BASE,headers=KEY,json={"mode":"auto"})).is_success
    for n in range(14):
        assert await asyncio.wait_for(run(flow,h,n),1)=={"sum":n+2}
    assert not await flow.db.all("SELECT * FROM events WHERE event_type='approval.requested'")
    assert len(await flow.db.all("SELECT * FROM events WHERE event_type='approval.resolved'"))==14
    assert not await flow.db.all("SELECT * FROM execution_preferences")


@pytest.mark.asyncio
async def test_first_use_parallel_and_cross_turn(server,monkeypatch):
    flow,h=await setup(server,monkeypatch)
    spec=policy.descriptor(h["tool_id"],h["version"],"demo",["gateway.network","gateway.file.read"],False)
    async def run_once():
        return await flow.gateway.approvals.request(flow.turn,flow.signal,{"title":"demo","single_use":True},
            scope="general_other",execution=spec)
    for decision,expected in [("deny",False),("allow",True)]:
        task=asyncio.create_task(run_once())
        card=await wait_card(flow)
        assert not (await decide(server,flow,card,"tool_auto",OTHER)).is_success
        assert (await decide(server,flow,card,decision)).is_success and await task==expected
    tasks=[asyncio.create_task(run_once()) for _ in range(14)]
    card=await wait_card(flow)
    assert (await decide(server,flow,card,"tool_auto")).is_success
    assert all(await asyncio.wait_for(asyncio.gather(*tasks),5))
    assert len(await flow.db.all("SELECT * FROM events WHERE event_type='approval.requested'"))==3
    flow.gateway.approvals.clear("turn_demo")
    assert await asyncio.wait_for(run_once(),1)


@pytest.mark.asyncio
async def test_conditional_and_safety(server,monkeypatch):
    flow,h=await setup(server,monkeypatch)
    assert (await server.put(BASE,headers=KEY,json={"mode":"conditional"})).is_success
    async def configure(rules):
        path="/v1/settings/workspace-permissions"
        revision=(await server.get(path,headers=KEY)).json()["revision"]
        assert (await server.put(path,headers=KEY,json={"content":rules,"expected_revision":revision})).is_success
    await configure("\x60\x60\x60marui-approval\nallow isolated_tool /add_two\n\x60\x60\x60")
    assert await asyncio.wait_for(run(flow,h,1),1)=={"sum":3}
    await configure("\x60\x60\x60marui-approval\ndeny isolated_tool /add_two\n\x60\x60\x60")
    with pytest.raises(SheetsMcpError):
        await asyncio.wait_for(run(flow,h,2),1)
    await configure("")
    assert await asyncio.wait_for(run(flow,h,3),1)=={"sum":5}
    assert not await flow.db.all("SELECT * FROM execution_preferences")


@pytest.mark.asyncio
async def test_saved_mode_version_revocation(server,monkeypatch):
    flow,h=await setup(server,monkeypatch,library=True)
    async def info():
        data=(await server.get(LIB,headers=KEY)).json()
        return next(t["execution"] for t in data["tools"] if t["id"]==h["tool_id"])
    def edit(data,mode):
        return dict(tool_id=h["tool_id"],mode=mode,**{k:data[k] for k in ("activation","stamp","revision","default")})
    spec=policy.descriptor(h["tool_id"],h["version"],ARGS["name"],[])
    async def check():
        return await flow.gateway.approvals.request(flow.turn,flow.signal,
            {"title":"approved","details":"","single_use":True},scope="general_other",execution=spec)
    assert (await server.put(LIB+"/approval",headers=KEY,json=edit(await info(),"ask"))).is_success
    before=await info()
    task=asyncio.create_task(check())
    card=await wait_card(flow)
    assert card["execution"]["library"]
    assert (await decide(server,flow,card,"tool_auto")).is_success
    assert await task and await asyncio.wait_for(check(),1)
    saved=await info()
    assert saved["selected"]=="auto"
    for key,data in [(KEY,before),(OTHER,saved)]:
        assert not (await server.put(LIB+"/approval",headers=key,json=edit(data,"ask"))).is_success
    result=await server.put(LIB+"/approval",headers=KEY,json=edit(saved,"conditional"))
    assert result.is_success and result.json()["mode"]=="conditional"
    task=asyncio.create_task(check())
    card=await wait_card(flow)
    assert (await decide(server,flow,card,"tool_auto")).is_success and await task
    assert (await info())["selected"]=="auto"
    async with flow.db.tx():
        assert (await policy.state(flow.db,"first",dict(spec,version="changed"),"auto"))["mode"]=="auto"
        await flow.db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
    assert (await info())["selected"]=="auto"


@pytest.mark.asyncio
async def test_approval_quota_and_sensitive_deny(server,monkeypatch):
    flow,h=await setup(server,monkeypatch)
    monkeypatch.setattr("app.main.RATE_LIMIT",3)
    for _ in range(4):
        response=await server.get(BASE,headers=KEY)
    assert response.status_code==429
    task=asyncio.create_task(flow.gateway.approvals.request(flow.turn,flow.signal,
        {"title":"sensitive","details":"","single_use":True},scope="general_other"))
    card=await wait_card(flow)
    for choice in ("tool_auto","read_turn"):
        assert (await decide(server,flow,card,choice)).status_code==409
    assert (await decide(server,flow,card,"deny")).is_success and not await task
    assert (await decide(server,flow,card,"allow")).status_code==429


@pytest.mark.asyncio
async def test_read_binding_and_modes(server,monkeypatch):
    flow,h=await setup(server,monkeypatch)
    assert (await server.put(BASE,headers=KEY,json={"mode":"auto"})).is_success
    async def request(stamp=None,ops=None):
        return await flow.gateway.approvals.request(flow.turn,flow.signal,
            {"title":"effect","details":"","single_use":True},scope="general_other",read_scope=stamp,
            execution=policy.descriptor(h["tool_id"],h["version"],"example",ops,False) if ops else None)
    task=asyncio.create_task(request("scope1"))
    card=await wait_card(flow)
    assert card["repeat_read"] and (await decide(server,flow,card,"read_turn")).is_success
    assert await task and await asyncio.wait_for(request("scope1"),1)
    for stamp,ops in [("scope2",None),(None,None),(None,["gateway.network"])]:
        task=asyncio.create_task(request(stamp,ops))
        assert (await decide(server,flow,await wait_card(flow),"deny")).is_success
        assert not await task
    spec=policy.descriptor("t","v","test",["gateway.custom"])
    saved=policy.signature(spec)
    assert policy.signature(spec|{"version":"v2"})!=saved


@pytest.mark.asyncio
async def test_cookie_approval_limit_and_library_settings(server,monkeypatch):
    from app.main import CHAT_COOKIE
    flow,h=await setup(server,monkeypatch,library=True)
    headers={"Origin":"https://test","X-Chat-Client":"web"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    browser=headers|{"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    data=(await server.get(LIB,headers=browser)).json()
    tool=next(t for t in data["tools"] if t["id"]==h["tool_id"])
    state=tool["execution"]
    edit={key:state[key] for key in ("stamp","revision","default","activation")}
    res=await server.put(LIB+"/approval",headers=browser,json=dict(edit,tool_id=tool["id"],mode="ask"))
    assert res.is_success and res.json()["selected"]=="ask"
    monkeypatch.setattr("app.main.RATE_LIMIT",2)
    assert (await server.get(BASE,headers=browser)).status_code==429
    task=asyncio.create_task(flow.gateway.approvals.request(flow.turn,flow.signal,
        {"title":"one","details":"","single_use":True},scope="general_other"))
    assert (await decide(server,flow,await wait_card(flow),"allow",browser)).is_success
    assert await task


@pytest.mark.asyncio
async def test_vault_confirmation_overrides_execution_auto(server,monkeypatch):
    flow,h=await setup(server,monkeypatch)
    assert (await server.put(BASE,headers=KEY,json={"mode":"auto"})).is_success
    task=asyncio.create_task(flow.gateway.approvals.request(flow.turn,flow.signal,
        {"title":"account","details":"","vault_confirmation":True,"single_use":True},scope="general_other",
        execution=policy.descriptor(h["tool_id"],h["version"],"example",[],False)))
    card=await wait_card(flow)
    assert (await decide(server,flow,card,"deny")).is_success
    assert not await task
