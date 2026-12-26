import base64
import json
import os
import re
import time

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush_async
from .store import encoded
from .schedules import config, quiet
from .scheduled_tools import can_notify


async def identity(db):
    row = await db.one("SELECT pem FROM web_push_key WHERE id=1")
    if row:
        return Vapid.from_pem(row["pem"])
    key = Vapid()
    key.generate_keys()
    await db.run("INSERT INTO web_push_key VALUES(1,?)", (key.private_pem(),))
    return key


async def public_key(db):
    key = await identity(db)
    raw = key.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def valid_device(data):
    return (isinstance(data.get("endpoint"), str) and re.fullmatch(
        r"https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|web\.push\.apple\.com|"
        r"[a-z0-9.-]+\.notify\.windows\.com)/[A-Za-z0-9_:.%?=/&+-]{1,2048}", data["endpoint"])
        and isinstance(data.get("keys"), dict) and all(isinstance(data["keys"].get(k), str)
        and re.fullmatch(r"[\w=-]{16,150}", data["keys"][k]) for k in ("p256dh", "auth")))


def notification_body(cfg, output, failed):
    fallback = "예약 실행 실패" if failed else "새 메시지가 도착했습니다."
    return (output or fallback)[:120] if cfg.preview else fallback


async def native_notifications(db, owner, after):
    # Independent device cursors: polling never consumes another phone's notification.
    async with db.lock:
        latest = (await db.one("""SELECT COALESCE(MAX(n.id),0) AS id FROM notification_events n
            JOIN turns t USING(turn_id) JOIN sessions s USING(session_id) WHERE s.owner_id=?""", (owner,)))["id"]
        if after is None or after >= latest:
            return {"cursor": latest, "data": []}
        cfg = await config(db, owner)
        now = time.time()
        rows = await db.all("""SELECT n.id,t.session_id,t.turn_id,n.failed,a.kind,pref.enabled AS requested,
            CASE WHEN ? THEN substr(t.output,1,120) END AS preview
            FROM notification_events n JOIN automation_messages a USING(turn_id)
            LEFT JOIN schedule_alerts pref USING(turn_id)
            JOIN turns t USING(turn_id) JOIN sessions s USING(session_id)
            LEFT JOIN session_notifications sn ON sn.session_id=t.session_id
            LEFT JOIN schedule_results sr ON sr.turn_id=t.turn_id AND a.kind IN ('schedule_result','schedule_failure','tool_result','tool_failure')
            LEFT JOIN session_notifications src ON src.session_id=sr.source_session_id
            WHERE s.owner_id=? AND n.id>? AND n.created>? AND COALESCE(sn.push,1)=1 AND COALESCE(src.push,1)=1
            AND (NOT ? OR a.seen=0) AND (? OR n.failed=0)
            ORDER BY n.id LIMIT 50""", (cfg.preview, owner, after, now-3600, cfg.skip_open, cfg.failure))
        return {"cursor": rows[-1]["id"] if len(rows) == 50 else latest, "data": [
            {"id": r["turn_id"], "session": r["session_id"], "sound": cfg.sound,
             "body": notification_body(cfg, r["preview"], r["failed"]),
             **({"result":r["turn_id"]} if r["kind"] in ("schedule_result","schedule_failure","tool_result","tool_failure") else {})}
            for r in rows if (r["requested"] is None or (r["requested"] and cfg.notify_requested))
            and (not quiet(cfg, now) or (cfg.exception and r["kind"] != "proactive"))
            and (r["kind"] not in ("tool_result","tool_approval","tool_failure","tool_pause") or
                 await can_notify(db,owner,r["turn_id"],r["session_id"]))]}


