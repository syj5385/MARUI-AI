"""Reviewed SDK contracts. A request can never grant itself permission or install code."""
import asyncio
import json
import re
import time
from .store import uid
from .sheets_mcp_client import SheetsMcpError

ADAPTERS = {}
SDK = {
    "gateway.network":"Direct outbound LAN/Internet access in the single network slot. No protocol or destination filter. operation('gateway.network') -> {live:true}, mock {live:false} offline. For credentials declare secret_fields and target_field. Read only declared fields locally using operation('gateway.secret',field=id)['value']. For video, check requests.tool_modules for av and PIL. Keep authentication and decoding in the tool, never log private URLs.",
    "gateway.preview":"General/Instant direct jobs can repeatedly publish JPEGs (content as base64, <=192 KiB each). Ordinary previews last 15s. For approved stream cards declare only gateway.network and gateway.preview, check job.get('preview_card'), limit to 3 fps, <=100 KiB each, <=300s or tool timeout. Never return frames to the model.",
    "gateway.ai.infer": "text -> text, separate foreground approval, once per run, 4096 input bytes, 30 seconds, 500 output tokens. No secrets.",
    "gateway.runtime": "no arguments -> limits and declared SDK operations",
    "gateway.progress": "current, optional title/next/completed/total -> published",
    "gateway.confirm": "question -> approved, one decision in the current turn",
    "gateway.attachment": "name, content, optional encoding/purpose -> validated attachment for _attachments",
}
GENERAL = frozenset({"gateway.network","gateway.preview","gateway.runtime","gateway.confirm","gateway.progress","gateway.attachment"})

STATE = {
    "gateway.state.get":"key, optional revision -> revision,value",
    "gateway.state.put":"key, revision (0 on create), value object -> revision",
    "gateway.state.delete":"key, revision -> revision,deleted. Retains history.",
    "gateway.state.list":"optional offset -> items (keys and revisions)",
    "gateway.state.search":"query, optional offset -> matching keys",
    "gateway.state.history":"key -> six latest revision numbers including deletion",
}
SDK.update({k:v+". Scope defaults to session, tool explicitly shares within this tool and key. No secrets." for k,v in STATE.items()})
FILES = {
    "gateway.file.input":"name -> current request attachment (64,000 JSON bytes max, large text/ZIP preview only, approval required)",
    "gateway.file.list":"path, offset -> files with path and token",
    "gateway.file.read":"path, token -> content in base64",
    "gateway.file.write":"path, text, token required for overwriting",
    "gateway.file.info":"path, token -> file metadata",
    "gateway.file.copy":"path, token, target -> copy without overwriting",
    "gateway.file.move":"path, token, target -> move without overwriting",
    "gateway.file.delete":"path, token -> move to trash only",
    "gateway.file.attach":"path, token -> attach to current response",
    "gateway.card":"name, actions [{id,label,tool_id,version,inputs:[{id,label,kind}]}] -> interactive attachment. Only linked independent scripts.",
}
SDK.update({k:v+" General or Instant only. Confirm with user." for k,v in FILES.items()})
GENERAL=GENERAL.union(STATE,FILES,{"gateway.ai.infer"})


async def infer(bound, arguments):
    from . import instant
    from .backend import BackendError
    gateway = getattr(bound.bridge,"gateway",None)
    turn = bound.bridge.turn
    text = arguments.get("text")
    if (not gateway or bound.inferred or set(arguments)!={"text"} or not isinstance(text,str)
            or not text.strip() or len(text.encode())>4096):
        raise SheetsMcpError("inference_unavailable")
    signal = gateway.cancel_signals.get(turn["turn_id"])
    if not signal or signal.is_set():
        raise SheetsMcpError("operation_interrupted")
    bound.inferred = True
    request={"title":"도구에서 별도 AI 추론 요청","details":text,"single_use":True}
    if not await gateway.approvals.request(turn,signal,request,scope="general_other"):
        raise SheetsMcpError("skill_operation_denied")
    owner, channel = await bound.inference_scope()
    if signal.is_set():
        raise SheetsMcpError("skill_operation_denied")
    ok=False
    started=time.monotonic()
    try:
        async with asyncio.timeout(30):
            answer=await instant.auxiliary(gateway,{**turn,"bounded_inference":True},text,instructions=(
                "Process the supplied text only. No tools, delegation or further inference. "
                "Answer within 500 tokens. Do not claim external actions.\n"))
        if len(answer.encode())>2048 or instant.estimate(answer)>500 or signal.is_set():
            raise SheetsMcpError("inference_limit")
        ok=True
        return {"text":answer}
    except (BackendError,TimeoutError) as exc:
        raise SheetsMcpError("inference_unavailable") from exc
    finally:
        from . import tool_policy
        await tool_policy.record(bound.bridge.db,owner,"gateway.ai.infer","1",
                                 channel,ok,started,bound.bridge.turn["turn_id"])


