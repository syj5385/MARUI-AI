"""Resolve a live tool authoring scope under the caller's store lock."""
import json

from . import tool_policy
from .sheets_mcp_client import SheetsMcpError


async def access(db,turn,*,config=None):
    owner=turn["owner_id"]
    row=await db.one("""SELECT c.role,c.service_development_access,c.runner_enabled,c.codex_access,c.claude_access,c.antigravity_access,
        s.backend,s.managed_service_id,s.service_connection_id FROM clients c JOIN sessions s USING(owner_id)
        JOIN turns t USING(session_id) WHERE c.owner_id=? AND s.session_id=? AND t.turn_id=? AND c.enabled
        AND t.status='running' AND NOT t.cancel_requested AND t.superseded_by_turn_id IS NULL
        AND s.status IN ('active','idle') AND t.ordinal>=s.context_start""",(owner,turn["session_id"],turn["turn_id"]))
    if (not row or not row[row["backend"]+"_access"] or row["service_connection_id"]
            or turn.get("read_only_plan") or turn.get("marui_request_id")):
        raise SheetsMcpError("tool_not_allowed")
    rid=row["managed_service_id"]
    if rid != turn.get("managed_service_id"):
        raise SheetsMcpError("tool_binding_changed")
    if config is None:
        config = await tool_policy.execution_settings(db, owner, rid)
    channel = tool_policy.execution_channel(row)
    if rid:
        link=await db.one("""SELECT p.skill_ids FROM managed_services m JOIN managed_service_profiles p USING(registration_id)
            WHERE m.owner_id=? AND m.registration_id=? AND m.session_id=? AND m.enabled AND m.ubuntu_runner""",
            (owner,rid,turn["session_id"]))
        if not link or not row["runner_enabled"] or not config["service_enabled"] or not (row["role"]=="operator" or row["service_development_access"]):
            raise SheetsMcpError("runner_disconnected")
    return config,channel,json.loads(link["skill_ids"]) if rid else None
