"""Host-only credential enrollment. A conversation cannot overwrite vault entries."""
import time
from .service_tools import tool_spec
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded, uid

NAME="tool_secure_input"
SPEC=tool_spec(NAME,"""For a linked or temporary chat tool with declared credential fields, open a native credential card in general or Instant.
Use tool_id, version and stable target only. Omit arguments to discover compatible tools.
The user selects an account or registers it permanently. Never ask for values in chat, HTML or code.
Existing values can only be edited/deleted by the user in Settings. Registration never tests authentication.
A pending card is not a completed connection. Stop until the user confirms.""",
    {"type":"object","properties":{k:{"type":"string","maxLength":128}
     for k in ("tool_id","version","target")},"additionalProperties":False})


async def available(db,owner,sid):
    from . import tool_policy, vault
    row=await db.one("""SELECT instant FROM sessions WHERE owner_id=? AND session_id=?
        AND NOT ephemeral AND status IN ('idle','active') AND managed_service_id IS NULL
        AND service_connection_id IS NULL""",(owner,sid))
    vault.require(row,"secure_input_unavailable")
    channel="instant" if row["instant"] else "general"
    cfg=await tool_policy.settings(db,owner)
    vault.require(tool_policy.mode(cfg,"gateway."+NAME,channel)!="disabled","tool_not_allowed")
    data=await vault.catalog(db,owner)
    data["tools"]=[t for t in data["tools"] if (channel in tool_policy.rule(cfg,t["id"])["links"] or t.get("session")==sid)
                   and tool_policy.mode(cfg,t["id"],channel)!="disabled"]
    return data


async def prepare(db,turn,args):
    from . import vault
    out=turn.get("artifact_output")
    if out is None or not isinstance(args,dict) or any(turn.get(k) for k in
            ("read_only_plan","automation_kind","ephemeral","marui_request_id")):
        return False,encoded({"error":"secure_input_unavailable"})
    owner,sid=turn["owner_id"],turn["session_id"]
    try:
        async with db.tx():
            data=await available(db,owner,sid)
            if not args:
                return True,encoded({"tools":[{k:t[k] for k in ("id","name","version","target","fields")} for t in data["tools"]]})
            vault.require(set(args)=={"tool_id","version","target"},"invalid_tool_arguments")
            tool=next((t for t in data["tools"] if t["id"]==args["tool_id"] and t["version"]==args["version"]),None)
            vault.require(tool,"tool_version_changed")
            target=vault.text(args["target"])
            vault.require(not any(l["tool_id"]==tool["id"] and l["target"]==target and l["scope"]=="chat"
                                  for l in data["links"]),"vault_settings_required")
            cid,rev=uid("card"),uid("nonce")
            file="secure-input.marui.json"
            action={"id":"register","label":"계정 연결","connection":cid,"revision":rev}
            vault.require(out.add(file,encoded({"actions":[action]}),"text"),"card_already_created_or_limit")
            await db.run("INSERT INTO vault_cards VALUES(?,?,?,?,?,?,?,?,0)",
                (cid,owner,sid,turn["turn_id"],tool["id"],tool["version"],target,rev))
            out.display[file]="medium"
        return True,encoded({"status":"awaiting_user","tool_id":tool["id"],"target":target})
    except SheetsMcpError as exc:
        return False,encoded({"error":exc.code})


async def active(db,owner,sid,turn,action):
    from . import vault
    card=await db.one("""SELECT * FROM vault_cards WHERE id=? AND owner_id=? AND sid=?
        AND turn_id=? AND revision=?""",(action.connection,owner,sid,turn,action.revision))
    vault.require(card,"secure_target_unavailable")
    data=await available(db,owner,sid)
    tool=next((t for t in data["tools"] if t["id"]==card["tool_id"] and t["version"]==card["version"]),None)
    vault.require(tool,"tool_version_changed")
    return card,data,tool


async def challenge(db,owner,sid,turn,pos,action):
    from . import vault
    async with db.tx():
        card,data,tool=await active(db,owner,sid,turn,action)
        vault.require(not card["used"],"secure_input_expired")
        nonce=uid("once")
        now=time.time()
        await db.run("DELETE FROM secure_challenges WHERE expires<=?",(now,))
        await db.run("INSERT OR REPLACE INTO secure_challenges VALUES(?,?,?,?,?,?,?)",
            (owner,turn,pos,card["revision"],digest(nonce+data["revision"]),now+120,now))
        return {"nonce":nonce,"revision":data["revision"],"tool":tool,"target":card["target"],
                "items":[{"id":i["id"],"label":i["label"]} for i in data["items"]
                         if all(any(f["id"]==k["id"] and f["kind"]==k["kind"] for k in i["fields"]) for f in tool["fields"])]}


async def deliver(db,owner,sid,turn,pos,action,body):
    from . import vault
    async with db.tx():
        card,data,tool=await active(db,owner,sid,turn,action)
        vault.require(body.get("confirm") is True and not card["used"] and isinstance(body.get("nonce"),str)
            and await db.run("""DELETE FROM secure_challenges WHERE owner_id=? AND turn_id=? AND position=?
            AND revision=? AND token=? AND expires>?""",(owner,turn,pos,card["revision"],
            digest(body["nonce"]+data["revision"]),time.time())),"secure_input_expired")
        await vault.change(db,owner,body,card=card)
        await db.run("UPDATE vault_cards SET used=1 WHERE id=?",(card["id"],))
        return {"outcome":"stored"}
