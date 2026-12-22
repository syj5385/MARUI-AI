"""Settings-only, owner-scoped views. No additional model tools or cross-session handles."""
import json

from . import (skill_edits, skill_format, keys, session_tools, skill_files, tool_capabilities as caps, tool_development as dev,
               tool_history, tool_optimization, tool_policy, vault)
from .sheets_mcp_client import SheetsMcpError
from .store import uid, utc

SESSIONS = "/v1/tool-library/sessions"
SOURCE = "/v1/tool-library/source"


async def decorate(db, owner, report):
    refs = await tool_optimization.references(db, owner)
    refs.update(t for t, _ in await tool_optimization.card_versions(db, owner))
    times = {r["tool_id"]: r for r in await db.all("""
        SELECT tool_id,min(changed_at) installed,max(changed_at) updated FROM tool_activations
        WHERE owner_id=? GROUP BY tool_id""", (owner,))}
    stamps = {}
    for row in await db.all("SELECT tool_id,stamp FROM vault_links WHERE owner_id=?", (owner,)):
        stamps.setdefault(row["tool_id"], []).append(row["stamp"])
    current = await skill_files.load(db, owner)
    scripts = {s.tool_id:s for s in tool_history.scripts(owner, current["skills"])}
    policy = await tool_policy.settings(db, owner)
    report["service_enabled"] = policy["service_enabled"]
    for t in report["tools"]:
        tid = t["id"]
        t["referenced"] = tid in refs
        if tid in times:
            t["installed"] = times[tid]["installed"]
            t["updated"] = times[tid]["updated"]
        item = scripts.get(tid)
        if not item or item.version != t["version"]:
            continue
        if vault.temporary.partition(vault.fields(item))[0]:
            links = stamps.get(tid, [])
            stamp = await vault.stamp(db, owner, item)
            t["accounts"] = dict(count=len(links), review=any(s != stamp for s in links))


async def session_rows(db, owner, sid=None):
    client = await db.one("SELECT role,runner_enabled,service_development_access,codex_access,claude_access,antigravity_access FROM clients WHERE owner_id=? AND enabled", (owner,))
    if not client:
        return
    config = await tool_policy.settings(db, owner)
    rows = await db.all("""
        SELECT t.*,s.name title,s.instant,s.backend,s.managed_service_id rid,
               m.service_id,p.display_name,p.skill_ids,p.revision profile_revision
        FROM session_sources t JOIN sessions s USING(session_id)
        LEFT JOIN managed_services m ON m.registration_id=s.managed_service_id AND m.owner_id=s.owner_id
            AND m.session_id=s.session_id AND m.enabled AND m.ubuntu_runner
        LEFT JOIN managed_service_profiles p ON p.registration_id=m.registration_id
        WHERE s.owner_id=? AND s.status IN ('active','idle') AND NOT s.ephemeral
            AND s.service_connection_id IS NULL AND (? IS NULL OR s.session_id=?)
        ORDER BY s.last_used_at DESC,t.name""", (owner, sid, sid))
    for row in rows:
        rid = row["rid"]
        channel = "service:"+rid if rid else "instant" if row["instant"] else "general"
        if channel != row["channel"] or not client[row["backend"]+"_access"]:
            continue
        if rid:
            if not (row["skill_ids"] and config["service_enabled"] and client["runner_enabled"]
                    and (client["role"] == "operator" or client["service_development_access"])):
                continue
        elif not keys.can_approve_general_tools(client):
            continue
        if tool_policy.mode(config, "gateway.tool_develop", channel) == "disabled":
            continue
        scripts = list(tool_history.scripts(owner, [json.loads(row["skill"])]))
        item=next((script for script in scripts if script.name==row["name"]),None)
        if not item:
            continue
        if tool_policy.mode(config, item.tool_id, channel) == "disabled":
            continue
        settings = await session_tools.settings(db, row["session_id"], item.name)
        yield row, item, settings, config


