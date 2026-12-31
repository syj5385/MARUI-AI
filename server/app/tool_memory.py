"""Version-bound capabilities for private knowledge documents. No runner filesystem access."""
import json

from . import document_files as md, document_metadata, document_ops, skill_files, tool_history
from .memory_core import MemoryError
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded


def require(condition, code="invalid_skill_arguments"):
    if not condition:
        raise SheetsMcpError(code)


def validate_path(root, path):
    require(isinstance(path, str) and len(path) <= 240 and path.startswith("knowledge/")
            and path.endswith(".md") and path.split("/")[-1].casefold() not in ("agents.md", "system.md"))
    md.path(root, path)


async def settings(db, owner, catalog, change=None):
    from .tool_capabilities import MEMORY
    tools = {}
    for script in tool_history.scripts(owner, catalog["skills"]):
        ops = sorted(set(script.entry.get("operations", [])) & MEMORY.keys())
        if ops:
            tools[script.tool_id] = dict(tool_id=script.tool_id, version=script.version,
                name=script.skill["name"] + " · " + script.name, operations=ops)
    row = await db.one("SELECT * FROM memory_grants WHERE owner_id=?", (owner,))
    revision = row["revision"] if row else 0
    grants = json.loads(row["body"]) if row else []
    if change is not None:
        require(change.get("revision") == revision, "memory_grants_conflict")
        grants = change.get("grants")
        require(isinstance(grants, list) and len(grants) <= 100)
        seen = set()
        for g in grants:
            require(isinstance(g, dict) and set(g) == {"tool_id","version","path","operations"}
                    and isinstance(g["tool_id"], str))
            tool = tools.get(g["tool_id"])
            require(tool and tool["version"] == g["version"], "memory_grants_conflict")
            validate_path(db.general_context.scope(owner), g["path"])
            pair = (g["tool_id"], g["path"])
            ops = g["operations"]
            require(pair not in seen and isinstance(ops, list) and 1 <= len(ops) <= 5
                    and all(op in tool["operations"] for op in ops) and len(set(ops)) == len(ops))
            seen.add(pair)
        revision += 1
        await db.run("INSERT OR REPLACE INTO memory_grants VALUES(?,?,?)", (owner, revision, encoded(grants)))
    return dict(tools=list(tools.values()), grants=grants, revision=revision)


async def apply(db, job, op, args):
    try:
        async with db.tx():
            return await execute(db, job, op, args)
    except MemoryError as exc:
        raise SheetsMcpError(exc.code) from None
    except (OSError, UnicodeError):
        raise SheetsMcpError("memory_unavailable") from None


async def execute(db, job, op, args):
    owner, tid, version = job["owner_id"], job["tool_id"], job["version"]
    denied = "memory_access_denied"
    request = job["request_id"]
    require(job["channel"] == "general" and not request.startswith(("scheduled:", "live:")), denied)
    row = await db.one("""SELECT g.body FROM memory_grants g JOIN clients c USING(owner_id)
        JOIN sessions s USING(owner_id) WHERE g.owner_id=? AND c.enabled AND s.session_id=?
        AND NOT s.archived AND NOT EXISTS(SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)""",
        (owner, job["session_id"]))
    require(row, denied)
    script = tool_history.target(owner, await skill_files.load(db, owner), tid)
    require(script and script.version == version and op in script.entry.get("operations", []), denied)
    paths = [g["path"] for g in json.loads(row["body"]) if g["tool_id"] == tid
             and g["version"] == version and op in g["operations"]]
    require(paths, denied)
    root = db.general_context.scope(owner)
    if op == "gateway.memory.list":
        require(args == {})
        items = []
        for name in sorted(paths):
            text = md.read(root, name)
            if text is not None:
                items.append(dict(path=name, revision=md.revision(text)))
        return dict(items=items)
    path = args.get("path")
    require(path in paths, denied)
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
    require(action in ("create", "append", "update"))
    content = args.get("content")
    require(isinstance(content, str) and content.strip() and set(args) <= {"path","content","expected_revision"})
    # A completion button is single-use per target even if the client minted another request ID.
    identity = request.rsplit(":", 1)[0] if request.startswith("card:") else request
    marker = digest(encoded([job["session_id"], identity, tid, version, path]))
    fingerprint = tool_history.fingerprint([op, args])
    saved = await db.one("SELECT * FROM memory_receipts WHERE owner_id=? AND marker=?", (owner, marker))
    if saved:
        require(saved["fingerprint"] == fingerprint, "memory_already_submitted")
        return dict(json.loads(saved["result"]), replayed=True)
    change = dict(path=path, action="create" if action == "create" else "update")
    if action == "create":
        require("expected_revision" not in args)
        document_metadata.prepare(path, content, require=True)
    else:
        require(before is not None, "document_not_found")
        require(action == "append" or "expected_revision" in args)
        change["expected_revision"] = args.get("expected_revision", revision)
    change["append" if action == "append" else "content"] = content
    if action == "append" and db.general_context.uses_knowledge(owner):
        # Never let legacy metadata normalization turn an append grant into a rewrite.
        require(document_metadata.prepare(path, before + content, before).startswith(before),
                "invalid_document_metadata")
    result = await document_ops.apply(db, owner, [change], "skill", tid, allowed={path})
    receipt = result["files"][0]
    await db.run("INSERT INTO memory_receipts VALUES(?,?,?,?)", (owner, marker, fingerprint, encoded(receipt)))
    return receipt
