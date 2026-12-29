"""Regression coverage for publishing a tool while a dispatch is already active."""
import asyncio
import json
import pytest
from app import task_progress, tool_development as dev, tool_policy as policy, tool_testing
from app.general_context import SHARED_RULES
from test_gateway import server
from test_tool_development import context, ARGS
from test_service_library import shared_flow, CODE
from test_session_edit import checked, ref

pytestmark=pytest.mark.asyncio


async def dispatch(flow,channel):
    db=flow.db
    stamp=await policy.service_stamp(db,flow.owner,"rid") if channel=="service:rid" else None
    cfg=await policy.settings(db,flow.owner)
    return policy.Dispatch(db,flow.owner,channel,cfg,[dev.SERVICE_SPEC if stamp else dev.SPEC,
        task_progress.SPEC,{"name":"old_alias","description":"unrelated"}],authoring=flow,service_stamp=stamp)


async def publish(server,monkeypatch,channel):
    flow=await context(server,channel)
    ch="service:rid" if channel=="service" else channel
    d=await dispatch(flow,ch)
    async def verify(*args): pass
    async def grant(*a,**kw): return True
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(flow.gateway.approvals,"request",grant)
    async def invoke(name,args):
        assert name=="tool_develop"
        return await flow.call(args)
    await flow.handle({"action":"search"})
    ok,out=await d.call("tool_develop",dict(ARGS,name="news_search",action="submit"),invoke)
    item=json.loads(out)
    assert ok and item["status"]=="installed" and item["next"]=="run" and ch in item["linked_channels"]
    return flow,d,item


@pytest.mark.parametrize("channel",["general","service"])
async def test_publish_and_run(server,monkeypatch,channel):
    flow,d,item=await publish(server,monkeypatch,channel)
    tid=item["tool_id"]
    assert tid not in [b.tid for b in d.bindings.values()]
    for scope in ("available","on_demand","direct"):
        ok,out=await d.call("tool_search",dict(query="news_search",scope=scope),None)
        assert ok,out
        assert [t["tool_id"] for t in json.loads(out)["tools"]]==([] if scope=="direct" else [tid])
    ok,out=await d.call("tool_describe",{"tool_id":tid},None)
    desc=json.loads(out)
    assert ok and desc["same_turn"] and desc["version"]==item["version"] and desc["scope"]=="library"
    assert desc["input_schema"]==ARGS["input_schema"] and "source" not in desc
    ok, result = await d.call("tool_search", dict(query="news_search", detail="execution"), None)
    assert ok and json.loads(result)["tools"] == [desc]
    args=dict(ref(item),arguments={"n":2})
    assert not (await d.call("tool_call",args|{"version":"old"},None))[0]
    assert not (await d.call("tool_call",args|{"arguments":{}},None))[0]
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")
    rt=flow.db.tool_runtime
    rt.loop=asyncio.create_task(asyncio.sleep(60))
    async def wait(jid,*a,**kw):
        row=await flow.db.one("SELECT * FROM tool_jobs WHERE job_id=?",(jid,))
        assert row["version"]==item["version"] and row["tool_id"]==tid and row["channel"]==d.channel
        assert json.loads(flow.db.key_cipher.decrypt(row["payload"]))==args["arguments"]
        return {"sum":4}
    monkeypatch.setattr(rt,"wait",wait)
    try:
        ok,out=await d.call("tool_call",args,None)
        assert ok and json.loads(out)=={"sum":4},out
        assert len(await flow.db.all("SELECT 1 FROM tool_jobs"))==1
    finally:
        rt.loop.cancel()
        rt.loop=None


@pytest.mark.parametrize("case,code",[("unlink","tool_not_linked"),("disabled","tool_disabled"),
    ("approval","tool_approval_denied"),("cancel","tool_not_allowed"),("version","tool_version_changed")])
