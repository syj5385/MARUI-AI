"""Per-key maintenance. The database owns scheduling, request identity and card state."""
import asyncio
from collections import defaultdict
from datetime import datetime,timedelta,timezone
import json
import logging
import shutil
import time
from typing import Annotated

import aiohttp
from pydantic import BaseModel,ConfigDict,Field

from . import skill_versions, tool_capabilities, scheduled_tools,tool_library,tool_policy,tool_history,skill_files,tool_files
from .sheets_mcp_client import SheetsMcpError
from .store import digest,encoded,uid,utc
from .tool_controller import canonical,checksum

log=logging.getLogger(__name__)
KST=timezone(timedelta(hours=9))
DAY=86400
PATH="/v1/tool-library/optimization"


class Policy(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    weekly: bool=False
    diagnostics: bool=False
    load: bool=True
    review: bool=True
    environments: bool=False
    versions: bool=False
    trash: bool=False


class Request(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_id: Annotated[str,Field(pattern=r"^[A-Za-z0-9_-]{8,96}$")]
    retry: str | None=Field(default=None,max_length=80)


def next_week(now):
    local=datetime.fromtimestamp(now,KST)
    sunday=local.replace(hour=4,minute=0,second=0,microsecond=0)+timedelta(days=6-local.weekday())
    return (sunday if sunday>local else sunday+timedelta(days=7)).timestamp()


async def settings(db,owner):
    row=await db.one("SELECT * FROM tool_optimization_settings WHERE owner_id=?",(owner,))
    return (Policy.model_validate_json(row["policy"]),row["next_run"]) if row else (Policy(),None)


async def configure(db,owner,policy,now):
    old,due=await settings(db,owner)
    if not old.weekly or not due:
        due=next_week(now)
    if not policy.trash:
        await db.run("DELETE FROM tool_trash WHERE owner_id=?",(owner,))
    await db.run("INSERT OR REPLACE INTO tool_optimization_settings VALUES(?,?,?)",
                 (owner,policy.model_dump_json(),due))


def view(row):
    if not row:
        return None
    return dict(id=row["id"],state=row["state"],weekly=row["marker"].startswith("week:"),
                created=utc(row["created"]),updated=utc(row["updated"]),**json.loads(row["report"]))


async def status(db,owner):
    policy,due=await settings(db,owner)
    last=await db.one("SELECT * FROM tool_optimizations WHERE owner_id=? ORDER BY updated DESC,rowid DESC LIMIT 1",(owner,))
    return {"policy":policy,"next_run":utc(due) if policy.weekly else None,"last":view(last)}


async def notice(db,owner,text):
    from . import result_inbox
    session=await db.one("""SELECT 1 FROM clients JOIN sessions USING(owner_id)
        WHERE owner_id=? AND enabled AND NOT ephemeral LIMIT 1""",(owner,))
    if session:
        tid = await scheduled_tools.note(db, await result_inbox.space(db, owner), "tool_maintenance", text, time.time())
        await db.run("INSERT INTO schedule_results(turn_id) VALUES(?)", (tid,))
        return tid


async def track_removals(db,owner,before,after):
    """Record observed removals only. Never guess deletion time from an old activation."""
    from . import skill_history, skill_edits, skill_format
    old={t.tool_id:t.skill["id"] for t in tool_history.scripts(owner,before)}
    current={t.tool_id for t in tool_history.scripts(owner,after)}
    for tid in current-old.keys():
        await db.run("DELETE FROM retired_skill_entries WHERE owner_id=? AND tool_id=?",(owner,tid))
    if old.keys()<=current:
        return
    config=await tool_policy.settings(db,owner)
    for tid in old.keys()-current:
        sid=old[tid]
        if (await skill_history.origin(db,owner,sid)!="tool" or await skill_edits.shared(db,owner,sid)
                or tool_policy.rule(config,tid)["protected"]):
            continue
        remaining=next((s for s in after if s["id"]==sid),None)
        if remaining:
            # A malformed registration cannot establish that an entry was removed.
            try:
                declared=skill_format.declarations(remaining)
                if not isinstance(declared,dict) or len(declared)!=len(list(tool_history.scripts(owner,[remaining]))):
                    continue
            except (TypeError,ValueError,KeyError):
                continue
        await db.run("INSERT OR REPLACE INTO retired_skill_entries VALUES(?,?,?,?)",(owner,tid,sid,time.time()))


async def catalog_changed(db,owner,before,after):
    def names(skills):
        return {t.tool_id:t.name for t in tool_history.scripts(owner,skills)}
    old,new=names(before),names(after)
    for removed in old.keys()-new.keys():
        await db.run("DELETE FROM tool_auto_load WHERE owner_id=? AND tool_id=?",(owner,removed))
    lines=[]
    for label,a,b in (("등록",new,old),("삭제",old,new)):
        changed=sorted(a[k] for k in a.keys()-b.keys())
        if changed:
            lines.append(f"스킬 라이브러리 실행 도구 {label} {len(changed)}개 · "+", ".join(changed))
    if lines:
        text="\n".join(lines)
        if not await notice(db,owner,text):
            await db.run("INSERT INTO tool_notices(owner_id,message) VALUES(?,?)",(owner,text))


async def update_card(db,row,*,create=False):
    state={"queued":"대기 중","running":"진행 중","done":"완료","failed":"중단됨"}[row["state"]]
    text="스킬 최적화 · "+state
    if row["turn_id"]:
        await db.run("UPDATE turns SET output=?,completed_at=? WHERE turn_id=?",(text,time.time(),row["turn_id"]))
        await db.run("UPDATE automation_messages SET ready=? WHERE turn_id=?",(time.time(),row["turn_id"]))
    elif create:
        tid=await notice(db,row["owner_id"],text)
        if tid:
            await db.run("UPDATE tool_optimizations SET turn_id=? WHERE id=?",(tid,row["id"]))


async def flush(db,owner):
    for row in await db.all("SELECT * FROM tool_notices WHERE owner_id=? ORDER BY id",(owner,)):
        if not await notice(db,owner,row["message"]):
            break
        await db.run("DELETE FROM tool_notices WHERE id=?",(row["id"],))
    for row in await db.all("SELECT * FROM tool_optimizations WHERE owner_id=? AND turn_id IS NULL ORDER BY created",(owner,)):
        await update_card(db,row,create=True)


async def enqueue(db,owner,marker,now,retry=None):
    known=await db.one("""SELECT r.* FROM tool_optimization_requests k JOIN tool_optimizations r
        ON r.id=k.run_id AND r.owner_id=k.owner_id WHERE k.owner_id=? AND k.marker=?""",(owner,marker))
    if known:
        return view(known)
    existing=await db.one("""SELECT * FROM tool_optimizations WHERE owner_id=?
                            AND state IN ('queued','running')""",(owner,))
    if existing:
        await db.run("INSERT INTO tool_optimization_requests VALUES(?,?,?)",(owner,marker,existing["id"]))
        return view(existing)
    if retry:
        row=await db.one("SELECT * FROM tool_optimizations WHERE id=? AND owner_id=?",(retry,owner))
        if not row or row["state"]!="failed":
            raise ValueError("retry_unavailable")
        report=json.loads(row["report"])
        report.pop("error",None)
        await db.run("UPDATE tool_optimizations SET state='queued',updated=?,report=? WHERE id=?",(now,encoded(report),retry))
        rid=retry
    else:
        rid=uid("opt")
        await db.run("""INSERT INTO tool_optimizations(id,owner_id,marker,created,updated,state,report)
                     VALUES(?,?,?,?,?,'queued','{}')""",(rid,owner,marker,now,now))
    await db.run("INSERT INTO tool_optimization_requests VALUES(?,?,?)",(owner,marker,rid))
    row=await db.one("SELECT * FROM tool_optimizations WHERE id=?",(rid,))
    await update_card(db,row,create=not retry)
    return view(row)


async def disk_alerts(db,now,free):
    if free>=768*1024**2:
        await db.run("DELETE FROM tool_disk_alerts")
    elif free<512*1024**2:
        for client in await db.all("""SELECT owner_id FROM clients WHERE enabled AND runner_enabled
                AND (role='operator' OR runner_file_access) AND owner_id NOT IN (SELECT owner_id FROM tool_disk_alerts)"""):
            owner=client["owner_id"]
            if await notice(db,owner,"저장공간 부족 · Gateway 여유 공간이 512 MiB 미만입니다. 설정 → Tool 및 Secret → 스킬 라이브러리 → 검증 및 최적화 → 스킬 최적화에서 정리할 항목을 확인하세요."):
                await db.run("INSERT INTO tool_disk_alerts VALUES(?,?)",(owner,now))


async def maintain(db,now):
    async with db.tx():
        await tool_policy.prune(db,now)
        await disk_alerts(db,now,shutil.disk_usage(db.path).free)
        await db.run("DELETE FROM tool_optimizations WHERE state IN ('done','failed') AND turn_id IS NULL AND updated<?",
                     (now-90*DAY,))
        for row in await db.all("""SELECT * FROM tool_optimization_settings JOIN clients USING(owner_id)
                WHERE enabled AND next_run<=? AND json_extract(policy,'$.weekly')=1""",(now,)):
            await enqueue(db,row["owner_id"],"week:"+str(int(row["next_run"])),now)
            await db.run("UPDATE tool_optimization_settings SET next_run=? WHERE owner_id=?",(next_week(now),row["owner_id"]))


async def card_versions(db,owner):
    """Tools referenced by saved cards or video streams in live session history."""
    from . import interactive_view
    result=set()
    rows=await db.all("""SELECT a.data FROM reply_views v JOIN reply_artifacts a USING(turn_id,position)
        JOIN turns t USING(turn_id) JOIN sessions s USING(session_id)
        WHERE s.owner_id=? AND s.status!='closed' AND t.ordinal>=s.context_start AND v.mime=?
        AND instr(a.data,'tool_id')>0""",(owner,interactive_view.MIME))
    for row in rows:
        view=interactive_view.parse(row["data"])
        if view:
            result.update((a.tool_id,a.version) for a in view.actions if a.tool_id)
            if isinstance(view.stream,interactive_view.ToolStream):
                result.add((view.stream.tool_id,view.stream.version))
    return result


async def references(db,owner):
    return {tid for tid,_ in await skill_versions.references(db,owner)}


async def ai_entries(db,owner,catalog):
    """Use the authoritative registration origin, not the last editor or a name."""
    rows=await db.all("""SELECT skill_id,origin FROM skill_versions v WHERE owner_id=?
        AND revision=(SELECT max(revision) FROM skill_versions w
                      WHERE w.owner_id=v.owner_id AND w.skill_id=v.skill_id)""",(owner,))
    ids={r["skill_id"] for r in rows if r["origin"]=="tool"}
    return {t["id"] for t in catalog["tools"] if t.get("skill_id") in ids
            and t["kind"]=="script" and not t.get("bindings")}


async def plan(db,owner,catalog,policy,now):
    config=await tool_policy.settings(db,owner)
    await tool_policy.include_remote(db,owner,catalog)
    eligible=await ai_entries(db,owner,catalog)
    tools={t["id"]:t for t in catalog["tools"]}
    refs=await references(db,owner)
    today=tool_policy.day_number(now)
    usage={(r["tool_id"],r["channel"]):r for r in await db.all("""SELECT tool_id,channel,
        count(*) requests,count(DISTINCT day) days FROM tool_request_days WHERE owner_id=? AND day>?
        GROUP BY tool_id,channel""",(owner,today-30))}
    recent={(r["tool_id"],r["channel"]) for r in await db.all(
        "SELECT DISTINCT tool_id,channel FROM tool_daily WHERE owner_id=? AND last_used>?",(owner,now-30*DAY))}
    previous={(tid,ch) for tid,channels in config["automatic"].items() for ch in channels}
    broken={(r["tool_id"],r["version"]) for r in await db.all(
        "SELECT tool_id,version FROM tool_checks WHERE owner_id=? AND status='failed'",(owner,))}
    changes=[]
    busy=await db.one("""SELECT 1 FROM turns JOIN sessions USING(session_id)
        WHERE owner_id=? AND turns.status IN ('running','queued') LIMIT 1""",(owner,))
    if policy.load and not busy and not catalog["issues"]:
        for tid,ch in sorted(set(usage)|previous):
            if not ch.startswith("service:") and tid not in eligible:
                continue
            tool=tools.get(tid)
            rule=tool_policy.rule(config,tid)
            if (not tool or rule["protected"] or tid in refs or rule["key"]!="on_demand"
                    or (tid,tool["version"]) in broken):
                continue
            if ch.startswith("service:"):
                rid=ch[8:]
                if rule["services"].get(rid,"inherit")!="inherit" or not any(
                        b["registration_id"]==rid and b["matched"] and b["enabled"] for b in tool["bindings"]):
                    continue
            elif (ch != "general" or rule[ch]!="inherit" or
                    tool["kind"]=="script" and (ch not in rule["links"]
                    or not set(tool["operations"])<=tool_capabilities.GENERAL
                    or tool_capabilities.missing(tool["operations"]))):
                continue
            if ch.startswith("service:") and not config.get("service_enabled",True):
                continue
            data=usage.get((tid,ch),{})
            if (tid,ch) in previous:
                if (tid,ch) in recent:
                    continue
                verb="release"
            elif data.get("days",0)>=3 and data.get("requests",0)>=10:
                verb="promote"
            else:
                continue
            changes.append(dict(tool_id=tid,name=tool["name"],channel=ch,action=verb))
    archive=[]
    duplicates=defaultdict(list)
    if policy.review and not catalog["issues"]:
        ages={r["tool_id"]:r["last"] for r in await db.all("""SELECT v.tool_id,
            max(max(v.first_seen),coalesce(c.last_used,0)) last FROM tool_library_versions v
            LEFT JOIN tool_counts c USING(owner_id,tool_id) WHERE v.owner_id=? GROUP BY v.tool_id""",(owner,))}
        for tid,t in tools.items():
            rule=tool_policy.rule(config,tid)
            if tid not in eligible or rule["protected"] or tid in refs:
                continue
            label=t["source"]+" / "+t["name"]
            duplicates[t["version"]].append(label)
            if not t["bindings"] and not rule["links"] and ages.get(tid,now)<=now-90*DAY:
                archive.append(label)
    return dict(changes=changes,archive=sorted(archive),duplicates=[sorted(v) for v in duplicates.values() if len(v)>1],
                busy=bool(busy),issues=len(catalog["issues"]),references=len(refs),freed=0,removed=0,skipped=0)


async def save_progress(db,rid,state,report):
    await db.run("UPDATE tool_optimizations SET state=?,updated=?,report=? WHERE id=?",
                 (state,time.time(),encoded(report),rid))
    await update_card(db,await db.one("SELECT * FROM tool_optimizations WHERE id=?",(rid,)))


async def prepare(db,row):
    owner=row["owner_id"]
    catalog=await tool_library.inventory(db,owner)
    if not catalog:
        raise ValueError("inactive")
    async with db.tx():
        policy,_=await settings(db,owner)
        source=await tool_library.source(db,owner)
        index=await db.one("SELECT source_hash FROM tool_library_index WHERE owner_id=?",(owner,))
        if not source or not index or (source[0]["revision"] or 0)!=catalog["revision"] or (
                tool_library.source_hash(source)!=index["source_hash"]):
            raise ValueError("changed")
        report=await plan(db,owner,catalog,policy,time.time())
        if policy.versions:
            report["pruned_versions"]=await prune_versions(db,owner,catalog,time.time())
        for change in report["changes"]:
            key=(owner,change["tool_id"],change["channel"])
            if change["action"]=="promote":
                await db.run("INSERT OR IGNORE INTO tool_auto_load VALUES(?,?,?)",key)
            else:
                await db.run("DELETE FROM tool_auto_load WHERE owner_id=? AND tool_id=? AND channel=?",key)
        await save_progress(db,row["id"],"running",report)
        return report


async def retained_environments(db,owner,image):
    """A wheel set can be shared by current, protected, scheduled and running versions."""
    ids=set()
    scope=digest(owner)
    def retain(entry):
        if entry.get("wheels"):
            ids.add(checksum(canonical([scope,image,entry["wheels"],"pure-python-v1"])))
    catalog=await skill_files.load(db,owner)
    for item in tool_history.scripts(owner,catalog["skills"]):
        retain(item.entry)
    # A persisted card can still invoke a temporary script in its original session.
    for row in await db.all("""SELECT DISTINCT skill FROM session_sources JOIN sessions USING(session_id) WHERE owner_id=?
        UNION ALL SELECT skill FROM temporary_scripts JOIN sessions USING(session_id) WHERE owner_id=?""",(owner,owner)):
        for script in tool_history.scripts(owner,[json.loads(row["skill"])]):
            retain(script.entry)
    refs=await references(db,owner)
    config=await tool_policy.settings(db,owner)
    cards=await card_versions(db,owner)
    for row in await db.all("SELECT tool_id,version,entry FROM tool_snapshots WHERE owner_id=?",(owner,)):
        if (row["tool_id"] in refs or tool_policy.rule(config,row["tool_id"])["protected"]
                or (row["tool_id"],row["version"]) in cards):
            retain(json.loads(row["entry"]))
    for row in await db.all("""SELECT e.*,v.body FROM session_version_entries e JOIN session_skill_versions v
        USING(session_id,skill_id,revision) JOIN sessions s USING(session_id) WHERE s.owner_id=?""",(owner,)):
        if row["tool_id"] in refs or (row["tool_id"],row["version"]) in cards:
            from .skill_storage import unpack
            skill=await unpack(db,owner,row["body"],session=row["session_id"])
            for item in tool_history.scripts(owner,[skill]):
                retain(item.entry)
    return ids


async def cleanup(service,row,report):
    db=service.db
    owner,rid=row["owner_id"],row["id"]
    async with db.lock:
        policy,_=await settings(db,owner)
        client=await db.one("""SELECT 1 FROM clients WHERE owner_id=? AND enabled AND runner_enabled
                             AND (role='operator' OR runner_file_access)""",(owner,))
    report["no_access"]=False
    if not client:
        report["no_access"]=bool(policy.environments or policy.trash)
        return
    if policy.environments and not report["issues"]:
        data=await tool_files.environments(db,owner)
        report["low_space"]=data["free"]<512*1024**2
        for env in data["environments"]:
            used=env.get("last_used")
            if not used or not env["ready"] or env["tools"] or used>time.time()-7*DAY:
                continue
            async with db.lock:
                current,_=await settings(db,owner)
                retained=await retained_environments(db,owner,data["image"])
                if not current.environments or env["id"] in retained or not await db.one(
                        "SELECT 1 FROM clients WHERE owner_id=? AND enabled AND runner_enabled AND (role='operator' OR runner_file_access)",
                        (owner,)):
                    continue
            try:
                result=await db.tool_runtime.api("POST","/environments/"+env["id"]+"/delete",
                                                 {"scope":digest(owner),"unused_since":used})
            except aiohttp.ClientResponseError as exc:
                if exc.status!=409:
                    raise
                result={}
            if result.get("removed"):
                report["removed"]+=1
                report["freed"]+=max(0,int(result.get("freed",0)))
            else:
                report["skipped"]+=1
            async with db.tx():
                await save_progress(db,rid,"running",report)
    if policy.trash and not report["issues"]:
        async with db.lock:
            rows=await db.all("SELECT * FROM tool_trash WHERE owner_id=? AND removed<=? ORDER BY removed LIMIT 100",
                              (owner,time.time()-7*DAY))
        for entry in rows:
            async with service.session_lock("workspace:"+owner):
                async with db.lock:
                    current,_=await settings(db,owner)
                    if not current.trash:
                        break
                    if not await db.one("SELECT 1 FROM tool_trash WHERE owner_id=? AND trash=?",(owner,entry["trash"])):
                        continue
                    if (entry["path"].split("/")[0]=="projects" or
                            await db.one("SELECT 1 FROM tool_jobs WHERE owner_id=? AND finished IS NULL",(owner,)) or
                            await db.one("""SELECT 1 FROM schedules q JOIN sessions USING(session_id) WHERE owner_id=?
                                AND q.status IN ('paused','active') AND instr(json_extract(q.spec,'$.tool.file.path')||'/',?||'/')=1""",
                                (owner,entry["path"]))):
                        report["skipped"]+=1
                        continue
                ref={k:entry[k] for k in ("trash","path","token")}
                try:
                    result=await tool_files.exchange(db,owner,entry["channel"],dict(action="purge",item=ref,
                                            tree=entry["tree"],confirm="permanent",automatic=True))
                except SheetsMcpError as exc:
                    if exc.code not in ("runner_protected","runner_changed","runner_link_blocked"):
                        raise
                    report["skipped"]+=1
                else:
                    report["removed"]+=1
                    report["freed"]+=max(0,int(result["freed"]))
                async with db.tx():
                    await db.run("DELETE FROM tool_trash WHERE owner_id=? AND trash=?",(owner,entry["trash"]))
                    await save_progress(db,rid,"running",report)


async def execute(service,row):
    db=service.db
    report=json.loads(row["report"])
    try:
        if not report:
            report=await prepare(db,row)
        await cleanup(service,row,report)
        async with db.lock:
            policy,_=await settings(db,row["owner_id"])
        if policy.diagnostics and "diagnostics" not in report:
            from . import tool_diagnostics
            try:
                report["diagnostics"]=await tool_diagnostics.start(db,row["owner_id"],tool_diagnostics.Request(),maintenance=True)
            except SheetsMcpError as exc:
                report["diagnostics"]={"skipped":exc.code}
        state="done"
    except Exception as exc:
        log.warning("Tool optimization stopped (%s)",type(exc).__name__)
        report["error"]="정리 중 문제가 발생했습니다. Runner 상태와 권한을 확인하세요." if report else "도구 목록을 확인하지 못했습니다."
        state="failed"
    async with db.tx():
        await save_progress(db,row["id"],state,report)


async def worker(service):
    db=service.db
    last=None
    while True:
        try:
            if last is None or time.monotonic()-last>=60:
                await maintain(db,time.time())
                last=time.monotonic()
            async with db.lock:
                row=await db.one("""SELECT r.* FROM tool_optimizations r JOIN clients USING(owner_id)
                                    WHERE enabled AND state IN ('queued','running') ORDER BY created LIMIT 1""")
            if row:
                await execute(service,row)
                continue
        except Exception:
            log.exception("Tool optimization worker failed")
        try:
            await asyncio.wait_for(db.optimize_wake.wait(),timeout=10)
        except TimeoutError:
            pass
        db.optimize_wake.clear()


async def removable_versions(db,owner,catalog,now):
    """Same retention calculation for settings and the final transactional recheck."""
    if catalog["issues"]:
        return set()
    config=await tool_policy.settings(db,owner)
    pins=await skill_versions.references(db,owner) | await card_versions(db,owner)
    candidates=set()
    eligible=await ai_entries(db,owner,catalog)
    for tool in catalog["tools"]:
        tid=tool["id"]
        if tid not in eligible or tool_policy.rule(config,tid)["protected"]:
            continue
        history=await db.all("""SELECT a.version, max(a.changed_at) AS used, c.status
            FROM tool_activations a JOIN tool_snapshots s USING(owner_id,tool_id,version)
            LEFT JOIN tool_checks c USING(owner_id,tool_id,version)
            WHERE a.owner_id=? AND a.tool_id=? AND a.version<>?
            GROUP BY a.version ORDER BY max(a.sequence) DESC""",(owner,tid,tool["version"]))
        keep={r["version"] for r in history[:5]}
        keep.update([r["version"] for r in history if r["status"]=="verified"][:5])
        for r in history:
            if r["version"] not in keep and (tid,r["version"]) not in pins and (tid,None) not in pins and r["used"]<now-30*DAY:
                candidates.add((tid,r["version"]))
    active={t["id"] for t in catalog["tools"]}
    from . import skill_history, skill_edits
    for row in await db.all("""SELECT r.tool_id,r.skill_id FROM retired_skill_entries r
            WHERE r.owner_id=? AND r.removed<=?""",(owner,now-30*DAY)):
        tid,sid=row["tool_id"],row["skill_id"]
        if (tid in active or (tid,None) in pins
                or tool_policy.rule(config,tid)["protected"]
                or await skill_history.origin(db,owner,sid)!="tool"
                or await skill_edits.shared(db,owner,sid)):
            continue
        versions=await db.all("SELECT version FROM tool_snapshots WHERE owner_id=? AND tool_id=?",(owner,tid))
        candidates.update((tid,v["version"]) for v in versions if (tid,v["version"]) not in pins)
    return candidates


async def version_storage(db,owner,catalog):
    candidates=await removable_versions(db,owner,catalog,time.time())
    active={t["id"] for t in catalog["tools"]}
    kept,unused=set(),set()
    counts=[0,0]
    for r in await db.all("""SELECT tool_id,version,hashes FROM tool_snapshots WHERE owner_id=?""",(owner,)):
        prune=(r["tool_id"],r["version"]) in candidates
        counts[int(prune)]+=1
        (unused if prune else kept).update(json.loads(r["hashes"]).values())
    sizes=[0,0]
    for r in await db.all("""SELECT sha,length(cast(content AS blob)) bytes FROM tool_source_files
                             WHERE owner_id=?""",(owner,)):
        sizes[int(r["sha"] in unused and r["sha"] not in kept)]+=r["bytes"]
    return dict(kept=counts[0],candidates=counts[1],kept_bytes=sizes[0],candidate_bytes=sizes[1],
                retired_candidates=sum(tid not in active for tid,_ in candidates))


async def prune_versions(db,owner,catalog,now):
    removed=0
    for tid,version in await removable_versions(db,owner,catalog,now):
        removed+=await db.run("DELETE FROM tool_snapshots WHERE owner_id=? AND tool_id=? AND version=?",
                              (owner,tid,version))
    if removed:
        await db.run("""DELETE FROM retired_skill_entries AS r WHERE owner_id=? AND NOT EXISTS (
            SELECT 1 FROM tool_snapshots s WHERE s.owner_id=r.owner_id AND s.tool_id=r.tool_id)""",(owner,))
        await db.run("""DELETE FROM tool_source_files AS f WHERE owner_id=? AND NOT EXISTS (
            SELECT 1 FROM tool_snapshots s,json_each(s.hashes) h
            WHERE s.owner_id=f.owner_id AND h.value=f.sha)""",(owner,))
    return removed
