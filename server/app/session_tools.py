"""Versioned, conversation-local tools. Callers hold the store lock unless noted."""
import base64
import json
import time

from . import skill_storage, skill_import, tool_history, tool_testing
from .sheets_mcp_client import SheetsMcpError
from .store import encoded, utc

MANAGEMENT = ("diagnose", "diagnosis", "history", "usage", "export", "configure", "archive")
ACTIONS = ("source", "repair", "run", *MANAGEMENT, "restore", "promote")


async def settings(db, sid, name):
    return await db.one("SELECT * FROM session_tool_settings WHERE session_id=? AND name=?",
                        (sid, name)) or {"mode":"on_demand", "revision":0, "diagnosis":None}


async def check_idle(db, owner, tid):
    from .tool_runtime import ACTIVE
    if await db.one(f"""SELECT 1 FROM tool_jobs WHERE owner_id=? AND tool_id=?
            AND status IN ({','.join('?' for _ in ACTIVE)})""", (owner, tid, *ACTIVE)):
        raise SheetsMcpError("tool_in_use")


async def record(db, sid, item, reason):
    await db.run("""INSERT INTO session_tool_history(session_id,name,version,skill,changed_at,reason)
                    VALUES(?,?,?,?,?,?)""", (sid,item.name,item.version,encoded(item.skill),time.time(),reason))


async def previous(db, owner, sid, item, version):
    if version == item.version:
        raise SheetsMcpError("tool_restore_current")
    row = await db.one("""SELECT coalesce(v.body,h.skill) skill FROM session_tool_history h
        LEFT JOIN session_skill_versions v ON v.session_id=h.session_id AND v.skill_id=json_extract(h.skill,'$.id')
        AND v.revision=json_extract(h.skill,'$.revision')
        WHERE h.session_id=? AND h.name=? AND h.version=? ORDER BY h.sequence DESC LIMIT 1""",
        (sid,item.name,version))
    old = row and tool_history.target(owner, {"skills":[await skill_storage.unpack(db,owner,row["skill"],session=sid)]}, item.tool_id)
    if not old or old.version != version:
        raise SheetsMcpError("tool_restore_not_found")
    return old


async def replace(flow, item, args, config, channel, revision, *, completed_job=None):
    """Compare again after approvals and tests. Change both lookup and execution in one transaction."""
    db, sid = flow.db, flow.turn["session_id"]
    saved = await flow.session_target(args, config, channel)
    if (not saved or saved.tool_id != item.tool_id or saved.name != item.name or
            (await settings(db,sid,item.name))["revision"] != revision):
        raise SheetsMcpError("tool_binding_changed")
    # General and Instant use the package editor even for a single entry.
    if not channel.startswith("service:"):
        raise SheetsMcpError("tool_session_mismatch")
    if completed_job is None:
        await check_idle(db, flow.owner, item.tool_id)
    elif await db.one("""SELECT 1 FROM tool_jobs WHERE owner_id=? AND tool_id=? AND finished IS NULL
            AND job_id<>?""",(flow.owner,item.tool_id,completed_job)):
        raise SheetsMcpError("tool_in_use")
    if saved.version != item.version:
        if not await db.one("SELECT 1 FROM session_tool_history WHERE session_id=? AND name=?", (sid,item.name)):
            await record(db,sid,saved,"baseline")
        await record(db,sid,item,args["action"])
        await db.run("UPDATE session_tools SET skill=? WHERE session_id=? AND channel=? AND name=?",
                     (encoded(item.skill),sid,channel,item.name))
        await db.run("""INSERT INTO session_tool_settings(session_id,name,revision) VALUES(?,?,1)
            ON CONFLICT(session_id,name) DO UPDATE SET revision=revision+1,diagnosis=NULL""",(sid,item.name))
        await db.run("DELETE FROM temporary_scripts WHERE session_id=? AND tool_id=?", (sid,item.tool_id))
        await db.run("INSERT INTO temporary_scripts VALUES(?,?,?,?)",(sid,item.tool_id,item.version,encoded(item.skill)))
        await db.run("UPDATE vault_links SET stamp='' WHERE owner_id=? AND tool_id=?", (flow.owner,item.tool_id))
        await db.run("DELETE FROM service_response_cache WHERE owner_id=?", (flow.owner,))
    return bool(await db.one("SELECT 1 FROM vault_links WHERE owner_id=? AND tool_id=?",
                             (flow.owner,item.tool_id)))


