"""Key-wide language for model-authored durable memory."""
from typing import Literal

Language = Literal["english", "conversation"]
DEFAULT = "english"
REVISION = "memory-write-language-v1"
RULE = ("- For new durable memory in General and Instant, follow the active Gateway memory save "
        "language. Apply it to new wording and topic descriptions. Preserve existing text, exact "
        "quotations or values, and the language of the reply.")

_GUIDANCE = (
    "This applies only to new or corrected durable facts, decisions, and preferences saved with "
    "markdown_document in this key's shared workspace (knowledge/, preferences/, legacy MEMORY.md, "
    "and new standing preferences in USER.md). Preserve unrelated existing entries; do not translate or "
    "rename old files to match the setting. Preserve names, identifiers, links, units, verbatim "
    "quotations, and verified source values. Use exact wording if the user explicitly requests it. "
    "Keep the reply in the user's requested language. Continue to respect opt-outs, permissions, "
    "revision checks, and write receipts."
)


async def get(db, owner_id):
    row = await db.one("SELECT language FROM memory_language_settings WHERE owner_id=?", (owner_id,))
    return row["language"] if row else DEFAULT


def guidance(language):
    setting = {
        "english": "Write newly authored memory sentences, headings, and metadata descriptions in English, even in a Korean conversation.",
        "conversation": "Write newly authored memory sentences, headings, and metadata descriptions in the current user's conversation language.",
    }
    return "Gateway memory save language for this request. " + setting[language] + " " + _GUIDANCE
