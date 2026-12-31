"""A reserved virtual attachment. User-authored HTML never owns this bridge."""

import json
import time
from pathlib import Path

from . import external_jobs as jobs

POSITION = 1000000000
MODES = {"marui-review": "분석", "marui-edit": "수정", "marui-pr": "개발"}
DOCUMENT = Path(__file__).with_name("job_card").joinpath("development.html").read_bytes()


async def attach(db, sid, tid, message):
    row = await db.one(
        """SELECT j.* FROM external_jobs j JOIN external_cards c ON c.job=j.id
        WHERE j.sid=? AND j.origin=?""",
        (sid, tid),
    )
    if not row or not await jobs.valid(db, row):
        return
    message.setdefault("attachments", []).insert(
        0,
        {
            "kind": "file",
            "name": "Marui Developer.marui.json",
            "size": 0,
            "url": f"/v1/sessions/{sid}/turns/{tid}/artifacts/{POSITION}",
            "preview": "interactive",
            "inline": True,
            "preview_has_html": True,
            "preview_width": "wide",
            "external_card": True,
        },
    )


async def lookup(db, owner, sid, tid):
    await jobs.authorize(db, owner, sid)
    job = await db.one(
        """SELECT j.*,c.title FROM external_jobs j JOIN external_cards c ON c.job=j.id
        WHERE j.owner=? AND j.sid=? AND j.origin=?""",
        (owner, sid, tid),
    )
    jobs.check(job and await jobs.valid(db, job), "preview_unavailable", 404)
    return job


async def snapshot(db, job):
    events = await db.all(
        """SELECT attempt,at,event,detail FROM external_events
        WHERE job=? ORDER BY ordinal DESC LIMIT 60""",
        (job["id"],),
    )
    history = []
    for row in reversed(events):
        item = {key: row[key] for key in ("attempt", "at", "event")}
        if row["event"] == "progress":
            progress = json.loads(row["detail"])
            item.update(stage=progress["stage"], message=progress["message"])
        history.append(item)
    start = await db.one(
        "SELECT min(at) AS at FROM external_events WHERE job=? AND attempt=?", (job["id"], job["attempt"])
    )
    return {
        "revision": job["attempt"],
        "state": dict(
            jobs.view(job),
            title=job["title"],
            started=start["at"] or job["created"],
            now=time.time(),
            history=history,
        ),
    }


async def interact(db, owner, sid, tid, error, body=None):
    try:
        async with db.tx():
            job = await lookup(db, owner, sid, tid)
            if body is not None:
                jobs.check(
                    body.state == {"action": "cancel", "job_id": job["id"], "attempt": body.revision},
                    "invalid_card_state",
                    422,
                )
                jobs.check(body.revision == job["attempt"], "stale_attempt")
                await jobs.command(
                    db,
                    owner,
                    sid,
                    tid,
                    jobs.Command(action="cancel", job_id=job["id"], expected_attempt=body.revision),
                )
                return {"revision": body.revision}
            return await snapshot(db, job)
    except jobs.Rejected as exc:
        raise error(exc.code, exc.status) from exc


async def notify(db, job, label, now):
    # Preserve the session notification without appending another transcript row.
    from . import schedules

    cfg = await schedules.config(db, job["owner"])
    if not cfg.notify_requested or schedules.quiet(cfg, now):
        return
    if await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND push=0", (job["sid"],)):
        return
    if await db.one("SELECT 1 FROM android_chat_alerts WHERE turn_id=?", (job["origin"],)):
        return
    row = await db.one(
        "INSERT INTO android_events(session_id,created,turn_id) VALUES(?,?,?) RETURNING id",
        (job["sid"], now, job["origin"]),
    )
    await db.run(
        "INSERT INTO android_chat_alerts(event_id,turn_id,preview) VALUES(?,?,?)",
        (row["id"], job["origin"], "Marui Developer · " + label if cfg.preview else None),
    )