async def manage(flow, args):
    from .tool_development import access
    from . import skill_outcomes
    db, owner, sid = flow.db, flow.owner, flow.turn["session_id"]
    action = args["action"]
    async with db.tx():
        cfg,ch,_ = await access(db,flow.turn)
        item = await flow.session_target(args,cfg,ch)
        if not item:
            return None
        tid = item.tool_id
        state = await settings(db,sid,item.name)
        result = dict(scope="session",tool_id=tid,version=item.version,executed=False)
        if action == "history":
            rows = await db.all("""SELECT sequence,version,reason,changed_at FROM session_tool_history
                WHERE session_id=? AND name=? ORDER BY sequence DESC""",(sid,item.name))
            for row in rows:
                row["changed_at"] = utc(row["changed_at"])
                row["blocked"] = "current" if row["version"] == item.version else None
            return dict(result,current=item.version,items=rows or [
                dict(version=item.version,reason="baseline",blocked="current")])
        if action == "usage":
            stats = await db.one("SELECT calls,successes,elapsed,last_used FROM tool_counts WHERE owner_id=? AND tool_id=?",
                                 (owner,tid))
            size = await db.one("SELECT COALESCE(SUM(length(body)),0) bytes FROM tool_records WHERE owner_id=? AND tool_id=?",
                                (owner,tid))
            return dict(result, statistics=stats, state_bytes=size["bytes"], mode=state["mode"])
        if action == "export":
            slug,data = skill_import.export(owner,item.skill,tid)
            out = flow.turn.get("artifact_output")
            if not out or not out.add(slug+".zip",base64.b64encode(data).decode(),"base64"):
                raise SheetsMcpError("attachment_unavailable")
            return dict(result,attachment=slug+".zip")
        if action in ("configure","archive"):
            await check_idle(db,owner,tid)
            mode = "disabled" if action=="archive" else args["mode"]
            if mode=="inherit":
                mode="on_demand"
            await db.run("""INSERT INTO session_tool_settings(session_id,name,mode,revision) VALUES(?,?,?,1)
                ON CONFLICT(session_id,name) DO UPDATE SET mode=excluded.mode,revision=revision+1""",
                (sid,item.name,mode))
            return dict(result,mode=mode,channel=ch)
        if action=="diagnosis":
            diagnosis = json.loads(state["diagnosis"] or '{"status":"unchecked"}')
            if diagnosis["status"] == "passed":
                report = await skill_outcomes.previous(db,sid,tid,item.version)
                if report:
                    diagnosis["test_coverage"] = {tid:report}
            return result | diagnosis
        assert action=="diagnose"
    diagnosis = dict(status="passed",reason="synthetic_only")
    try:
        baseline = await tool_testing.verify(db.tool_runtime,owner,item)
        diagnosis["test_coverage"] = {tid: skill_outcomes.summary(item, baseline)}
    except SheetsMcpError as exc:
        diagnosis = dict(status="failed",reason=exc.code)
    diagnosis["checked"] = time.time()
    async with db.tx():
        cfg,ch,_ = await access(db,flow.turn)
        if (not await flow.session_target(args,cfg,ch) or
                (await settings(db,sid,item.name))["revision"]!=state["revision"]):
            raise SheetsMcpError("tool_binding_changed")
        await db.run("""INSERT INTO session_tool_settings(session_id,name,diagnosis) VALUES(?,?,?)
            ON CONFLICT(session_id,name) DO UPDATE SET diagnosis=excluded.diagnosis""",
            (sid,item.name,encoded({k:v for k,v in diagnosis.items() if k!="test_coverage"})))
        if "test_coverage" in diagnosis:
            await skill_outcomes.record(db,flow.turn,diagnosis["test_coverage"])
    return result | diagnosis
