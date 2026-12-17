"""Persistent direct-tool occurrences. The schedule worker owns timing, the tool queue owns execution."""
import base64
import json
import re
import time
from typing import Annotated, Literal

from cryptography.fernet import InvalidToken
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import vault, tool_capabilities, skill_files, tool_history, tool_policy, tool_schema, tool_files, tool_runtime
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded, uid, utc

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Sensitive = re.compile(r"(?i)(password|passwd|secret|authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|private[_-]?key|cookie)")
Credentials = re.compile(r"(?i)(?:bearer\s+\S+|(?:sk-|ghp_|AKIA)[a-zA-Z0-9_-]{16,}|-----BEGIN .*PRIVATE KEY-----)")


READ_STATE = frozenset({"gateway.state.get","gateway.state.list","gateway.state.search","gateway.state.history"})
SCHEDULED = READ_STATE | {"gateway.runtime","gateway.attachment","gateway.network"}

def permitted(operations, *, service=False):
    if service:
        try:
            tool_capabilities.network_mode(operations,service=True)
        except SheetsMcpError:
            return False
    return set(operations) <= (SCHEDULED if service else tool_capabilities.GENERAL)


async def credential(db,owner,script,tool,channel):
    if not vault.fields(script):
        return None
    if channel.startswith("service:"):
        raise ValueError("서비스 전용 계정은 예약에 상속되지 않습니다. 일반 또는 Instant에서 연결하세요.")
    if tool.file and tool.file.field==script.entry["target_field"]:
        raise ValueError("대상 ID는 고정된 입력값으로 지정하세요.")
    try:
        return await vault.resolve(db,owner,script,tool.arguments,channel,schedule=True)
    except SheetsMcpError as exc:
        raise ValueError("비밀값 보관함에서 해당 도구 버전과 대상의 계정 연결을 확인하세요.") from exc


async def bind_schedule(db,session,key,tool):
    await db.run("DELETE FROM vault_schedules WHERE id=?",(key,))
    if tool:
        owner=session["owner_id"]
        script,channel=await resolve(db,owner,session["session_id"],tool,register=True)
        if auth:=await credential(db,owner,script,tool,channel):
            await db.run("INSERT INTO vault_schedules VALUES(?,?,?,?,?,0)",
                         (key,owner,script.tool_id,auth["target"],auth["item"]))



class ScheduledOperations:
    """Only stateless SDK callbacks can be reconstructed after a worker restart."""
    def __init__(self, script):
        self.permissions = frozenset(script.entry.get("operations", []))
        if not permitted(self.permissions):
            raise SheetsMcpError("skill_operation_denied")
        self.bridge = self

    async def __call__(self, name, args):
        if name not in self.permissions or name not in ("gateway.runtime","gateway.attachment"):
            raise SheetsMcpError("skill_operation_denied")
        return await tool_capabilities.operation(self,name,args)


class FileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1,max_length=1200)
    token: Digest
    field: str = Field(min_length=1,max_length=120)
    encoding: Literal["text","base64"]="text"
    allow_updates: bool=False

    @model_validator(mode="after")
    def valid(self):
        if (not self.path.isprintable() or "\\" in self.path or Sensitive.search(self.field)
                or any(p in ("",".","..") or p.startswith(".marui-") for p in self.path.split("/"))):
            raise ValueError("invalid file")
        return self


def secret(value):
    if isinstance(value,dict):
        return any(Sensitive.search(k) or secret(v) for k,v in value.items())
    if isinstance(value,list):
        return any(secret(x) for x in value)
    return isinstance(value,str) and Credentials.search(value)


