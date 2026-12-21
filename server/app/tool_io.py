"""Key-scoped file actions and declarative card publication."""
import base64
import json
import re
from . import interactive_view,tool_files,skill_files,tool_history,tool_policy
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

OPS={"gateway.file."+op for op in ("list","read","write","copy","move","delete","info","attach","input")}
CARD="gateway.card"
# 256 KiB after Base64, at most 54 requests for a 10 MiB workbook.
INPUT_CHUNK = 192 * 1024


def require(value):
    if not value:
        raise SheetsMcpError("invalid_skill_arguments")


def context(j,callback):
    turn=getattr(callback,"turn",None)
    if not turn or turn.get("session_id")!=j["session_id"] or turn.get("owner_id")!=j["owner_id"]:
        raise SheetsMcpError("operation_interrupted")
    return turn


async def publish(runtime,j,callback,args):
    require(isinstance(args,dict))
    body=dict(args)
    name=body.pop("name",None)
    require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,60}",name))
    try:
        view=interactive_view.View.model_validate(body)
    except ValueError:
        raise SheetsMcpError("invalid_card") from None
    db=runtime.db
    async with db.lock:
        from .tool_runtime import temporary_target
        catalog=await skill_files.load(db,j["owner_id"])
        config=await tool_policy.settings(db,j["owner_id"])
        for a in [*view.actions,view.stream]:
            if not getattr(a,"tool_id",None):
                continue
            if a.tool_id==j.get("tool_id") and a.version==j.get("version"):
                # Only this already-admitted invocation can pin its own older source.
                await runtime.check(j)
                continue
            target=tool_history.target(j["owner_id"],catalog,a.tool_id)
            if target and j["channel"] not in tool_policy.rule(config,a.tool_id)["links"]:
                raise SheetsMcpError("tool_binding_changed")
            if not target:
                target=await temporary_target(db,j["owner_id"],j["session_id"],a.tool_id,a.version)
            if (not target or target.version!=a.version or
                 tool_policy.mode(config,a.tool_id,j["channel"])=="disabled"):
                raise SheetsMcpError("tool_binding_changed")
    turn=context(j,callback)
    output=turn.get("artifact_output")
    file=name+".marui.json"
    if not output or not output.add(file,encoded(body),"text"):
        raise SheetsMcpError("card_already_created_or_limit")
    output.display[file]="medium"
    return {"file":file,"attached":True}


def unique_attachment(source, name):
    data = json.loads(source) if source else None
    files = [f for f in data.get("attachments", []) if f["name"] == name] if isinstance(data, dict) else []
    require(len(files) == 1)
    return files[0]


async def attachment_input(db, job, turn, name, offset, retry):
    """Resolve a card from the admitted job. Never search history by filename."""
    from . import secure_actions

    if offset is None and not (retry or turn.get("secure_resume")):
        return unique_attachment(turn.get("input"), name)
    require(job.get("turn_id") and job["turn_id"] == turn.get("turn_id")
            and not turn.get("automation_kind") and not job.get("cancel"))
    async with db.lock:
        if retry or turn.get("secure_resume"):
            require(not retry or retry["name"] == name)
            resume_id = retry["resume_id"] if retry else turn["turn_id"]
            card,_,src = await secure_actions.checked_source(db,turn,resume_id)
            require(card["tool_id"] == job.get("tool_id") and card["version"] == job.get("version"))
        else:
            from . import document_context
            src = await document_context.origin(db, turn)
            require(src and src["session_id"] == job["session_id"]
                    and src["ordinal"] >= await document_context.boundary(db, src))
        item = unique_attachment(src["input"], name)
        if retry:
            require(item.get("encrypted") and item.get("upload_id") == retry["upload_id"])
        if offset is None:
            return item
        return await encrypted_input(db,job,src,item,offset)


