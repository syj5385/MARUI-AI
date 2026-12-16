"""Approval settings for isolated script entry, independent of SDK effect approvals."""
from . import tool_capabilities as caps, tool_history
from .keys import can_approve_general_tools
from .store import uid

MODES = {"tool_auto": "auto", "tool_conditional": "conditional", "tool_ask": "ask"}


def descriptor(tid, version, name, operations, library=True):
    return dict(id=tid, version=version, name=name, operations=sorted(operations), library=library)


def signature(spec):
    # The script version already covers every declared source, schema, operation and wheel.
    dependencies = [(op, caps.ADAPTERS.get(op, {}).get("release"), caps.SDK.get(op))
                    for op in sorted(spec["operations"])]
    return tool_history.fingerprint([spec["id"], spec["version"], dependencies])


async def sdk_defaults(db, owner):
    return {r["digest"]: r["mode"] for r in await db.all(
        "SELECT digest,mode FROM sdk_execution_defaults WHERE owner_id=?", (owner,))}


def describe(spec, default, saved, sequence, defaults=None):
    stamp = signature(spec)
    expired = bool(saved and (saved["stamp"] != stamp or saved["activation"] != sequence))
    selected = saved["mode"] if saved and not expired else "inherit"
    # A replacement cannot inherit a prior grant, including on restore.
    review = expired or (not saved and sequence > 1)
    inherited = "ask" if spec["operations"] else default
    direct = caps.direct(spec["operations"])
    if direct and defaults and spec.get("library", True):
        # A raw declaration or extra permission must not inherit an SDK-only grant.
        modes = [defaults.get(caps.ADAPTERS.get(op, {}).get("release"), "ask") for op in spec["operations"]]
        inherited = max(modes, key=("auto", "conditional", "ask").index)
    mode = "ask" if review else selected if selected != "inherit" else inherited
    extra = {"direct":True, "inherited":inherited} if direct else {}
    return dict(**extra, mode=mode, selected=selected, default=default, review=review,
                revision=saved["revision"] if saved else "", activation=sequence, stamp=stamp)


async def state(db, owner, spec, default):
    saved = None
    sequence = 0
    if spec["library"]:
        saved = await db.one("SELECT * FROM execution_preferences WHERE owner_id=? AND tool_id=?", (owner,spec["id"]))
        row = await db.one("SELECT MAX(sequence) seq FROM tool_activations WHERE owner_id=? AND tool_id=?", (owner,spec["id"]))
        sequence = row["seq"] or 0
    return describe(spec, default, saved, sequence, await sdk_defaults(db,owner) if caps.direct(spec["operations"]) else None)


async def decorate(db, owner, report):
    client = await db.one("SELECT role,general_tool_access,general_tool_approval_mode FROM clients WHERE owner_id=?", (owner,))
    if not client or not can_approve_general_tools(client):
        return
    default = report["execution_default"] = client["general_tool_approval_mode"]
    saved = {r["tool_id"]:r for r in await db.all("SELECT * FROM execution_preferences WHERE owner_id=?", (owner,))}
    active = {r["tool_id"]:r["seq"] for r in await db.all(
        "SELECT tool_id,MAX(sequence) seq FROM tool_activations WHERE owner_id=? GROUP BY tool_id", (owner,))}
    defaults = await sdk_defaults(db, owner)
    for tool in report["tools"]:
        if tool["kind"] == "script" and tool.get("general_allowed"):
            tid = tool["id"]
            tool["execution"] = describe(tool, default, saved.get(tid), active.get(tid,0), defaults)


async def save(db, owner, tid, expected, mode):
    """Called only inside a write transaction. Resolve identity from the owner's live catalog."""
    from . import skill_files
    client = await db.one("""SELECT role,general_tool_access,general_tool_approval_mode
        FROM clients WHERE owner_id=? AND enabled""",(owner,))
    if not client or not can_approve_general_tools(client):
        return None
    item = tool_history.target(owner, await skill_files.load(db,owner), tid)
    if not item or not set(item.entry.get("operations",[])) <= caps.GENERAL:
        return None
    spec = descriptor(tid,item.version,item.name,item.entry.get("operations",[]))
    current = await state(db,owner,spec,client["general_tool_approval_mode"])
    if any(current[k] != expected[k] for k in ("revision","activation","stamp","default")):
        return None
    await db.run("""INSERT OR REPLACE INTO execution_preferences(owner_id,tool_id,stamp,activation,mode,revision)
        VALUES(?,?,?,?,?,?)""",(owner,tid,current["stamp"],current["activation"],mode,uid("exec")))
    return await state(db,owner,spec,current["default"])
