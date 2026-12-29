"""Per-key workspace projected as /workspace for approved file operations."""
import asyncio
import difflib
import re
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .skill_runtime import tool_spec

READ = "workspace_read_file"
PATCH = "workspace_apply_patch"
NAMES = {READ, PATCH}
TOOLS = [
    tool_spec(READ, "Read a UTF-8 text file from this user's /workspace.",
              {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"],
               "additionalProperties": False}),
    tool_spec(PATCH, "Apply a native Codex patch to one file in /workspace. Use Begin Patch, one Add File, "
              "Update File or Delete File header, and End Patch. Use separate calls for distinct files.",
              {"type": "object", "properties": {"patch": {"type": "string"}}, "required": ["patch"],
               "additionalProperties": False}),
]
GUIDANCE = ("For project files both backends share the key's persistent /workspace. Read files using "
            "workspace_read_file; for additions, edits and deletions use workspace_apply_patch. "
            "Use the real Codex apply_patch format, one file per call. The Gateway enforces approval. "
            "For directory listings use marui_terminal. Managed AGENTS.md and memory are separate.")


def workspace(context, owner):
    root = context.scope(owner) / "workspace"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def relative_path(value):
    if not isinstance(value, str):
        raise ValueError("invalid_workspace_path")
    value = value.removeprefix("/workspace/")
    path = PurePosixPath(value)
    if (not path.parts or path.is_absolute() or str(path) != value or ".." in path.parts
            or not value.isprintable() or "\\" in value or len(value) > 500):
        raise ValueError("invalid_workspace_path")
    return path


def read(root, name):
    path = root / name
    if path.resolve() != path or path.is_symlink():
        raise ValueError("invalid_workspace_path")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("workspace_text_file_required")
    return path.read_bytes().decode("utf-8")


async def prepare(root, patch):
    if not isinstance(patch, str) or len(patch) > 12000 or "\x00" in patch:
        raise ValueError("invalid_workspace_patch")
    lines = patch.splitlines()
    if (len(lines) < 3 or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch"
            or any(line.startswith("***") and line != "*** End of File" for line in lines[2:-1])):
        raise ValueError("one_workspace_file_per_patch")
    match = re.fullmatch(r"\*\*\* (Add|Update|Delete) File: (.+)", lines[1])
    if not match:
        raise ValueError("invalid_workspace_patch")
    action, target = match.groups()
    name = relative_path(target)
    before = read(root, name)
    if (action == "Add") != (before is None):
        raise ValueError("workspace_file_exists" if before is not None else "workspace_file_not_found")
    # The patch engine sees only a temporary copy. Its output is committed after approval.
    lines[1] = f"*** {action} File: document"
    with TemporaryDirectory() as temp:
        file = Path(temp) / "document"
        if before is not None:
            file.write_bytes(before.encode())
        proc = await asyncio.create_subprocess_exec(
            "/usr/local/bin/marui-bwrap", "--die-with-parent", "--unshare-all", "--ro-bind", "/usr", "/usr",
            "--bind", temp, "/workspace", "--chdir", "/workspace", "--",
            "/usr/local/bin/marui-codex-native", "--codex-run-as-apply-patch", "\n".join(lines),
            env={"PATH": "/usr/bin"}, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            if await asyncio.wait_for(proc.wait(), 10):
                raise ValueError("workspace_patch_did_not_apply")
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        after = file.read_bytes().decode() if file.exists() else None
    if after is not None and len(after.encode()) > 1024 * 1024:
        raise ValueError("workspace_file_too_large")
    path = "/workspace/" + str(name)
    diff = "".join(difflib.unified_diff((before or "").splitlines(True), (after or "").splitlines(True),
                                        fromfile=path, tofile=path))
    return name, before, after, {"path": path, "action": action, "diff": diff}
