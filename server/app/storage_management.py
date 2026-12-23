"""Chat storage estimates and separate operator-only log retention."""
import asyncio
import json
import os
import secrets
import time
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from . import result_inbox, tool_files, key_runner, service_cache
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

DAY=86400
LOGS={
    "events":("실시간 응답 조각","events","event_type='message.delta' AND turn_id IN (SELECT turn_id FROM turns WHERE status='completed' AND completed_at<? AND output IS NOT NULL)","timestamp"),
    "calls":("도구 실행 이력","tool_invocations","finished<?","finished"),
    "diagnostics":("완료된 검사 오류","tool_check_failures","created<?","created"),
    "metrics":("성능 측정 기록","metrics","turn_id IN (SELECT turn_id FROM turns WHERE completed_at<? AND status IN ('completed','cancelled','failed','timed_out'))",""),
}


def amount(expr):
    return f"coalesce(length(cast({expr} as blob)),0)"


async def overview(db,owner):
    rows=await db.all("""SELECT s.session_id,s.instant,s.name,s.last_used_at,s.managed_service_id,s.service_connection_id,
        z.purpose, count(t.turn_id) turns,
        COALESCE(SUM(COALESCE(length(cast(t.input AS blob)),0)+COALESCE(length(cast(t.output AS blob)),0)),0) text_bytes,
        COALESCE(SUM(COALESCE((SELECT sum(length(data)) FROM chat_uploads u WHERE u.turn_id=t.turn_id),0)+
        COALESCE((SELECT sum(length(data)) FROM reply_images i WHERE i.turn_id=t.turn_id),0)+
        COALESCE((SELECT sum(length(data)) FROM reply_artifacts a WHERE a.turn_id=t.turn_id),0)),0) file_bytes,
        COALESCE(MAX(t.status IN ('running','queued')),0) busy
        FROM sessions s LEFT JOIN automation_spaces z USING(session_id) LEFT JOIN turns t ON t.session_id=s.session_id
        AND NOT EXISTS (SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)
        WHERE s.owner_id=? AND NOT s.ephemeral AND COALESCE(z.purpose,'')!='execution'
        GROUP BY s.session_id ORDER BY text_bytes+file_bytes DESC""",(owner,))
    sessions=[]
    results=0
    for row in rows:
        row["bytes"]=row["text_bytes"]+row["file_bytes"]
        if row.pop("purpose")=="results":
            results+=row["bytes"]
            continue
        sid=row["session_id"]
        row["name"]="Instant" if row["instant"] else row["name"] or "제목 없는 대화"
        row["protected"]=bool(row.pop("managed_service_id") or row.get("service_connection_id"))
        row.pop("service_connection_id")
        row["busy"]=bool(row["busy"] or await result_inbox.has_pending(db,sid))
        row["reservations"]=(await db.one("SELECT count(*) n FROM schedules WHERE session_id=? AND status IN ('active','paused')",(sid,)))["n"]
        sessions.append(row)
    cache=await db.one("""SELECT COALESCE(sum(length(cast(query AS blob))+length(cast(reply AS blob))),0) bytes
        FROM service_response_cache WHERE owner_id=?""",(owner,))
    index=await db.one("SELECT length(cast(report AS blob)) bytes FROM tool_library_index WHERE owner_id=?",(owner,))
    return dict(sessions=sessions,chat=sum(s["bytes"] for s in sessions),results=results,
                cache=cache["bytes"]+(index["bytes"] if index else 0))


