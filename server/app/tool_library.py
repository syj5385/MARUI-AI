"""Owner-local inventory. Reading a manifest never imports or executes its code."""
import asyncio
import json
from .skill_format import declarations
import logging
import time

from . import mobile_contract, notification_tool, calendar_contract, schedule_contract, secure_actions, key_runner, markdown_edit, task_progress
from .backend import TERMINAL_SPEC
from .general_memory_tools import GENERAL_MEMORY_TOOLS
from .managed_services import normalize_mcp_bindings
from .service_tools import BANK_SKILL_ID, script_tools, selected_service_skills
from .skill_runtime import TERMINAL_SKILL_ID, default_skills, tool_spec, script_tools as validate_scripts
from .sheets_mcp_client import SheetsMcpError
from .store import encoded
from . import tool_history
from .tool_history import fingerprint

log = logging.getLogger(__name__)

NATIVE = [*mobile_contract.CHAT_SPECS, mobile_contract.SCHEDULE_SPEC, *GENERAL_MEMORY_TOOLS, notification_tool.SPEC, schedule_contract.SPEC, *calendar_contract.SPECS, secure_actions.SPEC, markdown_edit.SPEC, task_progress.SPEC, key_runner.SPEC, TERMINAL_SPEC]
JSON_RESULTS = (
    "In JavaScript decode each Gateway JSON result before reading fields or storing it. "
    "`const d = typeof raw === 'string' ? JSON.parse(raw) : raw`. "
    "Stop on parse failure. Check errors and verify nonempty tool_id and version strings before reusing a reference."
)
EXECUTION_SEARCH = (
    'Search once with detail="execution" and a short, distinctive source name. Keep product names '
    'in their original spelling. For lookup alone omit also. If the task also requires a visual report, '
    'include its specific purpose in that same search, e.g. also=["카드"]. Reuse results this turn. '
    'For on_demand tools use tool_call with returned tool_id, version and arguments matching input_schema. '
    'registered_name is for discovery. Use visible tools directly. For already_returned reuse the earlier '
    'schema; for missing details use tool_describe on the selected ID. Check approvals and results.'
)
COMMON_SPECS = [
    tool_spec("tool_search", "Find callable tools by name or purpose, including this turn’s verified library publications. Use the exact tool name when known, or a short distinctive service name. When shared memory may identify an unknown tool, consult that memory before searching the tool catalog. Scope available includes direct and on-demand tools, including scope=session in this conversation only. Use on_demand for deferred tools. When tool_develop is available, use its search for linked library or session source and repair, archived candidates, diagnosis, session history, restore or promotion. Read the tools array. " + EXECUTION_SEARCH + " " + JSON_RESULTS,
              {"type": "object", "properties": {"scope":{"type":"string","enum":["available","on_demand","direct"]},"query": {"type": "string", "maxLength": 200},
               "also": {"type": "array", "maxItems": 2, "items": {"type":"string", "minLength":1, "maxLength":200},
                        "description": 'Up to two additional needs. Omit for lookup alone. Include ["카드"] for a card report.'},
               "detail": {"type": "string", "enum": ["summary", "execution"],
                          "description": "Default summary. Use execution for input schemas and constraints of up to three best matches across query and also."}},
               "additionalProperties": False}),
    tool_spec("tool_describe", "Use when search lacks input_schema. Describe a callable tool, including a new library ID returned this turn, including a session tool after secure input. Get version, input/output contracts, required operations, validation and execution limits. Use direct_name when returned for an always-loaded tool. " + JSON_RESULTS,
              {"type": "object", "properties": {"tool_id": {"type": "string"}},
               "required": ["tool_id"], "additionalProperties": False}),
    tool_spec("tool_call", secure_actions.REVIEW_GUIDE + "For same_turn library handles choose either tool_develop run or tool_call once. Call an on-demand library or same-session tool under its existing permissions. Chat automatically lists the tool in 작업 내역. Do not copy arguments or output into progress updates. Check the requested effect even after completed execution. On _gateway_review inspect reported failure and test_coverage before blaming input or retrying. Respect separate vault and execution approvals. Android notifications do not grant approval or prove delivery. Do not repeat a job for a missing alert. "
              "Pass {tool_id: d.tool_id, version: d.version, arguments: inputs} from the decoded execution search entry or tool_describe. "
              "In general, tools declaring a string html output return inline. For staged_html copy the decoded display_block (card) or download_block (file only) verbatim on two lines. Do not rerun or duplicate it. For background jobs in general chat, point to the job card below the originating reply. For a requested completion alert, use send_notification with after_job_id from this receipt if available. A receipt alone does not confirm success. "
              "Only inputs follow input_schema. For public research honor USER.md tool priorities, browsing restrictions and quota. Never replay uncertain effects. " + JSON_RESULTS,
              {"type": "object", "properties": {"tool_id": {"type": "string"}, "version": {"type": "string"},
               "arguments": {"type": "object"}}, "required": ["tool_id", "version", "arguments"],
               "additionalProperties": False}),
]
COMMON_NAMES = frozenset(spec["name"] for spec in COMMON_SPECS)
COMMON_SIGNATURE = fingerprint(COMMON_SPECS)


