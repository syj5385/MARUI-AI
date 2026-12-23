import asyncio

import pytest

from app import approvals, service, task_progress
from test_execution_approval import decide, wait_card
from test_gateway import KEY, OTHER, server, session, wait_status
from test_tool_development import context


def test_interactive_limits_and_guidance():
    assert service.TURN_TIMEOUT == 900
    assert approvals.EXTENSION_SECONDS == 600
    assert approvals.APPROVAL_TIMEOUT == 300
    assert "10 minutes" in task_progress.SPEC["description"]
    assert "15 minutes" in task_progress.GUIDANCE


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant", "service"])
async def test_extend_only_live_step_multiple_times(server, monkeypatch, channel):
    flow = await context(server, channel)
    prompts = flow.gateway.approvals
    monkeypatch.setattr(approvals, "EXTENSION_SECONDS", .18)
    async with prompts.execution_time(flow.turn, .08, flow.signal):
        first = await wait_card(flow)
        assert first["scope"] == "time_extension" and first["single_use"]
        assert prompts.service_deadline("turn_demo", 0) == float("inf")
        assert (await decide(server, flow, first, "extend_time", OTHER)).status_code == 404
        for verb in ("tool_auto", "allow", "allow_turn", "allow_service"):
            assert not (await decide(server, flow, first, verb)).is_success
        blocked = asyncio.create_task(prompts.checkpoint(flow.turn))
        await asyncio.sleep(.05)
        assert not blocked.done()
        assert (await decide(server, flow, first, "extend_time")).is_success
        await asyncio.wait_for(blocked, 1)
        assert 0 < flow.turn["repair_deadline"] - asyncio.get_running_loop().time() <= .18
        assert (await decide(server, flow, first, "extend_time")).status_code == 409
        other = await wait_card(flow)
        assert first["id"] != other["id"]
        assert (await decide(server, flow, other, "extend_time")).is_success
        await prompts.checkpoint(flow.turn)
    assert not prompts.pending and not prompts.budgets
    assert not prompts.modes and not prompts.allowed_turns


@pytest.mark.asyncio
@pytest.mark.parametrize("verb", ["deny", "expire", "cancel"])
async def test_stop_extension_without_grants(server, monkeypatch, verb):
    flow = await context(server, "general")
    prompts = flow.gateway.approvals
    monkeypatch.setattr(approvals, "APPROVAL_TIMEOUT", .12)
    with pytest.raises(TimeoutError):
        async with prompts.execution_time(flow.turn, .05, flow.signal):
            card = await wait_card(flow)
            if verb == "deny":
                assert (await decide(server, flow, card, verb)).is_success
            if verb == "cancel":
                flow.signal.set()
            await asyncio.sleep(.5)
    assert not prompts.pending and not prompts.budgets
    assert (await decide(server, flow, card, "extend_time")).status_code == 409


@pytest.mark.asyncio
async def test_pause_for_tool_then_ask_for_time(server):
    flow = await context(server, "instant")
    prompts = flow.gateway.approvals
    async with prompts.execution_time(flow.turn, .15, flow.signal):
        task = asyncio.create_task(prompts.request(flow.turn, flow.signal, {"title":"install"}, scope="general_other"))
        card = await wait_card(flow)
        await asyncio.sleep(.25)
        assert len(prompts.pending) == 1 and card["scope"] == "general_other"
        assert (await decide(server, flow, card, "extend_time")).status_code == 409
        assert (await decide(server, flow, card, "allow")).is_success
        assert await task
        extension = await wait_card(flow)
        assert (await decide(server, flow, extension, "extend_time")).is_success
        await prompts.checkpoint(flow.turn)
        assert 599 < flow.turn["repair_deadline"] - asyncio.get_running_loop().time() <= 600


@pytest.mark.asyncio
async def test_gateway_reconnect_extend_then_stop_same_turn(server, monkeypatch):
    monkeypatch.setattr(service, "TURN_TIMEOUT", .55)
    monkeypatch.setattr(approvals, "EXTENSION_SECONDS", .25)
    path = await session(server)
    result = await server.post(path + "/chat", headers=KEY, json={"message":"capacity","async":True})
    path += "/turns/" + result.json()["turn_id"]
    ids = set()
    for verb in ("extend_time", "deny"):
        async with asyncio.timeout(6):
            while True:
                row = (await server.get(path, headers=KEY)).json()
                if row.get("approvals") and row["approvals"][0]["id"] not in ids:
                    break
                await asyncio.sleep(.02)
        aid = row["approvals"][0]["id"]
        ids.add(aid)
        assert row["approval_sequence"] > 0
        assert (await server.post(path+"/approvals/"+aid,headers=KEY,json={"decision":verb})).is_success
    await wait_status(server, path, "cancelled")
    assert not server.gateway.approvals.pending


@pytest.mark.asyncio
async def test_provider_result_waits_for_owner_without_a_second_call(server, monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(service, "TURN_TIMEOUT", .35)
    mock = AsyncMock()
    mock.status.return_value = {"ready": True}
    release = asyncio.Event()
    returned = asyncio.Event()
    calls = []

    async def provider(**kw):
        if kw.get("auxiliary"):
            return {"text": '{"action":"none"}'}
        calls.append(kw["session"])
        await release.wait()
        await kw["on_delta"]("완료")
        returned.set()
        return {"text": "완료"}

    mock.prompt.side_effect = provider
    server.gateway.backends.register("claude", "default", mock)
    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id='first'")
    path = await session(server, backend="claude", model="opus")
    result = await server.post(path + "/chat", headers=KEY, json={"message":"계속", "async":True})
    tid = result.json()["turn_id"]
    path += "/turns/" + tid
    async with asyncio.timeout(5):
        while not (row := (await server.get(path, headers=KEY)).json()).get("approvals"):
            await asyncio.sleep(.02)
    card, = row["approvals"]
    release.set()
    await asyncio.wait_for(returned.wait(), 1)
    assert (await server.get(path, headers=KEY)).json()["status"] == "running"
    async with server.gateway.db.lock:
        assert not await server.gateway.db.one("SELECT 1 FROM events WHERE turn_id=? AND event_type='message.delta'", (tid,))
    assert (await server.post(path+"/approvals/"+card["id"], headers=KEY, json={"decision":"extend_time"})).is_success
    assert (await wait_status(server, path, "completed"))["message"]["content"] == "완료"
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_unattended_task_never_requests_or_grants_time(server):
    flow = await context(server, "instant")
    flow.turn["automation_kind"] = "ai"
    with pytest.raises(TimeoutError):
        async with flow.gateway.approvals.execution_time(flow.turn, .04, flow.signal):
            await asyncio.sleep(.15)
    assert not flow.gateway.approvals.pending
    assert not await flow.db.one("SELECT 1 FROM events WHERE event_type='approval.requested'")
