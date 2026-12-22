"""Selection and status for Marui app requests."""
import json

from .store import encoded, uid, utc

MARUI_ONLINE_SECONDS = 30
MARUI_QUEUE_SECONDS = 45
MARUI_RUN_SECONDS = 300
MARUI_TEXT_LIMIT = 24000
POLICY_CHANGED_REPLY = "스킬 설정이 변경되어 요청을 전달하지 않았습니다."
EXPIRED_QUEUE_REPLY = "마루이 앱이 요청을 받지 못했습니다."
EXPIRED_RUN_REPLY = "마루이에서 실행이 시작됐을 수 있습니다. 기기 상태를 확인해 주세요."


def route_markers(turn):
    policy = turn.get("routing_policy")
    return {
        intent: encoded({"marui_route": turn["turn_id"], "intent": intent})
        for intent in policy.intents
    } if policy else {}


def routing_instructions(turn):
    policy = turn["routing_policy"]
    return (
        "Gateway Marui routing for the current turn only. Apply the following skill policy to the current user request. "
        "For a matching intent, return its marker as the entire reply, without Markdown, and do not execute a tool "
        "or claim the request was executed. If there is no match or the ignore rule applies, answer normally. "
        "Use only the markers supplied for this turn.\n"
        + encoded({"intents": policy.intents, "ignore": policy.ignore, "markers": route_markers(turn)})
    )


def is_route_request(turn, output):
    if not turn.get("routing_policy") or not output:
        return False
    try:
        message = json.loads(output)
    except ValueError:
        return False
    return type(message) is dict and encoded(message) in route_markers(turn).values()


class RouteStream:
    """Hold a potential machine marker while letting ordinary text stream."""

    def __init__(self, turn):
        from .managed_services import BATCH_PREFIX, batch_eligible, service_route_markers
        self.markers = tuple(route_markers(turn).values()) + tuple(service_route_markers(turn).values())
        self.batch_prefix = BATCH_PREFIX if batch_eligible(turn) else None
        self.plan_prefix = '{"execution_plan"' if turn.get("plan_mode") is not None else None
        self.plan_header = (self.plan_prefix + ":" + json.dumps(turn["turn_id"])) if self.plan_prefix else None
        self.question_prefix = '{"gateway_clarification"'
        self.question_matched = False
        self.batch_matched = False
        self.pending = ""

    def accept(self, delta):
        if not self.plan_header or "\n" not in delta:
            return self._accept(delta)
        visible = []
        for index, line in enumerate(delta.split("\n")):
            if index:
                visible.append(self._accept("\n"))
                self.plan_prefix = self.plan_header
            visible.append(self._accept(line))
        return "".join(visible)

    def _accept(self, delta):
        if self.question_matched or self.batch_matched:
            return ""
        if not self.markers and not self.batch_prefix and not self.plan_prefix and not self.question_prefix:
            return delta
        self.pending += delta
        prefix = "".join(self.pending.split())
        if self.question_prefix:
            if prefix.startswith(self.question_prefix):
                self.question_matched = True
                self.pending = ""
                return ""
            if len(self.pending) < 96 and self.question_prefix.startswith(prefix):
                return ""
            self.question_prefix = None
        if self.plan_prefix:
            if prefix.startswith(self.plan_prefix):
                self.batch_matched = True
                self.pending = ""
                return ""
            if len(self.pending) < 96 and self.plan_prefix.startswith(prefix):
                return ""
            self.plan_prefix = None
        if self.batch_prefix:
            if prefix.startswith(self.batch_prefix):
                self.pending = ""
                self.batch_matched = True
                return ""
            if len(self.pending) < 96 and self.batch_prefix.startswith(prefix):
                return ""
        if len(self.pending) < 512 and any(marker.startswith(prefix) for marker in self.markers):
            return ""
        visible = self.pending
        self.pending, self.markers = "", ()
        self.batch_prefix = None
        return visible


def result_view(row, now):
    item = {key: row[key] for key in ("request_id", "status", "message", "reply")}
    item.update(created_at=utc(row["created_at"]), completed_at=utc(row["completed_at"]))
    if row["status"] == "queued" and row["created_at"] <= now - MARUI_QUEUE_SECONDS:
        item.update(status="failed", reply=EXPIRED_QUEUE_REPLY, completed_at=utc(row["created_at"] + MARUI_QUEUE_SECONDS))
    elif row["status"] == "running" and row["claimed_at"] <= now - MARUI_RUN_SECONDS:
        item.update(status="failed", reply=EXPIRED_RUN_REPLY, completed_at=utc(row["claimed_at"] + MARUI_RUN_SECONDS))
    return item


