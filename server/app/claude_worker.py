"""Private Claude Code text adapter. No tools, shared project settings or interactive login."""
import asyncio
import json
import os
import tempfile
import uuid
from pathlib import Path

SOCKET = "/run/marui-claude/rpc.sock"
ACTIVE = set()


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


def arguments(req, sid, prompt):
    args = ["claude", "-p", "--bare", "--output-format", "json", "--tools", "",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--append-system-prompt-file", prompt, "--system-prompt-snapshot", "off"]
    if req["kind"] == "instant":
        args.append("--no-session-persistence")
    else:
        args.extend(["--resume" if req["resume"] else "--session-id", sid])
    return args


async def run(req, sid, reader):
    with tempfile.NamedTemporaryFile(mode="w") as instructions:
        instructions.write(req["instructions"])
        instructions.flush()
        proc = await asyncio.create_subprocess_exec(
            *arguments(req, sid, instructions.name), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        reply = asyncio.create_task(proc.communicate(req["text"].encode()))
        disconnect = asyncio.create_task(reader.read(1))
        try:
            done, _ = await asyncio.wait((reply, disconnect), timeout=300,
                                         return_when=asyncio.FIRST_COMPLETED)
            if reply not in done:
                return {"error": "claude_interrupted"}
            stdout, _ = reply.result()
            if not proc.returncode:
                result = json.loads(stdout)
                if not result.get("is_error") and isinstance(result.get("result"), str):
                    return {"text": result["result"]}
            return {"error": "claude_request_failed"}
        finally:
            disconnect.cancel()
            if proc.returncode is None:
                proc.kill()
            await asyncio.gather(disconnect, reply, return_exceptions=True)
            await proc.wait()


async def dispatch(req, reader):
    configured = bool(os.getenv("ANTHROPIC_API_KEY"))
    if req.get("op") == "status":
        return {"ready": configured, "reason": None if configured else "claude_api_key_required"}
    if req.get("op") != "prompt":
        raise ValueError
    sid = identity(req)
    if not configured:
        return {"error": "claude_api_key_required"}
    if sid in ACTIVE or len(ACTIVE) >= 4:
        return {"error": "claude_busy"}
    ACTIVE.add(sid)
    try:
        return await run(req, sid, reader)
    finally:
        ACTIVE.remove(sid)


async def handle(reader, writer):
    try:
        try:
            req = json.loads(await asyncio.wait_for(reader.readline(), 10))
            result = await dispatch(req, reader)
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
    server = await asyncio.start_unix_server(handle, SOCKET, limit=2 << 20)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
