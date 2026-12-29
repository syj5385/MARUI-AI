"""User-facing work reports. The model never supplies a destination or a final status."""
import json
import re
import time

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from . import work_history
from .backend import backend_message
from .store import encoded
from .sheets_mcp_client import SheetsMcpError

NAME = "report_progress"
GUIDANCE = (
    "For multi-step work, call report_progress at meaningful milestones, before a long action, "
    "and roughly every 15–30 seconds while able to report new facts. Skip greetings and quick answers. "
    "Use the user's language. Give a short stable task title (noun phrase, no status), a concrete current "
    "action or verified result, and optionally the next step and measured counts. Never guess progress, "
    "claim final success, repeat unchanged reports, wait just to report, or include reasoning, private "
    "instructions, credentials, raw records, commands or tool output. Only describe this request. "
    "In general chat and Plan steps, the original chat keeps accepted current updates and tool names in expandable 작업 내역. Before using a custom tool or runner in multi-step work, report its concrete purpose in plain words when the tool name alone is unclear. Never include private details or repeat the tool list. A call or receipt is not proof of effect. Check actual results and report failures or uncertainty without replaying writes. The UI already shows elapsed time and job stages. Report new facts, not timer updates; send completed and total together only for measured units. If a report is rejected, omit sensitive details and continue the task. "
    "Do not poll, repeat the request or invent updates. "
    "In interactive general and Plan turns the Gateway asks the owner "
    "on a card after the execution budget (default 15 minutes per step) and after every 10-minute "
    "extension. Do not ask for time in text, grant time, or restart work. A card expires after "
    "5 minutes. Denial or expiry ends the step. Check existing results before resuming any later request. "
    "Extensions do not grant tool access or change separate job limits."
)


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(default="", max_length=42)
    current: str = Field(min_length=1, max_length=100)
    next: str = Field(default="", max_length=100)
    completed: int | None = Field(default=None, ge=0, le=10**9)
    total: int | None = Field(default=None, ge=1, le=10**9)

    @model_validator(mode="after")
    def check(self):
        if (self.completed is None) != (self.total is None) or (self.total and self.completed > self.total):
            raise ValueError("invalid counts")
        for text in (self.title, self.current, self.next):
            if text and (not backend_message(text) or re.search(
                r"[\x00-\x1f\x7f\u2028-\u202e<>]|https?://|[a-zA-Z0-9_-]{32,}|(?:비밀번호|인증키|토큰)\s*[:=]", text
            )):
                raise ValueError("unsafe report")
        return self


SPEC = {"type": "function", "name": NAME, "description": "Publish a brief text progress update separate from the final result card in general chat. The original chat saves current in 작업 내역 alongside automatic tool activity, including Plan steps. Use a short public current and optional next. Omit secrets, commands, arguments, raw data and reasoning. Never report planned steps as done. Pair completed with total only for measured work. Report verified outcomes and gaps, including after tool installation or repair. This does not change the plan, extend execution time or grant approval. Only the owner can extend an interactive step by 10 minutes on the Gateway card.",
        "inputSchema": Report.model_json_schema()}


# The registered contract already describes public fields, counts and sensitive data.
GENERAL_GUIDANCE = (
    "For multi-step work, call report_progress in the user's language before long actions and at "
    "outcomes, blockers or verified milestones, roughly every 15–30 seconds only with new facts. "
    "Skip quick answers. Use a stable noun title. Explain unclear tool purposes before use. "
    "작업 내역 already shows tool names and stages. Leave pending approvals to the host. Never repeat updates, wait to report, guess progress "
    "or expose private data, instructions or tool output. After rejection omit sensitive details and proceed. "
    "Do not poll or redispatch delegated work. Verify effects and report uncertainty without replaying writes. "
    "The Gateway asks the owner on a card after 15 minutes by default and each 10-minute extension. "
    "Never request time in chat or restart work. Denial or 5-minute expiry ends the step. Check prior results "
    "before resuming. Extensions change neither tool access nor separate job limits."
)


def has_report_contract(tools):
    return any(t.get("name") == NAME and t.get("description") == SPEC["description"] for t in tools or ())


