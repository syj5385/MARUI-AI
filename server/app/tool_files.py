"""Key-bound Runner file requests. User data is never interpolated into a shell command."""
import asyncio
import base64
import json
import time
from pathlib import Path
import shlex

from . import chat_uploads, key_runner, skill_files, tool_history
from .sheets_mcp_client import SheetsMcpError
from .store import digest
from .tool_controller import canonical,checksum

WORKER=Path(__file__).with_name("runner_file_worker.py").read_text()
LIMIT=16*1024**2


async def permission(db,owner):
    if db is None:
        return False
    async with db.lock:
        return bool(await db.one("""SELECT 1 FROM clients WHERE owner_id=? AND enabled AND runner_enabled
                                    AND (role='operator' OR runner_file_access)""",(owner,)))


async def exchange(db,owner,channel,args):
    if channel not in ("general","instant") or not await key_runner.channel_enabled(db,owner,channel):
        raise SheetsMcpError("runner_disconnected")
    if not args.get("_sdk") and args["action"] not in ("list","capacity") and not await permission(db,owner):
        raise SheetsMcpError("runner_file_access_required")
    proc=await key_runner.ssh_process(owner,shlex.join(["python3","-IB","-c",WORKER]),stderr=asyncio.subprocess.DEVNULL)
    try:
        async with asyncio.timeout(None if args.get("_sdk") else 45):
            proc.stdin.write(json.dumps(args,ensure_ascii=False).encode())
            await proc.stdin.drain()
            proc.stdin.close()
            if args.get("_sdk") and args["action"]=="read":
                raw=await proc.stdout.read()
            else:
                try:
                    limit = chat_uploads.ENCODED_LIMIT + 1024 if args.get("_chat_limit") else 23*1024**2
                    await proc.stdout.readexactly(limit if args["action"]=="read" else 1024**2)
                    raise SheetsMcpError("runner_size_limit")
                except asyncio.IncompleteReadError as exc:
                    raw=exc.partial
            if await proc.wait() or not await key_runner.channel_enabled(db,owner,channel):
                raise SheetsMcpError("runner_path_unavailable")
            result=json.loads(raw)
            if not isinstance(result,dict):
                raise SheetsMcpError("runner_path_unavailable")
            if result.get("error"):
                raise SheetsMcpError(str(result["error"])[:50])
            if not args.get("_sdk") and args["action"] not in ("list","capacity") and not await permission(db,owner):
                raise SheetsMcpError("runner_file_access_required")
            return result
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


async def projects(db,owner):
    if db is None:
        return {}
    async with db.lock:
        return {p["project"]:p for p in await db.all("""
            SELECT c.project,c.title,COUNT(DISTINCT p.session_id) AS links,
                   MAX(CASE WHEN t.status IN ('running','queued') THEN 1 ELSE 0 END) AS busy
            FROM terminal_project_catalog c LEFT JOIN terminal_projects p ON p.project=c.project AND
                p.session_id IN (SELECT session_id FROM sessions WHERE owner_id=c.owner_id)
            LEFT JOIN service_tasks t ON t.source_session_id=p.session_id AND t.owner_id=c.owner_id AND t.service_id='terminal'
            WHERE c.owner_id=? GROUP BY c.project""",(owner,))}


def references(catalog,path):
    names=path.split("/")
    if names[0]!="projects":
        return {}
    rows=list(catalog.values()) if len(names)==1 else [catalog[names[1]]] if names[1] in catalog else []
    return {"project":", ".join(r["title"] for r in rows)[:400] or "프로젝트",
            "busy":any(r["busy"] for r in rows),"links":sum(r["links"] for r in rows)}


async def browse(db,owner,channel,path,q,sort,offset,trash=False):
    if path and (not path.isprintable() or "\\" in path or any(p in {"",".",".."} for p in path.split("/"))):
        raise SheetsMcpError("invalid_runner_path")
    manage=await permission(db,owner)
    if trash and not manage:
        raise SheetsMcpError("runner_file_access_required")
    result=await exchange(db,owner,channel,dict(action="list",path=path,q=q,sort=sort,offset=offset,trash=trash))
    if not isinstance(result.get("files"),list) or len(result["files"])>100:
        raise SheetsMcpError("runner_path_unavailable")
    catalog=await projects(db,owner)
    for entry in result["files"]:
        entry.update(references(catalog,entry["path"]))
    return dict(result,manage=manage)


