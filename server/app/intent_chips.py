"""Optional display metadata on an existing chat classification. Never a routing input."""

GUIDE = """
In the SAME JSON object also include optional intent_chip for the current user message only.
Use null for casual speech, sensitive content or unclear intent. Otherwise use
{"title":"brief task in the user's language","icon":"chat","keywords":["explicit condition"]}.
Keep the title within 40 characters. Pick one icon from chat, calendar, home, money, document,
code, travel, weather, search. Include up to five short, distinct conditions (16 characters each).
Never include credentials, private identifiers, inferred facts, results, or commands to execute.
This field only labels the request. Do not change any action or selection for this field.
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
                if len(keywords) == 5:
                    break
    return {"title": title.strip(), "icon": icon if isinstance(icon, str) and icon in ICONS else "chat",
            "keywords": keywords}
