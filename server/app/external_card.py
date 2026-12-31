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
    reports = await db.all(
        """SELECT t.output FROM external_reports r JOIN turns t ON t.turn_id=r.turn_id
        WHERE r.job=? AND t.session_id=? AND NOT t.archived AND t.superseded_by_turn_id IS NULL
        ORDER BY r.attempt""",
        (job["id"], job["sid"]),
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
            report="\n\n---\n\n".join(row["output"] for row in reports),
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
