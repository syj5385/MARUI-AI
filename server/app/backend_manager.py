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

    async def status(self, provider, name="default"):
        adapter = self.resolve(provider, name)
        try:
            async with asyncio.timeout(25):
                if provider == "codex":
                    await adapter.ready()
                elif provider == "claude":
                    return await adapter.status()
                else:
                    return {"configured": bool(adapter.socket)}
        except (BackendError, OSError, TimeoutError) as exc:
            return {"ready": False, "reason": getattr(exc, "code", "backend_unavailable")}
        return {"ready": True}


class Claude:
    def __init__(self, path):
        self.path = path

    async def request(self, data, timeout):
        async with asyncio.timeout(timeout):
            reader, writer = await asyncio.open_unix_connection(self.path, limit=8 << 20)
            try:
                writer.write(json.dumps(data, ensure_ascii=False).encode() + b"\n")
                await writer.drain()
                raw = await reader.readline()
                if not raw:
                    raise BackendError("backend_disconnected", 502)
                result = json.loads(raw)
                if "error" in result:
                    raise BackendError(result["error"])
                return result
            finally:
                writer.close()
                await writer.wait_closed()

    async def status(self):
        return await self.request({"op": "status"}, 5)

    async def prompt(self, *, owner, session, kind, instructions, text, resume=False):
        return await self.request(dict(op="prompt", owner=owner, session=session, kind=kind,
                                       instructions=instructions, text=text, resume=resume), 310)
