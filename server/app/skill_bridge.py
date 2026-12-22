"""Scope sandbox operations to the active service and its source conversation."""
from __future__ import annotations

import asyncio
import json
import re
import time

import aiohttp

from . import tool_capabilities
from . import web_research
from .managed_services import normalize_mcp_bindings, parse_ledger_ref
from .service_memory import MemoryError
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

STATE_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
STATE_FIELD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


class SkillBridge:
    def __init__(self, db, memory, connectors, locks, owner_id, registration_id, turn, task, run_code, document_write=None):
        self.db = db
        self.memory = memory
        self.connectors = connectors
        self.locks = locks
        self.owner_id = owner_id
        self.registration_id = registration_id
        self.turn = turn
        self.task = task
        self.run_code = run_code
        self.document_write = document_write

    def bind(self, skill_id, permissions):
        return SkillOperations(self, skill_id, permissions)


class SkillOperations:
    def __init__(self, bridge, skill_id, permissions):
        self.bridge = bridge
        self.permissions = set(permissions)
        source = bridge.task["source_session_id"] if bridge.task else bridge.turn["session_id"]
        self.scope = (bridge.owner_id, bridge.registration_id, skill_id, source)
        self.document = None
        self.lock = None
        self.inferred = False

    async def close(self):
        if self.lock is not None:
            self.lock.release()
            self.lock = None

    async def infer(self, arguments):
        return await tool_capabilities.infer(self, arguments)

    async def inference_scope(self):
        service = await self.active_service()
        if not service or self.scope[2] not in json.loads(service["skill_ids"]):
            raise SheetsMcpError("skill_operation_denied")
        return self.scope[0], "service:"+self.scope[1]

    async def active_service(self):
        db = self.bridge.db
        async with db.lock:
            service = await db.one("""
                SELECT s.service_id, s.mcp_connection_ref, s.ledger_ref, p.mcp_bindings, p.skill_ids
                FROM managed_services s
                JOIN clients c ON c.owner_id=s.owner_id
                LEFT JOIN managed_service_profiles p USING(registration_id)
                JOIN turns u ON u.session_id=s.session_id AND u.turn_id=?
                LEFT JOIN service_tasks t ON t.task_id=u.service_task_id
                    AND t.registration_id=s.registration_id AND t.owner_id=s.owner_id
                WHERE s.owner_id=? AND s.registration_id=? AND s.enabled=1 AND c.enabled=1 AND ((s.backend='codex' AND c.codex_access=1) OR (s.backend='claude' AND c.claude_access=1))
                  AND u.status='running' AND u.cancel_requested=0
                  AND (u.service_task_id IS NULL OR t.status='running')
            """, (self.bridge.turn["turn_id"], *self.scope[:2]))
            if service and self.permissions <= tool_capabilities.SERVICE:
                row=await db.one("""SELECT t.skill FROM session_tools t
                    JOIN sessions s USING(session_id) LEFT JOIN session_tool_settings cfg USING(session_id,name)
                    WHERE s.owner_id=? AND s.session_id=? AND s.managed_service_id=?
                    AND t.channel=? AND json_extract(t.skill,'$.id')=? AND COALESCE(cfg.mode,'')!='disabled'""",
                    (self.scope[0],self.bridge.turn["session_id"],self.scope[1],"service:"+self.scope[1],self.scope[2]))
                if row:
                    from .tool_history import scripts
                    item=next(scripts(self.scope[0],[json.loads(row["skill"])]),None)
                    if item and self.permissions==set(item.entry.get("operations",[])):
                        service["skill_ids"]=encoded([*json.loads(service["skill_ids"]),self.scope[2]])
            return service

    async def __call__(self, name, arguments):
        if not isinstance(name, str) or name not in self.permissions or not isinstance(arguments, dict):
            raise SheetsMcpError("skill_operation_denied")
        if not self.bridge.task and name not in tool_capabilities.SDK and name not in {"terminal.run", "gateway.ai.infer", web_research.SEARCH, web_research.OPEN}:
            raise SheetsMcpError("skill_bridge_unavailable")
        db = self.bridge.db
        service = await self.active_service()
        if not service:
            raise SheetsMcpError("service_not_active")
        if self.scope[2] not in json.loads(service["skill_ids"] or "[]"):
            raise SheetsMcpError("skill_operation_denied")
        if name == "gateway.ai.infer":
            return await self.infer(arguments)
        if name in tool_capabilities.SDK:
            return await tool_capabilities.operation(self,name,arguments)
        if name in {web_research.SEARCH, web_research.OPEN}:
            try:
                result = await web_research.research(name, arguments)
            except (OSError, LookupError, ValueError, TimeoutError, aiohttp.ClientError) as exc:
                code = "web_search_unavailable" if name == web_research.SEARCH else "web_document_unavailable"
                raise SheetsMcpError(code) from exc
            if name == web_research.SEARCH and self.bridge.task and self.bridge.task.get("task_id"):
                # Persist actual providers independently of the model and editable skill output.
                async with db.tx():
                    await db.run("""UPDATE service_tasks SET result_json=json_set(
                        COALESCE(result_json,'{}'), ?, 1) WHERE task_id=? AND status='running'""",
                        ("$.web_providers." + json.dumps(result["provider"]), self.bridge.task["task_id"]))
            if name == web_research.OPEN:
                # Store verified excerpts on the originating plan part, before the script sees them.
                task = self.bridge.task
                source = task["source_turn_id"] if task else self.bridge.turn["turn_id"]
                async with db.tx():
                    await db.run("""INSERT OR REPLACE INTO web_sources(turn_id,url,title,published,retrieved_at,excerpt)
                                    VALUES(?,?,?,?,?,?)""",
                                 (source, result["url"], result["title"], result["published"],
                                  result["retrieved_at"], result["text"][:2400]))
            return result
        if name == "terminal.run":
            return await self.bridge.run_code(arguments)
        if name == "context":
            return {"documents": (parse_ledger_ref(service["ledger_ref"]) or {}).get("spreadsheets", [])}
        if name.startswith("state."):
            return await self.state(name, arguments)
        if name.startswith("mcp."):
            return await self.mcp(name, arguments, service)
        if name.startswith("memory."):
            if name in {"memory.update", "memory.write"}:
                if not self.bridge.document_write:
                    raise SheetsMcpError("service_memory_write_denied")
                return await self.bridge.document_write(name, arguments)
            return await self.remember(name, arguments)
        raise SheetsMcpError("skill_operation_denied")

    async def state(self, name, arguments):
        db = self.bridge.db
        where = "owner_id=? AND registration_id=? AND skill_id=? AND source_session_id=?"
        if name == "state.list":
            field, equals = arguments.get("field"), arguments.get("equals")
            if not isinstance(field, str) or not STATE_FIELD.fullmatch(field) or type(equals) not in (str, int, float):
                raise SheetsMcpError("invalid_skill_state_filter")
            async with db.lock:
                rows = await db.all(f"""
                    SELECT item_key, revision, value_json FROM skill_state WHERE {where}
                    AND json_extract(value_json, ?) = ? ORDER BY updated_at DESC, item_key LIMIT 100
                """, (*self.scope, "$." + field, equals))
            return [{"key": row["item_key"], "revision": row["revision"], "value": json.loads(row["value_json"])} for row in rows]
        key = arguments.get("key")
        if not isinstance(key, str) or not STATE_KEY.fullmatch(key):
            raise SheetsMcpError("invalid_skill_state_key")
        if name == "state.get":
            async with db.lock:
                row = await db.one(f"SELECT revision, value_json FROM skill_state WHERE {where} AND item_key=?", (*self.scope, key))
            return {"revision": row["revision"], "value": json.loads(row["value_json"])} if row else None
        if name != "state.put":
            raise SheetsMcpError("skill_operation_denied")
        revision, value = arguments.get("revision"), arguments.get("value")
        if type(revision) is not int or revision < 0 or not isinstance(value, dict):
            raise SheetsMcpError("invalid_skill_state")
        payload = encoded(value)
        if len(payload.encode()) > 32_768:
            raise SheetsMcpError("skill_state_too_large")
        async with db.tx():
            if revision == 0:
                changed = await db.run("""
                    INSERT INTO skill_state VALUES (?,?,?,?,?,1,?,?) ON CONFLICT DO NOTHING
                """, (*self.scope, key, payload, time.time()))
            else:
                changed = await db.run(f"""
                    UPDATE skill_state SET revision=revision+1, value_json=?, updated_at=?
                    WHERE {where} AND item_key=? AND revision=?
                """, (payload, time.time(), *self.scope, key, revision))
        if not changed:
            raise SheetsMcpError("skill_state_conflict")
        return {"revision": revision + 1}

    async def mcp(self, name, arguments, service):
        _, connector_name, tool = name.split(".", 2)
        connector = self.bridge.connectors.get(connector_name)
        bindings = {
            item["id"]: item.get("connection_ref")
            for item in normalize_mcp_bindings(service["mcp_bindings"], service["mcp_connection_ref"])
        }
        if not connector or tool not in connector.allowed_tools or connector_name not in bindings:
            raise SheetsMcpError("skill_operation_denied")
        ref = bindings[connector_name]
        if not ref:
            raise SheetsMcpError("mcp_connection_unconfigured")
        if connector_name == "google-sheets" and tool != "sheets_list_spreadsheets":
            document = arguments.get("spreadsheet_id")
            if not isinstance(document, str) or not document.strip():
                raise SheetsMcpError("spreadsheet_required")
            configured = parse_ledger_ref(service["ledger_ref"])
            if configured and document not in {item["spreadsheet_id"] for item in configured["spreadsheets"]}:
                raise SheetsMcpError("spreadsheet_not_configured")
            if self.document is not None and document != self.document:
                raise SheetsMcpError("skill_document_scope")
            if self.document is None:
                lock = self.bridge.locks("skill-document:" + document)
                await lock.acquire()
                self.lock = lock
                self.document = document
        from . import plan_lookup
        observations = None
        if (plan_lookup.REUSE and self.bridge.task and self.permissions <= plan_lookup.READ_OPERATIONS
                and connector_name == "google-sheets"):
            observations = self.bridge.turn.setdefault("_cell_reads", [])
            observations.append(None)
        result = await connector.client.call_tool(self.scope[0], ref, tool, arguments)
        if observations is not None and len(observations)==1 and tool=="sheets_read_range":
            observations[0] = plan_lookup.sheet_value(arguments,result)
        return result

    async def remember(self, name, arguments):
        store = self.bridge.memory
        owner, registration = self.scope[:2]
        try:
            if name == "memory.read":
                return await store.read_topic(owner, registration, arguments.get("topic"))
        except MemoryError as exc:
            raise SheetsMcpError(exc.code) from exc
        raise SheetsMcpError("skill_operation_denied")
