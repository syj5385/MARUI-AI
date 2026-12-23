"""Approval settings for isolated script entry, independent of SDK effect approvals."""
from . import tool_capabilities as caps, tool_history
from .keys import can_approve_general_tools
from .store import uid

CONSENT_SECONDS = 5 * 60
MODES = {"tool_auto": "auto"}


def descriptor(tid, version, name, operations, library=True):
    return dict(id=tid, version=version, name=name, operations=sorted(operations), library=library)


def signature(spec):
    # The script version already covers every declared source, schema, operation and wheel.
    return tool_history.fingerprint([spec["id"], spec["version"], sorted(spec["operations"])])


def approval_id(spec):
    if spec["library"]:
        return spec["id"]
    return "temporary."+tool_history.fingerprint([spec["name"],spec["version"]])


async def targets(db,owner):
    import json
    row=await db.one("SELECT operations FROM first_use_settings WHERE owner_id=?",(owner,))
    return json.loads(row["operations"]) if row else ["gateway.file.*","gateway.network"]


def matches(operations,checks):
    return any(op in checks or op.startswith("gateway.file.") and "gateway.file.*" in checks for op in operations)


def describe(spec, default, saved, sequence, checks=None):
    stamp=signature(spec)
    checks=checks if checks is not None else ["gateway.file.*","gateway.network"]
    selected=saved["mode"] if saved and saved["stamp"] else "inherit"
    inherited="ask" if matches(spec["operations"],checks) else "auto"
    mode=selected if selected!="inherit" else inherited
    return dict(mode=mode,inherited=inherited,direct=not spec.get("local_file",False),selected=selected,default=default,review=False,
                revision=saved["revision"] if saved else "", activation=sequence,stamp=stamp)


async def state(db,owner,spec,default):
    key=approval_id(spec)
    saved=await db.one("SELECT * FROM execution_preferences WHERE owner_id=? AND tool_id=?", (owner,key))
    row=await db.one("SELECT MAX(sequence) seq FROM tool_activations WHERE owner_id=? AND tool_id=?", (owner,key))
    return describe(spec,default,saved,row["seq"] or 0,await targets(db,owner))


async def remember(db,owner,spec,state,mode="auto"):
    await db.run("""INSERT OR REPLACE INTO execution_preferences(owner_id,tool_id,stamp,activation,mode,revision)
        VALUES(?,?,?,?,?,?)""",(owner,approval_id(spec),state["stamp"],state["activation"],mode,uid("exec")))


async def decorate(db,owner,report):
    client=await db.one("SELECT role,service_development_access,general_tool_approval_mode FROM clients WHERE owner_id=?", (owner,))
    if not client or not can_approve_general_tools(client):
        return
    default=report["execution_default"]=client["general_tool_approval_mode"]
    checks=report["first_use"]=await targets(db,owner)
    report["sdk_choices"]=sorted({("gateway.file.*" if op.startswith("gateway.file.") else op) for op in caps.GENERAL})
    saved={r["tool_id"]:r for r in await db.all("SELECT * FROM execution_preferences WHERE owner_id=?",(owner,))}
    active={r["tool_id"]:r["seq"] for r in await db.all("SELECT tool_id,MAX(sequence) seq FROM tool_activations WHERE owner_id=? GROUP BY tool_id",(owner,))}
    for tool in report["tools"]:
        if tool["kind"]=="script" and tool.get("general_allowed"):
            tid=tool["id"]
            tool["execution"]=describe(tool,default,saved.get(tid),active.get(tid,0),checks)


async def save(db, owner, tid, expected, mode):
    """Called only inside a write transaction. Resolve identity from the owner's live catalog."""
    from . import skill_files
    client = await db.one("""SELECT role,service_development_access,general_tool_approval_mode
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


async def interactive(db, owner, sid, item, args, channel, request, error, *, temporary=False):
    """Bind browser/API consent to one immutable invocation. Caller owns transaction."""
    import json, time, secrets
    from . import vault
    from .approvals import instruction_decision
    ops=item.entry.get("operations",[])
    spec=descriptor(item.tool_id,item.version,item.name,ops,not temporary)
    client=await db.one("SELECT general_tool_approval_mode AS mode FROM clients WHERE owner_id=? AND enabled",(owner,))
    if not client:
        raise error("tool_not_allowed",403)
    current=await state(db,owner,spec,client["mode"])
    mode=current["mode"]
    if "conditional" in (client["mode"],mode):
        rule=instruction_decision(await db.workspace_permissions(owner),
                                  {"kind":"isolated_tool","rawInput":{"path":"/"+item.name}})
        if rule=="deny":
            raise error("approval_policy_denied",403)
        if mode=="conditional":
            mode="auto" if rule=="allow" else "ask"
    auth=await vault.resolve(db,owner,item,args,channel)
    proof=auth and auth["proof"]
    if mode=="auto" and (not auth or not auth["ask"]):
        return proof
    now=time.monotonic()
    pending=db.tool_runtime.first_use
    for key in list(pending):
        if pending[key][0]<now:
            del pending[key]
    identity=tool_history.fingerprint([owner,sid,channel,current,proof,request.url.path,args])
    nonce=request.headers.get("x-tool-consent","")
    choice=request.headers.get("x-tool-decision")
    if nonce:
        record=pending.pop((owner,nonce),None)
        if not record or record[1]!=identity or choice not in ("once","auto"):
            raise error("approval_changed",409)
        if choice=="auto":
            await remember(db,owner,spec,current)
        return proof
    nonce=secrets.token_hex(24)
    pending[(owner,nonce)]=(now+CONSENT_SECONDS,identity)
    raise error("tool_first_use",409,json.dumps({"nonce":nonce,"name":item.name,"operations":ops,
        "account":auth and auth["alias"]},ensure_ascii=False))
