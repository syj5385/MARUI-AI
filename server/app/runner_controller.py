"""Local Docker controller for key-owned SSH runners.

Run separately from the Gateway. Only this service needs Docker access.
"""
import argparse
import asyncio
import hashlib
import ipaddress
import json
import io
import tarfile
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
from contextlib import suppress
from aiohttp import web

from . import runner_network

LABEL = "local.marui.key-runner"
IMAGE = "llm-gateway-key-runner:bounded"
log = logging.getLogger(__name__)


async def command(*args, stdin=None):
    proc = await asyncio.create_subprocess_exec(*map(str, args), stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE,
                                                stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL)
    try:
        out, err = await proc.communicate(stdin)
    except asyncio.CancelledError:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()
        raise
    if proc.returncode:
        raise RuntimeError(f"{args[0]} {args[1]} failed: {err.decode(errors='replace')[:300]}")
    return out.decode().strip()


def prepare_identity(root, scope):
    folder = root / scope
    if folder.exists():
        return folder
    import subprocess
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "keys"
        stage.mkdir(mode=0o700)
        server = stage / "runner-identity"
        server.mkdir(mode=0o700)
        for path in (stage / "client", server / "host_ed25519"):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)], check=True)
        shutil.copyfile(stage / "client.pub", server / "authorized_keys")
        (stage / "known_hosts").write_text("key-runner " + (server / "host_ed25519.pub").read_text())
        # The controller publishes a Unix socket. The Gateway never needs Docker credentials.
        (stage / "ssh_config").write_text(
            f'Host key-runner\n  User root\n  IdentitiesOnly yes\n  IdentityFile "{folder}/client"\n'
            f'  UserKnownHostsFile "{folder}/known_hosts"\n  ProxyCommand nc -U "{root}/{scope[:24]}.sock"\n'
        )
        stage.rename(folder)
    return folder


