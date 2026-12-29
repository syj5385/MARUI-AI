"""Skill package loading, script validation and execution for all channels."""
from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import aiohttp

from .store import encoded
from . import tool_schema
from .sheets_mcp_client import SheetsMcpError
from .skill_format import declarations

READ_METHODS = frozenset({"sheets_read_range","sheets_list_tabs","sheets_list_spreadsheets"})
READ_OPERATIONS = frozenset({"state.get","state.list","gateway.state.get","gateway.state.list","memory.read","context",
                             *("mcp.google-sheets."+method for method in READ_METHODS)})

TERMINAL_SKILL_ID = "terminal"
TERMINAL_DIRECTORY = Path(__file__).with_name("builtin_skills") / "terminal"
TOOL_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
SCRIPT_PATH = re.compile(r"scripts/[A-Za-z0-9_-]+\.(?:py|js)")
OPERATION_NAME = re.compile(r"(context|gateway\.[A-Za-z0-9_.-]+|state\.(get|put|list)|memory\.(read|update|write)|terminal\.run|web\.(search|open)|mcp\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)")


@dataclass(frozen=True)
class Tool:
    spec: dict
    handler: Callable[[dict], Awaitable[dict]]
    remote: tuple[str, str, str] | None = None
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


def terminal_skill():
    return skill_package(TERMINAL_SKILL_ID, "Terminal", TERMINAL_DIRECTORY)


def default_skills():
    return [terminal_skill()]


def has_web_tools(skills):
    return any({"web.search","web.open"} <= {op for entry in declarations(skill).values()
                 for op in entry.get("operations",[])} for skill in skills)


def tool_spec(name, description, schema):
    return {"type": "function", "name": name, "description": description, "inputSchema": schema}


def matches_input(value, schema):
    tool_schema.validate(schema)
    return tool_schema.matches(value, schema)


def script_tools(skills, bridge=None, runner=None, *, reserved_ids=(TERMINAL_SKILL_ID,)):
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
            alias = name if skill["id"] in reserved_ids and operations else f"skill_{position}_{name[:52]}"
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
            safe = bool(operations) and set(operations)<=READ_OPERATIONS
            result[alias] = Tool(tool_spec(alias, description, schema), invoke, read_only=safe)
    return result
