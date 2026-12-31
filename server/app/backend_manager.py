"""Private gateway registry. Instance names are server configuration, never user input."""
import asyncio
import json
from dataclasses import dataclass

from .backend import BackendError


@dataclass(frozen=True)
class Instance:
    provider: str
    name: str
    adapter: object


class BackendManager:
    def __init__(self):
        self.instances = {}

    def register(self, provider, name, adapter):
        key = (provider, name)
        if not provider or not name or key in self.instances:
            raise ValueError("invalid or duplicate backend instance")
        self.instances[key] = Instance(provider, name, adapter)

    def resolve(self, provider, name="default"):
        instance = self.instances.get((provider, name))
        if instance is None:
            raise BackendError("unknown_backend_instance", 404)
        return instance.adapter

    async def status(self, provider, name="default", *, owner=None):
        adapter = self.resolve(provider, name)
        try:
            async with asyncio.timeout(25):
                if provider == "codex":
                    await adapter.ready()
                elif provider == "claude":
                    return await adapter.status(owner)
                else:
                    return {"configured": bool(adapter.socket)}
        except (BackendError, OSError, TimeoutError) as exc:
            return {"ready": False, "reason": getattr(exc, "code", "backend_unavailable")}
        return {"ready": True}


class Claude:
    def __init__(self, path):
        self.path = path

    async def request(self, data, timeout, on_delta=None, on_tool=None):
        try:
            return await self._exchange(data, timeout, on_delta, on_tool)
        except TimeoutError as exc:
            raise BackendError("claude_timeout", 504) from exc
        except (OSError, ValueError) as exc:
            raise BackendError("claude_unavailable", 503) from exc

    async def _exchange(self, data, timeout, on_delta, on_tool):
        async with asyncio.timeout(timeout):
            reader, writer = await asyncio.open_unix_connection(self.path, limit=8 << 20)
            try:
                writer.write(json.dumps(data, ensure_ascii=False).encode() + b"\n")
                await writer.drain()
                sequence = 0
                while raw := await reader.readline():
                    result = json.loads(raw)
                    if "error" in result:
                        raise BackendError(result["error"])
                    if "call" in result:
                        sequence += 1
                        if result["call"] != sequence or on_tool is None:
                            raise BackendError("unexpected_backend_tool", 502)
                        ok, text = await on_tool(result["tool"], result["arguments"])
                        out = {"call": sequence, "ok": bool(ok), "text": str(text)}
                        writer.write(json.dumps(out, ensure_ascii=False).encode() + b"\n")
                        await writer.drain()
                        continue
                    if "delta" not in result:
                        return result
                    if on_delta:
                        await on_delta(result["delta"])
                raise BackendError("backend_disconnected", 502)
            finally:
                writer.close()
                await writer.wait_closed()

    async def status(self, owner=None):
        return await self.request({"op": "status", "owner": owner}, 6)

    async def models(self, owner):
        return await self.request({"op": "models", "owner": owner}, 18)

    async def prompt(self, *, owner, session, kind, instructions, text, resume=False,
                     model="sonnet", transient=False, on_delta=None, tools=None, on_tool=None,
                     effort=None, images=None, auxiliary=False):
        # Interactive turns are bounded by the Gateway clock, including user extensions.
        # Closing this socket also terminates the worker process.
        return await self.request(dict(op="prompt", owner=owner, session=session, kind=kind,
                                       instructions=instructions, text=text, resume=resume,
                                       model=model, transient=transient, tools=tools, images=images,
                                       effort=effort, auxiliary=auxiliary, gateway_clock=not auxiliary),
                                  970 if auxiliary else None, on_delta, on_tool)
