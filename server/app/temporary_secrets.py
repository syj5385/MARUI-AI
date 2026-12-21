"""Host-owned credentials bound to verified session targets and original uploads."""
import json

from . import document_context, secret_contract, tool_history, tool_schema
from .store import uid
from .sheets_mcp_client import SheetsMcpError

SCHEMA = """
CREATE TABLE IF NOT EXISTS temporary_secrets(
 card_id TEXT PRIMARY KEY REFERENCES vault_cards(id) ON DELETE CASCADE,
 binding TEXT NOT NULL CHECK(binding IN ('session','attachment')),
 source TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
 upload_id TEXT, ref TEXT, name TEXT, shape TEXT NOT NULL, revision TEXT NOT NULL, cipher BLOB,
 CHECK((binding='attachment')=(upload_id IS NOT NULL)),
 FOREIGN KEY(source,upload_id) REFERENCES chat_uploads(turn_id,upload_id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS temporary_upload ON temporary_secrets(source,upload_id);
CREATE TABLE IF NOT EXISTS temporary_secret_jobs(
 job_id TEXT PRIMARY KEY REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
 card_id TEXT NOT NULL REFERENCES temporary_secrets(card_id) ON DELETE CASCADE);
CREATE TRIGGER IF NOT EXISTS remove_temporary_card AFTER DELETE ON temporary_secrets
 BEGIN DELETE FROM vault_cards WHERE id=OLD.card_id; END;
"""

REQUIRED = "temporary_secret_required"
EXPIRED = "temporary_secret_expired"


def ensure(ok, code=EXPIRED):
    if not ok:
        raise SheetsMcpError(code)


def partition(fields, binding=None, file_input=False):
    """An explicit file-only card can also narrow a legacy password-only tool."""
    permanent = [f for f in fields if f.get("binding","tool")=="tool"]
    temporary = [f for f in fields if f.get("binding","tool")!="tool"]
    if binding=="attachment" and not temporary:
        ensure(file_input and permanent and all(f["kind"]=="password" for f in permanent),
               "invalid_secret_contract")
        return [], permanent
    if binding:
        ensure(temporary and all(f["binding"]==binding for f in temporary),"invalid_secret_contract")
    return permanent, temporary


def shape(fields):
    return tool_history.fingerprint(sorted((f["id"],f["kind"],f.get("required",True)) for f in fields))


async def upload(db, turn, ref=None):
    """Use exact turn + upload identity even when a fork preserved an upload UUID."""
    src=await document_context.origin(db,turn)
    ensure(src and src["session_id"]==turn["session_id"],"attachment_unavailable")
    root=src["turn_id"]
    current=json.loads(src["input"] or "null")
    if ref is not None:
        ensure(isinstance(ref,str) and 0<len(ref)<=128,"attachment_unavailable")
        root,sep,index=ref.partition("/upload/")
        ensure(sep and index.isascii() and index.isdecimal() and str(int(index))==index,"attachment_unavailable")
        ensure(root==src["turn_id"] or not (isinstance(current,dict) and current.get("attachments")),
               "use_current_attachments")
    row=await db.one("""SELECT input FROM turns WHERE session_id=? AND turn_id=?
        AND ordinal BETWEEN ? AND ? AND (status='completed' OR (status='running' AND turn_id=?))
        AND NOT cancel_requested AND superseded_by_turn_id IS NULL AND marui_request_id IS NULL
        AND service_task_id IS NULL AND NOT EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=?)
        AND NOT EXISTS(SELECT 1 FROM service_batch_parts WHERE part_turn_id=?)""",
        (turn["session_id"],root,await document_context.boundary(db,src),src["ordinal"],src["turn_id"],root,root))
    ensure(row,"attachment_unavailable")
    data=json.loads(row["input"] or "null")
    files=data.get("attachments",[]) if isinstance(data,dict) else []
    matches=[(i,f) for i,f in enumerate(files) if f.get("upload_id") and
             (ref is None or ref==f"{root}/upload/{i}")]
    ensure(len(matches)==1,"attachment_reference_required" if ref is None else "attachment_unavailable")
    i,file=matches[0]
    ensure(sum(f["name"]==file["name"] for f in files)==1 and await db.one(
        "SELECT 1 FROM chat_uploads WHERE turn_id=? AND upload_id=?",(root,file["upload_id"])),
        "attachment_unavailable")
    return dict(source=root,upload_id=file["upload_id"],ref=f"{root}/upload/{i}",name=file["name"],
                protected=file.get("kind")=="document" and file.get("encrypted") is True)