class Direct(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_id: str = Field(pattern=r"^skill\.[0-9a-f]{64}$")
    version: Digest
    arguments: dict = Field(default_factory=dict)
    approval: Literal["always","fixed","scope"]="always"
    hours: int = Field(default=24,ge=1,le=168,strict=True)
    delivery: Literal["instant","source","session","failure"]="instant"
    recipient: str | None = Field(default=None,max_length=100)
    file: FileInput | None = None

    @model_validator(mode="after")
    def valid(self):
        if (self.delivery=="session") != bool(self.recipient):
            raise ValueError("recipient")
        if len(encoded(self.arguments).encode())>32000 or secret(self.arguments):
            raise ValueError("invalid input or credentials")
        if self.file and (self.file.field in self.arguments or self.file.allow_updates and self.approval!="scope"):
            raise ValueError("file scope")
        return self


async def active_session(db,owner,sid):
    return await db.one("""SELECT s.*,c.role,c.general_tool_access,c.runner_file_access,c.runner_enabled
        FROM sessions s JOIN clients c USING(owner_id) WHERE owner_id=? AND s.session_id=? AND c.enabled
        AND s.status IN ('active','idle') AND NOT s.ephemeral AND s.service_connection_id IS NULL
        AND ((s.backend='codex' AND c.codex_access) OR (s.backend='antigravity' AND c.antigravity_access))""",(owner,sid))


async def recipient(db,owner,sid,target):
    row=await active_session(db,owner,target)
    if not row or row["managed_service_id"] and sid!=target:
        raise ValueError("결과를 받을 수 있는 대화를 선택하세요.")
    if row["managed_service_id"] and not await db.one(
            "SELECT 1 FROM managed_services WHERE owner_id=? AND session_id=? AND enabled",(owner,target)):
        raise ValueError("수신 서비스가 중지됐습니다.")
    return target


async def destination(db,session,tool):
    owner,sid=session["owner_id"],session["session_id"]
    if tool.delivery=="source":
        target=sid
    elif tool.delivery=="session":
        target=tool.recipient
    else:
        row=await db.one("SELECT session_id FROM sessions WHERE owner_id=? AND instant=1",(owner,))
        if not row:
            raise ValueError("Instant를 먼저 열거나 결과를 받을 대화를 지정하세요.")
        target=row["session_id"]
    if session["managed_service_id"] and target!=sid:
        raise ValueError("서비스 도구의 결과는 해당 서비스 대화에서만 받을 수 있습니다.")
    return await recipient(db,owner,sid,target)


async def allowed(db,owner,sid):
    s=await active_session(db,owner,sid)
    if not s or not s["runner_enabled"]:
        return []
    cfg=await tool_policy.settings(db,owner)
    if not cfg["enabled"]:
        return []
    rid=s["managed_service_id"]
    channel="service:"+rid if rid else "instant" if s["instant"] else "general"
    if rid:
        svc=await db.one("""SELECT p.skill_ids FROM managed_services m JOIN managed_service_profiles p USING(registration_id)
            WHERE m.owner_id=? AND m.registration_id=? AND m.session_id=? AND m.enabled AND m.ubuntu_runner""",(owner,rid,sid))
        if not svc:
            return []
        linked=json.loads(svc["skill_ids"])
    elif (not (s["role"]=="operator" or s["general_tool_access"]) or not await db.one(
            "SELECT 1 FROM runner_channels WHERE owner_id=? AND channel=? AND connected",(owner,channel))):
        return []
    catalog=await skill_files.load(db,owner)
    checks={(r["tool_id"],r["version"]):r["status"] for r in await db.all(
        "SELECT tool_id,version,status FROM tool_checks WHERE owner_id=?",(owner,))}
    result=[]
    for script in tool_history.scripts(owner,catalog["skills"]):
        if ((rid and vault.fields(script)) or not permitted(script.entry.get("operations",[]),service=bool(rid)) or tool_policy.mode(cfg,script.tool_id,channel)=="disabled"
                or (script.skill["id"] not in linked if rid else channel not in tool_policy.rule(cfg,script.tool_id)["links"])):
            continue
        result.append((script,checks.get((script.tool_id,script.version),"legacy"),channel))
    return result


async def choices(db,owner,sid):
    return [dict(tool_id=script.tool_id,version=script.version,name=script.name,category=script.skill["name"],
                 schema=script.entry["input_schema"],operations=script.entry.get("operations",[]),channel=channel,check=state,packages=script.entry.get("wheels",[]))
            for script,state,channel in await allowed(db,owner,sid) if state!="failed"]


async def pinned(db,owner,current,version):
    """Use only the retained, owner-specific snapshot. Never follow a newer version mid-run."""
    if not current or not permitted(current.entry.get("operations",[])):
        raise ValueError("예약 대상이 비활성화되었거나 권한이 변경됐습니다.")
    check=await db.one("SELECT status FROM tool_checks WHERE owner_id=? AND tool_id=? AND version=?",
                       (owner,current.tool_id,version))
    if check and check["status"]=="failed":
        raise ValueError("도구 검증에 실패했습니다.")
    if current.version==version:
        return current
    row=await db.one("SELECT entry,hashes FROM tool_snapshots WHERE owner_id=? AND tool_id=? AND version=?",
                     (owner,current.tool_id,version))
    if not row:
        raise ValueError("승인된 도구 버전을 사용할 수 없습니다.")
    entry=json.loads(row["entry"])
    if set(entry.get("operations",[]))!=set(current.entry.get("operations",[])) or entry.get("wheels",[])!=current.entry.get("wheels",[]):
        raise ValueError("도구의 실행 권한이나 패키지가 변경됐습니다.")
    files={}
    for name,sha in json.loads(row["hashes"]).items():
        blob=await db.one("SELECT content FROM tool_source_files WHERE owner_id=? AND sha=?",(owner,sha))
        if not blob or digest(blob["content"])!=sha:
            raise ValueError("이전 도구의 소스를 확인할 수 없습니다.")
        files[name]=blob["content"]
    item=tool_history.Script(current.tool_id,current.skill,current.name,entry,files,{current.name:entry})
    if item.version!=version:
        raise ValueError("도구 버전이 변경됐습니다.")
    return item


async def resolve(db,owner,sid,tool,*,register=False,upgrade=False):
    match=next((x for x in await allowed(db,owner,sid) if x[0].tool_id==tool.tool_id),None)
    if not match:
        raise ValueError("도구 연결, 실행 권한과 Ubuntu Runner 설정을 확인하세요.")
    current,state,channel=match
    if register and current.version!=tool.version:
        raise ValueError("도구가 변경됐습니다. 현재 버전을 확인하고 다시 선택하세요.")
    script=await pinned(db,owner,current,tool.version)
    if READ_STATE.intersection(script.entry.get("operations",[])) and tool.delivery!="source":
        raise ValueError("도구 상태를 읽는 예약은 원래 대화에서만 결과를 받을 수 있습니다.")
    args=dict(tool.arguments)
    if tool.file:
        if channel.startswith("service:") or not await db.one(
                "SELECT 1 FROM clients WHERE owner_id=? AND (runner_file_access OR role='operator')",(owner,)):
            raise ValueError("Runner 파일 관리 권한이 필요합니다.")
        args[tool.file.field]="file"
    if upgrade and state=="verified" and script.version!=current.version:
        # Exact non-input contract and package match. Input changes must still accept the approved data.
        def contract(s):
            return {k:v for k,v in s.entry.items() if k not in {"description","tests","input_schema","mocks"}}
        if (contract(current)==contract(script) and tool_schema.matches(args,current.entry["input_schema"])
                and (not tool.file or current.entry["input_schema"]==script.entry["input_schema"])):
            script=current
    if not tool_schema.matches(args,script.entry["input_schema"]):
        raise ValueError("도구 입력 규격을 확인하세요.")
    if register:await credential(db,owner,script,tool,channel)
    return script,channel


async def register(db,session,tool):
    script,channel=await resolve(db,session["owner_id"],session["session_id"],tool,register=True)
    target=await destination(db,session,tool)
    return script.name,channel,target


async def note(db,sid,kind,text,now):
    tid=uid("turn")
    await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,output,created_at,started_at,completed_at)
        VALUES(?,?,'completed',?,'null',?,?,?,?)""",(tid,sid,uid("req"),text,now,now,now))
    await db.run("INSERT INTO automation_messages(turn_id,kind,ready,pushed) VALUES(?,?,?,?)",
                 (tid,kind,now,int(kind=="tool_maintenance")))
    return tid


async def transition(db,row,status,detail):
    finished=time.time() if status in {"rejected","expired","cancelled","completed","failed","unknown"} else None
    await db.run("UPDATE scheduled_tool_runs SET state=?,detail=?,finished=? WHERE id=?",(status,detail,finished,row["id"]))
    await db.run("UPDATE automation_runs SET status=?,detail=? WHERE id=?",(status,detail,row["history_id"]))
    if row.get("approval_turn"):
        await db.run("UPDATE turns SET output=? WHERE turn_id=?",
                     ("도구 예약 · "+row["title"]+"\n"+detail,row["approval_turn"]))
        await db.run("UPDATE automation_messages SET ready=? WHERE turn_id=?",(time.time(),row["approval_turn"]))


async def expire(db,now,key=None,reason=None):
    rows=await db.all("""SELECT r.* FROM scheduled_tool_runs r LEFT JOIN schedules q USING(schedule_id)
        WHERE r.state IN ('waiting','checking') AND (r.expires<=? OR q.next_run_at<=? OR r.schedule_id=?)""",(now,now,key))
    for row in rows:
        await transition(db,row,"expired",reason if key and row["schedule_id"]==key else
                         "승인 기한이 지났습니다." if row["expires"] and row["expires"]<=now else "다음 회차가 도래해 만료됐습니다.")


async def cancel_pending(db,key):
    for row in await db.all("""SELECT * FROM scheduled_tool_runs WHERE schedule_id=?
                              AND state IN ('waiting','ready','checking')""",(key,)):
        await transition(db,row,"cancelled","예약이 변경되어 이 회차를 취소했습니다.")


async def reserve(db,session,row,spec,now,manual,request_id):
    key,sid,owner=row["schedule_id"],session["session_id"],session["owner_id"]
    marker="manual:"+(request_id or uid("req")) if manual else "due:"+str(row["next_run_at"])
    if await db.one("SELECT 1 FROM scheduled_tool_runs WHERE schedule_id=? AND marker=?",(key,marker)):
        return
    if not manual:
        await expire(db,now,key,"다음 회차가 도래해 만료됐습니다.")
    tool=spec.tool
    script,channel=await resolve(db,owner,sid,tool,upgrade=True)
    if channel!=spec.execution_channel:
        raise ValueError("실행 채널이 바뀌어 다시 설정해야 합니다.")
    auth=await credential(db,owner,script,tool,channel)
    mapping=await db.one("SELECT * FROM vault_schedules WHERE id=? AND owner_id=?",(key,owner))
    if bool(mapping)!=bool(auth) or (auth and (mapping["blocked"] or mapping["item"]!=auth["item"]
            or mapping["tool_id"]!=script.tool_id or mapping["target"]!=auth["target"])):
        raise ValueError("예약의 계정 연결을 다시 확인하세요.")
    changed=script.version!=tool.version
    if changed:
        tool.version=script.version
        await db.run("UPDATE schedules SET spec=? WHERE schedule_id=?",(spec.model_dump_json(),key))
    rid=uid("occ")
    state="checking" if tool.file else "waiting" if tool.approval=="always" or (auth and auth["ask"]) else "ready"
    why="검증한 호환 버전으로 변경 · " if changed else ""
    detail=why+("파일 확인 중" if state=="checking" else "실행 승인 대기" if state=="waiting" else "실행 대기")
    if auth and auth["ask"]:detail+=" · 계정 사용 승인 필요 · "+auth["alias"]+" · "+auth["target"]
    await db.run("""INSERT INTO automation_runs(session_id,kind,title,status,detail,created)
                    VALUES(?,'tool',?,?,?,?)""",(sid,spec.title,state,detail,now))
    history=(await db.one("SELECT last_insert_rowid() AS id"))["id"]
    await db.run("""INSERT INTO scheduled_tool_runs(id,schedule_id,marker,session_id,title,spec,created,state,
        detail,version,channel,target,history_id,expires,upgraded) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rid,key,marker,sid,spec.title,spec.model_dump_json(),now,state,detail,script.version,channel,spec.target,
         history,now+tool.hours*3600 if state=="waiting" else None,int(changed)))
    if auth:await db.run("INSERT INTO vault_runs VALUES(?,?)",(rid,auth["proof"]))
    if state=="waiting":
        await request_approval(db,rid,sid,spec.title,detail,now,tool.hours)


