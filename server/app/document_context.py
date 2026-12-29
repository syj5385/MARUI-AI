"""Original user and delegated references, scoped to the current conversation."""

import json

from .general_instructions import general_session_message
from .store import encoded


async def origin(db, turn):
    """Resolve a service/plan step to its actual human request. Caller holds DB lock."""
    if turn.get("managed_service_id") or turn.get("service_connection_id") or turn.get("service_task_id") or turn.get("marui_request_id"):
        from .service_documents import delegated_origin
        return await delegated_origin(db, turn)
    return await db.one(
        """
        SELECT src.turn_id,src.ordinal,src.session_id,COALESCE(prior.input,src.input) AS input,s.context_start,
               NULL AS handoff,NULL AS receiver_message,
               src.cancel_requested,step.turn_id AS step_id,p.position AS step_position,p.batch_turn_id
        FROM turns t JOIN sessions actor ON actor.session_id=t.session_id
        JOIN turns step ON step.turn_id=t.turn_id
        LEFT JOIN turn_parts p ON p.part_turn_id=step.turn_id
        JOIN turns src ON src.turn_id=COALESCE(p.batch_turn_id,step.turn_id) AND src.session_id=step.session_id
        LEFT JOIN document_continuations continued ON continued.turn_id=p.batch_turn_id
        LEFT JOIN turns prior ON prior.turn_id=continued.original_id AND prior.session_id=src.session_id
        JOIN sessions s ON s.session_id=src.session_id AND s.owner_id=actor.owner_id
        WHERE t.turn_id=? AND actor.owner_id=? AND t.session_id=? AND t.cancel_requested=0
          AND t.service_task_id IS NULL AND t.marui_request_id IS NULL
          AND s.ephemeral=0 AND s.service_connection_id IS NULL AND s.managed_service_id IS NULL
          AND src.marui_request_id IS NULL AND src.service_task_id IS NULL AND src.superseded_by_turn_id IS NULL
          AND src.cancel_requested=0
        """,
        (turn["turn_id"], turn["owner_id"], turn["session_id"]),
    )


async def boundary(db, src):
    # Compression discards model tokens, not the user's uploads. A real reset is a hard boundary.
    row = await db.one(
        """SELECT MAX(ordinal) AS first FROM turns WHERE session_id=?
        AND (context_event LIKE '%대화 맥락을 초기화했습니다.%'
             OR turn_id IN (SELECT turn_id FROM document_resets))""",
        (src["session_id"],),
    )
    return max(row["first"] or 0, src["context_start"] or 0)


async def references(db, src):
    """Return metadata only. Content is fetched on demand, never by a user-supplied file path."""
    first = await boundary(db, src)
    if src["ordinal"] < first:
        return {}
    params = (src["session_id"], first, src["ordinal"])
    rows = await db.all(
        """SELECT t.turn_id,t.ordinal,json_extract(t.input,'$.attachments') AS uploads,
        substr(COALESCE(json_extract(t.input,'$.message'),json_extract(t.input,'$')),1,72) AS preview
        FROM turns t WHERE t.session_id=? AND t.ordinal BETWEEN ? AND ?
        AND (t.status='completed' OR t.turn_id=?) AND t.superseded_by_turn_id IS NULL
        AND t.service_task_id IS NULL AND t.marui_request_id IS NULL
        AND NOT EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=t.turn_id)
        AND NOT EXISTS(SELECT 1 FROM turn_parts WHERE part_turn_id=t.turn_id)
        ORDER BY t.ordinal DESC""",
        (*params, src["turn_id"]),
    )
    catalog = {}
    for row in rows:
        ref = str(row["ordinal"])
        if row["turn_id"] != src["turn_id"]:
            catalog[ref] = {"kind": "exchange", "preview": row["preview"]}
        for i, file in enumerate(json.loads(row["uploads"] or "[]")):
            if file["kind"] == "text" and "upload_id" not in file:
                catalog[f"{ref}/upload/{i}"] = {"kind": "upload", "name": file["name"]}
    outputs = await db.all(
        """SELECT t.ordinal,a.position,a.name FROM reply_artifacts a
        JOIN turns t USING(turn_id) LEFT JOIN turn_parts p ON p.part_turn_id=t.turn_id
        WHERE t.session_id=? AND t.ordinal>=? AND (t.ordinal<? AND p.part_turn_id IS NULL OR
          p.batch_turn_id=? AND p.service_id='general' AND t.ordinal<?)
        AND t.status='completed' AND t.superseded_by_turn_id IS NULL
        AND t.service_task_id IS NULL AND t.marui_request_id IS NULL
        AND NOT EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=t.turn_id)
        AND length(a.data)<=160000 AND (lower(a.name) LIKE '%.md' OR lower(a.name) LIKE '%.txt')
        ORDER BY t.ordinal DESC""",
        (*params, src["turn_id"], src.get("step_ordinal", 0)),
    )
    for row in outputs:
        catalog[f"{row['ordinal']}/reply/{row['position']}"] = {"kind": "reply", "name": row["name"]}
    return catalog


async def source(db, src, ref, catalog):
    if not isinstance(ref, str) or ref not in catalog:
        raise ValueError("document_source_unavailable")
    parts = ref.split("/")
    row = await db.one(
        "SELECT turn_id,input,output FROM turns WHERE session_id=? AND ordinal=?",
        (src["session_id"], int(parts[0])),
    )
    if len(parts) == 1:
        return {"user": general_session_message(row), "assistant": (row["output"] or "")[:32000]}
    if parts[1] == "upload":
        text = json.loads(row["input"])["attachments"][int(parts[2])]["text"]
    else:
        entry = await db.one(
            "SELECT data FROM reply_artifacts WHERE turn_id=? AND position=?", (row["turn_id"], int(parts[2]))
        )
        text = entry["data"].decode("utf-8")
    return {**catalog[ref], "text": text}


async def selected(db, turn, task):
    from .development import sensitive

    src = await origin(db, turn)
    if not src:
        raise ValueError("missing source conversation")
    catalog = await references(db, src)
    selected = {}
    for ref in task["document_refs"]:
        if catalog.get(ref, {}).get("kind") not in ("upload", "reply"):
            raise ValueError("select only an uploaded or generated text file")
        data = await source(db, src, ref, catalog)
        if sensitive(encoded(data)):
            raise ValueError("omit sensitive attachments")
        selected[ref] = data
    if len(encoded(selected)) > 64000:
        raise ValueError("shorten selected material")
    return selected