class Clean(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    action: Literal["cache","attachments"]
    session_id: str=""
    confirm: bool=False


class Policy(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action: Literal["clean","policy"]
    categories: list[Literal["events","calls","metrics","diagnostics","codex"]]=Field(max_length=5)
    days: Literal[1,7,30,90]
    ticket: str=""
    confirm: bool=False


async def codex_logs(days,clean=False):
    sock=os.getenv("CODEX_SOCKET")
    if not sock:
        return None
    try:
        async with asyncio.timeout(10):
            reader,writer=await asyncio.open_unix_connection(sock+".log-size")
            try:
                writer.write(encoded({"days":days,"clean":clean}).encode()+b"\n")
                await writer.drain()
                return json.loads(await reader.readline())
            finally:
                writer.close()
    except (TimeoutError,OSError,ValueError):
        return None


async def measure(db,days):
    cutoff=time.time()-DAY*days
    rows=[]
    for key,(title,table,where,_) in LOGS.items():
        cols=await db.all(f"pragma table_info({table})")
        expr="+".join(amount(c["name"]) for c in cols)
        result=await db.one(f"""SELECT COALESCE(sum({expr}),0) bytes,
            COALESCE(sum(CASE WHEN {where} THEN {expr} ELSE 0 END),0) eligible FROM {table}""",(cutoff,))
        rows.append(dict(key=key,name=title,**result))
    return rows


async def cleanup(db,days,keys,automatic=False):
    now=time.time()
    cutoff=now-DAY*days
    removed={}
    if "codex" in keys:
        data=await codex_logs(days,True)
        removed["codex"]=data.get("removed") if data else None
    async with db.tx():
        for k in set(keys)-{"codex"}:
            _,table,where,_=LOGS[k]
            removed[k]=await db.run(f"DELETE FROM {table} WHERE "+where,(cutoff,))
        await db.run("INSERT INTO cleanup_history VALUES(?,?,?,?)",(now,days,int(automatic),encoded(removed)))
        await db.run("DELETE FROM cleanup_history WHERE created<?",(now-365*DAY,))
    return removed


async def automatic(db):
    while True:
        await asyncio.sleep(60)
        try:
            async with db.tx():
                row=await db.one("SELECT * FROM cleanup_policy WHERE id=1 AND last_run<?",(time.time()-DAY,))
                if row and json.loads(row["categories"]):
                    await db.run("UPDATE cleanup_policy SET last_run=? WHERE id=1",(time.time(),))
                else:
                    continue
            await cleanup(db,row["days"],json.loads(row["categories"]),True)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Log maintenance failed")


def routes(app,service,owner_dep,admin_dep,error):
    db=service.db
    tickets={}

    @app.get("/v1/settings/general/storage")
    async def storage(who=owner_dep):
        owner=who["owner_id"]
        async with db.lock:
            result=await overview(db,owner)
        result.update(trash=None,workspace=None)
        if await tool_files.permission(db,owner):
            for channel in ("general","instant"):
                if not await key_runner.channel_enabled(db,owner,channel):
                    continue
                try:
                    usage=await tool_files.exchange(db,owner,channel,{"action":"usage"})
                    trash=usage["groups"].pop(".marui-trash",0)
                    result.update(trash=trash,workspace=usage["other"]+sum(usage["groups"].values()),
                                  channel=channel,skipped=usage["skipped"])
                except (SheetsMcpError,TimeoutError,OSError):
                    pass
                break
        return result

    @app.post("/v1/settings/general/storage")
    async def clear_storage(body:Clean,who=owner_dep):
        owner=who["owner_id"]
        if not body.confirm:
            raise error("confirmation_required",422)
        async with db.tx():
            if body.action=="cache":
                count=await service_cache.invalidate_service_cache(db,owner)
                count+=await db.run("DELETE FROM tool_library_index WHERE owner_id=?",(owner,))
                return {"removed":count}
            sid=body.session_id
            if not await db.one("""SELECT 1 FROM sessions WHERE session_id=? AND owner_id=? AND NOT ephemeral
                    AND managed_service_id IS NULL AND service_connection_id IS NULL
                    AND session_id NOT IN (SELECT session_id FROM automation_spaces)""",(sid,owner)):
                raise error("session_not_found",404)
            if await result_inbox.has_pending(db,sid) or await db.one("""SELECT 1 FROM turns
                    WHERE session_id=? AND status IN ('queued','running')""",(sid,)):
                raise error("session_busy",409)
            # Do not break interactive cards, approval continuations or their input files.
            tids="""SELECT t.turn_id FROM turns t WHERE t.session_id=?
                AND NOT EXISTS(SELECT 1 FROM temporary_secrets x WHERE x.source=t.turn_id)
                AND NOT EXISTS(SELECT 1 FROM reply_views v WHERE v.turn_id=t.turn_id)
                AND NOT EXISTS(SELECT 1 FROM reply_artifacts a WHERE a.turn_id=t.turn_id AND a.name GLOB '*.marui.json')
                AND NOT EXISTS(SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)"""
            count=0
            for table in ("chat_uploads","reply_images","reply_artifacts"):
                count+=await db.run(f"DELETE FROM {table} WHERE turn_id IN ({tids})",(sid,))
            await db.run(f"""UPDATE turns SET input=json_set(input,'$.attachments',json('[]'))
                WHERE turn_id IN ({tids}) AND json_type(input,'$.attachments')='array'""",(sid,))
            return {"removed":count}

    @app.get("/v1/admin/log-storage")
    async def log_overview(days:Literal["1","7","30","90"]="7",_=admin_dep):
        async with db.lock:
            rows=await measure(db,int(days))
            policy=await db.one("SELECT days,categories FROM cleanup_policy WHERE id=1")
            history=await db.all("SELECT * FROM cleanup_history ORDER BY created DESC LIMIT 10")
        data=await codex_logs(int(days))
        rows.append(dict(key="codex",name="Codex 실행 로그",bytes=data.get("bytes") if data else None,
                         eligible=data.get("eligible",0) if data else 0))
        ticket=secrets.token_hex(16)
        now=time.monotonic()
        for k in list(tickets):
            if tickets[k][1]<now:
                tickets.pop(k)
        tickets[ticket]=(int(days),now+180)
        return dict(data=rows,history=history,ticket=ticket,days=int(days),
                    policy=dict(days=policy["days"],categories=json.loads(policy["categories"])) if policy else None)

    @app.post("/v1/admin/log-storage")
    async def clean_logs(body:Policy,_=admin_dep):
        confirm=tickets.pop(body.ticket,None)
        if not body.confirm or not confirm or confirm[0]!=body.days or confirm[1]<time.monotonic():
            raise error("confirmation_required",409)
        if body.action=="policy":
            async with db.tx():
                await db.run("INSERT OR REPLACE INTO cleanup_policy VALUES(1,?,?,?)",
                             (body.days,encoded(body.categories),time.time()))
            return {"saved":True}
        return {"removed":await cleanup(db,body.days,body.categories)}
