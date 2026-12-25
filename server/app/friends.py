"""Friend search, friend requests, 1:1 shared AI sessions, and lab settings."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import defaultdict
from typing import Annotated, Literal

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


class SharedModelUpdate(Strict):
    backend: Literal["codex", "antigravity", "claude"] = "codex"
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    reasoning_effort: Literal["low", "medium", "high", "xhigh"] | None = None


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
    """In-memory pub/sub for real-time shared session sync."""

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
        for _owner_id, _is_master, queue in subs:
            try:
                queue.put_nowait((event_type, dict(payload)))
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait((event_type, dict(payload)))
                except Exception:
                    pass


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


async def load_client(db, owner_id: str):
    return await db.one(
        """SELECT owner_id, role, token_hash, purpose, display_name, enabled,
                  codex_access, antigravity_access, claude_access, shell_access,
                  service_development_access, marui_execution, ledger_execution
           FROM clients WHERE owner_id=? AND enabled=1""",
        (owner_id,),
    )


async def shared_membership(db, owner_id: str, session_id: str):
    """Return shared friendship metadata if owner_id is an accepted member of session_id."""
    row = await db.one(
        """SELECT f.friendship_id, f.requester_owner_id, f.addressee_owner_id, f.shared_session_id,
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
        return None
    is_master = row["requester_owner_id"] == owner_id
    req_name = display_name_of({"owner_id": row["requester_owner_id"], "display_name": row["req_display_name"], "purpose": row["req_purpose"]})
    addr_name = display_name_of({"owner_id": row["addressee_owner_id"], "display_name": row["addr_display_name"], "purpose": row["addr_purpose"]})
    return {
        "friendship_id": row["friendship_id"],
        "is_master": is_master,
        "master_owner_id": row["requester_owner_id"],
        "master_name": req_name,
        "peer_owner_id": row["addressee_owner_id"] if is_master else row["requester_owner_id"],
        "peer_name": addr_name if is_master else req_name,
        "my_name": req_name if is_master else addr_name,
    }


