"""Foreground management of explicitly linked scripts. Never approve on behalf of the user."""
import base64
import time
from copy import deepcopy
from types import SimpleNamespace

from . import skill_files, skill_import, tool_history, tool_optimization, tool_policy
from .backend import BackendError
from .sheets_mcp_client import SheetsMcpError
from .store import encoded, uid

ACTIONS = ("source", "history", "usage", "configure", "archive", "restore", "import", "export", "optimize")


async def snapshot(flow, args):
    from .tool_development import access
    db, owner = flow.db, flow.owner
    config, channel, linked = await access(db, flow.turn)
    if flow.signal.is_set():
        raise SheetsMcpError("cancelled")
    if linked is not None:
        raise SheetsMcpError("tool_action_unsupported")
    catalog = await skill_files.load(db, owner)
    item = None
    action = args["action"]
    details = {"action": action, "channel": channel}
    if action == "import":
        try:
            package = skill_import.preview(db, owner, SimpleNamespace(source="inbox", name=args["name"]))
        except (OSError, ValueError):
            raise SheetsMcpError("invalid_skill_archive") from None
        details.update(name=args["name"], package=package["name"], digest=tool_history.fingerprint(package),
                       files=[f["path"] for f in package["files"]])
        item = package
    elif action == "optimize":
        policy, _ = await tool_optimization.settings(db, owner)
        details["policy"] = policy.model_dump()
    else:
        tid = args["tool_id"]
        item = tool_history.target(owner, catalog, tid)
        rule = tool_policy.rule(config, tid)
        if not item:
            raise SheetsMcpError("tool_not_found")
        from . import tool_capabilities
        if not set(item.entry.get("operations",[])) <= tool_capabilities.GENERAL:
            raise SheetsMcpError("skill_operation_denied")
        if channel not in rule["links"]:
            raise SheetsMcpError("tool_not_linked")
        if tool_policy.mode(config,tid,channel) == "disabled" and action not in ("history","usage","configure","source"):
            raise SheetsMcpError("tool_disabled")
        if item.version != args["version"]:
            raise SheetsMcpError("tool_version_changed")
        details.update(tool_id=tid, name=item.name, version=item.version)
        if action in ("configure","archive"):
            if tid in await tool_optimization.references(db, owner):
                raise SheetsMcpError("tool_in_use")
            details["mode"] = "disabled" if action == "archive" else args["mode"]
    stamp = (config["revision"], catalog["revision"], details)
    return stamp, config, catalog, item


def source_page(item, args):
    """Expose only the selected script's versioned files and its own manifest entry."""
    options = args.get("arguments", {})
    if (set(args) - {"action", "tool_id", "version", "arguments"} or
            not isinstance(options, dict) or set(options) - {"path", "offset"}):
        raise SheetsMcpError("invalid_skill_arguments")
    path = options.get("path", item.entry["path"])
    offset = options.get("offset", 0)
    paths = tool_history.sources(item.entry)
    if type(offset) is not int or offset < 0 or not isinstance(path, str):
        raise SheetsMcpError("invalid_skill_arguments")
    if path in ("@tool","scripts.json"):  # legacy source selector
        content = encoded({item.name: item.entry})
    elif path in paths:
        content = item.files[path]
    else:
        raise SheetsMcpError("skill_file_not_found")
    if offset > len(content):
        raise SheetsMcpError("invalid_skill_arguments")
    stop = min(offset + 12000, len(content))
    return {"tool_id": item.tool_id, "version": item.version, "path": path,
            "paths": [*paths, "@tool"], "source": content[offset:stop],
            "offset": offset, "characters": len(content),
            "next_offset": stop if stop < len(content) else None, "executed": False}


