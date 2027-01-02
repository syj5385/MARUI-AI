"""Persistent direct-tool occurrences. The schedule worker owns timing, the tool queue owns execution."""
import asyncio
import base64
import json
import re
import time
from typing import Annotated, Literal

from cryptography.fernet import InvalidToken
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import skill_format, skill_versions, vault, tool_capabilities, skill_files, tool_history, tool_policy, tool_schema, tool_files, tool_runtime
from .sheets_mcp_client import SheetsMcpError
from .recurrence import Recurrence
from .store import digest, encoded, uid, utc

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Sensitive = re.compile(r"(?i)(password|passwd|secret|authorization|api[_-]?key|access[_-]?token|refresh[_-]?token|private[_-]?key|cookie)")
Credentials = re.compile(r"(?i)(?:bearer\s+\S+|(?:sk-|ghp_|AKIA)[a-zA-Z0-9_-]{16,}|-----BEGIN .*PRIVATE KEY-----)")


READ_STATE = frozenset({"gateway.state.get","gateway.state.list","gateway.state.search","gateway.state.history"})
SCHEDULED = READ_STATE | {"gateway.runtime","gateway.attachment","gateway.network"}

def permitted(operations):
    return set(operations) <= tool_capabilities.GENERAL


async def credential(db,owner,script,tool,channel):
    if not vault.fields(script):
        return None
    if vault.secret_contract.binding(script.entry):
        raise ValueError("대화 임시 비밀값을 사용하는 도구는 예약할 수 없습니다.")
    if channel != "general":
        raise ValueError("예약에는 일반 대화에서 연결한 계정만 사용할 수 있습니다.")
    if tool.clock and "{{" in str(tool.arguments.get(script.entry["target_field"],"")):
        raise ValueError("계정과 대상은 고정해야 합니다.")
    if tool.file and tool.file.field==script.entry["target_field"]:
        raise ValueError("대상 ID는 고정된 입력값으로 지정하세요.")
    try:
        return await vault.resolve(db,owner,script,tool.arguments,channel,schedule=True)
    except SheetsMcpError as exc:
        if exc.code == "vault_interactive_required":
            raise ValueError("이 계정은 사용할 때마다 승인이 필요해 예약으로 실행할 수 없습니다.") from exc
        raise ValueError("설정 → Tool 및 Secret → Secret 및 Key에서 해당 도구 버전과 대상의 계정 연결을 확인하세요.") from exc


async def bind_schedule(db,owner,key,tool,auth):
    """Use the binding just validated inside schedules.save's transaction."""
    await db.run("DELETE FROM vault_schedules WHERE id=?",(key,))
    if auth:
        await db.run("INSERT INTO vault_schedules VALUES(?,?,?,?,?,0)",
                     (key,owner,tool.tool_id,auth["target"],auth["item"]))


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


class Followup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_id: str = Field(pattern=r"^skill\.[0-9a-f]{64}$")
    version: Digest
    arguments: dict = Field(default_factory=dict)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    goal: str = Field(min_length=1,max_length=1600)
    max_steps: int = Field(default=2,ge=0,le=5,strict=True)
    allow_search: bool = False
    follow_after_seconds: int | None = Field(None,ge=1,le=3600,strict=True)
    steps: list[Followup] = Field(default_factory=list,max_length=5)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.follow_after_seconds is not None and (len(self.steps)!=1 or self.max_steps!=1 or self.allow_search):
            raise ValueError("지연 확인은 후속 단계 한 건과 추가 실행 한 번으로 설정하세요.")
        if secret(self.goal) or any(secret(s.arguments) for s in self.steps) or len(encoded(self.model_dump()).encode())>40000:
            raise ValueError("검토 목표와 후속 도구 입력에는 비밀값을 넣을 수 없습니다.")
        return self