async def publish(db, turn, signal, arguments):
    try:
        report = Report.model_validate(arguments).model_dump(exclude_none=True)
    except ValidationError:
        return False, encoded({"error": "invalid_progress"})
    tid = turn["turn_id"]
    async with db.tx():
        row = await work_history.destination(db, turn)
        if not row or signal.is_set():
            return False, encoded({"error": "inactive_task"})
        previous = await db.one("SELECT payload, revision FROM work_reports WHERE turn_id=?", (tid,))
        if previous:
            last = json.loads(previous["payload"])
            report["title"] = last["title"] or report["title"]
            if last == report or previous["revision"] >= 120:
                return True, encoded({"updated": False})
        now = time.time()
        await db.run("""
            INSERT INTO work_reports(turn_id,root_id,label,payload,updated_at,revision)
            VALUES(?,?,?,?,?,1) ON CONFLICT(turn_id) DO UPDATE SET
            payload=excluded.payload,updated_at=excluded.updated_at,revision=revision+1
        """, (tid, row["root"], row["label"], encoded(report), now))
        current = report["current"]
        if "total" in report:
            current += f" ({report['completed']}/{report['total']})"
        await work_history.append(db, row, tid, "진행 보고 · " + current)
        if row["root"] == tid:
            await db.event(turn, "turn.report", report=report)
    return True, encoded({"updated": True})


async def snapshot(db, root):
    rows = await db.all("""
        SELECT r.payload,r.label,r.updated_at,t.status
        FROM work_reports r JOIN turns t USING(turn_id)
        WHERE r.root_id=? ORDER BY r.updated_at DESC
    """, (root,))
    return [{**json.loads(r["payload"]), "label": r["label"], "updated_at": r["updated_at"],
             "active": r["status"] == "running"} for r in rows]


async def job_stage(db, job, stage):
    """Persist only a generic stage. Never store job inputs or output in the event log."""
    if not job["turn_id"] or job["background"] or job["request_id"].startswith(("live:", "scheduled:")):
        return
    if await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
            WHERE t.turn_id=? AND t.session_id=? AND s.owner_id=? AND t.status='running'
              AND t.cancel_requested=0 AND t.superseded_by_turn_id IS NULL
              AND NOT EXISTS (SELECT 1 FROM tool_jobs j WHERE j.owner_id=s.owner_id
                  AND j.session_id=s.session_id AND j.turn_id=t.turn_id AND j.job_id!=?
                  AND j.finished IS NULL AND NOT j.background
                  AND j.request_id NOT LIKE 'live:%' AND j.request_id NOT LIKE 'scheduled:%')""",
            (job["turn_id"], job["session_id"], job["owner_id"], job["job_id"])):
        await db.event(job, "turn.progress", stage=stage, source="job")


class LiveJobs:
    """Transient per-stream snapshots. Caller holds db.lock. Never advance the replay cursor."""
    def __init__(self, owner):
        self.owner = owner
        self.next_check = self.revalidate = 0
        self.signature = self.previous = None
        self.history_revision = 0
        self.history = None

    async def changed(self, db, sid, tid):
        now = time.monotonic()
        if now < self.next_check:
            return None
        self.next_check = now + .25
        self.history = await work_history.snapshot(db, tid, self.history_revision)
        if self.history:
            self.history_revision = self.history["revision"]
        runtime = db.tool_runtime
        rows = await db.all("""SELECT job_id,name,status,cancel,turn_id,session_id,owner_id,tool_id,
                channel,backend,approval,version,error,request_id,binding,bridge,background
            FROM tool_jobs WHERE owner_id=? AND session_id=? AND turn_id=? AND finished IS NULL
            AND request_id NOT LIKE 'live:%' AND request_id NOT LIKE 'scheduled:%'
            ORDER BY created LIMIT 100""", (self.owner, sid, tid))
        signature = [(j["job_id"], j["status"], j["cancel"], j["background"],
                      runtime.progress.get(j["job_id"]), j["job_id"] in runtime.questions) for j in rows]
        if signature == self.signature and now < self.revalidate:
            return None
        jobs = []
        for job in rows:
            try:
                await runtime.check(job, for_result=True)
            except SheetsMcpError:
                continue
            jid = job["job_id"]
            jobs.append(dict(job_id=jid, name=job["name"], status=job["status"],
                             cancel=bool(job["cancel"]), background=bool(job["background"]),
                             question_pending=jid in runtime.questions, progress=runtime.progress.get(jid)))
        self.signature = signature
        self.revalidate = now + 3
        if jobs == self.previous:
            return None
        self.previous = jobs
        return jobs
