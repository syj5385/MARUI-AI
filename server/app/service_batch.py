"""Read and compose the independently stored results of a general chat service batch."""
import re

from .terminal_activity import activity
from .marui import result_view
from .store import utc


async def batch_view(db, turn_id, now):
    batch = await db.one("SELECT general_reply FROM service_batches WHERE turn_id=? AND turn_id NOT IN (SELECT turn_id FROM chat_plans)", (turn_id,))
    if batch is None:
        return None

    rows = await db.all("""
        SELECT p.*, t.output, t.completed_at AS fallback_completed_at,
               m.task_id, m.message AS managed_request, m.status AS managed_status, m.reply AS managed_reply,
               m.completed_at AS managed_completed_at,
               r.request_id, r.status, r.message, r.reply, r.created_at, r.completed_at, r.claimed_at
        FROM service_batch_parts p JOIN turns t ON t.turn_id=p.part_turn_id
        LEFT JOIN service_tasks m ON m.source_turn_id=p.part_turn_id
        LEFT JOIN marui_requests r ON r.source_turn_id=p.part_turn_id
        WHERE p.batch_turn_id=? ORDER BY p.position
    """, (turn_id,))
    parts = []
    pending = False
    timestamps = []
    sections = [batch["general_reply"]] if batch["general_reply"] else []
    for row in rows:
        if row["task_id"]:
            status, reply, completed = row["managed_status"], row["managed_reply"], utc(row["managed_completed_at"])
        elif row["request_id"]:
            result = result_view(row, now)
            status, reply, completed = result["status"], result["reply"], result["completed_at"]
        else:
            status, reply, completed = "failed", row["output"], utc(row["fallback_completed_at"])
        if status in {"queued", "running"}:
            pending = True
            reply = "요청 전달 대기 중…" if status == "queued" else "처리 중…"
        elif completed:
            timestamps.append(completed)
        label = re.sub(r"([\\*_`\[\]<>#])", r"\\\1", " ".join(row["display_name"].split()))
        status_label = {
            "failed": " · 실패", "cancelled": " · 취소됨", "awaiting_confirmation": " · 확인 대기",
        }.get(status, "")
        sections.append(f"### {label}{status_label}\n\n{reply or '서비스에서 응답을 받지 못했습니다.'}")
        parts.append({
            "service_id": row["service_id"], "display_name": row["display_name"],
            "status": status, "request": row["managed_request"] if row["task_id"] else row["message"],
            "activity": await activity(db, row["task_id"]),
            "request_id": row["request_id"], "task_id": row["task_id"], "part_turn_id": row["part_turn_id"],
        })
    return {
        "status": "running" if pending else "completed",
        "completed_at": None if pending else max(timestamps, default=None),
        "parts": parts,
        "content": "\n\n".join(sections),
    }