async def list_sessions(db, owner):
    catalog = await skill_files.load(db, owner)
    saved = list(tool_history.scripts(owner, catalog["skills"]))
    counts = {r["tool_id"]: r["last_used"] for r in await db.all(
        "SELECT tool_id,last_used FROM tool_counts WHERE owner_id=?", (owner,))}
    result = []
    async for row, item, state, _ in session_rows(db, owner):
        last = counts.get(item.tool_id)
        result.append(dict(session_id=row["session_id"], channel=row["channel"],
                           skill_id=item.skill["id"],skill_name=item.skill["name"],title=row["display_name"] or row["service_id"] or row["title"] or row["session_id"],
                           tool_id=item.tool_id, version=item.version, name=item.name, mode=state["mode"],
                           description=item.entry.get("description",""), last=utc(last) if last else None,
                           duplicates=sorted({s.skill["name"] for s in saved if s.version == item.version})))
    client=await db.one("SELECT * FROM clients WHERE owner_id=? AND enabled",(owner,))
    if client and keys.can_approve_general_tools(client):
        cfg=await tool_policy.settings(db,owner)
        for row in await db.all("""SELECT d.session_id,d.channel,d.skill_id,s.name,s.backend,v.body
            FROM session_documents d JOIN sessions s USING(session_id)
            JOIN session_skill_versions v USING(session_id,skill_id,revision)
            WHERE s.owner_id=? AND s.status IN ('active','idle') AND NOT s.ephemeral AND s.managed_service_id IS NULL
            AND s.service_connection_id IS NULL AND d.channel=CASE WHEN s.instant THEN 'instant' ELSE 'general' END""",(owner,)):
            if not client[row["backend"]+"_access"] or tool_policy.mode(cfg,"gateway.tool_develop",row["channel"])=="disabled":
                continue
            skill=json.loads(row["body"])
            result.append(dict(session_id=row["session_id"],channel=row["channel"],skill_id=row["skill_id"],
                title=row["name"] or row["session_id"],name=skill["name"],description=skill_format.description(skill) or "지침 전용",
                version=tool_history.fingerprint(skill),mode="on_demand",duplicates=[],instructions_only=True))
    return {"items": result}


async def document_source(db,owner,sid,skill_id,version):
    ch,catalog,skill,stamp=await skill_edits.document_target(db,owner,sid,skill_id,version)
    if not skill:
        raise SheetsMcpError("session_tool_not_found")
    files=[dict(path="SKILL.md",content=skill["content"])]
    files.extend(f for f in skill["files"] if not skill_edits.sensitive(f["path"]))
    return dict(skill_id=skill_id,version=version,state=stamp,channel=ch,files=files,instructions_only=True,
                collision=any(s["name"].casefold()==skill["name"].casefold() for s in catalog["skills"]))


async def target(db, owner, sid, tid, version):
    async for row, item, state, config in session_rows(db, owner, sid):
        if item.tool_id != tid or state["mode"] == "disabled":
            continue
        if item.version != version:
            raise SheetsMcpError("tool_version_changed")
        catalog = await skill_files.load(db, owner)
        stamp = tool_history.fingerprint([owner, sid, row, state["revision"], config["revision"], catalog["revision"]])
        return item, row, config, catalog, stamp
    raise SheetsMcpError("session_tool_not_found")


