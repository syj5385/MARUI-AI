"""Compatibility adapters for registered service sources and search routes."""
import json
import os


async def legacy_reference(db, owner, source, connector):
    from .managed_services import normalize_mcp_bindings
    service = await db.one("""
        SELECT m.mcp_connection_ref, p.mcp_bindings FROM managed_services m
        JOIN clients c USING (owner_id) LEFT JOIN managed_service_profiles p USING (registration_id)
        WHERE m.owner_id=? AND m.service_id=? AND m.enabled=1 AND c.enabled=1
    """, (owner, source))
    if not service:
        return None
    bindings = normalize_mcp_bindings(service["mcp_bindings"], service["mcp_connection_ref"])
    return next((item.get("connection_ref") for item in bindings if item["id"] == connector), None)


async def add_search_route(db, owner, bindings, specs):
    from . import skill_files, tool_policy
    from .managed_services import service_readiness
    from .skill_runtime import has_web_tools
    from .service_tools import selected_service_skills
    svc = await db.one("""SELECT m.*,p.skill_ids,p.mcp_bindings,p.display_name,s.status AS session_status
        FROM managed_services m JOIN managed_service_profiles p USING(registration_id)
        JOIN sessions s ON s.session_id=m.session_id AND s.owner_id=m.owner_id
        WHERE m.owner_id=? AND m.service_id='web-search' AND m.enabled=1""", (owner,))
    if svc:
        stamp = await tool_policy.service_stamp(db, owner, svc["registration_id"])
        ready, _, _ = service_readiness(svc,codex_access=bool(stamp),session_status=svc["session_status"])
        if ready and has_web_tools(selected_service_skills(await skill_files.stored_json(db,owner),svc)):
            bindings["web-search"] = dict(service="web-search",stamp=stamp)
            specs["web-search"] = dict(name="web-search",description=svc["display_name"],
                                       inputs={"query":"public research and source verification"})


async def attach_dispatch_results(db, parent, rows, now):
    from .marui import result_view
    parts = await db.all("""
        SELECT p.turn_id,m.status AS managed_status,m.reply AS managed_reply,
               json_extract(m.result_json,'$.web_providers') AS web_providers,m.message AS managed_request,m.task_id,
               json_extract(m.result_json,'$.execution') AS execution,r.request_id,r.status AS relay_status,r.reply,r.message,
               r.created_at,r.completed_at,r.claimed_at,
               EXISTS(SELECT 1 FROM turn_notices n JOIN turns t ON t.turn_id=n.turn_id
                      WHERE t.service_task_id=m.task_id AND n.code IN
                      ('approval_user_denied','approval_policy_denied','approval_timed_out','time_extension_stopped')) AS denied
        FROM plan_steps p LEFT JOIN service_tasks m ON m.source_turn_id=p.turn_id
        LEFT JOIN marui_requests r ON r.source_turn_id=p.turn_id
        WHERE p.plan_id=? AND p.position>=0 AND (m.task_id IS NOT NULL OR r.request_id IS NOT NULL)
    """, (parent,))
    by_id = {row["part_turn_id"]: row for row in rows}
    for part in parts:
        row = by_id[part.pop("turn_id")]
        row["declined"] |= part.pop("denied")
        row.update(part)
        if row["task_id"]:
            row.update(status=row["managed_status"], output=row["managed_reply"])
        elif row["request_id"]:
            relay = result_view({**row, "status": row["relay_status"]}, now)
            row.update(status=relay["status"], output=relay["reply"])


async def web_settings_skill(db, owner, skills):
    """Only the existing registered provider may edit the server-wide credential."""
    from .skill_runtime import has_web_tools
    if owner != os.getenv("BRAVE_KEY_OWNER_ID"):
        return None
    row = await db.one("""SELECT p.skill_ids FROM managed_services m
        JOIN managed_service_profiles p USING(registration_id)
        WHERE m.owner_id=? AND m.service_id='web-search'""", (owner,))
    linked = json.loads(row["skill_ids"]) if row else []
    return next((s["id"] for s in skills if s["id"] in linked and has_web_tools([s])), None)


async def connected_services(db, owner):
    return await db.all("""SELECT DISTINCT c.service_id,
        CASE WHEN c.service_id='marui' THEN '마루이 서비스' ELSE c.service_id END AS display_name
        FROM service_connections c JOIN sessions s ON s.session_id=c.session_id AND s.owner_id=c.owner_id
        WHERE c.owner_id=? AND s.status NOT IN ('closed','unavailable')
        AND NOT EXISTS (SELECT 1 FROM managed_services m WHERE m.owner_id=c.owner_id AND m.service_id=c.service_id)
        """, (owner,))


async def schedule_targets(db, session, turn):
    owner = session["owner_id"]
    targets = await db.all("""SELECT service_id FROM managed_services WHERE owner_id=? AND enabled=1
        AND (? IS NULL OR registration_id=?)""", (owner, session["managed_service_id"], session["managed_service_id"]))
    if session["service_connection_id"]:
        targets = []
    elif not session["managed_service_id"]:
        allowed = {entry["service_id"] for entry in json.loads(turn.get("service_route_config") or "[]")
                   if "relay" in entry["intents"]} if turn else None
        targets.extend(item for item in await connected_services(db, owner)
                       if allowed is None or item["service_id"] in allowed)
    return targets
