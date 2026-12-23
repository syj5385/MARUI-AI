import json
from types import SimpleNamespace

import pytest

from app import skill_import, tool_policy, tool_testing
from test_tool_development import ARGS, context, server


async def linked(server, monkeypatch, channel="general"):
    flow = await context(server,channel)
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    item = await flow.handle(ARGS)
    return flow, {k:item[k] for k in ("tool_id","version")}


@pytest.mark.asyncio
async def test_management_approval_and_binding(server,monkeypatch):
    flow, ref = await linked(server,monkeypatch)
    calls = []
    async def approve(turn,signal,request,scope):
        calls.append(request)
        return len(calls)>1
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    assert (await flow.handle(dict(ref, action="history")))["current"] == ref["version"]
    assert (await flow.handle(dict(ref, action="usage")))["state_bytes"] == 0
    assert (await flow.handle(dict(ref,action="archive")))["mode"]=="disabled"
    assert not (await flow.call(dict(ref,action="export")))[0]
    assert (await flow.call(dict(ref,action="configure",mode="always")))[0]
    assert not calls
    assert tool_policy.mode(await tool_policy.settings(flow.db,"first"),ref["tool_id"],"general")=="always"


@pytest.mark.asyncio
async def test_management_exchange(server,monkeypatch):
    flow,ref = await linked(server,monkeypatch,"instant")
    async def approve(*args,**kwargs):
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    out = []
    flow.turn["artifact_output"]=SimpleNamespace(add=lambda *args: out.append(args) or True)
    assert (await flow.call(dict(ref,action="export")))[0] and out[0][2]=="base64"
    root=skill_import.inbox(flow.db,"first")/"other"
    root.mkdir()
    (root/"SKILL.md").write_text("---\nname: hello\ndescription: Hello\n---\nOther skill")
    args={"action":"import","name":"other"}
    ok,reply=await flow.call(args)
    assert ok and not json.loads(reply)["executed"],reply
    assert not (await flow.call(args))[0]
    assert not (await flow.call(dict(args,name="../other")))[0]