async def build_prompt_from_turns(db, session_id: str, sender_name: str, content: str, include_context: bool) -> str:
    if not include_context:
        return f"[{sender_name}]: {content}"
    last_ai = await db.one(
        "SELECT ordinal FROM turns WHERE session_id=? AND human_only=0 ORDER BY ordinal DESC LIMIT 1",
        (session_id,),
    )
    after_ord = last_ai["ordinal"] if last_ai else 0
    prior = await db.all(
        """SELECT sender_name, display_input, input FROM turns
           WHERE session_id=? AND human_only=1 AND ordinal>?
           ORDER BY ordinal DESC LIMIT ?""",
        (session_id, after_ord, MAX_CONTEXT_MESSAGES),
    )
    prior.reverse()
    if not prior:
        return f"[{sender_name}]: {content}"
    lines = ["[공유 대화 맥락]"]
    total = 0
    for item in prior:
        raw = item.get("display_input") or item.get("input")
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = raw
        text = parsed.get("message", "") if isinstance(parsed, dict) else str(parsed)
        if not text:
            continue
        who_name = item.get("sender_name") or "사용자"
        line = f"[{who_name}]: {text}"
        if total + len(line) > MAX_CONTEXT_CHARS:
            break
        lines.append(line)
        total += len(line)
    if len(lines) == 1:
        return f"[{sender_name}]: {content}"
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
    update_master_session_model,
    dispose_replaced_session,
    busy_check,
    broker: SharedBroker,
):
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
            me_row = await load_client(db, me)
            rows = await db.all(
                """SELECT f.*,
                          s.name AS session_name, s.pinned_at AS session_pinned_at,
                          req.display_name AS req_display_name, req.purpose AS req_purpose,
                          addr.display_name AS addr_display_name, addr.purpose AS addr_purpose,
                          (SELECT COALESCE(completed_at, created_at) FROM turns t WHERE t.session_id=f.shared_session_id ORDER BY t.ordinal DESC LIMIT 1) AS last_message_at
                   FROM friendships f
                   LEFT JOIN sessions s ON s.session_id=f.shared_session_id
                   JOIN clients req ON req.owner_id=f.requester_owner_id
                   JOIN clients addr ON addr.owner_id=f.addressee_owner_id
                   WHERE (f.requester_owner_id=? OR f.addressee_owner_id=?)
                     AND f.status IN ('pending','accepted')
                   ORDER BY (s.pinned_at IS NOT NULL) DESC, s.pinned_at DESC, COALESCE(last_message_at, f.accepted_at, f.created_at) DESC""",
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
                    "session_name": r["session_name"],
                    "pinned_at": utc(r["session_pinned_at"]) if r["session_pinned_at"] else None,
                    "role": "master" if is_master else "guest",
                    "is_master": is_master,
                    "master_owner_id": r["requester_owner_id"],
                    "master_name": req_name,
                    "shared_session_id": r["shared_session_id"],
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
            target_row = await load_client(db, target)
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
                    master_row = await load_client(db, rel["requester_owner_id"])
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
                master_who = await load_client(db, rel["requester_owner_id"])
                guest_row = await load_client(db, me)
                if not master_who:
                    raise ApiError("master_unavailable", 409, "요청자의 키가 비활성화되었습니다.")
            master_name = display_name_of(master_who)
            sid = await create_master_session(master_who, None)
            now = time.time()
            async with db.tx():
                current = await db.one("SELECT status FROM friendships WHERE friendship_id=?", (friendship_id,))
                if not current or current["status"] != "pending":
                    raise ApiError("friend_request_not_pending", 409)
                await db.run(
                    """UPDATE friendships
                       SET status='accepted', shared_session_id=?, accepted_at=?, updated_at=?
                       WHERE friendship_id=?""",
                    (sid, now, now, friendship_id),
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
                master_who = await load_client(db, rel["requester_owner_id"])
            await db.run("DELETE FROM friendships WHERE friendship_id=?", (friendship_id,))
            if sid:
                await db.run("DELETE FROM sessions WHERE session_id=?", (sid,))
        if old_session and master_who:
            broker.publish(old_session["session_id"], "closed", {"friendship_id": friendship_id})
            await dispose_replaced_session(old_session, master_who, delete=True)
        return {"friendship_id": friendship_id, "status": "deleted"}

    @app.patch("/v1/friends/sessions/{session_id}/model")
    async def change_shared_model(session_id: str, body: SharedModelUpdate, who=Owner):
        me = who["owner_id"]
        async with service.session_lock(session_id):
            async with db.lock:
                meta = await shared_membership(db, me, session_id)
                if not meta:
                    raise ApiError("shared_session_not_found", 404)
                if await busy_check(session_id):
                    raise ApiError("session_busy", 409, "AI 응답이 진행 중입니다.")
                has_ai = await db.one(
                    "SELECT 1 FROM turns WHERE session_id=? AND human_only=0 LIMIT 1",
                    (session_id,),
                )
                if has_ai:
                    raise ApiError("model_locked_until_reset", 409, "대화를 초기화한 뒤 모델을 변경할 수 있습니다.")
                master_who = await load_client(db, meta["master_owner_id"])
                if not master_who:
                    raise ApiError("master_unavailable", 409)
            updated = await update_master_session_model(session_id, master_who, body)
        broker.publish(session_id, "sync", {"session_id": session_id})
        return updated

    @app.post("/v1/friends/sessions/{session_id}/reset")
    async def reset_shared_session(session_id: str, who=Owner):
        me = who["owner_id"]
        old_session = None
        master_who = None
        async with service.session_lock(session_id):
            async with db.tx():
                meta = await shared_membership(db, me, session_id)
                if not meta:
                    raise ApiError("shared_session_not_found", 404)
                if await busy_check(session_id):
                    raise ApiError("session_busy", 409, "AI 응답이 진행 중일 때는 초기화할 수 없습니다.")
                old_session = await db.one("SELECT * FROM sessions WHERE session_id=?", (session_id,))
                if not old_session:
                    raise ApiError("shared_session_not_found", 404)
                master_who = await load_client(db, meta["master_owner_id"])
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
        if old_session and master_who:
            await dispose_replaced_session(old_session, master_who, delete=True)
        broker.publish(session_id, "reset", {"session_id": session_id})
        return {"session_id": session_id, "status": "reset"}

    @app.get("/v1/friends/sessions/{session_id}/stream")
    async def stream_shared_session(request: Request, session_id: str, who=Owner):
        me = who["owner_id"]
        async with db.lock:
            meta = await shared_membership(db, me, session_id)
            if not meta:
                raise ApiError("shared_session_not_found", 404)
        entry = broker.subscribe(session_id, me, meta["is_master"])

        async def event_gen():
            try:
                yield f"event: ready\ndata: {json.dumps({'session_id': session_id, 'is_master': meta['is_master']}, ensure_ascii=False)}\n\n"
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
