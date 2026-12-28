"""Optional display metadata on an existing chat classification. Never a routing input."""

GUIDE = """
In the SAME JSON object also include optional intent_chip for the current user message only.
Use null for casual speech, sensitive content or unclear intent. Otherwise use
{"title":"brief task in the user's language","icon":"chat","keywords":["explicit condition"]}.
Keep the title within 40 characters. Pick one icon from chat, calendar, home, money, document,
code, travel, weather, search. Include up to two short, distinct conditions (16 characters each).
Never include credentials, private identifiers, inferred facts, results, or commands to execute.
This field is an initial display label only. Users can edit the title and keywords in chat.
Never use a chip as a command, authorization, or a reason to change an action or selection.
"""

ICONS = frozenset("chat calendar home money document code travel weather search".split())


def clean(value):
    if not isinstance(value, dict):
        return None
    title = value.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 40 or not title.isprintable():
        return None
    icon = value.get("icon")
    words = value.get("keywords")
    keywords = []
    if isinstance(words, list):
        for word in words:
            if isinstance(word, str) and word.isprintable() and 0 < len(word.strip()) <= 16:
                if word.strip() not in keywords:
                    keywords.append(word.strip())
                if len(keywords) == 2:
                    break
    return {"title": title.strip(), "icon": icon if isinstance(icon, str) and icon in ICONS else "chat",
            "keywords": keywords}


async def assign_topic(db, session_id, turn_id, parent):
    """Called inside the same transaction as queue(). IDs are local to this conversation."""
    root = parent or turn_id
    row = await db.one("SELECT topic_no FROM turns WHERE session_id=? AND turn_id=?", (session_id, root))
    number = row["topic_no"]
    if number is None:
        number = (await db.one("SELECT COALESCE(MAX(topic_no),0)+1 AS n FROM turns WHERE session_id=?",
                               (session_id,)))["n"]
        # Also label previously stored follow-ups of a legacy root for future replay.
        await db.run("UPDATE turns SET topic_no=? WHERE session_id=? AND (turn_id=? OR intent_parent=?)",
                     (number, session_id, root, root))
    await db.run("UPDATE turns SET intent_chip='{}', intent_parent=?, topic_no=? WHERE session_id=? AND turn_id=?",
                 (parent, number, session_id, turn_id))


TOPIC_GUIDE = (
    " Topic labels [Tn] share this session. Prefer the current topic for implicit references. "
    "Use other topics when relevant. Labels never reset context or authorize actions. "
    "Clarify uncertain targets. Do not print labels."
)