async def encrypted_input(db, job, src, item, offset):
    """Only an explicit byte read by a tool on the originating chat request."""
    from . import chat_uploads

    require(type(offset) is int and 0 <= offset < chat_uploads.FILE_LIMIT)
    require(item.get("encrypted") is True and item.get("upload_id")
            and chat_uploads.extension(item["name"]) in ("xls", "xlsx"))
    row = await db.one("""
        SELECT length(u.data) AS size, substr(u.data, ?, ?) AS part
        FROM chat_uploads u JOIN turns t USING(turn_id)
        JOIN sessions s USING(session_id) JOIN clients c USING(owner_id)
        WHERE u.turn_id=? AND u.upload_id=? AND u.kind='document'
          AND s.session_id=? AND s.owner_id=? AND c.enabled=1
          AND t.status IN ('running','completed') AND t.cancel_requested=0
          AND t.superseded_by_turn_id IS NULL
    """, (offset + 1, INPUT_CHUNK, src["turn_id"], item["upload_id"],
          job["session_id"], job["owner_id"]))
    require(row and offset < row["size"] <= chat_uploads.FILE_LIMIT)
    stop = offset + len(row["part"])
    return {"content": base64.b64encode(row["part"]).decode("ascii"), "encoding": "base64",
            "offset": offset, "bytes": row["size"], "next_offset": stop if stop < row["size"] else None}


async def operate(runtime,j,callback,op,args):
    require(op in OPS and isinstance(args,dict))
    db,owner,ch=runtime.db,j["owner_id"],j["channel"]
    if ch not in {"general","instant"}:
        raise SheetsMcpError("skill_operation_denied")
    action=op.rsplit(".",1)[1]
    if action=="input":
        require(set(args) in ({"name"}, {"name","offset"}) and isinstance(args["name"],str))
        turn=context(j,callback)
        require("offset" not in args or type(args["offset"]) is int)
        cid=getattr(callback,"temporary_card",None)
        if cid:
            from . import temporary_secrets as temporary
            async with db.lock:
                require(j.get("turn_id")==turn["turn_id"] and not j.get("cancel"))
                card=await db.one("""SELECT c.* FROM temporary_secret_jobs g JOIN vault_cards c ON c.id=g.card_id
                    WHERE g.job_id=? AND c.id=? AND c.tool_id=? AND c.sid=? AND c.owner_id=?""",
                    (j["job_id"],cid,j["tool_id"],j["session_id"],j["owner_id"]))
                meta=await temporary.metadata(db,cid)
                require(card and meta and meta["ready"] and meta["binding"]=="attachment"
                        and meta["name"]==args["name"])
                src=await temporary.source(db,card,meta)
                item=unique_attachment(src["input"],args["name"])
                require(item["upload_id"]==meta["upload_id"])
                if "offset" not in args:
                    return item
                return await encrypted_input(db,j,src,item,args["offset"])
        return await attachment_input(db,j,turn,args["name"],args.get("offset"),
                                      getattr(callback,"approved_attachment",None))
    path=args.get("path","")
    require(isinstance(path,str) and len(path)<=1200 and (not path or path.isprintable()))
    if action=="list":
        offset=args.get("offset",0)
        require(set(args)<={"path","offset"} and type(offset)==int and 0<=offset<=20000)
        result=await tool_files.browse(db,owner,ch,path,"","name",offset)
        return {"files":[{k:f.get(k) for k in ("path","token","directory","size")} for f in result["files"][:25]],
                "count":result["count"]}
    require(path)
    token=args.get("token")
    allowed={"path","token"}
    if action in ("copy","move"):
        allowed.add("target")
        require(isinstance(args.get("target"),str) and args["target"].isprintable() and len(args["target"])<=1200)
    if action=="write":
        allowed.add("text")
        require(isinstance(args.get("text"),str))
    require(not set(args)-allowed)
    if token is not None or action!="write":
        require(isinstance(token,str) and re.fullmatch("[a-f0-9]{64}",token))
    item={"path":path,"token":token}
    async def perform(kind,**extra):
        return await tool_files.action(db,owner,ch,{"action":kind,"item":item,"_sdk":True,**extra})
    if action in ("move","delete"):
        summary=await perform("inspect")
        require(isinstance(summary.get("tree"),str))
        return await perform("move" if action=="move" else "trash",tree=summary["tree"],target=args.get("target"))
    if action=="info":
        return await perform("inspect")
    if action=="copy":
        return await perform("copy",target=args["target"])
    if action=="write":
        if token:
            return await perform("edit",content=args["text"])
        return await tool_files.action(db,owner,ch,{"action":"upload","target":path,"_sdk":True,
            "content":base64.b64encode(args["text"].encode()).decode()})
    data=(await perform("read"))["content"]
    if action=="attach":
        out=context(j,callback).get("artifact_output")
        name=path.rsplit("/",1)[-1]
        if not out or name.endswith(".marui.json") or not out.add(name,data,"base64"):
            raise SheetsMcpError("invalid_output_files")
        return {"file":name,"attached":True}
    return {"content":data,"encoding":"base64"}