async def request_approval(db,rid,sid,title,detail,now,hours):
    tid=await note(db,sid,"tool_approval","도구 실행 승인 · "+title+"\n"+detail,now)
    await db.run("""UPDATE scheduled_tool_runs SET state='waiting',expires=?,approval_turn=?,detail=? WHERE id=?""",
                 (now+hours*3600,tid,detail,rid))
    await db.run("""UPDATE automation_runs SET status='waiting',detail=? WHERE id=(
        SELECT history_id FROM scheduled_tool_runs WHERE id=?)""",(detail,rid))


def info(row):
    spec=json.loads(row["spec"])
    tool=spec["tool"]
    return dict(id=row["id"],session_id=row["session_id"],title=row["title"],state=row["state"],detail=row["detail"],
                name=spec["tool_name"],version=row["version"],channel=row["channel"],target=row["target"],
                destination=tool["delivery"],delivery=row["delivery"],manual=row["marker"].startswith("manual:"),upgraded=bool(row["upgraded"]),
                expires=utc(row["expires"]),created=utc(row["created"]),approval=tool["approval"],
                arguments=tool["arguments"] if row["state"]=="waiting" else None,
                path=tool["file"]["path"] if tool.get("file") else None,
                field=tool["file"]["field"] if tool.get("file") else None)