async def plan(db,turn,tool,args):
    binding=tool.get("binding")
    if "binding" in args:
        ensure(args["binding"] in ("attachment","session") and binding in (None,args["binding"]),
               "invalid_secret_contract")
        binding=args["binding"]
    if not binding and "attachment_ref" in args:
        binding="attachment"
    if not binding:
        return None
    ensure(not turn.get("secure_resume"),"secure_input_unavailable")
    ensure(tool_schema.matches(args["target"],tool["target_schema"]),"invalid_tool_arguments")
    _,fields=partition(tool["fields"],binding,tool["file_input"])
    if binding=="attachment":
        target=await upload(db,turn,args.get("attachment_ref"))
    else:
        ensure("attachment_ref" not in args,"invalid_tool_arguments")
        src=await document_context.origin(db,turn)
        ensure(src,"secure_input_unavailable")
        target=dict(source=src["turn_id"],upload_id=None,ref=None,name=None)
    return dict(**target,binding=binding,shape=shape(fields),revision=uid("temp"))


async def create(db,cid,plan):
    await db.run("""INSERT INTO temporary_secrets(card_id,binding,source,upload_id,ref,name,shape,revision)
        VALUES(?,?,?,?,?,?,?,?)""",(cid,plan["binding"],plan["source"],plan["upload_id"],plan["ref"],
                                  plan["name"],plan["shape"],plan["revision"]))


async def metadata(db,cid):
    return await db.one("""SELECT card_id,binding,source,upload_id,ref,name,shape,revision,
        cipher IS NOT NULL AS ready FROM temporary_secrets WHERE card_id=?""",(cid,))


def public(meta):
    return {k:meta[k] for k in ("binding","name","ref") if meta.get(k)}


def identity(card,meta):
    return tool_history.fingerprint(["temporary-v1",card["sid"],card["tool_id"],card["target"],
        card["id"],meta["binding"],meta["source"],meta["upload_id"],meta["shape"]])


async def source(db,card,meta):
    from .secure_actions import source_step
    row=await source_step(db,dict(card,turn_id=meta["source"]))
    ensure(row and row["root_id"]==meta["source"])
    if meta["upload_id"]:
        files=json.loads(row["root_input"])["attachments"]
        ensure(any(f.get("upload_id")==meta["upload_id"] and f["name"]==meta["name"] for f in files))
    return dict(input=row["root_input"],turn_id=row["root_id"])


async def store(db,card,tool,meta,body):
    from . import vault
    ensure(set(body)=={"action","tool_id","version","target","nonce","revision","confirm","values"}
           and body["action"]=="temporary" and all(body[k]==card[k] for k in ("tool_id","version","target")),
           "invalid_secure_input")
    _,fields=partition(tool["fields"],meta["binding"],tool["file_input"])
    ensure(meta["shape"]==shape(fields) and not meta["ready"])
    await source(db,card,meta)
    values=vault.checked_values(fields,body["values"])
    ensure(values,"invalid_secure_input")
    blob=vault.seal(db,card["owner_id"],identity(card,meta),meta["revision"],values)
    # Keep old receipts for history, never the replaced value. An older open card cannot overwrite a newer one.
    prior=await db.all("""SELECT x.card_id,c.rowid > (SELECT rowid FROM vault_cards WHERE id=?) newer
        FROM temporary_secrets x JOIN vault_cards c ON c.id=x.card_id
        WHERE c.owner_id=? AND c.sid=? AND c.tool_id=? AND c.target=? AND x.binding=?
        AND (x.upload_id IS NULL OR (x.source=? AND x.upload_id=?)) AND x.cipher IS NOT NULL""",
        (card["id"],card["owner_id"],card["sid"],card["tool_id"],card["target"],meta["binding"],
         meta["source"],meta["upload_id"]))
    for old in prior:
        ensure(not old["newer"])
        await db.run("UPDATE temporary_secrets SET cipher=NULL WHERE card_id=?",(old["card_id"],))
    await db.run("UPDATE temporary_secrets SET cipher=? WHERE card_id=?",(blob,card["id"]))


async def select(db,turn,tools,file,*,tool_id=None,target=None):
    """Only return an available current version. Selection carries no execution consent."""
    rows=await db.all("""SELECT c.*,x.shape FROM temporary_secrets x
        JOIN vault_cards c ON c.id=x.card_id
        WHERE x.source=? AND x.upload_id=? AND x.cipher IS NOT NULL AND c.used=1 AND c.sid=? AND c.owner_id=?""",
        (file["source"],file["upload_id"],turn["session_id"],turn["owner_id"]))
    if tool_id is not None:
        rows=[r for r in rows if r["tool_id"]==tool_id and r["target"]==target]
        ensure(rows,REQUIRED)
    if not rows:
        return None
    ensure(len(rows)==1,"attachment_ambiguous")
    card=rows[0]
    tool=next((t for t in tools if t["id"]==card["tool_id"]),None)
    ensure(tool and tool["file_input"],"tool_not_allowed")
    _,fields=partition(tool["fields"],"attachment",True)
    ensure(shape(fields)==card["shape"] and tool_schema.matches(card["target"],tool["target_schema"]),REQUIRED)
    selected=dict(**file,card_id=card["id"],tool_id=tool["id"],version=tool["version"])
    ensure(turn.setdefault("selected_attachment",selected)==selected,"attachment_already_selected")
    return dict(status="selected",binding="attachment",name=file["name"],tool_id=tool["id"],
                target=card["target"],version=tool["version"],approval_required=True)


