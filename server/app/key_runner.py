"""Owner-scoped SSH transport. The controller owns the client configuration."""
import asyncio
import copy
import uuid
import time
import os
import json
import shlex
from .sheets_mcp_client import SheetsMcpError
from pathlib import Path

from .store import digest
from .artifacts import valid_name

CHAT_GUIDANCE = (
    "In general chat the connected Ubuntu guest runs Bash as root without shell or file approval, "
    "including during Plan, plan repair, result synthesis and after staging instruction edits. "
    "Task Runner status offers workspace cleanup and full Ubuntu reset to users with file management access. "
    "Do not simulate a reset with shell commands. A reset erases installed packages and workspace files; "
    "verify required files and dependencies again, never repeat an uncertain action. "
    "Respect the requested scope. Check exit_code and output before claiming success. "
    "Do not repeat completed writes. Report connection or execution failures. Service and SDK policies are separate."
)

ATTACHMENT_NOTE = (" Check attached_files and any preview_errors. Attachment does not confirm display. "
                   "Repair invalid cards before replying. Never repeat a write to retry display.")
NAME = "ubuntu_runner_shell"
SERVICE_SPEC = {
    "name": NAME, "type": "function",
    "description": ("Run Bash as root inside the connected key’s Ubuntu guest, subject to the channel approval policy. The guest disk persists until the owner confirms a full reset in Task Runner status. Recheck dependencies after a reset. To attach generated or existing files to the user's conversation, "
                    "provide output_files with their workspace paths. For existing files omit script." + ATTACHMENT_NOTE),
    "inputSchema": {
        "type":"object", "properties":{
            "script":{"type":"string"},
            "output_files":{"type":"array", "items":{"type":"string"}}
        }, "additionalProperties": False,
    },
}


SPEC = {
    **SERVICE_SPEC,
    "description": ("Run Bash as root in the connected Ubuntu Runner at /workspace without shell or file "
                    "approval in general chat, including Plan. A user reset in Task Runner status erases this disk. Check files and packages before reuse. Disk changes persist. "
                    "Use output_files for regular files inside /workspace. Use printable basenames up to 180 characters without leading dot, colon or outer spaces. Duplicate downloads get numbered. Check attachment_errors. Omit script to attach existing files." + ATTACHMENT_NOTE),
}


def status(db, owner, ram=None):
    if not os.getenv("KEY_RUNNER_CONTROL_SOCKET"):
        return "unmanaged"
    if time.monotonic() - getattr(db, "runner_checked", -1000) > 45:
        return "offline"
    result = db.runner_states.get(digest(owner))
    if not result or (ram and result["ram_gib"] != ram):
        return "pending"
    return result["state"]


def available(db, owner):
    if owner in getattr(db, "resetting", set()):
        return False
    # Standalone transports use a preconfigured client, with no controller.
    return status(db, owner) in {"unmanaged", "ready", "busy"}


async def channel_enabled(db, owner, channel):
    if not available(db, owner):
        return False
    async with db.lock:
        if channel.startswith("service:"):
            return bool(await db.one("""
                SELECT 1 FROM managed_services m JOIN clients c USING(owner_id)
                WHERE m.owner_id=? AND m.session_id=? AND m.enabled=1 AND m.ubuntu_runner=1
                  AND c.enabled=1 AND c.runner_enabled=1
            """, (owner, channel.removeprefix("service:"))))
        if channel != "general":
            return False
        row = await db.one("""
            SELECT 1 FROM clients JOIN runner_channels USING(owner_id)
            WHERE owner_id=? AND clients.enabled=1 AND runner_enabled=1
              AND channel=? AND runner_channels.connected=1
        """, (owner, channel))
    return bool(row)


async def ssh_process(owner, remote, stderr=asyncio.subprocess.PIPE):
    root = Path(os.environ.get("KEY_RUNNER_SSH_DIR", "/run/key-runner/clients"))
    config = root / digest(owner) / "ssh_config"
    if not config.is_file():
        raise SheetsMcpError("runner_not_ready")
    try:
        return await asyncio.create_subprocess_exec(
            "ssh", "-T", "-F", str(config), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=5", "key-runner",
            remote,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=stderr, limit=1024 * 1024,
        )
    except OSError:
        raise SheetsMcpError("runner_ssh_unavailable") from None