async def tunnel(name, reader, writer):
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec("docker", "exec", "-i", name, "/usr/sbin/sshd", "-i", *runner_network.ssh_options(),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        async def feed():
            try:
                while data := await reader.read(65536):
                    proc.stdin.write(data)
                    await proc.stdin.drain()
            finally:
                proc.stdin.close()
        task = asyncio.create_task(feed())
        try:
            while data := await proc.stdout.read(65536):
                writer.write(data)
                await writer.drain()
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        writer.close()
        if proc and proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()


def helper_security(kind):
    # Only short-lived provisioning tools use these profiles, never the SSH guest.
    if os.environ.get("RUNNER_APPARMOR") == "1":
        return ["--security-opt", "apparmor=marui-runner-" + kind]
    return []


async def root_disk(name, gib, namespace):
    backing = name + "-disk"
    await command("docker", "volume", "create", "--label", f"{LABEL}={namespace}", backing)
    device = await command("docker", "run", "--rm", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN", "--cap-add", "SYS_RESOURCE", "--cap-add", "MKNOD",
        *helper_security("disk"), "--device", "/dev/loop-control", "--device-cgroup-rule", "b 7:* rwm",
        "--tmpfs", "/tmp:size=16m", "-v", backing + ":/disk",
        "--entrypoint", "/usr/local/bin/attach-disk", IMAGE, str(gib))
    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise RuntimeError("unexpected runner disk device")
    volume = name + "-" + device.split("/")[-1]
    await command("docker", "volume", "create", "--label", f"{LABEL}={namespace}",
        "--driver", "local", "--opt", "type=ext4", "--opt", "device=" + device, volume)
    return volume


async def ensure_network(name, namespace, internal):
    names = await command("docker", "network", "ls", "--filter", f"label={LABEL}={namespace}", "--format", "{{.Name}}")
    if name not in names.splitlines():
        flags = ["--internal", "--opt", "com.docker.network.bridge.gateway_mode_ipv4=isolated"] if internal else []
        pool = ipaddress.IPv4Network(os.environ.get("KEY_RUNNER_NETWORK_POOL", "10.240.0.0/12"))
        if pool.prefixlen > 29:
            raise ValueError("runner network pool must contain a /29")
        slots = pool.num_addresses // 8
        offset = int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big") % slots
        for attempt in range(slots):
            address = pool.network_address + 8 * ((offset + attempt) % slots)
            try:
                await command("docker", "network", "create", "--label", f"{LABEL}={namespace}",
                              "--subnet", f"{address}/29", *flags, name)
                break
            except RuntimeError as error:
                if "overlap" not in str(error).lower():
                    raise
        else:
            raise RuntimeError("runner network address pool exhausted")


async def seed_guest(volume):
    # A marker is written only after the immutable base filesystem is copied successfully.
    await command("docker", "run", "--rm", "--read-only", "--network", "none", "-v", volume + ":/guest",
        "--entrypoint", "/bin/sh", IMAGE, "-ec",
        "if test ! -e /guest/.marui-initialized; then "
        "cp -a /bin /boot /etc /home /lib* /media /mnt /opt /root /sbin /srv /usr /var /workspace /guest/; "
        "mkdir -p /guest/dev /guest/proc /guest/run /guest/sys /guest/tmp; chmod 1777 /guest/tmp; "
        "touch /guest/.marui-initialized; fi")


async def set_memory(name, ram):
    async def limit():
        return int(await command("docker", "inspect", "--format", "{{.HostConfig.Memory}}", name))

    current = await limit()
    target = ram * 2**30
    if current == target:
        return True
    if not current or target < current:
        # Defer a reduction while a job is active or its working set exceeds the new limit.
        usage = await command("docker", "exec", name, "sh", "-ec",
            "cat /sys/fs/cgroup/memory.current 2>/dev/null || cat /sys/fs/cgroup/memory/memory.usage_in_bytes")
        if int(usage) >= target or len((await command("docker", "top", name, "-eo", "pid")).splitlines()) > 2:
            return False
    await command("docker", "update", "--memory", f"{ram}g", "--memory-swap", f"{2*ram}g", name)
    if await limit() != target:
        raise RuntimeError("Runner memory limit did not change")
    return True


class Controller:
    def __init__(self, root, namespace):
        self.root = root
        self.namespace = namespace
        self.allowed = set()
        self.pool = None
        self.listeners = {}
        self.disks = {}
        self.policies = {}
        self.lock = asyncio.Lock()

    async def apply(self, desired):
        async with self.lock:
            if self.pool:
                await self.pool.reconcile(desired)
            active_scopes = set(desired)
            desired = {k: v for k, v in desired.items() if v.get("ubuntu", True)}
            self.policies = desired
            owned = await command("docker", "ps", "-a", "--filter", f"label={LABEL}={self.namespace}",
                                  "--format", '{{.Names}} {{.State}}')
            states = dict(row.split() for row in owned.splitlines())
            capacity = int(await command("docker", "info", "--format", "{{.MemTotal}}"))
            report = {}
            prefix = "marui-" + self.namespace + "-"
            for name in sorted(set(states) | {prefix+s for s in desired}):
                if not name.startswith(prefix) or not re.fullmatch("[a-f0-9]{64}", scope := name[len(prefix):]):
                    continue
                sock = self.root / (scope[:24] + ".sock")
                if scope not in desired:
                    if scope in self.listeners:
                        listener = self.listeners.pop(scope)
                        listener.close()
                        await listener.wait_closed()
                        sock.unlink(missing_ok=True)
                    if states.get(name) == "running":
                        await command("docker", "stop", "-t", "2", name)
                    if scope not in active_scopes:
                        try:
                            await self.remove_runner(name, scope)
                        except (RuntimeError, OSError, ValueError, TimeoutError):
                            log.exception("Runner removal failed for %s", scope[:12])
                    continue
                ram = desired[scope].get("ram_gib", 1)
                try:
                    if ram * 2**30 > capacity:
                        state = "capacity"
                    else:
                        state = await self.ensure(name, scope, sock, desired[scope], states, ram)
                except (RuntimeError, OSError, ValueError, TimeoutError):
                    log.exception("Runner reconciliation failed for %s", scope[:12])
                    state = "error"
                report[scope] = {"ram_gib": ram, "state": state}
            return {"capacity": capacity, "states": report}

    async def remove_runner(self, name, scope):
        actual = ""
        with suppress(RuntimeError):
            actual = await command("docker", "inspect", "--format",
                '{{index .Config.Labels "local.marui.root-volume"}}', name)
        await command("docker", "rm", name)
        self.disks.pop(scope, None)
        if actual and re.fullmatch(re.escape(name) + "-loop[0-9]+", actual):
            with suppress(RuntimeError):
                await command("docker", "volume", "rm", actual)
        backing = name + "-disk"
        volumes = set((await command("docker", "volume", "ls", "--filter", f"label={LABEL}={self.namespace}",
                                     "--format", "{{.Name}}")).splitlines())
        if backing in volumes:
            with suppress(RuntimeError):
                await command("docker", "run", "--rm", "--network", "none", "--read-only",
                    "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN", "--cap-add", "MKNOD",
                    *helper_security("disk"), "--device", "/dev/loop-control", "--device-cgroup-rule", "b 7:* rwm",
                    "--tmpfs", "/tmp:size=16m", "-v", backing + ":/disk",
                    "--entrypoint", "/bin/sh", IMAGE, "-ec",
                    'for info in /sys/block/loop*/loop/backing_file; do '
                    '[ -f "$info" ] || continue; node=${info%/loop/backing_file}; node=${node##*/}; '
                    '[ -b "/dev/$node" ] || mknod "/dev/$node" b 7 "${node#loop}"; done; '
                    'for dev in $(losetup -j /disk/rootfs.ext4 2>/dev/null | cut -d: -f1); do '
                    'losetup -d "$dev" || true; done')
            with suppress(RuntimeError):
                await command("docker", "volume", "rm", backing)
        if name + "-ssh" in volumes:
            with suppress(RuntimeError):
                await command("docker", "volume", "rm", name + "-ssh")
        for net in (name + "-internal", name + "-egress"):
            with suppress(RuntimeError):
                await command("docker", "network", "rm", net)
        deps_repo = "marui-deps-" + scope
        with suppress(RuntimeError):
            deps_refs = [
                ref for ref in (await command("docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}", deps_repo)).splitlines()
                if ref.startswith(deps_repo + ":") and not ref.endswith(":<none>")
            ]
            if deps_refs:
                await command("docker", "image", "rm", *deps_refs)
        shutil.rmtree(self.root / scope, ignore_errors=True)

    async def create_container(self, name, folder, isolated, volume, ram):
        await seed_guest(volume)
        identity_volume = name + "-ssh"
        await command("docker", "volume", "create", "--label", f"{LABEL}={self.namespace}", identity_volume)
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w") as bundle:
            for filename in ("host_ed25519", "authorized_keys"):
                bundle.add(folder / "runner-identity" / filename, arcname=filename)
        await command("docker", "run", "--rm", "-i", "--network", "none", "--read-only",
                      "-v", identity_volume + ":/identity", "--entrypoint", "sh", IMAGE, "-ec",
                      "tar --no-same-owner -xf - -C /identity && chmod 600 /identity/*",
                      stdin=archive.getvalue())
        await command("docker", "create", "--name", name, "--network", isolated,
                      "--label", f"{LABEL}={self.namespace}", "--label", "local.marui.root-volume=" + volume,
                      "--read-only", "-v", volume + ":/guest", "--tmpfs", "/tmp:size=16m",
                      "--memory", f"{ram}g", "--pids-limit", "256", "--security-opt", "no-new-privileges",
                      "-v", identity_volume + ":/run/runner-identity:ro",
                      "--entrypoint", "/bin/sleep", IMAGE, "infinity")

    async def ensure(self, name, scope, sock, policy, states, ram):
        folder = await asyncio.to_thread(prepare_identity, self.root, scope)
        size = policy["disk_gib"]
        if self.disks.get(scope, (None,))[0] != size or name not in states:
            volume = await root_disk(name, size, self.namespace)
            self.disks[scope] = (size, volume)
        volume = self.disks[scope][1]
        isolated = name + "-internal"
        egress = name + "-egress"
        await ensure_network(isolated, self.namespace, True)
        if name not in states:
            await self.create_container(name, folder, isolated, volume, ram)
        actual = await command("docker", "inspect", "--format",
            '{{index .Config.Labels "local.marui.root-volume"}}', name)
        if actual != volume:
            if states.get(name) == "running":
                raise RuntimeError("runner volume changed; verified offline rebind required")
            # After a host/Docker VM reboot, losetup may assign a different loop number to the same backing disk.
            await command("docker", "rm", name)
            if actual and re.fullmatch(re.escape(name) + "-loop[0-9]+", actual):
                with suppress(RuntimeError):
                    await command("docker", "volume", "rm", actual)
            await self.create_container(name, folder, isolated, volume, ram)
            states[name] = "created"
        # Never replace the container or remount its disk for a memory change.
        stamp = folder / "restart-generation"
        requested = str(policy.get("restart", 0))
        previous = stamp.read_text() if stamp.exists() else "0"
        if states.get(name) == "running" and previous != requested:
            await command("docker", "stop", "-t", "2", name)
            states[name] = "exited"
        if states.get(name) != "running":
            await command("docker", "start", name)
        if previous != requested:
            tmp = stamp.with_suffix(".tmp")
            tmp.write_text(requested)
            tmp.replace(stamp)
        mounted = await command("docker", "exec", name, "sh", "-c", "for p in proc dev sys etc/hosts etc/resolv.conf; do mountpoint -q /guest/$p || { echo no; exit; }; done; echo yes")
        if mounted == "no":
            await command("docker", "run", "--rm", "--network", "none", "--read-only",
                          "--pid", "container:" + name, "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN",
                          "--cap-add", "SYS_PTRACE", "--cap-add", "SYS_CHROOT",
                          *helper_security("mount"), "--entrypoint", "python3", IMAGE, "/usr/local/bin/mount-guest.py")
        networks = json.loads(await command("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", name))
        if egress in networks and not policy["external"]:
            await command("docker", "network", "disconnect", egress, name)
        if egress not in networks and policy["external"]:
            await ensure_network(egress, self.namespace, False)
            await command("docker", "network", "connect", egress, name)
        if scope not in self.listeners:
            sock.unlink(missing_ok=True)
            self.listeners[scope] = await asyncio.start_unix_server(
                lambda r,w,n=name: tunnel(n,r,w), path=str(sock))
            sock.chmod(0o600)
        if not await set_memory(name, ram):
            return "busy"
        return "ready"

    async def reset(self, request):
        data = await request.json()
        scope = request.match_info["scope"]
        if not re.fullmatch("[0-9a-f]{64}", scope) or not re.fullmatch("[0-9a-f]{32}", str(data.get("ticket",""))):
            raise web.HTTPBadRequest()
        async with self.lock:
            policy = self.policies.get(scope)
            if not policy or scope not in self.disks or policy["disk_gib"] != data.get("disk_gib"):
                raise web.HTTPConflict()
            if self.pool and any(s["spec"]["scope"] == scope for s in self.pool.active.values()):
                raise web.HTTPConflict()
            name = "marui-" + self.namespace + "-" + scope
            volume = self.disks[scope][1]
            if not re.fullmatch(re.escape(name) + "-loop[0-9]+", volume):
                raise web.HTTPConflict()
            actual = await command("docker", "inspect", "--format",
                '{{index .Config.Labels "local.marui.root-volume"}}', name)
            if actual != volume:
                raise web.HTTPConflict()
            # Never replay a destructive operation, even after a lost HTTP response.
            ticket = self.root / scope / ("reset-" + data["ticket"])
            try:
                ticket.touch(exist_ok=False, mode=0o600)
            except FileExistsError:
                raise web.HTTPConflict()
            listener = self.listeners.pop(scope, None)
            sock = self.root / (scope[:24] + ".sock")
            if listener:
                listener.close()
                await listener.wait_closed()
                sock.unlink(missing_ok=True)
            await command("docker", "stop", "-t", "3", name)
            await command("docker", "rm", name)
            self.disks.pop(scope, None)
            # The helper sees only this key's backing file. Refuse a stale loop mapping.
            await command("docker", "volume", "rm", volume)
            await command("docker", "run", "--rm", "--network", "none", "--read-only",
                "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN", "--cap-add", "MKNOD",
                *helper_security("disk"), "--device", "/dev/loop-control", "--device-cgroup-rule", "b 7:* rwm",
                "--tmpfs", "/tmp:size=16m", "-v", name + "-disk:/disk",
                "--entrypoint", "/bin/sh", IMAGE, "-ec",
                'cd /disk; umask 077; dev=/dev/loop"$1"; mknod "$dev" b 7 "$1"; '
                'test "$(losetup -j /disk/rootfs.ext4 | cut -d: -f1)" = "$dev"; '
                'truncate -s 0 reset.partial; truncate -s "$2"G reset.partial; '
                'mkfs.ext4 -q -F -m 0 reset.partial; losetup -d "$dev"; '
                'mv -f reset.partial rootfs.ext4', "reset", volume.rsplit("loop",1)[1], str(policy["disk_gib"]))
            state = await self.ensure(name, scope, sock, policy, {}, policy.get("ram_gib",1))
            return web.json_response({"state":state})

    async def sync(self, request):
        desired = await request.json()
        if not isinstance(desired, dict) or any(
            not re.fullmatch("[a-f0-9]{64}", scope) or not isinstance(policy, dict)
            or type(policy.get("ram_gib", 1)) is not int or policy.get("ram_gib", 1) not in (1, 2, 4, 8, 16)
            or type(policy.get("disk_gib")) is not int or not 1 <= policy["disk_gib"] <= 2147483647
            or type(policy.get("restart", 0)) is not int or policy.get("restart", 0) < 0
            or type(policy.get("ubuntu",True)) is not bool
            or type(policy.get("tool_root", False)) is not bool
            or type(policy.get("tool_ram_gib", 1)) is not int or policy.get("tool_ram_gib", 1) not in (1, 2, 3)
            or type(policy.get("external")) is not bool for scope, policy in desired.items()
        ):
            raise web.HTTPBadRequest()
        return web.json_response(await self.apply(desired))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--namespace", required=True, type=lambda s: s if re.fullmatch("[a-z0-9]{1,16}",s) else parser.error("invalid namespace"))
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    import fcntl
    lease = (root / "controller.lock").open("a")
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.umask(0o077)
    socket = root / "control.sock"
    socket.unlink(missing_ok=True)
    ctl = Controller(root, args.namespace)
    from .tool_controller import Pool
    app = web.Application(client_max_size=0)
    ctl.pool = Pool(ctl, command, "llm-gateway-tool-runtime:dev51")
    ctl.pool.register(app)
    from .backend_lifecycle import WorkerController
    app.router.add_put("/workers", WorkerController(command).sync)
    app.router.add_put("/desired", ctl.sync)
    app.router.add_post("/reset/{scope}", ctl.reset)
    web.run_app(app, path=str(socket), access_log=None)


if __name__ == "__main__":
    main()
