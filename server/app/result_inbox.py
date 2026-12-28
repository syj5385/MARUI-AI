"""Private per-owner result storage. Hidden sessions provide existing artifact ACLs and cascade cleanup."""
import time
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .store import uid, encoded
from .artifacts import copy_artifacts


async def space(db, owner, origin=None):
    if not origin:
        found=await db.one("""SELECT session_id FROM automation_spaces JOIN sessions USING(session_id)
                              WHERE owner_id=? AND purpose='results'""",(owner,))
        if found:
            return found["session_id"]
    template=origin or await db.one("SELECT * FROM sessions WHERE owner_id=? ORDER BY created_at LIMIT 1",(owner,))
    if not template and not origin:
        # A calendar survives the deletion of its last conversation. Storage never runs a model.
        template = await db.one("""SELECT owner_id,'codex' model,'codex' backend,NULL reasoning_effort
                                   FROM clients WHERE owner_id=?""", (owner,))
    if not template or template["owner_id"]!=owner:
        raise ValueError("예약 작업의 소유자를 확인할 수 없습니다.")
    sid=uid("sess")
    now=time.time()
    await db.run("""INSERT INTO sessions(session_id,owner_id,model,backend,reasoning_effort,name,status,
                 created_at,updated_at,last_used_at,ttl_seconds) VALUES(?,?,?,?,?,?,'active',?,?,?,?)""",
                 (sid,owner,template["model"],template["backend"],template["reasoning_effort"],
                  "독립 예약" if origin else "예약 실행 내역",now,now,now,315360000))
    await db.run("INSERT INTO automation_spaces VALUES(?,?)",(sid,"execution" if origin else "results"))
    if origin:
        await db.run("INSERT INTO session_notifications SELECT ?,enabled,push FROM session_notifications WHERE session_id=?",
                     (sid,origin["session_id"]))
    return sid


async def has_pending(db,sid):
    return await db.one("""SELECT 1 FROM scheduled_tool_runs r JOIN unfinished_tool_runs u USING(id) WHERE session_id=?
        UNION ALL SELECT 1 FROM automation_messages a JOIN turns t USING(turn_id) LEFT JOIN schedule_outbox o USING(turn_id)
            WHERE t.session_id=? AND (a.ready IS NULL OR o.delivered=0)
        UNION ALL SELECT 1 FROM tool_jobs WHERE session_id=? AND finished IS NULL
        UNION ALL SELECT 1 FROM service_tasks WHERE source_session_id=? AND status IN ('queued','running')
        UNION ALL SELECT 1 FROM chat_plans p JOIN turns t USING(turn_id) WHERE t.session_id=? AND p.phase NOT IN ('done','cancelled','summary_failed')
        LIMIT 1""",(sid,)*5)


async def detach(db,session):
    """Keep independent schedules on the same backend, never inherit transcript, credentials or thread."""
    sid,owner=session["session_id"],session["owner_id"]
    if await db.one("SELECT 1 FROM automation_spaces WHERE session_id=?",(sid,)):
        raise ValueError("예약 전용 저장소입니다.")
    if not await db.one("SELECT 1 FROM schedules WHERE session_id=? AND (status IN ('active','paused') OR retry_at IS NOT NULL)",(sid,)):
        return
    target=await space(db,owner,session)
    await db.run("UPDATE schedules SET session_id=? WHERE session_id=?",(target,sid))
    await db.run("UPDATE scheduled_tool_runs SET session_id=? WHERE session_id=?",(target,sid))
    await db.run("UPDATE automation_runs SET session_id=? WHERE session_id=?",(target,sid))


async def preserve(db,source,tid):
    # Result files must survive deletion of the originating chat.
    await copy_artifacts(db,source,tid,general_plan_step=True)
    await db.run("""INSERT OR IGNORE INTO reply_images SELECT ?,position,mime,data FROM reply_images WHERE turn_id=?""",
                 (tid,source))


async def migrate(db):
    # Never move approvals or outbox sources.
    rows=await db.all("""SELECT t.turn_id,s.owner_id,r.source_turn_id FROM schedule_results r
        JOIN turns t USING(turn_id) JOIN sessions s USING(session_id) JOIN automation_messages a USING(turn_id)
        WHERE NOT EXISTS (SELECT 1 FROM automation_spaces z WHERE z.session_id=t.session_id)
        AND a.ready IS NOT NULL AND t.status NOT IN ('queued','running')
        AND NOT EXISTS(SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)""")
    for row in rows:
        tid=row["turn_id"]
        sid=await space(db,row["owner_id"])
        if row["source_turn_id"] and await db.one("""SELECT 1 FROM turns JOIN sessions USING(session_id)
                WHERE turn_id=? AND owner_id=?""",(row["source_turn_id"],row["owner_id"])):
            await preserve(db,row["source_turn_id"],tid)
        await db.run("UPDATE turns SET session_id=? WHERE turn_id=?",(sid,tid))
        await db.run("UPDATE scheduled_tool_runs SET target=? WHERE delivery_turn=?",(sid,tid))
        await db.run("UPDATE android_events SET session_id=? WHERE turn_id=? AND notice IS NOT NULL",(sid,tid))
    for s in await db.all("""SELECT DISTINCT s.* FROM sessions s JOIN schedules q USING(session_id)
        WHERE s.status IN ('closed','expired','unavailable') AND s.ephemeral=0
        AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL AND q.status IN ('active','paused')"""):
        if not await has_pending(db,s["session_id"]):
            await detach(db,s)


