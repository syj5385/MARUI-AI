"""Android inbox. FCM carries only an opaque installation ID and a wake-up signal."""
import asyncio
import logging
import os
import re
import time
from typing import Literal

import aiohttp
from pydantic import BaseModel, Field

from .store import digest

log = logging.getLogger(__name__)
BASE = "/v1/sessions/automation/android"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
SCHEMA = """
CREATE TABLE IF NOT EXISTS android_devices (
    installation TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    key_hash TEXT NOT NULL, token_id TEXT UNIQUE NOT NULL, token BLOB NOT NULL,
    cursor INTEGER NOT NULL, updated REAL NOT NULL, retry REAL DEFAULT 0, attempts INTEGER DEFAULT 0
);
CREATE TRIGGER IF NOT EXISTS android_key_change AFTER UPDATE OF token_hash,enabled ON clients
WHEN NEW.token_hash<>OLD.token_hash OR NOT NEW.enabled BEGIN
    DELETE FROM android_devices WHERE owner_id=OLD.owner_id;
END;
CREATE TABLE IF NOT EXISTS android_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    created REAL NOT NULL,
    notice INTEGER UNIQUE REFERENCES notification_events(id) ON DELETE CASCADE,
    job TEXT UNIQUE REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
    approval TEXT UNIQUE, turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS android_by_session ON android_events(session_id,id);
CREATE TABLE IF NOT EXISTS android_job_alerts (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
    turn_id TEXT UNIQUE NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    preview TEXT
);
CREATE TABLE IF NOT EXISTS schedule_alerts (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL, custom INTEGER NOT NULL DEFAULT 0, preview TEXT
);
CREATE TABLE IF NOT EXISTS android_chat_alerts (
    event_id INTEGER PRIMARY KEY REFERENCES android_events(id) ON DELETE CASCADE,
    turn_id TEXT UNIQUE NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    preview TEXT
);
CREATE TABLE IF NOT EXISTS android_shared_alerts (
    event_id INTEGER PRIMARY KEY REFERENCES android_events(id) ON DELETE CASCADE,
    recipient_owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    sender_name TEXT NOT NULL,
    preview TEXT
);
CREATE INDEX IF NOT EXISTS android_shared_by_recipient ON android_shared_alerts(recipient_owner_id,event_id);
CREATE TRIGGER IF NOT EXISTS android_notice AFTER INSERT ON notification_events BEGIN
    INSERT INTO android_events(session_id,created,notice,turn_id)
    SELECT session_id,NEW.created,NEW.id,NEW.turn_id FROM turns WHERE turn_id=NEW.turn_id;
END;
CREATE TRIGGER IF NOT EXISTS android_job AFTER UPDATE OF finished ON tool_jobs
WHEN OLD.finished IS NULL AND NEW.finished IS NOT NULL AND NEW.request_id NOT LIKE 'scheduled:%'
    AND NEW.request_id NOT LIKE 'live:%'
    AND NOT EXISTS (SELECT 1 FROM automation_messages WHERE turn_id=NEW.turn_id)
BEGIN
    INSERT INTO android_events(session_id,created,job,turn_id)
    VALUES(NEW.session_id,NEW.finished,NEW.job_id,NEW.turn_id);
END;
"""


class Device(BaseModel):
    installation: str = Field(pattern=r"^[a-f0-9]{32}$")


class Registration(Device):
    token: str = Field(pattern=r"^[a-zA-Z0-9_:.-]{20,4096}$")
    project: str = Field(pattern=r"^[a-z0-9-]{1,63}$")
    package: Literal["kr.marui.chat.nativeapp", "local.llmgateway.marui"]


