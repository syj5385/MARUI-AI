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
    assert not (await flow.call(dict(ref,action="archive")))[0]
    assert (await flow.handle(dict(ref,action="archive")))["mode"]=="disabled"
    assert not (await flow.call(dict(ref,action="export")))[0]
    assert (await flow.call(dict(ref,action="configure",mode="always")))[0]
    assert all(c["single_use"] for c in calls)
    async def changed(*args,**kwargs):
        async with flow.db.tx():
            await flow.db.run("UPDATE tool_rules SET revision=revision+1")
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",changed)
    ok,reply = await flow.call(dict(ref,action="archive"))
    assert not ok and "tool_binding_changed" in reply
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
    for action in ("history","configure","optimize","export","import"):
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
        assert turn["bounded_inference"]
        seen.append(text)
        return "ok"
    monkeypatch.setattr(gateway.approvals,"request",allow)
    monkeypatch.setattr(instant,"auxiliary",auxiliary)
    op="gateway.ai.infer"
    try:
        bound=tool_capabilities.GeneralOperations(gateway,flow.turn,[op])
        with pytest.raises(SheetsMcpError):
            await bound(op,{"text":"a"*4097})
        assert await bound(op,{"text":"sample"})=={"text":"ok"}
        with pytest.raises(SheetsMcpError):
            await bound(op,{"text":"again"})
        async def revoke(*args,**kwargs):
            async with flow.db.tx():
                await flow.db.run("UPDATE runner_channels SET connected=0")
            return True
        monkeypatch.setattr(gateway.approvals,"request",revoke)
        with pytest.raises(SheetsMcpError):
            await tool_capabilities.GeneralOperations(gateway,flow.turn,[op])(op,{"text":"no"})
        assert seen==["sample"]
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