def reference_error(args, *, fields, exact=False, handle=False):
    """Validate the outer request only. Never reflect caller data or infer a target."""
    missing = [key for key in fields if key not in args]
    invalid = []
    for key in fields:
        if key not in args:
            continue
        value = args[key]
        if key == "arguments":
            if not isinstance(value, dict):
                invalid.append(key)
        elif not isinstance(value, str) or not value.strip():
            invalid.append(key)
    extra = exact and bool(set(args) - set(fields))
    if not (missing or invalid or extra):
        return None
    source = "the executable handle returned this turn" if handle else "the current channel's search or description"
    return {"stage": "request_validation", "executed": False, "missing": missing, "invalid": invalid,
            "unexpected_fields": extra, "required": list(fields),
            "hint": f"Use only the exact reference from {source}. Decode JSON strings with JSON.parse before reading fields. "
                    "Keep arguments as a nested object when required. Do not infer IDs or replay uncertain effects."}


def common_error(name, args):
    fields = ("tool_id",) if name == "tool_describe" else ("tool_id", "version", "arguments")
    return reference_error(args, fields=fields, exact=True)


async def source(db, owner):
    key = await db.one("""SELECT c.runner_enabled,c.codex_access,c.shell_access,c.role,
        s.skills,s.revision FROM clients c LEFT JOIN skill_catalogs s USING(owner_id)
        WHERE c.owner_id=? AND c.enabled=1""", (owner,))
    if key is None:
        return None
    services = await db.all("""SELECT m.registration_id,m.service_id,m.enabled,m.ubuntu_runner,
        m.mcp_connection_ref,p.display_name,p.skill_ids,p.mcp_bindings,p.revision
        FROM managed_services m LEFT JOIN managed_service_profiles p USING(registration_id)
        WHERE m.owner_id=? ORDER BY m.registration_id""", (owner,))
    return key, services


