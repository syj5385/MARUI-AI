"""Offline-only recovery for a failed foreground SDK job. Never issue a second live call."""
import asyncio
import copy
from . import (approvals, session_skills, session_tools, skill_edits, skill_files, skill_history,
               tool_history, tool_policy, tool_schema, tool_testing, vault)
from .sheets_mcp_client import SheetsMcpError


def require(ok):
    if not ok:
        raise SheetsMcpError("tool_binding_changed")


async def recover(runtime,job,arguments,error):
    from . import tool_development as dev
    if (error not in ("script_exception","invalid_skill_response") or not job["bridge"]
            or not job.get("turn_id") or job.get("background") or not getattr(runtime,"gateway",None)
            or job["request_id"].startswith(("scheduled:","live:","card:"))):
        return None
    db=runtime.db
    owner,sid,tid=job["owner_id"],job["session_id"],job["tool_id"]
    channel=job["channel"]
    chat=channel in tool_policy.CHAT_CHANNELS
    turn=dict(owner_id=owner,session_id=sid,turn_id=job["turn_id"],backend=job["backend"])
    if not chat:
        turn["managed_service_id"]=channel.removeprefix("service:")
    signal=getattr(runtime.gateway,"cancel_signals",{}).get(job["turn_id"],asyncio.Event())
    flow=dev.Development(runtime.gateway,turn,signal)

    async def snapshot():
        # Caller holds the store lock. Check the current activation, never repair a historical pin.
        current=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(job["job_id"],))
        require(current and not signal.is_set() and not current["cancel"])
        await runtime.check(current,arguments,bound_version=False)
        config,ch,linked=await dev.access(db,turn)
        require(ch==channel and config["retries"] and not tool_policy.rule(config,tid)["protected"]
                and tool_policy.mode(config,"gateway.tool_develop",ch)!="disabled")
        require(not await approvals.scheduled_turn(db,owner,job["turn_id"]))
        require(not await db.one("""SELECT 1 FROM tool_jobs WHERE owner_id=? AND tool_id=?
            AND job_id<>? AND finished IS NULL""",(owner,tid,job["job_id"])))
        catalog=await skill_files.load(db,owner)
        item=tool_history.target(owner,catalog,tid)
        local=item is None
        if local:
            item=await flow.session_target(dict(tool_id=tid,version=job["version"]),config,ch)
            require(item and await db.one("""SELECT 1 FROM session_tool_history WHERE session_id=?
                AND name=? AND version=? AND reason IN ('build','repair')""",(sid,item.name,item.version)))
        else:
            require(await dev.author(db,owner,item)=="ai" and
                    await skill_history.origin(db,owner,item.skill["id"])=="tool")
            require(skill_edits.linked(config,ch,item) if chat else item.skill["id"] in linked)
        require(item.version==job["version"] and item.entry.get("operations") and item.entry.get("tests")
                and not item.shared and len(item.manifest)==1 and not item.entry.get("includes"))
        if chat:
            _,_,root,_=await skill_edits.context(flow)
            require(not await skill_edits.shared(db,owner,item.skill["id"]))
            require(not await db.one("SELECT 1 FROM skill_denials WHERE root=? AND skill_id=?",(root,item.skill["id"])))
        if vault.fields(item):
            await vault.check_job(db,current,item,arguments)
        state=await skill_edits.session_state(db,sid,item.skill) if local else None
        return item,catalog,local,(catalog["revision"],config["revision"],config["retries"],state,
                                   tool_history.fingerprint(item.skill),local)

    async with db.lock:
        original,catalog,local,stamp=await snapshot()
        row=await db.one("SELECT model,reasoning_effort FROM sessions WHERE session_id=?",(sid,))
        turn.update(row)

    async def guard():
        require((await snapshot())[-1]==stamp)

    # Generate inputs from declared schema, never from actual job values or SDK responses.
    schema=original.entry["input_schema"]
    probe=tool_testing.sample(schema)
    if not tool_schema.matches(probe,schema):
        probe=None
    candidate=copy.deepcopy(original)
    attempts=stamp[2]
    check={"source":0}
    status="interrupted"
    try:
        recovery=await dev.validate_candidate(runtime.gateway,turn,candidate,attempts,
                                              check=check,probe=probe,guard=guard)
        if not recovery:
            status="not_reproduced"
            return None
        require(candidate.version!=original.version and candidate.entry==original.entry)
        rebuilt=tool_history.target(owner,{"skills":[candidate.skill]},tid)
        require(rebuilt and rebuilt.version==candidate.version)
        async with db.tx():
            await guard()
            if local and chat:
                await session_skills.save(db,owner,sid,channel,candidate.skill,"repair",original.skill)
                await vault.expire_reactivated(db,owner,candidate)
            elif local:
                await session_tools.replace(flow,candidate,dict(action="repair",tool_id=tid,version=original.version),
                                            await tool_policy.settings(db,owner),channel,stamp[3][1][candidate.name],
                                            completed_job=job["job_id"])
            else:
                catalog["skills"]=[candidate.skill if s["id"]==candidate.skill["id"] else s
                                   for s in catalog["skills"]]
                await dev.publish(db,owner,catalog,candidate,"repair")
            await db.run("DELETE FROM service_response_cache WHERE owner_id=?",(owner,))
        status="verified"
        return "sdk_repair"
    except SheetsMcpError as exc:
        status=(getattr(exc,"detail",None) or {}).get("repair",{}).get("status","interrupted")
        raise
    finally:
        async with db.tx():
            if await db.one("SELECT 1 FROM turns WHERE turn_id=? AND status='running'",(job["turn_id"],)):
                label={"not_reproduced":"합성 시험에서 재현되지 않음","verified":"수정본 검증 및 저장 완료",
                       "exhausted":"수정 한도 도달","timeout":"수정 시간 초과"}.get(status,"수정 중단")
                message=f"‘{original.name}’ 실행 오류 · 자동 수정 {check['source']}/{attempts}회 · {label} · 실제 작업 재실행 없음"
                await db.event(turn,"tool.sdk_recovery",status=status,error=error,attempts=check["source"],limit=attempts,replayed=False)
                await db.notice(turn,"library_edit:"+message)
                await db.event(turn,"tool.library_notice",message=message)
