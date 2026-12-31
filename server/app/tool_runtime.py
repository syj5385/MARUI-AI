"""Durable owner-scoped scheduling. Only the controller can create a job container."""
import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import suppress
from weakref import WeakValueDictionary

import aiohttp

from . import skill_versions, tool_capabilities, tool_testing, artifacts, skill_files, tool_history, tool_policy, tool_schema
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded, utc
from . import vault, private_output, secret_contract, task_progress, work_history
from .tool_controller import CAP, FINISHED, canonical, checksum

log = logging.getLogger(__name__)
ACTIVE = ("queued", "preparing", "ready", "running", "cancelling")
AGING = max(1, int(os.getenv("TOOL_PRIORITY_SECONDS","60")))


def ranking(row, now):
    return (max(0, row["priority"]-int(max(0,now-row["created"])/AGING)), row["created"], row["seq"])


def receipt(j):
    return {k:j[k] for k in ("job_id","name","version","status","timeout","cancel","error")} | {
        k:utc(j[k]) for k in ("created","started","finished")}


def authorization(j, args):
    return tool_history.fingerprint([j[k] for k in ("owner_id","session_id","tool_id","version","channel","backend",
                                                    "request_id","binding","expires","timeout")] + [args])


def job_payload(j,script,args):
    files=tool_testing.sources(script)
    if j["bridge"] and not script.entry["path"].endswith(".js"):
        # Keep OperationError, transport failures and credentials out of code recovery.
        files.append({"path":"_marui_sdk_result.py","source":"""
_marui_sdk_run = run
def run(job, operation):
    try:
        result = _marui_sdk_run(job, operation)
    except (TypeError, ValueError, LookupError, ArithmeticError, AttributeError, NameError, AssertionError):
        return {"error":"script_exception"}
    return result if isinstance(result,dict) else {"error":"invalid_skill_response"}
"""})
    if not j["bridge"] and not script.entry["path"].endswith(".js"):
        # Distinguish a definite Python exception from a timeout, lost reply or Docker failure.
        files.append({"path":"_marui_result.py","source":"""
_original_run = run
def run(args):
    try:
        return _original_run(args)
    except (TypeError, ValueError, LookupError, ArithmeticError, AttributeError, NameError):
        return {"error":"script_exception"}
"""})
    return {**({"local_private":True} if secret_contract.local_file(script.entry) else {}),
            "files":files,"bridge":bool(j["bridge"]),**({"private_input":True} if vault.fields(script) else {}),
            "input":{"entry":script.name,"arguments":args, **({"preview_card":True} if
                j.get("request_id","").startswith("live:") else {})} if j["bridge"] else args}


FILE_PURPOSES=("temporary","cache","delivery","reusable","permanent","unknown")


def unpack_attachments(result, *, chat=True):
    files = result.get("_attachments", [])
    if not isinstance(files, list):
        raise SheetsMcpError("invalid_output_files")
    outputs = []
    used = set()
    for file in files:
        if (not isinstance(file,dict) or set(file)-{"name","content","encoding","purpose"}
                or file.get("purpose","unknown") not in FILE_PURPOSES):
            raise SheetsMcpError("invalid_output_files")
        data = artifacts.artifact_bytes(file.get("name"),file.get("content"),file.get("encoding","text"))
        if data is None or not artifacts.valid_name(file["name"],chat=chat):
            raise SheetsMcpError("invalid_output_files")
        name = file["name"]
        if chat:
            if name.endswith(".marui.json") and name.casefold() in used:
                raise SheetsMcpError("invalid_output_files")
            name = artifacts.unique_name(name,used)
            used.add(name.casefold())
        outputs.append((name,data,file.get("purpose","unknown")))
    return outputs


def delivery(result, *, chat=True):
    return artifacts.package(unpack_attachments(result,chat=chat),chat=chat)


def attachments(result, *, chat=True):
    return [(n,b) for n,b,_ in delivery(result,chat=chat)]


async def temporary_target(db,owner,sid,tid,version):
    row=await db.one("""SELECT skill FROM local_scripts JOIN sessions USING(session_id)
        WHERE owner_id=? AND session_id=? AND tool_id=? AND version=?""",(owner,sid,tid,version))
    return tool_history.target(owner,{"skills":[json.loads(row["skill"])]},tid) if row else None


CHAT_WAIT_SECONDS = 3.0
CHAT_RESULT_BYTES = 16 * 1024


