"""Resolve a service's configured skills and operator-registered MCP connections."""
from __future__ import annotations

import json
import logging
import os
import re
from contextlib import suppress
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

from .general_fact_policy import valid_fields
from .managed_services import normalize_mcp_bindings
from .sheets_mcp_client import SheetsMcpClient, SheetsMcpError
from .store import encoded
from . import tool_schema
from .skill_format import declarations

log = logging.getLogger(__name__)
BANK_SKILL_ID = "google-sheet-bank-account"
BANK_DIRECTORY = Path(__file__).with_name("legacy") / "google_sheet_bank_account"
TERMINAL_SKILL_ID = "terminal"
TERMINAL_DIRECTORY = Path(__file__).with_name("builtin_skills") / "terminal"
TOOL_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
SCRIPT_PATH = re.compile(r"scripts/[A-Za-z0-9_-]+\.(?:py|js)")
OPERATION_NAME = re.compile(r"(context|gateway\.[A-Za-z0-9_.-]+|state\.(get|put|list)|memory\.(read|update|write)|terminal\.run|web\.(search|open)|mcp\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)")
BANK_PACKAGE_VERSION = 2


@dataclass(frozen=True)
class ServiceTool:
    spec: dict
    handler: Callable[[dict], Awaitable[dict]]
    remote: tuple[str,str,str] | None = None
    read_only: bool = False

    async def call(self, arguments):
        if not isinstance(arguments, dict):
            return False, encoded({"error": "invalid_tool_arguments"})
        try:
            result = await self.handler(arguments)
            return "error" not in result, encoded(result)
        except SheetsMcpError as exc:
            return False, encoded({"error": exc.code})
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return False, encoded({"error": "service_tool_unavailable"})


@dataclass(frozen=True)
class Connector:
    client: SheetsMcpClient
    allowed_tools: frozenset[str]
    memory_fields: dict[str, list[str]] = field(default_factory=dict)


def load_connectors(sheets: SheetsMcpClient) -> dict[str, Connector]:
    connectors = {"google-sheets": Connector(sheets, frozenset({
        "sheets_list_spreadsheets", "sheets_list_tabs", "sheets_create_tab",
        "sheets_read_range", "sheets_batch_update", "sheets_ensure_row",
    }))}
    for name, entry in json.loads(os.getenv("SERVICE_MCP_CONNECTORS") or "{}").items():
        if not TOOL_NAME.fullmatch(name) or name in connectors:
            raise ValueError("Invalid SERVICE_MCP_CONNECTORS name")
        key = entry.get("signing_key") or os.environ.get(entry.get("signing_key_env", ""))
        if not key:
            raise ValueError(f"Missing signing key for connector {name}")
        allowed = frozenset(entry["tools"])
        memory_fields = entry.get("memory_fields", {})
        if not isinstance(memory_fields, dict) or any(
            tool not in allowed or not valid_fields(fields) for tool, fields in memory_fields.items()
        ):
            raise ValueError("Invalid SERVICE_MCP_CONNECTORS memory_fields")
        connectors[name] = Connector(SheetsMcpClient(entry["url"], key), allowed, memory_fields)
    return connectors


def skill_package(skill_id, name, directory):
    spec=Path(__file__).with_name("builtin_"+directory.name+"_tools.json")
    if not spec.exists():
        spec=directory/"scripts.json"  # optional pre-v37 private bundle
    return {
        "id": skill_id, "name": name,
        "content": (directory / "SKILL.md").read_text(encoding="utf-8").strip(),
        "tools": json.loads(spec.read_text(encoding="utf-8")),
        "files": [
            {"path": str(path.relative_to(directory)), "content": path.read_text(encoding="utf-8")}
            for path in sorted((directory / "scripts").glob("*.py"))
        ],
    }


def bank_skill(override=None):
    # Only pre-v37 migrations and optional local integration tests use the old bundle.
    if not (BANK_DIRECTORY / "SKILL.md").is_file():
        saved = json.loads(override) if override else {}
        if saved.get("id") == BANK_SKILL_ID and saved.get("content") and saved.get("files"):
            saved.pop("package_version", None)
            return saved
        raise RuntimeError("Incomplete legacy override: restore the private skill before migration")
    defaults = skill_package(BANK_SKILL_ID, "GoogleSheetBankAccount", BANK_DIRECTORY)
    if override is None:
        return defaults
    saved = json.loads(override)
    if saved.pop("package_version", 0) >= BANK_PACKAGE_VERSION:
        return saved
    files = {item["path"]: item["content"] for item in defaults["files"]}
    custom = {item["path"]: item["content"] for item in saved["files"]}
    previous_manifest = json.loads(custom.pop("scripts.json", "{}"))
    saved["tools"] = defaults["tools"] | previous_manifest
    files.update(custom)
    saved["files"] = [{"path": path, "content": content} for path, content in files.items()]
    return saved


