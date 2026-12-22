"""Bridge the private Gateway Unix socket to the vendor's ACP stdio process."""
import asyncio
import base64
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat

SOCKET = Path("/run/agy/acp.sock")
CONTROL = SOCKET.with_name("control.sock")
CONFIG = Path.home() / ".gemini/antigravity-cli/settings.json"
POLICY = Path("/opt/agy/settings.json")
ACTIVE = asyncio.Lock()
SESSION_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
IMAGE_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,179}\.(?:jpe?g|png|gif|webp)", re.IGNORECASE | re.ASCII)
IMAGE_LIMIT = 8 * 1024 * 1024


async def keyring():
    Path(os.environ["XDG_RUNTIME_DIR"]).mkdir(mode=0o700, exist_ok=True)
    secret = Path("/state/keyring/password")
    try:
        with secret.open("xb") as handle:
            handle.write(secrets.token_urlsafe(48).encode())
    except FileExistsError:
        pass
    bus = Path("/tmp/agy-dbus.sock")
    bus.unlink(missing_ok=True)
    daemon = await asyncio.create_subprocess_exec(
        "dbus-daemon", "--session", "--nofork", "--nopidfile", "--address=" + os.environ["DBUS_SESSION_BUS_ADDRESS"],
        stdout=asyncio.subprocess.DEVNULL,
    )
    async with asyncio.timeout(8):
        while not bus.exists():
            if daemon.returncode is not None:
                raise RuntimeError("Antigravity D-Bus failed to start")
            await asyncio.sleep(0.1)
    ring = await asyncio.create_subprocess_exec(
        "gnome-keyring-daemon", "--foreground", "--unlock", "--components=secrets",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL,
    )
    ring.stdin.write(secret.read_bytes() + b"\n")
    await ring.stdin.drain()
    ring.stdin.close()
    for _ in range(15):
        check = await asyncio.create_subprocess_exec(
            "secret-tool", "store", "--label=Gateway keyring check", "type", "gateway-keyring-check",
            stdin=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(check.communicate(b"non-secret"), 1)
        except TimeoutError:
            check.kill()
            await check.wait()
        if check.returncode == 0:
            clear = await asyncio.create_subprocess_exec("secret-tool", "clear", "type", "gateway-keyring-check")
            if await clear.wait() == 0:
                return daemon, ring
        if daemon.returncode is not None or ring.returncode is not None:
            break
        await asyncio.sleep(0.2)
    raise RuntimeError("Antigravity keyring could not be unlocked")


async def pump(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


async def relay(reader, writer):
    try:
        async with ACTIVE:
            if os.getuid() == 0 or os.access(CONFIG, os.W_OK) or CONFIG.read_bytes() != POLICY.read_bytes():
                return
            process = await asyncio.create_subprocess_exec(
                "agy", "acp", "--sandbox", "--include-default-customizations=false", "--disable-telemetry",
                cwd="/workspace", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
            )
            streams = [asyncio.create_task(pump(reader, process.stdin)), asyncio.create_task(pump(process.stdout, writer))]
            try:
                await asyncio.wait(streams, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in streams:
                    task.cancel()
                await asyncio.gather(*streams, return_exceptions=True)
                if process.returncode is None:
                    try:
                        os.killpg(process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        await asyncio.wait_for(process.wait(), 3)
                    except TimeoutError:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        await process.wait()
    finally:
        writer.close()
        await writer.wait_closed()


def saved_image(session, name):
    if not isinstance(session, str) or not SESSION_ID.fullmatch(session):
        return None
    if not isinstance(name, str) or not IMAGE_NAME.fullmatch(name):
        return None
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root = os.open(CONFIG.parent / "brain", directory_flags)
    try:
        conversation = os.open(session, directory_flags, dir_fd=root)
        try:
            descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=conversation)
            with os.fdopen(descriptor, "rb") as image:
                info = os.fstat(image.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > IMAGE_LIMIT:
                    return None
                data = image.read(IMAGE_LIMIT + 1)
                if len(data) <= IMAGE_LIMIT:
                    return base64.b64encode(data).decode("ascii")
        finally:
            os.close(conversation)
    finally:
        os.close(root)
    return None


async def control(reader, writer):
    """Handle requests for one saved conversation from the private Gateway socket."""
    reply = {}
    try:
        raw = await asyncio.wait_for(reader.readline(), 3)
        request = json.loads(raw)
        identifier = request.get("delete")
        if isinstance(identifier, str) and SESSION_ID.fullmatch(identifier):
            reply["deleted"] = False
            process = await asyncio.create_subprocess_exec(
                "agy", "conversations", "clean", "--yes", identifier, cwd="/workspace",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                reply["deleted"] = await asyncio.wait_for(process.wait(), 10) == 0
            except TimeoutError:
                if process.returncode is None:
                    process.kill()
                await process.wait()
        elif request == {"usage": True}:
            process = await asyncio.create_subprocess_exec(
                "agy", "usage", "--json", cwd="/workspace",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                output, _ = await asyncio.wait_for(process.communicate(), 14)
                if process.returncode == 0:
                    groups = json.loads(output).get("command", {}).get("data", {}).get("groups")
                    if isinstance(groups, list):
                        reply["groups"] = groups
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        elif isinstance(request.get("image"), dict):
            image = request["image"]
            reply["data"] = await asyncio.to_thread(saved_image, image.get("session"), image.get("name"))
    except (OSError, TimeoutError, ValueError, AttributeError):
        pass
    finally:
        try:
            writer.write(json.dumps(reply).encode() + b"\n")
            await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass


async def main():
    os.umask(0o077)
    services = await keyring()
    SOCKET.unlink(missing_ok=True)
    CONTROL.unlink(missing_ok=True)
    async with await asyncio.start_unix_server(relay, SOCKET) as server, await asyncio.start_unix_server(
        control, CONTROL, limit=4096,
    ) as admin:
        done, pending = await asyncio.wait(
            [asyncio.create_task(server.serve_forever()), asyncio.create_task(admin.serve_forever()),
             *(asyncio.create_task(service.wait()) for service in services)],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            task.result()
        raise RuntimeError("Antigravity keyring or socket service stopped")


if __name__ == "__main__":
    asyncio.run(main())
