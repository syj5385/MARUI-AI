"""Host-only, single-use credential prompts. Secrets never enter model or job arguments."""
import re
import time
from typing import Literal
from urllib.parse import urlsplit

import aiohttp
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from . import tool_access
from .service_tools import tool_spec
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded, uid

NAME="tool_secure_input"
SPEC=tool_spec(NAME, """List approved HTTPS authentication targets (Basic, Bearer or Digest SHA-256 via the dedicated network slot) (omit connection) or attach a native secure input
card for one exact connection ID. The user enters credentials and confirms in the trusted host after this reply.
Credentials are single-use by default. Only the user can elect to bind storage to a linked tool version. Never ask for values in chat, HTML, scripts or arguments. A prepared card is not successful authentication.
If no approved connection exists, report that an operator must register the protected HTTPS check endpoint.""",
    {"type":"object","properties":{"connection":{"type":"string","maxLength":48}},"additionalProperties":False})

class Target(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    connection:str=Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    url:str=Field(max_length=500)
    scheme:Literal["basic","bearer","digest"]
    api_path:str|None=None
    method:Literal["GET","POST","PUT","PATCH","DELETE"]="GET"
    fields:list[str]=Field(default_factory=list,max_length=16)
    authenticated:bool=True
    media:Literal["image/jpeg","image/png","video/mp4","video/webm","audio/mpeg","audio/wav","multipart/x-mixed-replace"]|None=None

    @field_validator("api_path")
    @classmethod
    def path(cls,value):
        if value is not None:
            tool_access.endpoint("https://example.invalid",value)
        return value

    @field_validator("fields")
    @classmethod
    def safe_fields(cls,items):
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}",key) or
               re.search(r"password|passwd|token|secret|authorization|cookie|api.?key",key,re.I) for key in items):
            raise ValueError("public scalar fields only")
        return items

    @field_validator("url")
    @classmethod
    def validate_url(cls,value):
        u=urlsplit(value)
        if (not value.isascii() or not value.isprintable() or " " in value or "\\" in value
                or u.scheme!="https" or not u.hostname or u.username is not None or u.password is not None
                or "?" in value or "#" in value or "%" in u.netloc or not (u.port is None or 0<u.port<=65535)):
            raise ValueError("fixed HTTPS endpoint required")
        return value

class Delivery(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,hide_input_in_errors=True)
    nonce:str=Field(pattern=r"^[a-zA-Z0-9_-]{12,90}$")
    confirm:bool
    username:SecretStr|None=None
    secret:SecretStr
    retention:Literal["once","session","permanent"]="once"
    tool_id:str|None=None
    version:str|None=None

async def catalog(db,owner):
    return await db.all("SELECT a.connection,a.scheme,a.url,a.revision,p.method,p.url AS api_url,p.auth,(SELECT mime FROM tool_media m WHERE m.owner_id=a.owner_id AND m.connection=a.connection) AS media FROM secure_targets a LEFT JOIN tool_endpoints p USING(owner_id,connection) WHERE a.owner_id=? ORDER BY a.connection",(owner,))

async def active(db,owner,sid,connection,revision=None):
    from . import tool_policy
    row=await db.one("""SELECT a.* ,s.instant FROM secure_targets a JOIN clients c USING(owner_id)
        JOIN sessions s USING(owner_id) WHERE owner_id=? AND a.connection=? AND s.session_id=? AND c.enabled
        AND (c.role='operator' OR c.general_tool_access) AND s.status IN ('idle','active')
        AND NOT s.ephemeral AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL""",
        (owner,connection,sid))
    cfg=await tool_policy.settings(db,owner)
    if (not row or (revision and row["revision"]!=revision) or not cfg["enabled"]
            or tool_policy.mode(cfg,"gateway."+NAME,"instant" if row["instant"] else "general")=="disabled"):
        raise SheetsMcpError("secure_target_unavailable")
    return row