async def test_live_guards(server,monkeypatch,case,code,caplog):
    flow,d,item=await publish(server,monkeypatch,"general")
    tid=item["tool_id"]
    db=flow.db
    if case=="approval":
        async def deny(*a,**kw):return False
        monkeypatch.setattr(flow.gateway.approvals,"request",deny)
    elif case=="cancel":
        await db.run("UPDATE turns SET cancel_requested=1")
    elif case=="version":
        await db.run("UPDATE skill_catalogs SET skills='[]'")
    else:
        rule={"links":[] if case=="unlink" else ["general"],"key":"disabled" if case=="disabled" else "on_demand"}
        await db.run("UPDATE tool_rules SET rules=?",(json.dumps({tid:rule}),))
    args=dict(ref(item),arguments={"n":938371})
    for name in ("tool_call","tool_develop"):
        async def invoke(name,args):return await flow.call(args)
        ok,out=await d.call(name,args if name=="tool_call" else dict(args,action="run"),invoke)
        assert not ok and json.loads(out)["error"]==code,out
    assert "938371" not in caplog.text and tid not in caplog.text and code in caplog.text
    assert not await db.one("SELECT 1 FROM tool_jobs")


async def test_service_history_and_progress(server,monkeypatch):
    flow,first,second=await shared_flow(server,monkeypatch)
    db=flow.db
    d=await dispatch(flow,"service:rid")
    async def invoke(name,args):
        if name==task_progress.NAME:
            return await task_progress.publish(db,flow.turn,flow.signal,args)
        assert name=="tool_develop"
        return await flow.call(args)
    async def verify(*args): pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    result=await checked(flow,"repair",second,source=CODE+"\n# updated",tests=ARGS["tests"],
                       arguments={"regressions":{"first":{"tests":ARGS["tests"]}}})
    ok,out=await d.call("tool_develop",dict(ref(result),action="history"),invoke)
    data=json.loads(out)
    assert ok and data["current"]==result["version"] and len(data["items"])==2
    assert all(set(i)=={"version","reason","changed_at"} for i in data["items"])
    await checked(flow,"history",second,"tool_version_changed")
    await checked(flow,"usage",result,"tool_action_unsupported")
    assert (await d.call(task_progress.NAME,{"current":"저장 확인"},invoke))[0]
    assert not (await d.call("old_alias",{},invoke))[0]
    ok,out=await d.call("tool_describe",dict(tool_id=result["tool_id"]),invoke)
    assert ok and json.loads(out)["version"]==result["version"],out
    await db.run("UPDATE managed_service_profiles SET skill_ids='[]',revision=revision+1")
    await checked(flow,"history",result,"tool_not_allowed")
    for name,args in [(task_progress.NAME,{"current":"수정"}),("tool_call",dict(ref(result),arguments={"n":1}))]:
        ok,out=await d.call(name,args,invoke)
        assert not ok and json.loads(out)["error"]=="tool_binding_changed"
    assert not await db.one("SELECT 1 FROM tool_jobs")


async def test_shared_publication_reminder():
    assert len([r for r in SHARED_RULES if "next=run" in r])==1
    for spec in (dev.SPEC,dev.SERVICE_SPEC):
        for text in (spec["description"],dev.guidance([spec])):
            assert "next=run" in text and "management_actions" in text


async def test_stale_dispatch_cannot_borrow_a_publication(server,monkeypatch):
    flow,d,item=await publish(server,monkeypatch,"general")
    other=dev.Development(flow.gateway,flow.turn,asyncio.Event())
    stale=await dispatch(other,"general")
    args=dict(ref(item),arguments={"n":2})
    ok,out=await stale.call("tool_call",args,None)
    assert not ok and json.loads(out)["error"]=="tool_catalog_stale"
    await flow.db.run("UPDATE clients SET codex_access=0 WHERE owner_id='first'")
    assert not (await d.call("tool_call",args,None))[0]
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")


@pytest.mark.parametrize("channel",["general","service"])
async def test_promotion_same_turn(server,monkeypatch,channel):
    flow=await context(server,channel)
    d=await dispatch(flow,"service:rid" if channel=="service" else channel)
    async def verify(*args):pass
    async def allow(*args,**kw):return True
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(flow.gateway.approvals,"request",allow)
    await flow.handle({"action":"search"})
    local=await flow.handle(dict(ARGS,scope="session"))
    await flow.handle({"action":"search"})
    promoted=await checked(flow,"promote",local)
    assert ref(promoted)==ref(local) and not promoted["executed"]
    ok,out=await d.call("tool_describe",{"tool_id":local["tool_id"]},None)
    assert ok and json.loads(out)["scope"]=="library"
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")
