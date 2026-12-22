"""Exercise the actual Gateway/worker stream without invoking a paid model."""
import asyncio
import os
import subprocess
import sys

import pytest
import pytest_asyncio

from app import claude_worker as worker
from app.backend import BackendError
from app.backend_manager import Claude


def test_worker_configuration():
    env = os.environ.copy()
    env.pop("CLAUDE_MAX_CONCURRENT", None)
    cmd = [sys.executable, "-c", "from app.claude_worker import MAX_CONCURRENT, QUEUE_TIMEOUT; "
           "print(MAX_CONCURRENT, QUEUE_TIMEOUT)"]
    assert subprocess.check_output(cmd, env=env).strip() == b"8 60"
    env["CLAUDE_MAX_CONCURRENT"] = "3"
    assert subprocess.check_output(cmd, env=env).strip() == b"3 60"
    env["CLAUDE_MAX_CONCURRENT"] = "0"
    assert subprocess.run(cmd, env=env, capture_output=True).returncode != 0


async def until(condition):
    async with asyncio.timeout(3):
        while not condition():
            await asyncio.sleep(.002)


@pytest_asyncio.fixture
async def queue(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(worker, "ACCOUNTS", tmp_path / "accounts")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(worker, "MAX_CONCURRENT", 8)
    started, gates, tasks = [], {}, []

    async def run(req, sid, reader, writer, env):
        name = req["text"]
        started.append(name)
        await gates[name].wait()
        if name == "failure":
            raise OSError
        return {"text": name}

    monkeypatch.setattr(worker, "run", run)
    client = Claude("rpc")

    def submit(name, session=None, auxiliary=False):
        gates[name] = asyncio.Event()
        task = asyncio.create_task(client.prompt(owner="test", kind="general",
            session=session or name, instructions="", text=name, auxiliary=auxiliary))
        tasks.append(task)
        return task

    async with await asyncio.start_unix_server(worker.handle, "rpc"):
        try:
            yield submit, started, gates
        finally:
            for gate in gates.values():
                gate.set()
            await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 3)
            await until(lambda: not worker.ACTIVE and not worker.WAITING)


@pytest.mark.asyncio
async def test_capacity_shared_with_auxiliary_and_fifo(queue, capsys):
    submit, started, gates = queue
    for i in range(7):
        submit(str(i))
    submit("aux", "0", auxiliary=True)
    await until(lambda: len(started) == 8)
    for count, name in enumerate(("ninth", "tenth"), 1):
        submit(name)
        await until(lambda: len(worker.WAITING) == count)
    assert len(started) == 8
    assert (await Claude("rpc").status("test"))["ready"]
    gates["aux"].set()
    await until(lambda: len(started) == 9)
    assert started[-1] == "ninth" and len(worker.ACTIVE) == 8
    gates["0"].set()
    await until(lambda: len(started) == 10)
    assert started[-1] == "tenth"
    log = capsys.readouterr().err
    assert "event=admitted reason=capacity" in log and "ninth" not in log


@pytest.mark.asyncio
async def test_session_fifo_without_blocking_unrelated_work(queue, capsys):
    submit, started, gates = queue
    submit("first", "same")
    await until(lambda: started == ["first"])
    for count, name in enumerate(("second", "third"), 1):
        submit(name, "same")
        await until(lambda: len(worker.WAITING) == count)
    submit("other")
    await until(lambda: started == ["first", "other"])
    gates["first"].set()
    await until(lambda: started[-1] == "second")
    assert len(worker.WAITING) == 1
    gates["second"].set()
    await until(lambda: started[-1] == "third")
    assert "event=admitted reason=session" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_disconnect_removes_waiter(queue, capsys):
    submit, started, gates = queue
    submit("first", "same")
    await until(lambda: started)
    cancelled = submit("cancelled", "same")
    await until(lambda: len(worker.WAITING) == 1)
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    await until(lambda: not worker.WAITING)
    submit("next", "same")
    gates["first"].set()
    await until(lambda: len(started) == 2)
    assert started == ["first", "next"]
    assert "event=disconnected reason=session" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_timeout_never_starts_later(queue, monkeypatch, capsys):
    submit, started, gates = queue
    monkeypatch.setattr(worker, "MAX_CONCURRENT", 1)
    monkeypatch.setattr(worker, "QUEUE_TIMEOUT", .05)
    submit("first")
    await until(lambda: started)
    with pytest.raises(BackendError) as exc:
        await asyncio.wait_for(submit("late"), 2)
    assert exc.value.code == "claude_busy"
    assert not worker.WAITING and len(worker.ACTIVE) == 1
    assert "event=timeout reason=capacity" in capsys.readouterr().err
    gates["first"].set()
    await until(lambda: not worker.ACTIVE)
    assert started == ["first"]


@pytest.mark.asyncio
async def test_release_after_failure_and_recheck_login(queue, monkeypatch):
    submit, started, gates = queue
    failed = submit("failure", "same")
    await until(lambda: started)
    denied = submit("denied", "same")
    await until(lambda: worker.WAITING)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    gates["failure"].set()
    with pytest.raises(BackendError) as exc:
        await failed
    assert exc.value.code == "claude_invalid_request"
    with pytest.raises(BackendError) as exc:
        await denied
    assert exc.value.code == "claude_login_required"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    submit("next", "same")
    await until(lambda: len(started) == 2)
    assert started == ["failure", "next"]
