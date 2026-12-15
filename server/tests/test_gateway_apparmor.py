import pytest

from app.isolation import failure_reason
from scripts.gateway_apparmor import OVERLAY, add_overlay


@pytest.mark.parametrize("files", [
    "compose.yaml", "compose.yaml:compose.http.yaml",
    "compose.yaml:compose.http.yaml:compose.antigravity.yaml",
])
def test_preserve_host_settings(files):
    text = f'LIVE_INFERENCE=1\nCOMPOSE_FILE="{files}" # local\nGATEWAY_HTTP_PORT=8999\n'
    configured = add_overlay(text)
    assert configured == text.replace(files, files + ":" + OVERLAY)
    assert add_overlay(configured) == configured


def test_default_preserves_override(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "compose.override.yaml").touch()
    text = "# COMPOSE_FILE=example\nLIVE_INFERENCE=0\n"
    assert add_overlay(text) == text + "COMPOSE_FILE=compose.yaml:compose.override.yaml:" + OVERLAY + "\n"


@pytest.mark.parametrize("text", ["COMPOSE_FILE=${SOME_PATH}", "COMPOSE_FILE=x\nCOMPOSE_FILE=y"])
def test_ambiguous_env_is_not_rewritten(text):
    with pytest.raises(SystemExit):
        add_overlay(text)


def test_isolation_reason_never_echoes_stderr():
    diagnostic = failure_reason(1, b"bwrap: Failed to make / slave: Permission denied\nsecret")
    assert "AppArmor" in diagnostic and "secret" not in diagnostic
    assert "secret" not in failure_reason(1, b"secret")
    assert failure_reason(13, b"") == "network reachable"
