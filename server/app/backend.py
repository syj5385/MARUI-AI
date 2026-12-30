"""One stdio connection to the pinned Codex app-server protocol."""
import asyncio
import itertools
import json
import logging
import os
import re
import shutil
from pathlib import Path

from .attachments import IMAGE_RPC_LIMIT
from .isolation import verify_sandbox

log = logging.getLogger(__name__)
RPC_TIMEOUT = float(os.getenv("RPC_TIMEOUT_SECONDS", "20"))
WORKSPACE = Path(os.getenv("WORKSPACE_DIR", "/workspace"))
CODEX_VERSION = "0.169.1"
TERMINAL_TOOL = "marui_terminal"
TERMINAL_SPEC = {
    "type": "function",
    "name": TERMINAL_TOOL,
    "description": "Run Bash as root in the connected Ubuntu Runner at /workspace. General chat, including Plan, need no shell or file approval.",
    "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}},
                    "required": ["command"], "additionalProperties": False},
}


def backend_message(error):
    """Keep provider-facing text only. Never forward RPC data, headers or traces."""
    if isinstance(error, dict):
        message = error.get("message")
        detail = error.get("additionalDetails")
        if isinstance(detail, str) and detail.strip() and (
            not message or str(message).lower().startswith(("reconnecting", "retrying"))
        ):
            message = detail
    else:
        message = error
    if not isinstance(message, str) or not message.strip():
        return None
    text = message.strip()
    if re.search(r"(?i)authorization\s*:|bearer\s+|\bsk-[\w-]{12,}|(?:api[_-]?key|password|token)[\"']?\s*[:=]|"
                 r"traceback \(|-----BEGIN |(?:https?://[^\s]+\?)", text):
        return None
    return text[:1500] + ("…" if len(text) > 1500 else "")


class BackendError(Exception):
    def __init__(self, code="backend_unavailable", status=503, provider_error=None):
        self.backend_message = backend_message(provider_error)
        self.code = code
        self.status = status


