"""ACP client for owner-scoped Antigravity chats."""
import asyncio
import itertools
import json
import os
from pathlib import Path
import re
import secrets

from .approvals import proposal
from .attachments import IMAGE_RPC_LIMIT, reply_image
from .backend import BackendError, RPC_TIMEOUT, backend_message
from . import markdown_edit, task_progress
from .general_memory_tools import GENERAL_MEMORY_TOOLS

WORKSPACE = "/workspace"
PRODUCT_GUIDE = WORKSPACE + "/marui-docs/antigravity/SKILL.md"
SETUP = {"cwd": WORKSPACE, "mcpServers": []}
CATEGORIES = {"model", "thought_level", "reasoning_effort", "thinking", "thinking_level", "reasoning"}
SAVED_IMAGE = re.compile(
    r"(?<![\w/])(?:file://)?/state/agy/\.gemini/antigravity-cli/brain/"
    r"(?P<session>[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/"
    r"(?P<name>[a-z0-9][a-z0-9_.-]{0,179}\.(?:jpe?g|png|webp|gif))(?=$|[\s)\]>`\"',.])",
    re.IGNORECASE | re.ASCII,
)
PERMISSION_FAILURE = re.compile(r"permission[_ ]denied|permission[^\n]{0,50}denied by policy|blocked by (?:the )?permission policy", re.I)
MARUI_TERMINAL_TITLE = re.compile(r"Run (?:mcp_marui(?:_[0-9a-f]{8})?_terminal|marui(?:_[0-9a-f]{8})?/terminal)")
MARUI_MEMORY_TITLE = re.compile(
    r"Run (?:mcp_marui(?:_[0-9a-f]{8})?_|marui(?:_[0-9a-f]{8})?/)"
    r"(?:library_[0-9a-f]{24}|tool_(?:search|describe|call|develop)|report_progress|general_(?:memory_(?:search|read|write)|fact_lookup|markdown_edit)|workspace_(?:read_file|apply_patch))"
)


def read_product_guide(tool):
    if tool.get("kind") != "read" or not isinstance(tool.get("rawInput"), dict):
        return False
    paths = [value for name, value in tool["rawInput"].items()
             if name.replace("_", "").lower() in {"path", "paths", "filepath", "filepaths", "absolutepath", "filename", "targetfile"}]
    return bool(paths) and all(path == PRODUCT_GUIDE for path in paths)


def marui_terminal_bridge(tool):
    arguments = tool.get("rawInput")
    title = tool.get("title")
    return (tool.get("kind") == "other" and isinstance(title, str) and MARUI_TERMINAL_TITLE.fullmatch(title) is not None
            and isinstance(arguments, dict) and isinstance(arguments.get("command"), str)
            and set(arguments) <= {"command", "toolSummary"})


