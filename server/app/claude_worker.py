#!/usr/local/bin/python
"""Private chat adapter and owner-scoped launcher for the official CLI login."""
import asyncio
import json
import os
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

if __package__:
    from .claude_models import api_models, cli_models, valid
else:
    from claude_models import api_models, cli_models, valid

SOCKET = "/run/marui-claude/rpc.sock"
MAX_CONCURRENT = int(os.getenv("CLAUDE_MAX_CONCURRENT", "8"))
if MAX_CONCURRENT < 1:
    raise ValueError("CLAUDE_MAX_CONCURRENT must be positive")
QUEUE_TIMEOUT = 60
ACTIVE = set()
WAITING = {}  # Ordered by arrival. Each future reserves its session when resolved.
QUOTAS = {}


def remember_quota(owner, info):
    kind = info.get("rateLimitType")
    value = info.get("utilization")
    reset = info.get("resetsAt")
    if (kind not in ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet")
            or type(value) not in (int, float) or not 0 <= value <= 1
            or type(reset) not in (int, float) or not time.time() < reset < time.time() + 9 * 86400):
        return
    QUOTAS.setdefault(owner, {})[kind] = {
        "remaining": round(100 * (1-value), 1), "reset": int(reset), "checked_at": int(time.time())}



ACCOUNTS = Path("/state/claude/accounts")


def account_home(owner):
    if not isinstance(owner, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,127}", owner):
        raise ValueError("Invalid Gateway owner ID")
    return ACCOUNTS / owner


def login_env(home):
    env = os.environ.copy()
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN",
                 "CLAUDE_CODE_SIMPLE", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR"):
        env.pop(name, None)
    env.update(HOME=str(home), CLAUDE_CONFIG_DIR=str(home / ".claude"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_CACHE_HOME=str(home / ".cache"),
               CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    return env


def auth_command(args):
    import argparse
    parser = argparse.ArgumentParser(prog="marui-claude")
    parser.add_argument("owner", help="Gateway owner ID, never a Gateway token")
    parser.add_argument("action", choices=("login", "status", "logout"))
    parser.add_argument("--console", action="store_true")
    options = parser.parse_args(args)
    if not re.fullmatch(r"owner_[0-9a-f]{32}", options.owner):
        parser.error("Use the owner_... ID shown in key management")
    if options.console and options.action != "login":
        parser.error("--console applies only to login")
    home = account_home(options.owner)
    if options.action == "login":
        os.umask(0o077)
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not home.is_dir():
        parser.error("No CLI profile for this Gateway owner")
    if options.action != "status":
        (home / ".login-changed").touch()
    command = ["claude", "auth", options.action]
    if options.console:
        command.append("--console")
    os.execvpe("claude", command, login_env(home))


async def auth_state(owner):
    home = account_home(owner)
    if not home.is_dir():
        if os.getenv("ANTHROPIC_API_KEY"):
            return "api_key", None, None
        return None, None, "claude_login_required"
    # A login profile stays bound even after logout. Never fall back to API billing.
    env = login_env(home)
    proc = await asyncio.create_subprocess_exec(
        "claude", "auth", "status", env=env, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        raw, _ = await asyncio.wait_for(proc.communicate(), 4)
        info = json.loads(raw)
        if proc.returncode == 0 and info.get("loggedIn") is True:
            return "cli", env, None
        return None, None, "claude_login_required"
    except (ValueError, AttributeError, TimeoutError):
        return None, None, "claude_unavailable"
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


def identity(req):
    if (req.get("kind") != "general"
            or any(not isinstance(req.get(k), str) or not req[k] or len(req[k]) > 256
                   for k in ("owner", "session"))
            or not isinstance(req.get("instructions"), str)
            or not isinstance(req.get("text"), str) or not req["text"]
            or type(req.get("resume")) is not bool):
        raise ValueError
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
        ["marui", req["owner"], req["kind"], req["session"]])))


def arguments(req, sid, prompt, *, login=False, socket_path=None):
    model = req.get("model", "sonnet")
    if not valid(model):
        raise ValueError
    isolation = ["--setting-sources", "", "--disable-slash-commands"] if login else ["--bare"]
    config = {}
    if socket_path:
        config["marui"] = {"command": sys.executable, "args": ["-I", "/app/claude_mcp.py", socket_path]}
    args = ["claude", "-p", *isolation, "--model", model, "--output-format", "stream-json",
            "--verbose", "--include-partial-messages", "--tools", "",
            "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": config}),
            "--append-system-prompt-file", prompt, "--system-prompt-snapshot", "off"]
    if socket_path:
        args.extend(["--permission-mode", "dontAsk", "--allowedTools", "mcp__marui"])
    if req.get("images"):
        args.extend(["--input-format", "stream-json"])
    if req.get("effort"):
        if req["effort"] not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError
        args.extend(["--effort", req["effort"]])
    if req.get("transient"):
        args.append("--no-session-persistence")
    else:
        args.extend(["--resume" if req["resume"] else "--session-id", sid])
    return args