@pytest.mark.asyncio
async def test_service_cannot_manage_key(server,monkeypatch):
    flow,ref=await linked(server,monkeypatch,"service")
    ok,raw=await flow.call(dict(ref,action="history"))
    assert ok and json.loads(raw)["current"]==ref["version"]
    assert all(set(entry)=={"version","reason","changed_at"} for entry in json.loads(raw)["items"])
    for action in ("configure","optimize","export","import","archive","usage","restore"):
        assert not (await flow.call(dict(ref,action=action)))[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant"])
async def test_bounded_inference(server,monkeypatch,channel):
    from app import instant,tool_capabilities
    from app.sheets_mcp_client import SheetsMcpError
    flow=await context(server,channel)
    gateway=flow.gateway
    gateway.cancel_signals["turn_demo"]=flow.signal
    seen=[]
    async def allow(*args,**kwargs):
        return True
    async def auxiliary(gateway,turn,text,**kwargs):
        assert "sdk_signal" in turn
        seen.append(text)
        return "ok"
    monkeypatch.setattr(gateway.approvals,"request",allow)
    monkeypatch.setattr(instant,"auxiliary",auxiliary)
    op="gateway.ai.infer"
    try:
        bound=tool_capabilities.GeneralOperations(gateway,flow.turn,[op])
        for _ in range(5):
            assert await bound(op,{"text":"a"*4097})=={"text":"ok"}
        with pytest.raises(SheetsMcpError):
            await bound(op,{"text":"again"})
        async with flow.db.tx():
            await flow.db.run("UPDATE runner_channels SET connected=0")
        assert await tool_capabilities.GeneralOperations(gateway,flow.turn,[op])(op,{"text":"again"})=={"text":"ok"}
        assert len(seen)==6
    finally:
        gateway.cancel_signals.pop("turn_demo",None)


@pytest.mark.asyncio
async def test_restore_after_approval(server,monkeypatch):
    from app import tool_history,skill_files
    flow,ref=await linked(server,monkeypatch)
    async def approve(turn, signal, request, **kwargs):
        assert json.loads(request["details"])["affected_channels"]==["general","instant"]
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    await flow.handle({"action":"search"})
    changed=await flow.handle(dict(ref,action="repair",source=ARGS["source"]+"\n# correction",
                                   tests=ARGS["tests"]))
    assert changed["version"]!=ref["version"]
    ok,reply=await flow.call(dict(ref,action="restore",version=changed["version"],target_version=ref["version"]))
    assert ok,reply
    saved=await skill_files.load(flow.db,"first")
    assert tool_history.target("first",saved,ref["tool_id"]).version==ref["version"]


@pytest.mark.asyncio
async def test_service_sdk_discovery_matches_policy(server):
    flow=await context(server,"service")
    sdk=(await flow.handle({"action":"requests"}))["sdk"]
    assert "gateway.ai.infer" in sdk and "gateway.card" not in sdk and "gateway.file.read" not in sdk


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant"])
async def test_linked_source_and_pending_export(server, monkeypatch, channel):
    from app import artifacts, chat_uploads, tool_development
    flow, ref = await linked(server, monkeypatch, channel)
    flow.turn["artifact_output"] = artifacts.ArtifactOutput()
    request = dict(ref, action="source")
    ok, raw = await flow.call(request)
    assert ok, raw
    result = json.loads(raw)
    assert result["source"] == ARGS["source"] and not result["executed"]
    assert result["next_offset"] is None and result["path"] in result["paths"]
    ok, raw = await flow.call(dict(request, arguments={"path": "scripts.json"}))
    assert ok and list(json.loads(json.loads(raw)["source"])) == [ARGS["name"]]
    for bad in ({"path":"../other.py"}, {"path":"SKILL.md"}, {"offset":True}, {"offset":-1}, {"extra":True}):
        assert not (await flow.call(dict(request, arguments=bad)))[0]
    assert not (await flow.call(dict(request,version="stale")))[0]
    assert not flow.turn["artifact_output"].files
    assert "action=source" in tool_development.guidance([tool_development.SPEC])
    assert (await flow.call(dict(ref, action="export")))[0]
    files = await chat_uploads.read(flow.db, flow.turn, {}, "list")
    entry, = files["files"]
    assert entry["pending"] and entry["name"].endswith(".zip")
    args = {"ref":entry["ref"]}
    archive = await chat_uploads.read(flow.db, flow.turn, args)
    member = next(f["index"] for f in archive["entries"] if f["name"].endswith(".py"))
    assert (await chat_uploads.read(flow.db, flow.turn, dict(args, member=member)))["text"] == ARGS["source"]
    await flow.handle(dict(ref,action="archive"))
    assert (await flow.call(request))[0]
    assert not (await flow.call(dict(ref,action="run",arguments={"n":2})))[0]
    assert not (await flow.call(dict(ref,action="export")))[0]


def test_source_pages_exclude_other_tools_in_package():
    from app import tool_management, tool_history
    from app.sheets_mcp_client import SheetsMcpError
    entry = {"path": "scripts/main.py", "includes": ["scripts/helper.py"]}
    files = {"scripts/main.py":"x"*12000+"끝", "scripts/helper.py":"helper",
             "scripts/private.py":"unrelated", "scripts.json":"unrelated"}
    item = tool_history.Script("id", {}, "main", entry, files, {"main":entry, "private":{}})
    page = tool_management.source_page(item, {})
    assert page["next_offset"] == 12000 and "scripts/private.py" not in page["paths"]
    assert tool_management.source_page(item, {"arguments":{"offset":12000}})["source"] == "끝"
    assert tool_management.source_page(item, {"arguments":{"path":"scripts/helper.py"}})["source"] == "helper"
    manifest = tool_management.source_page(item, {"arguments":{"path":"scripts.json"}})
    assert json.loads(manifest["source"]) == {"main":entry}
    with pytest.raises(SheetsMcpError):
        tool_management.source_page(item, {"arguments":{"path":"scripts/private.py"}})


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_session_source_and_promotion(server,monkeypatch,channel):
    import asyncio
    from app import tool_development as dev, skill_files, tool_history
    flow=await context(server,channel)
    db=flow.db
    checks=[]
    async def verify(runtime,owner,item):
        checks.append(item.version)
    approvals=[]
    async def approve(turn,signal,request,scope):
        approvals.append(json.loads(request["details"]))
        return len(approvals)>1
    monkeypatch.setattr(tool_testing,"verify",verify)
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    await flow.handle({"action":"search"})
    original=await flow.handle(ARGS|{"scope":"session"})
    ref={k:original[k] for k in ("tool_id","version")}
    sid=flow.turn["session_id"]
    await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
    await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('next',?,'running',1,'request2')",(sid,))
    fresh=dev.Development(server.gateway,flow.turn|{"turn_id":"next"},asyncio.Event())
    async def call(action,ok=True,**kw):
        success,raw=await fresh.call(dict(ref,action=action,**kw))
        assert success==ok,raw
        return json.loads(raw)
    assert not (await fresh.handle({"action":"proposals"}))["proposals"]
    found=next(t for t in (await fresh.handle({"action":"search"}))["tools"] if t["tool_id"]==ref["tool_id"])
    assert found["scope"]=="session" and "promote" in found["actions"]
    page=await call("source")
    assert page["source"]==ARGS["source"] and page["scope"]=="session" and not page["executed"]
    manifest=json.loads((await call("source",arguments={"path":"scripts.json"}))["source"])
    assert manifest[ARGS["name"]]["tests"]==ARGS["tests"]
    await call("source",False,arguments={"path":"../other.py"})
    for action in ("promote","source"):
        assert (await call(action,False,version="old"))["error"]=="tool_version_changed"
    assert (await call("promote",False,source="changed"))["error"]=="invalid_candidate"
    assert not approvals
    if channel=="service":
        assert (await call("promote",False))["status"]=="rejected"
        assert (await call("source"))["source"]==ARGS["source"]
    result=await call("promote")
    assert result["status"]=="installed" and result["scope"]=="library" and result["promoted"]
    assert result["verified"] and not result["executed"] and not result["vault_review_required"]
    assert checks==[ref["version"]]*2
    assert result["linked_channels"]==(["service:rid"] if channel=="service" else ["general","instant"])
    assert all(result[k]==v for k,v in ref.items())
    assert not await db.one("SELECT 1 FROM session_tools") and not await db.one("SELECT 1 FROM temporary_scripts")
    saved=tool_history.target("first",await skill_files.load(db,"first"),ref["tool_id"])
    assert saved.version==ref["version"] and saved.files[saved.entry["path"]]==ARGS["source"]
    if channel=="service":
        assert len(approvals)==2 and approvals[-1]["source"]==ARGS["source"]
        assert json.loads((await db.one("SELECT skill_ids FROM managed_service_profiles WHERE registration_id='rid'"))["skill_ids"])==[saved.skill["id"]]
        assert (await call("source"))["scope"]=="library"
    else:
        assert not approvals and (await call("source"))["source"]==ARGS["source"]
        for ch in ("general","instant"):
            cfg=await tool_policy.settings(db,"first")
            assert ch in tool_policy.rule(cfg,saved.tool_id)["links"] and tool_policy.mode(cfg,saved.tool_id,ch)=="on_demand"
    if channel=="service":
        assert (await call("promote",False))["error"]=="session_tool_not_found"
    else:
        replay=await call("promote")
        assert replay["already_saved"] and replay["proposal_id"]==result["proposal_id"]
        assert checks==[ref["version"]]*2
    receipts=(await fresh.handle({"action":"proposals"}))["proposals"]
    assert sum(r["status"]=="installed" for r in receipts)==1 and receipts[0]["id"]==result["proposal_id"]
    assert not await db.one("SELECT 1 FROM tool_jobs")


@pytest.mark.asyncio
async def test_session_promotion_isolation_and_failure(server,monkeypatch):
    from app import tool_development as dev,skill_files
    from app.store import encoded
    from app.sheets_mcp_client import SheetsMcpError
    from test_gateway import session
    flow=await context(server,"general")
    db=flow.db
    item=dev.make("first",ARGS)
    ref={"tool_id":item.tool_id,"version":item.version}
    other=(await session(server)).split("/")[-1]
    await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",(other,"general",item.name,encoded(item.skill)))
    async def denied():
        for action in ("source","promote"):
            ok,raw=await flow.call(dict(ref,action=action))
            assert not ok and ARGS["source"] not in raw
    await denied()
    await db.run("UPDATE sessions SET owner_id='second' WHERE session_id=?",(other,))
    await denied()
    await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",(flow.turn["session_id"],"general",item.name,encoded(item.skill)))
    for disabled in (item.tool_id,"gateway.tool_develop"):
        await db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',1,?)",(encoded({disabled:{"general":"disabled"}}),))
        if disabled=="gateway.tool_develop":
            await denied()
        else:
            assert (await flow.call(dict(ref,action="source")))[0]
            assert not (await flow.call(dict(ref,action="promote")))[0]
    await db.run("DELETE FROM tool_rules")
    await flow.handle({"action":"search"})
    async def fail(*args):
        raise SheetsMcpError("tool_test_failed")
    async def change(*args):
        await db.run("UPDATE session_tools SET skill=? WHERE session_id=?",
                     (encoded(dict(item.skill,content="changed")),flow.turn["session_id"]))
    async def verify(*args):
        pass
    async def abort(*args):
        raise SheetsMcpError("tool_binding_changed")
    for check,expected in [(fail,"tool_test_failed"),(change,"tool_binding_changed"),(verify,"tool_binding_changed")]:
        monkeypatch.setattr(tool_testing,"verify",check)
        if check==verify:
            monkeypatch.setattr(dev,"publish",abort)
        ok,raw=await flow.call(dict(ref,action="promote"))
        assert not ok and json.loads(raw)["error"]==expected,raw
        assert (await flow.call(dict(ref,action="source")))[0]
        assert not (await skill_files.load(db,"first"))["revision"]
    async with db.tx():
        await skill_files.save(db,"first",1,[dev.make("first",ARGS).skill])
    await flow.handle({"action":"search"})
    async def duplicate(*args,**kwargs):
        return "rename:add_two"
    monkeypatch.setattr(flow.gateway.approvals,"request",duplicate)
    assert json.loads((await flow.call(dict(ref,action="promote")))[1])["error"]=="duplicate_skill_tool"
    assert (await flow.call(dict(ref,action="source")))[0]


@pytest.mark.asyncio
async def test_session_promotion_preserves_vault_with_review(server,monkeypatch):
    # This test deliberately leaves the renewal unanswered.
    monkeypatch.setattr("app.approvals.APPROVAL_TIMEOUT", .15)
    from app import vault
    from test_vault import candidate,modify
    flow=await context(server,"instant")
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    refs=[]
    for name in ("first_device","second_device"):
        handle=await flow.handle(dict(candidate(),action="build",scope="session",name=name))
        ref={k:handle[k] for k in ("tool_id","version")}
        refs.append(ref)
        await modify(flow.db,"first","bind",**ref,target="fixture",scope="chat",mode="auto",
                     label=name,values={"username":"test","password":"fake"})
    ok,raw=await flow.call(dict(refs[0],action="promote"))
    assert ok and json.loads(raw)["vault_review_required"] and "fake" not in raw
    data=await vault.catalog(flow.db,"first")
    assert {link["tool_id"]:link["review"] for link in data["links"]}=={refs[0]["tool_id"]:True,refs[1]["tool_id"]:False}
    assert [t["id"] for t in data["tools"] if "session" in t]==[refs[1]["tool_id"]]


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_promote_under_distinct_library_name(server,monkeypatch,channel):
    from app import tool_development as dev,skill_files,tool_history
    flow=await context(server,channel)
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    item=await flow.handle(ARGS|{"scope":"session"})
    old=dev.make("first",dict(ARGS,source=ARGS["source"]+"\n# older")).skill
    async with flow.db.tx():
        await skill_files.save(flow.db,"first",1,[old])
    await flow.handle({"action":"search"})
    req=dict(action="promote",tool_id=item["tool_id"],version=item["version"])
    choices=iter(("replace","deny","rename:another_name"))
    service=[]
    async def approve(turn,signal,request,scope):
        if "collision" in request:
            assert not request["collision"]["replace"] and request["single_use"]
            return next(choices)
        service.append(request)
        assert "another_name" in request["title"]
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",approve)
    for _ in range(2):
        assert not (await flow.call(req))[0]
        assert (await skill_files.load(flow.db,"first"))["skills"]==[old]
        assert await flow.db.one("SELECT 1 FROM session_tools")
    ok,raw=await flow.call(req)
    assert ok and json.loads(raw)["library_name"]=="another_name",raw
    catalog=await skill_files.load(flow.db,"first")
    assert len(catalog["skills"])==2 and catalog["skills"][0]==old
    saved=tool_history.target("first",catalog,item["tool_id"])
    assert saved.version==item["version"] and saved.skill["name"]=="another_name"
    assert (await flow.handle({"action":"proposals"}))["proposals"][0]["name"]=="another_name"
    assert len(service)==int(channel=="service")
    assert not await flow.db.one("SELECT 1 FROM session_tools")
