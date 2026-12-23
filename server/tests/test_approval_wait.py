import asyncio

import pytest

from app import approvals, execution_approval, secure_actions, tool_development
from test_execution_approval import decide, wait_card
from test_gateway import server
from test_tool_development import context


def test_approval_limits_and_current_thread_instructions():
    assert approvals.APPROVAL_TIMEOUT == execution_approval.CONSENT_SECONDS == 300
    assert "5-minute expiry" in secure_actions.SPEC["description"]
    assert "5 minutes" in tool_development.guidance([{"name": "tool_develop"}])


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant", "service"])
async def test_dialog_wait_excluded_from_running_turn(server, channel):
    flow = await context(server, channel)
    prompts = flow.gateway.approvals
    turn = flow.turn
    tid = turn["turn_id"]
    async with prompts.execution_time(turn, .22):
        before = turn["repair_deadline"]
        async def request():
            return await prompts.request(turn, flow.signal, {"title": "패키지", "packages": True,
                                         "single_use": True}, scope="general_other")

        first = asyncio.create_task(request())
        card = await wait_card(flow)
        second = asyncio.create_task(request())
        await asyncio.sleep(.28)
        assert prompts.service_deadline(tid, 0) == float("inf")
        assert (await decide(server, flow, card, "allow")).is_success
        assert await first
        assert prompts.service_deadline(tid, 0) == float("inf")
        other = await wait_card(flow)
        assert other["id"] != card["id"]
        assert (await decide(server, flow, other, "deny")).is_success
        assert not await second
        assert turn["repair_deadline"] - before >= .25
        assert 0 < turn["repair_deadline"] - asyncio.get_running_loop().time() <= .22
        assert prompts.service_deadline(tid, 0) == turn["repair_deadline"] + 15
    assert not prompts.budgets and not prompts.pending


@pytest.mark.asyncio
async def test_expiry_does_not_grant_or_reset_execution_time(server, monkeypatch):
    flow = await context(server, "general")
    prompts = flow.gateway.approvals
    monkeypatch.setattr(approvals, "APPROVAL_TIMEOUT", .1)
    async with prompts.execution_time(flow.turn, .5):
        await asyncio.sleep(.1)
        assert not await prompts.request(flow.turn, flow.signal, {"title": "install"}, scope="general_other")
        assert 0 < flow.turn["repair_deadline"] - asyncio.get_running_loop().time() < .44
    assert not prompts.pending
    assert await flow.db.one("SELECT 1 FROM turn_notices WHERE code='approval_timed_out'")


@pytest.mark.asyncio
async def test_cancel_cannot_grant_or_pause_next_turn(server):
    flow = await context(server, "general")
    prompts = flow.gateway.approvals
    async with prompts.execution_time(flow.turn, 2):
        task = asyncio.create_task(prompts.request(flow.turn, flow.signal,
                                  {"title": "install", "packages": True}, scope="general_other"))
        card = await wait_card(flow)
        flow.signal.set()
        assert not await task
        assert (await decide(server, flow, card, "allow")).status_code == 409
    assert not prompts.pending and not prompts.budgets
    with pytest.raises(TimeoutError):
        async with prompts.execution_time(flow.turn, .05):
            await asyncio.sleep(.2)
    assert not prompts.budgets
