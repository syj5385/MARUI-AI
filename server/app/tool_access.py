"""Turn-scoped direct tool frames, never persisted or returned to the model."""
import time
from .network_worker import jpeg
from .sheets_mcp_client import SheetsMcpError


def publish(runtime,job,arguments):
    if not job["turn_id"] or job["channel"] not in ("general","instant"):
        raise SheetsMcpError("skill_operation_denied")
    key=job["owner_id"],job["session_id"],job["turn_id"]
    jid=job["job_id"]
    now=time.monotonic()
    active=runtime.live_media.get(key)
    deadline=active[1] if active and active[0]==jid else now+15
    if now>=deadline or active and active[0]!=jid:
        raise SheetsMcpError("media_unavailable")
    runtime.live_media[key]=(jid,deadline,jpeg(arguments))
    return {"published":True}


async def frame(runtime,owner,sid,tid):
    key=owner,sid,tid
    current=getattr(runtime,"live_media",{}).get(key)
    if current and time.monotonic()<current[1]:
        jid,_,content=current
        async with runtime.db.lock:
            job=await runtime.db.one("""SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=?
                AND turn_id=? AND job_id=? AND finished IS NULL AND cancel=0""",(*key,jid))
            if job:
                try:
                    await runtime.check(job)
                    return {"active":True,"frame":content,"job":jid}
                except SheetsMcpError:
                    pass
    return {"active":False}
