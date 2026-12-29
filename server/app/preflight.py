"""Bounded Codex workers. Only general chat intent retains a session-scoped ephemeral thread."""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .backend import BackendError, Codex
from .store import digest, encoded


IDLE_SECONDS = 30 * 60
CONTEXT_LIMIT = 16_000


def elapsed(turn, name, start):
    """Accumulate monotonic wall time only on instrumented turns."""
    end = time.monotonic()
    metrics = turn.get("_preflight") if turn else None
    if metrics is not None:
        metrics[name] = round(metrics.get(name, 0) + (end - start) * 1000, 3)
    return end


@dataclass(frozen=True)
class Snapshot:
    """Only fingerprints of the bounded, owner-scoped input survive in the pool."""
    policy: tuple
    catalog: str
    preferences: str
    history: tuple
    request: str
    created_at: float

    @classmethod
    def capture(cls, turn, data, instructions):
        return cls(
            (turn["model"], turn["reasoning_effort"], turn.get("context_start", 0), digest(instructions)),
            digest(encoded(data.get("topic_catalog", []))), digest(encoded(data["documents"])),
            tuple(digest(encoded(row)) for row in data["history"]),
            digest(data["request"][:1000]), turn["created_at"])

    def follows(self, prior, history):
        if not history or self.policy != prior.policy or self.history[:-1] != prior.history[-7:]:
            return False
        last = history[-1]
        return (isinstance(last["user"], str)
                and datetime.fromisoformat(last["at"]) == datetime.fromtimestamp(prior.created_at, timezone.utc)
                and digest(last["user"]) == prior.request)


