"""Package plans are data, never commands supplied by a tool. Images are private to one key."""
import asyncio
import hashlib
import json
import re
import shlex
from aiohttp import web, ClientError
from .sheets_mcp_client import SheetsMcpError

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
    return "FROM "+base+"\nUSER root\n"+"".join(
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
                       "하위 의존성과 설치 스크립트를 포함합니다. 이 키의 도구 전용 환경에 보관하며 같은 조합은 다시 사용합니다."])}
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

def register(pool,app):
    lock=asyncio.Lock()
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
                        await pool.cmd("docker","build","--force-rm","-t",name,"-",stdin=recipe(pool.image,plan).encode())
                    ready=True
                except (TimeoutError,RuntimeError):
                    ready=False
            return web.json_response({"ready":ready})
    app.router.add_post("/dependencies",handle)
