"""Resolve a server-owned card, schedule or admitted job against immutable sources.

Callers must hold the store lock. Never use this for a fresh model invocation.
"""
import json
from . import skill_files, skill_storage, tool_history, tool_policy, tool_capabilities
from .sheets_mcp_client import SheetsMcpError
from .store import digest


async def snapshot(db, owner, current, version, *, retired=False):
    if not retired and current.version == version:
        return current
    row=await db.one("SELECT entry,hashes FROM tool_snapshots WHERE owner_id=? AND tool_id=? AND version=?",
                     (owner,current.tool_id,version))
    if not row:
        raise ValueError("저장된 도구 버전을 사용할 수 없습니다.")
    entry=json.loads(row["entry"])
    hashes=json.loads(row["hashes"])
    if set(hashes)!=set(tool_history.sources(entry)):
        raise ValueError("이전 버전의 파일 구성이 일치하지 않습니다.")
    files={}
    for name,sha in hashes.items():
        blob=await db.one("SELECT content FROM tool_source_files WHERE owner_id=? AND sha=?",(owner,sha))
        if not blob or digest(blob["content"])!=sha:
            raise ValueError("이전 도구의 소스를 확인할 수 없습니다.")
        files[name]=blob["content"]
    item=tool_history.Script(current.tool_id,current.skill,current.name,entry,files,{current.name:entry})
    if item.version!=version:
        raise ValueError("도구 버전이 변경됐습니다.")
    return item


async def bound(db,owner,sid,tid,version,channel,*,library_only=False):
    """A pin identifies code only. Recheck current membership and channel policy."""
    from .tool_runtime import temporary_target
    cfg=await tool_policy.general_settings(db,owner)
    if channel not in tool_policy.CHAT_CHANNELS or tool_policy.mode(cfg,tid,channel)=="disabled":
        raise SheetsMcpError("tool_not_allowed")
    catalog=await skill_files.load(db,owner)
    current=tool_history.target(owner,catalog,tid)
    retired=False
    if not current:
        # A removed entry can still serve an existing pin while its parent is installed.
        row=await db.one("SELECT skill_id,name FROM tool_parents WHERE owner_id=? AND tool_id=?",(owner,tid))
        parent=row and next((s for s in catalog["skills"] if s["id"]==row["skill_id"]),None)
        if row and not parent:
            raise SheetsMcpError("tool_not_linked")
        if parent and tool_history.script_id(owner,parent["id"],row["name"])==tid:
            current=tool_history.Script(tid,parent,row["name"],{},{},{})
            retired=True
    if current:
        if channel not in tool_policy.rule(cfg,tid)["links"]:
            raise SheetsMcpError("tool_not_allowed")
        try:
            item=await snapshot(db,owner,current,version,retired=retired)
        except (ValueError,KeyError,TypeError) as exc:
            # Cards created before session-to-library promotion retain their original session version.
            row=await db.one("""SELECT v.body FROM session_version_entries e JOIN session_skill_versions v
                USING(session_id,skill_id,revision) JOIN sessions s USING(session_id)
                WHERE s.owner_id=? AND e.session_id=? AND e.tool_id=? AND e.version=? AND e.channel=?""",
                             (owner,sid,tid,version,channel))
            if not row or library_only:
                raise SheetsMcpError("tool_version_changed") from exc
            prior=await skill_storage.unpack(db,owner,row["body"],session=sid)
            item=tool_history.target(owner,{"skills":[prior]},tid)
        temporary=False
    else:
        if library_only:
            raise SheetsMcpError("tool_not_linked")
        temporary=True
        item=await temporary_target(db,owner,sid,tid,version)
        if not item:
            row=await db.one("""SELECT v.body FROM session_version_entries e
                JOIN session_skill_versions v USING(session_id,skill_id,revision)
                JOIN sessions s USING(session_id)
                WHERE s.owner_id=? AND e.session_id=? AND e.tool_id=? AND e.version=? AND e.channel=?
                ORDER BY v.revision DESC LIMIT 1""",(owner,sid,tid,version,channel))
            if row:
                skill=await skill_storage.unpack(db,owner,row["body"],session=sid)
                item=tool_history.target(owner,{"skills":[skill]},tid)
        if item:
            mode=await db.one("SELECT mode FROM session_tool_settings WHERE session_id=? AND name=?",
                              (sid,item.name))
            if (mode and mode["mode"]=="disabled") or tool_policy.mode(cfg,"gateway.tool_develop",channel)=="disabled":
                raise SheetsMcpError("tool_disabled")
    if not item or item.version!=version:
        raise SheetsMcpError("tool_version_changed")
    ops=item.entry.get("operations",[])
    if not set(ops)<=tool_capabilities.GENERAL or tool_capabilities.missing(ops):
        raise SheetsMcpError("skill_operation_denied")
    if await db.one("SELECT 1 FROM tool_checks WHERE owner_id=? AND tool_id=? AND version=? AND status='failed'",
                    (owner,tid,version)):
        raise SheetsMcpError("tool_test_failed")
    return item,temporary


async def references(db,owner):
    """Both the definition and its pending runs can own versions independently."""
    pins=set()
    rows=await db.all("""SELECT q.spec,NULL running_version FROM schedules q JOIN sessions USING(session_id)
          WHERE owner_id=? AND q.status IN ('active','paused')
        UNION ALL SELECT r.spec,r.version FROM scheduled_tool_runs r JOIN sessions USING(session_id)
          WHERE owner_id=? AND (r.state IN ('checking','waiting','ready','queued') OR r.delivery='review')""",
          (owner,owner))
    for row in rows:
        primary=json.loads(row["spec"]).get("tool") or {}
        if row["running_version"] and primary.get("tool_id"):
            pins.add((primary["tool_id"],row["running_version"]))
        for step in [primary,*(primary.get("review") or {}).get("steps",[])]:
            if step.get("tool_id"):
                pins.add((step["tool_id"],step.get("version")))
    pins.update((r["tool_id"],r["version"]) for r in await db.all("""
        SELECT tool_id,version FROM tool_jobs WHERE owner_id=? AND finished IS NULL
        UNION SELECT tool_id,version FROM tool_check_leases WHERE owner_id=? AND expires>unixepoch()""",(owner,owner)))
    return pins
