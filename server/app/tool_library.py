"""Owner-local inventory. Reading a manifest never imports or executes its code."""
import asyncio
import json
import logging
import time

from . import secure_actions, key_runner, markdown_edit, task_progress
from .backend import TERMINAL_SPEC
from .general_memory_tools import GENERAL_MEMORY_TOOLS, SEARCH
from .managed_services import normalize_mcp_bindings
from .service_tools import (BANK_SKILL_ID, TERMINAL_SKILL_ID, default_skills, script_tools,
                            selected_service_skills, tool_spec)
from .sheets_mcp_client import SheetsMcpError
from .store import encoded
from . import tool_history
from .tool_history import fingerprint

log = logging.getLogger(__name__)

NATIVE = [*GENERAL_MEMORY_TOOLS, secure_actions.SPEC, markdown_edit.SPEC, task_progress.SPEC, key_runner.SPEC, TERMINAL_SPEC]
SEARCH_SPEC = next(spec for spec in NATIVE if spec["name"] == SEARCH)
SEARCH_ID = "gateway." + SEARCH
DEFAULTS = {"key": "always", "general": "inherit", "instant": "inherit"}


SEARCH_VERSION = fingerprint(SEARCH_SPEC)
JSON_RESULTS = (
    "In JavaScript decode each Gateway JSON result before reading fields or storing it. "
    "`const d = typeof raw === 'string' ? JSON.parse(raw) : raw`. "
    "Stop on parse failure. Check errors and verify nonempty tool_id and version strings before reusing a reference."
)
COMMON_SPECS = [
    tool_spec("tool_search", "Find callable tools by name or purpose. Scope available includes direct and on-demand. Use on_demand for deferred tools. For archived candidates use tool_develop search. Read the tools array. " + JSON_RESULTS,
              {"type": "object", "properties": {"scope":{"type":"string","enum":["available","on_demand","direct"]},"query": {"type": "string", "maxLength": 200}},
               "additionalProperties": False}),
    tool_spec("tool_describe", "Get version, input/output contracts, required operations, validation and execution limits. Use the direct name for always-loaded tools. " + JSON_RESULTS,
              {"type": "object", "properties": {"tool_id": {"type": "string"}},
               "required": ["tool_id"], "additionalProperties": False}),
    tool_spec("tool_call", "Call an on-demand tool under its existing permissions. "
              "Pass {tool_id: d.tool_id, version: d.version, arguments: inputs} from decoded tool_describe. "
              "Only inputs follow input_schema. Never replay uncertain effects. " + JSON_RESULTS,
              {"type": "object", "properties": {"tool_id": {"type": "string"}, "version": {"type": "string"},
               "arguments": {"type": "object"}}, "required": ["tool_id", "version", "arguments"],
               "additionalProperties": False}),
]
COMMON_NAMES = frozenset(spec["name"] for spec in COMMON_SPECS)
COMMON_SIGNATURE = fingerprint([SEARCH_VERSION, COMMON_SPECS])


async def preferences(db, owner):
    row = await db.one("SELECT revision,settings FROM tool_library_preferences WHERE owner_id=?", (owner,))
    return {"revision": row["revision"], **json.loads(row["settings"])} if row else {"revision": 0, **DEFAULTS}


def resolve(settings, channel):
    return settings["key"] if settings[channel] == "inherit" else settings[channel]


async def change_preferences(db, owner, revision, settings):
    async with db.tx():
        current = await preferences(db, owner)
        if revision != current["revision"]:
            return None
        if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (owner,)):
            return None
        if settings != {k: current[k] for k in DEFAULTS}:
            await db.run("""INSERT INTO tool_library_preferences VALUES(?,?,?)
                ON CONFLICT(owner_id) DO UPDATE SET revision=excluded.revision,settings=excluded.settings""",
                         (owner, revision + 1, encoded(settings)))
        return await preferences(db, owner)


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


def common_request(name, args):
    """Resolve only allowlisted native reads. Never interpret an ID as a function name."""
    if not isinstance(args, dict):
        return False, {"error": "invalid_tool_arguments"}
    summary = {"tool_id": SEARCH_ID, "version": SEARCH_VERSION, "description": SEARCH_SPEC["description"]}
    if name == "tool_search":
        query = args.get("query", "")
        if set(args) - {"query"} or not isinstance(query, str) or len(query) > 200:
            return False, {"error": "invalid_tool_arguments"}
        match = query.strip().casefold() in (SEARCH_ID + " " + summary["description"] + " 장기기억 검색").casefold()
        return True, {"tools": [summary] if match else []}
    if name in ("tool_describe", "tool_call"):
        if detail := common_error(name, args):
            return False, {"error": "invalid_tool_arguments", "detail": detail}
    if args.get("tool_id") != SEARCH_ID:
        return False, {"error": "tool_not_allowed"}
    if name == "tool_describe":
        return True, {**summary, "input_schema": SEARCH_SPEC["inputSchema"]}
    if name == "tool_call":
        if args["version"] != SEARCH_VERSION:
            return False, {"error": "tool_version_changed"}
        return None, args["arguments"]
    return False, {"error": "invalid_tool_arguments"}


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
                      "configurable": name == SEARCH, "bindings": []})
    for skill in skills:
        sid = skill["id"]
        try:
            # Validate with the real legacy parser. No runner, bridge or connector is created.
            script_tools([skill])
            files = {f["path"]: f["content"] for f in skill.get("files", [])}
            manifest = json.loads(files.get("scripts.json", "{}"))
            entries = []
            for name, entry in manifest.items():
                operations = entry.get("operations", [])
                version = tool_history.version(entry, files)
                identity = tool_history.script_id(owner, sid, name)
                expected_specs[identity] = (f"{skill['name']} · {entry.get('description') or name}", entry["input_schema"])
                entries.append({"id": identity, "version": version,
                                "name": name, "skill_id": sid, "source": skill["name"], "kind": "script",
                                "description": str(entry.get("description") or name)[:600],
                                "tokens": (len(encoded(tool_spec(name, *expected_specs[identity])).encode())+3)//4,
                                "operations": operations, "bindings": [], "configurable": False})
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