def incremental_input(data, current, prior):
    # Keep full snapshots for validation in schedules.command. Only trim the wire message.
    payload = {}
    if not prior or prior.preferences != current.preferences:
        payload["documents"] = data["documents"]
    if not prior or prior.catalog != current.catalog:
        payload["topic_catalog"] = data.get("topic_catalog", [])
    if prior:
        last = data["history"][-1]
        payload["previous_reply"] = {"at": last["at"], "assistant": last["assistant"]}
    else:
        payload["history"] = data["history"]
    for key in ("tool_catalog", "paused_request", "cache", "now", "topic", "request"):
        if key in data:
            payload[key] = data[key]
    return encoded(payload)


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
        # One additional thread-free connection across the whole gateway.
        self.spare = None
        self.warming = None
        self.closed = False

    def discard_spare(self, owner=None):
        if self.spare and (owner is None or self.spare[0] == owner):
            _, _, backend, timer = self.spare
            self.spare = None
            timer.cancel()
            self.retire(backend)
        if self.warming and (owner is None or self.warming[0] == owner):
            self.warming[1].cancel()

    def replenish(self, owner, stamp):
        if self.closed or self.spare or self.warming:
            return

        async def prepare():
            main = self.service.codex
            backend = Codex(main.command if main.test else None)
            try:
                await backend.get()  # initialize only, never send a prompt or open a thread
                if self.closed or auth_revision() != stamp[1]:
                    return
                timer = asyncio.get_running_loop().call_later(120, self.discard_spare)
                self.spare = owner, stamp, backend, timer
            except (BackendError, OSError, TimeoutError):
                # Preparation is optional. The next request can still connect normally.
                return
            finally:
                if not self.spare or self.spare[2] is not backend:
                    self.retire(backend)

        task = asyncio.create_task(prepare())
        self.warming = owner, task
        task.add_done_callback(self.finished_warming)

    def finished_warming(self, task):
        if self.warming and self.warming[1] is task:
            self.warming = None
        if not task.cancelled():
            task.exception()

    def take_spare(self, owner, stamp):
        if not self.spare or self.spare[0] != owner:
            return None
        _, previous, backend, timer = self.spare
        self.spare = None
        timer.cancel()
        conn = backend.connection
        if (previous == stamp and conn and conn.alive and not conn.classifier_state
                and not backend.loaded and not conn.listeners and not conn.tool_handlers
                and not conn.pending and not conn.tool_tasks):
            return backend
        self.retire(backend)
        return None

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

    def discard_intent(self, owner):
        self.discard_spare(owner)
        for key in list(self.idle):
            if key[0] == owner and len(key) == 3:
                self.expire(key)

    def discard_session(self, owner, session_id):
        self.expire((owner, "schedule", session_id))

    def discard_owner(self, owner):
        self.discard_spare(owner)
        for key in list(self.idle):
            if key[0] == owner:
                self.expire(key)

    async def close(self):
        self.closed = True
        self.discard_spare()
        if self.warming:
            await asyncio.gather(self.warming[1], return_exceptions=True)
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
        checked = time.monotonic()
        stamp = await self.identity(turn)
        elapsed(turn, role + "_identity_ms", checked)
        # Each request uses one key generation across both decisions.
        if turn["_classifier_epoch"] != stamp:
            raise BackendError("classifier_identity_changed", 409)
        snapshot = turn.get("_snapshot")
        key = (turn["owner_id"], role)
        if snapshot:
            key += (turn["session_id"],)
        entry = self.idle.pop(key, None)
        if entry:
            entry[2].cancel()
        main = self.service.codex
        reuse = bool(entry and entry[1] == stamp and entry[0].connection and entry[0].connection.alive)
        if reuse and snapshot:
            state = entry[0].connection.classifier_state
            reuse = bool(state and snapshot.follows(state[1], turn["_input"]["history"]))
        spare = self.take_spare(key[0], stamp) if snapshot and not reuse else None
        backend = entry[0] if reuse else (spare or Codex(main.command if main.test else None))
        self.active += 1
        keep = False
        try:
            if entry and not reuse:
                await asyncio.shield(self.retire(entry[0]))
            while self.idle and self.active + len(self.idle) > self.limit:
                self.expire(next(iter(self.idle)))
            if snapshot:
                turn["_preflight"]["schedule_prewarmed"] = spare is not None
            if (reuse or spare is not None) and not await backend.verify_isolation():
                raise BackendError("isolation_policy_unavailable")
            if signal.is_set():
                raise BackendError("cancelled", 409)
            # Both fresh and reused threads check the account via ready().
            turn["_preflight"][role + "_reused"] = reuse
            yield backend
            if signal.is_set():
                raise BackendError("cancelled", 409)
            if stamp != await self.identity(turn):
                raise BackendError("classifier_identity_changed", 409)
            conn = backend.connection
            keep = (conn and conn.alive and not conn.listeners and not conn.tool_handlers
                    and not conn.pending and not conn.tool_tasks and not backend.loaded
                    and (not snapshot or conn.classifier_state is not None))
        finally:
            self.active -= 1
            if keep and snapshot and not reuse:
                self.replenish(key[0], stamp)
            if keep and key not in self.idle and self.active + len(self.idle) < self.limit:
                timer = asyncio.get_running_loop().call_later(IDLE_SECONDS if snapshot else 120, self.expire, key)
                self.idle[key] = backend, stamp, timer
            else:
                await asyncio.shield(self.retire(backend))


async def classify(service, turn, role, text, instructions):
    from . import auxiliary
    metrics = turn.setdefault("_preflight", {})
    if "_classifier_epoch" not in turn:
        checked = time.monotonic()
        turn["_classifier_epoch"] = await service.classifiers.identity(turn)
        elapsed(turn, "classifier_epoch_ms", checked)
    started = time.monotonic()
    try:
        context = {key: turn[key] for key in ("session_id", "turn_id", "owner_id", "model",
                   "reasoning_effort", "backend", "_classifier_epoch", "_preflight")}
        if turn.get("_lean") and role == "schedule" and "created_at" in turn:
            data = json.loads(text)
            context.update(_snapshot=Snapshot.capture(turn, data, instructions), _input=data)
        context.update(_classifier=role, _lean=turn.get("_lean", False), _aux_usage=turn.get("_aux_usage"))
        return await auxiliary.auxiliary(service, context, text, instructions=instructions)
    finally:
        name = role + "_ms"
        metrics[name] = round(metrics.get(name, 0) + (time.monotonic() - started) * 1000, 2)