async def consume(proc, text, writer, owner):
    proc.stdin.write(text.encode())
    await proc.stdin.drain()
    proc.stdin.close()
    result = None
    actual = None
    async for line in proc.stdout:
        item = json.loads(line)
        event = item.get("event") or {}
        if item.get("type") == "assistant" or event.get("type") == "message_start":
            message = (item if item.get("type") == "assistant" else event).get("message") or {}
            actual = message.get("model") or actual
        if item.get("type") == "rate_limit_event":
            info = item.get("rate_limit_info") or item.get("rateLimitInfo")
            if isinstance(info, dict):
                remember_quota(owner, info)
        if item.get("type") == "stream_event":
            delta = event.get("delta", {})
            if event.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                writer.write(json.dumps({"delta": delta["text"]}, ensure_ascii=False).encode() + b"\n")
                await writer.drain()
        elif "result" in item:
            result = item
    code = await proc.wait()
    if code or not result or result.get("is_error") or not isinstance(result["result"], str):
        return {"error": "claude_request_failed"}
    response = {"text": result["result"]}
    usage = result.get("usage") or {}
    if all(type(usage.get(k)) is int for k in ("input_tokens", "output_tokens")):
        input_count = sum(usage.get(k, 0) or 0 for k in
                          ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        response["usage"] = dict(input_tokens=input_count, output_tokens=usage["output_tokens"],
                                 total_tokens=input_count + usage["output_tokens"])
    # Multiple usage entries can include helper calls. Never guess which was primary.
    reported = result.get("modelUsage")
    if not actual and isinstance(reported, dict) and len(reported) == 1:
        actual = next(iter(reported))
    if isinstance(actual, str) and re.fullmatch(r"claude-[a-z0-9.-]{1,100}", actual):
        response.setdefault("usage", {})["actual_model"] = actual
    return response


class ToolBridge:
    """Route only this turn's tools through the originating gateway stream."""
    def __init__(self, specs, writer):
        self.specs = [{k: item[k] for k in ("name", "description", "inputSchema")} for item in specs]
        self.writer = writer
        self.pending = {}
        self.clients = set()
        self.calls = 0

    async def client(self, reader, writer):
        self.clients.add(writer)
        try:
            writer.write(json.dumps(self.specs, ensure_ascii=False).encode() + b"\n")
            await writer.drain()
            while line := await reader.readline():
                req = json.loads(line)
                if req.get("method") != "tools/call":
                    return
                params = req["params"]
                self.calls += 1
                n = self.calls
                future = self.pending[n] = asyncio.get_running_loop().create_future()
                try:
                    data = dict(call=n, tool=params["name"], arguments=params.get("arguments", {}))
                    self.writer.write(json.dumps(data, ensure_ascii=False).encode() + b"\n")
                    await self.writer.drain()
                    result = await future
                    writer.write(json.dumps(result, ensure_ascii=False).encode() + b"\n")
                    await writer.drain()
                finally:
                    self.pending.pop(n, None)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        finally:
            self.clients.discard(writer)
            writer.close()

    async def responses(self, reader):
        while line := await reader.readline():
            data = json.loads(line)
            future = self.pending.get(data.get("call"))
            if not future or future.done():
                return
            future.set_result(data)

    def close(self):
        for future in self.pending.values():
            future.cancel()
        for writer in self.clients:
            writer.close()


async def run(req, sid, reader, writer, env):
    with tempfile.TemporaryDirectory() as directory:
        instructions = Path(directory) / "instructions.md"
        instructions.write_text(req["instructions"])
        bridge = ToolBridge(req.get("tools") or [], writer)
        path = str(Path(directory) / "mcp") if bridge.specs else None
        server = await asyncio.start_unix_server(bridge.client, path, limit=2 << 20) if path else None
        try:
            text = req["text"]
            if req.get("images"):
                content = [{"type": "text", "text": text}]
                for data in req["images"]:
                    content.append({"type": "image", "source": {
                        "type": "base64", "media_type": "image/jpeg", "data": data}})
                text = json.dumps({"type": "user", "message": {
                    "role": "user", "content": content}}, ensure_ascii=False) + "\n"
            proc = await asyncio.create_subprocess_exec(
                *arguments(req, sid, str(instructions), login=env is not None, socket_path=path),
                env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=8 << 20, start_new_session=True)
            reply = asyncio.create_task(consume(proc, text, writer, req["owner"]))
            disconnect = asyncio.create_task(bridge.responses(reader))
            try:
                limit = None if req.get("gateway_clock") is True else 900
                done, _ = await asyncio.wait((reply, disconnect), timeout=limit,
                                             return_when=asyncio.FIRST_COMPLETED)
                if reply not in done:
                    return {"error": "claude_interrupted" if disconnect in done else "claude_timeout"}
                return reply.result()
            finally:
                disconnect.cancel()
                if proc.returncode is None:
                    try:
                        os.killpg(proc.pid, 9)
                    except ProcessLookupError:
                        pass
                await asyncio.gather(disconnect, reply, return_exceptions=True)
                await proc.wait()
        finally:
            if server:
                server.close()
                await server.wait_closed()
            bridge.close()


def admit_waiters():
    # One event loop owns both collections. Reserve before waking a waiter so
    # neither a new arrival nor another waiter can take the same slot.
    for ready, sid in list(WAITING.items()):
        if len(ACTIVE) >= MAX_CONCURRENT:
            break
        if sid not in ACTIVE:
            del WAITING[ready]
            ACTIVE.add(sid)
            ready.set_result(None)


async def queued_prompt(req, sid, reader, writer):
    loop = asyncio.get_running_loop()
    started = loop.time()
    ready = loop.create_future()
    WAITING[ready] = sid
    admit_waiters()
    try:
        if not ready.done():
            reason = "session" if sid in ACTIVE else "capacity"

            def log_wait(event):
                print(f"claude_queue event={event} reason={reason} active={len(ACTIVE)} "
                      f"waiting={len(WAITING)} elapsed_ms={int((loop.time()-started)*1000)}",
                      file=sys.stderr, flush=True)

            log_wait("queued")
            # The gateway sends no tool replies before the first tool call.
            # Stop reading before handing the stream to ToolBridge.
            disconnected = asyncio.create_task(reader.read(1))
            try:
                done, _ = await asyncio.wait((ready, disconnected), timeout=QUEUE_TIMEOUT,
                                             return_when=asyncio.FIRST_COMPLETED)
            finally:
                disconnected.cancel()
                await asyncio.gather(disconnected, return_exceptions=True)
            if disconnected in done or reader.at_eof() or writer.is_closing():
                log_wait("disconnected")
                return {"error": "claude_interrupted"}
            if ready not in done or loop.time() - started >= QUEUE_TIMEOUT:
                log_wait("timeout")
                return {"error": "claude_busy"}
            log_wait("admitted")
        # Check the current login only after admission, including for queued work.
        _, env, error = await auth_state(req["owner"])
        if error:
            return {"error": error}
        if reader.at_eof() or writer.is_closing():
            return {"error": "claude_interrupted"}
        return await run(req, sid, reader, writer, env)
    finally:
        WAITING.pop(ready, None)
        if ready.done():
            ACTIVE.remove(sid)
            admit_waiters()


async def dispatch(req, reader, writer):
    if req.get("op") == "usage":
        owner = req["owner"]
        marker = account_home(owner) / ".login-changed"
        since = marker.stat().st_mtime if marker.exists() else 0
        return {"windows": {name: bucket for name, bucket in QUOTAS.get(owner, {}).items()
                            if bucket["reset"] > time.time() and bucket["checked_at"] > since}}
    if req.get("op") == "models":
        method, env, error = await auth_state(req["owner"])
        if error:
            return {"ready": False, "reason": error, "data": []}
        try:
            rows = await cli_models(env) if method == "cli" else await asyncio.to_thread(api_models)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, asyncio.TimeoutError):
            rows = []
        return {"ready": bool(rows), "auth_method": method, "data": rows,
                "reason": None if rows else "claude_models_unavailable"}
    if req.get("op") == "status":
        if not req.get("owner"):
            return {"ready": False, "reason": "claude_owner_required"}
        method, _, error = await auth_state(req["owner"])
        return {"ready": not error, "reason": error, "auth_method": method}
    if req.get("op") != "prompt":
        raise ValueError
    sid = identity(req)
    if req.get("auxiliary"):
        sid = str(uuid.uuid4())
    return await queued_prompt(req, sid, reader, writer)


async def handle(reader, writer):
    try:
        try:
            req = json.loads(await asyncio.wait_for(reader.readline(), 10))
            result = await dispatch(req, reader, writer)
        except (ValueError, TypeError, AttributeError, TimeoutError, OSError):
            result = {"error": "claude_invalid_request"}
        writer.write(json.dumps(result, ensure_ascii=False).encode() + b"\n")
        await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()


async def main():
    os.umask(0o077)
    server = await asyncio.start_unix_server(handle, SOCKET, limit=16 << 20)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:] or Path(sys.argv[0]).name == "marui-claude":
        auth_command(sys.argv[1:])
    else:
        asyncio.run(main())
