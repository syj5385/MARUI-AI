"""Explicit, foreground-only file actions and declarative card publication."""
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


async def approve(runtime,j,callback,title,details):
    turn=getattr(callback,"turn",None)
    if not turn or j["background"] or not j["turn_id"] or turn["turn_id"]!=j["turn_id"]:
        raise SheetsMcpError("interactive_approval_required")
    signal=runtime.gateway.cancel_signals.get(j["turn_id"])
    if signal is None or signal.is_set():
        raise SheetsMcpError("operation_interrupted")
    if not await runtime.gateway.approvals.request(turn,signal,
            {"title":title+" · "+j["name"],"single_use":True,"details":encoded(details)},scope="general_other"):
        raise SheetsMcpError("tool_not_allowed")
    async with runtime.db.lock:
        fresh=await runtime.db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(j["job_id"],))
        if not fresh or signal.is_set():
            raise SheetsMcpError("operation_interrupted")
        await runtime.check(fresh)
    return turn


async def publish(runtime,j,callback,args):
    require(isinstance(args,dict) and set(args)=={"name","actions"})
    name=args["name"]
    require(isinstance(name,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,60}",name))
    try:
        view=interactive_view.View.model_validate({"actions":args["actions"]})
    except ValueError:
        raise SheetsMcpError("invalid_card") from None
    require(all(a.tool_id and not a.python and not a.connection for a in view.actions))
    db=runtime.db
    async with db.lock:
        catalog=await skill_files.load(db,j["owner_id"])
        config=await tool_policy.settings(db,j["owner_id"])
        for a in view.actions:
            target=tool_history.target(j["owner_id"],catalog,a.tool_id)
            if (not target or target.version!=a.version or target.entry.get("operations") or
                j["channel"] not in tool_policy.rule(config,a.tool_id)["links"] or
                tool_policy.mode(config,a.tool_id,j["channel"])=="disabled"):
                raise SheetsMcpError("tool_binding_changed")
    turn=await approve(runtime,j,callback,"시각화 카드 게시",args)
    output=turn.get("artifact_output")
    file=name+".marui.json"
    if not output or not output.add(file,encoded({"actions":args["actions"]}),"text"):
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
        turn=await approve(runtime,j,callback,"현재 요청 첨부파일 읽기",args)
        raw=json.loads(turn["input"]) if turn.get("input") else None
        files=[f for f in raw.get("attachments",[]) if f["name"]==args["name"]] if isinstance(raw,dict) else []
        require(len(files)==1)
        if len(encoded(files[0]).encode())>64000:
            raise SheetsMcpError("runner_size_limit")
        return files[0]
    if not await tool_files.permission(db,owner):
        raise SheetsMcpError("runner_file_access_required")
    path=args.get("path","")
    require(isinstance(path,str) and len(path)<=1200 and (not path or path.isprintable()))
    if action=="list":
        offset=args.get("offset",0)
        require(set(args)<={"path","offset"} and type(offset)==int and 0<=offset<=20000)
        await approve(runtime,j,callback,"Runner 폴더 목록 조회",{"path":path or "/workspace"})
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
        require(isinstance(args.get("text"),str) and len(args["text"].encode())<=32768)
    require(not set(args)-allowed)
    if token is not None or action!="write":
        require(isinstance(token,str) and re.fullmatch("[a-f0-9]{64}",token))
    item={"path":path,"token":token}
    async def perform(kind,**extra):
        return await tool_files.action(db,owner,ch,{"action":kind,"item":item,**extra})
    if action in ("move","delete"):
        summary=await perform("inspect")
        require(isinstance(summary.get("tree"),str))
        await approve(runtime,j,callback,"Runner 이동" if action=="move" else "Runner 휴지통으로 이동",
                      {"request":args,"summary":summary})
        return await perform("move" if action=="move" else "trash",tree=summary["tree"],target=args.get("target"))
    turn=await approve(runtime,j,callback,{"read":"파일 읽기","info":"파일 정보","attach":"파일 첨부",
        "copy":"파일 복사","write":"파일 쓰기"}[action],args)
    if action=="info":
        return await perform("inspect")
    if action=="copy":
        return await perform("copy",target=args["target"])
    if action=="write":
        if token:
            return await perform("edit",content=args["text"])
        return await tool_files.action(db,owner,ch,{"action":"upload","target":path,
            "content":base64.b64encode(args["text"].encode()).decode()})
    data=(await perform("read"))["content"]
    if action=="attach":
        out=turn.get("artifact_output")
        name=path.rsplit("/",1)[-1]
        if not out or name.endswith(".marui.json") or not out.add(name,data,"base64"):
            raise SheetsMcpError("invalid_output_files")
        return {"file":name,"attached":True}
    if len(data)>64000:
        raise SheetsMcpError("runner_size_limit")
    return {"content":data,"encoding":"base64"}