async def source(db, owner, sid, tid, version):
    extra = {}
    if sid is not None:
        item, row, _, catalog, state = await target(db, owner, sid, tid, version)
        operations = item.entry.get("operations", [])
        packages = item.entry.get("packages", {})
        extra = dict(state=state, channel=row["channel"], direct=caps.direct(operations), operations=operations,
                     dependencies=[kind+" · "+name for kind,names in packages.items() for name in names],
                     secrets=bool(vault.fields(item)), collision=any(
                         s["name"].casefold() == item.skill["name"].casefold() for s in catalog["skills"]))
    else:
        item = tool_history.target(owner, await skill_files.load(db, owner), tid)
        if not item or item.version != version:
            raise SheetsMcpError("tool_version_changed")
    paths = tool_history.sources(item.entry)
    files = [{"path":p, "content":item.files[p]} for p in paths]
    files.append({"path":"실행 설정", "content":json.dumps({item.name:item.entry}, ensure_ascii=False, indent=2)})
    if sid is not None and len(item.manifest)>1:
        files=[{"path":"SKILL.md","content":item.skill["content"]},*item.skill["files"]]
        files.append({"path":"실행 설정", "content":json.dumps(item.manifest,ensure_ascii=False,indent=2)})
        extra["entries"]=list(item.manifest)
        entries=list(tool_history.scripts(owner,[item.skill]))
        extra["operations"]=sorted({op for t in entries for op in t.entry.get("operations",[])})
        extra["direct"]=any(caps.direct(t.entry.get("operations",[])) for t in entries)
        extra["secrets"]=any(vault.fields(t) for t in entries)
        extra["dependencies"]=sorted({kind+" · "+name for t in entries
                                      for kind,names in t.entry.get("packages",{}).items() for name in names})
    return dict(files=files, tool_id=tid, version=version, **extra)


async def promote(gateway, owner, body):
    """Owner confirms a reviewed snapshot. Never install packages or execute live operations here."""
    db = gateway.db
    sid = body.session_id
    turn = dict(owner_id=owner, session_id=sid)

    async def read():
        item, row, config, catalog, state = await target(db, owner, sid, body.tool_id, body.version)
        if state != body.state:
            raise SheetsMcpError("tool_binding_changed")
        if any(s["id"] == item.skill["id"] or s["name"].casefold() == (body.name or item.skill["name"]).casefold()
               for s in catalog["skills"]):
            raise SheetsMcpError("duplicate_skill_tool")
        operations = item.entry.get("operations", [])
        service = bool(row["rid"])
        if not set(operations) <= (caps.SERVICE if service else caps.GENERAL) or caps.missing(operations):
            raise SheetsMcpError("skill_operation_denied")
        caps.network_mode(operations, service=service)
        await session_tools.check_idle(db, owner, item.tool_id)
        return item, row, config, catalog

    request=tool_history.fingerprint([body.state,body.name])
    async with db.lock:
        prior=await dev.published_session(db,owner,sid,body.tool_id,body.version,request=request)
        if prior:
            return prior
        item, row, _, _ = await read()
    rid = uid("install")
    channel = row["channel"]
    try:
        for entry in tool_history.scripts(owner,[item.skill]):
            await dev.validate_candidate(gateway, turn, entry, 0)
        async with db.tx():
            saved, row, config, catalog = await read()
            if saved.skill != item.skill:
                raise SheetsMcpError("tool_binding_changed")
            linked = json.loads(row["skill_ids"]) if row["rid"] else None
            review = await dev.move_session(db, owner, sid, channel, item, body.name)
            await tool_history.record(db, owner, catalog["revision"], catalog["skills"], "baseline")
            await dev.link_install(db, owner, catalog, config, channel, linked, item)
            await dev.publish(db, owner, catalog, item, "ai_build")
            await dev.receipt(db, turn, channel, rid, item.skill["name"], item=item)
            await dev.remember_publication(db,sid,item,channel,rid,review,request)
    except SheetsMcpError as exc:
        async with db.tx():
            if await db.one("SELECT 1 FROM sessions WHERE owner_id=? AND session_id=?", (owner,sid)):
                await dev.receipt(db, turn, channel, rid, item.name, error=exc.code)
        raise
    return dict(status="installed", proposal_id=rid, tool_id=item.tool_id, version=item.version,
                linked_channels=[channel] if row["rid"] else list(tool_policy.CHAT_CHANNELS),
                vault_review_required=review, executed=False)