async def forward_target(db, turn, now, *, antigravity_allowed, allow_resume=False, receiver_id=None):
    policy = turn["routing_policy"]
    client = await db.one("""
        SELECT marui_execution, codex_access, claude_access, antigravity_access, role, shell_access
        FROM clients
        WHERE owner_id=? AND enabled=1
    """, (turn["owner_id"],))
    configured = bool(turn.get("configured_relay"))
    if not client:
        return None, None
    if not configured and not client["marui_execution"]:
        return None, None
    source = await db.one("""
        SELECT s.status, s.backend, s.marui_seen_at, s.service_connection_id, s.managed_service_id FROM sessions s JOIN turns t USING (session_id)
        WHERE t.turn_id=? AND t.cancel_requested=0 AND s.owner_id=? AND s.session_id=?
    """, (turn["turn_id"], turn["owner_id"], turn["session_id"]))
    scheduled = turn.get("automation_kind") == "service"
    if scheduled and source:
        if source["backend"] in ("codex","claude") and not client[source["backend"]+"_access"]:
            return None, None
        if source["backend"] == "antigravity" and not antigravity_allowed(turn["owner_id"], client["antigravity_access"]):
            return None, None
    # A scheduled command needs no live source model. The receiver must still be active.
    if (not source or (source["status"] not in {"active", "idle"} and not (scheduled and source["status"] == "expired"))
            or source["marui_seen_at"] is not None
            or source["service_connection_id"] is not None
            or source["managed_service_id"] is not None):
        return None, None
    message = json.loads(turn["input"])
    if not isinstance(message, str) or not message.strip() or len(message) > MARUI_TEXT_LIMIT:
        return None, None
    candidates = await db.all("""
        SELECT s.*, (s.status='active' AND s.last_used_at+s.ttl_seconds>?) AS ready
        FROM sessions s LEFT JOIN service_connections c ON c.session_id=s.session_id
        WHERE s.owner_id=? AND s.session_id<>? AND s.ephemeral=0 AND s.managed_service_id IS NULL
          AND (c.service_id=? OR (s.service_connection_id IS NULL AND ?='marui'))
          AND s.status IN ('active','idle','expired')
          AND (? IS NULL OR s.session_id=?)
          AND s.marui_seen_at>?
          AND ((s.backend='codex' AND ?) OR (s.backend='claude' AND ?) OR (s.backend='antigravity' AND ?))
          AND NOT EXISTS (
              SELECT 1 FROM turns t WHERE t.session_id=s.session_id AND t.status IN ('queued','running')
          )
          AND NOT EXISTS (
              SELECT 1 FROM marui_requests r WHERE r.session_id=s.session_id AND (
                  (r.status='queued' AND r.created_at>?) OR (r.status='running' AND r.claimed_at>?)
              )
          )
    """, (now, turn["owner_id"], turn["session_id"], policy.service_id, "" if configured else policy.service_id, receiver_id, receiver_id,
          now - policy.online_within_seconds, client["codex_access"], client["claude_access"],
          antigravity_allowed(turn["owner_id"], client["antigravity_access"]),
          now - MARUI_QUEUE_SECONDS, now - MARUI_RUN_SECONDS))
    session_order = {value: position for position, value in enumerate(policy.preferred_session_ids)}
    connection_order = {value: position for position, value in enumerate(policy.preferred_connection_ids)}

    def preference(candidate):
        connection_id = candidate["service_connection_id"]
        if connection_id in connection_order:
            return connection_order[connection_id]
        return len(connection_order) + session_order.get(candidate["session_id"], len(session_order))

    if policy.only_preferred_sessions:
        candidates = [
            candidate for candidate in candidates
            if candidate["service_connection_id"] in connection_order or candidate["session_id"] in session_order
        ]

    def rank(candidate, fields):
        values = {
            "preferred": preference(candidate),
            "recently_seen": -candidate["marui_seen_at"],
            "recently_used": -candidate["last_used_at"],
        }
        return (*[values[field] for field in fields], candidate["session_id"])

    # A receiver selected before a resume becomes active. Its identity is fixed
    # for the final transactional eligibility check, even if the policy reorders stages.
    if receiver_id and not allow_resume:
        return next((candidate for candidate in candidates if candidate["ready"]), None), client
    for stage in policy.targets:
        if stage.state == "resumable" and not allow_resume:
            continue
        group = [candidate for candidate in candidates if bool(candidate["ready"]) == (stage.state == "active")]
        if group:
            return min(group, key=lambda candidate: rank(candidate, stage.sort_by)), client
    return None, client


async def enqueue_forwarded(db, turn, now, *, antigravity_allowed, receiver_id=None):
    """Queue one fresh, active receiver inside the caller's transaction."""
    target, _ = await forward_target(db, turn, now, antigravity_allowed=antigravity_allowed,
                                     receiver_id=receiver_id)
    if target is None:
        return None
    await db.run("""
        INSERT INTO marui_requests (request_id, session_id, message, status, created_at, source_turn_id)
        VALUES (?,?,?,'queued',?,?) ON CONFLICT(source_turn_id) DO NOTHING
    """, (uid("marui"), target["session_id"], json.loads(turn["input"]), now, turn["turn_id"]))
    return await db.one(
        "SELECT request_id, session_id, status FROM marui_requests WHERE source_turn_id=?", (turn["turn_id"],)
    )