async def get_owned(db,owner,rid):
    return await db.one("""SELECT r.*,s.owner_id,s.backend FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
        WHERE r.id=? AND s.owner_id=?""",(rid,owner))


async def decide(db,owner,rid,decision):
    now=time.time()
    await expire(db,now)
    row=await get_owned(db,owner,rid)
    if not row or row["state"]!="waiting":
        return None
    if decision=="reject":
        await transition(db,row,"rejected","이 회차의 승인을 거절했습니다.")
    else:
        tool=Direct.model_validate(json.loads(row["spec"])["tool"])
        await resolve(db,owner,row["session_id"],tool)
        await transition(db,row,"ready","승인 완료 · 실행 대기")
    return True


async def selected_file(db,owner,channel,source):
    folder,_,name=source.path.rpartition("/")
    listing=await tool_files.browse(db,owner,channel,folder,name,"name",0)
    current=next((f for f in listing["files"] if f["name"]==name and not f["directory"]),None)
    if not listing["manage"] or not current:
        raise ValueError("입력 파일을 확인할 수 없습니다.")
    if current["size"]>96000:
        raise ValueError("예약 입력 파일은 96,000바이트까지 지원합니다.")
    return current["token"]


async def file_step(service,row,tool):
    """Resolve an explicitly selected path. Never silently switch the file after approval."""
    db=service.db
    owner,channel=row["owner_id"],row["channel"]
    source=tool.file
    async with service.session_lock("workspace:"+owner):
        if row["state"]=="checking":
            token=await selected_file(db,owner,channel,source)
            changed=token!=source.token
            if changed and tool.approval=="fixed":
                raise ValueError("등록한 파일이 변경됐습니다. 예약을 수정해 다시 승인하세요.")
            need=tool.approval=="always" or changed and not source.allow_updates
            source.token=token
            spec=json.loads(row["spec"])
            spec["tool"]=tool.model_dump()
            async with db.tx():
                saved=await db.run("""UPDATE scheduled_tool_runs SET spec=?,state='ready' WHERE id=? AND state='checking'""",
                                   (encoded(spec),row["id"]))
                account=await db.one("SELECT 1 FROM vault_runs WHERE id=?",(row["id"],))
                if saved and (need or account and "계정 사용 승인 필요" in row["detail"]):
                    await request_approval(db,row["id"],row["session_id"],row["title"],
                        ("입력 파일이 변경됐습니다. 이 버전만 승인하세요." if changed else "실행 승인 대기") + (" · "+row["detail"] if account else ""),time.time(),tool.hours)
            return
        data=await tool_files.download(db,owner,channel,{"path":source.path,"token":source.token})
        if len(data)>96000:
            raise ValueError("입력 파일이 너무 큽니다.")
        tool.arguments[source.field]=data.decode("utf-8") if source.encoding=="text" else base64.b64encode(data).decode()


