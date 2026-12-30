"""Compose with validated, public network settings from the local Gateway."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from app.network_settings import validate


def overlay(settings, services, bypass=None):
    values = validate(settings)
    args = {key: values[field] for key, field in (
        ("IMAGE_PREFIX", "docker"), ("NPM_REGISTRY_URL", "npm"), ("PYPI_INDEX_URL", "pypi")
    ) if values[field]}
    env = {}
    if proxy := values["proxy"]:
        env = {key: proxy for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")}
        local = bypass or "localhost,127.0.0.1,::1,gateway,sheets-mcp"
        env.update(NO_PROXY=local, no_proxy=local)
        args.update(env)
    result = {}
    for name in services:
        if name in ("gateway", "codex", "claude", "antigravity", "runner-controller", "runner-image", "tool-image") and args:
            result[name] = {"build": {"args": args}}
        if env and name in ("gateway", "codex", "claude", "antigravity"):
            result[name]["environment"] = dict(env)
            if name == "gateway":
                result[name]["environment"]["MARUI_OUTBOUND_PROXY"] = proxy
        if name == "caddy":
            if values["docker"]:
                result[name] = {"image": values["docker"] + "caddy:2-alpine"}
            if env:
                direct = "gateway,localhost,127.0.0.1"
                proxy_keys = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
                result.setdefault(name, {})["environment"] = {
                    **dict.fromkeys(proxy_keys, ""), "NO_PROXY": direct, "no_proxy": direct,
                }
    return {"services": result}


def compose_files():
    # Passing any -f ignores COMPOSE_FILE. Preserve the complete local selection.
    env = subprocess.check_output(["docker", "compose", "config", "--environment"], text=True)
    files = next((line.partition("=")[2] for line in env.splitlines() if line.startswith("COMPOSE_FILE=")), "")
    selected = files.split(":") if files else ["compose.yaml", *map(str, Path(".").glob("compose.override.y*ml"))]
    return [part for name in selected for part in ("-f", name)]


def from_gateway(compose):
    config = json.loads(subprocess.check_output([*compose, "config", "--format", "json"]))
    services = config["services"]
    if "gateway" not in services:
        raise SystemExit("No Gateway service in this Compose project")
    if not subprocess.check_output([*compose, "ps", "--status", "running", "-q", "gateway"], text=True).strip():
        return {"services": {}}
    raw = subprocess.check_output([*compose, "exec", "-T", "gateway", "sh", "-ec",
        'test ! -f "$DATA_DIR/network-settings.json" || cat "$DATA_DIR/network-settings.json"'], text=True)
    bypass = services["gateway"].get("environment", {}).get("NO_PROXY")
    return overlay(json.loads(raw), services, bypass) if raw.strip() else {"services": {}}


def main(args):
    if "--" not in args:
        print(json.dumps(from_gateway(["docker", "compose", *args])))
        return
    pos = args.index("--")
    compose = ["docker", "compose", *(args[:pos] or compose_files())]
    override = from_gateway(compose)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml") as temp:
        if override["services"]:
            json.dump(override, temp)
            temp.flush()
            compose.extend(["-f", temp.name])
        sys.exit(subprocess.call([*compose, *args[pos+1:]]))


if __name__ == "__main__":
    main(sys.argv[1:])
