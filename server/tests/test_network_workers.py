from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from yarl import URL

from app import backend_lifecycle, network_settings, runner_network, tool_controller, tool_packages, web_research
from scripts.network_compose import overlay
from test_gateway import KEY, OTHER, server

NETWORK = "/v1/settings/general/network"
SETTINGS = dict(proxy="http://proxy.example:3128", docker="mirror.example/library/",
                pypi="https://mirror.example/simple", npm="https://mirror.example/npm/")


@pytest.mark.asyncio
async def test_network_operator_only_and_persistence(server):
    for method in ("GET", "PUT"):
        r = await server.request(method, NETWORK, headers=OTHER, json=SETTINGS)
        assert r.status_code == 403
    assert "manage_network" not in (await server.get("/v1/settings/general", headers=OTHER)).json()
    assert (await server.get("/v1/settings/general", headers=KEY)).json()["manage_network"]
    assert (await server.put(NETWORK, headers=KEY, json=SETTINGS)).is_success
    assert (await server.get(NETWORK, headers=KEY)).json() == SETTINGS
    assert (await server.put(NETWORK, headers=KEY, json={**SETTINGS, "proxy":"http://user:pass@host"})).status_code == 422
    assert network_settings.read(server.gateway.db.path) == SETTINGS
    empty = dict.fromkeys(SETTINGS, "")
    assert (await server.put(NETWORK, headers=KEY, json=empty)).is_success
    assert network_settings.read(server.gateway.db.path) == empty


@pytest.mark.parametrize("key,value", [
    ("pypi", "https://mirror/?token=test"), ("npm", "https://host/\nENV A=B"),
    ("proxy", "http://bad:99999"), ("docker", "http://host/path"),
    ("docker", "host/../bad"), ("docker", "host/${ATTACK}"), ("proxy", "file:///x")
])
def test_bad_endpoint(key, value):
    with pytest.raises(ValueError):
        network_settings.validate({**SETTINGS, key:value})


def test_overrides_do_not_add_optional_services_or_network_access(monkeypatch):
    services = ["gateway", "codex", "claude", "runner-image", "tool-image", "runner-controller", "caddy"]
    assert overlay(dict.fromkeys(SETTINGS, ""), services) == {"services": {}}
    result = overlay(SETTINGS, services)["services"]
    assert set(result) == set(services)
    direct = result["caddy"]["environment"]
    assert direct["NO_PROXY"] == direct["no_proxy"] == "gateway,localhost,127.0.0.1"
    assert result["caddy"]["image"] == "mirror.example/library/caddy:2-alpine"
    assert result["gateway"]["build"]["args"]["PYPI_INDEX_URL"] == SETTINGS["pypi"]
    monkeypatch.setattr(runner_network, "overrides", {})
    runner_network.configure(SETTINGS)
    assert "PIP_INDEX_URL=" + SETTINGS["pypi"] in runner_network.ssh_options()[1]
    assert "ARG npm_config_registry" in tool_packages.recipe("base", {"npm":["demo"]})
    assert "--env" not in tool_controller.limits("a", "b")
    assert "HTTPS_PROXY=" + SETTINGS["proxy"] in tool_controller.limits("a", "b", tool_controller.NETWORK, direct=True)


@pytest.mark.asyncio
async def test_grants_shared_and_disabled(server):
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET claude_access=1 WHERE owner_id='second'")
    assert await backend_lifecycle.grants(db, "first") == dict(codex=True, claude=True, antigravity=True)
    async with db.tx():
        await db.run("UPDATE clients SET enabled=0 WHERE owner_id='second'")
    assert await backend_lifecycle.grants(db, "second") == dict(codex=True, claude=False, antigravity=False)


