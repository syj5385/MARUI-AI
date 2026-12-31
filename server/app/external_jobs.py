"""Owner-scoped pull workers. The server never launches commands from task text."""

import asyncio
import json
import logging
import re
import secrets
import time
from typing import Annotated, Literal

from fastapi import Header, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import development_models as dm
from .general_instructions import general_session_message
from .skill_runtime import tool_spec
from .store import digest, encoded, uid

NAME = "external_job"
LEASE = 90
ACTIVE = ("running", "cancel_requested", "publishing")
Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Text = Annotated[str, Field(min_length=1, max_length=8000)]
Attempt = Annotated[int, Field(ge=1, le=1000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


class Registration(Strict):
    worker: Slug
    kinds: list[Slug] = Field(min_length=1, max_length=32)
    link_prefix: str | None = Field(None, max_length=250)

    @field_validator("link_prefix")
    @classmethod
    def valid_prefix(cls, value):
        if value is not None and not re.fullmatch(
            r"https://[A-Za-z0-9.-]+/(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)+", value
        ):
            raise ValueError("Use an HTTPS resource directory")
        return value


class Start(Strict):
    worker: Slug
    kind: Slug
    task: Text


class Submit(Start):
    title: str | None = Field(None, min_length=1, max_length=80)
    session_id: str
    turn_id: str


class Control(Strict):
    session_id: str
    expected_attempt: Attempt


class Lease(Strict):
    attempt: Attempt
    lease: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class Progress(Lease):
    sequence: int = Field(ge=1, le=2000)
    stage: Slug
    message: str = Field(default="", max_length=480)
    irreversible: bool = False


class Completion(Lease):
    status: Literal["completed", "failed", "cancelled", "interrupted", "blocked", "verification_required"]
    verification_reason: str | None = Field(None, min_length=1, max_length=300)
    summary: str = Field(min_length=1, max_length=4000)
    url: str | None = Field(None, max_length=400)


class Command(Strict):
    action: Literal[
        "models", "set_model", "workers", "start", "list", "status", "logs", "cancel", "resume", "diagnose"
    ]
    worker: Slug | None = None
    kind: Slug | None = None
    title: str | None = Field(None, min_length=1, max_length=80)
    task: Text | None = None
    job_id: str | None = None
    turn_id: str | None = None
    expected_attempt: Attempt | None = None
    role: dm.Role | None = None
    model: dm.ModelID | None = None
    effort: dm.Effort | None = None
    revision: str | None = None
    reset: bool = False


SPEC = tool_spec(
    NAME,
    (
        "For development model preferences use models first. Only on explicit request call set_model with "
        "revision and role (analysis, edit, pr, review) plus model and/or effort. Use reset=true with revision "
        "to restore all recommendations or include role for one. Re-read on conflict. Tests use their implementation model. Gateway posts the report under the originating card. verification_required means edited but unverified. Explain verification_reason and resume only on request. "
        "Manage a private chat's external jobs. workers lists connected capabilities. For an explicit "
        "request start once with worker, kind and a sanitized task. Never forward credentials or raw logs. "
        "For marui-review/edit/pr include a concise Korean title. The live development card is automatic. Do not create a second card or poll. "
        "For diagnostics use diagnose with a known turn_id in this chat for status and tool error codes only. "
        "Queued means accepted only. Return the job ID and let Gateway post the result. Use list or "
        "status/logs(job_id) for follow-up. Only on explicit request cancel/resume(job_id,expected_attempt) "
        "from this chat. Do not resume uncertain external writes. Respect approvals. No polling schedules."
    ),
    Command.model_json_schema(),
)


class Rejected(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status


def check(condition, code="external_job_conflict", status=409):
    if not condition:
        raise Rejected(code, status)


# A job never follows a fork, shared chat, deleted turn, cleared context or independent schedule.
SCOPE = """
    SELECT 1 FROM sessions s JOIN turns t USING(session_id)
    JOIN clients c ON c.owner_id=s.owner_id
    WHERE s.session_id=? AND s.owner_id=? AND t.turn_id=? AND c.enabled
      AND NOT s.archived AND NOT s.ephemeral AND NOT t.archived
      AND t.ordinal>=s.context_start AND t.superseded_by_turn_id IS NULL
      AND (t.sender_owner_id IS NULL OR t.sender_owner_id=s.owner_id)
      AND NOT EXISTS (SELECT 1 FROM mobile_sessions ms WHERE ms.session_id=s.session_id)
      AND NOT EXISTS (SELECT 1 FROM friendships f WHERE f.shared_session_id=s.session_id)
      AND NOT EXISTS (SELECT 1 FROM automation_spaces a WHERE a.session_id=s.session_id)
      AND NOT EXISTS (SELECT 1 FROM automation_messages a WHERE a.turn_id=t.turn_id)
"""


async def valid(db, job):
    return await db.one(SCOPE, (job["sid"], job["owner"], job["origin"]))


async def authorize(db, owner, sid=None):
    from . import tool_policy

    cfg = await tool_policy.general_settings(db, owner)
    check(tool_policy.mode(cfg, "gateway." + NAME, "general") != "disabled", "tool_not_allowed", 403)
    if sid is not None:
        check(
            await db.one(
                """SELECT 1 FROM sessions s WHERE s.owner_id=? AND s.session_id=?
            AND NOT s.ephemeral AND NOT s.archived AND NOT EXISTS
            (SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)
            AND NOT EXISTS(SELECT 1 FROM mobile_sessions WHERE session_id=s.session_id)""",
                (owner, sid),
            ),
            "session_not_found",
            404,
        )


async def event(db, job, name, detail=None):
    await db.run(
        "INSERT INTO external_events(job,attempt,at,event,detail) VALUES(?,?,?,?,?)",
        (job["id"], job["attempt"], time.time(), name, detail),
    )


def report_text(job, card, status, result):
    summary, url = result["summary"], result.get("url")
    if status == "verification_required":
        summary = "검증 사유 — " + result["verification_reason"] + "\n\n" + summary
    labels = {
        "completed": "완료",
        "cancelled": "취소 완료",
        "interrupted": "중단",
        "failed": "실패",
        "verification_required": "수정 완료 · 검증 필요",
        "blocked": "확인 필요",
    }
    message = f"**{job['id']} · {labels[status]}** ({job['attempt']}차)\n\n{summary}"
    if url:
        message += f"\n\n[결과 열기]({url})"
    if card:
        title = re.sub(r"[\r\n*\[\]<>]", " ", card["title"])
        message = f"**{title} · {labels[status]}** ({job['attempt']}차)\n\n{summary}"
        if url:
            message += f"\n\n[PR 열기]({url})"
    return message


async def link_report(db, job, tid):
    await db.run(
        "INSERT INTO external_reports(turn_id,job,attempt) VALUES(?,?,?)", (tid, job["id"], job["attempt"])
    )
    await db.run(
        """UPDATE turns SET intent_parent=(
        SELECT coalesce(nullif(intent_parent,''),turn_id) FROM turns WHERE turn_id=? AND session_id=?
    ) WHERE turn_id=? AND session_id=?""",
        (job["origin"], job["sid"], tid, job["sid"]),
    )


async def restore_reports(db):
    # Only exact, unique matches to Gateway-generated automation notes.
    if await db.one("SELECT 1 FROM migration_markers WHERE name='external-reports-v1'"):
        return
    rows = await db.all("""SELECT j.id,j.sid,j.origin,j.kind,c.title,e.attempt,e.at,e.event,e.detail,e.ordinal
        FROM external_cards c JOIN external_jobs j ON j.id=c.job JOIN external_events e ON e.job=j.id
        WHERE e.event IN ('failed','completed','blocked','cancelled','interrupted','verification_required')
        AND NOT EXISTS(SELECT 1 FROM external_reports r WHERE r.job=j.id AND r.attempt=e.attempt)""")
    for job in rows:
        result = json.loads(job["detail"] or "{}")
        if not result.get("reported_in_chat"):
            continue
        # finish() timestamps the note just before inserting the terminal event.
        notes = await db.all(
            """SELECT t.turn_id FROM turns t JOIN automation_messages a ON a.turn_id=t.turn_id
            WHERE t.session_id=? AND t.created_at BETWEEN ? AND ? AND a.kind='message'
            AND t.input='null' AND t.output=? AND t.archived=0
            AND NOT EXISTS(SELECT 1 FROM external_reports r WHERE r.turn_id=t.turn_id)""",
            (job["sid"], job["at"] - 1, job["at"], report_text(job, job, job["event"], result)),
        )
        if len(notes) != 1:
            continue
        tid = notes[0]["turn_id"]
        await link_report(db, job, tid)
        # Only manually verified legacy edits carry this structured reason.
        if (
            job["event"] == "failed"
            and job["kind"] in ("marui-edit", "marui-pr")
            and result.get("verification_reason")
            and not result.get("url")
        ):
            result["summary"] = result["summary"].removeprefix(
                "review required: missing test confirmation\n\n"
            )
            await db.run(
                """UPDATE external_jobs SET status='verification_required',result=?
                WHERE id=? AND attempt=? AND status='failed'""",
                (encoded(result), job["id"], job["attempt"]),
            )
            await db.run(
                """UPDATE external_events SET event='verification_required',detail=?
                WHERE ordinal=?""",
                (encoded(result), job["ordinal"]),
            )
            await db.run(
                "UPDATE turns SET output=? WHERE turn_id=?",
                (report_text(job, job, "verification_required", result), tid),
            )
    await db.run("INSERT INTO migration_markers VALUES('external-reports-v1')")


async def finish(db, job, status, summary, url=None, receipt=None, verification_reason=None):
    from .scheduled_tools import note

    now = time.time()
    card = await db.one("SELECT title FROM external_cards WHERE job=?", (job["id"],))
    accessible = await valid(db, job)
    result = {"summary": summary, "url": url}
    if verification_reason:
        result["verification_reason"] = verification_reason
    if card and accessible:
        result["reported_in_chat"] = True
    await db.run(
        """UPDATE external_jobs SET status=?,result=?,receipt=?,updated=?,deadline=NULL,
        lease_hash=NULL WHERE id=?""",
        (status, encoded(result), receipt, now, job["id"]),
    )
    await event(db, job, status, encoded(result))
    if accessible:
        message = report_text(job, card, status, result)
        tid = await note(db, job["sid"], "message", message, now)
        if card:
            await link_report(db, job, tid)
        await db.run("UPDATE sessions SET updated_at=? WHERE session_id=?", (now, job["sid"]))


async def expire(db):
    for job in await db.all("SELECT * FROM external_jobs WHERE deadline<=? LIMIT 100", (time.time(),)):
        uncertain = job["status"] == "publishing"
        await finish(
            db,
            job,
            "blocked" if uncertain else "interrupted",
            "외부 작업자 응답이 끊겼습니다. 외부 반영 여부를 먼저 확인하세요. 자동으로 재실행하지 않습니다.",
        )


async def sweep(db):
    while True:
        try:
            async with db.tx():
                await expire(db)
        except Exception:
            logging.getLogger(__name__).exception("External job expiry failed")
        await asyncio.sleep(15)


def view(row):
    return dict(
        job_id=row["id"],
        **{
            k: row[k]
            for k in ("worker", "kind", "attempt", "status", "stage", "sequence", "created", "updated")
        },
        result=json.loads(row["result"]) if row["result"] else None,
    )


async def workers(db, owner):
    rows = await db.all(
        """SELECT w.name,w.kinds,w.last_seen FROM external_workers w
        JOIN clients c ON w.owner=c.owner_id AND w.key_hash=c.token_hash
        WHERE w.owner=? AND c.enabled""",
        (owner,),
    )
    return [
        {"worker": w["name"], "kinds": json.loads(w["kinds"]), "last_seen": w["last_seen"]} for w in rows
    ]


async def command(db, owner, sid, origin, cmd):
    await authorize(db, owner, sid)
    action = cmd.action
    if action == "models":
        config = await dm.settings(db, owner)
        check(config, "worker_unavailable", 404)
        return config
    if action == "set_model":
        return await dm.update(
            db, owner, dm.Update.model_validate(cmd.model_dump(include=set(dm.Update.model_fields)))
        )
    if action == "diagnose":
        check(cmd.turn_id and await db.one(SCOPE, (sid, owner, cmd.turn_id)), "turn_not_found", 404)
        info = await db.one(
            "SELECT status,error_status,created_at,completed_at FROM turns WHERE turn_id=?", (cmd.turn_id,)
        )
        jobs = await db.all(
            """SELECT name,status,error FROM tool_jobs WHERE owner_id=? AND session_id=? AND turn_id=?
            ORDER BY created DESC LIMIT 20""",
            (owner, sid, cmd.turn_id),
        )
        for job in jobs:
            value = job.pop("error")
            if value and re.fullmatch("[a-z][a-z0-9_]{1,63}", value):
                job["error_code"] = value
        return dict(info, tools=jobs)
    if action == "workers":
        return {"workers": await workers(db, owner)}
    if action == "start":
        check(origin and await db.one(SCOPE, (sid, owner, origin)), "invalid_origin", 403)
        args = Start.model_validate(cmd.model_dump(include={"worker", "kind", "task"}))
        check(
            any(w["worker"] == args.worker and args.kind in w["kinds"] for w in await workers(db, owner)),
            "worker_unavailable",
            403,
        )
        old = await db.one("SELECT * FROM external_jobs WHERE origin=?", (origin,))
        if old:
            check(all(old[k] == v for k, v in args.model_dump().items()))
            return view(old)
        count = await db.one(
            "SELECT count(*) n FROM external_jobs WHERE owner=? AND status='queued'", (owner,)
        )
        check(count["n"] < 50, "external_queue_full", 429)
        now, jid = time.time(), uid("job")
        await db.run(
            """INSERT INTO external_jobs(id,owner,worker,sid,origin,kind,task,created,updated,status)
            VALUES(?,?,?,?,?,?,?,?,?,'queued')""",
            (jid, owner, args.worker, sid, origin, args.kind, args.task, now, now),
        )
        job = await db.one("SELECT * FROM external_jobs WHERE id=?", (jid,))
        from . import external_card

        if args.kind in external_card.MODES:
            title = cmd.title or ("마루이 개발 작업 · " + external_card.MODES[args.kind])
            await db.run("INSERT INTO external_cards(job,title) VALUES(?,?)", (jid, title))
        await event(db, job, "queued")
        return view(job)
    if action == "list":
        rows = await db.all(
            "SELECT * FROM external_jobs WHERE owner=? AND sid=? ORDER BY created DESC LIMIT 50",
            (owner, sid),
        )
        return {"jobs": [view(j) for j in rows if await valid(db, j)]}
    job = await db.one(
        "SELECT * FROM external_jobs WHERE id=? AND owner=? AND sid=?", (cmd.job_id, owner, sid)
    )
    check(job and await valid(db, job), "job_not_found", 404)
    if action == "logs":
        return {
            "events": await db.all(
                """SELECT attempt,at,event,detail FROM external_events
            WHERE job=? ORDER BY ordinal DESC LIMIT 100""",
                (job["id"],),
            )
        }
    if action == "status":
        return view(job)
    check(job["attempt"] == cmd.expected_attempt, "stale_attempt")
    status = job["status"]
    if action == "cancel":
        if status == "queued":
            await finish(db, job, "cancelled", "실행 전에 취소했습니다.")
        elif status == "running":
            await db.run(
                "UPDATE external_jobs SET status='cancel_requested',updated=? WHERE id=?",
                (time.time(), job["id"]),
            )
            await event(db, job, "cancel_requested")
        else:
            check(status in ("cancelled", "cancel_requested"), "not_cancellable")
    else:
        check(
            status in ("interrupted", "cancelled", "failed", "verification_required")
            and job["attempt"] < 1000,
            "not_resumable",
        )
        check(
            any(
                w["worker"] == job["worker"] and job["kind"] in w["kinds"] for w in await workers(db, owner)
            ),
            "worker_unavailable",
        )
        await db.run(
            """UPDATE external_jobs SET status='queued',attempt=attempt+1,sequence=0,
            stage=NULL,result=NULL,receipt=NULL,updated=? WHERE id=?""",
            (time.time(), job["id"]),
        )
        await event(db, dict(job, attempt=job["attempt"] + 1), "resumed")
    return view(await db.one("SELECT * FROM external_jobs WHERE id=?", (job["id"],)))


async def provision(db, owner, body, token_hash, key_hash):
    """Called under a transaction by the authenticated owner or the host enrollment CLI."""
    await authorize(db, owner)
    check(
        await db.one(
            "SELECT 1 FROM clients WHERE owner_id=? AND enabled AND token_hash=?", (owner, key_hash)
        ),
        "key_changed",
        403,
    )
    success = await db.run(
        """INSERT OR IGNORE INTO external_workers(owner,name,kinds,link_prefix,token_hash,key_hash)
            VALUES(?,?,?,?,?,?)""",
        (owner, body.worker, encoded(body.kinds), body.link_prefix, token_hash, key_hash),
    )
    check(success, "worker_exists")


async def worker_identity(db, auth):
    check(auth and auth.startswith("Bearer ew_") and len(auth) < 100, "invalid_worker", 401)
    row = await db.one(
        """SELECT w.* FROM external_workers w JOIN clients c
        ON w.owner=c.owner_id AND w.key_hash=c.token_hash
        WHERE c.enabled AND w.token_hash=?""",
        (digest(auth[7:]),),
    )
    check(row, "invalid_worker", 401)
    await authorize(db, row["owner"])
    return row


async def claim(db, w):
    now = time.time()
    scope = (w["owner"], w["name"])
    await db.run("UPDATE external_workers SET last_seen=? WHERE owner=? AND name=?", (now, *scope))
    if await db.one(
        "SELECT 1 FROM external_jobs WHERE owner=? AND worker=? AND deadline IS NOT NULL", scope
    ):
        return {"job": None}
    for job in await db.all(
        """SELECT * FROM external_jobs WHERE owner=? AND worker=?
            AND status='queued' ORDER BY updated,id LIMIT 50""",
        scope,
    ):
        if not await valid(db, job) or job["kind"] not in json.loads(w["kinds"]):
            await finish(db, job, "blocked", "원래 대화 또는 실행 권한을 확인할 수 없습니다.")
            continue
        selected = {}
        if w["name"] == dm.WORKER and job["kind"] in dm.KINDS:
            config = await dm.settings(db, w["owner"])
            if config:
                selected = dm.for_job(config, job["kind"])
                if any(not p["supported"] for p in config["profiles"] if p["role"] in selected):
                    await finish(
                        db,
                        job,
                        "failed",
                        "지원되지 않는 개발 모델 설정입니다. 일반 설정에서 모델과 추론 강도를 확인하세요.",
                    )
                    continue
        token = secrets.token_urlsafe(32)
        await db.run(
            """UPDATE external_jobs SET status='running',lease_hash=?,deadline=?,updated=?
            WHERE id=?""",
            (digest(token), now + LEASE, now, job["id"]),
        )
        await event(db, job, "claimed", encoded(selected) if selected else None)
        return {
            "job": {
                "job_id": job["id"],
                "attempt": job["attempt"],
                "kind": job["kind"],
                "task": job["task"],
                "lease": token,
                "lease_seconds": LEASE,
                **(
                    {"supports_verification_required": True}
                    if job["kind"] in ("marui-edit", "marui-pr")
                    else {}
                ),
                **({"profiles": selected} if selected else {}),
            }
        }
    return {"job": None}


async def report(db, w, jid, body):
    job = await db.one(
        "SELECT * FROM external_jobs WHERE id=? AND owner=? AND worker=?", (jid, w["owner"], w["name"])
    )
    check(job, "job_not_found", 404)
    check(body.attempt == job["attempt"], "stale_attempt")
    receipt = digest(
        body.model_dump_json(
            exclude={"verification_reason"} if not getattr(body, "verification_reason", None) else None
        )
    )
    if isinstance(body, Completion) and job["receipt"] == receipt:
        return {"status": job["status"]}
    now = time.time()
    check(
        job["status"] in ACTIVE and job["deadline"] > now and job["lease_hash"] == digest(body.lease),
        "lease_lost",
    )
    check(await valid(db, job), "origin_unavailable", 403)
    cancel = job["status"] == "cancel_requested"
    if isinstance(body, Completion):
        if body.url:
            prefix = w["link_prefix"]
            check(
                body.status == "completed"
                and prefix
                and body.url.startswith(prefix)
                and re.fullmatch(r"[a-zA-Z0-9_-]+", body.url[len(prefix) :]),
                "invalid_result_url",
                422,
            )
        check(
            job["status"] != "publishing" or body.status in ("completed", "blocked"),
            "publication_uncertain",
        )
        reason = body.verification_reason
        if body.status == "verification_required":
            check(
                job["kind"] in ("marui-edit", "marui-pr")
                and not cancel
                and reason
                and re.search("[가-힣]", reason)
                and "\n" not in reason
                and "\r" not in reason,
                "invalid_verification_reason",
                422,
            )
        else:
            check(reason is None, "unexpected_verification_reason", 422)
        await finish(db, job, body.status, body.summary, body.url, receipt, reason)
        return {"status": body.status}
    if isinstance(body, Progress) and not cancel:
        check(body.sequence > job["sequence"], "stale_progress")
        await db.run(
            """UPDATE external_jobs SET sequence=?,stage=?,status=? WHERE id=?""",
            (body.sequence, body.stage, "publishing" if body.irreversible else job["status"], jid),
        )
        await event(
            db,
            job,
            "progress",
            encoded({"stage": body.stage, "message": body.message, "sequence": body.sequence}),
        )
    await db.run("UPDATE external_jobs SET deadline=?,updated=? WHERE id=?", (now + LEASE, now, jid))
    await db.run(
        "UPDATE external_workers SET last_seen=? WHERE owner=? AND name=?", (now, w["owner"], w["name"])
    )
    return {"action": "cancel" if cancel else "continue", "lease_seconds": LEASE}


async def approval_target(db, owner, details):
    row = await db.one(
        """SELECT w.token_hash, w.kinds FROM external_workers w JOIN clients c
           ON w.owner=c.owner_id AND w.key_hash=c.token_hash
           WHERE w.owner=? AND w.name=? AND c.enabled""",
        (owner, details["worker"]),
    )
    check(row and details["kind"] in json.loads(row["kinds"]), "worker_unavailable", 403)
    return row["token_hash"]


async def agent_tool(service, turn, signal, args):
    from . import tool_policy

    db = service.db
    if (
        signal.is_set()
        or turn.get("read_only_plan")
        or turn.get("automation_kind")
        or general_session_message(turn) is None
        or turn.get("ephemeral")
    ):
        return tool_policy.denied()
    try:
        cmd = Command.model_validate(args)
        owner, sid, tid = turn["owner_id"], turn["session_id"], turn["turn_id"]
        if cmd.action == "set_model":
            update = dm.Update.model_validate(cmd.model_dump(include=set(dm.Update.model_fields)))
            async with db.lock:
                await authorize(db, owner, sid)
                current = await dm.settings(db, owner)
                check(current and current["revision"] == update.revision, "development_models_changed")
            details = update.model_dump(exclude={"revision"}, exclude_none=True)
            request = {
                "single_use": True,
                "scheduled_operation": True,
                "title": "개발 작업 모델 설정 변경",
                "details": encoded(details),
            }
            if not await service.approvals.request(
                turn, signal, request, scope="general", tool={"kind": NAME, "rawInput": details}
            ):
                return tool_policy.denied()
        if cmd.action in ("start", "resume"):
            async with db.lock:
                await authorize(db, owner, sid)
                check(
                    await db.one(
                        SCOPE + " AND t.status='running' AND NOT t.cancel_requested", (sid, owner, tid)
                    ),
                    "invalid_origin",
                    403,
                )
                if cmd.action == "start":
                    details = Start.model_validate(
                        cmd.model_dump(include={"worker", "kind", "task"})
                    ).model_dump()
                else:
                    details = await db.one(
                        """SELECT worker,kind,task,origin,sid,owner FROM external_jobs
                        WHERE owner=? AND sid=? AND id=? AND attempt=?""",
                        (owner, sid, cmd.job_id, cmd.expected_attempt),
                    )
                    check(details and await valid(db, details), "job_not_found", 404)
                    details = {key: details[key] for key in ("worker", "kind", "task")}
                binding = await approval_target(db, owner, details)
            requested = {
                "scheduled_operation": True,
                "single_use": True,
                "title": "외부 작업 실행" if cmd.action == "start" else "외부 작업 재개",
                "details": encoded(details),
            }
            if not await service.approvals.request(
                turn, signal, requested, scope="general", tool={"kind": NAME, "rawInput": details}
            ):
                return tool_policy.denied()
        async with db.tx():
            check(
                not signal.is_set()
                and await db.one(
                    SCOPE + " AND t.status='running' AND NOT t.cancel_requested", (sid, owner, tid)
                ),
                "invalid_origin",
                403,
            )
            if cmd.action in ("start", "resume"):
                check(binding == await approval_target(db, owner, details), "worker_changed")
            result = await command(db, owner, sid, tid, cmd)
        return True, encoded(result)
    except ValidationError:
        return tool_policy.denied("invalid_external_job")
    except Rejected as exc:
        return tool_policy.denied(exc.code)


def routes(app, service, owner_dep, error):
    db = service.db
    base = "/v1/external-jobs"
    worker = "/v1/workers"

    async def execute(fn, *args, **kw):
        try:
            async with db.tx():
                return await fn(db, *args, **kw)
        except Rejected as exc:
            raise error(exc.code, exc.status) from exc

    async def register(db, who, body):
        token = "ew_" + secrets.token_urlsafe(32)
        await provision(db, who["owner_id"], body, digest(token), who["token_hash"])
        return {"worker": body.worker, "token": token}

    @app.post(worker, status_code=201)
    async def enroll_external_worker(body: Registration, response: Response, who=owner_dep):
        response.headers["Cache-Control"] = "no-store"
        return await execute(register, who, body)

    @app.get(worker)
    async def list_external_workers(who=owner_dep):
        return {"workers": await execute(workers, who["owner_id"])}

    async def revoke(db, owner, name):
        for job in await db.all(
            """SELECT * FROM external_jobs WHERE owner=? AND worker=?
            AND (deadline IS NOT NULL OR status='queued')""",
            (owner, name),
        ):
            await finish(db, job, "blocked", "작업자 연결이 해제되었습니다. 외부 실행 결과를 확인하세요.")
        check(
            await db.run("DELETE FROM external_workers WHERE owner=? AND name=?", (owner, name)),
            "worker_not_found",
            404,
        )
        return {"revoked": True}

    @app.delete(worker + "/{name}")
    async def revoke_external_worker(name: Slug, who=owner_dep):
        return await execute(revoke, who["owner_id"], name)

    @app.post(base, status_code=201)
    async def submit_external_job(body: Submit, who=owner_dep):
        return await execute(
            command,
            who["owner_id"],
            body.session_id,
            body.turn_id,
            Command(action="start", worker=body.worker, kind=body.kind, task=body.task, title=body.title),
        )

    @app.get(base)
    async def list_external_jobs(session_id: str, who=owner_dep):
        return await execute(command, who["owner_id"], session_id, None, Command(action="list"))

    @app.get(base + "/{jid}")
    async def get_external_job(jid: str, session_id: str, who=owner_dep):
        return await execute(
            command, who["owner_id"], session_id, None, Command(action="status", job_id=jid)
        )

    @app.get(base + "/{jid}/logs")
    async def external_logs(jid: str, session_id: str, who=owner_dep):
        return await execute(command, who["owner_id"], session_id, None, Command(action="logs", job_id=jid))

    @app.post(base + "/{jid}/{action}")
    async def control_external_job(
        jid: str, action: Literal["cancel", "resume"], body: Control, who=owner_dep
    ):
        return await execute(
            command,
            who["owner_id"],
            body.session_id,
            None,
            Command(action=action, job_id=jid, expected_attempt=body.expected_attempt),
        )

    @app.get(dm.PATH)
    async def get_development_models(who=owner_dep):
        return await execute(dm.settings, who["owner_id"]) or {}

    @app.put(dm.PATH)
    async def set_development_models(body: dm.Update, who=owner_dep):
        return await execute(dm.update, who["owner_id"], body)

    async def process(db, auth, jid=None, body=None):
        identity = await worker_identity(db, auth)
        if jid is not None:
            return await report(db, identity, jid, body)
        if body is not None:
            await dm.advertise(db, identity, body.development)
        result = await claim(db, identity)
        if body is not None:
            result["development"] = await dm.settings(db, identity["owner"])
        return result

    @app.post(worker + "/claim")
    async def claim_external_job(
        response: Response, body: dm.Advertise | None = None, authorization: str = Header("")
    ):
        response.headers["Cache-Control"] = "no-store"
        return await execute(process, authorization, body=body)

    @app.post(worker + "/jobs/{jid}/heartbeat")
    async def heartbeat_external_job(jid: str, body: Lease, authorization: str = Header("")):
        return await execute(process, authorization, jid, body)

    @app.post(worker + "/jobs/{jid}/progress")
    async def progress_external_job(jid: str, body: Progress, authorization: str = Header("")):
        return await execute(process, authorization, jid, body)

    @app.post(worker + "/jobs/{jid}/complete")
    async def complete_external_job(jid: str, body: Completion, authorization: str = Header("")):
        return await execute(process, authorization, jid, body)