class GeneralOperations:
    """Live, foreground-only SDK. A general session cannot bind service state or connectors."""
    def __init__(self,gateway,turn,operations):
        self.gateway,self.turn,self.db=gateway,turn,gateway.db
        self.permissions=frozenset(operations)
        self.bridge=self
        self.inferred=False

    async def inference_scope(self):
        from .tool_development import access
        async with self.db.lock:
            _, channel, linked = await access(self.db,self.turn)
            if linked is not None:
                raise SheetsMcpError("skill_operation_denied")
            return self.turn["owner_id"],channel

    async def __call__(self,name,args):
        if not isinstance(name,str) or name not in self.permissions or name not in GENERAL or not isinstance(args,dict):
            raise SheetsMcpError("skill_operation_denied")
        async with self.db.lock:
            from .tool_development import access
            _,_,linked=await access(self.db,self.turn)
            if linked is not None:
                raise SheetsMcpError("skill_operation_denied")
        if name=="gateway.ai.infer":
            return await infer(self,args)
        return await operation(self,name,args)

PATH = "/v1/tool-library/requests"
NAME = re.compile(r"gateway\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,3}")
PRIVATE = re.compile(r"(?i)://|(?:password|token|key|secret|비밀번호|암호)\s*[:=]|bearer\s|[\w-]{40,}|@")

def direct(operations):
    return any(op == "gateway.network" or ADAPTERS.get(op, {}).get("transport") == "direct"
               for op in operations)


def network_mode(operations):
    if {"gateway.http","gateway.media"}.intersection(operations):
        raise SheetsMcpError("retired_transport")
    if direct(operations):
        # The same process has sockets. Never mix in privileged bridges or replayable relays.
        local = {"gateway.network", "gateway.runtime", "gateway.progress", "gateway.attachment", "gateway.preview"}
        if any(op not in local and ADAPTERS.get(op, {}).get("transport") not in {"none", "direct"}
               for op in operations):
            exc=SheetsMcpError("skill_operation_denied")
            exc.detail={"reason":"incompatible_direct_operations",
                        "hint":"Keep privileged operations separate from direct networking.",
                        "allowed_builtins":sorted(local)}
            raise exc
        return "direct"
    if "gateway.preview" in operations:
        exc=SheetsMcpError("skill_operation_denied")
        exc.detail={"reason":"preview_requires_direct","hint":"Declare gateway.network with an offline mock for direct preview."}
        raise exc
    return False


def missing(operations):
    return sorted({op for op in operations if op.startswith("gateway.") and op not in SDK})

