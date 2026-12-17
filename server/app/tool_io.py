"""Key-scoped file actions and declarative card publication."""
import base64
import json
import re
from . import interactive_view,tool_files,skill_files,tool_history,tool_policy
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

OPS={"gateway.file."+op for op in ("list","read","write","copy","move","delete","info","attach","input")}
CARD="gateway.card"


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


async def operate(runtime,j,callback,op,args):
    require(op in OPS and isinstance(args,dict))
    db,owner,ch=runtime.db,j["owner_id"],j["channel"]
    if ch not in {"general","instant"}:
        raise SheetsMcpError("skill_operation_denied")
    action=op.rsplit(".",1)[1]
    if action=="input":
        require(set(args)=={"name"} and isinstance(args["name"],str))
        turn=context(j,callback)
        raw=json.loads(turn["input"]) if turn.get("input") else None
        files=[f for f in raw.get("attachments",[]) if f["name"]==args["name"]] if isinstance(raw,dict) else []
        require(len(files)==1)
        return files[0]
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

