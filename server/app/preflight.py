"""Short-lived, exclusive Codex processes for the two personal chat classifiers."""
import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from .backend import BackendError, Codex
from .store import digest


def auth_revision():
    # File login is required by codex.toml. Never read or retain credential contents.
    try:
        if path := os.getenv("CODEX_SOCKET"):
            return Path(path + ".revision").read_bytes()
        stat = (Path(os.environ.get("CODEX_HOME", "/state/codex")) / "auth.json").stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns


class Classifiers:
    def __init__(self, service, limit):
        self.service = service
        self.limit = limit
        self.idle = {}
        self.active = 0
        self.retiring = set()

    def retire(self, backend):
        task = asyncio.create_task(backend.stop())
        self.retiring.add(task)
        task.add_done_callback(self.retiring.discard)
        return task

    def expire(self, key):
        entry = self.idle.pop(key, None)
        if entry:
            backend, _, timer = entry
            timer.cancel()
            self.retire(backend)

    def discard_owner(self, owner):
        for key in list(self.idle):
            if key[0] == owner:
                self.expire(key)

    async def close(self):
        for key in list(self.idle):
            self.expire(key)
        await asyncio.gather(*self.retiring, return_exceptions=True)

    async def identity(self, turn):
        db = self.service.db
        async with db.lock:
            row = await db.one("""SELECT c.token_hash FROM clients c JOIN sessions s USING(owner_id)
                WHERE s.session_id=? AND s.owner_id=? AND c.enabled=1 AND c.codex_access=1
                  AND s.backend='codex' AND s.status IN ('active','idle')""",
                               (turn["session_id"], turn["owner_id"]))
        if not row:
            self.discard_owner(turn["owner_id"])
            raise BackendError("codex_access_required", 403)
        return digest(row["token_hash"]), auth_revision()

    @asynccontextmanager
    async def lease(self, turn, role, signal):
        if signal.is_set():
            raise BackendError("cancelled", 409)
        stamp = await self.identity(turn)
        # Each request uses one key generation across both decisions.
        if turn["_classifier_epoch"] != stamp:
            raise BackendError("classifier_identity_changed", 409)
        key = (turn["owner_id"], role)
        entry = self.idle.pop(key, None)
        if entry:
            entry[2].cancel()
        main = self.service.codex
        reuse = bool(entry and entry[1] == stamp and entry[0].connection and entry[0].connection.alive)
        backend = entry[0] if reuse else Codex(main.command if main.test else None)
        self.active += 1
        keep = False
        try:
            if entry and not reuse:
                await asyncio.shield(self.retire(entry[0]))
            while self.idle and self.active + len(self.idle) > self.limit:
                self.expire(next(iter(self.idle)))
            if reuse and not await backend.verify_isolation():
                raise BackendError("isolation_policy_unavailable")
            if signal.is_set():
                raise BackendError("cancelled", 409)
            # Codex.get checks fresh processes. thread() always calls ready()/account/read.
            turn["_preflight"][role + "_reused"] = reuse
            yield backend
            if signal.is_set():
                raise BackendError("cancelled", 409)
            if stamp != await self.identity(turn):
                raise BackendError("classifier_identity_changed", 409)
            conn = backend.connection
            keep = (conn and conn.alive and not conn.listeners and not conn.tool_handlers
                    and not conn.pending and not conn.tool_tasks and not backend.loaded)
        finally:
            self.active -= 1
            if keep and key not in self.idle and self.active + len(self.idle) < self.limit:
                timer = asyncio.get_running_loop().call_later(120, self.expire, key)
                self.idle[key] = backend, stamp, timer
            else:
                await asyncio.shield(self.retire(backend))


async def classify(service, turn, role, text, instructions):
    from . import instant
    metrics = turn.setdefault("_preflight", {})
    if "_classifier_epoch" not in turn:
        turn["_classifier_epoch"] = await service.classifiers.identity(turn)
    started = time.monotonic()
    try:
        context = {key: turn[key] for key in ("session_id", "turn_id", "owner_id", "model",
                   "reasoning_effort", "backend", "_classifier_epoch", "_preflight")}
        return await instant.auxiliary(service, dict(context, _classifier=role), text, instructions=instructions)
    finally:
        name = role + "_ms"
        metrics[name] = round(metrics.get(name, 0) + (time.monotonic() - started) * 1000, 2)