async def queue(service,row):
    db=service.db
    try:
        tool=Direct.model_validate(json.loads(row["spec"])["tool"])
        if tool.file:
            await file_step(service,row,tool)
            if row["state"]=="checking":
                return
        async with db.lock:
            selected = tool.model_copy(update={"version":row["version"]})
            catalog = await skill_files.load(db,row["owner_id"])
            current = tool_history.target(row["owner_id"],catalog,selected.tool_id)
            script = await pinned(db,row["owner_id"],current,selected.version)
            if READ_STATE.intersection(script.entry.get("operations",[])) and tool.delivery!="source":
                raise ValueError("도구 상태 조회의 수신 대화가 변경됐습니다.")
            operations = ScheduledOperations(script) if script.entry.get("operations") else None
        await db.tool_runtime.enqueue(row["owner_id"],row["session_id"],tool.tool_id,row["version"],
            tool.arguments,"scheduled:"+row["id"],backend=row["backend"],file_input=bool(tool.file),
            priority=1 if row["marker"].startswith("manual:") else 2,occurrence=row["id"],operations=operations)
    except (SheetsMcpError,ValueError,OSError,TimeoutError) as exc:
        async with db.tx():
            fresh=await get_owned(db,row["owner_id"],row["id"])
            if not fresh or fresh["state"]!=row["state"]:
                return
            reason=exc.code if isinstance(exc,SheetsMcpError) else "파일 또는 입력 확인 실패"
            if type(exc) is ValueError:
                reason=str(exc)[:160]
            from .schedules import config
            cfg=await config(db,row["owner_id"])
            if reason in {"tool_queue_full","isolation_unavailable","runner_not_ready","runner_ssh_unavailable"} and row["attempts"]<cfg.retries:
                await db.run("UPDATE scheduled_tool_runs SET attempts=attempts+1,retry_at=? WHERE id=?",
                             (time.time()+30*(row["attempts"]+1),row["id"]))
                return
            await transition(db,row,"failed",reason)
            await db.run("UPDATE scheduled_tool_runs SET delivery='pending' WHERE id=?",(row["id"],))
            if reason in {"tool_not_allowed","runner_disconnected","tool_binding_changed","runner_file_access_required"} or "등록한 파일" in reason:
                await db.run("UPDATE schedules SET status='paused',pause_until=NULL WHERE schedule_id=? AND status='active'",
                             (row["schedule_id"],))


