"""Exercise the real conversation scheduler with synthetic interactive decisions."""
import asyncio

import pytest

from app import task_progress
from app.approval_slots import ApprovalSlots
from test_gateway import KEY, OTHER, server, session, wait_status


async def until(check):
    async with asyncio.timeout(5):
        while not check():
            await asyncio.sleep(0.01)


async def post(server, path, text, headers=KEY):
    r = await server.post(path + "/chat", headers=headers, json={"message": text, "async": True})
    assert r.is_success, r.text
    return path + "/turns/" + r.json()["turn_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", ["allow", "deny", "expire", "cancel", "revoked", "cancel_ready"])
async def test_lend_and_reacquire(server, monkeypatch, decision):
    monkeypatch.setattr("app.service.MAX_TURNS", 1)
    gw = server.gateway
    slots = gw.approvals.slots
    results = []
    publish = task_progress.publish

    async def prompt(db, turn, signal, args):
        granted = await gw.approvals.request(turn, signal, {"title": "test"}, scope="general_other")
        results.append(granted)
        return await publish(db, turn, signal, args)

    monkeypatch.setattr(task_progress, "publish", prompt)
    if decision == "expire":
        monkeypatch.setattr("app.approvals.APPROVAL_TIMEOUT", .8)
    a = await session(server)
    b = "/v1/sessions/" + (await server.post("/v1/sessions", headers=OTHER, json={})).json()["session_id"]
    first = await post(server, a, "write a short greeting")
    tid = first.split("/")[-1]
    await until(lambda: tid in slots.parked)
    later = await post(server, a, "later")
    hold = await post(server, b, "hold", OTHER)

    async def running():
        async with asyncio.timeout(3):
            while (await server.get(hold, headers=OTHER)).json()["status"] != "running":
                await asyncio.sleep(0.02)

    await running()
    assert (await server.get(later, headers=KEY)).json()["status"] == "queued"
    card, = gw.approvals.pending_for(tid, scopes=("general_other",))
    if decision == "cancel":
        await server.post(first + "/cancel", headers=KEY)
        await wait_status(server, first, "cancelled")
        await until(lambda: tid not in slots.parked)
    else:
        if decision != "expire":
            choice = "deny" if decision == "deny" else "allow"

            def decide():
                return gw.approvals.decide(tid, card["id"], choice, operator=True, general_tools=True)

            assert decide() and not decide()
        await until(lambda: tid in slots.ready)
        if decision == "cancel_ready":
            await server.post(first + "/cancel", headers=KEY)
            await wait_status(server, first, "cancelled")
            await until(lambda: tid not in slots.parked)
        if decision == "revoked":
            async with gw.db.tx():
                await gw.db.run("UPDATE clients SET enabled=0 WHERE owner_id='first'")
        if decision != "cancel_ready":
            assert not results
    await server.post(hold + "/cancel", headers=OTHER)
    if decision not in ("cancel", "cancel_ready"):
        await until(lambda: results)
        assert results == [decision == "allow"]
        if decision == "revoked":
            async with gw.db.tx():
                await gw.db.run("UPDATE clients SET enabled=1 WHERE owner_id='first'")
        value = await wait_status(server, first, "completed")
        assert value["metrics"]["approval_wait_ms"] > 0
        assert value["metrics"]["approval_resume_ms"] > 0
    await wait_status(server, later, "completed")
    assert not slots.parked and not slots.ready
    assert True not in results or decision == "allow"


@pytest.mark.asyncio
async def test_fifo_and_parallel_handler_guard():
    slots = ApprovalSlots(asyncio.Event())
    stop = asyncio.Event()
    arrived = asyncio.Event()

    async def sibling():
        async with slots.handler("a"):
            arrived.set()
            await stop.wait()

    async with slots.handler("a"):
        other = asyncio.create_task(sibling())
        await arrived.wait()
        assert slots.park("a") is None
        stop.set()
        await other
        a = slots.park("a")
    async with slots.handler("b"):
        b = slots.park("b")
    assert slots.available({"a", "b"}, 2) == 2
    tasks = [asyncio.create_task(slots.resume({"turn_id": tid}, gate, asyncio.Event()))
           for tid, gate in (("b", b), ("a", a))]
    await until(lambda: len(slots.ready) == 2)
    assert slots.available({"a", "b", "c"}, 2) == 0
    assert b.is_set() and not a.is_set()
    assert slots.available({"a", "b"}, 2) == 0
    assert await asyncio.gather(*tasks) == [True, True]


@pytest.mark.asyncio
async def test_two_approval_cards_do_not_block_other_owner(server, monkeypatch):
    monkeypatch.setattr("app.service.MAX_TURNS", 2)
    gw = server.gateway
    slots = gw.approvals.slots
    publish = task_progress.publish
    decisions = []

    async def prompt(db, turn, signal, args):
        allowed = await gw.approvals.request(
            turn, signal, {"title": "test", "single_use": True}, scope="general_other"
        )
        decisions.append(allowed)
        return await publish(db, turn, signal, args)

    monkeypatch.setattr(task_progress, "publish", prompt)
    first = await post(server, await session(server), "write a short greeting")
    second = await post(server, await session(server), "write a short greeting")
    await until(lambda: len(slots.parked) == 2)
    r = await server.post("/v1/sessions", headers=OTHER, json={})
    path = "/v1/sessions/" + r.json()["session_id"]
    async with asyncio.timeout(5):
        result = await server.post(path + "/chat", headers=OTHER, json={"message": "parallel"})
    assert result.json()["status"] == "completed"
    assert len(slots.parked) == 2 and not decisions
    for path in (first, second):
        tid = path.split("/")[-1]
        card, = gw.approvals.pending_for(tid, scopes=("general_other",))
        assert gw.approvals.decide(tid, card["id"], "deny", operator=True, general_tools=True)
    for path in (first, second):
        await wait_status(server, path, "completed")
    assert decisions == [False, False]
    assert not slots.ready and not slots.parked


@pytest.mark.asyncio
async def test_new_tool_cannot_start_while_parked():
    slots = ApprovalSlots(asyncio.Event())
    signal = asyncio.Event()
    started = asyncio.Event()

    async def next_tool():
        async with slots.handler("turn"):
            started.set()

    async with slots.handler("turn"):
        gate = slots.park("turn")
        sibling = asyncio.create_task(next_tool())
        resume = asyncio.create_task(slots.resume({"turn_id": "turn"}, gate, signal))
        await until(lambda: "turn" in slots.ready)
        assert slots.available({"turn", "busy"}, 1) == 0
        assert not started.is_set()
        assert slots.available({"turn"}, 1) == 0
        assert await resume
        await sibling
        assert started.is_set()
