"""Tool-owned JSON records. Caller authorizes a job before passing its immutable identity."""
import json
import time
from cryptography.fernet import InvalidToken
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

OPS={"gateway.state."+key for key in ("get","put","delete","list","search","history")}
MAX_BYTES=2*1024*1024


def decode(db,row):
    if not row["body"]:
        return None
    try:
        return json.loads(db.key_cipher.decrypt(row["body"]))
    except (InvalidToken,ValueError):
        raise SheetsMcpError("state_unavailable") from None


async def apply(db,j,op,args):
    if op not in OPS or not isinstance(args,dict):
        raise SheetsMcpError("invalid_skill_arguments")
    mode=args.get("scope","session")
    chat=j.get("channel") in ("general","instant")
    if mode not in ("session","tool") and not (chat and mode=="key"):
        raise SheetsMcpError("invalid_skill_arguments")
    owner,tid=j["owner_id"],j["tool_id"]
    if mode=="key":
        tid="skill.shared-key"
    if not tid.startswith("skill."):
        raise SheetsMcpError("tool_not_allowed")
    async with db.tx():
        session=await db.one("SELECT context_start FROM sessions WHERE owner_id=? AND session_id=? AND status IN ('active','idle')",
                             (owner,j["session_id"]))
        if not session:
            raise SheetsMcpError("tool_not_allowed")
        group=j["session_id"]+"."+str(session["context_start"]) if mode=="session" else "tool"
        where="owner_id=? AND tool_id=? AND scope=?"
        values=(owner,tid,group)
        if op in {"gateway.state.list","gateway.state.search"}:
            q=args.get("query","")
            if set(args)-{"scope","query","offset"} or not isinstance(q,str) or len(q)>120:
                raise SheetsMcpError("invalid_skill_arguments")
            offset=args.get("offset",0)
            if type(offset)!=int or not 0<=offset<=1000:
                raise SheetsMcpError("invalid_skill_arguments")
            rows=await db.all("SELECT item,revision,updated FROM tool_records WHERE "+where+
                " AND current=1 AND body IS NOT NULL AND instr(lower(item),lower(?))>0 ORDER BY item LIMIT 50 OFFSET ?",
                (*values,q,offset))
            return {"items":rows}
        key=args.get("key")
        if not isinstance(key,str) or not key.isprintable() or not 1<=len(key)<=100:
            raise SheetsMcpError("invalid_skill_arguments")
        where+=" AND item=?"
        values+= (key,)
        if op=="gateway.state.history":
            return {"versions":await db.all("SELECT revision,updated,body IS NULL AS deleted FROM tool_records WHERE "+
                where+" ORDER BY revision DESC LIMIT 6",values)}
        if op=="gateway.state.get" and "revision" in args:
            if type(args["revision"])!=int:
                raise SheetsMcpError("invalid_skill_arguments")
            row=await db.one("SELECT * FROM tool_records WHERE "+where+" AND revision=?",(*values,args["revision"]))
        else:
            row=await db.one("SELECT * FROM tool_records WHERE "+where+" AND current=1",values)
        rev=row["revision"] if row else 0
        if op=="gateway.state.get":
            return {"revision":rev,"value":decode(db,row) if row else None}
        if type(args.get("revision"))!=int or args["revision"]!=rev:
            raise SheetsMcpError("tool_state_conflict")
        body=None
        if op=="gateway.state.put":
            if not isinstance(args.get("value"),dict):
                raise SheetsMcpError("invalid_skill_arguments")
            try:
                raw=json.dumps(args["value"],ensure_ascii=False,allow_nan=False).encode()
            except (ValueError,TypeError,RecursionError) as exc:
                raise SheetsMcpError("invalid_skill_arguments") from exc
            if not chat and len(raw)>32768:
                raise SheetsMcpError("tool_state_limit")
            body=db.key_cipher.encrypt(raw)
        elif not row or not row["body"]:
            raise SheetsMcpError("state_not_found")
        await db.run("UPDATE tool_records SET current=0 WHERE "+where+" AND current=1",values)
        await db.run("DELETE FROM tool_records WHERE "+where+" AND revision<=?",(*values,rev-5))
        await db.run("INSERT INTO tool_records VALUES(?,?,?,?,?,?,?,?,?)",
                     (*values,rev+1,1,body,time.time(),j["session_id"] if mode=="session" else None))
        if chat:
            return {"revision":rev+1,"deleted":body is None}
        budget=await db.one("""SELECT COALESCE(SUM(length(body)),0) total,COUNT(*) n FROM tool_records
            WHERE owner_id=? AND tool_id=?""",(owner,tid))
        if budget["total"]>MAX_BYTES or budget["n"]>6000:
            raise SheetsMcpError("tool_state_limit")
        return {"revision":rev+1,"deleted":body is None}