SOURCE="""FROM automation_spaces z JOIN sessions s USING(session_id) JOIN turns t USING(session_id)
    JOIN automation_messages a USING(turn_id) JOIN schedule_results sr USING(turn_id)
    LEFT JOIN scheduled_tool_runs r ON r.delivery_turn=t.turn_id
    LEFT JOIN automation_messages src ON src.turn_id=sr.source_turn_id
    LEFT JOIN schedules q ON q.schedule_id=COALESCE(a.schedule_id,src.schedule_id)
    WHERE z.purpose='results' AND s.owner_id=? AND a.ready IS NOT NULL"""
FAILED="(a.kind IN ('schedule_failure','tool_failure','tool_pause') OR t.status IN ('failed','cancelled','timed_out','unknown'))"


async def unread(db,owner):
    return (await db.one("SELECT count(*) n "+SOURCE+" AND a.seen=0",(owner,)))["n"]


class Selection(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    ids: list[str]=Field(default_factory=list,max_length=100)
    through: int=Field(default=0,ge=0,lt=2**63)
    action: Literal["read","delete"]
    confirm: bool=False


def routes(app,service,dependency,current_turn,error,base):
    db=service.db

    @app.get(base)
    async def inbox(category:Literal["all","unread","failed"]="all",before:int=9223372036854775807,who=dependency):
        owner=who["owner_id"]
        async with db.lock:
            where={"unread":" AND a.seen=0","failed":" AND "+FAILED,"all":""}[category]
            rows=await db.all("""SELECT t.turn_id,t.ordinal,a.ready,a.seen,
                COALESCE(r.title,json_extract(q.spec,'$.title'),CASE
                    WHEN a.kind='tool_maintenance' THEN '도구 관리'
                    WHEN a.kind='schedule_result' AND sr.source_turn_id IS NULL THEN '일정 알림'
                    WHEN a.kind='message' THEN '예약 알림' ELSE '예약 실행' END) AS title,
                substr(t.output,1,140) summary, EXISTS(SELECT 1 FROM reply_artifacts x WHERE x.turn_id=t.turn_id) files,
                """+FAILED+" AS failed "+SOURCE+where+" AND t.ordinal<? ORDER BY t.ordinal DESC LIMIT 101",
                (owner,min(max(before,0),9223372036854775807)))
            latest=await db.one("SELECT max(t.ordinal) n "+SOURCE,(owner,))
            return {"data":rows[:100],"before":rows[99]["ordinal"] if len(rows)>100 else None,
                    "through":latest["n"] or 0,"unread":await unread(db,owner)}

    @app.get(base+"/{tid}")
    async def detail(tid:str,who=dependency):
        async with db.lock:
            row=await db.one("SELECT t.*,a.ready,"+FAILED+" AS failed "+SOURCE+" AND t.turn_id=?",(who["owner_id"],tid))
            if not row:
                raise error("turn_not_found",404)
            return {**await current_turn(row),"failed":row["failed"],"ready":row["ready"]}

    @app.post(base)
    async def update(body:Selection,who=dependency):
        if bool(body.ids)==bool(body.through) or (body.action=="delete" and not body.confirm):
            raise error("invalid_selection",422)
        owner=who["owner_id"]
        async with db.tx():
            filter_sql=" AND t.ordinal<=?" if body.through else " AND t.turn_id IN (SELECT value FROM json_each(?))"
            rows=await db.all("SELECT t.turn_id "+SOURCE+filter_sql,(owner,body.through or encoded(body.ids)))
            ids=encoded([r["turn_id"] for r in rows])
            if body.ids and len(rows)!=len(set(body.ids)):
                raise error("turn_not_found",404)
            if body.action=="read":
                await db.run("UPDATE automation_messages SET seen=1 WHERE turn_id IN (SELECT value FROM json_each(?))",(ids,))
            else:
                if await db.one("""SELECT 1 FROM tool_jobs WHERE finished IS NULL
                    AND turn_id IN (SELECT value FROM json_each(?))""",(ids,)):
                    raise error("session_busy",409)
                await db.run("DELETE FROM turns WHERE turn_id IN (SELECT value FROM json_each(?))",(ids,))
            return {"changed":len(rows),"unread":await unread(db,owner)}
