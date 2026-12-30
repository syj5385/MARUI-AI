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


@pytest.mark.parametrize("version", ["3.0.4", "4.0.1"])
def test_install_selects_and_validates_before_replacing(monkeypatch, version):
    from scripts import gateway_apparmor as aa

    original = aa.ROOT / "runtime" / aa.PROFILE
    source = original.read_text()
    expected = source
    if version.startswith("3."):
        expected = source.replace("abi/4.0", "abi/3.0").replace("  userns,\n", "")
    calls = []

    def version_output(cmd, **kwargs):
        assert cmd == [aa.PARSER, "--version"]
        assert kwargs["env"]["LC_ALL"] == "C"
        return f"AppArmor parser version {version}\nCopyright"

    def record(*args):
        if args[0] == "install":
            assert args[-2].read_text() == expected
        calls.append(args)

    monkeypatch.setattr(aa.subprocess, "check_output", version_output)
    monkeypatch.setattr(aa.os, "geteuid", lambda: 0)
    monkeypatch.setattr(aa, "run", record)
    aa.install_profile()
    check, install, load = calls
    candidate = check[-1]
    assert check == (aa.PARSER, "-Q", "-T", candidate)
    assert install[-2:] == (candidate, "/etc/apparmor.d/marui-gateway")
    assert load == (aa.PARSER, "-r", "-T", install[-1])
    assert not candidate.exists()
    assert original.read_text() == source


@pytest.mark.parametrize("version", ["", "AppArmor parser version 2.13", "AppArmor parser version 5.0"])
def test_unknown_version_does_not_install(monkeypatch, version):
    from scripts import gateway_apparmor as aa

    monkeypatch.setattr(aa.subprocess, "check_output", lambda *args, **kwargs: version)
    monkeypatch.setattr(aa, "run", lambda *args: pytest.fail("unexpected installation"))
    with pytest.raises(SystemExit, match="AppArmor parser"):
        aa.install_profile()


def test_invalid_profile_does_not_replace_installed_policy(monkeypatch):
    from scripts import gateway_apparmor as aa

    calls = []

    def reject(*args):
        calls.append(args)
        raise aa.subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(aa, "parser_major", lambda: 3)
    monkeypatch.setattr(aa, "run", reject)
    with pytest.raises(aa.subprocess.CalledProcessError):
        aa.install_profile()
    assert len(calls) == 1 and "-Q" in calls[0]
    assert not calls[0][-1].exists()


def test_manual_jammy_workaround_is_idempotent(tmp_path, monkeypatch):
    from scripts import gateway_apparmor as aa

    monkeypatch.setattr(aa, "parser_major", lambda: 3)
    compatible = aa.selected_profile()
    (tmp_path / "runtime").mkdir()
    (tmp_path / "runtime" / aa.PROFILE).write_text(compatible)
    monkeypatch.setattr(aa, "ROOT", tmp_path)
    assert aa.selected_profile() == compatible
