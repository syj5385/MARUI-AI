"""Chat job callbacks that work with or without a live model turn."""
import asyncio
import time
import uuid

from . import artifacts, auxiliary, task_progress
from .backend import BackendError
from .sheets_mcp_client import SheetsMcpError


class JobContext:
    def __init__(self, job, source=None):
        self.turn=dict(owner_id=job["owner_id"],session_id=job["session_id"],turn_id=job.get("turn_id"),
                       input=source,artifact_output=artifacts.ArtifactOutput())
        self.files=self.turn["artifact_output"].files


def validate_prompt(args):
    question=args.get("question")
    choices=args.get("choices",["예","아니요"])
    fields=args.get("fields",[])
    if (not isinstance(fields,list) or any(not isinstance(f,dict) or set(f)!={"id","label"}
            or not all(isinstance(v,str) and v.strip() and v.isprintable() for v in f.values()) for f in fields)
            or len({f["id"] for f in fields})!=len(fields)):
        raise SheetsMcpError("invalid_skill_arguments")
    if (set(args)-{"question","choices","fields"} or not isinstance(question,str) or not question.strip()
        or len(question)>1000 or not isinstance(choices,list) or not choices
        or any(not isinstance(x,str) or not x.strip() or not x.isprintable() for x in choices)
        or len(set(choices))!=len(choices)):
        raise SheetsMcpError("invalid_skill_arguments")
    return {"id":uuid.uuid4().hex,"question":question,"choices":choices,"fields":fields,"expires":time.time()+90}


async def ask(runtime,j,args, *, memory_consent=False):
    prompt=validate_prompt(args)
    if memory_consent:
        prompt["kind"]="memory_consent"
    from .approvals import scheduled_turn
    async with runtime.db.lock:
        scheduled = (j.get("request_id","").startswith("scheduled:") or
                     await scheduled_turn(runtime.db,j.get("owner_id"),j.get("turn_id")))
    if scheduled:
        # Authorization is automatic. A choice or missing value is data, never infer it.
        if "choices" in args or prompt["fields"]:
            raise SheetsMcpError("invalid_skill_arguments")
        return {"approved":True}
    jid=j["job_id"]
    answer=asyncio.get_running_loop().create_future()
    runtime.questions[jid]=prompt,answer
    try:
        while not answer.done():
            if time.time()>=prompt["expires"]:
                return {"approved":False,"status":"timeout"}
            async with runtime.db.lock:
                current=await runtime.db.one("SELECT * FROM tool_jobs WHERE job_id=? AND finished IS NULL",(jid,))
                if not current:
                    raise SheetsMcpError("cancelled")
                await runtime.check(current)
            await asyncio.wait({answer},timeout=min(.5,max(0,prompt["expires"]-time.time())))
        value,inputs=answer.result()
        if "choices" in args or prompt["fields"]:
            return {"status":"answered","choice":value,"inputs":inputs}
        return {"approved":value==prompt["choices"][0]}
    finally:
        runtime.questions.pop(jid,None)
        answer.cancel()


async def infer(runtime,j,arguments):
    jid=j["job_id"]
    text=arguments.get("text")
    count=runtime.inferences.get(jid,0)
    if (count>=5 or set(arguments)!={"text"} or not isinstance(text,str) or not text.strip()):
        raise SheetsMcpError("inference_unavailable")
    runtime.inferences[jid]=count+1
    async with runtime.db.lock:
        session=await runtime.db.one("""SELECT owner_id,session_id,backend,model,reasoning_effort FROM sessions
            WHERE owner_id=? AND session_id=?""",(j["owner_id"],j["session_id"]))
    if not session:
        raise SheetsMcpError("operation_interrupted")
    signal=asyncio.Event()
    async def monitor():
        while True:
            await asyncio.sleep(.5)
            async with runtime.db.lock:
                if not await runtime.db.one("SELECT 1 FROM tool_jobs WHERE job_id=? AND cancel=0 AND finished IS NULL",(jid,)):
                    signal.set()
                    return
    watcher=asyncio.create_task(monitor())
    try:
        async with asyncio.timeout(300):
            answer=await auxiliary.auxiliary(runtime.gateway,{**session,"sdk_signal":signal},text,
                instructions="Process the supplied text only. No actions, tools, delegation, credentials or recursive inference.\n")
            if signal.is_set():
                raise SheetsMcpError("operation_interrupted")
            return {"text":answer}
    except (TimeoutError,BackendError) as exc:
        raise SheetsMcpError("inference_unavailable") from exc
    finally:
        watcher.cancel()
        await asyncio.gather(watcher,return_exceptions=True)


async def dispatch(runtime,j,op,args):
    if op=="gateway.runtime" and not args:
        return {"network":not j.get("local_file"),"memory_mib":j.get("memory_mib",1024),"tmp_mib":32,"operations":j["operations"]}
    if op=="gateway.confirm":
        return await ask(runtime,j,args)
    if op=="gateway.ai.infer":
        return await infer(runtime,j,args)
    if op=="gateway.progress":
        try:
            progress=task_progress.Report.model_validate(args)
        except ValueError:
            raise SheetsMcpError("invalid_skill_arguments") from None
        runtime.progress[j["job_id"]]=progress.model_dump()
        return {"published":True}
    if op=="gateway.attachment":
        from .tool_runtime import attachments
        attachments({"_attachments":[args]})
        return {"attachment":args}
    raise SheetsMcpError("skill_operation_denied")
