"""Resolve a service's configured skills and operator-registered MCP connections."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import aiohttp

from .connectors import Connector, load_connectors
from .managed_services import normalize_mcp_bindings
from .sheets_mcp_client import SheetsMcpError
from .skill_runtime import (
    TERMINAL_SKILL_ID, TOOL_NAME,
    Tool as ServiceTool, default_skills, script_tools as compile_tools,
    skill_package, terminal_skill, tool_spec,
)

log = logging.getLogger(__name__)
BANK_SKILL_ID = "google-sheet-bank-account"
BANK_DIRECTORY = Path(__file__).with_name("legacy") / "google_sheet_bank_account"
BANK_PACKAGE_VERSION = 2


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


def selected_service_skills(stored, service):
    skills = default_skills() if stored is None else json.loads(stored)
    available = {item["id"]: item for item in skills}
    ids = json.loads(service.get("skill_ids") or "[]")
    return [available[item] for item in ids if item in available]


def script_tools(skills, bridge=None, runner=None):
    """Preserve historical aliases for managed packages only."""
    return compile_tools(skills, bridge, runner, reserved_ids=(BANK_SKILL_ID, TERMINAL_SKILL_ID))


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