class Sender:
    def __init__(self):
        self.credentials = None
        self.lock = asyncio.Lock()
        self.path = os.getenv("MARUI_FCM_CREDENTIALS")

    def load(self):
        from google.oauth2.service_account import Credentials
        from google.auth.transport.requests import Request
        if self.credentials is None:
            credentials = Credentials.from_service_account_file(
                self.path, scopes=[SCOPE])
            if not re.fullmatch("[a-z0-9-]{1,63}", credentials.project_id or ""):
                raise ValueError("Invalid project")
            self.credentials = credentials
        if not self.credentials.valid:
            request = Request()
            try:
                self.credentials.refresh(lambda **kw: request(**{**kw, "timeout": 8}))
            finally:
                request.session.close()
        return self.credentials.project_id, self.credentials.token

    async def send(self, token, installation, kind, project=None, package=None):
        if not self.path:
            return "unconfigured"
        try:
            async with self.lock:
                actual, access = await asyncio.to_thread(self.load)
            if project and project != actual:
                return "project_mismatch"
            message = {"token": token, "data": {"installation": installation, "kind": kind},
                       "android": {"priority": "HIGH", "ttl": "60s" if kind == "test" else "3600s"}}
            if package:
                message["android"]["restricted_package_name"] = package
            url = f"https://fcm.googleapis.com/v1/projects/{actual}/messages:send"
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as client:
                async with client.post(url, headers={"Authorization": "Bearer " + access},
                        json={"message": message, "validate_only": kind == "validate"},
                        allow_redirects=False) as response:
                    if response.status == 200:
                        return "accepted"
                    details = (await response.json()).get("error", {}).get("details", [])
                    if any(d.get("errorCode") == "UNREGISTERED" for d in details):
                        return "unregistered"
                    log.warning("FCM request declined (%s)", response.status)
        except Exception as exc:
            log.warning("FCM unavailable (%s)", type(exc).__name__)
        return "unavailable"


async def enqueue_shared_alert(db, session_id: str, turn_id: str, recipient_owner_id: str, sender_name: str, preview_text: str):
    preview = (preview_text or "").strip()[:120]
    row = await db.one(
        "INSERT INTO android_events(session_id,created,turn_id) VALUES(?,?,?) RETURNING id",
        (session_id, time.time(), turn_id),
    )
    await db.run(
        "INSERT INTO android_shared_alerts(event_id,recipient_owner_id,sender_name,preview) VALUES(?,?,?,?)",
        (row["id"], recipient_owner_id, sender_name, preview),
    )


async def latest(db, owner):
    return (await db.one("""SELECT COALESCE(MAX(e.id),0) AS id FROM android_events e
        JOIN sessions s USING(session_id)
        LEFT JOIN android_shared_alerts sa ON sa.event_id=e.id
        WHERE (s.owner_id=? AND sa.event_id IS NULL) OR sa.recipient_owner_id=?""", (owner, owner)))["id"]