async def claim(db,occurrence,job):
    """Run under the queue's write transaction so a concurrent cancel cannot resurrect a run."""
    from .schedules import config
    row=await get_owned(db,job["owner_id"],occurrence)
    if (not row or row["state"]!="ready" or not row["schedule_id"] or row["session_id"]!=job["session_id"]
            or row["version"]!=job["version"] or row["channel"]!=job["channel"]
            or json.loads(row["spec"])["tool"]["tool_id"]!=job["tool_id"]
            or not (await config(db,row["owner_id"])).enabled
            or await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND NOT enabled",(row["session_id"],))):
        raise SheetsMcpError("tool_not_allowed")
    await db.run("UPDATE scheduled_tool_runs SET job_id=? WHERE id=?",(job["job_id"],occurrence))
    await transition(db,row,"queued","도구 대기열에 등록했습니다.")


async def prune(db,now):
    # Retain the schedule definition and delivered conversation separately from run details.
    await db.run("""DELETE FROM automation_runs WHERE id IN (
        SELECT history_id FROM scheduled_tool_runs WHERE finished IS NOT NULL
        AND finished<=? - 86400 * CASE WHEN state IN ('unknown','failed') OR delivery='failed' THEN 14 ELSE 7 END
    )""",(now,))
    await db.run("""DELETE FROM scheduled_tool_runs WHERE history_id IS NULL AND finished IS NOT NULL
        AND delivery!='pending' AND finished<=? - 86400 * CASE
            WHEN state IN ('unknown','failed') OR delivery='failed' THEN 14 ELSE 7 END""",(now,))


async def collect(db):
    for row in await db.all("""SELECT r.*,j.status,j.error,j.finished FROM scheduled_tool_runs r
            LEFT JOIN tool_jobs j USING(job_id) WHERE r.state='queued' AND (j.finished IS NOT NULL OR j.job_id IS NULL)"""):
        status=row["status"] or "unknown"
        if status=="completed":
            detail="도구 실행 완료"
        else:
            status="unknown" if row["error"] in ("execution_unknown","operation_interrupted") or status in ("interrupted","unknown") else "failed"
            detail="결과 미확인" if status=="unknown" else "도구 실행 실패"
            if row["error"]:
                detail+=" · "+row["error"]
        await transition(db,row,status,detail)
        if row["error"] in {"tool_not_allowed","tool_binding_changed","runner_file_access_required",
                            "tool_version_changed","invalid_tool_tests","tool_test_failed","test_example_required","reserved_output_error"}:
            await db.run("UPDATE schedules SET status='paused',pause_until=NULL WHERE schedule_id=? AND status='active'",
                         (row["schedule_id"],))
        mode=json.loads(row["spec"])["tool"]["delivery"]
        delivery="silent" if status=="completed" and mode=="failure" else "pending"
        await db.run("UPDATE scheduled_tool_runs SET delivery=? WHERE id=?",(delivery,row["id"]))


async def deliver(db,row,now,target=None):
    """Only read an existing finished job. Never submit a job on the delivery path."""
    owner=row["owner_id"]
    sid=await recipient(db,owner,row["session_id"],target or row["target"])
    if row["channel"].startswith("service:") and sid!=row["session_id"]:
        raise ValueError("서비스 결과는 원래 서비스에서만 확인하세요.")
    files=[]
    text=row["title"]+"\n"+row["detail"]
    if row["state"]=="completed":
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND owner_id=? AND status='completed'",(row["job_id"],owner))
        if not job or not job["result"]:
            raise ValueError("저장된 결과의 보관 기한이 지났습니다.")
        await db.tool_runtime.check(job,for_result=True)
        result=json.loads(db.key_cipher.decrypt(job["result"]))
        files=tool_runtime.attachments(result)
        attachments=result.pop("_attachments",[])
        text=row["title"]+"\n"+(result["summary"] if isinstance(result.get("summary"),str) and result["summary"].strip()
                                 else json.dumps(result,ensure_ascii=False,indent=2))
    kind="tool_result" if row["state"]=="completed" else "tool_failure"
    if sid==row["session_id"] and row["approval_turn"]:
        tid=row["approval_turn"]
        await db.run("UPDATE turns SET output=?,completed_at=? WHERE turn_id=?",(text,now,tid))
        await db.run("DELETE FROM notification_events WHERE turn_id=?",(tid,))
        await db.run("UPDATE automation_messages SET kind=?,ready=?,seen=0,pushed=0 WHERE turn_id=?",(kind,now,tid))
    else:
        tid=await note(db,sid,kind,text,now)
    for pos,(name,data) in enumerate(files):
        await db.run("INSERT INTO reply_artifacts(turn_id,position,name,data) VALUES(?,?,?,?)",(tid,pos,name,data))
        if name.endswith(".marui.json"):
            from . import interactive_view
            if interactive_view.parse(data):
                await db.run("INSERT INTO reply_views(turn_id,position,mime,width) VALUES(?,?,?,?)",
                             (tid,pos,interactive_view.MIME,"medium"))
        await db.run("INSERT INTO tool_attachment_purposes VALUES(?,?,?)",
                     (tid,pos,attachments[pos].get("purpose","unknown")))
    await db.run("UPDATE scheduled_tool_runs SET delivery='sent',delivery_turn=?,target=? WHERE id=?",(tid,sid,row["id"]))
    await db.run("UPDATE automation_runs SET detail=? WHERE id=?",(row["detail"]+" · 전달 완료",row["history_id"]))


async def deliveries(db,now):
    rows=await db.all("""SELECT r.*,s.owner_id FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
                        WHERE delivery='pending' LIMIT 30""")
    for row in rows:
        await db.run("SAVEPOINT deliver_tool")
        try:
            await deliver(db,row,now)
        except (ValueError,InvalidToken,SheetsMcpError):
            await db.run("ROLLBACK TO deliver_tool")
            await db.run("UPDATE scheduled_tool_runs SET delivery='failed' WHERE id=?",(row["id"],))
            await db.run("UPDATE automation_runs SET detail=? WHERE id=?",
                         (row["detail"]+" · 전달 실패, 수신처와 접근 권한을 확인하세요.",row["history_id"]))
        finally:
            await db.run("RELEASE deliver_tool")


async def advance(service,*,files=False):
    db=service.db
    async with db.lock:
        rows=await db.all("""SELECT r.*,s.owner_id,s.backend FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
            WHERE state IN ('checking','ready') AND retry_at<=? AND (json_type(r.spec,'$.tool.file')='object')=?
            ORDER BY created LIMIT 20""",(time.time(),int(files)))
    for row in rows:
        await queue(service,row)


async def card(db,turn_id):
    row=await db.one("SELECT * FROM scheduled_tool_runs WHERE approval_turn=? OR delivery_turn=?",(turn_id,turn_id))
    if row:
        return info(row)


async def can_notify(db,owner,tid,sid):
    row=await db.one("""SELECT * FROM scheduled_tool_runs WHERE approval_turn=? OR delivery_turn=?""",(tid,tid))
    if not row:
        return bool(await active_session(db,owner,sid) and await db.one(
            "SELECT 1 FROM automation_messages WHERE turn_id=? AND kind='tool_pause'",(tid,)))
    if not await active_session(db,owner,sid):
        return False
    if row["approval_turn"]==tid and row["delivery_turn"]!=tid:
        try:
            await resolve(db,owner,sid,Direct.model_validate(json.loads(row["spec"])["tool"]))
        except ValueError:
            return False
        return row["session_id"]==sid and row["state"]=="waiting" and row["expires"]>time.time()
    if row["target"]!=sid:
        return False
    if row["state"]=="completed":
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=? AND owner_id=?",(row["job_id"],owner))
        if not job:
            return False
        try:
            await db.tool_runtime.check(job,for_result=True)
        except SheetsMcpError:
            return False
    return True