async def for_turn(db,turn,script,target):
    selected=turn.get("selected_attachment") or {}
    if selected.get("card_id"):
        ensure(selected["tool_id"]==script.tool_id and selected["version"]==script.version,"tool_version_changed")
        return selected["card_id"]
    if turn.get("secure_resume"):
        row=await db.one("""SELECT x.card_id FROM temporary_secrets x JOIN vault_cards c ON c.id=x.card_id
            JOIN vault_resumes r ON r.card_id=c.id WHERE r.turn_id=? AND c.id=? AND c.sid=?""",
            (turn["turn_id"],turn["secure_resume"],turn["session_id"]))
        if row:
            return row["card_id"]
    if secret_contract.binding(script.entry)=="session":
        row=await db.one("""SELECT x.card_id FROM temporary_secrets x JOIN vault_cards c ON c.id=x.card_id
            WHERE c.sid=? AND c.owner_id=? AND c.tool_id=? AND c.target=? AND c.used=1
            AND x.binding='session' AND x.cipher IS NOT NULL""",
            (turn["session_id"],turn["owner_id"],script.tool_id,target))
        return row and row["card_id"]


async def resolve(db,owner,script,args,channel,session,turn_id,cid):
    from . import vault
    ensure(channel in ("general","instant") and session and turn_id,"temporary_secret_unavailable")
    card=await db.one("""SELECT c.* FROM vault_cards c JOIN sessions s ON c.sid=s.session_id
        JOIN turns t ON t.session_id=s.session_id JOIN turns original ON original.turn_id=c.turn_id
        WHERE c.id=? AND c.owner_id=? AND c.tool_id=? AND c.target=? AND c.used=1 AND s.session_id=?
        AND s.owner_id=c.owner_id AND s.instant=? AND s.status IN ('active','idle') AND NOT s.ephemeral
        AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL
        AND t.turn_id=? AND t.status='running' AND t.ordinal>original.ordinal AND NOT t.cancel_requested
        AND t.superseded_by_turn_id IS NULL AND t.marui_request_id IS NULL AND t.service_task_id IS NULL
        AND NOT EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=t.turn_id)""",
        (cid,owner,script.tool_id,vault.device(script,args),session,int(channel=="instant"),turn_id))
    meta=await metadata(db,cid)
    ensure(card and meta and meta["ready"])
    await source(db,card,meta)
    # A historical version may still be available to a queued job. Temporary credentials
    # require the currently active version, even if an earlier job had been approved.
    from . import skill_files, tool_policy
    from .tool_runtime import temporary_target
    cfg=await tool_policy.settings(db,owner)
    ensure(tool_policy.mode(cfg,"gateway.tool_secure_input",channel)!="disabled"
           and tool_policy.mode(cfg,script.tool_id,channel)!="disabled","tool_not_allowed")
    current=tool_history.target(owner,await skill_files.load(db,owner),script.tool_id)
    if current:
        ensure(channel in tool_policy.rule(cfg,script.tool_id)["links"],"tool_not_linked")
    else:
        current=await temporary_target(db,owner,session,script.tool_id,script.version)
    ensure(current and current.version==script.version,"tool_version_changed")
    permanent,fields=partition(vault.fields(script),meta["binding"],"gateway.file.input" in script.entry["operations"])
    ensure(shape(fields)==meta["shape"],REQUIRED)
    auth=await vault.permanent_auth(db,owner,script,args,channel) if permanent else None
    proof=tool_history.fingerprint([identity(card,meta),meta["revision"],owner,turn_id,channel,
                                   await vault.stamp(db,owner,script),args,auth and auth["proof"]])
    return dict(target=card["target"],alias=auth and auth["alias"],ask=True,proof=proof,
                temporary=cid,binding=meta["binding"],file=public(meta),permanent=auth)


async def supply(db,owner,auth):
    from . import vault
    cid=auth["temporary"]
    card=await db.one("SELECT * FROM vault_cards WHERE id=? AND owner_id=?",(cid,owner))
    meta=await metadata(db,cid)
    row=await db.one("SELECT cipher FROM temporary_secrets WHERE card_id=?",(cid,))
    return vault.open_values(db,dict(owner_id=owner,id=identity(card,meta),revision=meta["revision"],cipher=row["cipher"]))