async def page(service, owner, after):
    """Called under the DB lock by both the dispatcher and authenticated readers."""
    from .schedules import config, quiet
    from .scheduled_tools import can_notify
    db = service.db
    if after is None:
        return {"cursor": await latest(db, owner), "data": []}
    cfg = await config(db, owner)
    now = time.time()
    rows = await db.all("""SELECT e.*,s.status,s.ephemeral,COALESCE(sn.push,1) AND COALESCE(src.push,1) AS allowed,
        n.failed,a.kind,a.seen,CASE WHEN ? THEN substr(t.output,1,120) END AS preview,
        pref.enabled AS requested,pref.custom,pref.preview AS requested_preview,
        alert.event_id AS chat_alert,alert.preview AS chat_preview,
        sa.event_id AS shared_alert,sa.sender_name AS shared_sender,sa.preview AS shared_preview,
        ja.job_id AS requested_job,ja.preview AS job_preview,
        j.status AS job_status,neg.job_id AS negative
        FROM android_events e JOIN sessions s USING(session_id)
        LEFT JOIN session_notifications sn ON sn.session_id=e.session_id
        LEFT JOIN notification_events n ON n.id=e.notice
        LEFT JOIN automation_messages a ON a.turn_id=n.turn_id
        LEFT JOIN turns t ON t.turn_id=n.turn_id
        LEFT JOIN schedule_results r ON r.turn_id=n.turn_id
        LEFT JOIN session_notifications src ON src.session_id=r.source_session_id
        LEFT JOIN schedule_alerts pref ON pref.turn_id=n.turn_id
        LEFT JOIN android_chat_alerts alert ON alert.event_id=e.id
        LEFT JOIN android_shared_alerts sa ON sa.event_id=e.id
        LEFT JOIN android_job_alerts ja ON ja.job_id=e.job
        LEFT JOIN tool_jobs j ON j.job_id=e.job
        LEFT JOIN skill_negative_results neg ON neg.job_id=j.job_id
        WHERE ((s.owner_id=? AND sa.event_id IS NULL) OR sa.recipient_owner_id=?) AND e.id>?
        AND NOT EXISTS (SELECT 1 FROM mobile_sessions ms WHERE ms.session_id=s.session_id)
        ORDER BY e.id LIMIT 50""", (cfg.preview, owner, owner, after))
    data = []
    for r in rows:
        if not r["allowed"] or r["ephemeral"] or r["status"] in ("closed","unavailable") or r["created"] < now-3600:
            continue
        kind = r["kind"] or ""
        if (quiet(cfg, now) or quiet(cfg, r["created"])) and (not cfg.exception or not r["notice"] or kind == "proactive"):
            continue
        failed = r["failed"]
        if r["shared_alert"]:
            if not cfg.notify_shared:
                continue
            sender_name = r["shared_sender"] or "친구"
            text = f"{sender_name}: {r['shared_preview']}" if (cfg.preview and r["shared_preview"]) else f"{sender_name}님이 새 메시지를 보냈습니다."
        elif r["chat_alert"]:
            if not cfg.notify_requested:
                continue
            text = (cfg.preview and r["chat_preview"]) or "AI 알림이 도착했습니다."
        elif r["approval"]:
            item = service.approvals.pending.get((r["turn_id"], r["approval"]))
            if not cfg.notify_approval or not item or item[0].done():
                continue
            text = "대화에서 승인 요청을 확인하세요."
        elif r["job"]:
            if not (cfg.notify_requested if r["requested_job"] else cfg.notify_direct):
                continue
            failed = r["job_status"] != "completed" or bool(r["negative"])
            text = {"cancelled":"도구 실행이 취소되었습니다.", "timed_out":"도구 실행 시간이 초과되었습니다.",
                    "unknown":"도구 실행 결과를 확인할 수 없습니다."}.get(
                        r["job_status"], "도구 실행에 문제가 있습니다." if failed else "도구 실행이 끝났습니다.")
            if r["requested_job"] and not failed and cfg.preview and r["job_preview"]:
                text = r["job_preview"]
        else:
            if cfg.skip_open and r["seen"]:
                continue
            if kind.startswith("tool_") and not await can_notify(db,owner,r["turn_id"],r["session_id"]):
                continue
            if r["requested"] is not None:
                enabled, text = cfg.notify_requested and r["requested"], "예약 결과가 도착했습니다."
            elif kind == "proactive":
                enabled, text = cfg.notify_ai, "새 AI 메시지가 도착했습니다."
            elif kind.startswith("tool_"):
                enabled, text = cfg.notify_tool, "예약 도구 실행 결과를 확인하세요."
            else:
                enabled, text = cfg.notify_schedule, "일정 또는 예약 알림이 도착했습니다."
            if not enabled:
                continue
            if r["custom"] and not failed:
                text = (cfg.preview and r["requested_preview"]) or text
            else:
                text = r["preview"] or ("예약 실행 실패" if failed else text)
        if failed and not cfg.failure:
            continue
        data.append({"id": str(r["id"]), "session": r["session_id"], "body": text, "sound": cfg.sound,
                     **({"result":r["turn_id"]} if kind in ("schedule_result","schedule_failure","tool_result","tool_failure") else {})})
    return {"cursor": rows[-1]["id"] if rows else after, "data": data, "more": len(rows)==50}


