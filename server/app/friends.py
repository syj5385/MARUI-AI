"""Friend search, friend requests, 1:1 shared AI sessions, and lab settings."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import defaultdict
from typing import Annotated

from fastapi import Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from .store import uid, utc

log = logging.getLogger(__name__)

AI_MENTION_RE = re.compile(r"(?:^|[\s(\[「『])@ai(?=$|[\s.,!?:;)\]」』])", re.IGNORECASE)
MAX_CONTEXT_MESSAGES = 30
MAX_CONTEXT_CHARS = 12000
SSE_HEARTBEAT = 15.0


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FriendRequestCreate(Strict):
    target_owner_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class SharedMessageCreate(Strict):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
    request_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None


class LabSettingsUpdate(Strict):
    shared_ai_include_context: bool


def display_name_of(row) -> str:
    if not row:
        return "사용자"
    name = (row.get("display_name") or "").strip()
    if name:
        return name
    purpose = (row.get("purpose") or "").strip()
    if purpose:
        return purpose
    return str(row.get("owner_id") or "사용자")


def has_ai_mention(text: str) -> bool:
    return bool(AI_MENTION_RE.search(text or ""))


class SharedBroker:
    """In-memory pub/sub for real-time shared session updates."""

    def __init__(self):
        self._subscribers: dict[str, set[tuple[str, bool, asyncio.Queue]]] = defaultdict(set)

    def subscribe(self, session_id: str, owner_id: str, is_master: bool) -> tuple[str, bool, asyncio.Queue]:
        entry = (owner_id, is_master, asyncio.Queue(maxsize=256))
        self._subscribers[session_id].add(entry)
        return entry

    def unsubscribe(self, session_id: str, entry: tuple[str, bool, asyncio.Queue]) -> None:
        subs = self._subscribers.get(session_id)
        if not subs:
            return
        subs.discard(entry)
        if not subs:
            self._subscribers.pop(session_id, None)

    def publish(self, session_id: str, event_type: str, payload: dict) -> None:
        subs = list(self._subscribers.get(session_id, ()))
        for owner_id, is_master, queue in subs:
            item = dict(payload)
            if event_type == "message" and "message" in item:
                msg = dict(item["message"])
                msg["is_self"] = msg.get("sender_owner_id") == owner_id
                item["message"] = msg
            elif event_type == "ai_approval" and not is_master:
                event_to_send = "ai_status"
                item = {"turn_id": item.get("turn_id"), "status": "awaiting_master_approval"}
                self._enqueue(queue, event_to_send, item)
                continue
            self._enqueue(queue, event_type, item)

    @staticmethod
    def _enqueue(queue: asyncio.Queue, event_type: str, payload: dict) -> None:
        try:
            queue.put_nowait((event_type, payload))
        except asyncio.QueueFull:
            try:
                queue.get_nowait()
                queue.put_nowait((event_type, payload))
            except Exception:
                pass


def _serialize_message(row: dict, viewer_owner_id: str) -> dict:
    return {
        "seq": row["seq"],
        "message_id": row["message_id"],
        "sender_type": row["sender_type"],
        "sender_owner_id": row["sender_owner_id"],
        "sender_name": row["sender_name"],
        "is_self": row["sender_owner_id"] == viewer_owner_id,
        "content": row["content"],
        "turn_id": row["turn_id"],
        "ai_triggered": bool(row["ai_triggered"]),
        "created_at": utc(row["created_at"]),
    }


async def get_lab_settings(db, owner_id: str) -> dict:
    row = await db.one("SELECT shared_ai_include_context FROM lab_settings WHERE owner_id=?", (owner_id,))
    return {"shared_ai_include_context": bool(row["shared_ai_include_context"]) if row else True}


async def set_lab_settings(db, owner_id: str, include_context: bool) -> dict:
    now = time.time()
    await db.run(
        """INSERT INTO lab_settings (owner_id, shared_ai_include_context, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT(owner_id) DO UPDATE SET shared_ai_include_context=excluded.shared_ai_include_context, updated_at=excluded.updated_at""",
        (owner_id, int(include_context), now),
    )
    return {"shared_ai_include_context": bool(include_context)}


async def _load_client(db, owner_id: str):
    return await db.one(
        """SELECT owner_id, role, token_hash, purpose, display_name, enabled,
                  codex_access, antigravity_access, claude_access, shell_access,
                  marui_execution, ledger_execution
           FROM clients WHERE owner_id=? AND enabled=1""",
        (owner_id,),
    )


async def _sync_completed_turns(db, friendship_id: str, session_id: str) -> list[dict]:
    """Ensure completed/failed turns on a shared session are mirrored into shared_messages."""
    rows = await db.all(
        """SELECT t.turn_id, t.status, t.output, t.error, t.completed_at, t.created_at
           FROM turns t
           WHERE t.session_id=? AND t.status IN ('completed','failed','cancelled')
             AND NOT EXISTS (
                 SELECT 1 FROM shared_messages m WHERE m.turn_id=t.turn_id AND m.sender_type='ai'
             )
           ORDER BY t.ordinal ASC""",
        (session_id,),
    )
    inserted = []
    for row in rows:
        if row["status"] == "completed":
            content = (row["output"] or "").strip() or "(응답이 비어 있습니다.)"
        elif row["status"] == "cancelled":
            content = "(AI 응답이 취소되었습니다.)"
        else:
            err = (row["error"] or "").strip()
            content = f"AI 응답 실패: {err}" if err else "AI 응답 생성 중 오류가 발생했습니다."
        mid = uid("smsg")
        created_at = row["completed_at"] or row["created_at"] or time.time()
        await db.run(
            """INSERT OR IGNORE INTO shared_messages
               (message_id, friendship_id, session_id, sender_type, sender_owner_id, sender_name, content, turn_id, ai_triggered, created_at)
               VALUES (?, ?, ?, 'ai', NULL, 'AI', ?, ?, 0, ?)""",
            (mid, friendship_id, session_id, content, row["turn_id"], created_at),
        )
        saved = await db.one("SELECT * FROM shared_messages WHERE turn_id=? AND sender_type='ai'", (row["turn_id"],))
        if saved:
            inserted.append(saved)
    return inserted


async def _build_ai_prompt(db, session_id: str, sender_name: str, content: str, include_context: bool) -> str:
    if not include_context:
        return f"[{sender_name}]: {content}"
    last_ai = await db.one(
        "SELECT seq FROM shared_messages WHERE session_id=? AND sender_type='ai' ORDER BY seq DESC LIMIT 1",
        (session_id,),
    )
    after_seq = last_ai["seq"] if last_ai else 0
    history = await db.all(
        """SELECT sender_name, content, seq FROM shared_messages
           WHERE session_id=? AND sender_type='user' AND seq>?
           ORDER BY seq DESC LIMIT ?""",
        (session_id, after_seq, MAX_CONTEXT_MESSAGES),
    )
    history.reverse()
    if len(history) <= 1:
        return f"[{sender_name}]: {content}"
    lines = ["[공유 대화 맥락]"]
    total = 0
    prior = history[:-1]
    for item in prior:
        line = f"[{item['sender_name']}]: {item['content']}"
        if total + len(line) > MAX_CONTEXT_CHARS:
            break
        lines.append(line)
        total += len(line)
    lines.append("")
    lines.append(f"[{sender_name} (AI 호출)]: {content}")
    return "\n".join(lines)


def routes(
    app,
    db,
    service,
    Owner,
    ApiError,
    create_master_session,
    queue_master_turn,
    dispose_replaced_session,
    busy_check,
):
    broker = SharedBroker()
    turn_watchers: dict[str, asyncio.Task] = {}

    async def _require_shared_member(owner_id: str, session_id: str):
        row = await db.one(
            """SELECT f.*,
                      req.display_name AS req_display_name, req.purpose AS req_purpose,
                      addr.display_name AS addr_display_name, addr.purpose AS addr_purpose
               FROM friendships f
               JOIN clients req ON req.owner_id=f.requester_owner_id
               JOIN clients addr ON addr.owner_id=f.addressee_owner_id
               WHERE f.shared_session_id=? AND f.status='accepted'
                 AND (f.requester_owner_id=? OR f.addressee_owner_id=?)""",
            (session_id, owner_id, owner_id),
        )
        if not row:
            raise ApiError("shared_session_not_found", 404)
        return row

    async def _is_awaiting_approval(session_id: str, turn_id: str | None) -> bool:
        if not turn_id:
            return False
        svc = await db.one(
            "SELECT 1 FROM service_tasks WHERE source_turn_id=? AND status='awaiting_confirmation' LIMIT 1",
            (turn_id,),
        )
        if svc:
            return True
        job = await db.one(
            "SELECT 1 FROM tool_jobs WHERE turn_id=? AND status='awaiting_approval' LIMIT 1",
            (turn_id,),
        )
        return bool(job)

    async def _watch_turn(friendship_id: str, session_id: str, turn_id: str):
        last_seq = -1
        last_awaiting = False
        try:
            while True:
                async with db.lock:
                    events = await db.all(
                        "SELECT sequence, event_type, payload FROM events WHERE turn_id=? AND sequence>? ORDER BY sequence ASC",
                        (turn_id, last_seq),
                    )
                    turn = await db.one("SELECT status, output, error FROM turns WHERE turn_id=?", (turn_id,))
                    awaiting = await _is_awaiting_approval(session_id, turn_id) if turn and turn["status"] in ("queued", "running") else False
                for ev in events:
                    last_seq = ev["sequence"]
                    try:
                        payload = json.loads(ev["payload"]) if ev["payload"] else {}
                    except Exception:
                        payload = {}
                    ev_type = ev["event_type"]
                    if ev_type == "delta" and isinstance(payload, dict) and payload.get("text"):
                        broker.publish(session_id, "ai_delta", {"turn_id": turn_id, "text": payload["text"]})
                    elif ev_type in ("approval_required", "tool_approval"):
                        broker.publish(session_id, "ai_approval", {"turn_id": turn_id, "detail": payload})
                if awaiting != last_awaiting:
                    last_awaiting = awaiting
                    if awaiting:
                        broker.publish(session_id, "ai_approval", {"turn_id": turn_id, "status": "awaiting_master_approval"})
                    else:
                        broker.publish(session_id, "ai_status", {"turn_id": turn_id, "status": "running"})
                if not turn:
                    break
                if turn["status"] in ("completed", "failed", "cancelled"):
                    async with db.tx():
                        inserted = await _sync_completed_turns(db, friendship_id, session_id)
                    for msg in inserted:
                        broker.publish(
                            session_id,
                            "message",
                            {"message": _serialize_message(msg, ""), "turn_id": turn_id},
                        )
                    broker.publish(session_id, "ai_done", {"turn_id": turn_id, "status": turn["status"]})
                    break
                await asyncio.sleep(0.25)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Shared turn watcher failed for %s", turn_id)
        finally:
            turn_watchers.pop(turn_id, None)

    def _ensure_watcher(friendship_id: str, session_id: str, turn_id: str):
        existing = turn_watchers.get(turn_id)
        if existing and not existing.done():
            return
        turn_watchers[turn_id] = asyncio.create_task(_watch_turn(friendship_id, session_id, turn_id))

    @app.get("/v1/settings/lab")
    async def read_lab_settings(who=Owner):
        async with db.lock:
            return await get_lab_settings(db, who["owner_id"])

    @app.put("/v1/settings/lab")
    async def update_lab_settings(body: LabSettingsUpdate, who=Owner):
        async with db.tx():
            return await set_lab_settings(db, who["owner_id"], body.shared_ai_include_context)

    @app.get("/v1/friends/search")
    async def search_friends(q: str = Query("", max_length=120), who=Owner):
        query = q.strip()
        if not query:
            return {"items": []}
        me = who["owner_id"]
        like = f"%{query.lower()}%"
        async with db.lock:
            candidates = await db.all(
                """SELECT owner_id, display_name, purpose
                   FROM clients
                   WHERE enabled=1 AND owner_id!=?
                     AND (LOWER(COALESCE(display_name, '')) LIKE ? OR LOWER(COALESCE(purpose, '')) LIKE ?)
                   ORDER BY CASE WHEN LOWER(COALESCE(display_name, '')) = ? THEN 0
                                 WHEN LOWER(COALESCE(display_name, '')) LIKE ? THEN 1
                                 ELSE 2 END,
                            created_at DESC
                   LIMIT 30""",
                (me, like, like, query.lower(), f"{query.lower()}%"),
            )
            rels = await db.all(
                """SELECT friendship_id, requester_owner_id, addressee_owner_id, status
                   FROM friendships
                   WHERE (requester_owner_id=? OR addressee_owner_id=?) AND status IN ('pending','accepted')""",
                (me, me),
            )
        rel_by_other = {}
        for r in rels:
            other = r["addressee_owner_id"] if r["requester_owner_id"] == me else r["requester_owner_id"]
            if r["status"] == "accepted":
                rel_by_other[other] = ("accepted", r["friendship_id"])
            elif r["requester_owner_id"] == me:
                rel_by_other[other] = ("pending_sent", r["friendship_id"])
            else:
                rel_by_other[other] = ("pending_received", r["friendship_id"])
        items = []
        for row in candidates:
            relation, fid = rel_by_other.get(row["owner_id"], ("none", None))
            items.append({
                "owner_id": row["owner_id"],
                "display_name": display_name_of(row),
                "relation": relation,
                "friendship_id": fid,
            })
        return {"items": items}

    @app.get("/v1/friends")
    async def list_friends(who=Owner):
        me = who["owner_id"]
        async with db.lock:
            me_row = await _load_client(db, me)
            rows = await db.all(
                """SELECT f.*,
                          req.display_name AS req_display_name, req.purpose AS req_purpose,
                          addr.display_name AS addr_display_name, addr.purpose AS addr_purpose,
                          (SELECT content FROM shared_messages m WHERE m.session_id=f.shared_session_id ORDER BY m.seq DESC LIMIT 1) AS last_message,
                          (SELECT created_at FROM shared_messages m WHERE m.session_id=f.shared_session_id ORDER BY m.seq DESC LIMIT 1) AS last_message_at
                   FROM friendships f
                   JOIN clients req ON req.owner_id=f.requester_owner_id
                   JOIN clients addr ON addr.owner_id=f.addressee_owner_id
                   WHERE (f.requester_owner_id=? OR f.addressee_owner_id=?)
                     AND f.status IN ('pending','accepted')
                   ORDER BY COALESCE(last_message_at, f.accepted_at, f.created_at) DESC""",
                (me, me),
            )
        friends_list = []
        incoming = []
        outgoing = []
        for r in rows:
            is_master = r["requester_owner_id"] == me
            req_name = display_name_of({"owner_id": r["requester_owner_id"], "display_name": r["req_display_name"], "purpose": r["req_purpose"]})
            addr_name = display_name_of({"owner_id": r["addressee_owner_id"], "display_name": r["addr_display_name"], "purpose": r["addr_purpose"]})
            peer_id = r["addressee_owner_id"] if is_master else r["requester_owner_id"]
            peer_name = addr_name if is_master else req_name
            if r["status"] == "accepted":
                friends_list.append({
                    "friendship_id": r["friendship_id"],
                    "friend_owner_id": peer_id,
                    "friend_name": peer_name,
                    "role": "master" if is_master else "guest",
                    "is_master": is_master,
                    "master_owner_id": r["requester_owner_id"],
                    "master_name": req_name,
                    "shared_session_id": r["shared_session_id"],
                    "last_message": r["last_message"],
                    "last_message_at": utc(r["last_message_at"]) if r["last_message_at"] else None,
                    "created_at": utc(r["created_at"]),
                    "accepted_at": utc(r["accepted_at"]) if r["accepted_at"] else None,
                })
            elif is_master:
                outgoing.append({
                    "friendship_id": r["friendship_id"],
                    "target_owner_id": peer_id,
                    "target_name": peer_name,
                    "created_at": utc(r["created_at"]),
                })
            else:
                incoming.append({
                    "friendship_id": r["friendship_id"],
                    "requester_owner_id": peer_id,
                    "requester_name": peer_name,
                    "created_at": utc(r["created_at"]),
                })
        return {
            "me": {"owner_id": me, "display_name": display_name_of(me_row)},
            "friends": friends_list,
            "incoming": incoming,
            "outgoing": outgoing,
        }

    @app.post("/v1/friends/requests", status_code=201)
    async def send_friend_request(body: FriendRequestCreate, who=Owner):
        me = who["owner_id"]
        target = body.target_owner_id
        if target == me:
            raise ApiError("cannot_friend_self", 400, "자기 자신에게는 친구 요청을 보낼 수 없습니다.")
        async with db.tx():
            target_row = await _load_client(db, target)
            if not target_row:
                raise ApiError("user_not_found", 404, "대상 사용자를 찾을 수 없습니다.")
            existing = await db.one(
                """SELECT * FROM friendships
                   WHERE (requester_owner_id=? AND addressee_owner_id=?)
                      OR (requester_owner_id=? AND addressee_owner_id=?)""",
                (me, target, target, me),
            )
            if existing:
                if existing["status"] == "accepted":
                    raise ApiError("already_friends", 409, "이미 친구입니다.")
                if existing["status"] == "pending":
                    if existing["requester_owner_id"] == me:
                        return {
                            "friendship_id": existing["friendship_id"],
                            "status": "pending",
                            "target_owner_id": target,
                            "target_name": display_name_of(target_row),
                            "created_at": utc(existing["created_at"]),
                        }
                    raise ApiError(
                        "incoming_request_exists",
                        409,
                        "상대방이 이미 친구 요청을 보냈습니다. 받은 요청에서 수락해 주세요.",
                    )
                await db.run("DELETE FROM friendships WHERE friendship_id=?", (existing["friendship_id"],))
            fid = uid("frd")
            now = time.time()
            await db.run(
                """INSERT INTO friendships (friendship_id, requester_owner_id, addressee_owner_id, status, created_at, updated_at)
                   VALUES (?, ?, ?, 'pending', ?, ?)""",
                (fid, me, target, now, now),
            )
        return {
            "friendship_id": fid,
            "status": "pending",
            "target_owner_id": target,
            "target_name": display_name_of(target_row),
            "created_at": utc(now),
        }

    @app.post("/v1/friends/requests/{friendship_id}/accept")
    async def accept_friend_request(friendship_id: str, who=Owner):
        me = who["owner_id"]
        async with service.session_lock("friend-accept:" + friendship_id):
            async with db.lock:
                rel = await db.one("SELECT * FROM friendships WHERE friendship_id=?", (friendship_id,))
                if not rel or rel["addressee_owner_id"] != me:
                    raise ApiError("friend_request_not_found", 404)
                if rel["status"] == "accepted" and rel["shared_session_id"]:
                    master_row = await _load_client(db, rel["requester_owner_id"])
                    return {
                        "friendship_id": friendship_id,
                        "status": "accepted",
                        "shared_session_id": rel["shared_session_id"],
                        "friend_owner_id": rel["requester_owner_id"],
                        "friend_name": display_name_of(master_row),
                        "is_master": False,
                    }
                if rel["status"] != "pending":
                    raise ApiError("friend_request_not_pending", 409)
                master_who = await _load_client(db, rel["requester_owner_id"])
                guest_row = await _load_client(db, me)
                if not master_who:
                    raise ApiError("master_unavailable", 409, "요청자의 키가 비활성화되었습니다.")
            master_name = display_name_of(master_who)
            guest_name = display_name_of(guest_row)
            session_title = f"{master_name} · {guest_name} 공유 대화"
            sid = await create_master_session(master_who, session_title)
            now = time.time()
            async with db.tx():
                current = await db.one("SELECT status, shared_session_id FROM friendships WHERE friendship_id=?", (friendship_id,))
                if not current or current["status"] != "pending":
                    raise ApiError("friend_request_not_pending", 409)
                await db.run(
                    """UPDATE friendships
                       SET status='accepted', shared_session_id=?, accepted_at=?, updated_at=?
                       WHERE friendship_id=?""",
                    (sid, now, now, friendship_id),
                )
                welcome = f"{master_name}님과 {guest_name}님의 공유 대화가 시작되었습니다. @ai를 입력해 AI에게 질문할 수 있습니다."
                await db.run(
                    """INSERT INTO shared_messages
                       (message_id, friendship_id, session_id, sender_type, sender_owner_id, sender_name, content, turn_id, ai_triggered, created_at)
                       VALUES (?, ?, ?, 'system', NULL, '안내', ?, NULL, 0, ?)""",
                    (uid("smsg"), friendship_id, sid, welcome, now),
                )
        return {
            "friendship_id": friendship_id,
            "status": "accepted",
            "shared_session_id": sid,
            "friend_owner_id": master_who["owner_id"],
            "friend_name": master_name,
            "role": "guest",
            "is_master": False,
            "master_owner_id": master_who["owner_id"],
            "master_name": master_name,
            "accepted_at": utc(now),
        }

    @app.post("/v1/friends/requests/{friendship_id}/reject")
    async def reject_friend_request(friendship_id: str, who=Owner):
        me = who["owner_id"]
        async with db.tx():
            rel = await db.one("SELECT * FROM friendships WHERE friendship_id=?", (friendship_id,))
            if not rel or me not in (rel["requester_owner_id"], rel["addressee_owner_id"]):
                raise ApiError("friend_request_not_found", 404)
            if rel["status"] != "pending":
                raise ApiError("friend_request_not_pending", 409)
            await db.run("DELETE FROM friendships WHERE friendship_id=?", (friendship_id,))
        return {"friendship_id": friendship_id, "status": "deleted"}

    @app.delete("/v1/friends/{friendship_id}")
    async def delete_friend(friendship_id: str, who=Owner):
        me = who["owner_id"]
        old_session = None
        master_who = None
        async with db.tx():
            rel = await db.one("SELECT * FROM friendships WHERE friendship_id=?", (friendship_id,))
            if not rel or me not in (rel["requester_owner_id"], rel["addressee_owner_id"]):
                raise ApiError("friendship_not_found", 404)
            sid = rel["shared_session_id"]
            if sid:
                if await busy_check(sid):
                    raise ApiError("session_busy", 409, "AI 응답이 진행 중입니다. 잠시 후 다시 시도해 주세요.")
                old_session = await db.one("SELECT * FROM sessions WHERE session_id=?", (sid,))
                master_who = await _load_client(db, rel["requester_owner_id"])
            await db.run("DELETE FROM friendships WHERE friendship_id=?", (friendship_id,))
            if sid:
                await db.run("DELETE FROM sessions WHERE session_id=?", (sid,))
        if old_session and master_who:
            broker.publish(old_session["session_id"], "closed", {"friendship_id": friendship_id})
            await dispose_replaced_session(old_session, master_who, delete=True)
        return {"friendship_id": friendship_id, "status": "deleted"}

    @app.get("/v1/friends/sessions/{session_id}")
    async def get_shared_session(session_id: str, after_seq: int = Query(0, ge=0), who=Owner):
        me = who["owner_id"]
        async with db.tx():
            rel = await _require_shared_member(me, session_id)
            await _sync_completed_turns(db, rel["friendship_id"], session_id)
            rows = await db.all(
                "SELECT * FROM shared_messages WHERE session_id=? AND seq>? ORDER BY seq ASC",
                (session_id, after_seq),
            )
            active = await db.one(
                "SELECT turn_id FROM turns WHERE session_id=? AND status IN ('queued','running') ORDER BY ordinal DESC LIMIT 1",
                (session_id,),
            )
            active_turn_id = active["turn_id"] if active else None
            awaiting = await _is_awaiting_approval(session_id, active_turn_id)
            lab = await get_lab_settings(db, rel["requester_owner_id"])
        if active_turn_id:
            _ensure_watcher(rel["friendship_id"], session_id, active_turn_id)
        is_master = rel["requester_owner_id"] == me
        req_name = display_name_of({"owner_id": rel["requester_owner_id"], "display_name": rel["req_display_name"], "purpose": rel["req_purpose"]})
        addr_name = display_name_of({"owner_id": rel["addressee_owner_id"], "display_name": rel["addr_display_name"], "purpose": rel["addr_purpose"]})
        me_name = req_name if is_master else addr_name
        peer_id = rel["addressee_owner_id"] if is_master else rel["requester_owner_id"]
        peer_name = addr_name if is_master else req_name
        return {
            "friendship_id": rel["friendship_id"],
            "session_id": session_id,
            "is_master": is_master,
            "role": "master" if is_master else "guest",
            "me": {"owner_id": me, "display_name": me_name},
            "peer": {"owner_id": peer_id, "display_name": peer_name},
            "master": {"owner_id": rel["requester_owner_id"], "display_name": req_name},
            "shared_ai_include_context": lab["shared_ai_include_context"],
            "active_turn_id": active_turn_id,
            "awaiting_master_approval": awaiting,
            "messages": [_serialize_message(r, me) for r in rows],
        }

    @app.post("/v1/friends/sessions/{session_id}/messages", status_code=201)
    async def post_shared_message(request: Request, session_id: str, body: SharedMessageCreate, who=Owner):
        me = who["owner_id"]
        triggered = has_ai_mention(body.content)
        ai_turn_id = None
        ai_notice = None
        async with service.session_lock(session_id):
            async with db.tx():
                rel = await _require_shared_member(me, session_id)
                is_master = rel["requester_owner_id"] == me
                sender_name = display_name_of(
                    {
                        "owner_id": me,
                        "display_name": rel["req_display_name"] if is_master else rel["addr_display_name"],
                        "purpose": rel["req_purpose"] if is_master else rel["addr_purpose"],
                    }
                )
                now = time.time()
                mid = uid("smsg")
                await db.run(
                    """INSERT INTO shared_messages
                       (message_id, friendship_id, session_id, sender_type, sender_owner_id, sender_name, content, turn_id, ai_triggered, created_at)
                       VALUES (?, ?, ?, 'user', ?, ?, ?, NULL, ?, ?)""",
                    (mid, rel["friendship_id"], session_id, me, sender_name, body.content, int(triggered), now),
                )
                saved = await db.one("SELECT * FROM shared_messages WHERE message_id=?", (mid,))
                if triggered:
                    if await busy_check(session_id):
                        ai_notice = "AI가 이전 요청을 처리 중입니다. 완료 후 다시 @ai로 호출해 주세요."
                    else:
                        master_who = await _load_client(db, rel["requester_owner_id"])
                        if not master_who:
                            ai_notice = "마스터의 게이트웨이 키가 비활성화되어 AI를 호출할 수 없습니다."
                        else:
                            lab = await get_lab_settings(db, rel["requester_owner_id"])
                            prompt = await _build_ai_prompt(
                                db, session_id, sender_name, body.content, lab["shared_ai_include_context"]
                            )
                            ai_turn_id = await queue_master_turn(request, session_id, master_who, prompt)
                            await db.run("UPDATE shared_messages SET turn_id=? WHERE message_id=?", (ai_turn_id, mid))
                            saved = await db.one("SELECT * FROM shared_messages WHERE message_id=?", (mid,))
            msg_payload = _serialize_message(saved, me)
            broker.publish(session_id, "message", {"message": msg_payload})
            if ai_turn_id:
                broker.publish(session_id, "ai_status", {"turn_id": ai_turn_id, "status": "queued"})
                _ensure_watcher(rel["friendship_id"], session_id, ai_turn_id)
        return {
            "message": msg_payload,
            "ai_triggered": triggered,
            "ai_turn_id": ai_turn_id,
            "ai_notice": ai_notice,
        }

    @app.post("/v1/friends/sessions/{session_id}/reset")
    async def reset_shared_session(session_id: str, who=Owner):
        me = who["owner_id"]
        old_session = None
        master_who = None
        async with service.session_lock(session_id):
            async with db.tx():
                rel = await _require_shared_member(me, session_id)
                if await busy_check(session_id):
                    raise ApiError("session_busy", 409, "AI 응답이 진행 중일 때는 초기화할 수 없습니다.")
                old_session = await db.one("SELECT * FROM sessions WHERE session_id=?", (session_id,))
                if not old_session:
                    raise ApiError("shared_session_not_found", 404)
                master_who = await _load_client(db, rel["requester_owner_id"])
                is_master = rel["requester_owner_id"] == me
                actor_name = display_name_of(
                    {
                        "owner_id": me,
                        "display_name": rel["req_display_name"] if is_master else rel["addr_display_name"],
                        "purpose": rel["req_purpose"] if is_master else rel["addr_purpose"],
                    }
                )
                now = time.time()
                await db.run(
                    """DELETE FROM idempotency WHERE result_reference=? OR result_reference IN
                       (SELECT turn_id FROM turns WHERE session_id=?)""",
                    (session_id, session_id),
                )
                await db.run("DELETE FROM shared_messages WHERE session_id=?", (session_id,))
                await db.run("DELETE FROM turns WHERE session_id=?", (session_id,))
                await db.run(
                    """UPDATE sessions
                       SET codex_thread_id=NULL, antigravity_session_id=NULL, status='active',
                           updated_at=?, last_used_at=?
                       WHERE session_id=?""",
                    (now, now, session_id),
                )
                notice = f"{actor_name}님이 대화를 초기화했습니다."
                mid = uid("smsg")
                await db.run(
                    """INSERT INTO shared_messages
                       (message_id, friendship_id, session_id, sender_type, sender_owner_id, sender_name, content, turn_id, ai_triggered, created_at)
                       VALUES (?, ?, ?, 'system', NULL, '안내', ?, NULL, 0, ?)""",
                    (mid, rel["friendship_id"], session_id, notice, now),
                )
                saved = await db.one("SELECT * FROM shared_messages WHERE message_id=?", (mid,))
        if old_session and master_who:
            await dispose_replaced_session(old_session, master_who, delete=True)
        sys_msg = _serialize_message(saved, me)
        broker.publish(session_id, "reset", {"actor_name": actor_name, "message": sys_msg})
        return {"session_id": session_id, "status": "reset", "message": sys_msg}

    @app.get("/v1/friends/sessions/{session_id}/stream")
    async def stream_shared_session(request: Request, session_id: str, who=Owner):
        me = who["owner_id"]
        async with db.lock:
            rel = await _require_shared_member(me, session_id)
            active = await db.one(
                "SELECT turn_id FROM turns WHERE session_id=? AND status IN ('queued','running') ORDER BY ordinal DESC LIMIT 1",
                (session_id,),
            )
        is_master = rel["requester_owner_id"] == me
        if active:
            _ensure_watcher(rel["friendship_id"], session_id, active["turn_id"])
        entry = broker.subscribe(session_id, me, is_master)

        async def event_gen():
            try:
                yield f"event: ready\ndata: {json.dumps({'session_id': session_id, 'is_master': is_master}, ensure_ascii=False)}\n\n"
                queue = entry[2]
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        event_type, payload = await asyncio.wait_for(queue.get(), timeout=SSE_HEARTBEAT)
                        yield f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": heartbeat\n\n"
            finally:
                broker.unsubscribe(session_id, entry)

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
