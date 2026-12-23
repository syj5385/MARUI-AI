"""Owner-scoped, two-step maintenance. Never accept a host path, disk name or target key."""
import asyncio
import json
import secrets
import time
from typing import Literal

import aiohttp
from pydantic import BaseModel, ConfigDict

from . import key_runner, tool_files
from .sheets_mcp_client import SheetsMcpError
from .store import digest


class Maintenance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    channel: Literal["general","instant"]
    mode: Literal["empty","reset"]
    ticket: str = ""
    confirm: str = ""


async def snapshot(db, owner, body, error):
    if not await tool_files.permission(db, owner):
        raise error("runner_file_access_required",403)
    if not await key_runner.channel_enabled(db,owner,body.channel):
        raise error("runner_disconnected",409)
    async with db.lock:
        if await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
            WHERE s.owner_id=? AND t.status IN ('running','queued')
            UNION ALL SELECT 1 FROM service_tasks WHERE owner_id=? AND status IN ('running','queued')
            UNION ALL SELECT 1 FROM tool_jobs WHERE owner_id=? AND finished IS NULL
            UNION ALL SELECT 1 FROM unfinished_tool_runs u JOIN scheduled_tool_runs r USING(id) JOIN sessions s USING(session_id)
                WHERE s.owner_id=? LIMIT 1""",(owner,)*4):
            raise error("runner_file_busy",409)
        client = await db.one("SELECT runner_disk_gib,runner_restart_generation FROM clients WHERE owner_id=?",(owner,))
        schedules = await db.all("""SELECT q.schedule_id,q.spec FROM schedules q JOIN sessions s USING(session_id)
            WHERE s.owner_id=? AND q.status IN ('active','paused') ORDER BY 1""",(owner,))
    if body.mode=="reset" and not getattr(db.tool_runtime,"loop",None):
        raise error("runner_not_ready",409)
    data = await tool_files.exchange(db,owner,body.channel,{"action":"workspace"})
    linked = []
    for row in schedules:
        spec=json.loads(row["spec"])
        if (spec.get("tool") or {}).get("file"):
            linked.append(spec.get("title") or "예약")
    stamp=digest(json.dumps([owner,body.channel,body.mode,client,data,schedules],sort_keys=True))
    return stamp,client,data,linked,len(schedules)


def routes(app, service, dependency, error, base):
    db=service.db
    db.resetting=set()
    tickets={}

    @app.post(base+"/maintenance")
    async def maintenance(body: Maintenance, who=dependency):
        owner=who["owner_id"]
        lock=service.session_lock("workspace:"+owner)
        if lock.locked() or owner in db.resetting:
            raise error("runner_file_busy",409)
        try:
            async with lock:
                stamp,client,data,linked,count=await snapshot(db,owner,body,error)
                files=data["files"]
                if not body.ticket:
                    nonce=secrets.token_hex(16)
                    tickets[owner]=(nonce,stamp,time.monotonic()+180)
                    return {"ticket":nonce,"count":len(files),"bytes":sum(f["size"] for f in files),
                            "skipped":data["skipped"],"schedules":count,"linked":linked,
                            "disk_gib":client["runner_disk_gib"]}
                ticket=tickets.pop(owner,None)
                if (not ticket or ticket[:2]!=(body.ticket,stamp) or ticket[2]<time.monotonic()
                        or body.confirm!=("완전 초기화" if body.mode=="reset" else "비우기")):
                    raise error("runner_changed",409)
                if body.mode=="empty":
                    moved=0
                    for f in files:
                        try:
                            await tool_files.action(db,owner,body.channel,dict(action="trash",
                                item={"path":f["path"],"token":f["token"]},tree=f["tree"],automatic=True))
                            moved+=1
                        except (SheetsMcpError,OSError,TimeoutError):
                            continue
                    return {"moved":moved,"skipped":len(files)-moved+data["skipped"]}
                # Recheck after the potentially slow workspace inspection.
                if not await tool_files.permission(db,owner):
                    raise error("runner_file_access_required",403)
                async with db.lock:
                    if await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
                            WHERE s.owner_id=? AND t.status IN ('running','queued')
                            UNION ALL SELECT 1 FROM tool_jobs WHERE owner_id=? AND finished IS NULL
                            UNION ALL SELECT 1 FROM service_tasks WHERE owner_id=? AND status IN ('running','queued')
                            UNION ALL SELECT 1 FROM scheduled_tool_runs JOIN unfinished_tool_runs USING(id)
                                JOIN sessions USING(session_id) WHERE owner_id=? LIMIT 1""",(owner,)*4):
                        raise error("runner_file_busy",409)
                    db.resetting.add(owner)
                try:
                    result=await db.tool_runtime.api("POST","/reset/"+digest(owner),
                        {"ticket":body.ticket,"disk_gib":client["runner_disk_gib"]})
                    if result.get("state")!="ready":
                        raise error("runner_not_ready",409)
                    async with db.tx():
                        for table in ("runner_downloads","tool_trash","terminal_project_catalog"):
                            await db.run(f"DELETE FROM {table} WHERE owner_id=?",(owner,))
                        await db.run("DELETE FROM terminal_projects WHERE session_id IN (SELECT session_id FROM sessions WHERE owner_id=?)",(owner,))
                        # Do not run scheduled actions against missing or later replaced inputs.
                        await db.run("""UPDATE schedules SET status='paused',pause_until=NULL,retry_at=NULL
                            WHERE session_id IN (SELECT session_id FROM sessions WHERE owner_id=?)
                            AND status IN ('active','paused') AND json_type(spec,'$.tool.file')='object'""",(owner,))
                finally:
                    db.resetting.discard(owner)
                # The new listener can briefly precede the next supervisor heartbeat.
                for attempt in range(8):
                    try:
                        result=await tool_files.exchange(db,owner,body.channel,{"action":"capacity"})
                        break
                    except (SheetsMcpError,OSError):
                        if attempt==7:
                            raise
                        await asyncio.sleep(1)
                return {"ready":True,"capacity":result,"paused":len(linked)}
        except (SheetsMcpError, TimeoutError, OSError, aiohttp.ClientError) as exc:
            raise error(getattr(exc,"code","runner_not_ready"),409) from exc