async def manage(flow, args):
    if args["action"]=="restore":
        from . import skill_edits
        return await skill_edits.handle(flow,args)
    db, owner, action = flow.db, flow.owner, args["action"]
    async with db.lock:
        stamp, config, catalog, item = await snapshot(flow, args)
        if action == "source":
            return source_page(item, args)
        if action == "history":
            return await tool_history.history(db, owner, item.tool_id, item)
        if action == "usage":
            stats = await db.one("SELECT calls,successes,elapsed,last_used FROM tool_counts WHERE owner_id=? AND tool_id=?",
                                 (owner,item.tool_id))
            usage = await db.one("SELECT COALESCE(SUM(length(body)),0) bytes FROM tool_records WHERE owner_id=? AND tool_id=?",
                                 (owner,item.tool_id))
            return {"statistics":stats, "state_bytes":usage["bytes"],
                    "mode":tool_policy.mode(config,item.tool_id,stamp[2]["channel"])}
    titles = {"configure":"채널 도구 설정 변경", "archive":"이 채널에서 도구 사용 중지",
              "import":"보관함 패키지 설치 · 자동 연결 없음", "export":"도구 소스 ZIP 첨부",
              "optimize":"현재 키의 설정으로 스킬 최적화 실행"}
    request = {"title":titles[action], "details":encoded(stamp[2]), "single_use":True}
    if action=="import":
        await skill_notice(flow,item["name"],"등록")
    if action in ("import","optimize") and not await flow.gateway.approvals.request(flow.turn,flow.signal,request,scope="general_other"):
        raise SheetsMcpError("tool_not_allowed")
    async with db.tx():
        updated, config, catalog, item = await snapshot(flow,args)
        if updated != stamp:
            raise SheetsMcpError("tool_binding_changed")
        if action == "export":
            slug, data = skill_import.export(owner,item.skill,item.tool_id)
            out = flow.turn.get("artifact_output")
            if not out or not out.add(slug+".zip",base64.b64encode(data).decode(),"base64"):
                raise SheetsMcpError("attachment_unavailable")
            return {"attachment":slug+".zip"}
        if action=="import":
            skills = deepcopy(catalog["skills"])
            sid=uid("skill")
            skills.append(dict(item,id=sid))
            try:
                saved = await db.save_managed_skills(owner,catalog,skills,"edit",{sid:"import"})
            except BackendError as exc:
                raise SheetsMcpError(exc.code) from exc
            return {"revision":saved["revision"],"status":"saved","executed":False}
        if action == "optimize":
            run = await tool_optimization.enqueue(db,owner,"manual:"+uid("tool"),time.time())
        else:
            channel = stamp[2]["channel"]
            tid = item.tool_id
            changed = tool_policy.rule(config,tid)
            changed[channel] = stamp[2]["mode"]
            config["rules"][tid] = changed
            await db.run("DELETE FROM tool_auto_load WHERE owner_id=? AND tool_id=? AND channel=?",(owner,tid,channel))
            await db.run("INSERT OR REPLACE INTO tool_rules VALUES(?,?,?)",
                         (owner,config["revision"]+1,encoded(config["rules"])))
            return {"channel":channel,"mode":changed[channel],"revision":config["revision"]+1}
    db.optimize_wake.set()
    return run


async def library_notice(db,turn,name):
    message=f"라이브러리의 {name} 도구 소스 코드를 변경합니다. 연결된 대화에서도 변경한 버전을 사용합니다."
    async with db.tx():
        await db.notice(turn,"library_edit:"+message)
        await db.event(turn,"tool.library_notice",message=message)


async def skill_notice(flow, name, action):
    """One durable, plain chat line before a change. Never include inputs or source."""
    from .tool_development import access
    db,turn=flow.db,flow.turn
    if turn.get("managed_service_id"):
        return
    label=" ".join(str(name).split())[:80]
    message=f"‘{label}’ 스킬을 {action}합니다."
    if action=="등록":
        message=f"‘{label}’ 스킬을 스킬 라이브러리에 등록합니다."
    code="library_edit:"+message
    async with db.tx():
        await access(db,turn)
        if flow.signal.is_set():
            raise SheetsMcpError("cancelled")
        if not await db.one("SELECT 1 FROM turn_notices WHERE turn_id=? AND code=?",(turn["turn_id"],code)):
            await db.notice(turn,code)
            await db.event(turn,"tool.library_notice",message=message)
