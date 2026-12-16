"""Fixed operator endpoints and version-scoped encrypted grants. No arbitrary URLs or headers."""
import asyncio
import json
import re
import time
from urllib.parse import urlsplit
import aiohttp
from cryptography.fernet import InvalidToken

from .sheets_mcp_client import SheetsMcpError
from .store import encoded, uid

PATH="/v1/tool-library/grants"
HTTP="gateway.http"
METHODS={"GET","POST","PUT","PATCH","DELETE"}


def endpoint(base,path):
    if not re.fullmatch(r"/[a-zA-Z0-9_./~-]{0,300}",path) or "//" in path or ".." in path.split("/"):
        raise ValueError("absolute API path required")
    return "https://"+urlsplit(base).netloc+path


async def options(db,owner,sid,connection):
    from . import skill_files, tool_history, tool_policy
    row=await db.one("""SELECT p.method,p.url,p.fields,p.auth,s.instant FROM tool_endpoints p
        JOIN sessions s USING(owner_id) WHERE p.owner_id=? AND p.connection=? AND s.session_id=?""",
        (owner,connection,sid))
    if not row or not row["auth"]:
        return None
    cfg=await tool_policy.settings(db,owner)
    channel="instant" if row["instant"] else "general"
    op="gateway.media" if await db.one("SELECT 1 FROM tool_media WHERE owner_id=? AND connection=?",(owner,connection)) else HTTP
    tools=[{"id":s.tool_id,"version":s.version,"name":s.name}
           for s in tool_history.scripts(owner,(await skill_files.load(db,owner))["skills"])
           if op in s.entry.get("operations",[]) and channel in tool_policy.rule(cfg,s.tool_id)["links"]
           and tool_policy.mode(cfg,s.tool_id,channel)!="disabled"]
    return {"url":row["url"],"method":row["method"],"fields":json.loads(row["fields"]),"tools":tools}


