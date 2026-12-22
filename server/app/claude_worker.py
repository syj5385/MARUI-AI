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
    model = req.get("model", "sonnet")
    if model not in ("sonnet", "opus", "haiku"):
        raise ValueError
    args = ["claude", "-p", "--bare", "--model", model, "--output-format", "stream-json",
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


async def run(req, sid, reader, writer):
    with tempfile.NamedTemporaryFile(mode="w") as instructions:
        instructions.write(req["instructions"])
        instructions.flush()
        proc = await asyncio.create_subprocess_exec(
            *arguments(req, sid, instructions.name), stdin=asyncio.subprocess.PIPE,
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
        return await run(req, sid, reader, writer)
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
    asyncio.run(main())