@pytest.mark.asyncio
async def test_fixed_worker_controller(monkeypatch):
    monkeypatch.setattr(runner_network, "overrides", {})
    a, b, c = ("a"*64, "b"*64, "c"*64)
    docker = AsyncMock(side_effect=["example runner-controller",
        f"{a} codex False running\n{b} claude False exited\n{c} antigravity True running", "", ""])
    ctl = backend_lifecycle.WorkerController(docker)
    wanted = {"workers": dict(codex=False, claude=True, antigravity=True), "network": SETTINGS}
    request = SimpleNamespace(json=AsyncMock(return_value=wanted))
    response = await ctl.sync(request)
    assert '"antigravity": "missing"' in response.text
    assert "label=com.docker.compose.project=example" in docker.await_args_list[1].args
    docker.assert_any_await("docker", "stop", "--time", "5", a)
    docker.assert_any_await("docker", "start", b)
    assert docker.await_count == 4
    wanted["workers"] = {"gateway": False}
    with pytest.raises(web.HTTPBadRequest):
        await ctl.sync(request)
    assert docker.await_count == 4


@pytest.mark.asyncio
async def test_proxy_uses_validated_ip_and_original_tls_name(monkeypatch):
    target = URL("https://example.org/doc")
    monkeypatch.setattr(web_research, "proxy_bypass_environment", lambda host: False)
    monkeypatch.setattr(web_research.PublicResolver, "resolve", AsyncMock(return_value=[{"host":"1.1.1.1"}]))
    address, options = await web_research.connection_target(target, SETTINGS["proxy"])
    assert address.host == "1.1.1.1" and options["server_hostname"] == options["headers"]["Host"] == "example.org"
    assert options["proxy"] == SETTINGS["proxy"]
    assert await web_research.connection_target(target, "") == (target, {})


@pytest.mark.asyncio
async def test_grants_after_real_key_operations(server, monkeypatch):
    from app.backend_lifecycle import WorkerPolicy
    snapshots = []

    async def apply(self):
        assert not self.service.db.lock.locked()
        snapshots.append(await backend_lifecycle.grants(self.service.db, None))
        self.states = {"codex": "running"}

    monkeypatch.setattr(WorkerPolicy, "apply", apply)
    # Simulate the configured controller and exercise all post-commit hooks.
    path = "/v1/admin/keys"
    data = {"purpose": "test", "access": ["claude", "antigravity"]}
    created = (await server.post(path, headers=KEY, json=data)).json()
    path += "/" + created["owner_id"]
    assert (await server.patch(path, headers=KEY, json={**data, "access":"claude"})).is_success
    assert (await server.delete(path, headers=KEY)).is_success
    assert snapshots == [
        dict(codex=True, claude=True, antigravity=True),
        dict(codex=True, claude=True, antigravity=False),
        dict(codex=True, claude=False, antigravity=False),
    ]


@pytest.mark.parametrize("files,bind,hostname", [
    ([], "", ""),
    (["compose.proxy.yaml"], "192.0.2.10", ""),
    (["compose.proxy.yaml"], "0.0.0.0", "192.0.2.20"),
    (["compose.http.yaml"], "192.0.2.10", ""),
])
def test_compose_bind_and_caddy_bypass(files, bind, hostname):
    import json
    import os
    from pathlib import Path
    import shutil
    import subprocess

    if not shutil.which("docker"):
        pytest.skip("requires Docker Compose")
    cmd = ["docker", "compose", "--env-file", "/dev/null", "-f", "compose.example.yaml"]
    for filename in files:
        cmd.extend(["-f", filename])
    env = dict(os.environ, GATEWAY_HTTP_BIND=bind, GATEWAY_HTTPS_HOST=hostname, COMPOSE_PROFILES="")
    config = subprocess.check_output([*cmd, "config", "--format", "json"], env=env,
                                     cwd=Path(__file__).resolve().parents[1])
    services = json.loads(config)["services"]
    if "compose.http.yaml" in files:
        assert "caddy" not in services
        assert services["gateway"]["ports"][0]["host_ip"] == bind
        return
    caddy = services["caddy"]
    assert caddy["ports"][0]["host_ip"] == (bind or "127.0.0.1")
    values = caddy["environment"]
    assert values["GATEWAY_HTTPS_HOST"] == (hostname or bind or "127.0.0.1")
    assert values["NO_PROXY"] == values["no_proxy"] == "gateway,localhost,127.0.0.1"