def build(owner, snapshot, skills):
    key, services = snapshot
    issues, by_skill, items = [], {}, []
    expected_specs = {}
    for spec in NATIVE:
        name = spec["name"]
        items.append({"id": "gateway." + name, "version": fingerprint(spec), "name": name,
                      "source": "Gateway", "kind": "native", "description": spec["description"],
                      "configurable": name != markdown_edit.NAME, "bindings": []})
    for skill in skills:
        sid = skill["id"]
        try:
            # Validate with the real legacy parser. No runner, bridge or connector is created.
            validate_scripts([skill])
            files = {f["path"]: f["content"] for f in skill.get("files", [])}
            manifest = declarations(skill)
            entries = []
            for name, entry in manifest.items():
                from .secret_contract import local_file
                operations = entry.get("operations", [])
                if operations and set(operations)<={"memory.read","memory.write","memory.update"}:
                    continue
                version = tool_history.version(entry, files)
                identity = tool_history.script_id(owner, sid, name)
                expected_specs[identity] = (f"{skill['name']} · {entry.get('description') or name}", entry["input_schema"])
                entries.append({"id": identity, "version": version,
                                "name": name, "skill_id": sid, "source": skill["name"], "kind": "script",
                                "description": str(entry.get("description") or name)[:600],
                                "tokens": (len(encoded(tool_spec(name, *expected_specs[identity])).encode())+3)//4,
                                "operations": operations, "local_file":local_file(entry), "bindings": [], "configurable": False})
            by_skill[sid] = entries
            items.extend(entries)
        except (SheetsMcpError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            issues.append({"code": "invalid_manifest", "skill_id": sid})
    connections = []
    for svc in services:
        rid = svc["registration_id"]
        try:
            ids = json.loads(svc["skill_ids"] or "[]")
            if not isinstance(ids, list) or not all(isinstance(k, str) for k in ids):
                raise ValueError
            selected = selected_service_skills(key["skills"], svc)
            linked = {sk["id"] for sk in selected}
            for sid in ids:
                if sid not in linked:
                    issues.append({"code": "missing_skill", "service": rid, "skill_id": sid})
            # Compare names and the actual definitions, including positional and reserved aliases.
            legacy = script_tools(selected)
            projected = {}
            for pos, sid in enumerate(ids, 1):
                for tool in by_skill.get(sid, []):
                    name = tool["name"]
                    reserved = sid in (BANK_SKILL_ID, TERMINAL_SKILL_ID) and tool["operations"]
                    alias = name if reserved else f"skill_{pos}_{name[:52]}"
                    projected[alias] = tool
            expected = {alias: tool_spec(alias, *expected_specs[t["id"]]) for alias, t in projected.items()}
            actual = {alias: item.spec for alias, item in legacy.items()}
            if expected.keys() != actual.keys():
                issues.append({"code": "alias_mismatch", "service": rid})
            elif actual != expected:
                issues.append({"code": "definition_mismatch", "service": rid})
            bindings = normalize_mcp_bindings(svc["mcp_bindings"], svc["mcp_connection_ref"])
            connections.append({"registration_id": rid, "name": svc["display_name"] or svc["service_id"],
                                "mcp_count": len(bindings), "enabled": bool(svc["enabled"])})
            for alias, tool in projected.items():
                tool["bindings"].append({"registration_id": rid, "alias": alias,
                                         "name": svc["display_name"] or svc["service_id"],
                                         "matched": actual.get(alias) == expected[alias],
                                         "enabled": bool(svc["enabled"]),
                                         "runner_configured": bool(key["runner_enabled"] and svc["ubuntu_runner"])})
        except (SheetsMcpError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            issues.append({"code": "invalid_connection", "service": rid})
    return {"mode": "comparison", "default_skills": key["skills"] is None,
            "revision": key["revision"] or 0, "skill_count": len(skills), "services": connections,
            "issues": issues, "tools": items}


class CatalogChanged(Exception):
    pass


def source_hash(snapshot):
    defaults=default_skills() if snapshot[0]["skills"] is None else None
    return fingerprint([4,snapshot,defaults,NATIVE])


async def inventory(db, owner):
    """Optimistic snapshot. Never publish an index assembled across two catalog revisions."""
    for _ in range(3):
        async with db.lock:
            snapshot = await source(db, owner)
            if snapshot is None:
                return None
            cached = await db.one("SELECT source_hash,report FROM tool_library_index WHERE owner_id=?", (owner,))
        raw = snapshot[0]["skills"]
        skills = default_skills() if raw is None else json.loads(raw)
        stamp = source_hash(snapshot)
        if cached and cached["source_hash"] == stamp:
            return json.loads(cached["report"])
        report = await asyncio.to_thread(build, owner, snapshot, skills)
        async with db.tx():
            if snapshot != await source(db, owner):
                continue
            await tool_history.record(db, owner, report["revision"], skills, "baseline")
            now = time.time()
            async with db.db.executemany("""INSERT OR IGNORE INTO tool_library_versions
                (owner_id,tool_id,version,first_seen) VALUES(?,?,?,?)""",
                [(owner, t["id"], t["version"], now) for t in report["tools"]]):
                pass
            await db.run("""INSERT INTO tool_library_index VALUES(?,?,?,?) ON CONFLICT(owner_id)
                DO UPDATE SET source_hash=excluded.source_hash,report=excluded.report,indexed_at=excluded.indexed_at""",
                         (owner, stamp, encoded(report), now))
            return report
    raise CatalogChanged


async def index_existing(db):
    async with db.lock:
        owners = await db.all("SELECT owner_id FROM clients WHERE enabled=1")
    for row in owners:
        try:
            await inventory(db, row["owner_id"])
        except Exception:
            log.exception("Tool comparison skipped for one key")
        await asyncio.sleep(0)
