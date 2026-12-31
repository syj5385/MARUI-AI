"""Version-bound capabilities for private knowledge documents. No runner filesystem access."""
import json
import os

from . import memory_policy, document_files as md, document_metadata, document_ops, skill_files, tool_history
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


def granted(paths, path):
    return paths is None or any(path == grant or (grant.endswith("/") and path.startswith(grant)) for grant in paths)


def listing(root, paths, args):
    offset = args.get("offset", 0)
    prefix = args.get("path", "")
    require(set(args) <= {"path", "offset"} and type(offset) is int and offset >= 0)
    if "path" in args:
        require(isinstance(prefix, str) and prefix.endswith("/") and granted(paths, prefix), "memory_access_denied")
        md.directory(root, prefix)
        paths = [prefix]
    if paths is None:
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
    for grant in paths:
        if not grant.endswith("/"):
            if md.path(root, grant).exists():
                names.add(grant)
            continue
        for base, dirs, files in os.walk(md.directory(root, grant)):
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


async def settings(db, owner, catalog, change=None):
    from .tool_capabilities import MEMORY
    row = await db.one("SELECT * FROM memory_grants WHERE owner_id=?", (owner,))
    policies = json.loads(row["policies"]) if row else {}
    skills = {}
    tools = {}
    for script in tool_history.scripts(owner, catalog["skills"]):
        ops = sorted(set(script.entry.get("operations", [])) & MEMORY.keys())
        if ops:
            sid = script.skill["id"]
            if sid not in skills:
                skills[sid] = memory_policy.policy(script.skill, policies)
            tools[script.tool_id] = dict(tool_id=script.tool_id, version=script.version, skill_id=sid,
                name=script.skill["name"] + " · " + script.name, operations=ops)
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
            require(pair not in seen and isinstance(ops, list) and 1 <= len(ops) <= len(MEMORY)
                    and all(op in tool["operations"] for op in ops) and len(set(ops)) == len(ops))
            require("gateway.memory.mkdir" not in ops or g["path"].endswith("/"))
            seen.add(pair)
        previous = json.loads(row["body"]) if row else []
        if previous != grants:
            # A wider path grant must not inherit an old scoped approval.
            for sid, policy in list(policies.items()):
                if not policy.get("trusted") and not policy.get("review"):
                    del policies[sid]
        if "policy" in change:
            memory_policy.configure(skills, policies, change["policy"])
        await memory_policy.store(db, owner, revision, grants, policies)
        return await settings(db, owner, catalog)
    return dict(tools=list(tools.values()), grants=grants, revision=revision, skills=list(skills.values()))


async def apply(db, job, op, args, *, runtime=None):
    answers = {}
    try:
        while True:
            try:
                async with db.tx():
                    if runtime is not None:
                        fresh = await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL AND cancel=0",
                                             (job["job_id"],))
                        require(fresh, "cancelled")
                        await runtime.check(fresh)
                        job = fresh
                    return await execute(db, job, op, args, answers, runtime)
            except memory_policy.Review as review:
                answers[review.token] = await memory_policy.ask(runtime, job, review)
    except MemoryError as exc:
        raise SheetsMcpError(exc.code) from None
    except (OSError, UnicodeError):
        raise SheetsMcpError("memory_unavailable") from None


async def execute(db, job, op, args, answers, runtime):
    owner, tid, version = job["owner_id"], job["tool_id"], job["version"]
    denied = "memory_access_denied"
    request = job["request_id"]
    from .approvals import scheduled_turn
    require(job["channel"] == "general" and not request.startswith(("scheduled:", "phone:", "live:"))
            and not await scheduled_turn(db, owner, job.get("turn_id")), denied)
    row = await db.one("""SELECT g.* FROM memory_grants g JOIN clients c USING(owner_id)
        JOIN sessions s USING(owner_id) WHERE g.owner_id=? AND c.enabled AND s.session_id=?
        AND NOT s.archived AND NOT EXISTS(SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)""",
        (owner, job["session_id"]))
    require(row, denied)
    script = tool_history.target(owner, await skill_files.load(db, owner), tid)
    require(script and script.version == version and op in script.entry.get("operations", []), denied)
    skill = memory_policy.policy(script.skill, json.loads(row["policies"]))
    require(all(key[2:4] == (skill["stamp"], row["revision"]) for key in answers), "approval_changed")
    paths = None
    if not skill["trusted"] and not skill["review"]:
        paths = [g["path"] for g in json.loads(row["body"]) if g["tool_id"] == tid
                 and g["version"] == version and op in g["operations"]]
        require(paths, denied)

    async def authorize():
        await memory_policy.authorize(db, job, row, skill, op, args.get("path"), answers, runtime)

    root = db.general_context.scope(owner)
    if op == "gateway.memory.list":
        await authorize()
        return listing(root, paths, args)
    path = args.get("path")
    require(isinstance(path, str) and path, denied)
    if op == "gateway.memory.mkdir":
        require(set(args) == {"path"})
        require(granted(paths, path.removesuffix("/") + "/"), denied)
        await authorize()
        return md.mkdir(db, root, path)
    require(not path.endswith("/") and granted(paths, path), denied)
    validate_path(root, path)
    if op not in memory_policy.WRITE:
        await authorize()
    elif skill["review"]:
        # Do not expose existence or revision of a target before renewed trust.
        await memory_policy.authorize(db, job, row, skill, "trust", path, answers, runtime)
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
    if op in memory_policy.WRITE:
        require(revision == change["expected_revision"], "memory_version_conflict")
        await authorize()
    result = await document_ops.apply(db, owner, [change], "skill", tid, allowed={path})
    receipt = result["files"][0]
    await db.run("INSERT INTO memory_receipts VALUES(?,?,?,?)", (owner, marker, fingerprint, encoded(receipt)))
    return receipt