async def submit(db,owner,session,channel,args,source):
    from . import extension_flow
    op=args.get("capability","")
    if op in ("gateway.http","gateway.media","gateway.secret"):raise SheetsMcpError("skill_operation_denied")
    purpose=args.get("reason","").strip()
    name=args.get("name","")
    if (not NAME.fullmatch(op) or len(op)>90 or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",name)
            or not 5<=len(purpose)<=350 or not purpose.isprintable() or PRIVATE.search(purpose)):
        raise SheetsMcpError("invalid_capability_request")
    if channel.startswith("service:") and op in FILES:
        raise SheetsMcpError("general_operation_required")
    if op in SDK and not channel.startswith("service:") and op not in GENERAL:
        raise SheetsMcpError("service_operation_required")
    if op in SDK:
        return {"status":"available","contract":SDK[op]}
    old=await db.one("""SELECT id,status FROM tool_extension_requests WHERE owner_id=? AND session_id=?
        AND channel=? AND tool_name=? AND capability=? AND status IN ('pending','reviewed')""",
        (owner,session,channel,name,op))
    if old:
        if old["status"]=="reviewed" and not await extension_flow.get(db,old["id"]):
            await db.run("UPDATE tool_extension_requests SET status='pending' WHERE id=?",(old["id"],))
            old["status"]="pending"
        if old["status"]=="pending" or await extension_flow.get(db,old["id"]):
            workflow=await extension_flow.attach(db,old["id"],source)
            return dict(old,stage=workflow["state"],card_turn=workflow["card_turn"])
        return old
    if await db.one("SELECT 1 FROM tool_extension_requests WHERE owner_id=? AND status='pending' LIMIT 1 OFFSET 31",(owner,)):
        raise SheetsMcpError("request_limit")
    rid=uid("ext")
    await db.run("""INSERT INTO tool_extension_requests
        (id,owner_id,session_id,channel,tool_name,capability,reason,status,created)
        VALUES(?,?,?,?,?,?,?,'pending',?)""",(rid,owner,session,channel,name,op,purpose,time.time()))
    workflow=await extension_flow.attach(db,rid,source)
    return {"id":rid,"status":"pending","stage":workflow["state"],"card_turn":workflow["card_turn"]}

async def listing(db,owner=None,session=None):
    rows=await db.all("""SELECT id,channel,tool_name,capability,reason,status,created,
        (SELECT state FROM extension_workflows WHERE request_id=tool_extension_requests.id) AS stage,
        (SELECT code FROM extension_failures WHERE request_id=tool_extension_requests.id
         ORDER BY revision DESC LIMIT 1) AS last_failure_code,
        (SELECT detail FROM extension_failures WHERE request_id=tool_extension_requests.id
         ORDER BY revision DESC LIMIT 1) AS last_failure_detail
        FROM tool_extension_requests WHERE (? IS NULL OR owner_id=?) AND (? IS NULL OR session_id=?)
        ORDER BY created DESC LIMIT 100""",(owner,owner,session,session))
    from .extension_flow import STATES
    return [dict(r,stage_label=STATES.get(r["stage"]),available=r["capability"] in (SDK.keys()-FILES.keys() if r["channel"].startswith("service:") else GENERAL)) for r in rows]

async def operation(bound,name,args):
    from . import task_progress,tool_runtime
    b=bound.bridge
    if name=="gateway.runtime" and not args:
        return {"network":direct(bound.permissions),"memory_mib":256,"tmp_mib":32,
                "operations":sorted(bound.permissions.intersection(SDK))}
    if name=="gateway.attachment":
        tool_runtime.attachments({"_attachments":[args]})
        return {"attachment":args}
    gateway=getattr(b,"gateway",None)
    signal=gateway.cancel_signals.get(b.turn["turn_id"]) if gateway else None
    if not signal or signal.is_set():
        raise SheetsMcpError("operation_interrupted")
    if name=="gateway.progress":
        ok,_=await task_progress.publish(b.db,b.turn,signal,args)
        return {"published":ok}
    if name=="gateway.confirm" and set(args)=={"question"}:
        text=args["question"]
        if isinstance(text,str) and text.isprintable() and 1<=len(text)<=180 and not PRIVATE.search(text):
            accepted=await gateway.approvals.request(b.turn,signal,
                {"title":"도구 확인 요청","single_use":True,"details":text},scope="general_other")
            if isinstance(bound,GeneralOperations):
                async with b.db.lock:
                    from .tool_development import access
                    _,_,linked=await access(b.db,b.turn)
                return {"approved":bool(accepted and linked is None and not signal.is_set())}
            service=await bound.active_service()
            if not service or signal.is_set():
                raise SheetsMcpError("operation_interrupted")
            return {"approved":bool(accepted and bound.scope[2] in json.loads(service["skill_ids"]))}
    raise SheetsMcpError("invalid_skill_arguments")
