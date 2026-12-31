"""Version-bound capabilities for private knowledge documents. No runner filesystem access."""
import json
import os

from . import document_files as md, document_metadata, document_ops, skill_files, tool_history
from .memory_core import MemoryError
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded


def require(condition, code="invalid_skill_arguments"):
    if not condition:
        raise SheetsMcpError(code)


def validate_path(root, path):
    require(isinstance(path, str) and len(path) <= 240 and "/" in path)
    folder, leaf = path.rsplit("/", 1)
    md.directory(root, folder + "/")
    if leaf:
        require(leaf.endswith(".md") and leaf.casefold() not in ("agents.md", "system.md"))
        md.path(root, path)


def listing(root, args):
    offset = args.get("offset", 0)
    prefix = args.get("path", "")
    require(set(args) <= {"path", "offset"} and type(offset) is int and offset >= 0)
    if "path" in args:
        require(isinstance(prefix, str) and prefix.endswith("/"), "memory_access_denied")
        md.directory(root, prefix)
        paths = [prefix]
    else:
        paths = []
        if root.exists():
            for item in root.iterdir():
                if not item.is_dir():
                    continue
                try:
                    md.directory(root, item.name)
                except MemoryError:
                    continue
                paths.append(item.name + "/")
    names = set()
    for folder_path in paths:
        for base, dirs, files in os.walk(md.directory(root, folder_path)):
            folder = os.path.relpath(base, root) + "/"
            try:
                md.directory(root, folder)
            except MemoryError:
                dirs.clear()
                continue
            names.add(folder)
            for leaf in files:
                if not leaf.endswith(".md"):
                    continue
                name = folder + leaf
                try:
                    validate_path(root, name)
                except (MemoryError, SheetsMcpError):
                    continue
                names.add(name)
    items = []
    for name in sorted(names)[offset:offset+100]:
        if name.endswith("/"):
            items.append(dict(path=name, kind="folder"))
        else:
            items.append(dict(path=name, revision=md.revision(md.read(root, name))))
    result = dict(items=items)
    if len(names) > offset + 100:
        result["next_offset"] = offset + 100
    return result


async def apply(db, job, op, args, *, runtime=None):
    try:
        async with db.tx():
            if runtime is not None:
                job = await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL AND cancel=0",
                                   (job["job_id"],))
                require(job, "cancelled")
                await runtime.check(job)
            return await execute(db, job, op, args)
    except MemoryError as exc:
        raise SheetsMcpError(exc.code) from None
    except (OSError, UnicodeError):
        raise SheetsMcpError("memory_unavailable") from None


async def execute(db, job, op, args):
    owner, tid, version = job["owner_id"], job["tool_id"], job["version"]
    denied = "memory_access_denied"
    request = job["request_id"]
    from .approvals import scheduled_turn
    require(job["channel"] == "general" and not request.startswith(("scheduled:", "phone:", "live:"))
            and not await scheduled_turn(db, owner, job.get("turn_id")), denied)
    row = await db.one("""SELECT 1 FROM clients c
        JOIN sessions s USING(owner_id) WHERE c.owner_id=? AND c.enabled AND s.session_id=?
        AND NOT s.archived AND NOT EXISTS(SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)""",
        (owner, job["session_id"]))
    require(row, denied)
    script = tool_history.target(owner, await skill_files.load(db, owner), tid)
    require(script and script.version == version and op in script.entry.get("operations", []), denied)
    root = db.general_context.scope(owner)
    if op == "gateway.memory.list":
        return listing(root, args)
    path = args.get("path")
    require(isinstance(path, str) and path, denied)
    if op == "gateway.memory.mkdir":
        require(set(args) == {"path"})
        return md.mkdir(db, root, path)
    require(not path.endswith("/"), denied)
    validate_path(root, path)
    before = md.read(root, path)
    revision = md.revision(before)
    if op == "gateway.memory.read":
        offset = args.get("offset", 0)
        require(before is not None, "document_not_found")
        require(set(args) <= {"path","offset","expected_revision"} and type(offset) is int
                and 0 <= offset <= len(before))
        require(args.get("expected_revision", revision) == revision, "memory_version_conflict")
        end = offset + 4096
        return dict(path=path, revision=revision, content=before[offset:end],
                    next_offset=end if end < len(before) else None)

    action = op.rsplit(".", 1)[-1]
    require(action in ("create", "append", "update", "delete"))
    content = args.get("content")
    if action == "delete":
        require(set(args) == {"path", "expected_revision"} and isinstance(args["expected_revision"], str))
    else:
        require(isinstance(content, str) and content.strip() and set(args) <= {"path","content","expected_revision"})
    # A completion button is single-use per target even if the client minted another request ID.
    identity = request.rsplit(":", 1)[0] if request.startswith("card:") else request
    marker = digest(encoded([job["session_id"], identity, tid, version, path]))
    fingerprint = tool_history.fingerprint([op, args])
    saved = await db.one("SELECT * FROM memory_receipts WHERE owner_id=? AND marker=?", (owner, marker))
    if saved:
        require(saved["fingerprint"] == fingerprint, "memory_already_submitted")
        return dict(json.loads(saved["result"]), replayed=True)
    change = dict(path=path, action="update" if action == "append" else action)
    if action == "create":
        require("expected_revision" not in args)
        document_metadata.prepare(path, content, require=True)
    else:
        require(before is not None, "document_not_found")
        require(action == "append" or "expected_revision" in args)
        change["expected_revision"] = args.get("expected_revision", revision)
    if action != "delete":
        change["append" if action == "append" else "content"] = content
    if action == "append" and db.general_context.uses_knowledge(owner):
        # Never let legacy metadata normalization turn an append grant into a rewrite.
        require(document_metadata.prepare(path, before + content, before).startswith(before),
                "invalid_document_metadata")
    if action in ("update", "delete"):
        require(revision == change["expected_revision"], "memory_version_conflict")
    result = await document_ops.apply(db, owner, [change], "skill", tid, allowed={path})
    receipt = result["files"][0]
    await db.run("INSERT INTO memory_receipts VALUES(?,?,?,?)", (owner, marker, fingerprint, encoded(receipt)))
    return receipt
