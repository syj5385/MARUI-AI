import asyncio
import sys
from pathlib import Path

import pytest

from app import backend, claude_worker, codex_worker
from app.backend_manager import BackendManager, Claude


def test_registry_is_exact():
    manager = BackendManager()
    a, b = object(), object()
    manager.register("codex", "a", a)
    manager.register("codex", "b", b)
    assert manager.resolve("codex", "b") is b
    with pytest.raises(ValueError):
        manager.register("codex", "a", b)
    with pytest.raises(backend.BackendError):
        manager.resolve("claude", "a")


@pytest.mark.asyncio
async def test_codex_private_transport(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sock = "rpc"
    monkeypatch.setenv("CODEX_SOCKET", sock)
    monkeypatch.setenv("LIVE_INFERENCE", "1")
    monkeypatch.setattr(codex_worker, "WORKSPACE", tmp_path)
    fake = Path(__file__).with_name("fake_app_server.py")
    monkeypatch.setattr(codex_worker, "Codex", lambda: backend.Codex([sys.executable, str(fake)]))
    async with await asyncio.start_unix_server(codex_worker.check, sock+".check"), \
            await asyncio.start_unix_server(codex_worker.relay, sock):
        client = backend.Codex()
        try:
            assert await client.verify_isolation()
            conn = await client.ready()
            assert conn.process is None and conn.alive
            assert await client.models()
        finally:
            await client.stop()
        await asyncio.sleep(.1)


@pytest.mark.asyncio
async def test_claude_private_transport(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sock = "rpc"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    req = dict(owner="one", session="same", kind="general", instructions="alpha", text="hello", resume=False)
    async with await asyncio.start_unix_server(claude_worker.handle, sock):
        client = Claude(sock)
        assert not (await client.status())["ready"]
        with pytest.raises(backend.BackendError) as exc:
            await client.prompt(**req)
        assert exc.value.code == "claude_api_key_required"
        monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
        program = tmp_path / "claude"
        program.write_text("""#!/usr/bin/env python3
import sys, json
from pathlib import Path
prompt = Path(sys.argv[sys.argv.index('--append-system-prompt-file')+1]).read_text()
print(json.dumps({'result':prompt+' '+sys.stdin.read()}))
""")
        program.chmod(0o700)
        monkeypatch.setenv("PATH", str(tmp_path)+":/usr/bin:/bin")
        assert await client.prompt(**req) == {"text": "alpha hello"}
        req.update(kind="service", instructions="beta")
        assert await client.prompt(**req) == {"text": "beta hello"}


def test_claude_session_scope():
    req = dict(owner="one", session="same", kind="general", instructions="", text="x", resume=False)
    sid = claude_worker.identity(req)
    assert sid != claude_worker.identity(dict(req, owner="two"))
    assert sid != claude_worker.identity(dict(req, kind="service"))
    assert "--resume" in claude_worker.arguments(dict(req, resume=True), sid, "path")
    assert "--no-session-persistence" in claude_worker.arguments(dict(req, kind="instant"), sid, "path")