class ACPConnection:
    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.ids = itertools.count(1)
        self.pending = {}
        self.updates = {}
        self.approvals = {}
        self.terminal_bridges = set()
        self.memory_bridges = set()
        self.general_approvals = set()
        self.denials = {}
        self.permission_tools = {}
        self.tool_calls = {}
        self.general_context = {}
        self.context_usage = {}
        self.requests = set()
        self.write_lock = asyncio.Lock()
        self.reader_task = asyncio.create_task(self.read())

    async def write(self, **message):
        async with self.write_lock:
            try:
                self.writer.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
                await asyncio.wait_for(self.writer.drain(), RPC_TIMEOUT)
            except (OSError, TimeoutError) as exc:
                raise BackendError("antigravity_disconnected", 502) from exc

    async def call(self, method, params, *, timeout=RPC_TIMEOUT):
        request_id = next(self.ids)
        future = asyncio.get_running_loop().create_future()
        self.pending[request_id] = future
        try:
            await self.write(id=request_id, method=method, params=params)
            return await asyncio.wait_for(future, timeout)
        except TimeoutError as exc:
            raise BackendError("antigravity_timeout", 504) from exc
        finally:
            self.pending.pop(request_id, None)
            if not future.done():
                future.cancel()

    async def read(self):
        try:
            while line := await self.reader.readline():
                msg = json.loads(line)
                method, request_id = msg.get("method"), msg.get("id")
                params = msg.get("params") or {}
                if method and request_id is not None:
                    if method == "session/request_permission":
                        task = asyncio.create_task(self.permission(request_id, params))
                        self.requests.add(task)
                        task.add_done_callback(self.requests.discard)
                    else:
                        await self.write(id=request_id, error={"code": -32601, "message": "Unavailable"})
                elif method == "session/update":
                    sid = params.get("sessionId")
                    update = params.get("update") or {}
                    kind = update.get("sessionUpdate")
                    if kind in {"context_compacted", "context_compaction"}:
                        self.general_context.pop(sid, None)
                    elif kind == "usage_update" and sid in self.updates and type(update.get("used")) is int:
                        used = update["used"]
                        previous = self.context_usage.get(sid)
                        if previous is not None and used < previous:
                            self.general_context.pop(sid, None)
                        self.context_usage[sid] = used
                    blocked = self.denials.get(sid)
                    if blocked and update.get("sessionUpdate") == "tool_call_update" and update.get("status") == "failed":
                        call_id = update.get("toolCallId")
                        result = {key: update[key] for key in ("rawOutput", "content", "error") if key in update}
                        if call_id not in self.permission_tools.get(sid, ()) and PERMISSION_FAILURE.search(json.dumps(result)[:8000]):
                            await blocked("approval_policy_denied")
                    if (blocked or sid in self.approvals) and update.get("sessionUpdate") in {"tool_call", "tool_call_update"}:
                        call_id = update.get("toolCallId")
                        calls = self.tool_calls.setdefault(sid, {})
                        if isinstance(call_id, str) and (call_id in calls or len(calls) < 128):
                            calls.setdefault(call_id, {}).update({key: update[key] for key in
                                ("title", "kind", "rawInput", "locations", "content") if key in update})
                    callback = self.updates.get(sid)
                    if callback:
                        await callback(update)
                elif isinstance(request_id, int):
                    future = self.pending.get(request_id)
                    if future and not future.done():
                        if "error" in msg:
                            code = (msg["error"] or {}).get("code")
                            if code == -32000:
                                error = BackendError("antigravity_sign_in_required", 503)
                            elif code == -32601:
                                error = BackendError("antigravity_operation_unsupported", 501)
                            else:
                                error = BackendError("antigravity_rejected", 502)
                            error.backend_message = backend_message(msg["error"])
                            future.set_exception(error)
                        else:
                            future.set_result(msg.get("result") or {})
        except (OSError, ValueError, AttributeError, BackendError):
            pass
        finally:
            tasks = tuple(self.requests)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for future in self.pending.values():
                if not future.done():
                    future.set_exception(BackendError("antigravity_disconnected", 502))

    async def permission(self, request_id, params):
        options = {item.get("kind"): item.get("optionId") for item in params.get("options", []) if isinstance(item, dict)}
        option = options.get("reject_once")
        sid = params.get("sessionId")
        handler = self.approvals.get(sid)
        tool = params.get("toolCall")
        blocked = self.denials.get(sid)
        if isinstance(tool, dict) and isinstance(tool.get("toolCallId"), str) and blocked:
            tool = self.tool_calls.get(sid, {}).get(tool["toolCallId"], {}) | tool
        reason = None
        if (blocked and sid not in self.general_approvals and options.get("allow_once")
                and isinstance(tool, dict) and read_product_guide(tool)):
            option = options["allow_once"]
        elif sid in self.terminal_bridges and options.get("allow_once") and isinstance(tool, dict) and marui_terminal_bridge(tool):
            # The authenticated broker separately approves execution of the actual shell command.
            option = options["allow_once"]
        elif (sid in self.memory_bridges and options.get("allow_once") and isinstance(tool, dict)
              and tool.get("kind") == "other" and isinstance(tool.get("title"), str)
              and MARUI_MEMORY_TITLE.fullmatch(tool["title"])):
            option = options["allow_once"]
        elif isinstance(tool, dict) and tool.get("kind") in {"execute", "edit", "delete", "move"}:
            reason = "runner_required"
        elif handler and options.get("allow_once") and isinstance(tool, dict):
            details = {key: tool[key] for key in ("kind", "rawInput", "locations", "content") if key in tool}
            requested = proposal(tool.get("title") or "Antigravity 도구 실행", details)
            if requested is None or not details:
                reason = "approval_unavailable"
            elif await handler(requested, tool):
                option = options["allow_once"]
        elif blocked:
            reason = "approval_operator_required" if handler is None and options.get("allow_once") else "approval_unavailable"
        if blocked and reason:
            await blocked(reason)
        if blocked and option != options.get("allow_once") and isinstance(tool, dict) and isinstance(tool.get("toolCallId"), str):
            self.permission_tools.setdefault(sid, set()).add(tool["toolCallId"])
        outcome = {"outcome": "selected", "optionId": option} if option else {"outcome": "cancelled"}
        try:
            await self.write(id=request_id, result={"outcome": outcome})
        except BackendError:
            pass

    async def stop(self):
        self.writer.close()
        self.reader_task.cancel()
        await asyncio.gather(self.reader_task, return_exceptions=True)
        try:
            await self.writer.wait_closed()
        except OSError:
            pass


