"""Calculate the next Windows version from published assets, including joint releases."""
import os
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

APP = Path("server/MaruiWindowsNative/src/MaruiWindowsNative.App")
ASSET = re.compile(r"MaruiWindowsNative-Setup-([0-9]+)\.([0-9]+)\.([0-9]+)\.exe")


def next_version(base, names):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", base):
        raise ValueError(f"Invalid project version: {base}")
    initial = tuple(map(int, base.split(".")))
    published = [tuple(map(int, match.groups())) for name in names
                 if (match := ASSET.fullmatch(name))]
    major, minor, patch = max(published, default=initial)
    if initial[:2] > (major, minor):
        return base
    if patch >= 65534:
        raise ValueError("Increase the Windows project major or minor version")
    return f"{major}.{minor}.{patch + 1}"


if __name__ == "__main__":
    base = ET.parse(APP / "MaruiWindowsNative.App.csproj").findtext("PropertyGroup/Version")
    # A failed lookup must stop the build, never reset the version counter.
    assets = subprocess.check_output([
        "gh", "api", "--paginate", "repos/{owner}/{repo}/releases?per_page=100",
        "--jq", ".[] | select(.draft == false and .prerelease == false) | .assets[].name",
    ], encoding="utf-8")
    version = next_version(base, assets.splitlines())
    print(f"Windows build version: {version}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"version={version}", file=output)
