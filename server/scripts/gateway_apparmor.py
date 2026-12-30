"""Install the Ubuntu Gateway profile. --apply updates only an existing Gateway."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PARSER = "/usr/sbin/apparmor_parser"
PROFILE = "marui-gateway"
OVERLAY = "compose.apparmor.yaml"


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args):
    subprocess.run(args, check=True)


def parser_major():
    try:
        version = subprocess.check_output(
            [PARSER, "--version"], text=True, stderr=subprocess.STDOUT,
            env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit("Cannot run apparmor_parser. Check the Ubuntu apparmor package.") from exc
    match = re.search(r"AppArmor parser version (\d+)\.", version)
    if not match or match[1] not in ("3", "4"):
        raise SystemExit("Expected AppArmor parser 3.x or 4.x. Check apparmor_parser --version.")
    return int(match[1])


def selected_profile():
    major = parser_major()
    source = (ROOT / "runtime" / PROFILE).read_text()
    abi = "abi <abi/4.0>,\n"
    userns = "  userns,\n"
    # Also accept the earlier manual Jammy workaround on a 3.x host.
    already_compatible = major == 3 and source.count("abi <abi/3.0>,\n") == 1 and userns not in source
    if not already_compatible and (source.count(abi) != 1 or source.count(userns) != 1):
        raise SystemExit("Expected the original runtime/marui-gateway profile. Check local changes.")
    # AppArmor 3 has no userns rule. Keep all mount and capability rules identical.
    if major == 3:
        source = source.replace(abi, "abi <abi/3.0>,\n").replace(userns, "")
    print(f"AppArmor parser {major}.x detected. Using ABI {major}.0 for {PROFILE}.")
    return source


def install_profile():
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    dest = "/etc/apparmor.d/" + PROFILE
    with tempfile.TemporaryDirectory() as directory:
        candidate = Path(directory) / PROFILE
        candidate.write_text(selected_profile())
        run(*sudo, PARSER, "-Q", "-T", candidate)
        run(*sudo, "install", "-o", "root", "-g", "root", "-m", "0644", candidate, dest)
        run(*sudo, PARSER, "-r", "-T", dest)


def add_overlay(text):
    # Keep existing HTTP/HTTPS, custom overlays, quotes and comments intact.
    keys = re.findall(r"(?m)^[ \t]*(?:export[ \t]+)?COMPOSE_FILE[ \t]*=", text)
    if not keys:
        files = ["compose.yaml"]
        files.extend(str(p) for p in Path(".").glob("compose.override.y*ml") if p.is_file())
        return text.rstrip("\n") + "\nCOMPOSE_FILE=" + ":".join([*files, OVERLAY]) + "\n"
    match = re.search(r"""(?m)^[ \t]*(?:export[ \t]+)?COMPOSE_FILE[ \t]*=[ \t]*(["']?)([\w./:-]+)\1[ \t]*(?:#.*)?$""", text)
    if len(keys) != 1 or not match:
        raise SystemExit("Check COMPOSE_FILE in .env. Use a single colon-separated file list.")
    if OVERLAY in match[2].split(":"):
        return text
    at = match.end(2)
    return text[:at] + ":" + OVERLAY + text[at:]


PROBE = ("import asyncio,sys; from app.backend import Codex; "
         "sys.exit(0 if asyncio.run(Codex().verify_isolation()) else 'isolation_policy_unavailable')")


def probe_service(config):
    # A one-off Codex container mounts the same configuration and exits after the
    # probe. Do not enable a backend or change any key just to inspect isolation.
    if "codex" in config["services"] and not output("docker", "compose", "ps", "-q", "codex"):
        return "codex"
    return "gateway"


def configure(apply):
    env = Path(".env")
    if not env.is_file() or env.is_symlink() or not Path("compose.yaml").is_file():
        raise SystemExit("Expected a local .env and compose.yaml in the server directory.")
    if os.getenv("COMPOSE_FILE") or os.getenv("COMPOSE_ENV_FILES"):
        raise SystemExit("Use the project's .env for COMPOSE_FILE before running setup.")
    old = env.read_text()
    updated = add_overlay(old)
    with tempfile.NamedTemporaryFile(mode="w", dir=".", prefix=".env.", delete=False) as tmp:
        tmp.write(updated)
    path = Path(tmp.name)
    try:
        config = json.loads(output("docker", "compose", "--env-file", str(path), "config", "--format", "json"))
        gateway = config["services"]["gateway"]
        opts = gateway.get("security_opt", [])
        if ([opt for opt in opts if opt.startswith("apparmor")] != ["apparmor=" + PROFILE]
                or not any(opt.startswith(("seccomp=", "seccomp:")) and "unconfined" not in opt for opt in opts)
                or not any(opt in ("no-new-privileges:true", "no-new-privileges=true") for opt in opts)
                or "ALL" not in gateway.get("cap_drop", []) or gateway.get("cap_add")
                or gateway.get("privileged") or not gateway.get("read_only")):
            raise SystemExit("Unexpected Gateway security options. Check compose.yaml and its overlays.")
        install_profile()
        if apply:
            # Exercise the existing image and mounted config with the proposed
            # policy before touching .env or replacing the live container.
            run("docker", "compose", "--env-file", str(path), "run", "--rm", "--no-deps",
                "-T", "--pull", "never", probe_service(config), "python", "-c", PROBE)
        if updated != old:
            if env.read_text() != old:
                raise SystemExit(".env changed during setup. Retry.")
            path.replace(env)
    finally:
        path.unlink(missing_ok=True)


def main():
    os.chdir(ROOT)
    if sys.argv[1:] not in ([], ["--apply"]):
        raise SystemExit("Usage: python3 scripts/gateway_apparmor.py [--apply]")
    if sys.platform != "linux" or "name=apparmor" not in output("docker", "info", "--format", "{{json .SecurityOptions}}"):
        raise SystemExit("Run this on the Ubuntu host with AppArmor enabled for Docker.")
    apply = "--apply" in sys.argv
    if apply and not output("docker", "compose", "ps", "-q", "gateway"):
        raise SystemExit("No running Gateway in this project. Check your server directory.")
    configure(apply)
    if apply:
        run("docker", "compose", "up", "-d", "--no-deps", "--no-build", "--wait",
            "--wait-timeout", "100", "gateway")
        cid = output("docker", "compose", "ps", "-q", "gateway")
        if output("docker", "inspect", "--format", "{{.AppArmorProfile}}", cid) != PROFILE:
            raise SystemExit("Gateway did not load marui-gateway. Check Compose file selection.")
        config = json.loads(output("docker", "compose", "config", "--format", "json"))
        if probe_service(config) == "codex":
            run("docker", "compose", "run", "--rm", "--no-deps", "-T", "--pull", "never",
                "codex", "python", "-c", PROBE)
        else:
            run("docker", "compose", "exec", "-T", "gateway", "python", "-c", PROBE)
        print("marui-gateway: gateway-sandbox-ok")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Gateway setup failed (exit {exc.returncode}). Check Docker and AppArmor diagnostics.")
