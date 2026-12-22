#!/usr/local/bin/python
"""Private chat adapter and owner-scoped launcher for the official CLI login."""
import asyncio
import json
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

SOCKET = "/run/marui-claude/rpc.sock"
ACTIVE = set()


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
    if (req.get("kind") not in ("general", "instant", "service")
            or any(not isinstance(req.get(k), str) or not req[k] or len(req[k]) > 256
                   for k in ("owner", "session"))
            or not isinstance(req.get("instructions"), str)
            or not isinstance(req.get("text"), str) or not req["text"]
            or type(req.get("resume")) is not bool):
        raise ValueError
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
        ["marui", req["owner"], req["kind"], req["session"]])))


def arguments(req, sid, prompt, *, login=False):
    model = req.get("model", "sonnet")
    if model not in ("sonnet", "opus", "haiku"):
        raise ValueError
    isolation = ["--setting-sources", "", "--disable-slash-commands"] if login else ["--bare"]
    args = ["claude", "-p", *isolation, "--model", model, "--output-format", "stream-json",
            "--verbose", "--include-partial-messages", "--tools", "",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--append-system-prompt-file", prompt, "--system-prompt-snapshot", "off"]
    if req["kind"] == "instant" or req.get("transient"):
        args.append("--no-session-persistence")
    else:
        args.extend(["--resume" if req["resume"] else "--session-id", sid])
    return args


async def consume(proc, text, writer):
    proc.stdin.write(text.encode())
    await proc.stdin.drain()
    proc.stdin.close()
    result = None
    async for line in proc.stdout:
        item = json.loads(line)
        if item.get("type") == "stream_event":
            event = item.get("event", {})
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
    return response


async def run(req, sid, reader, writer, env):
    with tempfile.NamedTemporaryFile(mode="w") as instructions:
        instructions.write(req["instructions"])
        instructions.flush()
        proc = await asyncio.create_subprocess_exec(
            *arguments(req, sid, instructions.name, login=env is not None), env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=8 << 20)
        reply = asyncio.create_task(consume(proc, req["text"], writer))
        disconnect = asyncio.create_task(reader.read(1))
        try:
            done, _ = await asyncio.wait((reply, disconnect), timeout=300,
                                         return_when=asyncio.FIRST_COMPLETED)
            if reply not in done:
                return {"error": "claude_interrupted" if disconnect in done else "claude_timeout"}
            return reply.result()
        finally:
            disconnect.cancel()
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await asyncio.gather(disconnect, reply, return_exceptions=True)
            await proc.wait()


async def dispatch(req, reader, writer):
    if req.get("op") == "status":
        if not req.get("owner"):
            return {"ready": False, "reason": "claude_owner_required"}
        method, _, error = await auth_state(req["owner"])
        return {"ready": not error, "reason": error, "auth_method": method}
    if req.get("op") != "prompt":
        raise ValueError
    sid = identity(req)
    _, env, error = await auth_state(req["owner"])
    if error:
        return {"error": error}
    if sid in ACTIVE or len(ACTIVE) >= 4:
        return {"error": "claude_busy"}
    ACTIVE.add(sid)
    try:
        return await run(req, sid, reader, writer, env)
    finally:
        ACTIVE.remove(sid)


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
    server = await asyncio.start_unix_server(handle, SOCKET, limit=8 << 20)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:] or Path(sys.argv[0]).name == "marui-claude":
        auth_command(sys.argv[1:])
    else:
        asyncio.run(main())