def public_options(values):
    options = []
    for value in values:
        category = (value.get("category") or value.get("id") or "").replace("-", "_")
        if category not in CATEGORIES or value.get("type") != "select":
            continue
        choices = []
        for option in value.get("options", []):
            for item in option.get("options", [option]):
                if isinstance(item.get("value"), str):
                    choices.append({"value": item["value"], "name": item.get("name") or item["value"]})
        options.append({
            "id": value["id"], "category": "model" if category == "model" else "reasoning",
            "current_value": value.get("currentValue"), "choices": choices,
        })
    return options


class Antigravity:
    def __init__(self, socket=None, owner=None):
        self.socket = socket or os.getenv("ANTIGRAVITY_SOCKET")
        self.owner = owner or os.getenv("ANTIGRAVITY_OWNER_ID")
        self.connection = None
        self.capabilities = {}
        self.loaded = {}
        self.tool_tokens = {}
        self.memory_tokens = {}
        self.memory_specs = {}
        self.terminal_enabled = bool(os.getenv("ANTIGRAVITY_TERMINAL_SOCKET"))
        self.lock = asyncio.Lock()

    def allowed(self, owner, granted=False):
        return bool(self.socket and (granted or self.owner == owner))

    def require_owner(self, owner, granted=False):
        if not self.socket:
            raise BackendError("antigravity_disabled", 503)
        if not self.allowed(owner, granted):
            raise BackendError("antigravity_owner_required", 403)

    @property
    def image_input(self):
        return self.capabilities.get("promptCapabilities", {}).get("image") is True

    async def connect(self):
        async with self.lock:
            if self.connection and not self.connection.reader_task.done():
                return self.connection
            if self.connection:
                await self.connection.stop()
            self.loaded.clear()
            self.tool_tokens.clear()
            self.memory_tokens.clear()
            self.memory_specs.clear()
            try:
                streams = await asyncio.wait_for(asyncio.open_unix_connection(self.socket, limit=IMAGE_RPC_LIMIT), RPC_TIMEOUT)
            except (OSError, TimeoutError) as exc:
                raise BackendError("antigravity_unavailable", 503) from exc
            connection = ACPConnection(*streams)
            try:
                result = await connection.call("initialize", {
                    "protocolVersion": 1, "clientCapabilities": {},
                    "clientInfo": {"name": "llm-gateway", "version": "1.0"},
                })
                if result.get("protocolVersion") != 1:
                    raise BackendError("antigravity_protocol_unsupported", 503)
                self.capabilities = result.get("agentCapabilities", {})
            except BaseException:
                await connection.stop()
                raise
            self.connection = connection
            return connection

    async def open(self, *, old=None, fork=False, tools=False, memory_tools=False, memory_specs=None):
        connection = await self.connect()
        tools = tools and self.terminal_enabled
        memory_tools = memory_tools and self.terminal_enabled
        if old and not fork and old in self.loaded:
            if (old in self.tool_tokens) == tools and (old in self.memory_tokens) == memory_tools and self.memory_specs.get(old) == memory_specs:
                return old, self.loaded[old]
            await self.close(old)
        if fork:
            if old not in self.loaded:
                await self.open(old=old, tools=tools, memory_tools=memory_tools, memory_specs=memory_specs)
            method = "session/fork"
        elif old:
            # Resume avoids replaying private history when reconnecting.
            method = "session/resume" if "resume" in self.capabilities.get("sessionCapabilities", {}) else "session/load"
        else:
            method = "session/new"
        setup = SETUP | ({"sessionId": old} if old else {})
        token = secrets.token_urlsafe(32) if tools else None
        memory_token = secrets.token_urlsafe(32) if memory_tools else None
        env = []
        if token:
            env.append({"name": "MARUI_TERMINAL_TOKEN", "value": token})
        if memory_token:
            specs = [{key: value for key, value in tool.items() if key != "type"} for tool in (memory_specs if memory_specs is not None else [*GENERAL_MEMORY_TOOLS, markdown_edit.SPEC, task_progress.SPEC])]
            env.extend([
                {"name": "MARUI_MEMORY_TOKEN", "value": memory_token},
                {"name": "MARUI_MEMORY_TOOLS", "value": json.dumps(specs)},
            ])
        if env:
            setup["mcpServers"] = [{"name": "marui", "command": "/usr/local/bin/python", "args": ["/opt/agy/terminal.py"],
                                    "env": env}]
        result = await connection.call(method, setup)
        sid = result.get("sessionId") if not old or fork else old
        if not isinstance(sid, str) or not sid or (fork and sid == old):
            raise BackendError("antigravity_invalid_session", 502)
        self.loaded[sid] = public_options(result.get("configOptions") or [])
        if token:
            self.tool_tokens[sid] = token
        if memory_token:
            self.memory_tokens[sid] = memory_token
            self.memory_specs[sid] = memory_specs
        return sid, self.loaded[sid]

    async def configure(self, sid, *, model=None, reasoning=None):
        connection = await self.connect()
        for category, requested in (("model", model), ("reasoning", reasoning)):
            if requested is None:
                continue
            option = next((item for item in self.loaded[sid] if item["category"] == category), None)
            if not option or requested not in {choice["value"] for choice in option["choices"]}:
                raise BackendError("antigravity_option_unavailable", 422)
            if requested == option["current_value"]:
                continue
            result = await connection.call("session/set_config_option", {
                "sessionId": sid, "configId": option["id"], "value": requested,
            })
            self.loaded[sid] = public_options(result.get("configOptions") or [])
        return self.loaded[sid]

    async def close(self, sid):
        connection = await self.connect()
        if sid in self.loaded:
            await connection.call("session/close", {"sessionId": sid})
            del self.loaded[sid]
            self.tool_tokens.pop(sid, None)
            self.memory_tokens.pop(sid, None)
            self.memory_specs.pop(sid, None)
            connection.general_context.pop(sid, None)
            connection.context_usage.pop(sid, None)

    async def delete(self, sid):
        try:
            await self.close(sid)
        except BackendError:
            return False
        return (await self.control({"delete": sid}, timeout=15)).get("deleted") is True

    async def control(self, request, timeout):
        if not self.socket:
            return {}
        try:
            async with asyncio.timeout(timeout):
                reader, writer = await asyncio.open_unix_connection(
                    Path(self.socket).with_name("control.sock"), limit=IMAGE_RPC_LIMIT,
                )
                try:
                    writer.write(json.dumps(request).encode() + b"\n")
                    await writer.drain()
                    result = json.loads(await reader.readline())
                    return result if isinstance(result, dict) else {}
                finally:
                    writer.close()
                    await writer.wait_closed()
        except (OSError, TimeoutError, ValueError):
            return {}

    async def saved_images(self, sid, output, images=()):
        found = list(images)
        names = dict.fromkeys(match["name"] for match in SAVED_IMAGE.finditer(output) if match["session"] == sid)
        for name in list(names)[:4]:
            if len(found) >= 4:
                break
            result = await self.control({"image": {"session": sid, "name": name}}, timeout=5)
            image = reply_image(result.get("data"))
            if image is not None and image not in found:
                found.append(image)
        return found

    async def prompt(self, sid, blocks, update, cancel, timeout, approval=None, blocked=None, allow_terminal_bridge=False,
                     base_context=None, general_approvals=False, allow_memory_bridge=False):
        connection = await self.connect()
        if cancel.is_set():
            return "cancelled"
        if not self.image_input and any(block["type"] == "image" for block in blocks):
            raise BackendError("model_image_input_unsupported", 422)
        connection.updates[sid] = update
        if approval:
            connection.approvals[sid] = approval
        if general_approvals:
            connection.general_approvals.add(sid)
        if blocked:
            connection.denials[sid] = blocked
        if allow_terminal_bridge:
            connection.terminal_bridges.add(sid)
        if allow_memory_bridge:
            connection.memory_bridges.add(sid)
        if base_context:
            previous = connection.general_context.get(sid, set())
            blocks = [*blocks, *({"type": "text", "text": message} for revision, message in base_context.items()
                                 if revision not in previous)]
            connection.general_context[sid] = set(base_context)
        request = asyncio.create_task(connection.call("session/prompt", {
            "sessionId": sid, "prompt": blocks,
        }, timeout=timeout))
        signal = asyncio.create_task(cancel.wait())
        try:
            await asyncio.wait({request, signal}, return_when=asyncio.FIRST_COMPLETED)
            if signal.done() and not request.done():
                await connection.write(method="session/cancel", params={"sessionId": sid})
            reason = (await request).get("stopReason")
            if reason not in {"end_turn", "stop_sequence", "max_tokens"}:
                connection.general_context.pop(sid, None)
            return reason
        except (asyncio.CancelledError, BackendError):
            if not connection.reader_task.done():
                # Drop uncertain in-flight ACP work so it cannot contaminate another turn.
                await connection.stop()
            raise
        finally:
            connection.updates.pop(sid, None)
            connection.approvals.pop(sid, None)
            connection.terminal_bridges.discard(sid)
            connection.memory_bridges.discard(sid)
            connection.general_approvals.discard(sid)
            connection.denials.pop(sid, None)
            connection.permission_tools.pop(sid, None)
            connection.tool_calls.pop(sid, None)
            request.cancel()
            signal.cancel()
            await asyncio.gather(request, signal, return_exceptions=True)

    async def stop(self):
        if self.connection:
            await self.connection.stop()
