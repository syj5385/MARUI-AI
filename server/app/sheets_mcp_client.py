"""Streamable HTTP MCP client for GoogleSheetsMCP bound per (owner_id, connection_ref)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

import aiohttp


class SheetsMcpError(Exception):
    def __init__(self, code: str, message: str = "", data: dict | None = None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.data = data or {}


def mint_mcp_user_token(signing_key: str, owner_id: str, connection_ref: str, *, ttl_seconds: int = 300, context: dict | None = None) -> str:
    now = time.time()
    payload = {
        "sub": owner_id,
        "conn": connection_ref,
        "iat": int(now),
        "exp": int(now + ttl_seconds),
    }
    if context is not None:
        payload["context"] = context
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(signing_key.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"mcptok_{body}.{sig_b64}"


class SheetsMcpClient:
    """Calls GoogleSheetsMCP over Streamable HTTP /mcp with per-user auth and session binding."""

    def __init__(
        self,
        url: str | None = None,
        signing_key: str | None = None,
        *,
        timeout: float = 20.0,
        transport: Any = None,
        context: dict | None = None,
    ):
        self.url = url or os.getenv("SHEETS_MCP_URL", "http://sheets-mcp:8080/mcp")
        self.signing_key = signing_key if signing_key is not None else os.getenv("SHEETS_MCP_SIGNING_KEY", "")
        self.timeout = timeout
        # Optional async callable transport(headers, payload) -> (status, resp_headers, resp_json) for tests
        self._transport = transport
        self.context = context
        self._sessions: dict[tuple[str, str], str] = {}
        self._req_id = 0

    def _next_id(self) -> int:
        self._req_id += 1
        return self._req_id

    def _auth_header(self, owner_id: str, connection_ref: str) -> str:
        if not self.signing_key:
            raise SheetsMcpError("mcp_signing_key_unconfigured", "SHEETS_MCP_SIGNING_KEY is not configured")
        return "Bearer " + mint_mcp_user_token(self.signing_key, owner_id, connection_ref, context=self.context)

    async def _post(self, headers: dict[str, str], payload: dict[str, Any]) -> tuple[int, dict[str, str], dict[str, Any]]:
        if self._transport is not None:
            return await self._transport(headers, payload)
        client_timeout = aiohttp.ClientTimeout(total=self.timeout)
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            async with session.post(self.url, headers=headers, json=payload, allow_redirects=False) as resp:
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                body = await resp.json() if resp.content_length != 0 and resp.status != 202 else {}
                return resp.status, resp_headers, body

    async def ensure_session(self, owner_id: str, connection_ref: str) -> str:
        key = (owner_id, connection_ref)
        cached = self._sessions.get(key)
        if cached:
            return cached
        auth = self._auth_header(owner_id, connection_ref)
        status, resp_headers, body = await self._post(
            {"Authorization": auth, "Content-Type": "application/json", "Accept": "application/json"},
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "llm-gateway", "version": "1.0.0"},
                },
            },
        )
        if status >= 400 or "error" in body:
            err = body.get("error") if isinstance(body, dict) else {}
            raise SheetsMcpError("mcp_initialize_failed", str(err), body if isinstance(body, dict) else {})
        session_id = resp_headers.get("mcp-session-id")
        if not session_id:
            raise SheetsMcpError("mcp_session_missing", "MCP server did not return Mcp-Session-Id")
        await self._post(
            {"Authorization": auth, "Mcp-Session-Id": session_id, "Content-Type": "application/json"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        self._sessions[key] = session_id
        return session_id

    async def call_tool(self, owner_id: str, connection_ref: str, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        session_id = await self.ensure_session(owner_id, connection_ref)
        auth = self._auth_header(owner_id, connection_ref)
        status, _, body = await self._post(
            {
                "Authorization": auth,
                "Mcp-Session-Id": session_id,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
        )
        if status == 401:
            # Session may have expired on server restart; retry once with a fresh session.
            self._sessions.pop((owner_id, connection_ref), None)
            session_id = await self.ensure_session(owner_id, connection_ref)
            status, _, body = await self._post(
                {
                    "Authorization": auth,
                    "Mcp-Session-Id": session_id,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": arguments},
                },
            )
        if status >= 400:
            raise SheetsMcpError("mcp_http_error", f"HTTP {status}", body if isinstance(body, dict) else {})
        if "error" in body:
            err = body["error"]
            raise SheetsMcpError(
                str(err.get("message") or "mcp_tool_error"),
                str(err.get("message") or "mcp_tool_error"),
                err.get("data") if isinstance(err.get("data"), dict) else {},
            )
        result = body.get("result") or {}
        if result.get("isError"):
            raise SheetsMcpError("mcp_tool_failed", json.dumps(result, ensure_ascii=False))
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            return structured
        content = result.get("content") or []
        if content and isinstance(content[0], dict) and content[0].get("type") == "text":
            return json.loads(content[0]["text"])
        return result

    async def list_tools(self, owner_id: str, connection_ref: str) -> list[dict[str, Any]]:
        for attempt in range(2):
            session = await self.ensure_session(owner_id, connection_ref)
            status, _, body = await self._post(
                {
                    "Authorization": self._auth_header(owner_id, connection_ref),
                    "Mcp-Session-Id": session,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                {"jsonrpc": "2.0", "id": self._next_id(), "method": "tools/list"},
            )
            if status == 401 and attempt == 0:
                self._sessions.pop((owner_id, connection_ref), None)
                continue
            tools = (body.get("result") or {}).get("tools")
            if status >= 400 or "error" in body or not isinstance(tools, list):
                raise SheetsMcpError("mcp_tool_discovery_failed")
            return tools

    async def list_spreadsheets(self, owner_id: str, connection_ref: str) -> list[str]:
        result = await self.call_tool(owner_id, connection_ref, "sheets_list_spreadsheets", {})
        ids = result.get("spreadsheet_ids")
        if not isinstance(ids, list) or not all(isinstance(item, str) and item.strip() for item in ids):
            raise SheetsMcpError("mcp_invalid_spreadsheet_list", "MCP 서버의 문서 목록 응답이 올바르지 않습니다.")
        return ids

    async def list_tabs(self, owner_id: str, connection_ref: str, spreadsheet_id: str) -> dict[str, Any]:
        return await self.call_tool(owner_id, connection_ref, "sheets_list_tabs", {"spreadsheet_id": spreadsheet_id})

    async def create_tab(
        self,
        owner_id: str,
        connection_ref: str,
        spreadsheet_id: str,
        title: str,
        *,
        row_count: int = 100,
        column_count: int = 26,
    ) -> dict[str, Any]:
        return await self.call_tool(
            owner_id,
            connection_ref,
            "sheets_create_tab",
            {"spreadsheet_id": spreadsheet_id, "title": title, "row_count": row_count, "column_count": column_count},
        )

    async def read_range(
        self,
        owner_id: str,
        connection_ref: str,
        spreadsheet_id: str,
        range_a1: str,
        *,
        value_render_option: str = "UNFORMATTED_VALUE",
    ) -> dict[str, Any]:
        return await self.call_tool(
            owner_id,
            connection_ref,
            "sheets_read_range",
            {"spreadsheet_id": spreadsheet_id, "range": range_a1, "value_render_option": value_render_option},
        )

    async def batch_update(
        self,
        owner_id: str,
        connection_ref: str,
        spreadsheet_id: str,
        updates: list[dict[str, Any]],
        *,
        value_mode: str = "raw",
    ) -> dict[str, Any]:
        return await self.call_tool(
            owner_id,
            connection_ref,
            "sheets_batch_update",
            {"spreadsheet_id": spreadsheet_id, "updates": updates, "value_mode": value_mode},
        )
