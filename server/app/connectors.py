"""Operator-registered MCP connectors shared across channels."""
import json
import os
from dataclasses import dataclass, field

from .general_fact_policy import valid_fields
from .sheets_mcp_client import SheetsMcpClient
from .skill_runtime import TOOL_NAME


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