async def action(db,owner,channel,args):
    if not args.get("_sdk") and not await permission(db,owner):
        raise SheetsMcpError("runner_file_access_required")
    op=args["action"]
    item=args.get("item") or {}
    path=item.get("path","")
    catalog=await projects(db,owner)
    refs=references(catalog,path)
    if path and not item.get("trash") and op in ("move","trash","inspect"):
        async with db.lock:
            linked=await db.all("""SELECT DISTINCT title FROM (
                SELECT json_extract(q.spec,'$.title') AS title,json_extract(q.spec,'$.tool.file.path') AS file
                FROM schedules q JOIN sessions s USING(session_id)
                WHERE owner_id=? AND q.status IN ('active','paused')
                UNION SELECT r.title,json_extract(r.spec,'$.tool.file.path')
                FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
                WHERE owner_id=? AND r.state IN ('checking','waiting','ready')
            ) WHERE file=? OR instr(file,?||'/')=1 LIMIT 10""",(owner,owner,path,path))
        if linked:
            if op!="inspect":
                raise SheetsMcpError("runner_schedule_linked")
            refs["schedules"]=[r["title"] for r in linked]
    dest=references(catalog,args.get("target",""))
    if (op in ("edit","trash","purge","move","restore","protect") and refs.get("busy")) or dest.get("busy"):
        raise SheetsMcpError("runner_file_busy")
    if op in ("trash","move") and refs.get("links") and len(path.split("/"))<=2 and not args.get("unlink"):
        raise SheetsMcpError("runner_confirm_required")
    if op=="read" and args.get("session"):
        async with db.lock:
            if not await db.one("""SELECT 1 FROM sessions s JOIN clients c USING(owner_id)
                WHERE owner_id=? AND session_id=? AND s.status IN ('active','idle') AND c.enabled
                AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL AND
                (s.backend='claude' AND c.claude_access OR s.backend='codex' AND c.codex_access OR s.backend='antigravity' AND c.antigravity_access)""",
                (owner,args["session"])):
                raise SheetsMcpError("runner_attachment_denied")
        args=dict(args,_chat_limit=chat_uploads.FILE_LIMIT)
    if op=="trash" and path.split("/")[0]!="projects":
        async with db.lock:
            policy=await db.one("SELECT policy FROM tool_optimization_settings WHERE owner_id=?",(owner,))
        if policy and json.loads(policy["policy"]).get("trash"):
            args=dict(args,track=True)
    result=await exchange(db,owner,channel,args)
    if op=="trash" and args.get("track") and result.get("tree"):
        async with db.tx():
            await db.run("INSERT INTO tool_trash VALUES(?,?,?,?,?,?,?)",
                         (owner,result["trash"],channel,path,result["token"],result["tree"],time.time()))
    if op in ("purge","restore") and item.get("trash"):
        async with db.tx():
            await db.run("DELETE FROM tool_trash WHERE owner_id=? AND trash=?",(owner,item["trash"]))
    if op=="inspect":
        result.update(refs)
    if op in ("trash","move") and refs.get("project") and len(path.split("/"))<=2:
        async with db.tx():
            await db.run("""DELETE FROM terminal_projects WHERE session_id IN
                (SELECT session_id FROM sessions WHERE owner_id=?) AND (?='projects' OR project=?)""",
                (owner,path,path.split("/")[-1]))
    return result


async def execution_status(db, owner):
    """Only aggregate shared occupancy and the caller's own queue."""
    runtime = db.tool_runtime
    if not runtime.loop or runtime.loop.done():
        raise SheetsMcpError("isolation_unavailable")
    data = await runtime.api("GET", "/capabilities")
    if data.get("protocol") != 1:
        raise SheetsMcpError("isolation_unavailable")
    slots = data["max_jobs"]
    network, offline = data["occupied"]["network"], data["occupied"]["offline"]
    if (any(type(n) is not int or n < 0 for n in (slots, network, offline))
            or not slots or network + offline > slots):
        raise SheetsMcpError("isolation_unavailable")
    async with db.lock:
        queue = await db.one("""SELECT COUNT(*) AS waiting, MIN(created) AS oldest FROM tool_jobs
            WHERE owner_id=? AND status='queued' AND cancel=0""", (owner,))
    return {"slots": slots, "occupied": network + offline, "waiting": queue["waiting"],
            "oldest_seconds": max(0, int(time.time() - queue["oldest"])) if queue["waiting"] else None}


async def environments(db,owner):
    runtime=db.tool_runtime
    if not runtime.loop:
        raise SheetsMcpError("isolation_unavailable")
    scope=digest(owner)
    data=await runtime.api("GET","/capabilities?scope="+scope)
    if data.get("protocol")!=1:
        raise SheetsMcpError("isolation_unavailable")
    async with db.lock:
        catalog=await skill_files.load(db,owner)
    by_id={e["id"]:e for e in data["environments"]}
    for e in by_id.values():
        e.update(tools=[],packages=[])
    for script in tool_history.scripts(owner,catalog["skills"]):
        wheels=script.entry.get("wheels",[])
        eid=checksum(canonical([scope,data["image"],wheels,"pure-python-v1"]))
        if eid in by_id:
            by_id[eid]["tools"].append(script.name)
            by_id[eid]["packages"]=wheels
    async with db.lock:
        from . import tool_optimization
        protected=await tool_optimization.retained_environments(db,owner,data["image"])
        for env in by_id.values():
            if not env["tools"] and env["id"] in protected:
                env["tools"].append("참조 버전 보호")
        data["waiting"]=await db.all("""SELECT name,job_id IN (SELECT job_id FROM tool_network_jobs) AS network
            FROM tool_jobs WHERE owner_id=? AND status='queued' AND cancel=0 ORDER BY created LIMIT 100""",(owner,))
    data["manage"]=await permission(db,owner)
    return data


async def download(db,owner,channel,item):
    result=await action(db,owner,channel,{"action":"read","item":item})
    data=base64.b64decode(result["content"],validate=True)
    if len(data)>LIMIT:
        raise SheetsMcpError("runner_size_limit")
    return data
