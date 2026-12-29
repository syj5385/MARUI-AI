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
    if rid:
        raise SheetsMcpError("tool_not_allowed")
    return (config if config is not None else await tool_policy.general_settings(db, owner)), "general", None
