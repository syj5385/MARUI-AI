"""End-to-end SSE with a local test store. No runner or user documents required."""
import asyncio
import json
import time

import pytest

from app import task_progress
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY, OTHER, server, session


@pytest.mark.asyncio
async def test_live_jobs_are_ephemeral_scoped_and_do_not_move_cursor(server, monkeypatch):
    path = await session(server, model="test")
    sid = path.split("/")[-1]
    db = server.gateway.db
    runtime = db.tool_runtime
    tid = "turn_" + "a" * 32
    turn = dict(session_id=sid, turn_id=tid)
    url = path + "/turns/" + tid + "/events"
    checked = asyncio.Event()

    async def check(job, *, for_result):
        assert for_result
        if job["job_id"] == "hidden":
            raise SheetsMcpError("tool_not_allowed")
        checked.set()

    monkeypatch.setattr(runtime, "check", check)
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id, session_id, request_id, status, created_at) VALUES(?,?,?,'running',?)",
                     (tid, sid, "fixture", time.time()))
        await db.event(turn, "turn.started")
        for jid in ("one", "two", "hidden"):
            await db.run("""INSERT INTO tool_jobs(job_id,owner_id,session_id,turn_id,request_id,tool_id,version,
                name,channel,backend,priority,created,expires,timeout,status,approval,payload,background,bridge)
                VALUES(?,'first',?,?,?,'t','v',?,'general','codex',0,0,0,1,'running','not-public','private-input',0,0)""",
                (jid, sid, tid, jid, jid))
            job = await db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
            await task_progress.job_stage(db, job, "tool")
    assert (await server.get(url+"?work=true", headers=OTHER)).status_code == 404
    runtime.progress["one"] = dict(current="확인 중", completed=1, total=3, next="검산")
    runtime.progress["hidden"] = dict(current="excluded")
    pending = asyncio.create_task(server.get(url+"?work=true", headers={**KEY, "Last-Event-ID":"1"}))
    try:
        await asyncio.wait_for(checked.wait(), 4)
        runtime.progress["one"] = dict(current="검산 중", completed=2, total=3)
        await asyncio.sleep(.65)
        async with db.tx():
            for jid in ("one", "two", "hidden"):
                await db.run("UPDATE tool_jobs SET finished=?,status='completed' WHERE job_id=?", (time.time(),jid))
                job = await db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
                await task_progress.job_stage(db, job, "tool_returned")
        await asyncio.sleep(.65)
        async with db.tx():
            await db.run("UPDATE turns SET status='completed',completed_at=? WHERE turn_id=?", (time.time(),tid))
            await db.event(turn,"turn.completed")
        result = await asyncio.wait_for(pending, 4)
    finally:
        pending.cancel()
    assert result.status_code == 200
    assert all(k not in result.text for k in ("hidden","excluded","private-input","not-public","turn.started"))
    snapshots = [json.loads(frame.split("data: ")[1])["jobs"] for frame in result.text.split("\n\n")
                 if frame.startswith("event: work.jobs")]
    assert [j["job_id"] for j in snapshots[0]] == ["one", "two"]
    assert snapshots[0][0]["progress"]["completed"] == 1
    assert snapshots[1][0]["progress"]["completed"] == 2
    assert snapshots[-1] == []
    replay = (await server.get(url,headers=KEY)).text
    assert "work.jobs" not in replay and "검산" not in replay
    assert replay.count("event: turn.progress") == 2
    assert '"stage":"tool_returned"' in replay and "id: 4\nevent: turn.completed" in replay


@pytest.mark.asyncio
async def test_tool_history_is_scoped_and_ordered_without_arguments_or_results(server):
    from app import work_history, tool_policy, calendar_contract
    path = await session(server, model="test")
    db = server.gateway.db
    tid = "turn_" + "b" * 32
    turn = dict(session_id=path.split("/")[-1], turn_id=tid, owner_id="first")
    url = path + "/turns/" + tid
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,request_id,status,created_at) VALUES(?,?,?,'running',?)",
                     (tid, turn["session_id"], "history", time.time()))
        await db.event(turn, "turn.started")
    assert (await server.get(url, headers=OTHER)).status_code == 404
    dispatch = tool_policy.Dispatch(db, "first", "general", await tool_policy.settings(db, "first"),
                                    calendar_contract.SPECS)
    started, finish = asyncio.Event(), asyncio.Event()

    async def invoke(name, args):
        started.set()
        await finish.wait()
        return True, '{"private":"secret-output"}'

    call = asyncio.create_task(dispatch.chat_call(turn, "calendar_list", {"month": "private-input"}, invoke))
    await asyncio.wait_for(started.wait(), 3)
    try:
        stream = asyncio.create_task(server.get(url + "/events?work=true", headers=KEY))
        await asyncio.sleep(.4)
        data = (await server.get(url, headers=KEY)).json()["work_history"]
        assert data["items"] == [{"label":"일정 조회 · calendar_list","status":"진행 중"}]
        assert not work_history.describe("fake-secret", {}, dispatch)
        assert work_history.describe("tool_call", {"tool_id": "gateway.calendar_list", "arguments":{}},
                                     dispatch) == ("일정 조회", "calendar_list")
        desc = work_history.describe("ubuntu_runner_shell", {"script":"rm private-command"})
        await work_history.track(db, turn, desc, lambda: asyncio.sleep(0, result=(False, "secret-error")))
    finally:
        finish.set()
        await call
    async with db.tx():
        await db.run("UPDATE turns SET status='cancelled',completed_at=? WHERE turn_id=?", (time.time(),tid))
        await db.event(turn, "turn.cancelled")
    frames = (await asyncio.wait_for(stream, 4)).text
    assert "event: work.history" in frames and "id: 2\nevent: turn.cancelled" in frames
    data = (await server.get(url, headers=KEY)).json()["work_history"]
    assert [row["status"] for row in data["items"]] == ["호출 완료", "실패"]
    assert "ubuntu_runner_shell" in data["items"][1]["label"]
    assert all(s not in str(data)+frames for s in ("private", "secret", "rm "))
    async with db.tx():
        await db.run("DELETE FROM turns WHERE turn_id=?", (tid,))
        assert await work_history.snapshot(db, tid) is None
