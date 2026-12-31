"""Read-only, per-key views. Only reviewed, exact default lines may be deferred."""
import json
from pathlib import Path

from .store import digest

TOPICS = json.loads(Path(__file__).with_name("guide_topics.json").read_text(encoding="utf-8"))
BY_LINE = {fingerprint: name for name, lines in TOPICS.items() for fingerprint in lines}


# Only complete reviewed default lines covered elsewhere in this general turn.
# A locally edited line, even with the same beginning, must survive.
RUNTIME_RULES = {
    "71537eb8ad62080ff691f42f33626cf634f05a5a244f3289f79c4262965e2dba": "progress",
    "99918254a949297c3b88903aae58b7e1ff4f4d6d742ef6d06de2a46622d81ca6": "reply",
    "b709febccafb9c0ca86b5f00b828796cc205b9d855527d4742c11b5df3a037db": "reply",
    "f534193c067e8dd0e944b9fa1bca96804df643ce7f3514df06b7b248cc02fcb7": "language",
    "964c9f922f8ad5a7ba42ea50ea78a5f68e4e5066ff2f6f512d3f49bba4ab95f3": "lookup",
    "e1f0255f2ed09652ec500cad912578b78d90c0604cdd9811b940b868136000a8": "sections",
    "ddd9b19e5c1f92c2c9a5899e69d85f41a80e63503c5f884fa2bf317915e6f385": "order",
}


CONDITIONAL_RULES = {
    "e6c596b5bf945d24360d6bdc16038f40d7c7a67ed904c8516538caa3dfdaa39e": "no_phone",
    "84915d14af2e1ba00695052b332a8bd501a2cfa5e88433941c8b8b10c879404b": "no_phone",
    "1e7c170491ffd6594c12e9a19747ef86efeae197e985e331a2ea1824b04c5a1a": "no_phone",
    "c082fc3cb7da64bc8dd52ccc072ff25d76b28289ecbc2b81d204ca7a2ef8c3d0": "execution_search",
    "c3cedecfb8a95caffb3710f41d7bb7eb49cf1dbd86ab1f377a8f964f1c306283": "execution_search",
}


def split(raw, *, keep=(), covered=()):
    parts = {}
    core = []
    fenced = None
    for line in raw.splitlines(keepends=True):
        text = line.rstrip("\r\n")
        if text.lstrip().startswith(("```","~~~")):
            marker = text.lstrip()[:3]
            if not fenced or marker == fenced:
                fenced = None if fenced else marker
        fingerprint = None if fenced else digest(text)
        if (RUNTIME_RULES.get(fingerprint) or CONDITIONAL_RULES.get(fingerprint)) in covered:
            continue
        name = BY_LINE.get(fingerprint)
        if name and name not in keep:
            parts.setdefault(name, []).append(line)
        else:
            core.append(line)
    return "".join(core), {name: "".join(lines) for name, lines in parts.items()}


def prepare(turn, raw, tools):
    if not any(s["name"] == "markdown_document" and
               "guide" in s["inputSchema"]["properties"]["action"]["enum"] for s in tools or ()):
        return raw
    covered = set()
    if turn.get("_lean"):
        from . import markdown_edit, reply_preferences, task_progress
        help_text = markdown_edit.document_help(tools)
        if turn.get("_compact_general"):
            from . import tool_library
            if not turn.get("_phone_context"):
                covered.add("no_phone")
            if any(s["name"] == "tool_search" and tool_library.EXECUTION_SEARCH in s.get("description", "")
                   for s in tools):
                covered.add("execution_search")
        # general_base_messages supplies the discovery order and the lookup fallback.
        covered.update(("order", "lookup"))
        if all(rule in help_text for rule in (markdown_edit.SECTION_GUIDANCE, markdown_edit.SECTION_WRITING)):
            covered.add("sections")
        if turn.get("memory_write_guidance"):
            covered.add("language")
        if reply_preferences.PREFERENCE.format(channel="general chat") in turn.get("phase_guidance", ""):
            covered.add("reply")
        if task_progress.has_report_contract(tools):
            covered.add("progress")
    core, parts = split(raw, covered=covered,
                        keep=("schedule", "notifications") if turn.get("automation_kind") else ())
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
    if "no_phone" in covered:
        turn["_guide_index"] = turn.get("_guide_index", "") + (
            "\nPhone records and on-device schedules require the originating signed device. "
            "Do not request private originals, copy them or substitute server schedules here.")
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
        from .chat_plan import AUTO_PLAN
        text = (
            "Gateway execution protocol for THIS turn. " + AUTO_PLAN +
            "Only when planning read guide plan first for the current "
            "JSON execution_plan schema and destinations. No premature execution or invented routing. "
            "Respect opt-outs, user preferences and required approvals. Current turn: "
            + turn["turn_id"] + " " + text[len(guides["plan"]):])
    card = turn.get("_card_protocol")
    if card and "cards" in guides:
        before, sep, after = text.rpartition(card)
        if sep:
            text = before + (
                "Use ordinary Markdown for simple answers. For custom interactive content, comparisons, "
                "media or previews read guide cards before building. For a ready-made tool card use its output option and display_block directly, without building or reading the card guide. Ask scope first for "
                "expensive work. Keep a single card and follow USER.md. Return YouTube URLs directly."
            ) + after
    return text


async def heavy_thread(db, turn):
    """Only roll over settled, short, text-only transcripts dominated by internal context."""
    if (turn.get("ephemeral") or turn.get("plan_mode")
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
                OR superseded_by_turn_id IS NOT NULL OR archived=1
                OR EXISTS(SELECT 1 FROM chat_plans p WHERE p.turn_id=t.turn_id)
                OR EXISTS(SELECT 1 FROM automation_messages a WHERE a.turn_id=t.turn_id)
                OR EXISTS(SELECT 1 FROM plan_steps p WHERE p.turn_id=t.turn_id)
                THEN 1 ELSE 0 END) unsafe
            FROM turns t WHERE session_id=? AND ordinal<? AND ordinal>=?""", args)
        return bool(row and 1 <= row["n"] <= 80 and not row["unsafe"] and (row["bytes"] or 0) <= 48000)