async def store(db,owner,sid,row,body):
    from .secure_actions import authorization
    target=await options(db,owner,sid,row["connection"])
    if not target or not any(t["id"]==body.tool_id and t["version"]==body.version for t in target["tools"]):
        raise SheetsMcpError("secure_target_unavailable")
    session=await db.one("SELECT context_start FROM sessions WHERE owner_id=? AND session_id=?",(owner,sid))
    scope=sid if body.retention=="session" else None
    ref=uid("grant")
    payload=encoded([ref,owner,row["revision"],body.tool_id,body.version,scope,authorization(row,body)])
    await db.run("""INSERT OR REPLACE INTO tool_grants VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (ref,owner,row["connection"],row["revision"],body.tool_id,body.version,scope,
         session["context_start"] if scope else None,db.key_cipher.encrypt(payload.encode()),time.time()))
    return ref


async def grants(db,owner):
    return await db.all("""SELECT id,connection,tool_id,version,session_id IS NOT NULL AS temporary,created
        FROM tool_grants WHERE owner_id=? ORDER BY created DESC""",(owner,))


async def authorized(db,j,connection):
    owner=j["owner_id"]
    target=await db.one("""SELECT p.*,a.revision,(SELECT mime FROM tool_media m WHERE m.owner_id=p.owner_id AND m.connection=p.connection) AS media FROM tool_endpoints p
        JOIN secure_targets a USING(owner_id,connection) WHERE p.owner_id=? AND p.connection=?""",
        (owner,connection))
    if not target:
        raise SheetsMcpError("secure_target_unavailable")
    if not target["auth"]:
        return target,None,None
    grant=await db.one("""SELECT g.* FROM tool_grants g JOIN sessions s ON s.session_id=? AND s.owner_id=g.owner_id
        WHERE g.owner_id=? AND g.connection=? AND g.tool_id=? AND g.version=? AND g.revision=? AND
        (g.session_id IS NULL OR (g.session_id=s.session_id AND g.context_start=s.context_start))""",
        (j["session_id"],owner,connection,j["tool_id"],j["version"],target["revision"]))
    if not grant:
        raise SheetsMcpError("credential_required")
    try:
        values=json.loads(db.key_cipher.decrypt(grant["cipher"]))
        if values[:-1]!=[grant["id"],owner,target["revision"],j["tool_id"],j["version"],grant["session_id"]]:
            raise ValueError
        return target,grant["id"],values[-1]
    except (InvalidToken,ValueError,IndexError,TypeError):
        raise SheetsMcpError("credential_required") from None


async def send(runtime,j,target,authorization,payload):
    # This private channel is the sole transport. Never retry or fall back to a host request.
    spec={"sequence":j["sequence"],"target":{k:target[k] for k in ("method","url","fields")},
          "authorization":authorization,"payload":payload}
    if target.get("media"):
        spec["media"]=target["media"]
    try:
        result=await runtime.api("POST","/jobs/"+j["job_id"]+"/exchange",spec)
    except (aiohttp.ClientError,OSError,TimeoutError,ValueError):
        raise SheetsMcpError("http_result_unknown") from None
    if type(result.get("status"))!=int:
        raise SheetsMcpError(result.get("error","http_result_unknown"))
    return result


async def request(runtime,j,args):
    if not isinstance(args,dict) or set(args)-{"connection","json"} or not isinstance(args.get("connection"),str):
        raise SheetsMcpError("invalid_skill_arguments")
    db=runtime.db
    async with db.lock:
        target,ref,_=await authorized(db,j,args["connection"])
    media=target.get("media")
    if bool(media)!=bool(j.get("media_op")) or (media and (j["channel"] not in ("general","instant") or "json" in args)):
        raise SheetsMcpError("skill_operation_denied")
    payload=args.get("json")
    if payload is not None and (type(payload)!=dict or target["method"]=="GET" or len(encoded(payload).encode())>8192):
        raise SheetsMcpError("invalid_skill_arguments")
    if not j["turn_id"] or j["background"]:
        raise SheetsMcpError("interactive_approval_required")
    gateway=runtime.gateway
    signal=gateway.cancel_signals.get(j["turn_id"])
    if signal is None or signal.is_set():
        raise SheetsMcpError("operation_interrupted")
    async with db.lock:
        turn=await db.one("SELECT * FROM turns WHERE turn_id=? AND status='running'",(j["turn_id"],))
    if not turn:
        raise SheetsMcpError("operation_interrupted")
    turn.update(owner_id=j["owner_id"])
    details=encoded({"media":media,"method":target["method"],"url":target["url"],"fields":json.loads(target["fields"]),
                     "credential":bool(ref),"data":payload})
    if not await gateway.approvals.request(turn,signal,{"title":("실시간 미리보기 15초 · " if media=="multipart/x-mixed-replace" else "외부 API 호출 · ")+j["name"],
            "details":details,"single_use":True},scope="general_other"):
        raise SheetsMcpError("tool_not_allowed")
    if "sequence" in j:
        while True:
            async with db.lock:
                waiting=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(j["job_id"],))
                if not waiting or signal.is_set() or waiting["cancel"]:
                    raise SheetsMcpError("operation_interrupted")
                await runtime.check(waiting)
            result=await runtime.api("POST","/jobs/"+j["job_id"]+"/resume",{"sequence":j["sequence"]})
            if result.get("status")=="matched":
                break
            if result.get("status")!="busy":
                raise SheetsMcpError("operation_interrupted")
            await asyncio.sleep(.35)
    async with db.lock:
        fresh=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(j["job_id"],))
        if not fresh or signal.is_set():
            raise SheetsMcpError("operation_interrupted")
        await runtime.check(fresh)
        current,current_ref,secret=await authorized(db,j,args["connection"])
        if current!=target or current_ref!=ref:
            raise SheetsMcpError("tool_binding_changed")
    if "sequence" in j:
        runtime.parked.discard(j["job_id"])
    try:
        if not media:
            return await send(runtime,j,current,secret,payload)
        key=(j["owner_id"],j["session_id"],j["turn_id"])
        if media=="multipart/x-mixed-replace":
            runtime.live_media[key]=(j["job_id"],current,ref)
            try:
                result=await send(runtime,j,current,secret,payload)
                if not result.get("frames"):
                    raise SheetsMcpError("media_unavailable")
                return result
            finally:
                runtime.live_media.pop(key,None)
        result=await send(runtime,j,current,secret,payload)
        async with db.lock:
            fresh=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(j["job_id"],))
            if not fresh:
                raise SheetsMcpError("operation_interrupted")
            await runtime.check(fresh)
            target_now,ref_now,_=await authorized(db,j,args["connection"])
            if target_now!=target or ref_now!=ref or signal.is_set():
                raise SheetsMcpError("tool_binding_changed")
        output=getattr(runtime.callbacks.get(j["job_id"]),"turn",{}).get("artifact_output")
        return attach(output,media,result)
    except SheetsMcpError as exc:
        if ref and exc.code=="credential_rejected":
            async with db.tx():
                await db.run("DELETE FROM tool_grants WHERE id=? AND owner_id=?",(ref,j["owner_id"]))
        raise



def attach(output,media,result):
    from . import artifacts, reply_views
    suffix={"image/jpeg":"jpg","image/png":"png","video/mp4":"mp4","video/webm":"webm","audio/mpeg":"mp3","audio/wav":"wav"}[media]
    name=uid("media")+"."+suffix
    data=artifacts.artifact_bytes(name,result.get("content"),"base64")
    if not data or reply_views.media_type(name,data)!=media:
        raise SheetsMcpError("media_unavailable")
    if not output or not output.add(name,result["content"],"base64"):
        raise SheetsMcpError("output_limit")
    output.display[name]="medium"
    return {"attached":True,"name":name,"bytes":len(data)}


async def frame(runtime,owner,sid,tid):
    key=(owner,sid,tid)
    if key not in getattr(runtime,"live_media",{}):
        return {"active":False}
    jid,target,ref=runtime.live_media[key]
    db=runtime.db
    try:
        async with db.lock:
            job=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL AND cancel=0",(jid,))
            if not job:
                return {"active":False}
            await runtime.check(job)
            dest,grant,_=await authorized(db,job,target["connection"])
            if dest!=target or ref!=grant:
                raise SheetsMcpError("tool_binding_changed")
        reply=await runtime.api("GET","/jobs/"+jid+"/frame")
        if key in runtime.live_media and runtime.live_media[key][0]==jid:
            return {"active":True,"frame":reply.get("frame"),"job":jid}
    except SheetsMcpError:
        await runtime.cancel(owner,jid)
    return {"active":False}
