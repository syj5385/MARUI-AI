"""Fixed operator endpoints and version-scoped encrypted grants. No arbitrary URLs or headers."""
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
    tools=[{"id":s.tool_id,"version":s.version,"name":s.name}
           for s in tool_history.scripts(owner,(await skill_files.load(db,owner))["skills"])
           if HTTP in s.entry.get("operations",[]) and channel in tool_policy.rule(cfg,s.tool_id)["links"]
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
    target=await db.one("""SELECT p.*,a.revision FROM tool_endpoints p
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


async def send(target,authorization,payload):
    headers={"Accept":"application/json","Accept-Encoding":"identity"}
    if authorization:
        headers["Authorization"]=authorization
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15),trust_env=False,
                cookie_jar=aiohttp.DummyCookieJar(),auto_decompress=False) as client:
            async with client.request(target["method"],target["url"],headers=headers,json=payload,
                                      allow_redirects=False) as response:
                if response.status in {401,403} and authorization:
                    raise SheetsMcpError("credential_rejected")
                result={"status":response.status}
                fields=json.loads(target["fields"])
                if not fields or not 200<=response.status<300 or response.status==204:
                    return result
                data=bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    data.extend(chunk)
                    if len(data)>65536:
                        raise SheetsMcpError("output_limit")
                obj=json.loads(data)
                if not isinstance(obj,dict):
                    raise ValueError
                # Only explicitly approved scalar fields may cross the bridge.
                values={k:obj[k] for k in fields if k in obj and type(obj[k]) in (str,int,float,bool,type(None))}
                if authorization:
                    private=[authorization,authorization.split(" ",1)[1]]
                    if authorization.startswith("Basic "):
                        login=aiohttp.BasicAuth.decode(authorization,encoding="utf-8")
                        private.extend([login.login,login.password])
                    if any(v and v in str(value) for v in private for value in values.values()):
                        raise SheetsMcpError("private_response")
                json.dumps(values,allow_nan=False)
                return result|{"data":values}
    except (aiohttp.ClientError,OSError,TimeoutError,ValueError,RecursionError):
        raise SheetsMcpError("http_result_unknown") from None


async def request(runtime,j,args):
    if not isinstance(args,dict) or set(args)-{"connection","json"} or not isinstance(args.get("connection"),str):
        raise SheetsMcpError("invalid_skill_arguments")
    db=runtime.db
    async with db.lock:
        target,ref,_=await authorized(db,j,args["connection"])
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
    details=encoded({"method":target["method"],"url":target["url"],"fields":json.loads(target["fields"]),
                     "credential":bool(ref),"data":payload})
    if not await gateway.approvals.request(turn,signal,{"title":"외부 API 호출 · "+j["name"],
            "details":details,"single_use":True},scope="general_other"):
        raise SheetsMcpError("tool_not_allowed")
    async with db.lock:
        fresh=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(j["job_id"],))
        if not fresh or signal.is_set():
            raise SheetsMcpError("operation_interrupted")
        await runtime.check(fresh)
        current,current_ref,secret=await authorized(db,j,args["connection"])
        if current!=target or current_ref!=ref:
            raise SheetsMcpError("tool_binding_changed")
    try:
        return await send(current,secret,payload)
    except SheetsMcpError as exc:
        if ref and exc.code=="credential_rejected":
            async with db.tx():
                await db.run("DELETE FROM tool_grants WHERE id=? AND owner_id=?",(ref,j["owner_id"]))
        raise