def terminal_skill():
    return skill_package(TERMINAL_SKILL_ID, "Terminal", TERMINAL_DIRECTORY)


def default_skills():
    return [terminal_skill()]


def selected_service_skills(stored, service):
    skills = default_skills() if stored is None else json.loads(stored)
    available = {item["id"]: item for item in skills}
    ids = json.loads(service.get("skill_ids") or "[]")
    return [available[item] for item in ids if item in available]


def has_web_tools(skills):
    return any({"web.search","web.open"} <= {op for entry in declarations(skill).values()
                 for op in entry.get("operations",[])} for skill in skills)


def tool_spec(name, description, schema):
    return {"type": "function", "name": name, "description": description, "inputSchema": schema}


def matches_input(value, schema):
    tool_schema.validate(schema)
    return tool_schema.matches(value, schema)


def script_tools(skills, bridge=None, runner=None):
    result = {}
    for position, skill in enumerate(skills, start=1):
        files = {file["path"]: file["content"] for file in skill.get("files") or []}
        try:
            entries = declarations(skill)
        except ValueError as exc:
            raise SheetsMcpError("invalid_skill_manifest") from exc
        if not isinstance(entries, dict) or len(entries) > 24:
            raise SheetsMcpError("invalid_skill_manifest")
        for name, entry in entries.items():
            path = entry.get("path") if isinstance(entry, dict) else None
            if not TOOL_NAME.fullmatch(name) or not isinstance(path, str) or not SCRIPT_PATH.fullmatch(path) or path not in files:
                raise SheetsMcpError("invalid_skill_manifest")
            from .tool_packages import normalize
            try:
                normalize(entry.get("packages",{}))
            except ValueError:
                raise SheetsMcpError("invalid_tool_dependencies") from None
            schema = entry.get("input_schema")
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise SheetsMcpError("invalid_skill_manifest")
            tool_schema.validate(schema)
            if "output_schema" in entry:
                tool_schema.validate(entry["output_schema"])
            wheels = entry.get("wheels", [])
            if (not isinstance(wheels,list) or len(wheels)>12 or not all(
                    isinstance(w,str) and re.fullmatch("[0-9a-f]{64}",w) for w in wheels)):
                raise SheetsMcpError("invalid_tool_dependencies")
            includes = entry.get("includes", [])
            operations = entry.get("operations", [])
            if (not isinstance(includes, list) or len(includes) > 9
                    or not all(isinstance(item, str) and SCRIPT_PATH.fullmatch(item) and item in files for item in includes)
                    or path in includes or len(set(includes)) != len(includes)
                    or not isinstance(operations, list) or len(operations) > 128
                    or not all(isinstance(item, str) and OPERATION_NAME.fullmatch(item) for item in operations)
                    or (includes and not operations)):
                raise SheetsMcpError("invalid_skill_manifest")
            if {"gateway.http","gateway.media","gateway.secret"}.intersection(operations):
                raise SheetsMcpError("skill_operation_denied")
            from . import secret_contract
            secret_contract.validate(entry)
            if "tests" in entry or "mocks" in entry:
                from .tool_testing import cases
                cases(entry)
            # Installed standalone memory wrappers are superseded by the built-in protocol.
            if operations and set(operations)<={"memory.read","memory.write","memory.update"}:
                continue
            alias = name if skill["id"] in {BANK_SKILL_ID, TERMINAL_SKILL_ID} and operations else f"skill_{position}_{name[:52]}"
            if alias in result:
                raise SheetsMcpError("duplicate_skill_tool")

            sources = [{"path": item, "source": files[item]} for item in [*includes, path]]

            async def invoke(arguments, sources=sources, input_schema=schema, operations=operations,
                             skill_id=skill["id"], entry_name=name, declaration=entry):
                if not matches_input(arguments, input_schema):
                    raise SheetsMcpError("invalid_skill_arguments")
                if operations and bridge is None:
                    raise SheetsMcpError("skill_bridge_unavailable")
                bound = bridge.bind(skill_id, operations) if operations else None
                if hasattr(runner, "for_tool"):
                    scoped = runner.for_tool(skill_id, entry_name, declaration, sources)
                    payload = {"entry": entry_name, "arguments": arguments} if operations else arguments
                    result = await scoped.workflow(sources, payload, bound)
                elif not operations:
                    result = await runner.run(sources[-1]["source"], arguments)
                else:
                    result = await runner.workflow(sources, {"entry":entry_name,"arguments":arguments}, bound)
                if not isinstance(result,dict) or ("error" not in result and not (result.get("background") and result.get("job_id")) and not tool_schema.matches(result, declaration.get("output_schema",{}))):
                    raise SheetsMcpError("invalid_skill_response")
                return result

            description = f"{skill['name']} · {entry.get('description') or name}"
            from .plan_lookup import READ_OPERATIONS
            safe = bool(operations) and set(operations)<=READ_OPERATIONS
            result[alias] = ServiceTool(tool_spec(alias, description, schema), invoke, read_only=safe)
    return result