class Runtime:
    def __init__(self, db, socket):
        self.db, self.socket = db, socket
        self.active, self.callbacks = {}, {}
        self.wake = asyncio.Event()
        self.loop = None
        self.sweeper = None
        self.test_locks = WeakValueDictionary()
        self.first_use = {}
        self.first_use_locks = WeakValueDictionary()
        self.live_media = {}
        self.questions, self.progress, self.inferences = {}, {}, {}
        self.memory_once = {}
        self.viewers = {}
        self.stream_reviews = {}
        self.deferred = {}
        self.admissions = {}
        self.admit_lock = asyncio.Lock()

    async def admit(self,path,spec,job=None,guard=None):
        """Order all controller admissions, including first-use tests and SDK checks."""
        row=job or {"priority":3,"created":time.time()}
        ticket=dict(row,seq=time.monotonic_ns())
        self.admissions[path]=ticket
        try:
            while True:
                if guard:
                    await guard()
                async with self.admit_lock:
                    now=time.time()
                    head=min(self.admissions,key=lambda k:ranking(self.admissions[k],now))
                    if head==path:
                        state=await self.api("PUT",path,spec)
                        if state["status"]!="busy" or job:
                            return state
                        # A busy development slot must not block ordinary work.
                        ticket["blocked"]=time.monotonic()+.25
                    elif self.admissions[head].get("blocked",0)>time.monotonic() and job:
                        return await self.api("PUT",path,spec)
                if job:
                    return {"status":"busy"}
                await asyncio.sleep(.15)
        finally:
            self.admissions.pop(path,None)

    async def start(self):
        if not self.socket:
            return
        self.http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=self.socket),
                                           timeout=aiohttp.ClientTimeout(total=45))
        self.loop = asyncio.create_task(self.schedule())
        self.sweeper = asyncio.create_task(self.sweep())

    async def close(self):
        if self.loop:
            self.loop.cancel()
            self.sweeper.cancel()
            await asyncio.gather(self.loop,self.sweeper,return_exceptions=True)
            tasks=list(self.active.values())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            await self.http.close()

    async def api(self, method, path, body=None):
        async with self.http.request(method,"http://controller"+path,json=body, **({"timeout":620} if path=="/dependencies" or path.startswith("/reset/") else {})) as response:
            if response.status in (404,429):
                return {"status":"missing" if response.status==404 else "busy"}
            response.raise_for_status()
            return await response.json()

    async def enqueue(self, owner, session, tid, version, arguments, request_id, *, backend="codex",
                      turn=None, background=True, operations=None, priority=0, timeout=None, expected=None, file_input=False, occurrence=None, secret_proof=None, stream_stamp=None, bound_version=False, phone_check=None):
        if not self.loop or self.loop.done():
            raise SheetsMcpError("isolation_unavailable")
        now = time.time()
        try:
            if len(canonical(arguments))>128*1024:
                raise ValueError
        except (ValueError,TypeError,RecursionError):
            raise SheetsMcpError("invalid_tool_arguments") from None
        async with self.db.tx():
            db = self.db
            if request_id.startswith("phone:") != (phone_check is not None):
                raise SheetsMcpError("tool_not_allowed")
            if phone_check is not None:
                await phone_check()
            prior = await db.one("SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=? AND request_id=?",
                                 (owner,session,request_id))
            if prior:
                if (prior["version"]!=version or prior["tool_id"]!=tid or
                        prior["approval"]!=authorization(prior,arguments)):
                    raise SheetsMcpError("job_conflict")
                return receipt(prior)
            row = await db.one("SELECT 1 FROM sessions WHERE session_id=? AND owner_id=? AND archived=0",
                               (session,owner))
            if not row:
                raise SheetsMcpError("tool_not_allowed")
            if operations is not None and turn and await db.one("""SELECT 1 FROM tool_jobs
                    WHERE owner_id=? AND session_id=? AND turn_id=? AND tool_id=? AND bridge=1
                    AND error='tool_sdk_repair_ready'""",(owner,session,turn,tid)):
                raise SheetsMcpError("tool_sdk_repair_ready")
            channel = "general"
            binding = None
            if expected and expected != binding:
                raise SheetsMcpError("tool_binding_changed")
            cfg = await tool_policy.general_settings(db,owner)
            limit = tool_policy.rule(cfg,tid)["timeout"]
            bound_version=bound_version or bool(occurrence)
            if bound_version and channel in tool_policy.CHAT_CHANNELS:
                candidate,local_pin=await skill_versions.bound(db,owner,session,tid,version,channel,library_only=bool(occurrence))
                if "gateway.ai.infer" in candidate.entry.get("operations",[]):
                    limit+=1500
            elif channel in tool_policy.CHAT_CHANNELS:
                candidate=tool_history.target(owner,await skill_files.load(db,owner),tid)
                if not candidate:
                    candidate=await temporary_target(db,owner,session,tid,version)
                if candidate and "gateway.ai.infer" in candidate.entry.get("operations",[]):
                    limit+=1500
            job = dict(job_id=uuid.uuid4().hex, owner_id=owner, session_id=session, turn_id=turn,
                       request_id=request_id, tool_id=tid, version=version, channel=channel,
                       backend=backend, priority=priority, created=now, expires=now+900, binding=binding,
                       status="queued", timeout=min(limit,timeout or limit), background=int(background),
                       cancel=0, started=None, finished=None, error=None, bridge=int(operations is not None))
            job["approval"] = authorization(job,arguments)
            if request_id.startswith("scheduled:") and (not occurrence or request_id!="scheduled:"+occurrence):
                raise SheetsMcpError("tool_not_allowed")
            if occurrence:
                from .scheduled_tools import claim
                await claim(db,occurrence,job)
            script = await self.check(job, arguments, bound_version=bound_version)
            if request_id.startswith("live:"):
                from .tool_access import review
                if not bound_version or channel not in tool_policy.CHAT_CHANNELS:
                    local_pin=bool(await temporary_target(db,owner,session,tid,version))
                if not stream_stamp or (await review(db,owner,channel,script,arguments,temporary=local_pin))["stamp"]!=stream_stamp:
                    raise SheetsMcpError("approval_changed")
                if await db.one("""SELECT 1 FROM tool_jobs WHERE owner_id=? AND finished IS NULL
                        AND request_id LIKE 'live:%' AND cancel=0""",(owner,)):
                    raise SheetsMcpError("preview_busy")
            auth=await vault.resolve(db,owner,script,arguments,channel,schedule=bool(occurrence or phone_check),
                session=session,turn_id=turn,cid=getattr(operations,"temporary_card",None))
            if auth:
                if occurrence:
                    run=await db.one("SELECT stamp FROM vault_runs WHERE id=?",(occurrence,))
                    secret_proof=run and run["stamp"]
                vault.require(auth["proof"]==secret_proof,"vault_changed")
            job["name"] = script.name
            job["payload"] = db.key_cipher.encrypt(canonical(arguments))
            if await db.one("SELECT 1 FROM tool_jobs WHERE owner_id=? AND finished IS NULL LIMIT 1 OFFSET 99",(owner,)):
                raise SheetsMcpError("tool_queue_full")
            await db.run("INSERT INTO tool_jobs("+",".join(job)+") VALUES("+",".join("?" for _ in job)+")",
                         tuple(job.values()))
            await work_history.bind_job(db, job)
            if auth:
                await db.run("INSERT INTO vault_jobs VALUES(?,?)",(job["job_id"],auth["proof"]))
                if auth.get("temporary"):
                    await db.run("INSERT INTO temporary_secret_jobs VALUES(?,?)",(job["job_id"],auth["temporary"]))
            if not secret_contract.local_file(script.entry) and (channel in tool_policy.CHAT_CHANNELS or tool_capabilities.direct(script.entry.get("operations",[]))):
                await db.run("INSERT INTO tool_network_jobs VALUES(?)",(job["job_id"],))
            if file_input:
                if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled AND (role='operator' OR runner_file_access)",(owner,)):
                    raise SheetsMcpError("runner_file_access_required")
                await db.run("INSERT INTO tool_file_inputs VALUES(?)",(job["job_id"],))
            if request_id.startswith("live:"):
                self.viewers[job["job_id"]] = time.monotonic()+10
            await task_progress.job_stage(db, job, "tool")
            if not background or operations is not None:
                self.callbacks[job["job_id"]] = operations
        self.wake.set()
        return receipt(job)

    async def check(self, j, args=None, *, for_result=False, bound_version=None):
        """Caller holds the store lock. Never trust a model-provided scope or environment."""
        db, owner, tid, channel = self.db, j["owner_id"], j["tool_id"], j["channel"]
        row = await db.one("""SELECT c.role,c.codex_access,c.claude_access,c.antigravity_access,c.runner_enabled,c.runner_file_access,
            s.context_start,s.archived,s.backend
            FROM clients c JOIN sessions s USING(owner_id) WHERE c.enabled=1
            AND s.session_id=? AND c.owner_id=? AND s.status IN ('active','idle')""", (j["session_id"],owner))
        if (not row or row["archived"] or row["backend"]!=j["backend"]
                or not (row[j["backend"]+"_access"] or
                        (j["backend"]=="antigravity" and os.getenv("ANTIGRAVITY_OWNER_ID")==owner))):
            raise SheetsMcpError("tool_not_allowed")
        if (row["role"]!="operator" and not row["runner_file_access"]
                and await db.one("SELECT 1 FROM tool_file_inputs WHERE job_id=?",(j["job_id"],))):
            raise SheetsMcpError("runner_file_access_required")
        if channel != "general":
            raise SheetsMcpError("tool_binding_changed")
        config = await tool_policy.general_settings(db, owner)
        if tool_policy.mode(config,tid,channel)=="disabled":
            raise SheetsMcpError("tool_not_allowed")
        if j["turn_id"] and not await db.one("""SELECT 1 FROM turns WHERE turn_id=? AND session_id=?
                AND cancel_requested=0 AND superseded_by_turn_id IS NULL AND ordinal>=?""",
                (j["turn_id"],j["session_id"],row["context_start"] or 0)):
            raise SheetsMcpError("tool_not_allowed")
        if (not for_result and j["request_id"].startswith("live:") and
                self.viewers.get(j["job_id"],float("inf")) <= time.monotonic()):
            raise SheetsMcpError("cancelled")
        if not for_result and (j["cancel"] or (not j["started"] and time.time()>=j["expires"])):
            raise SheetsMcpError("cancelled" if j["cancel"] else "approval_expired")
        if args is not None and authorization(j,args)!=j["approval"]:
            raise SheetsMcpError("approval_changed")
        catalog = await skill_files.load(db,owner)
        item = tool_history.target(owner,catalog,tid)
        temporary=False
        if bound_version is None:
            # Only the durable admitted job itself can authorize a historical lookup.
            bound_version=bool(await db.one("""SELECT 1 FROM tool_jobs WHERE job_id=? AND owner_id=? AND session_id=?
                AND tool_id=? AND version=? AND approval=?""",(j["job_id"],owner,j["session_id"],tid,j["version"],j["approval"])))
        if bound_version and channel in tool_policy.CHAT_CHANNELS:
            item,temporary=await skill_versions.bound(db,owner,j["session_id"],tid,j["version"],channel,
                library_only=j["request_id"].startswith(("scheduled:", "phone:")))
        elif not item:
            item=await temporary_target(db,owner,j["session_id"],tid,j["version"])
            temporary=bool(item)
            if item:
                local=await db.one("""SELECT t.channel,s.mode FROM session_sources t
                    LEFT JOIN session_tool_settings s USING(session_id,name)
                    WHERE t.session_id=? AND json_extract(t.skill,'$.id')=? AND t.name=?""",
                    (j["session_id"],item.skill["id"],item.name))
                if local and (local["channel"]!=channel or local["mode"]=="disabled"
                              or tool_policy.mode(config,"gateway.tool_develop",channel)=="disabled"):
                    raise SheetsMcpError("tool_not_allowed")
        if not item or (item.version!=j["version"] and not (for_result and j["error"] in
                {"tool_repair_ready","tool_rollback_ready","tool_sdk_repair_ready"} and not j["result"])):
            raise SheetsMcpError("tool_version_changed")
        if not for_result and j["request_id"].startswith("phone:"):
            from . import scheduled_tools
            _, due, _, binding = j["request_id"].split(":")
            active = await db.one("""SELECT 1 FROM mobile_executions JOIN mobile_schedules USING(owner,device,sid,id)
                WHERE owner=? AND sid=? AND paused=0 AND binding=? AND last_due<?""",
                (owner, j["session_id"], binding, int(due)))
            if not active or time.time() >= j["created"] + 140:
                raise SheetsMcpError("tool_not_allowed")
            try:
                await scheduled_tools.check_policy(db,owner,item)
            except ValueError:
                raise SheetsMcpError("tool_not_allowed") from None
        if args is not None and not tool_schema.matches(args,item.entry["input_schema"]):
            raise SheetsMcpError("invalid_skill_arguments")
        ops=item.entry.get("operations",[])
        if not for_result:
            allowance=1500 if channel in tool_policy.CHAT_CHANNELS and "gateway.ai.infer" in ops else 0
            if tool_policy.rule(config,tid)["timeout"]+allowance<j["timeout"]:
                raise SheetsMcpError("tool_not_allowed")
            tool_capabilities.network_mode(ops)
            if tool_capabilities.missing(ops):
                raise SheetsMcpError("gateway_capability_pending")
        if bool(ops)!=bool(j["bridge"]):
            raise SheetsMcpError("skill_operation_denied")
        if (not set(ops)<=tool_capabilities.GENERAL or (not temporary and channel not in tool_policy.rule(config,tid)["links"])
              ):
            raise SheetsMcpError("tool_not_allowed")
        return item

    async def cancel(self, owner, jid):
        async with self.db.tx():
            await self.db.run("UPDATE tool_jobs SET cancel=1 WHERE owner_id=? AND job_id=? AND finished IS NULL",
                              (owner,jid))
        if jid in self.viewers or any(jid==v[0] and owner==k[0] for k,v in self.live_media.items()):
            await self.api("POST","/jobs/"+jid+"/cancel")
        self.wake.set()

    async def sweep(self):
        # Retry the acknowledgement after a lost reply, a Gateway restart or a deleted session.
        while True:
            try:
                now = time.time()
                async with self.db.tx():
                    await self.db.run("""DELETE FROM tool_records WHERE session_id IS NOT NULL AND NOT EXISTS
                        (SELECT 1 FROM sessions s WHERE s.session_id=tool_records.session_id AND
                         s.session_id||'.'||s.context_start=tool_records.scope)""")
                    await self.db.run("DELETE FROM runner_downloads WHERE expires<=?",(now,))
                pending = (await self.api("GET","/jobs")).get("pending",[])
                for jid in pending:
                    async with self.db.lock:
                        job = await self.db.one("SELECT finished FROM tool_jobs WHERE job_id=?",(jid,))
                    if not job or job["finished"]:
                        await self.api("POST","/jobs/"+jid+"/ack")
            except (aiohttp.ClientError,TimeoutError,OSError):
                pass
            except Exception:
                log.exception("Tool result cleanup unavailable")
            await asyncio.sleep(60)

    async def schedule(self):
        while True:
            self.wake.clear()
            rows = []
            try:
                async with self.db.tx():
                    now=time.time()
                    await self.db.run("""UPDATE tool_jobs SET status=CASE WHEN cancel THEN 'cancelled' ELSE 'failed' END,
                        error=CASE WHEN cancel THEN 'cancelled' ELSE 'approval_expired' END,payload=NULL,finished=?
                        WHERE status='queued' AND (cancel OR expires<=?)""",(now,now))
                    rows=await self.db.all("SELECT rowid seq,job_id,status,priority,created,job_id IN (SELECT job_id FROM tool_network_jobs) AS net FROM tool_jobs WHERE finished IS NULL")
                unfinished={j["job_id"] for j in rows}
                for jid in list(self.viewers):
                    if jid not in self.viewers:
                        continue
                    if jid not in unfinished:
                        self.viewers.pop(jid,None)
                        self.callbacks.pop(jid,None)
                    elif self.viewers[jid]<=time.monotonic():
                        async with self.db.tx():
                            await self.db.run("UPDATE tool_jobs SET cancel=1 WHERE job_id=? AND finished IS NULL",(jid,))
                waiting=sorted(rows,key=lambda j:(j["status"]=="queued",*ranking(j,now)))
                for j in waiting:
                    jid=j["job_id"]
                    if len(self.active)>=CAP:
                        break
                    if self.deferred.get(jid,0)>time.monotonic():
                        continue
                    self.deferred.pop(jid,None)
                    if jid not in self.active:
                        self.active[jid]=asyncio.create_task(self.process(jid))
                        self.active[jid].add_done_callback(lambda t,k=jid:self.done(k,t))
            except Exception:
                log.exception("Tool queue unavailable")
            with suppress(TimeoutError):
                await asyncio.wait_for(self.wake.wait(),.5 if rows else 3)

    def done(self, jid, task):
        self.active.pop(jid,None)
        if jid not in self.deferred:
            self.callbacks.pop(jid,None)
            self.progress.pop(jid,None)
            self.inferences.pop(jid,None)
            self.memory_once.pop(jid,None)
        if jid in self.viewers and jid not in self.deferred:
            self.viewers.pop(jid,None)
            self.callbacks.pop(jid,None)
        for key,value in list(self.live_media.items()):
            if value[0]==jid:self.live_media.pop(key,None)
        if not task.cancelled() and task.exception():
            log.error("Tool monitoring error: %s",type(task.exception()).__name__)
        self.wake.set()

    async def finish(self, j, status, result=None, error=None):
        jid=j["job_id"]
        async with self.db.tx():
            if j["request_id"].startswith("live:"):
                # Live video is ephemeral. Store neither a tool response nor media in history.
                if status=="completed" and (not isinstance(result,dict) or result.get("ok") is not True):
                    from .tool_access import STREAM_ERRORS
                    reason=result.get("reason") if isinstance(result,dict) else None
                    status,error="failed",reason if isinstance(reason,str) and reason in STREAM_ERRORS else "stream_unavailable"
                result=None
            blob=self.db.key_cipher.encrypt(canonical(result)) if result is not None else None
            changed=await self.db.run("""UPDATE tool_jobs SET status=?,finished=?,result=?,error=?,payload=NULL
                WHERE job_id=? AND finished IS NULL""",(status,time.time(),blob,error,jid))
            if changed:
                await work_history.finish_job(self.db, jid, status)
                await task_progress.job_stage(self.db, j, "tool_returned")
                if status=="completed":
                    from .skill_outcomes import mark_negative
                    await mark_negative(self.db, j, result)
                now=time.time()
                await tool_policy.account(self.db,j["owner_id"],j["tool_id"],j["version"],j["channel"],
                    status=="completed",max(0,now-(j["started"] or j["created"])),now,j.get("turn_id") or jid)

    async def process(self, jid):
        path="/jobs/"+jid
        j=None
        sent=False
        sdk_blocked=False
        check_output=private_output.guard(None)
        sequence=0
        try:
            while True:
                async with self.db.lock:
                    j=await self.db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
                    if j:
                        args=json.loads(self.db.key_cipher.decrypt(j["payload"]))
                        script=await self.check(j,args)
                        if vault.fields(script):await vault.check_job(self.db,j,script,args)
                if not j:
                    await self.api("POST",path+"/cancel")
                    return
                if not j["background"] and not j["bridge"] and jid not in self.callbacks:
                    # A foreground waiter is lost on restart. Surface a pure result in the original session.
                    async with self.db.tx():
                        await self.db.run("UPDATE tool_jobs SET background=1 WHERE job_id=?",(jid,))
                    j["background"] = 1
                if j["bridge"] and j["channel"] in tool_policy.CHAT_CHANNELS and not getattr(self.callbacks.get(jid),"turn",None):
                    from .job_operations import JobContext
                    if jid not in self.callbacks and j["status"]!="queued":
                        raise SheetsMcpError("operation_interrupted")
                    self.callbacks[jid]=JobContext(j)
                if j["bridge"] and jid not in self.callbacks:
                    if not j["request_id"].startswith(("scheduled:", "phone:")) or j["status"]!="queued":
                        raise SheetsMcpError("operation_interrupted")
                    from .scheduled_tools import ScheduledOperations
                    self.callbacks[jid] = ScheduledOperations(script)
                if j["status"]=="queued":
                    await tool_testing.first_use(self,j["owner_id"],script)
                    async with self.db.lock:
                        fresh=await self.db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
                        if not fresh:
                            return
                        script=await self.check(fresh,args)
                    payload=job_payload(j,script,args)
                    spec={"scope":digest(j["owner_id"]),"timeout":j["timeout"],
                          "payload_hash":checksum(canonical(payload)),"wheels":script.entry.get("wheels",[])}
                    async with self.db.tx():
                        await self.db.run("UPDATE tool_jobs SET status='preparing' WHERE job_id=?",(jid,))
                    if secret_contract.local_file(script.entry):
                        spec["network"]="local_private"
                    elif j["channel"] in tool_policy.CHAT_CHANNELS or tool_capabilities.direct(script.entry.get("operations",[])):
                        spec["network"]="direct"
                        if "gateway.ai.infer" in script.entry.get("operations",[]):
                            spec["inference"]=True
                    spec.update(tool_testing.options(script))
                    state=await self.admit(path,spec,j)
                    if state["status"]=="busy":
                        async with self.db.tx():
                            await self.db.run("UPDATE tool_jobs SET status='queued' WHERE job_id=?",(jid,))
                        self.deferred[jid]=time.monotonic()+.6
                        return
                state=await self.api("GET",path)
                status=state["status"]
                if status=="missing":
                    raise SheetsMcpError("execution_unknown")
                if status in FINISHED:
                    data=state.get("data")
                    check_output(data)
                    if status=="completed" and isinstance(data,dict):
                        files=unpack_attachments(data,chat=j["channel"] in tool_policy.CHAT_CHANNELS)
                        out=getattr(self.callbacks.get(jid),"turn",{}).get("artifact_output")
                        if out and isinstance(self.callbacks.get(jid),tool_capabilities.GeneralOperations):
                            for file_name,raw,purpose in files:
                                name = out.available_name(file_name)
                                if name in out.files:
                                    raise SheetsMcpError("invalid_output_files")
                                out.files[name]=raw
                                out.purposes[name]=purpose
                    if status=="completed" and (not isinstance(data,dict) or not tool_schema.matches(data,script.entry.get("output_schema",{}))):
                        status,data="failed",{"error":"invalid_skill_response"}
                    error=None if status=="completed" else (data or {}).get("error",status)
                    if not isinstance(error,str) or len(error)>100 or not error.replace("_","").isalnum():
                        error=None if status=="completed" else "skill_execution_failed"
                    if (error in {"script_exception","invalid_skill_response"} and not sdk_blocked
                            and not j["request_id"].startswith(("scheduled:", "phone:"))):
                        from .tool_development import recover
                        try:
                            reason=await recover(self,j,args,error)
                        except (SheetsMcpError,TimeoutError) as failure:
                            if not j["bridge"] or getattr(failure,"code",None)=="cancelled":
                                raise
                            # Keep the original failure when repair eligibility or verification changes.
                            reason=None
                        if reason:
                            error="tool_"+reason+"_ready"
                    if status=="completed" and j["bridge"]:
                        cb=self.callbacks.get(jid)
                        if isinstance(cb,tool_capabilities.GeneralOperations) and cb.turn.get("artifact_output"):
                            data.pop("_attachments",None)
                        elif getattr(cb,"files",None):
                            import base64
                            data.setdefault("_attachments",[]).extend({"name":n,"encoding":"base64","content":base64.b64encode(b).decode()} for n,b in cb.files.items())
                    if status=="completed" and j["channel"] in tool_policy.CHAT_CHANNELS:
                        async with self.db.tx():
                            await self.db.run("""INSERT INTO tool_verification VALUES(?,?,?,0,1)
                                ON CONFLICT(owner_id,tool_id,version) DO UPDATE SET used=1""",
                                              (j["owner_id"],j["tool_id"],j["version"]))
                    await self.finish(j,status,data if status=="completed" else None,error)
                    with suppress(aiohttp.ClientError,TimeoutError):
                        await self.api("POST",path+"/ack")
                    return
                if status != j["status"]:
                    async with self.db.tx():
                        await self.db.run("UPDATE tool_jobs SET status=?,started=COALESCE(started,?) WHERE job_id=?",
                                          (status,state.get("started"),jid))
                if status=="ready" and not sent:
                    async with self.db.lock:
                        fresh=await self.db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
                        if not fresh:
                            raise SheetsMcpError("cancelled")
                        script=await self.check(fresh,args)
                        message={"sequence":0,"value":job_payload(j,script,args)}
                        if vault.fields(script):
                            vault.require(state.get("private_input")==1,"vault_runner_upgrade_required")
                            vault.require(bool(state.get("local_private"))==secret_contract.local_file(script.entry),"vault_runner_upgrade_required")
                            message["private"]=await vault.supply(self.db,fresh,script,args)
                            check_output=private_output.guard(message["private"])
                    try:
                        await self.api("POST",path+"/send",message)
                    finally:
                        message.pop("private",None)
                    sent=True
                if state.get("operation"):
                    async with self.db.lock:
                        fresh=await self.db.one("SELECT * FROM tool_jobs WHERE job_id=?", (jid,))
                        if not fresh:
                            raise SheetsMcpError("cancelled")
                        active_script=await self.check(fresh,args)
                    if state["sequence"]!=sequence+1 or not j["bridge"]:
                        raise SheetsMcpError("operation_interrupted")
                    sequence=state["sequence"]
                    op=state["operation"]
                    check_output(op)
                    try:
                        async with asyncio.timeout(max(0,state["started"]+j["timeout"]-time.time())):
                            if op["operation"] not in active_script.entry.get("operations",[]):
                                raise SheetsMcpError("skill_operation_denied")
                            if not isinstance(op["arguments"],dict):
                                raise SheetsMcpError("invalid_skill_arguments")
                            if (j["channel"] in tool_policy.CHAT_CHANNELS and op["operation"] in
                                {"gateway.confirm","gateway.progress","gateway.runtime","gateway.attachment","gateway.ai.infer"}):
                                from .job_operations import dispatch
                                value=await dispatch(self,dict(fresh,operations=active_script.entry["operations"],local_file=secret_contract.local_file(active_script.entry)),op["operation"],op["arguments"])
                            elif op["operation"] in tool_capabilities.SQLITE:
                                from . import tool_sqlite
                                value=await tool_sqlite.apply(self.db,fresh,op["operation"],op["arguments"])
                            elif op["operation"] in tool_capabilities.MEMORY:
                                from . import tool_memory
                                value=await tool_memory.apply(self.db,fresh,op["operation"],op["arguments"],runtime=self)
                            elif op["operation"] in tool_capabilities.STATE:
                                from . import tool_data
                                value=await tool_data.apply(self.db,fresh,op["operation"],op["arguments"])
                            elif op["operation"] in tool_capabilities.FILES:
                                from . import tool_io
                                if op["operation"]==tool_io.CARD:
                                    value=await tool_io.publish(self,fresh,self.callbacks[jid],op["arguments"])
                                else:
                                    value=await tool_io.operate(self,fresh,self.callbacks[jid],op["operation"],op["arguments"])
                            elif op["operation"]=="gateway.preview":
                                from .tool_access import publish
                                value=publish(self,fresh,op["arguments"])
                            else:
                                value=await self.callbacks[jid](op["operation"],op["arguments"])
                            if op["operation"] == "gateway.runtime" and isinstance(value,dict) and "memory_mib" in value:
                                # A key may have changed since this container started.
                                value["memory_mib"] = state.get("memory_mib", 256)
                        if (isinstance(value,dict) and (value.get("approved") is False or "error" in value
                                or value.get("status") in ("denied","rejected","cancelled","timeout"))):
                            sdk_blocked=True
                        reply={"ok":True,"value":value}
                    except SheetsMcpError as exc:
                        if op["operation"] in tool_capabilities.MEMORY and exc.code in ("memory_approval_denied","approval_changed"):
                            # A cancelled review must not be retried or reported as a successful write.
                            raise
                        sdk_blocked=True
                        reply={"ok":False,"error":exc.code}
                    await self.api("POST",path+"/send",{"sequence":sequence,"value":reply})
                await asyncio.sleep(.02 if state.get("operation") else .12 if j["bridge"] else .3)
        except (aiohttp.ClientError,TimeoutError,OSError):
            # Reconnect by ID. An SDK call with an uncertain outcome is never repeated.
            if j and j["bridge"]:
                self.callbacks.pop(jid,None)
                await self.abort(j,"operation_interrupted")
            else:
                await asyncio.sleep(1)
        except Exception as exc:
            if j:
                await self.abort(j,exc.code if isinstance(exc,SheetsMcpError) else "execution_unknown")

    async def abort(self,j,error):
        path="/jobs/"+j["job_id"]
        try:
            state=await self.api("POST",path+"/cancel")
            while state["status"] not in FINISHED|{"missing"}:
                await asyncio.sleep(.15)
                state=await self.api("GET",path)
        except (aiohttp.ClientError,TimeoutError,OSError):
            await asyncio.sleep(1)
            return
        await self.finish(j,"cancelled" if error=="cancelled" else "failed",error=error)
        if state["status"]!="missing":
            await self.api("POST",path+"/ack")

    async def wait(self, jid, owner, signal, *, detach=False, brief=False):
        # A timeout hands off the existing job. Cancelling wait() would cancel the job.
        deadline=time.monotonic() + (CHAT_WAIT_SECONDS if brief else 12)
        detached=False
        consent=False
        try:
            while True:
                if signal.is_set():
                    raise SheetsMcpError("cancelled")
                async with self.db.lock:
                    j=await self.db.one("SELECT * FROM tool_jobs WHERE job_id=? AND owner_id=?",(jid,owner))
                if not j or (brief and (j["cancel"] or signal.is_set())):
                    raise SheetsMcpError("cancelled")
                if j["finished"]:
                    if j["error"]:
                        raise SheetsMcpError(j["error"])
                    raw=self.db.key_cipher.decrypt(j["result"])
                    result=json.loads(raw)
                    if j["request_id"].startswith("card:"):
                        return result
                    async with self.db.tx():
                        if brief:
                            await self.check(j,for_result=True)
                            if signal.is_set():
                                raise SheetsMcpError("cancelled")
                            if len(raw)>CHAT_RESULT_BYTES or result.get("_attachments"):
                                # Keep the encrypted payload for downloads and large results.
                                await self.db.run("UPDATE tool_jobs SET background=1 WHERE job_id=?",(jid,))
                                return {"background":True,"job_id":jid,"status":"completed",
                                        "message":"Result available on the job card. Do not resubmit."}
                        await self.db.run("UPDATE tool_jobs SET result=NULL WHERE job_id=?",(jid,))
                    return result
                remaining=deadline-time.monotonic()
                pending = self.questions.get(jid)
                consent = pending and pending[0].get("kind") == "memory_consent"
                if (detach or brief) and (remaining<=0 or consent):
                    async with self.db.tx():
                        if signal.is_set():
                            raise SheetsMcpError("cancelled")
                        detached = bool(await self.db.run("""UPDATE tool_jobs SET background=1
                            WHERE job_id=? AND owner_id=? AND finished IS NULL AND cancel=0""",(jid,owner)))
                    if detached:
                        receipt={"background":True,"job_id":jid,"status":j["status"]}
                        if consent:
                            receipt["message"]="대화창에서 기억문서 승인을 기다리고 있습니다. 다시 제출하지 마세요."
                        elif brief:
                            receipt["message"]="Accepted, not yet completed. Check the job card. Do not resubmit."
                        return receipt
                    # Completion won the race. Read its final result on the next iteration.
                    if j["cancel"]:
                        raise SheetsMcpError("cancelled")
                    continue
                await asyncio.sleep(min(.1,remaining) if detach or brief else .1)
        finally:
            # The controller still needs the live bridge to deliver an approval
            # and finish the card. done() releases it once that job ends.
            if not (detached and consent):
                self.callbacks.pop(jid,None)
            if not detached:
                await self.cancel(owner,jid)
