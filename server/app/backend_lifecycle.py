"""Reconcile shared Compose workers with the union of enabled key grants."""
import asyncio
import logging
import re
import socket

import aiohttp
from aiohttp import web

from . import network_settings, runner_network

BACKENDS = ("codex", "claude", "antigravity")
LABEL = "com.docker.compose."
log = logging.getLogger(__name__)


GRANTS = """
    SELECT MAX(codex_access) AS codex, MAX(claude_access) AS claude,
           MAX(antigravity_access OR owner_id=?) AS antigravity
    FROM clients WHERE enabled=1
"""


async def grants(db, owner):
    async with db.lock:
        row = await db.one(GRANTS, (owner,))
    return {key: bool(row[key]) for key in BACKENDS}


class WorkerPolicy:
    """Gateway side. Commit permissions first and retry independently of key issuance."""
    def __init__(self, service, path):
        self.service = service
        self.path = path
        self.lock = asyncio.Lock()
        self.states = {}

    async def apply(self, *, start_only=False):
        if not self.path:
            return
        async with self.lock:
            wanted = await grants(self.service.db, self.service.antigravity.owner)
            uninstalled = not self.service.antigravity.socket and wanted["antigravity"]
            if not self.service.antigravity.socket:
                wanted.pop("antigravity")
            if start_only:
                wanted = {key: True for key in wanted if wanted[key]}
            try:
                network = network_settings.read(self.service.db.path)
                async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=self.path),
                                                 timeout=aiohttp.ClientTimeout(total=18)) as client:
                    async with client.put("http://controller/workers", json={"workers": wanted, "network": network}) as response:
                        response.raise_for_status()
                        states = await response.json()
                        if not isinstance(states, dict) or states.keys() != wanted.keys():
                            raise ValueError("worker response")
            except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
                states = {key: "unknown" for key in wanted}
            if uninstalled:
                states["antigravity"] = "missing"
            if states != self.states:
                log.info("Backend containers %s", states)
                if states.get("codex") in ("started", "stopped") and states["codex"] != self.states.get("codex"):
                    await self.service.codex.worker_changed()
            self.states = states

    async def run(self):
        # Send saved networking and start requested workers immediately. Let Compose
        # finish initial health checks before stopping workers that it just started.
        grace = asyncio.get_running_loop().time() + 40
        while True:
            await self.apply(start_only=asyncio.get_running_loop().time() < grace)
            await asyncio.sleep(10)


class WorkerController:
    """Only the controller has Docker access. Never accept IDs or project names from RPC."""
    def __init__(self, command):
        self.command = command
        self.project = None
        self.lock = asyncio.Lock()

    async def inventory(self):
        if not self.project:
            identity = await self.command(
                "docker", "container", "inspect", "--format",
                '{{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.service"}}',
                socket.gethostname())
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]* runner-controller", identity):
                raise RuntimeError("unrecognized controller")
            self.project = identity.split()[0]
        rows = await self.command(
            "docker", "ps", "--all", "--no-trunc", "--filter", f"label={LABEL}project={self.project}",
            "--format", '{{.ID}} {{.Label "com.docker.compose.service"}} {{.Label "com.docker.compose.oneoff"}} {{.State}}')
        found = {}
        for line in rows.splitlines():
            fields = line.split()
            if len(fields) != 4:
                continue
            cid, name, oneoff, state = fields
            if name in BACKENDS and oneoff.lower() == "false" and re.fullmatch("[0-9a-f]{64}", cid):
                found.setdefault(name, []).append((cid, state))
        return found

    async def update(self, matches, enabled):
        if not matches:
            return "missing" if enabled else "absent"
        if len(matches) != 1:
            return "ambiguous"
        cid, state = matches[0]
        if state == "running" and enabled:
            return "running"
        if state in ("exited", "created") and not enabled:
            return "stopped"
        if state not in ("running", "exited", "created", "restarting"):
            return "unavailable"
        if state == "restarting" and enabled:
            return "restarting"
        try:
            if enabled:
                await self.command("docker", "start", cid)
                return "started"
            await self.command("docker", "stop", "--time", "5", cid)
            return "stopped"
        except RuntimeError:
            return "unavailable"

    async def sync(self, request):
        body = await request.json()
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        wanted = body.get("workers")
        try:
            network = network_settings.validate(body.get("network"))
        except ValueError:
            raise web.HTTPBadRequest() from None
        if (not isinstance(wanted, dict) or not wanted.keys() <= set(BACKENDS)
                or any(type(value) is not bool for value in wanted.values())):
            raise web.HTTPBadRequest()
        async with self.lock:
            runner_network.configure(network)
            try:
                async with asyncio.timeout(16):
                    found = await self.inventory()
                    states = await asyncio.gather(*(self.update(found.get(k), v) for k, v in wanted.items()))
            except (RuntimeError, OSError, TimeoutError):
                raise web.HTTPServiceUnavailable() from None
        return web.json_response(dict(zip(wanted, states)))


def idle(name):
    """Host deployment checks use the same query from inside the Gateway."""
    import os
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    if name not in BACKENDS:
        return False
    path = Path(os.environ["DATA_DIR"]) / "gateway.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return not db.execute(GRANTS, (os.getenv("ANTIGRAVITY_OWNER_ID"),)).fetchone()[name]


if __name__ == "__main__":
    import sys
    sys.exit(0 if idle(sys.argv[1]) else 1)