async def execute(db, owner, channel, arguments, cancel):
    """Execute a validated script or an internally generated command."""
    if cancel.is_set() or not await channel_enabled(db, owner, channel):
        return {"error": "runner_disconnected"}
    try:
        process = await ssh_process(owner, "cd /workspace && exec /bin/bash -s")
    except SheetsMcpError as exc:
        return {"error": exc.code}
    output = asyncio.create_task(process.communicate(arguments["script"].encode()))
    stopped = asyncio.create_task(cancel.wait())
    try:
        done, _ = await asyncio.wait((output, stopped), return_when=asyncio.FIRST_COMPLETED)
        if output not in done:
            return {"error": "cancelled"}
        stdout, stderr = output.result()
        return {"exit_code": process.returncode, "stdout": stdout.decode(errors="replace"),
                "stderr": stderr.decode(errors="replace")}
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        stopped.cancel()
        await asyncio.gather(output, stopped, return_exceptions=True)


# Run inside the guest. Pin the opened file and stream Base64 blocks over SSH.
_READ_ATTACHMENT = """import base64, os, stat, sys
path = sys.argv[1]
fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
with os.fdopen(fd, 'rb') as f:
    if not stat.S_ISREG(os.fstat(fd).st_mode) or not os.path.realpath('/proc/self/fd/' + str(fd)).startswith('/workspace/'):
        sys.exit(2)
    while chunk := f.read(3*65536):
        sys.stdout.buffer.write(base64.b64encode(chunk))
"""


async def shell_with_files(db, owner, channel, arguments, cancel, export):
    if not isinstance(arguments, dict) or set(arguments) - {"script", "output_files"}:
        return {"error": "invalid_runner_script"}
    paths = arguments.get("output_files", [])
    if not isinstance(paths, list):
        return {"error": "invalid_output_files"}
    run_script = "script" in arguments or not paths
    if run_script and not isinstance(arguments.get("script"), str):
        return {"error": "invalid_runner_script"}
    if any(
        not isinstance(path, str) or not path.isprintable() or not valid_name(Path(path).name,chat=not channel.startswith("service:"))
        or ".." in Path(path).parts or (Path(path).is_absolute() and not path.startswith("/workspace/"))
        for path in paths
    ):
        return {"error": "invalid_output_files"}
    if paths and export is None:
        return {"error": "attachments_unavailable"}
    if run_script:
        result = await execute(db, owner, channel, {"script": arguments["script"]}, cancel)
        if result.get("exit_code") != 0 or not paths:
            return result
    else:
        result = {"exit_code": 0}

    attached, errors = [], {}
    for path in paths:
        name = export.available_name(Path(path).name)
        read_script = shlex.join(["python3", "-I", "-c", _READ_ATTACHMENT, path])
        read = await execute(db, owner, channel, {"script": read_script}, cancel)
        if read.get("exit_code") != 0:
            errors[path] = read.get("error") or "file_unreadable"
        elif export.add_runner_file(name, read["stdout"]):
            attached.append(name)
        else:
            errors[path] = "attachment_name_conflict_or_limit"
    result["attached_files"] = attached
    if export is not None and export.preview_errors:
        result["preview_errors"] = dict(export.preview_errors)
    if errors:
        result["attachment_errors"] = errors
    return result


