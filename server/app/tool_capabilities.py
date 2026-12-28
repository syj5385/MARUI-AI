"""Reviewed SDK contracts. A request can never grant itself permission or install code."""
import asyncio
import json
import re
import time
from .store import uid
from .sheets_mcp_client import SheetsMcpError

from .tool_sqlite import OPS as SQLITE
SDK = {
    "gateway.network":"Direct outbound LAN/Internet access on any available Tool Runner. No protocol or destination filter. operation('gateway.network') -> {live:true}, mock {live:false} offline. For credentials declare secret_fields and target_field. General: binding=attachment or session for temporary fields, tool for permanent accounts. Read only declared fields locally using operation('gateway.secret',field=id)['value']. For video, check requests.tool_modules for av and PIL. Keep authentication and decoding in the tool, never log private URLs.",
    "gateway.preview":"content as Base64 JPEG, up to 60 fps in a live viewer. No model delivery.",
    "gateway.ai.infer": "Uses the configured auxiliary model, defaulting to the session model. Chat: text -> text, 5 calls per execution, 300s per call. No secrets. Service: once, automatic for scheduled execution, otherwise with approval.",
    "gateway.runtime": "no arguments -> limits and declared SDK operations",
    "gateway.progress": "current, optional title/next/completed/total -> published",
    "gateway.confirm": "question up to 1000 characters, optional choices (distinct strings) and optional fields [{id,label}], returns choice and inputs or approved, timeout 90s. Scheduled jobs auto-approve a bare question and reject interactive fields or choices. Use secure input for passwords.",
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
SDK.update({k:v+". Scope defaults to session. tool shares across sessions. In chat, key shares across all tools of the same key. No secrets." for k,v in STATE.items()})
FILES = {
    "gateway.file.input":"name (optional zero-based index among current attachments for duplicate names outside secure flows) -> current request attachment preview or metadata. Includes the original "
                         "request for the linked tool on secure resume, or one explicitly selected and approved "
                         "upload on a later retry in this chat. Temporary attachment credentials restrict reads to that upload even on resume. For original text, code, archive, document (including encrypted Excel) or audio in this request, "
                         "name and byte offset=0 -> original bytes (base64, still encrypted for protected workbooks), bytes, next_offset. "
                         "Decode each chunk and follow next_offset until null. No plaintext or password. "
                         "For local passwords use binding=attachment without gateway.network. Use secure input for a known password, never return file bytes or secrets to the model.",
    "gateway.file.list":"path, offset -> files with path and token",
    "gateway.file.read":"path, token -> content in base64",
    "gateway.file.write":"path, text, token required for overwriting",
    "gateway.file.info":"path, token -> file metadata",
    "gateway.file.copy":"path, token, target -> copy without overwriting",
    "gateway.file.move":"path, token, target -> move without overwriting",
    "gateway.file.delete":"path, token -> move to trash only",
    "gateway.file.attach":"path, token -> stage regular workspace file (printable basename up to 180 characters, no leading dot or .marui.json). Check returned file for numbered duplicates.",
    "gateway.card":"name, actions [{id,label,tool_id,version,inputs:[{id,label,kind}]}] -> interactive attachment. attached=true confirms staging only. Chat already displays a final Markdown card. Use a dedicated card only when useful and never duplicate it. Let chat confirm display. Never repeat writes to refresh. Supports html, inline, stream and actions targeting Python, tool_id+version, or service_id+message. Keep controls responsive. Inherit the card font, use rem/em and preserve input on marui-theme-change. Chat applies the user-selected maximum width and fits a single data-marui-content visual block. Keep all controls in a separate sibling data-marui-controls block at normal size. Each expandable preview has its own full screen and back controls. The Markdown answer stays inline. Use natural height without internal scrolling. Chat draws the outer frame. Never imitate the credential card or collect passwords.",
}
SDK.update(FILES)
SDK.update(SQLITE)
GENERAL=GENERAL.union(STATE,FILES,SQLITE,{"gateway.ai.infer"})
SERVICE=GENERAL.difference(FILES,SQLITE)



async def infer(bound, arguments):
    from . import auxiliary
    from .backend import BackendError
    gateway = getattr(bound.bridge,"gateway",None)
    turn = bound.bridge.turn
    text = arguments.get("text")
    if isinstance(bound, GeneralOperations):
        from .job_operations import infer as chat_infer
        return await chat_infer(gateway.db.tool_runtime,dict(turn,job_id=bound.call_id),arguments)
    if (not gateway or bound.inferred or set(arguments)!={"text"} or not isinstance(text,str)
            or not text.strip() or len(text.encode())>4096):
        raise SheetsMcpError("inference_unavailable")
    signal = gateway.cancel_signals.get(turn["turn_id"])
    if not signal or signal.is_set():
        raise SheetsMcpError("operation_interrupted")
    bound.inferred = True
    request={"scheduled_operation":True,"title":"도구에서 별도 AI 추론 요청","details":text,"single_use":True}
    if not await gateway.approvals.request(turn,signal,request,scope="general_other"):
        raise SheetsMcpError("skill_operation_denied")
    owner, channel = await bound.inference_scope()
    if signal.is_set():
        raise SheetsMcpError("skill_operation_denied")
    ok=False
    started=time.monotonic()
    try:
        async with asyncio.timeout(30):
            answer=await auxiliary.auxiliary(gateway,{**turn,"bounded_inference":True},text,instructions=(
                "Process the supplied text only. No tools, delegation or further inference. "
                "Answer within 500 tokens. Do not claim external actions.\n"))
        if len(answer.encode())>2048 or auxiliary.estimate(answer)>500 or signal.is_set():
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
        self.approved_attachment=None
        self.temporary_card=None
        self.permissions=frozenset(operations)
        self.bridge=self
        self.inferred=False
        self.call_id=uid("aux")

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

PRIVATE = re.compile(r"(?i)://|(?:password|token|key|secret|비밀번호|암호)\s*[:=]|bearer\s|[\w-]{40,}|@")

def direct(operations):
    return "gateway.network" in operations

def network_mode(operations, *, service=False):
    if {"gateway.http","gateway.media"}.intersection(operations):
        raise SheetsMcpError("retired_transport")
    if not service:
        return "direct" if direct(operations) else False
    if direct(operations):
        # The same process has sockets. Never mix in privileged bridges or replayable relays.
        local = {"gateway.network", "gateway.runtime", "gateway.progress", "gateway.attachment", "gateway.preview"}
        if any(op not in local for op in operations):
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
    if name=="gateway.confirm" and isinstance(bound,GeneralOperations):
        raise SheetsMcpError("tool_job_required")
    if name=="gateway.confirm" and set(args)=={"question"}:
        text=args["question"]
        if isinstance(text,str) and text.isprintable() and 1<=len(text)<=180 and not PRIVATE.search(text):
            accepted=await gateway.approvals.request(b.turn,signal,
                {"title":"도구 확인 요청","scheduled_operation":True,"single_use":True,"details":text},scope="general_other")
            service=await bound.active_service()
            if not service or signal.is_set():
                raise SheetsMcpError("operation_interrupted")
            return {"approved":bool(accepted and bound.scope[2] in json.loads(service["skill_ids"]))}
    raise SheetsMcpError("invalid_skill_arguments")
