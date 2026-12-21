"""Synthetic-only SDK probes. No session attachments, vault, real workspace or persisted SDK data."""
import asyncio
import base64
import json
from pathlib import Path
import sys
import tempfile
import threading

from . import tool_capabilities as caps, tool_sqlite, tool_testing, tool_schema
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

SUPPORTED={"gateway.runtime","gateway.network","gateway.attachment",*caps.SQLITE,*caps.STATE,
           *(n for n in caps.FILES if n.startswith("gateway.file.") and n not in ("gateway.file.input","gateway.file.attach"))}


async def file_call(root,op,args):
    from .tool_files import WORKER
    path=args.get("path","")
    item={"path":path,"token":args.get("token")}
    async def call(action,**extra):
        process=await asyncio.create_subprocess_exec(sys.executable,"-IB","-c",WORKER.replace('os.open("/workspace", DIR)','os.open(".", DIR)'),
            cwd=root,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        try:
            raw,_=await process.communicate(encoded(dict(action=action,item=item,_sdk=True,**extra)).encode())
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        result=json.loads(raw)
        if "error" in result:
            raise SheetsMcpError(result["error"])
        return result
    action=op.split(".")[-1]
    if action=="write":
        if item["token"]:
            return await call("edit",content=args["text"])
        return await call("upload",target=path,content=base64.b64encode(args["text"].encode()).decode())
    if action=="list":
        return await call("list",path=path,q="",sort="name",offset=args.get("offset",0))
    if action in ("delete","move"):
        info=await call("inspect")
        return await call("trash" if action=="delete" else "move",tree=info["tree"],target=args.get("target"))
    if action=="copy":
        return await call("copy",target=args["target"])
    return await call("inspect" if action=="info" else "read")


async def check(flow,item,permanent,index):
    from . import execution_approval, vault, tool_data
    from .tool_development import access
    from .store import Store
    entry=item.entry
    ops=entry.get("operations",[])
    tests=entry.get("tests",[])
    if (not 0<=index<len(tests) or entry.get("secret_fields") or not set(ops)<=SUPPORTED or
            flow.turn.get("managed_service_id")):
        return {"status":"partial","reason":"synthetic_only","executed":False}
    args=tests[index]["input"]
    spec=execution_approval.descriptor(item.tool_id,item.version,item.name,ops,permanent)
    req={"title":"도구 실제 환경 검증 · "+item.name,"single_use":True,
         "details":"합성 테스트 입력만 사용합니다. 외부·LAN 통신 가능. 파일과 DB는 임시 공간에 격리합니다."}
    await vault.approve(flow.gateway,flow.turn,flow.signal,req,spec,args)
    async def guard():
        async with flow.db.lock:
            cfg,channel,linked=await access(flow.db,flow.turn)
            if flow.signal.is_set() or linked is not None:
                raise SheetsMcpError("cancelled")
            if not permanent and item.tool_id in getattr(flow,"session_ids",()):
                if not await flow.session_target({"tool_id":item.tool_id,"version":item.version},cfg,channel):
                    raise SheetsMcpError("tool_binding_changed")
            if permanent:
                from . import skill_files,tool_history,tool_policy
                current=tool_history.target(flow.owner,await skill_files.load(flow.db,flow.owner),item.tool_id)
                if (not current or current.version!=item.version or channel not in tool_policy.rule(cfg,item.tool_id)["links"]
                        or tool_policy.mode(cfg,item.tool_id,channel)=="disabled"):
                    raise SheetsMcpError("tool_binding_changed")
    await guard()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        files=root/"files"
        files.mkdir()
        state=Store(root)
        import aiosqlite
        state.db=await aiosqlite.connect(":memory:")
        state.db.row_factory=aiosqlite.Row
        state.key_cipher=flow.db.key_cipher
        await state.db.executescript("""CREATE TABLE sessions(owner_id,session_id,context_start,status);
            INSERT INTO sessions VALUES('probe','probe',0,'active');
            CREATE TABLE tool_records(owner_id,tool_id,scope,item,revision,current,body,updated,session_id);""")
        job=dict(owner_id="probe",session_id="probe",channel="general",tool_id="skill.probe")
        async def dispatch(op,a):
            await guard()
            if op not in ops or not isinstance(a,dict):
                raise SheetsMcpError("skill_operation_denied")
            if op in caps.SQLITE:
                stop=threading.Event()
                try:
                    return await asyncio.to_thread(tool_sqlite.execute,root/"db",op,a,stop)
                finally:
                    stop.set()
            if op in caps.STATE:
                return await tool_data.apply(state,job,op,a)
            if op.startswith("gateway.file."):
                return await file_call(files,op,a)
            from .job_operations import dispatch as local
            return await local(flow.db.tool_runtime,dict(job,operations=ops),op,a)
        try:
            payload={"files":tool_testing.sources(item),"bridge":bool(ops),
                     "input":{"entry":item.name,"arguments":args} if ops else args}
            result=await tool_testing.isolated(flow.db.tool_runtime,flow.owner,payload,entry.get("wheels",[]),
                timeout=60,probe=dispatch,guard=guard,**tool_testing.options(item))
            if not tool_schema.matches(result,entry["output_schema"]):
                raise SheetsMcpError("invalid_skill_response")
        finally:
            await state.db.close()
    async with flow.db.tx():
        await flow.db.run("INSERT OR REPLACE INTO tool_verification VALUES(?,?,?,1,coalesce((SELECT used FROM tool_verification WHERE owner_id=? AND tool_id=? AND version=?),0))",
                          (flow.owner,item.tool_id,item.version)*2)
    return {"status":"environment_verified","executed":True,"test_index":index}
