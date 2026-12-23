"""Read-only, per-key views. Only reviewed, exact default lines may be deferred."""
import json
from pathlib import Path

from .store import digest

TOPICS = json.loads(Path(__file__).with_name("guide_topics.json").read_text(encoding="utf-8"))
BY_LINE = {fingerprint: name for name, lines in TOPICS.items() for fingerprint in lines}


def split(raw, *, keep=()):
    parts = {}
    core = []
    fenced = None
    for line in raw.splitlines(keepends=True):
        text = line.rstrip("\r\n")
        if text.lstrip().startswith(("```","~~~")):
            marker = text.lstrip()[:3]
            if not fenced or marker == fenced:
                fenced = None if fenced else marker
        name = None if fenced else BY_LINE.get(digest(text))
        if name and name not in keep:
            parts.setdefault(name, []).append(line)
        else:
            core.append(line)
    return "".join(core), {name: "".join(lines) for name, lines in parts.items()}


def prepare(turn, raw, tools):
    if not any(s["name"] == "markdown_document" and
               "guide" in s["inputSchema"]["properties"]["action"]["enum"] for s in tools or ()):
        return raw
    core, parts = split(raw, keep=("schedule", "notifications") if turn.get("automation_kind") else ())
    if turn.get("_card_protocol"):
        parts["cards"] = parts.get("cards", "") + "\n" + turn["_card_protocol"]
    if turn.get("_plan_protocol") and not turn.get("plan_mode") and not turn.get("repair_reason"):
        parts["plan"] = turn["_plan_protocol"]
    turn["_guides"] = parts
    if parts:
        turn["_guide_index"] = ("\nBefore specialized work read the relevant current procedures once with "
                 "markdown_document(action=guide,scope=shared,paths=[topic,...]). "
                 "Choose by purpose. No need for unrelated chat. Missing guide grants no permission. "
                 "Do not proceed with uncertain effects. Topics: " + ", ".join(sorted(parts)))
    return core


def read(turn, args):
    topics = args.get("paths")
    guides = turn.get("_guides", {})
    if (args.get("scope") != "shared" or set(args) != {"scope","action","paths"} or
            not isinstance(topics, list) or not 1 <= len(topics) <= 5 or
            any(not isinstance(k,str) or k not in guides for k in topics)):
        return {"error":"guide_unavailable", "topics": sorted(guides)}
    return {"guides": {k: guides[k] for k in topics}}


def phase(turn):
    """Keep live IDs and confirmation requirements. Never substitute into user text."""
    text = turn["phase_guidance"]
    guides = turn.get("_guides", {})
    if "plan" in guides and text.startswith(guides["plan"]):
        text = (
            "Gateway execution protocol for THIS turn. Handle one general request directly. "
            "For compound requests or service dispatch read guide plan first for the current "
            "JSON execution_plan schema and destinations. No premature execution or invented routing. "
            "Respect opt-outs, user preferences and required approvals. Current turn: "
            + turn["turn_id"] + " " + text[len(guides["plan"]):])
    card = turn.get("_card_protocol")
    if card and "cards" in guides:
        before, sep, after = text.rpartition(card)
        if sep:
            text = before + (
                "Use ordinary Markdown for simple answers. For interactive content, comparisons, "
                "media or generated previews read guide cards before building. Ask scope first for "
                "expensive work. Keep a single card and follow USER.md. Return YouTube URLs directly."
            ) + after
    return text


async def heavy_thread(db, turn):
    """Only roll over settled, short, text-only transcripts dominated by internal context."""
    if (turn.get("instant") or turn.get("ephemeral") or turn.get("plan_mode")
            or turn.get("plan_target") or turn.get("automation_kind") or turn.get("secure_resume")
            or turn.get("repair_reason") or turn.get("parent_session_id")):
        return False
    async with db.lock:
        args = (turn["session_id"], turn["ordinal"], turn.get("context_start") or 0)
        previous = await db.one("""SELECT context_tokens, status FROM turns
            WHERE session_id=? AND ordinal<? AND ordinal>=? ORDER BY ordinal DESC LIMIT 1""", args)
        if not previous or previous["status"] != "completed" or (previous["context_tokens"] or 0) < 96000:
            return False
        row = await db.one("""SELECT COUNT(*) n,
            SUM(length(CAST(input AS BLOB))+length(CAST(output AS BLOB))) bytes,
            MAX(CASE WHEN status!='completed' OR output IS NULL OR json_type(input)!='text'
                OR superseded_by_turn_id IS NOT NULL OR service_task_id IS NOT NULL OR marui_request_id IS NOT NULL
                OR EXISTS(SELECT 1 FROM chat_plans p WHERE p.turn_id=t.turn_id)
                OR EXISTS(SELECT 1 FROM automation_messages a WHERE a.turn_id=t.turn_id)
                OR EXISTS(SELECT 1 FROM service_batch_parts p WHERE p.part_turn_id=t.turn_id)
                THEN 1 ELSE 0 END) unsafe
            FROM turns t WHERE session_id=? AND ordinal<? AND ordinal>=?""", args)
        return bool(row and 1 <= row["n"] <= 80 and not row["unsafe"] and (row["bytes"] or 0) <= 48000)