async def skill_tools(connectors, owner_id, service, skills, *, bridge=None, runner=None):
    result = script_tools(skills, bridge, runner) if runner is not None else {}
    if skills:
        packages = {
            skill["id"]: {"SKILL.md": skill["content"], **{
                file["path"]: file["content"] for file in skill.get("files") or []
            }} for skill in skills
        }

        async def read_file(arguments):
            skill_id, path = arguments.get("skill_id"), arguments.get("path")
            if not isinstance(skill_id, str) or not isinstance(path, str):
                raise SheetsMcpError("invalid_tool_arguments")
            files = packages.get(skill_id, {})
            if path not in files:
                raise SheetsMcpError("skill_file_not_found")
            verify_only = arguments.get("verify_only", False)
            if not isinstance(verify_only, bool):
                raise SheetsMcpError("invalid_tool_arguments")
            content = files[path]
            if verify_only:
                return {"skill_id": skill_id, "path": path, "readable": True, "nonempty": bool(content.strip())}
            return {"skill_id": skill_id, "path": path, "content": content}

        name = "service_skill_read_file"
        result[name] = ServiceTool(tool_spec(name,
            "Read one text file from an attached skill using its listed skill_id and exact relative path. "
            "Use verify_only=true to test access without returning content. Keep credentials out of replies.",
            {"type": "object", "properties": {"skill_id": {"type": "string"}, "path": {"type": "string"},
                                             "verify_only": {"type": "boolean"}},
             "required": ["skill_id", "path"], "additionalProperties": False}), read_file)
    bindings = normalize_mcp_bindings(service.get("mcp_bindings"), service.get("mcp_connection_ref"))
    for position, binding in enumerate(bindings, start=1):
        name = binding["id"]
        ref = binding.get("connection_ref")
        connector = connectors.get(name)
        if not connector or not ref or (name == "google-sheets" and any(item["id"] == BANK_SKILL_ID for item in skills)):
            continue
        client = connector.client
        try:
            remote_tools = await client.list_tools(owner_id, ref)
        except (SheetsMcpError, aiohttp.ClientError, TimeoutError, ValueError) as exc:
            log.warning("Service MCP discovery failed for connector %s: %s", name, type(exc).__name__)
            continue
        for remote in remote_tools:
            if not isinstance(remote, dict):
                continue
            tool_name = remote.get("name")
            schema = remote.get("inputSchema")
            if not isinstance(tool_name, str) or tool_name not in connector.allowed_tools or not isinstance(schema, dict) or schema.get("type") != "object":
                continue
            # Row growth is a declared script operation, never a direct model action.
            if name == "google-sheets" and tool_name == "sheets_ensure_row":
                continue
            if not TOOL_NAME.fullmatch(tool_name):
                continue
            alias = f"mcp_{position}_{tool_name[:52]}"
            if alias in result:
                continue

            async def invoke(arguments, client=client, ref=ref, tool_name=tool_name):
                return await client.call_tool(owner_id, ref, tool_name, arguments)

            description = str(remote.get("description") or tool_name)[:600]
            from .plan_lookup import READ_METHODS
            safe = name=="google-sheets" and tool_name in READ_METHODS
            result[alias] = ServiceTool(tool_spec(alias, description, schema), invoke, (name,tool_name,ref), safe)
    return result