class Connection:
    def __init__(self, command, socket_path=None):
        self.socket_path = socket_path
        self.stream = None
        self.command = command
        self.process = None
        self.tasks = []
        self.ids = itertools.count(1)
        self.pending = {}
        self.listeners = {}
        self.tool_handlers = {}
        self.general_context = {}
        self.classifier_state = None
        self.tool_tasks = set()
        self.writer = asyncio.Lock()

    async def start(self):
        if self.socket_path:
            self.reader, self.stream = await asyncio.open_unix_connection(
                self.socket_path, limit=IMAGE_RPC_LIMIT)
            self.sink = self.stream
            self.tasks = [asyncio.create_task(self.read())]
        else:
            self.process = await asyncio.create_subprocess_exec(
                *self.command, cwd=WORKSPACE, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                limit=IMAGE_RPC_LIMIT,
            )
            self.reader, self.sink = self.process.stdout, self.process.stdin
            self.tasks = [asyncio.create_task(self.read()), asyncio.create_task(self.drain())]
        await self.call("initialize", {
            "clientInfo": {"name": "llm_gateway", "version": "1.0.0"},
            "capabilities": {"experimentalApi": True},
        })
        await self.write({"method": "initialized"})

    @property
    def alive(self):
        if self.stream is not None:
            return not self.stream.is_closing() and not self.tasks[0].done()
        return self.process is not None and self.process.returncode is None and not self.tasks[0].done()

    async def write(self, message):
        async with self.writer:
            try:
                self.sink.write(json.dumps(message).encode() + b"\n")
                await asyncio.wait_for(self.sink.drain(), RPC_TIMEOUT)
            except (OSError, TimeoutError) as exc:
                raise BackendError("backend_disconnected", 502) from exc

    async def call(self, method, params=None):
        if not self.alive:
            raise BackendError("backend_disconnected", 502)
        request_id = next(self.ids)
        future = asyncio.get_running_loop().create_future()
        self.pending[request_id] = (method, future)
        request = {"id": request_id, "method": method}
        if params is not None:
            request["params"] = params
        try:
            await self.write(request)
            return await asyncio.wait_for(future, RPC_TIMEOUT)
        except TimeoutError as exc:
            raise BackendError("rpc_timeout", 504) from exc
        finally:
            self.pending.pop(request_id, None)
            if not future.done():
                future.cancel()

    async def read(self):
        try:
            while line := await self.reader.readline():
                try:
                    message = json.loads(line)
                    if not isinstance(message, dict):
                        continue
                    await self.dispatch(message)
                except (ValueError, TypeError):
                    log.warning("Ignoring malformed app-server message")
        except (ValueError, OSError, BackendError):
            log.warning("App-server connection terminated")
        finally:
            tasks = tuple(self.tool_tasks)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for _, future in self.pending.values():
                if not future.done():
                    future.set_exception(BackendError("backend_disconnected", 502))
            for listener in self.listeners.values():
                listener.set()

    async def dispatch(self, message):
        method = message.get("method")
        request_id = message.get("id")
        payload = message.get("params") or {}
        if method and request_id is not None:
            if method == "item/tool/call" and (
                payload.get("tool") == TERMINAL_TOOL or payload.get("threadId") in self.tool_handlers
            ):
                task = asyncio.create_task(self.tool_call(request_id, payload))
                self.tool_tasks.add(task)
                task.add_done_callback(self.tool_tasks.discard)
                return
            if method in {"item/commandExecution/requestApproval", "item/fileChange/requestApproval",
                          "item/permissions/requestApproval"}:
                result = {"decision": "decline"}
                if method == "item/permissions/requestApproval":
                    result = {"permissions": {}, "scope": "turn"}
                await self.write({"id": request_id, "result": result})
            else:
                await self.write({"id": request_id, "error": {"code": -32601, "message": "Denied"}})
            return
        if method and isinstance(payload, dict):
            if method in {"thread/compacted", "thread/contextCompacted"}:
                self.general_context.pop(payload.get("threadId"), None)
                if self.classifier_state and self.classifier_state[0] == payload.get("threadId"):
                    self.classifier_state = None
            listener = self.listeners.get(payload.get("threadId"))
            if listener:
                listener.push(method, payload)
            return
        pending = self.pending.get(request_id) if isinstance(request_id, int) else None
        if pending:
            request_method, future = pending
            if future.done():
                return
            if "error" in message:
                error = message["error"]
                rpc_code = error.get("code") if isinstance(error, dict) else None
                log.warning("Codex RPC rejected method=%s rpc_code=%s", request_method,
                            rpc_code if isinstance(rpc_code, int) else "unknown")
                if rpc_code == -32001:
                    future.set_exception(BackendError("backend_overloaded", 503, error))
                else:
                    future.set_exception(BackendError("backend_rejected", 502, error))
            else:
                future.set_result(message.get("result"))

    async def tool_call(self, request_id, payload):
        handler = self.tool_handlers.get(payload.get("threadId"))
        try:
            success, output = await handler(payload) if handler else (False, "Terminal access is unavailable.")
        except (OSError, ValueError):
            success, output = False, "The sandbox could not run the command."
        try:
            await self.write({"id": request_id, "result": {
                "success": success, "contentItems": [{"type": "inputText", "text": output}],
            }})
        except BackendError:
            pass

    async def drain(self):
        while await self.process.stderr.read(16384):
            pass

    async def stop(self):
        if self.stream is not None:
            self.stream.close()
        if self.process and self.process.returncode is None:
            try:
                self.process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(self.process.wait(), 3)
            except TimeoutError:
                if self.process.returncode is None:
                    self.process.kill()
                await self.process.wait()
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)


class TurnEvents:
    METHODS = {"thread/compacted", "thread/contextCompacted", "item/agentMessage/delta", "item/started", "item/completed", "thread/tokenUsage/updated", "turn/completed", "error"}

    def __init__(self):
        self.queue = asyncio.Queue(maxsize=512)
        self.wake = asyncio.Event()
        self.overflow = False

    def set(self):
        self.wake.set()

    def push(self, method, payload):
        if method not in self.METHODS:
            return
        if not self.queue.full():
            self.queue.put_nowait((method, payload))
        else:
            self.overflow = True
        self.wake.set()

    async def get(self, connection):
        while True:
            if self.overflow:
                raise BackendError("backend_event_overflow", 502)
            if not self.queue.empty():
                return self.queue.get_nowait()
            if not connection.alive:
                raise BackendError("backend_disconnected", 502)
            self.wake.clear()
            await self.wake.wait()


