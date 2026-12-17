"""One owner-scoped request, one original card and revision-bound decisions."""
import json
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from . import scheduled_tools, tool_policy, tool_capabilities
from .backend import BackendError
from .store import digest, encoded
from .web_login import PASSWORD_MAX


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: str = Field(pattern=r"^ext_[0-9a-f]{32}$")
    revision: int = Field(ge=1, le=2**53-1)
    action: Literal["develop", "reject", "deploy", "decline", "cancel", "extend", "retry", "retry_install"]
    release: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    execution_mode: Literal["auto","conditional","ask"] | None = None
    password: SecretStr | None = Field(default=None, max_length=PASSWORD_MAX)


STATES = {
    "requested": "개발 착수 승인 대기", "queued": "개발 대기", "developing": "격리 환경에서 개발 중",
    "testing": "변경본 검증 중", "paused": "개발 시간 연장 대기", "failed": "개발·검증 중단",
    "review": "관리자 배포 승인 대기", "approved": "배포 승인 완료", "deferred": "기존 작업 종료 대기",
    "deploying": "배포 중", "rollback": "복구 중", "restored": "이전 버전 복구 완료",
    "unknown": "관리자 확인 필요", "deployed": "배포 완료", "resuming": "도구 개발 재개 중",
    "rejected": "반려됨", "cancelled": "취소됨", "installed": "설치 완료",
    "interrupted": "설치 중단", "denied": "설치 거절", "legacy": "검토 완료 · SDK 제공 여부 확인 필요",
}
JOIN = """SELECT w.*,r.owner_id,r.session_id,r.channel,r.tool_name,r.reason,r.capability,r.status
           FROM extension_workflows w JOIN tool_extension_requests r ON r.id=w.request_id """


async def get(db, rid):
    return await db.one(JOIN+"WHERE w.request_id=?", (rid,))