async def send_pending(db):
    now = time.time()
    async with db.tx():
        messages = await db.all("""SELECT a.*,t.output,t.status,s.owner_id,t.session_id,j.status AS service_status
            FROM automation_messages a JOIN turns t USING(turn_id) JOIN sessions s USING(session_id)
            JOIN clients c USING(owner_id) LEFT JOIN service_tasks j ON j.source_turn_id=t.turn_id
            WHERE a.pushed=0 AND a.ready<=? AND c.enabled=1 LIMIT 50""", (now - 6,))
    for msg in messages:
        owner = msg["owner_id"]
        async with db.tx():
            await db.run("UPDATE automation_messages SET pushed=1 WHERE turn_id=?", (msg["turn_id"],))
            choice = await db.one("SELECT enabled FROM schedule_alerts WHERE turn_id=?", (msg["turn_id"],))
            if choice and not choice["enabled"]:
                continue
            cfg = await config(db, owner)
            if msg["kind"] in ("tool_result","tool_approval","tool_failure","tool_pause") and not await can_notify(
                    db,owner,msg["turn_id"],msg["session_id"]):
                continue
            failed = msg["kind"] in ("tool_failure","tool_pause","schedule_failure") or (msg["service_status"] or msg["status"]) in ("failed", "timed_out", "unknown", "cancelled")
            if ((failed and not cfg.failure) or (cfg.skip_open and msg["seen"])
                    or (quiet(cfg, now) and (not cfg.exception or msg["kind"] == "proactive"))):
                continue
            if await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND push=0", (msg["session_id"],)):
                continue
            if msg["kind"] in ("schedule_result","schedule_failure","tool_result","tool_failure") and await db.one("""
                    SELECT 1 FROM schedule_results r JOIN session_notifications sn ON sn.session_id=r.source_session_id
                    WHERE r.turn_id=? AND sn.push=0""", (msg["turn_id"],)):
                continue
            # Store only a short-lived reference. Web Push is a separate device transport.
            await db.run("INSERT OR IGNORE INTO notification_events(turn_id,created,failed) VALUES(?,?,?)",
                         (msg["turn_id"], now, failed))
            if not cfg.push:
                continue
            devices = await db.all("""SELECT d.* FROM push_devices d JOIN clients c USING(owner_id)
                LEFT JOIN chat_logins l ON l.session_hash=d.login WHERE d.owner_id=? AND c.enabled=1
                AND (d.login IS NULL OR (l.expires_at>? AND l.key_hash=c.token_hash))""", (owner, now))
            key = await identity(db)
        payload = {"body": notification_body(cfg, msg["output"], failed),
                   "url": ("/conversions?result=" + msg["turn_id"] if msg["kind"] in ("schedule_result","schedule_failure","tool_result","tool_failure") else "/conversions?session=" + msg["session_id"]), "silent": not cfg.sound}
        for device in devices:
            try:
                await webpush_async(json.loads(device["subscription"]), data=encoded(payload),
                    vapid_private_key=key, vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "https://localhost")},
                    ttl=3600, timeout=10)
            except WebPushException as exc:
                if getattr(exc.response, "status", None) in (404, 410):
                    async with db.tx():
                        await db.run("DELETE FROM push_devices WHERE owner_id=? AND endpoint=?", (owner, device["endpoint"]))
            except Exception:
                continue


async def send_shared_web_push(db, recipient_owner_id: str, session_id: str, sender_name: str, preview_text: str):
    now = time.time()
    async with db.lock:
        cfg = await config(db, recipient_owner_id)
        if not cfg.push or not cfg.notify_shared or quiet(cfg, now):
            return
        devices = await db.all("""SELECT d.* FROM push_devices d JOIN clients c USING(owner_id)
            LEFT JOIN chat_logins l ON l.session_hash=d.login WHERE d.owner_id=? AND c.enabled=1
            AND (d.login IS NULL OR (l.expires_at>? AND l.key_hash=c.token_hash))""", (recipient_owner_id, now))
        if not devices:
            return
        key = await identity(db)
    preview = (preview_text or "").strip()[:120]
    body = f"{sender_name}: {preview}" if cfg.preview and preview else f"{sender_name}님이 새 메시지를 보냈습니다."
    payload = {"body": body, "url": "/conversions?session=" + session_id, "silent": not cfg.sound}
    for device in devices:
        try:
            await webpush_async(
                json.loads(device["subscription"]),
                data=encoded(payload),
                vapid_private_key=key,
                vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "https://localhost")},
                ttl=3600,
                timeout=10,
            )
        except WebPushException as exc:
            if getattr(exc.response, "status", None) in (404, 410):
                async with db.tx():
                    await db.run("DELETE FROM push_devices WHERE owner_id=? AND endpoint=?", (recipient_owner_id, device["endpoint"]))
        except Exception:
            continue

