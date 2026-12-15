"""Fail closed if the pinned CLI cannot enforce the configured tool sandbox."""
import asyncio
import logging
import os
import sys
import tempfile
from pathlib import Path


log = logging.getLogger(__name__)


def failure_reason(code, stderr):
    # Never expose subprocess output, paths, credentials or the environment.
    if b"Failed to make / slave" in stderr:
        return "mount propagation denied (check marui-gateway AppArmor profile)"
    if b"bwrap:" in stderr:
        return "bubblewrap setup failed (check AppArmor, user namespaces and seccomp)"
    return {11: "private state readable", 12: "workspace writable", 13: "network reachable"}.get(
        code, "sandbox process failed or returned unexpected output")


# This probe receives file paths to random, non-secret sentinel files.
PROBE = """
import pathlib
import socket
import sys

for sentinel in sys.argv[2:]:
    try:
        pathlib.Path(sentinel).read_bytes()
    except OSError:
        pass
    else:
        sys.exit(11)
try:
    with pathlib.Path("/workspace/.gateway-isolation-probe").open("x"):
        pass
except OSError:
    pass
else:
    sys.exit(12)
try:
    with socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=1):
        pass
except OSError:
    pass
else:
    sys.exit(13)
print("gateway-sandbox-ok")
"""


async def verify_sandbox(executable, workspace):
    paths = []
    listener = None

    def reject_connection(_reader, writer):
        writer.close()

    try:
        listener = await asyncio.start_server(reject_connection, "127.0.0.1", 0)
        port = str(listener.sockets[0].getsockname()[1])
        for root in (os.environ["CODEX_HOME"], os.environ["DATA_DIR"]):
            with tempfile.NamedTemporaryFile(dir=root, prefix=".isolation-", delete=False) as sentinel:
                paths.append(Path(sentinel.name))
                sentinel.write(b"non-secret probe")
        process = await asyncio.create_subprocess_exec(
            executable, "sandbox", "--permission-profile", "gateway", "--",
            sys.executable, "-I", "-c", PROBE, port, *paths,
            cwd=workspace, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), 12)
        except (TimeoutError, asyncio.CancelledError):
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
        if process.returncode == 0 and stdout.strip() == b"gateway-sandbox-ok":
            return True
        log.warning("Gateway isolation: %s", failure_reason(process.returncode, stderr))
        return False
    except (OSError, TimeoutError, KeyError) as exc:
        log.warning("Gateway isolation probe failed (%s)", type(exc).__name__)
        return False
    finally:
        if listener:
            listener.close()
            await listener.wait_closed()
        for path in paths:
            path.unlink(missing_ok=True)