async def permitted(db, row):
    owner, sid, channel = row["owner_id"], row["session_id"], row["channel"]
    record = await db.one("""SELECT s.instant,s.backend,s.managed_service_id,c.codex_access,c.antigravity_access
        FROM clients c JOIN sessions s USING(owner_id)
        JOIN turns t ON t.session_id=s.session_id AND t.turn_id=?
        WHERE c.owner_id=? AND s.session_id=? AND c.enabled AND c.runner_enabled
        AND (c.role='operator' OR c.general_tool_access) AND s.service_connection_id IS NULL
        AND s.status IN ('active','idle') AND t.ordinal>=s.context_start""", (row["card_turn"],owner,sid))
    cfg=await tool_policy.settings(db,owner)
    if (not record or not record.get(record["backend"]+"_access") or not cfg["enabled"]
            or tool_policy.mode(cfg,"gateway.tool_develop",channel)=="disabled"
            or not await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
                WHERE t.turn_id=? AND s.session_id=? AND t.ordinal>=s.context_start
                AND NOT t.cancel_requested AND t.superseded_by_turn_id IS NULL""",(row["source_turn"],sid))):
        return False
    if record["managed_service_id"]:
        return channel=="service:"+record["managed_service_id"] and bool(await db.one("""
            SELECT 1 FROM managed_services WHERE owner_id=? AND session_id=? AND registration_id=?
            AND enabled AND ubuntu_runner""",(owner,sid,record["managed_service_id"])))
    return channel==("instant" if record["instant"] else "general") and bool(await db.one(
        "SELECT 1 FROM runner_channels WHERE owner_id=? AND channel=? AND connected=1",(owner,channel)))


async def attach(db, rid, source):
    row = await get(db,rid)
    if row:
        return row
    r = await db.one("SELECT * FROM tool_extension_requests WHERE id=?", (rid,))
    now = time.time()
    card = await scheduled_tools.note(db,r["session_id"],"tool_extension","Gateway 기능 확장",now)
    await db.run("UPDATE automation_messages SET pushed=1 WHERE turn_id=?",(card,))
    await db.run("""INSERT INTO extension_workflows(request_id,source_turn,card_turn,state,updated)
        VALUES (?,?,?,'requested',?)""",(rid,source,card,now))
    await db.run("INSERT INTO extension_events VALUES(?,1,'requested','gateway',NULL,?)",(rid,now))
    if r["channel"]!="instant":
        await flush(db,r["owner_id"])
    return await get(db,rid)


async def backfill(db):
    # Historical requests have no original turn ID. Use their own durable card as
    # the anchor, never an unrelated conversation turn or a previously deleted card.
    rows = await db.all("""SELECT r.id FROM tool_extension_requests r
        JOIN sessions s ON r.session_id=s.session_id AND r.owner_id=s.owner_id
        LEFT JOIN extension_workflows w ON w.request_id=r.id
        WHERE r.status='pending' AND w.request_id IS NULL AND s.status IN ('active','idle')
        AND s.context_start<=1 AND NOT EXISTS
        (SELECT 1 FROM tool_extension_installs i WHERE i.request_id=r.id)""")
    for r in rows:
        await attach(db,r["id"],None)
        await db.run("UPDATE extension_workflows SET source_turn=card_turn WHERE request_id=?", (r["id"],))


async def flush(db,owner):
    instant = await db.one("""SELECT session_id FROM sessions WHERE owner_id=? AND instant
                              AND status IN ('active','idle')""",(owner,))
    if not instant:
        return
    rows = await db.all(JOIN+"""WHERE r.owner_id=? AND r.channel!='instant' AND w.notice_turn IS NULL
                          AND w.card_turn IS NOT NULL AND w.state='requested'""",(owner,))
    for r in rows:
        notice = await scheduled_tools.note(db,instant["session_id"],"tool_extension_link",
                                             "Gateway 확장 요청이 있습니다.",time.time())
        await db.run("UPDATE extension_workflows SET notice_turn=? WHERE request_id=?",(notice,r["request_id"]))


async def change(db,row,state,actor,*,detail="",failure_code=None,release=None,review=None,authority=None):
    """Must run in the same transaction as the action that caused the change."""
    rid, rev, now = row["request_id"], row["revision"], time.time()
    if state not in STATES or not await db.run("""UPDATE extension_workflows SET state=?,revision=revision+1,
        detail=?,updated=?,release=coalesce(?,release),review=coalesce(?,review),authority=coalesce(?,authority)
        WHERE request_id=? AND revision=? AND state=?""",
        (state,detail,now,release,encoded(review) if review is not None else None,authority,rid,rev,row["state"])):
        raise BackendError("extension_changed",409)
    await db.run("INSERT INTO extension_events VALUES(?,?,?,?,?,?)",
                 (rid,rev+1,state,actor,release or row["release"],now))
    if state=="failed":
        # Keep only server-authored summaries. Neither prompts nor exception bodies are diagnostics.
        await db.run("INSERT INTO extension_failures VALUES(?,?,?,?)",
                     (rid,rev+1,failure_code or "development_failed",detail))
    await db.run("UPDATE automation_messages SET ready=?,seen=0 WHERE turn_id IN (?,?)",
                 (now,row["card_turn"],row["notice_turn"]))
    if state in ("rejected","cancelled"):
        await db.run("UPDATE tool_extension_requests SET status='rejected' WHERE id=?",(rid,))
    return await get(db,rid)


async def last_failure(db, rid):
    # Pre-upgrade cancellations retained the event but erased its detail.
    return await db.one("""SELECT e.revision,e.created,f.code,f.detail,
        (SELECT count(*) FROM extension_events WHERE request_id=e.request_id AND state='failed') AS attempts
        FROM extension_events e LEFT JOIN extension_failures f USING(request_id,revision)
        WHERE e.request_id=? AND e.state='failed' ORDER BY e.revision DESC LIMIT 1""",(rid,))


async def view(db,row):
    state = row["state"]
    result = dict(request_id=row["request_id"], revision=row["revision"], state=state,
                  label=STATES[state], tool=row["tool_name"], capability=row["capability"],
                  reason=row["reason"], detail=row["detail"], actions=[])
    if state in ("failed","cancelled","queued","developing","testing","paused"):
        failure=await last_failure(db,row["request_id"])
        if failure:
            result["last_failure"]=failure
            if state!="failed":
                previous=failure["detail"] or "이전 버전에 상세 사유가 기록되지 않았습니다."
                result["detail"]=(result["detail"]+" · " if result["detail"] else "") + (
                    f"실패 {failure['attempts']}회 · 직전 사유 — {previous}")
    if state in ("requested","queued","paused","developing","testing","review","failed","restored","legacy") and await permitted(db,row):
        result["actions"] = {"requested":["develop","reject"],"review":["deploy","decline"],
                             "paused":["extend","cancel"]}.get(state,["cancel"])
        if state in ("failed","restored","legacy"):
            result["actions"]=["retry","cancel"] if row["capability"] not in tool_capabilities.SDK else []
        if state=="review":
            result.update(release=row["release"],review=json.loads(row["review"]))
    if state=="resuming" and await permitted(db,row):
        result["resume_turn"]=row["resume_turn"]
    if state in ("installed","denied","interrupted"):
        result["receipt"]=await db.one("""SELECT proposal_id,tool_id,version,state,error FROM tool_extension_installs
                                      WHERE request_id=?""",(row["request_id"],))
    if row["release"]:
        result["deployment"]=await db.one("SELECT state FROM extension_deployments WHERE digest=?", (row["release"],))
        result["simulation"]=json.loads(row["review"] or "{}").get("tests")
    if state in ("denied","interrupted") and await permitted(db,row) and retryable(row) and await db.one(
            "SELECT 1 FROM sdk_access WHERE owner_id=? AND digest=?",(row["owner_id"],row["release"])):
        result["actions"]=["retry_install"]
    return result


def retryable(row):
    adapter=tool_capabilities.ADAPTERS.get(row["capability"])
    return bool(adapter and row["release"] and row["status"]=="reviewed"
                and adapter["release"]==row["release"])


async def card(db,tid):
    row=await db.one(JOIN+"WHERE w.card_turn=? OR w.notice_turn=?",(tid,tid))
    if not row or not row["card_turn"]:
        return None
    if row["notice_turn"]==tid:
        return dict(link=True,session_id=row["session_id"],turn_id=row["card_turn"],revision=row["revision"],
                    label=STATES[row["state"]])
    return await view(db,row)


async def decide(db, login, who, body):
    admin=body.action in ("deploy","decline")
    if admin != (body.password is not None) or admin != (body.release is not None):
        raise BackendError("invalid_decision",422)

    async def check():
        row=await get(db,body.request_id)
        if not row or row["owner_id"]!=who["owner_id"]:
            raise BackendError("request_unavailable",404)
        if row["revision"]!=body.revision or (admin and row["release"]!=body.release):
            raise BackendError("extension_changed",409)
        if body.action not in (await view(db,row))["actions"]:
            raise BackendError("extension_forbidden",403)
        if who.get("login"):
            valid=await db.one("""SELECT 1 FROM chat_logins l JOIN clients c USING(owner_id)
              WHERE l.session_hash=? AND l.owner_id=? AND l.expires_at>? AND l.key_hash=c.token_hash""",
              (who["login"],who["owner_id"],time.time()))
        else:
            valid=await db.one("SELECT 1 FROM clients WHERE owner_id=? AND token_hash=?",
                               (who["owner_id"],who["token_hash"]))
        if not valid:
            raise BackendError("invalid_api_key",401)
        return row

    salt=None
    if admin:
        async with db.lock:
            await check()
        salt=await login.verify_password(body.password.get_secret_value())
    async with db.tx():
        row=await check()
        if admin and not await db.one("SELECT 1 FROM web_admin WHERE id=1 AND salt=?",(salt,)):
            raise BackendError("extension_changed",409)
        direct = body.action == "deploy" and json.loads(row["review"] or "{}").get("direct")
        if body.execution_mode is not None and not direct:
            raise BackendError("invalid_decision",422)
        if direct:
            await db.run("INSERT INTO sdk_execution_defaults VALUES(?,?,?)",
                         (row["release"], row["owner_id"], body.execution_mode or "ask"))
        if body.action=="retry_install":
            from .extension_deploy import resume
            if await db.one("""SELECT 1 FROM tool_extension_installs WHERE request_id=?
                    AND state IN ('pending','installed')""",(body.request_id,)):
                raise BackendError("extension_changed",409)
            # Retain historical approval receipts; only release the failed binding.
            await db.run("DELETE FROM tool_extension_installs WHERE request_id=? AND state IN ('rejected','interrupted')",(body.request_id,))
            await db.run("UPDATE extension_workflows SET resume_turn=NULL WHERE request_id=?",(body.request_id,))
            row=await change(db,row,"deployed","owner",detail="사용자가 재시도를 요청했습니다.")
            await resume(db,row)
            return await view(db,await get(db,body.request_id))
        state={"develop":"queued","reject":"rejected","deploy":"approved","decline":"rejected",
               "extend":"queued","cancel":"cancelled","retry":"queued"}[body.action]
        if body.action=="retry":
            await db.run("DELETE FROM extension_drafts WHERE request_id=?",(body.request_id,))
            await db.run("""UPDATE extension_workflows SET repairs=0,elapsed=0,authority=NULL,review=NULL,
                            release=NULL,budget=3600 WHERE request_id=?""",(body.request_id,))
            await db.run("UPDATE tool_extension_requests SET status='pending' WHERE id=?",(body.request_id,))
            row=await get(db,body.request_id)
        if body.action=="extend":
            await db.run("UPDATE extension_workflows SET budget=budget+3600 WHERE request_id=?",(body.request_id,))
        updated=await change(db,row,state,"admin" if admin else "owner",
                             authority=digest(salt.hex()) if admin else None)
        return await view(db,updated)