async def dispatch(service, sender):
    """Each installation advances independently, only on accepted or filtered pages."""
    if not sender.path:
        return
    db = service.db
    async with db.lock:
        devices = await db.all("""SELECT d.* FROM android_devices d JOIN clients c USING(owner_id)
            WHERE c.enabled AND d.key_hash=c.token_hash AND d.retry<=? AND EXISTS (
                SELECT 1 FROM android_events e JOIN sessions s USING(session_id)
                LEFT JOIN android_shared_alerts sa ON sa.event_id=e.id
                WHERE ((s.owner_id=d.owner_id AND sa.event_id IS NULL) OR sa.recipient_owner_id=d.owner_id)
                  AND e.id>d.cursor) ORDER BY d.retry LIMIT 32""", (time.time(),))

    async def deliver(device):
        async with db.lock:
            result = await page(service, device["owner_id"], device["cursor"])
        outcome = "accepted"
        if result["data"]:
            async with db.lock:
                if not await db.one("SELECT 1 FROM android_devices WHERE installation=? AND updated=?",
                                    (device["installation"],device["updated"])):
                    return
            token = db.key_cipher.decrypt(device["token"]).decode()
            outcome = await sender.send(token, device["installation"], "sync")
        match = (device["installation"], device["updated"])
        async with db.tx():
            if outcome == "unregistered":
                await db.run("DELETE FROM android_devices WHERE installation=? AND updated=?", match)
            elif outcome == "accepted":
                await db.run("""UPDATE android_devices SET cursor=?,attempts=0,retry=0
                    WHERE installation=? AND updated=?""", (result["cursor"], *match))
            else:
                retry = time.time() + min(600, 10 * 2**min(device["attempts"],6))
                await db.run("""UPDATE android_devices SET attempts=attempts+1,retry=?
                    WHERE installation=? AND updated=?""", (retry, *match))
    await asyncio.gather(*(deliver(device) for device in devices))


def routes(app, service, owner_dependency, error):
    db = service.db
    sender = service.android_sender = Sender()

    def authorize(who):
        if not who.get("token_hash"):
            raise error("invalid_api_key", 401)
        return who["owner_id"]

    @app.get(BASE + "/notifications")
    async def inbox(after: int | None = None, who=owner_dependency):
        owner = authorize(who)
        if after is not None and not 0 <= after < 2**63:
            raise error("invalid_cursor", 422)
        async with db.lock:
            return await page(service, owner, after)

    @app.put(BASE + "/device")
    async def register(body: Registration, who=owner_dependency):
        owner = authorize(who)
        status = await sender.send(body.token, body.installation, "validate", body.project, body.package)
        if status != "accepted":
            return {"status": status}
        async with db.tx():
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled AND token_hash=?",
                                (owner, who["token_hash"])):
                raise error("invalid_api_key", 401)
            if await db.one("SELECT 1 FROM android_devices WHERE installation=? AND owner_id<>?",
                            (body.installation, owner)):
                raise error("device_conflict", 409)
            if await db.one("SELECT 1 FROM android_devices WHERE owner_id=? AND installation<>? LIMIT 1 OFFSET 31",
                            (owner, body.installation)):
                raise error("too_many_devices", 409)
            cursor = await latest(db, owner)
            await db.run("""INSERT OR REPLACE INTO android_devices
                (installation,owner_id,key_hash,token_id,token,cursor,updated) VALUES(?,?,?,?,?,?,?)""",
                (body.installation,owner,who["token_hash"],digest(body.token),
                 db.key_cipher.encrypt(body.token.encode()),cursor,time.time()))
        return {"status":"registered", "cursor":cursor}

    @app.post(BASE + "/disable")
    async def disable(body: Device, who=owner_dependency):
        async with db.tx():
            await db.run("DELETE FROM android_devices WHERE installation=? AND owner_id=?",
                         (body.installation,authorize(who)))
        return {"ok":True}

    @app.post(BASE + "/test")
    async def test_device(body: Device, who=owner_dependency):
        owner = authorize(who)
        async with db.lock:
            row = await db.one("SELECT token FROM android_devices WHERE installation=? AND owner_id=? AND key_hash=?",
                               (body.installation,owner,who["token_hash"]))
        if not row:
            return {"status":"not_registered"}
        return {"status":await sender.send(db.key_cipher.decrypt(row["token"]).decode(),body.installation,"test")}
