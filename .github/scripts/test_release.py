"""Offline regression tests for main push detection and the single release command."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from windows_version import next_version

SCRIPTS = Path(__file__).resolve().parent


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        GITHUB_SHA="abc123", GITHUB_RUN_ID="4", GITHUB_RUN_ATTEMPT="2",
                        GITHUB_RUN_NUMBER="15", RUNNER_TEMP=tmp.name,
                        GITHUB_OUTPUT=str(self.root / "output"))
        for name, command in {
            "gh": 'echo called >> calls; printf "%s\\n" "$@" > args',
            "git": 'case "$1" in diff) cat paths;; cat-file) exit 0;; *) exit 1;; esac',
        }.items():
            path = self.root / name
            path.write_text("#!/bin/sh\n" + command + "\n")
            path.chmod(0o755)

    def script(self, name, **env):
        return subprocess.run(["bash", str(SCRIPTS / name)], cwd=self.root,
                              env={**self.env, **env}, text=True, capture_output=True)

    def test_versions(self):
        self.assertEqual(next_version("1.1.0", []), "1.1.1")
        names = ["MaruiWindowsNative-Setup-1.1.10.exe", "MaruiWindowsNative-Setup-1.1.9.exe",
                 "MaruiWindowsNative-Setup-1.1.11.exe.sha256", "MaruiAndroidNative-9.0.0.apk"]
        self.assertEqual(next_version("1.1.0", names), "1.1.11")
        self.assertEqual(next_version("1.2.0", names), "1.2.0")

    def test_changed_paths(self):
        win = "server/MaruiWindowsNative/"
        android = "server/MaruiAndroidNative/app/src/"
        for paths, expected in [
            ([win + "src/file.cs"], ("windows", "release")),
            ([win + "installer/setup.iss"], ("windows", "release")),
            ([win + "README.md", win + "tests/Tests.cs", android + "test/X.java"], ()),
            ([android + "main/X.java", win + "src/file.cs"], ("apk", "windows", "release")),
            (["server/app/main.py"], ("server", "release")),
        ]:
            with self.subTest(paths=paths):
                (self.root / "paths").write_text("\n".join(paths) + "\n")
                result = self.script("release-plan.sh", GITHUB_EVENT_NAME="push", BEFORE_SHA="def456")
                self.assertEqual(result.returncode, 0, result.stderr)
                enabled = tuple(line.split("=")[0] for line in result.stdout.splitlines()
                                if line.endswith("=true"))
                self.assertEqual(enabled, expected)

    def test_manual_artifact_only(self):
        plan = self.script("release-plan.sh", GITHUB_EVENT_NAME="workflow_dispatch",
                           DEPLOY_SERVER="false", DEPLOY_WINDOWS="true", DEPLOY_APK="false",
                           CREATE_RELEASE="false")
        self.assertIn("windows=true", plan.stdout)
        self.assertIn("release=false", plan.stdout)

    def publish(self, server=False, android=False, windows=True):
        return self.script("publish-release.sh", SERVER_CHANGED=str(server).lower(),
                           WINDOWS_CHANGED=str(windows).lower(), APK_CHANGED=str(android).lower(),
                           VERSION_NAME="1.2.5", VERSION_CODE="100", WINDOWS_VERSION="1.1.1")

    def asset(self, prefix, name):
        folder = self.root / f"{prefix}-release-4-2"
        folder.mkdir()
        (folder / ("android-update.json" if prefix=="apk" else "windows-update.json")).write_text("{}")
        path = folder / name
        path.write_bytes(b"binary")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (folder / (name + ".sha256")).write_text(f"{digest}  {name}\n")
        return path

    def test_combined_release(self):
        exe = self.asset("windows", "MaruiWindowsNative-Setup-1.1.1.exe")
        apk = self.asset("apk", "app.apk")
        result = self.publish(server=True, android=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "calls").read_text(), "called\n")
        args = (self.root / "args").read_text().splitlines()
        self.assertEqual(args[:3], ["release", "create", "v1.2.5"])
        expected = {str(p) + suffix for p in (exe, apk) for suffix in ("", ".sha256")}
        expected.update([str(exe.parent/"windows-update.json"),str(apk.parent/"android-update.json")])
        self.assertEqual(set(args[-6:]), expected)

    def test_android_only(self):
        apk = self.asset("apk", "app.apk")
        self.assertEqual(self.publish(android=True, windows=False).returncode, 0)
        args = (self.root / "args").read_text().splitlines()
        self.assertEqual(args[-2:], [str(apk), str(apk) + ".sha256"])

    def test_windows_only(self):
        self.asset("windows", "MaruiWindowsNative-Setup-1.1.1.exe")
        self.assertEqual(self.publish().returncode, 0)
        self.assertIn("windows-v1.1.1", (self.root / "args").read_text())

    def test_require_platform_metadata(self):
        exe = self.asset("windows", "MaruiWindowsNative-Setup-1.1.1.exe")
        (exe.parent/"windows-update.json").unlink()
        self.assertNotEqual(self.publish().returncode, 0)
        apk = self.asset("apk","app.apk")
        (apk.parent/"android-update.json").unlink()
        self.assertNotEqual(self.publish(android=True,windows=False).returncode,0)
        self.assertFalse((self.root/"calls").exists())

    def test_windows_manifest_step_on_runner_shell(self):
        # Exercise the exact workflow command using macOS /bin/bash (3.2 on the release host).
        workflow = (SCRIPTS.parent / "workflows/deploy.yml").read_text()
        step = workflow.split("- name: Prepare signed Windows metadata", 1)[1].split("- name:", 1)[0]
        command = step.split("run: |", 1)[1]
        for verify in ("false", "true"):
            with self.subTest(verify=verify):
                result = subprocess.run(["/bin/bash", "-c",
                    'python3() { printf "%s\\n" "$@"; }\n' + command],
                    cwd=self.root, text=True, capture_output=True,
                    env={**self.env, "NOTES":"test", "VERIFY_ONLY":verify})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(),
                    ["server/scripts/publish_windows.py", str(self.root / "windows-release-4-2")])

    def test_server_only(self):
        self.assertEqual(self.publish(server=True, windows=False).returncode, 0)
        self.assertIn("server-", (self.root / "args").read_text())

    def test_missing_or_corrupted_installer_blocks_release(self):
        self.assertNotEqual(self.publish().returncode, 0)
        self.asset("windows", "MaruiWindowsNative-Setup-1.1.1.exe").write_bytes(b"bad")
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertFalse((self.root / "calls").exists())


if __name__ == "__main__":
    unittest.main()
