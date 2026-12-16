"""Foreground management of explicitly linked scripts. Never approve on behalf of the user."""
import base64
import time
from copy import deepcopy
from types import SimpleNamespace

from . import skill_files, skill_import, tool_history, tool_optimization, tool_policy
from .backend import BackendError
from .sheets_mcp_client import SheetsMcpError
from .store import encoded, uid

ACTIONS = ("history", "usage", "configure", "archive", "restore", "import", "export", "optimize")


async def snapshot(flow, args):
    from .tool_development import access
    db, owner = flow.db, flow.owner
    config, channel, linked = await access(db, flow.turn)
    if linked is not None or flow.signal.is_set():
        raise SheetsMcpError("tool_not_allowed")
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
        if not item or item.version != args["version"] or channel not in rule["links"]:
            raise SheetsMcpError("tool_not_allowed")
        if tool_policy.mode(config,tid,channel) == "disabled" and action not in ("history","usage","configure"):
            raise SheetsMcpError("tool_not_allowed")
        details.update(tool_id=tid, name=item.name, version=item.version)
        if action in ("configure","archive","restore"):
            if tid in await tool_optimization.references(db, owner):
                raise SheetsMcpError("tool_in_use")
            if action == "restore":
                details["target_version"] = args["target_version"]
                # The two personal chats share one version. Disclose every affected link before approval.
                details["affected_channels"] = rule["links"]
                if not set(rule["links"]) <= set(tool_policy.CHAT_CHANNELS) or await db.one("""SELECT 1 FROM managed_services m
                    JOIN managed_service_profiles p USING(registration_id), json_each(p.skill_ids) s
                    WHERE m.owner_id=? AND s.value=?""",(owner,item.skill["id"])):
                    raise SheetsMcpError("tool_in_use")
            else:
                details["mode"] = "disabled" if action == "archive" else args["mode"]
    stamp = (config["revision"], catalog["revision"], details)
    return stamp, config, catalog, item


async def manage(flow, args):
    db, owner, action = flow.db, flow.owner, args["action"]
    async with db.lock:
        stamp, config, catalog, item = await snapshot(flow, args)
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
              "restore":"도구 버전 복원", "optimize":"현재 키의 설정으로 도구 최적화 실행"}
    if action == "restore" and len(stamp[2]["affected_channels"]) == 2:
        titles["restore"] += " · 일반 대화와 Instant"
    request = {"title":titles[action], "details":encoded(stamp[2]), "single_use":True}
    if not await flow.gateway.approvals.request(flow.turn,flow.signal,request,scope="general_other"):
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
        if action in ("restore","import"):
            skills = deepcopy(catalog["skills"])
            if action == "restore":
                candidate = tool_history.target(owner,{"skills":skills},item.tool_id)
                error = await tool_history.restore(db,owner,item.tool_id,candidate,args["target_version"])
                if error:
                    raise SheetsMcpError("tool_restore_"+error)
            else:
                skills.append(dict(item,id=uid("skill")))
            try:
                saved = await db.save_managed_skills(owner,catalog,skills,"restore" if action=="restore" else "edit")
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
