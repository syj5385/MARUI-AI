"""Package plans are data, never commands supplied by a tool. Images are private to one key."""
import asyncio
from collections import defaultdict
from contextlib import suppress
from datetime import datetime
import hashlib
import json
import logging
import re
import shlex
import time
from aiohttp import web, ClientError

from . import runner_network
from .sheets_mcp_client import SheetsMcpError

LOG = logging.getLogger(__name__)
IMAGE_REF = re.compile(r"marui-deps-([0-9a-f]{64}):[0-9a-f]{64}")
CLEANUP_INTERVAL = 60
# Package readiness can precede approval, dispatch and isolated container creation.
READY_GRACE = 15 * 60

PATTERNS = {
    "pip": r"[A-Za-z0-9][\w.-]*(?:\[[\w,.-]+\])?(?:==[\w.+-]+)?",
    "npm": r"(?:@[\w.-]+/)?[A-Za-z0-9_][\w.-]*(?:@[\w.+-]+)?",
    "apt": r"[a-z0-9][a-z0-9+.-]*(?:=[\w.+:~-]+)?",
}

def normalize(spec):
    if not isinstance(spec,dict) or spec.keys()-PATTERNS.keys():
        raise ValueError("invalid package group")
    result={}
    for key,pattern in PATTERNS.items():
        items=spec.get(key,[])
        if not isinstance(items,list) or not all(isinstance(x,str) and re.fullmatch(pattern,x,re.ASCII) for x in items):
            raise ValueError("invalid package specification")
        if items:
            result[key]=sorted(set(items))
    return result

def fingerprint(spec):
    return hashlib.sha256(json.dumps(normalize(spec),sort_keys=True).encode()).hexdigest()

def tag(scope,plan):
    return "marui-deps-"+scope+":"+fingerprint(plan)

def recipe(base,plan):
    commands={"apt":"apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends",
              "pip":"/opt/packages/bin/python -m pip install --no-cache-dir",
              "npm":"npm install --prefix /opt/modules --no-audit --no-fund"}
    plan=normalize(plan)
    args = "".join(f"ARG {key}\n" for key in runner_network.environment() if not key.lower().endswith("proxy"))
    return "FROM "+base+"\nUSER root\n"+args+"".join(
        "RUN "+cmd+" "+shlex.join(plan[k])+"\n" for k,cmd in commands.items() if k in plan)

async def install(flow,item):
    from .store import digest
    from .tool_development import access
    plan=normalize(item.entry.get("packages",{}))
    if not plan:
        return
    runtime=flow.db.tool_runtime
    body={"scope":digest(flow.owner),"packages":plan}
    lock=runtime.first_use_locks.setdefault((flow.owner,fingerprint(plan)),asyncio.Lock())
    async with lock:
        try:
            status=await runtime.api("POST","/dependencies",body)
            if status.get("ready"):
                return
            lines=[kind+" · "+", ".join(items) for kind,items in plan.items()]
            request={"packages":True,"title":"도구 패키지 일괄 설치 · "+item.name,"single_use":True,
                     "details":"\n".join([str(item.entry.get("description") or item.name),*lines,
                       "하위 의존성과 설치 스크립트를 포함합니다. 같은 환경이 남아 있으면 재사용합니다. 키마다 최신 환경을 보관하며, 정리된 조합이 필요하면 설치 승인을 다시 요청합니다."])}
            if not await flow.gateway.approvals.request(flow.turn,flow.signal,request,scope="general_other"):
                raise SheetsMcpError("package_install_declined")
            async with flow.db.lock:
                await access(flow.db,flow.turn)
            if flow.signal.is_set():
                raise SheetsMcpError("cancelled")
            status=await runtime.api("POST","/dependencies",{**body,"install":True})
            if not status.get("ready"):
                raise SheetsMcpError("package_install_failed")
        except (TimeoutError,ClientError,web.HTTPException,OSError) as exc:
            raise SheetsMcpError("package_install_failed") from exc

async def prune_images(pool, recent):
    groups = defaultdict(list)
    rows = await pool.docker("image", "ls", "--no-trunc", "--filter", "reference=marui-deps-*:*",
                             "--format", "{{.Repository}}:{{.Tag}} {{.ID}}")
    for row in rows.splitlines():
        ref, image = row.split()
        match = IMAGE_REF.fullmatch(ref)
        if match:
            groups[match[1]].append((ref, image))
    busy = {state["spec"]["scope"] for state in pool.active.values()}
    versions = [group for scope, group in groups.items() if scope not in busy and len(group) > 1]
    if not versions:
        return
    ids = sorted({image for group in versions for _, image in group})
    metadata = await pool.docker("image", "inspect", "--format", "{{.Id}} {{.Created}}", *ids)
    created = {image: datetime.fromisoformat(stamp) for image, stamp in
               (line.split() for line in metadata.splitlines())}
    containers = (await pool.docker("container", "ls", "--all", "--quiet")).splitlines()
    used = set()
    if containers:
        references = await pool.docker("container", "inspect", "--format", "{{.Image}}", *containers)
        used = set(references.splitlines())
    removed = 0
    for group in versions:
        latest = max(group, key=lambda entry: (created[entry[1]], entry[1]))[1]
        for ref, image in group:
            if image == latest or image in used or ref in recent:
                continue
            try:
                if await pool.docker("image", "inspect", "--format", "{{.Id}}", ref) == image:
                    await pool.docker("image", "rm", "--no-prune", ref)
                    removed += 1
            except (RuntimeError, TimeoutError, OSError):
                LOG.warning("Tool package image cleanup skipped a reference; will retry")
    if removed:
        LOG.info("Removed %d older tool package image references", removed)


def register(pool,app):
    lock=asyncio.Lock()
    recent = {}

    async def sweep():
        while True:
            try:
                async with lock, pool.lock:
                    now = time.monotonic()
                    for ref, deadline in list(recent.items()):
                        if deadline <= now:
                            del recent[ref]
                    await prune_images(pool, recent)
            except (RuntimeError, TimeoutError, OSError, ValueError, KeyError):
                LOG.warning("Tool package image cleanup deferred; will retry")
            await asyncio.sleep(CLEANUP_INTERVAL)

    async def retention(app):
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app.cleanup_ctx.append(retention)
    async def handle(request):
        data=await request.json()
        scope=data["scope"]
        if scope not in pool.ctl.allowed:
            raise web.HTTPForbidden()
        plan=normalize(data["packages"])
        name=tag(scope,plan)
        async with lock:
            try:
                await pool.docker("image","inspect",name,"--format","{{.Id}}")
                ready=True
            except RuntimeError:
                ready=False
            if not ready and data.get("install") is True and scope in pool.ctl.allowed:
                try:
                    async with asyncio.timeout(600):
                        # Refresh the image creation time even when all package layers are cached.
                        source = recipe(pool.image,plan) + f'LABEL local.marui.deps-built="{time.time_ns()}"\n'
                        await pool.cmd("docker","build","--force-rm",*runner_network.arguments("--build-arg"),"-t",name,"-",stdin=source.encode())
                    ready=True
                except (TimeoutError,RuntimeError):
                    ready=False
            if ready:
                recent[name] = time.monotonic() + READY_GRACE
            return web.json_response({"ready":ready})
    app.router.add_post("/dependencies",handle)