class SkillRunner:
    def __init__(self, db, owner, channel, cancel, *, timeout_seconds=None, stamp=None, turn=None):
        self.stamp, self.turn, self.binding = stamp, turn, None
        self.db = db
        self.owner = owner
        self.channel = channel
        self.cancel = cancel
        self.timeout_seconds = timeout_seconds

    def for_tool(self, skill_id, name, entry, sources):
        from . import tool_history
        scoped = copy.copy(self)
        scoped.binding = (tool_history.script_id(self.owner, skill_id, name),
                          tool_history.version(entry, {f["path"]:f["source"] for f in sources}))
        return scoped

    async def run(self, source, arguments):
        return await self.workflow([{"path": "skill.py", "source": source}], arguments, None)

    async def workflow(self, files, arguments, operations):
        if self.binding:
            try:
                if self.cancel.is_set() or not await channel_enabled(self.db,self.owner,self.channel):
                    raise SheetsMcpError("runner_disconnected")
                runtime = self.db.tool_runtime
                sid = self.channel.removeprefix("service:")
                proof=None
                if operations is not None and self.channel.startswith("service:"):
                    from . import vault
                    script,auth,_=await vault.resolve_for_call(runtime.gateway,operations.bridge.turn,self.cancel,
                        self.owner,sid,*self.binding,arguments["arguments"],"service:"+operations.bridge.registration_id)
                    if auth:
                        if auth["ask"]:
                            req={"title":"서비스 계정 사용 승인 · "+script.name,"single_use":True,"vault_confirmation":True,
                                 "details":auth["target"]+" · "+auth["alias"]}
                            vault.require(await runtime.gateway.approvals.request(operations.bridge.turn,self.cancel,
                                req,scope="general_other"),"tool_not_allowed")
                        proof=auth["proof"]
                item = await runtime.enqueue(self.owner, sid, *self.binding,
                    arguments["arguments"] if operations is not None else arguments, uuid.uuid4().hex,
                    background=False, operations=operations, timeout=self.timeout_seconds,
                    expected=self.stamp, turn=self.turn, secret_proof=proof)
                return await runtime.wait(item["job_id"],self.owner,self.cancel,detach=bool(self.turn and operations is None))
            finally:
                if operations is not None:
                    await operations.close()
        process = None
        pending = []
        try:
            if self.cancel.is_set() or not await channel_enabled(self.db, self.owner, self.channel):
                raise SheetsMcpError("runner_disconnected")
            worker = Path(__file__).with_name("runner_skill_worker.py").read_text()
            command = ["python3", "-u", "-c", worker]
            if self.timeout_seconds is not None:
                command = ["timeout", "-k", "2", str(self.timeout_seconds), *command]
            process = await ssh_process(self.owner, "cd /workspace && exec " + shlex.join(command),
                                        stderr=asyncio.subprocess.DEVNULL)

            async def send(payload):
                process.stdin.write(json.dumps(payload, allow_nan=False).encode() + b"\n")
                await process.stdin.drain()

            async def exchange():
                await send({"files": files, "input": arguments, "bridge": operations is not None})
                while line := await process.stdout.readline():
                    frame = json.loads(line)
                    if "result" in frame and isinstance(frame["result"], dict):
                        return frame["result"]
                    if operations is None or not await channel_enabled(self.db, self.owner, self.channel):
                        raise SheetsMcpError("skill_operation_denied")
                    try:
                        value = await operations(frame["operation"], frame["arguments"])
                        await send({"ok": True, "value": value})
                    except SheetsMcpError as exc:
                        await send({"ok": False, "error": exc.code})
                raise SheetsMcpError("skill_execution_failed")

            task = asyncio.create_task(exchange())
            stop = asyncio.create_task(self.cancel.wait())
            pending = [task, stop]
            done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            if stop in done:
                raise SheetsMcpError("cancelled")
            return task.result()
        except (ValueError, KeyError, BrokenPipeError, ConnectionResetError):
            raise SheetsMcpError("invalid_skill_response") from None
        finally:
            for task in pending:
                task.cancel()
            if process and process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
            await asyncio.gather(*pending, return_exceptions=True)
            if operations is not None:
                await operations.close()


async def reconcile(db, socket):
    """Replay authoritative key settings on startup and retry if Docker is unavailable."""
    import logging
    import aiohttp
    last = None
    elapsed = 0
    async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=socket),
                                     timeout=aiohttp.ClientTimeout(total=90)) as http:
        while True:
            async with db.lock:
                rows = await db.all("SELECT owner_id,runner_enabled,runner_ram_gib,runner_disk_gib,runner_external_network,tool_runner_root,runner_restart_generation FROM clients WHERE enabled=1 ORDER BY owner_id")
            desired = {digest(row["owner_id"]): {"ubuntu":bool(row["runner_enabled"]), "disk_gib": row["runner_disk_gib"], "ram_gib": row["runner_ram_gib"],
                       "external": bool(row["runner_external_network"]), "tool_root": bool(row["tool_runner_root"]), "restart": row["runner_restart_generation"]} for row in rows}
            if desired != last or elapsed >= 10:
                try:
                    async with http.put("http://controller/desired", json=desired) as response:
                        response.raise_for_status()
                        report = await response.json()
                        db.runner_capacity = report["capacity"]
                        db.runner_states = report["states"]
                        db.runner_checked = time.monotonic()
                    last = desired
                    elapsed = 0
                except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError):
                    db.runner_checked = -1000
                    logging.getLogger(__name__).warning("Key runner controller unavailable")
                    last = None
            await asyncio.sleep(1)
            elapsed += 1