async def prepare(db,turn,args):
    owner=turn["owner_id"]
    out=turn.get("artifact_output")
    if (out is None or turn.get("read_only_plan") or turn.get("automation_kind") or not isinstance(args,dict)
            or set(args)-{"connection"} or turn.get("ephemeral") or turn.get("marui_request_id")):
        return False,encoded({"error":"secure_input_unavailable"})
    async with db.lock:
        if not args:
            return True,encoded({"connections":await catalog(db,owner)})
        if not isinstance(args["connection"],str):
            return False,encoded({"error":"invalid_target"})
        try:
            dest=await active(db,owner,turn["session_id"],args["connection"])
        except SheetsMcpError as exc:
            return False,encoded({"error":exc.code})
    file="secure-input.marui.json"
    action={"id":"verify","label":"인증 확인","connection":dest["connection"],"revision":dest["revision"]}
    if not out.add(file,encoded({"actions":[action]}),"text"):
        return False,encoded({"error":"card_already_created_or_limit"})
    out.display[file]="medium"
    return True,encoded({"status":"awaiting_user","connection":dest["connection"]})

def authorization(dest,delivery):
    """One fixed GET. No redirects, response body, cookies, user-controlled destination or retry."""
    value=delivery.secret.get_secret_value()
    if not value or len(value)>2048 or not value.isprintable():
        raise SheetsMcpError("invalid_secure_input")
    if dest["scheme"] in ("basic","digest"):
        user=delivery.username.get_secret_value() if delivery.username else ""
        if not user or not user.isprintable() or len(user)>256 or ":" in user:
            raise SheetsMcpError("invalid_secure_input")
        if dest["scheme"]=="digest":
            return {"username":user,"password":value}
        auth=aiohttp.BasicAuth(user,value,encoding="utf-8").encode()
    else:
        if delivery.username is not None or not re.fullmatch(r"[a-zA-Z0-9._~+/=-]+",value):
            raise SheetsMcpError("invalid_secure_input")
        auth="Bearer "+value
    return auth


async def check(dest,delivery,runtime):
    auth=authorization(dest,delivery)
    try:
        result=await runtime.api("POST","/network/probe",{"url":dest["url"],"authorization":auth})
        if result.get("error")=="credential_rejected":
            return "denied"
        status=result.get("status")
        if status=="busy":
            return "busy"
        return "accepted" if type(status)==int and 200<=status<300 else "unknown"
    except (aiohttp.ClientError,TimeoutError,OSError,ValueError,AttributeError):
        return "unknown"

async def challenge(db,owner,sid,turn,pos,action):
    async with db.tx():
        row=await active(db,owner,sid,action.connection,action.revision)
        nonce=uid("once")
        now=time.time()
        await db.run("DELETE FROM secure_challenges WHERE expires<=?",(now,))
        await db.run("INSERT OR REPLACE INTO secure_challenges VALUES (?,?,?,?,?,?,?)",
                     (owner,turn,pos,action.revision,digest(nonce),now+120,now))
        return {"nonce":nonce,"scheme":row["scheme"],"url":row["url"],"connection":row["connection"],
                "grant":await tool_access.options(db,owner,sid,action.connection)}

async def deliver(db,owner,sid,turn,pos,action,body):
    if not body.confirm:
        raise SheetsMcpError("secure_confirmation_required")
    async with db.tx():
        row=await active(db,owner,sid,action.connection,action.revision)
        if not await db.run("""DELETE FROM secure_challenges WHERE owner_id=? AND turn_id=? AND position=?
                AND revision=? AND token=? AND expires>?""",(owner,turn,pos,action.revision,digest(body.nonce),time.time())):
            raise SheetsMcpError("secure_input_expired")
        await db.run("""INSERT OR REPLACE INTO secure_outcomes VALUES(?,?,?,?,?,?)""",
                     (owner,turn,pos,action.revision,digest(body.nonce),"unknown"))
    result=await check(row,body,db.tool_runtime)
    async with db.tx():
        await active(db,owner,sid,action.connection,action.revision)
        if result=="accepted" and body.retention!="once":
            await tool_access.store(db,owner,sid,row,body)
        await db.run("""UPDATE secure_outcomes SET outcome=? WHERE owner_id=? AND turn_id=? AND position=? AND token=?""",
                     (result,owner,turn,pos,digest(body.nonce)))
    return {"outcome":result}