class Direct(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool_id: str = Field(pattern=r"^skill\.[0-9a-f]{64}$")
    version: Digest
    arguments: dict = Field(default_factory=dict)
    # Accept legacy definitions and clients, but never persist per-run consent settings.
    approval: Literal["always","fixed","scope"] | None = Field(default=None,exclude=True)
    hours: int | None = Field(default=None,ge=1,le=168,strict=True,exclude=True)
    delivery: Literal["inbox","source","session","failure"]="inbox"
    recipient: str | None = Field(default=None,max_length=100)
    file: FileInput | None = None
    review: Review | None = None
    clock: bool = False

    @model_validator(mode="after")
    def valid(self):
        if (self.delivery=="session") != bool(self.recipient):
            raise ValueError("recipient")
        if len(encoded(self.arguments).encode())>32000 or secret(self.arguments):
            raise ValueError("invalid input or credentials")
        if self.file and self.file.field in self.arguments:
            raise ValueError("file scope")
        return self


from . import result_inbox


async def active_session(db,owner,sid):
    return await db.one("""SELECT s.*,c.role,c.runner_file_access,c.runner_enabled
        FROM sessions s JOIN clients c USING(owner_id) WHERE owner_id=? AND s.session_id=? AND c.enabled
        AND s.status IN ('active','idle') AND NOT s.ephemeral AND s.archived=0
        AND ((s.backend='claude' AND c.claude_access OR s.backend='codex' AND c.codex_access) OR (s.backend='antigravity' AND c.antigravity_access))""",(owner,sid))


async def allowed(db,owner,sid):
    s=await active_session(db,owner,sid)
    if not s or s["archived"]:
        return []
    cfg=await tool_policy.general_settings(db,owner)
    channel="general"
    catalog=await skill_files.load(db,owner)
    checks={(r["tool_id"],r["version"]):r["status"] for r in await db.all(
        "SELECT tool_id,version,status FROM tool_checks WHERE owner_id=?",(owner,))}
    result=[]
    for script in tool_history.scripts(owner,catalog["skills"]):
        if (vault.secret_contract.binding(script.entry) or not permitted(script.entry.get("operations",[])) or tool_policy.mode(cfg,script.tool_id,channel)=="disabled"
                or (channel not in tool_policy.rule(cfg,script.tool_id)["links"])):
            continue
        result.append((script,checks.get((script.tool_id,script.version),"legacy"),channel))
    return result


async def choices(db,owner,sid):
    return [dict(tool_id=script.tool_id,version=script.version,name=script.name,category=script.skill["name"],
                 description=script.entry.get("description","")[:700],
                 schema=script.entry["input_schema"],operations=script.entry.get("operations",[]),channel=channel,check=state,packages=script.entry.get("wheels",[]))
            for script,state,channel in await allowed(db,owner,sid) if state!="failed"]


async def agent_choices(db,owner,sid):
    # Public target_field aliases only. Never read secret values or another scope's vault items.
    links={}
    for link in await db.all("SELECT tool_id,target FROM vault_links WHERE owner_id=? AND scope='chat'",(owner,)):
        if not secret(link["target"]):
            links.setdefault(link["tool_id"],[]).append(link["target"])
    items=[]
    described=set()
    for script,state,channel in await allowed(db,owner,sid):
        if state=="failed":
            continue
        entry=script.entry
        target=entry.get("target_field")
        items.append(dict(tool_id=script.tool_id,version=script.version,name=script.name,category=script.skill["name"],
                          description=entry.get("description","")[:700],schema=entry["input_schema"],
                          operations=entry.get("operations",[]),target_field=target,
                          targets=links.get(script.tool_id,[]) if target and channel == "general" else []))
        # A schedule list may contain many operations from one package.
        if script.skill["id"] not in described and (usage := skill_format.tool_usage(script)):
            items[-1]["skill_usage"] = usage
            described.add(script.skill["id"])
    return items


async def pinned(db,owner,current,version):
    """Use only the retained, owner-specific snapshot. Never follow a newer version mid-run."""
    if not current or not permitted(current.entry.get("operations",[])):
        raise ValueError("예약 대상이 비활성화되었거나 권한이 변경됐습니다.")
    check=await db.one("SELECT status FROM tool_checks WHERE owner_id=? AND tool_id=? AND version=?",
                       (owner,current.tool_id,version))
    if check and check["status"]=="failed":
        raise ValueError("도구 검증에 실패했습니다.")
    item=await skill_versions.snapshot(db,owner,current,version)
    if (set(item.entry.get("operations",[]))!=set(current.entry.get("operations",[]))
            or item.entry.get("wheels",[])!=current.entry.get("wheels",[])):
        raise ValueError("도구의 실행 권한이나 패키지가 변경됐습니다.")
    return item


async def resolve(db,owner,sid,tool,*,register=False,upgrade=False):
    session=await active_session(db,owner,sid)
    if not session:
        raise ValueError("예약 세션을 사용할 수 없습니다.")
    if not register:
        channel="general"
        try:
            script,_=await skill_versions.bound(db,owner,sid,tool.tool_id,tool.version,channel,library_only=True)
        except SheetsMcpError as exc:
            raise ValueError({"tool_version_changed":"예약한 버전의 파일이나 실행 설정을 확인할 수 없습니다.",
                              "tool_test_failed":"예약한 버전이 검증에 실패했습니다.",
                              "skill_operation_denied":"예약한 버전의 SDK 권한을 확인하세요."}.get(
                                  exc.code,"예약한 스킬의 연결과 사용 권한을 확인하세요.")) from exc
    else:
        match=next((x for x in await allowed(db,owner,sid) if x[0].tool_id==tool.tool_id),None)
        if not match:
            raise ValueError("도구 연결, 실행 권한과 Ubuntu Runner 설정을 확인하세요.")
        current,state,channel=match
        if register and current.version!=tool.version:
            raise ValueError("도구가 변경됐습니다. 현재 버전을 확인하고 다시 선택하세요.")
        script=await pinned(db,owner,current,tool.version)
    args=dict(tool.arguments)
    if tool.file:
        if channel != "general" or not await db.one(
                "SELECT 1 FROM clients WHERE owner_id=? AND (runner_file_access OR role='operator')",(owner,)):
            raise ValueError("Runner 파일 관리 권한이 필요합니다.")
        args[tool.file.field]="file"
    if not tool_schema.matches(args,script.entry["input_schema"]):
        raise ValueError("도구 입력 규격을 확인하세요.")
    if channel == "general":
        await check_policy(db,owner,script)
    return script,channel,await credential(db,owner,script,tool,channel)


async def check_policy(db,owner,script):
    """The schedule replaces an interactive decision, never an explicit denial."""
    from . import execution_approval
    from .approvals import instruction_decision
    client=await db.one("SELECT general_tool_approval_mode FROM clients WHERE owner_id=? AND enabled",(owner,))
    if not client:
        raise ValueError("예약 실행 권한을 확인하세요.")
    default=client["general_tool_approval_mode"]
    desc=execution_approval.descriptor(script.tool_id,script.version,script.name,script.entry.get("operations",[]))
    policy=await execution_approval.state(db,owner,desc,default)
    if "conditional" in (policy["mode"],default):
        rule=instruction_decision(await db.workspace_permissions(owner),
                                  {"kind":"isolated_tool","rawInput":{"path":"/"+script.name}})
        if rule=="deny":
            raise ValueError("도구 실행이 명시적으로 차단됐습니다.")


async def register(db,session,tool):
    script,channel,auth=await resolve(db,session["owner_id"],session["session_id"],tool,register=True)
    # Accept legacy clients without granting a caller-selected delivery route.
    owner = session["owner_id"]
    if tool.recipient and not await active_session(db, owner, tool.recipient):
        raise ValueError("유효하지 않은 수신 대화입니다.")
    tool.delivery, tool.recipient = "inbox", None
    target = await result_inbox.space(db,owner)
    return script.name,channel,target,auth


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
    if status in ("rejected", "expired"):
        await db.run("UPDATE scheduled_tool_runs SET delivery='pending' WHERE id=?", (row["id"],))
    if row.get("approval_turn"):
        # Keep the approval receipt in its own chat, never replace it with execution details.
        if status in ("ready", "rejected", "expired", "cancelled"):
            await db.run("UPDATE turns SET output=? WHERE turn_id=?",
                         ("도구 예약 · "+row["title"]+"\n"+detail,row["approval_turn"]))
        await db.run("UPDATE automation_messages SET ready=?,seen=1,pushed=1 WHERE turn_id=?",(time.time(),row["approval_turn"]))


async def expire(db,now,key=None,reason=None):
    rows=await db.all("""SELECT r.* FROM scheduled_tool_runs r LEFT JOIN schedules q USING(schedule_id)
        WHERE r.state IN ('waiting','checking') AND (r.expires<=? OR q.next_run_at<=? OR r.schedule_id=?)""",(now,now,key))
    for row in rows:
        await transition(db,row,"expired",reason if key and row["schedule_id"]==key else
                         "승인 기한이 지났습니다." if row["expires"] and row["expires"]<=now else "다음 회차가 도래해 만료됐습니다.")


async def cancel_pending(db,key):
    await db.run("""UPDATE scheduled_tool_runs SET delivery='pending' WHERE schedule_id=? AND delivery='review'""",(key,))
    for row in await db.all("""SELECT * FROM scheduled_tool_runs WHERE schedule_id=?
                              AND state IN ('waiting','ready','checking')""",(key,)):
        await transition(db,row,"cancelled","예약이 변경되어 이 회차를 취소했습니다.")


async def reserve(db,session,row,spec,now,manual,request_id,*,follow=None):
    key,sid,owner=row["schedule_id"],session["session_id"],session["owner_id"]
    marker="manual:"+(request_id or uid("req")) if manual else "due:"+str(row["next_run_at"])
    if follow:
        marker="review:"+follow["id"]
    if await db.one("SELECT 1 FROM scheduled_tool_runs WHERE schedule_id=? AND marker=?",(key,marker)):
        return
    if not manual and not follow:
        await expire(db,now,key,"다음 회차가 도래해 만료됐습니다.")
    tool=spec.tool
    # Existing recurring definitions may still carry a source, failure or session override.
    tool.delivery, tool.recipient = "inbox", None
    spec.target = await result_inbox.space(db,owner)
    if tool.clock:
        from .schedule_review import clock_values
        tool.arguments=clock_values(tool.arguments,now)
        tool.clock=False
    script,channel,auth=await resolve(db,owner,sid,tool,upgrade=not follow)
    if channel!=spec.execution_channel:
        raise ValueError("실행 채널이 바뀌어 다시 설정해야 합니다.")
    mapping=await db.one("SELECT * FROM vault_schedules WHERE id=? AND owner_id=?",(key,owner))
    if not follow and (bool(mapping)!=bool(auth) or (auth and (mapping["blocked"] or mapping["item"]!=auth["item"]
            or mapping["tool_id"]!=script.tool_id or mapping["target"]!=auth["target"]))):
        raise ValueError("예약의 계정 연결을 다시 확인하세요.")
    changed=script.version!=tool.version
    if changed:
        tool.version=script.version
        original=json.loads(row["spec"])
        original["tool"]["version"]=script.version
        await db.run("UPDATE schedules SET spec=? WHERE schedule_id=?",(encoded(original),key))
    rid=uid("occ")
    state="checking" if tool.file else "ready"
    why="검증한 호환 버전으로 변경 · " if changed else ""
    detail=why+("파일 확인 중" if tool.file else "실행 대기")
    await db.run("""INSERT INTO automation_runs(session_id,kind,title,status,detail,created)
                    VALUES(?,'tool',?,?,?,?)""",(sid,spec.title,state,detail,now))
    history=(await db.one("SELECT last_insert_rowid() AS id"))["id"]
    await db.run("""INSERT INTO scheduled_tool_runs(id,schedule_id,marker,session_id,title,spec,created,state,
        detail,version,channel,target,history_id,expires,upgraded) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rid,key,marker,sid,spec.title,spec.model_dump_json(),now,state,detail,script.version,channel,spec.target or "",
         history,None,int(changed)))
    if follow and tool.review.follow_after_seconds:
        await db.run("UPDATE scheduled_tool_runs SET retry_at=? WHERE id=?",
                     (follow["finished"]+tool.review.follow_after_seconds, rid))
    if auth:await db.run("INSERT INTO vault_runs VALUES(?,?)",(rid,auth["proof"]))
    if follow:
        await db.run("INSERT INTO schedule_reviews(id,parent,depth,binding) VALUES(?,?,?,?)",
                     (rid,follow["id"],follow["depth"]+1,encoded(follow.get("binding"))))


def info(row):
    spec=json.loads(row["spec"])
    tool=spec["tool"]
    return dict(id=row["id"],session_id=row["session_id"],title=row["title"],state=row["state"],detail=row["detail"],
                name=spec["tool_name"],version=row["version"],channel=row["channel"],target=row["target"],
                destination="inbox",delivery=row["delivery"],manual=row["marker"].startswith("manual:"),upgraded=bool(row["upgraded"]),
                created=utc(row["created"]),
                path=tool["file"]["path"] if tool.get("file") else None,
                field=tool["file"]["field"] if tool.get("file") else None)


async def get_owned(db,owner,rid):
    return await db.one("""SELECT r.*,s.owner_id,s.backend FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
        WHERE r.id=? AND s.owner_id=?""",(rid,owner))


async def resume_legacy(db):
    # Called after expiration. Never revive a cancelled, expired or already submitted occurrence.
    for row in await db.all("""SELECT r.*, q.status AS schedule_status FROM scheduled_tool_runs r
            LEFT JOIN schedules q USING(schedule_id) WHERE r.state='waiting' AND r.job_id IS NULL"""):
        if row["schedule_status"] not in ("active","completed"):
            await transition(db,row,"cancelled","예약이 비활성화되어 이 회차를 취소했습니다.")
            continue
        await db.run("UPDATE scheduled_tool_runs SET expires=NULL WHERE id=?",(row["id"],))
        await transition(db,row,"ready","자동 실행 대기 · 결과는 예약 실행 내역에서 확인하세요.")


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
    """Resolve an explicitly selected path. Pin the checked token for the subsequent download."""
    db=service.db
    owner,channel=row["owner_id"],row["channel"]
    source=tool.file
    async with service.session_lock("workspace:"+owner):
        if row["state"]=="checking":
            token=await selected_file(db,owner,channel,source)
            if token!=source.token and not source.allow_updates:
                raise ValueError("등록한 파일이 변경됐습니다. 파일을 다시 선택하거나 같은 경로의 변경을 허용하세요.")
            source.token=token
            spec=json.loads(row["spec"])
            spec["tool"]=tool.model_dump()
            async with db.tx():
                if await db.run("UPDATE scheduled_tool_runs SET spec=? WHERE id=? AND state='checking'",
                                (encoded(spec),row["id"])):
                    await transition(db,row,"ready","실행 대기")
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
            if row["channel"] == "general":
                script,_=await skill_versions.bound(db,row["owner_id"],row["session_id"],selected.tool_id,
                                                    selected.version,row["channel"],library_only=True)
            else:
                script = await pinned(db,row["owner_id"],current,selected.version)
            if row["channel"] == "general":
                await check_policy(db,row["owner_id"],script)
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
            await db.run("UPDATE scheduled_tool_runs SET delivery=? WHERE id=?",
                         ("review" if json.loads(row["spec"])["tool"].get("review") else "pending",row["id"]))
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
    from .schedule_review import verify_follow
    await verify_follow(db,row)
    await db.run("UPDATE scheduled_tool_runs SET job_id=? WHERE id=?",(job["job_id"],occurrence))
    await transition(db,row,"queued","도구 대기열에 등록했습니다.")


async def prune(db,now):
    # Retain the schedule definition and delivered conversation separately from run details.
    await db.run("""DELETE FROM automation_runs WHERE id IN (
        SELECT history_id FROM scheduled_tool_runs WHERE finished IS NOT NULL
        AND id NOT IN (SELECT id FROM unfinished_tool_runs)
        AND finished<=? - 86400 * CASE WHEN state IN ('unknown','failed') OR delivery='failed' THEN 14 ELSE 7 END
    )""",(now,))
    await db.run("""DELETE FROM scheduled_tool_runs WHERE history_id IS NULL AND finished IS NOT NULL
        AND id NOT IN (SELECT id FROM unfinished_tool_runs) AND finished<=? - 86400 * CASE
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
        settings=json.loads(row["spec"])["tool"]
        delivery="review" if settings.get("review") else "pending"
        await db.run("UPDATE scheduled_tool_runs SET delivery=? WHERE id=?",(delivery,row["id"]))


async def completed_result(db, row):
    job = await db.one("""SELECT * FROM tool_jobs WHERE job_id=? AND owner_id=? AND session_id=?
        AND channel=? AND status='completed'""",
        (row["job_id"],row["owner_id"],row["session_id"],row["channel"]))
    if not job or not job["result"]:
        raise ValueError("저장된 결과의 보관 기한이 지났습니다.")
    await db.tool_runtime.check(job,for_result=True)
    return json.loads(db.key_cipher.decrypt(job["result"]))


def result_fallback(row, result):
    """Keep usable evidence when the model is unavailable, without dumping the payload."""
    title = row["title"] if not secret(row["title"]) else "예약한 도구"
    if secret(result):
        return title + "\n민감한 정보가 포함될 수 있어 결과 본문을 표시하지 않았습니다."
    summary = result.get("summary")
    if isinstance(summary,str) and 0 < len(summary.strip()) <= 1600 and not summary.lstrip().startswith(("{","[")):
        return title + "\n" + summary.strip()
    lines = []
    def values(obj, prefix="", depth=0):
        if depth > 4 or len(lines) >= 12:
            return
        if isinstance(obj,dict):
            for key,value in obj.items():
                if key in {"id","job_id","tool_id","request_id","session_id","logs","log","traceback","stderr","stdout"}:
                    continue
                if not key.startswith("_"):
                    values(value, prefix+" › "+key if prefix else key, depth+1)
        elif isinstance(obj,list):
            for i,value in enumerate(obj[:12],1):
                values(value, f"{prefix} {i}", depth+1)
        elif obj is not None and len(str(obj))<=200 and len(prefix)<=100:
            value = ("예" if obj else "아니요") if isinstance(obj,bool) else str(obj)
            if value and value.isprintable() and prefix.isprintable() and not value.lstrip().startswith(("{","[")):
                lines.append(f"- {prefix} · {value}")
    values(result)
    if lines:
        return title + "\n결과 설명을 만들지 못해 확인 가능한 값만 표시합니다.\n\n" + "\n".join(lines)
    return title + "\n도구 실행은 끝났지만 결과를 설명할 수 없습니다. 실행 기록이나 첨부 파일을 확인해 주세요."


def failure_message(row):
    detail = row["detail"]
    reason = detail.split(" · ")[-1]
    if row["state"] in ("rejected", "expired"):
        return detail
    if row["state"] == "unknown":
        return "실행 결과를 확인하지 못했습니다. 중복 실행을 피하려면 먼저 현재 상태를 확인해 주세요."
    return {
        "runner_disconnected":"실행 환경에 연결하지 못했습니다. Runner 연결을 확인해 주세요.",
        "runner_not_ready":"실행 환경이 준비되지 않았습니다. Runner 상태를 확인해 주세요.",
        "tool_queue_full":"대기 중인 작업이 많아 실행하지 못했습니다. 예약 실행 기록을 확인해 주세요.",
        "파일 또는 입력 확인 실패":"파일이나 도구 입력을 확인하지 못했습니다. 예약에 지정한 파일과 입력값을 확인해 주세요.",
        "tool_not_allowed":"도구를 사용할 수 없습니다. 도구 연결과 실행 권한을 확인해 주세요.",
        "tool_binding_changed":"도구 연결이 바뀌었습니다. 예약에 연결된 도구와 계정을 확인해 주세요.",
        "runner_file_access_required":"파일을 읽을 권한이 없습니다. Runner 파일 권한을 확인해 주세요.",
        "tool_version_changed":"도구 버전이 바뀌었습니다. 예약에서 사용할 버전을 다시 확인해 주세요.",
        "tool_test_failed":"도구 검증에 실패했습니다. 예약을 재개하기 전에 도구를 점검해 주세요.",
    }.get(reason, "예약한 작업을 완료하지 못했습니다. 예약 실행 기록에서 원인을 확인해 주세요.")


async def deliver(db,row,now,target=None,*,explanation=None):
    """Only read an existing finished job. Never submit a job on the delivery path."""
    owner=row["owner_id"]
    sid = await result_inbox.space(db,owner)
    if target is not None and target!=sid:
        raise ValueError("예약 실행 내역으로만 전달할 수 있습니다.")
    if row["channel"] != "general":
        raise ValueError("지원하지 않는 예약 대상입니다.")
    files=[]
    evaluated=await db.one("SELECT summary FROM schedule_reviews WHERE id=?",(row["id"],))
    reviewed=evaluated and evaluated["summary"]
    if row["state"]=="completed":
        result=await completed_result(db,row)
        files=tool_runtime.delivery(result,chat=row["channel"] == "general")
        result.pop("_attachments",None)
        if not result and files and not reviewed:
            text=row["title"]+"\n결과 파일을 첨부했습니다. 아래 첨부 파일에서 확인해 주세요."
        else:
            text=reviewed or explanation or result_fallback(row,result)
    else:
        text=row["title"]+"\n"+failure_message(row)
        if reviewed:
            text+="\n\n"+reviewed
    kind="tool_result" if row["state"]=="completed" else "tool_failure"
    if sid==row["session_id"] and row["approval_turn"]:
        tid=row["approval_turn"]
        await db.run("UPDATE turns SET output=?,completed_at=? WHERE turn_id=?",(text,now,tid))
        await db.run("DELETE FROM notification_events WHERE turn_id=?",(tid,))
        await db.run("UPDATE automation_messages SET kind=?,ready=?,seen=0,pushed=0 WHERE turn_id=?",(kind,now,tid))
    else:
        tid=await note(db,sid,kind,text,now)
    await db.run("INSERT INTO schedule_results(turn_id,source_session_id) VALUES(?,?)", (tid,row["session_id"]))
    notify = json.loads(row["spec"]).get("notify")
    if notify is not None:
        # A review creates its child before marking this result ready for delivery.
        intermediate = await db.one("SELECT 1 FROM schedule_reviews WHERE parent=?", (row["id"],))
        await db.run("INSERT INTO schedule_alerts(turn_id,enabled) VALUES(?,?)",
                     (tid, bool(notify and not intermediate)))
    for pos,(name,data,purpose) in enumerate(files):
        await db.run("INSERT INTO reply_artifacts(turn_id,position,name,data) VALUES(?,?,?,?)",(tid,pos,name,data))
        if name.endswith(".marui.json"):
            from . import interactive_view
            if interactive_view.parse(data):
                await db.run("INSERT INTO reply_views(turn_id,position,mime,width) VALUES(?,?,?,?)",
                             (tid,pos,interactive_view.MIME,"medium"))
        await db.run("INSERT INTO tool_attachment_purposes VALUES(?,?,?)",
                     (tid,pos,purpose))
    await db.run("UPDATE scheduled_tool_runs SET delivery='sent',delivery_turn=?,target=? WHERE id=?",(tid,sid,row["id"]))
    await db.run("UPDATE automation_runs SET detail=? WHERE id=?",(row["detail"]+" · 전달 완료",row["history_id"]))


async def deliveries(service):
    from .schedule_review import explain
    db = service.db
    async with db.lock:
        rows = await db.all("""SELECT r.id,s.owner_id FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
            WHERE delivery='pending'  ORDER BY r.created LIMIT 30""")
    capacity = asyncio.Semaphore(3)

    async def send(item):
        rid,owner = item["id"],item["owner_id"]
        async with capacity, service.session_lock("schedule-delivery:"+rid):
            async with db.lock:
                row = await get_owned(db,owner,rid)
                if not row or row["delivery"]!="pending":
                    return
            explanation = await explain(service,row)
            async with db.tx():
                fresh = await get_owned(db,owner,rid)
                if not fresh or fresh["delivery"]!="pending":
                    return
                await db.run("SAVEPOINT deliver_tool")
                try:
                    await deliver(db,fresh,time.time(),explanation=explanation)
                except (ValueError,InvalidToken,SheetsMcpError):
                    await db.run("ROLLBACK TO deliver_tool")
                    await db.run("UPDATE scheduled_tool_runs SET delivery='failed' WHERE id=?",(rid,))
                    await db.run("UPDATE automation_runs SET detail=? WHERE id=?",
                                 (fresh["detail"]+" · 전달 실패, 예약과 도구의 접근 권한을 확인하세요.",fresh["history_id"]))
                finally:
                    await db.run("RELEASE deliver_tool")

    async with asyncio.TaskGroup() as tasks:
        for item in rows:
            tasks.create_task(send(item))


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
        item = info(row)
        if (row["approval_turn"]==turn_id and row["delivery_turn"]!=turn_id
                and row["state"] in ("ready", "queued", "completed", "failed", "unknown")):
            item.update(state="ready" if not row["expires"] else "approved", detail="결과는 예약 실행 내역에서 확인하세요.", delivery="none")
        return item


async def can_notify(db,owner,tid,sid):
    row=await db.one("""SELECT * FROM scheduled_tool_runs WHERE approval_turn=? OR delivery_turn=?""",(tid,tid))
    if not row:
        return bool(await active_session(db,owner,sid) and await db.one(
            "SELECT 1 FROM automation_messages WHERE turn_id=? AND kind='tool_pause'",(tid,)))
    if not await db.one("SELECT 1 FROM automation_spaces JOIN sessions USING(session_id) WHERE owner_id=? AND session_id=? AND purpose='results'",(owner,sid)):
        return False
    if row["approval_turn"]==tid and row["delivery_turn"]!=tid:
        return False
    if row["target"] != sid:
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


class DeviceSchedule(BaseModel):
    """An acknowledged device trigger. No source data or cleartext goal enters the server queue."""
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    automate: bool | None = None
    clock: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    missed: int = Field(ge=0, le=2)
    multiple: int = Field(ge=0, le=2)
    hours: int = Field(ge=1, le=9999)
    notify: bool
    date: str | None = Field(None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    rule: Recurrence | None = None


def device_window(spec, first, remaining, now):
    """Choose eligible slots before grouping. Bound work even after long offline periods."""
    rule = spec.rule
    def after(ts):
        return int(rule.next_time(ts) or 0)

    if not first or first > now:
        return dict(start=0, due=0, next=first, remaining=remaining)
    grace = (60, now, spec.hours * 3600)[spec.missed]
    valid = first if first >= now-grace else after(now-grace-1)
    if not valid or valid > now:
        return dict(start=0, due=0, next=valid, remaining=remaining)
    latest = valid
    if spec.multiple:
        # Find the last eligible occurrence using the same calendar rules as the server.
        high = now
        while latest < high:
            middle = (latest + high + 1) // 2
            candidate = after(middle-1)
            if candidate and candidate <= now:
                latest = candidate
            else:
                high = middle-1
    start = latest if spec.multiple == 1 else valid
    period = rule.interval_minutes * 60 if rule.interval_minutes else 86400
    left = remaining-1 if remaining is not None else None
    return dict(start=start-period, due=latest, next=after(latest) if left != 0 else 0, remaining=left)


async def recurrence_state(db, row):
    return await db.one("""SELECT * FROM mobile_recurrences
        WHERE owner=? AND device=? AND sid=? AND id=?""", row)


async def save_cursor(db, row, slot):
    await db.run("""UPDATE mobile_recurrences SET next_due=?,remaining=?,pending=NULL
        WHERE owner=? AND device=? AND sid=? AND id=?""", (slot["next"],slot["remaining"],*row))


def device_binding(spec, data, revision):
    goal = Review(goal=data["goal"], max_steps=0).goal
    return digest(encoded([spec.model_dump(mode="json", exclude_none=True), data["kind"],
                           goal, revision, data.get("skill")]))


async def device_schedule(db, owner, sid, device, data, revision, *, preserve_cursor=False):
    """Called in the authenticated device transaction. Never enqueue this from schedules.tick."""
    spec = DeviceSchedule.model_validate(data["schedule"])
    row = (owner, device, sid, spec.id)
    if spec.rule and (spec.date or spec.rule.at.strftime("%H:%M") != spec.clock
                      or spec.rule.at.second or spec.rule.at.microsecond):
        raise PermissionError
    if spec.date:
        from datetime import datetime
        from .schedules import KST
        occurrence = datetime.fromisoformat(spec.date+"T"+spec.clock).replace(tzinfo=KST).timestamp()
        if data["action"] == "bind":
            if occurrence <= time.time():
                raise PermissionError
        elif data.get("due") != occurrence:
            raise PermissionError
    fingerprint = device_binding(spec, data, revision)
    if data["action"] == "bind":
        await db.run("""INSERT INTO mobile_schedules(owner, device, sid, id, binding, clock)
            VALUES(?,?,?,?,?,?) ON CONFLICT(owner,device,sid,id)
            DO UPDATE SET binding=excluded.binding,clock=excluded.clock""",(*row,fingerprint,spec.clock))
        if spec.rule:
            if preserve_cursor:
                state = await recurrence_state(db,row)
                if not state or state["pending"] or Recurrence.model_validate_json(state["rule"])!=spec.rule:
                    raise PermissionError
                return {"next":state["next_due"],"remaining":state["remaining"]}
            previous = await db.one("""SELECT last_due FROM mobile_schedules
                WHERE owner=? AND device=? AND sid=? AND id=?""", row)
            first = spec.rule.next_time(max(time.time(),previous["last_due"]))
            if not first:
                raise PermissionError
            await db.run("""INSERT OR REPLACE INTO mobile_recurrences
                (owner,device,sid,id,rule,next_due,remaining) VALUES(?,?,?,?,?,?,?)""",
                (*row,spec.rule.model_dump_json(exclude_none=True),int(first),spec.rule.limit))
            return {"next":int(first)}
        await db.run("DELETE FROM mobile_recurrences WHERE owner=? AND device=? AND sid=? AND id=?",row)
        return {}
    existing=await db.one("""SELECT binding,last_due FROM mobile_schedules
        WHERE owner=? AND device=? AND sid=? AND id=?""",row)
    if not existing or existing["binding"]!=fingerprint:
        raise PermissionError
    if spec.rule:
        state = await recurrence_state(db,row)
        if not state or Recurrence.model_validate_json(state["rule"]) != spec.rule:
            raise PermissionError
        if data["action"] == "window":
            slot = device_window(spec,state["next_due"],state["remaining"],int(time.time()))
            if slot["due"]:
                await db.run("""UPDATE mobile_recurrences SET pending=?
                    WHERE owner=? AND device=? AND sid=? AND id=?""",(slot["due"],*row))
            else:
                await save_cursor(db,row,slot)
            return slot
        if not state["pending"] or state["pending"] != data["due"]:
            raise PermissionError
    elif data["action"] == "window":
        raise PermissionError
    due=data["due"]
    if type(due) is not int or due <= existing["last_due"] or due>time.time()+120:
        raise PermissionError
    return spec


async def complete_device_schedule(db,owner,sid,device,data,revision):
    spec = await device_schedule(db,owner,sid,device,data,revision)
    if spec.rule:
        row = (owner,device,sid,spec.id)
        state = await recurrence_state(db,row)
        remaining = state["remaining"]
        await save_cursor(db,row,dict(next=int(spec.rule.next_time(data["due"]) or 0) if remaining != 1 else 0,
                                     remaining=None if remaining is None else remaining-1))
    await db.run("""UPDATE mobile_schedules SET last_due=?
        WHERE owner=? AND device=? AND sid=? AND id=?""",
        (data["due"],owner,device,sid,spec.id))


class PhoneScope(BaseModel):
    """Narrow the confirmed goal before any phone records enter the decision loop."""
    model_config = ConfigDict(extra="forbid", strict=True)
    tool_id: str
    version: Digest
    effect: Literal["read", "write"]
    fixed: dict = Field(max_length=64)
    fields: list[str] = Field(max_length=64)

    def validate_choice(self, option):
        if (self.tool_id, self.version) != (option["tool_id"], option["version"]):
            raise PermissionError
        fields = set(self.fields)
        props = option["schema"].get("properties", {})
        if (fields.intersection(self.fixed) or not (fields | self.fixed.keys()) <= props.keys()
                or secret(self.fixed) or any(Sensitive.search(k) or "enum" in props[k] for k in fields)):
            raise PermissionError
        if any(not tool_schema.matches(v,props[k]) for k,v in self.fixed.items()):
            raise PermissionError
        target = option.get("target_field")
        if target and (target not in self.fixed or self.fixed[target] not in option["targets"]):
            raise PermissionError

    def accepts(self, args):
        return (args.keys() <= self.fixed.keys() | set(self.fields)
                and all(k in args and encoded(args[k]) == encoded(v) for k,v in self.fixed.items()))


def phone_choices(options, scopes):
    choices = []
    for option in options:
        rules = []
        for scope in scopes:
            if (scope.tool_id, scope.version) == (option["tool_id"], option["version"]):
                scope.validate_choice(option)
                rules.append(scope.model_dump(exclude={"tool_id","version"}))
        if rules:
            choice = dict(option, scope=rules)
            if target := option.get("target_field"):
                choice["targets"] = sorted({rule["fixed"][target] for rule in rules})
            choices.append(choice)
    return choices


def phone_effect(tool, choices):
    matches = {rule["effect"] for option in choices
               if (option["tool_id"],option["version"]) == (tool.tool_id,tool.version)
               for rule in option["scope"]
               if PhoneScope(tool_id=tool.tool_id,version=tool.version,**rule).accepts(tool.arguments)}
    if len(matches) != 1:
        raise PermissionError
    return matches.pop()