class Codex:
    def __init__(self, command=None):
        self.live = os.getenv("LIVE_INFERENCE", "0") == "1" or command is not None
        self.test = command is not None
        self.socket_path = None if self.test else os.getenv("CODEX_SOCKET")
        executable = os.getenv("CODEX_PATH", "codex")
        self.command = command or [executable, "app-server", "--listen", "stdio://", "--strict-config"]
        self.connection = None
        self.lock = asyncio.Lock()
        self.restarts = 0
        self.retry_at = 0
        self.loaded = set()
        self.catalog = []
        self.catalog_until = 0
        self.policy_retry_at = 0

    async def worker_changed(self):
        """Discard the old socket and backoff after an intentional worker transition."""
        if not self.socket_path:
            return
        async with self.lock:
            await self.stop()
            self.connection = None
            self.restarts = self.retry_at = self.policy_retry_at = 0
            self.loaded.clear()
            self.catalog_until = 0

    async def verify_isolation(self):
        if self.test:
            return True
        if self.socket_path:
            try:
                async with asyncio.timeout(16):
                    reader, writer = await asyncio.open_unix_connection(self.socket_path + ".check")
                    try:
                        return await reader.readline() == b"ok\n"
                    finally:
                        writer.close()
            except (OSError, TimeoutError):
                return False
        config = Path(os.getenv("CODEX_HOME", "/state/codex")) / "config.toml"
        policy = Path("/etc/gateway/codex.toml")
        try:
            if (os.getuid() == 0 or not shutil.which(self.command[0]) or not config.is_file() or not policy.is_file()
                    or config.read_bytes() != policy.read_bytes() or os.access(config, os.W_OK)
                    or WORKSPACE.stat().st_mode & 0o222):
                log.warning("Gateway isolation: check non-root UID, Codex binary, read-only config and workspace")
                return False
        except OSError as exc:
            log.warning("Gateway isolation: cannot inspect policy (%s)", type(exc).__name__)
            return False
        return await verify_sandbox(self.command[0], WORKSPACE)

    async def get(self):
        if not self.live:
            raise BackendError("inference_disabled")
        async with self.lock:
            if self.connection and self.connection.alive:
                return self.connection
            now = asyncio.get_running_loop().time()
            if self.restarts >= 8 or now < self.retry_at:
                raise BackendError("backend_backoff")
            if self.connection:
                await self.connection.stop()
                self.connection = None
                self.restarts += 1
                self.retry_at = now + min(30, 2 ** self.restarts)
                raise BackendError("backend_backoff")
            if not self.test:
                if now < self.policy_retry_at:
                    raise BackendError("isolation_policy_unavailable")
                if not await self.verify_isolation():
                    self.policy_retry_at = now + 60
                    log.warning("Codex tool sandbox self-test failed")
                    raise BackendError("isolation_policy_unavailable")
            self.loaded.clear()
            self.catalog_until = 0
            self.connection = Connection(self.command, self.socket_path)
            try:
                await self.connection.start()
                self.restarts = 0
                self.retry_at = 0
            except asyncio.CancelledError:
                # A cancelled prefetch must never publish a half-initialized connection.
                partial, self.connection = self.connection, None
                await partial.stop()
                raise
            except (OSError, BackendError):
                await self.connection.stop()
                self.connection = None
                self.restarts += 1
                self.retry_at = now + min(30, 2 ** self.restarts)
                raise BackendError() from None
            return self.connection

    async def ready(self):
        connection = await self.get()
        account = await connection.call("account/read", {"refreshToken": False})
        if not account or (account.get("account") or {}).get("type") != "chatgpt":
            raise BackendError("codex_sign_in_required")
        return connection

    async def models(self):
        connection = await self.ready()
        now = asyncio.get_running_loop().time()
        if now >= self.catalog_until:
            cursor = None
            catalog = []
            for _ in range(20):
                page = await connection.call("model/list", {"cursor": cursor, "limit": 100})
                catalog.extend(page["data"])
                cursor = page.get("nextCursor")
                if cursor is None:
                    break
            self.catalog = catalog
            self.catalog_until = now + 60
        return self.catalog

    async def model(self, requested, effort=None):
        models = await self.models()
        configured = os.getenv("DEFAULT_MODEL")
        if requested == "codex":
            requested = configured
        for model in models:
            if (requested and requested in (model.get("model"), model["id"])) or (
                not requested and model.get("isDefault")
            ):
                levels = {entry["reasoningEffort"] for entry in model.get("supportedReasoningEfforts", [])}
                if effort and effort not in levels:
                    raise BackendError("unsupported_reasoning_effort", 422)
                return model.get("model") or model["id"]
        raise BackendError("model_not_available", 404)

    def thread_params(self, model, instructions=None):
        params = {"model": model, "cwd": str(WORKSPACE), "approvalPolicy": "never"}
        if instructions:
            params["developerInstructions"] = instructions
        return params

    async def thread(self, model, instructions=None, *, old=None, fork=False, ephemeral=False, tools=False,
                     dynamic_tools=None, load_instructions=None, classifier=False, on_ready=None):
        if classifier and (old or fork or not ephemeral or tools or dynamic_tools or load_instructions):
            raise ValueError("classifier requires a fresh tool-free ephemeral thread")
        conn = await self.ready()
        if on_ready is not None:
            on_ready()
        if old and not fork and old in self.loaded:
            return conn, old
        if load_instructions is not None:
            instructions = await load_instructions()
        params = self.thread_params(model, instructions)
        if classifier:
            # Request-scoped only. Keep developer policy and the worker sandbox intact.
            params.update(baseInstructions="Classify the request. Return JSON only.", environments=[],
                          config={"agents.enabled": False, "features.sleep_tool": False})
        if not old:
            if dynamic_tools is not None:
                if dynamic_tools:
                    params["dynamicTools"] = list(dynamic_tools)
            elif tools:
                params["dynamicTools"] = [TERMINAL_SPEC]
        if old:
            # The provider retains the conversation. Only the thread ID is used here.
            params.update(threadId=old, excludeTurns=True)
            method = "thread/fork" if fork else "thread/resume"
        else:
            params["ephemeral"] = ephemeral
            method = "thread/start"
        response = await conn.call(method, params)
        thread_id = response["thread"]["id"]
        if old and not fork and thread_id != old:
            raise BackendError("thread_mismatch", 502)
        if not ephemeral:
            self.loaded.add(thread_id)
        return conn, thread_id

    async def unload(self, thread_id):
        if thread_id in self.loaded:
            conn = await self.get()
            await conn.call("thread/unsubscribe", {"threadId": thread_id})
            self.loaded.discard(thread_id)
            conn.general_context.pop(thread_id, None)

    async def stop(self):
        if self.connection:
            await self.connection.stop()


def is_sleep_item(item):
    """Pinned Codex SleepThreadItem. A display event never authorizes a tool request."""
    return (item.get("type") == "sleep" and isinstance(item.get("id"), str) and bool(item["id"])
            and type(item.get("durationMs")) is int and 0 <= item["durationMs"] < 2**64)


def is_empty_resource_lookup(item, method):
    if (item.get("type") != "mcpToolCall" or item.get("server") != "codex" or item.get("arguments") != {}
            or item.get("tool") not in {"list_mcp_resources", "list_mcp_resource_templates"}):
        return False
    if method == "item/started":
        return True
    result = item.get("result") or {}
    content = result.get("content") or []
    if len(content) != 1 or content[0].get("type") != "text":
        return False
    try:
        value = json.loads(content[0]["text"])
    except (ValueError, KeyError, TypeError):
        return False
    field = "resources" if item["tool"] == "list_mcp_resources" else "resourceTemplates"
    return value == {field: []}

