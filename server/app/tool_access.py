"""Turn-scoped direct tool frames, never persisted or returned to the model."""
import json
import time
from .network_worker import jpeg
from .sheets_mcp_client import SheetsMcpError


def publish(runtime,job,arguments):
    if job["channel"] not in ("general","instant"):
        raise SheetsMcpError("skill_operation_denied")
    key=job["owner_id"],job["session_id"],job["turn_id"]
    jid=job["job_id"]
    now=time.monotonic()
    active=runtime.live_media.get(key)
    deadline=float("inf")
    if active and active[0]!=jid:
        raise SheetsMcpError("media_unavailable")
    runtime.live_media[key]=(jid,deadline,jpeg(arguments),now)
    return {"published":True}


async def frame(runtime,owner,sid,tid):
    key=owner,sid,tid
    current=getattr(runtime,"live_media",{}).get(key)
    if current and time.monotonic()<current[1]:
        jid,_,content,_=current
        if jid in getattr(runtime,'viewers',{}):
            return {'active':False}
        async with runtime.db.lock:
            job=await runtime.db.one("""SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=?
                AND turn_id=? AND job_id=? AND finished IS NULL AND cancel=0""",(*key,jid))
            if job:
                try:
                    await runtime.check(job)
                    return {"active":True,"frame":content,"job":jid}
                except SheetsMcpError:
                    pass
    return {"active":False}


STREAM_ERRORS = {"invalid_target", "invalid_path", "decoder_unavailable", "authentication_failed",
                 "stream_unavailable", "no_video", "no_frame", "decode_failed", "frame_too_large",
                 "credential_unavailable", "media_unavailable", "timeout"}


async def review(db, owner, channel, item, args, *, temporary=False):
    """Caller holds the lock. Resolve the actual script and account, never a model-supplied grant."""
    from . import execution_approval, tool_policy, tool_schema, vault, tool_history
    from .approvals import instruction_decision

    ops = item.entry.get("operations", [])
    if (channel not in tool_policy.CHAT_CHANNELS or "gateway.preview" not in ops
            or not tool_schema.matches(args, item.entry["input_schema"])):
        raise SheetsMcpError("invalid_preview_action")
    cfg = await tool_policy.settings(db, owner)
    if (not temporary and channel not in tool_policy.rule(cfg,item.tool_id)["links"]) or tool_policy.mode(cfg,item.tool_id,channel)=="disabled":
        raise SheetsMcpError("tool_not_allowed")
    client = await db.one("""SELECT general_tool_approval_mode AS mode FROM clients WHERE owner_id=?
        AND enabled AND runner_enabled AND (role='operator' OR general_tool_access)""", (owner,))
    if not client:
        raise SheetsMcpError("tool_not_allowed")
    spec = execution_approval.descriptor(item.tool_id,item.version,item.name,ops,not temporary)
    state = await execution_approval.state(db,owner,spec,client["mode"])
    if "conditional" in (client["mode"],state["mode"]):
        policy = instruction_decision(await db.workspace_permissions(owner),
                                      {"kind":"isolated_tool","rawInput":{"path":"/"+item.name}})
        if policy=="deny":
            raise SheetsMcpError("approval_policy_denied")
        if state["mode"]=="conditional" and policy=="allow":
            state["mode"]="auto"
    auth = await vault.resolve(db,owner,item,args,channel)
    proof = auth and auth["proof"]
    # Playback reuses the same grant as a chat invocation.
    return {"name":item.name, "version":item.version, "arguments":args,
            "account":auth and auth["alias"], "seconds":tool_policy.rule(cfg,item.tool_id)["timeout"],
            "confirm": bool(state["mode"]!="auto" or auth and auth["ask"]), "operations":ops,
            "stamp":tool_history.fingerprint([owner,channel,state,args,proof,cfg["revision"]]), "proof":proof}


async def player_frame(runtime,owner,sid,tid,jid):
    from . import vault
    key=owner,sid,tid
    async with runtime.db.lock:
        job=await runtime.db.one("""SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=?
            AND turn_id=? AND job_id=? AND request_id LIKE 'live:%'""",(*key,jid))
        if not job:
            return {"status":"unavailable"}
        if job["finished"] or job["cancel"]:
            return {"status":"cancelled" if job["cancel"] else job["status"], "error":job["error"]}
        if runtime.viewers.get(jid,0)<=time.monotonic():
            return {"status":"cancelled"}
        try:
            item=await runtime.check(job)
            if vault.fields(item):
                args=json.loads(runtime.db.key_cipher.decrypt(job["payload"]))
                await vault.check_job(runtime.db,job,item,args)
        except SheetsMcpError as exc:
            runtime.viewers[jid]=0
            return {"status":"failed","error":exc.code}
        runtime.viewers[jid]=time.monotonic()+10
    if getattr(runtime,"http",None):
        latest=await runtime.api("GET","/jobs/"+jid+"/frame")
        if latest.get("frame"):
            return {"status":"playing","frame":latest["frame"]}
    current=runtime.live_media.get(key)
    if current and current[0]==jid:
        return {"status":"playing","frame":current[2]}
    return {"status":job["status"]}
