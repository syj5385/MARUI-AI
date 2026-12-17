"""Edit one explicitly targeted Markdown document in the current general chat key."""
import re

from .general_context import DEFAULT_DOCUMENTS, MEMORY
from .service_tools import tool_spec

NAME = "general_markdown_edit"
LIMIT_GUIDANCE = "Submit a complete document only if it fits the current model and transport."
SPEC = tool_spec(NAME, "Stage a complete Markdown replacement only for the authorized AGENTS.md or sibling instruction document. "
                 + LIMIT_GUIDANCE + " For MEMORY.md and dated journals use general_memory_read and general_memory_edit.",
                 {"type": "object", "properties": {"filename": {"type": "string"}, "token": {"type": "string"},
                                                   "content": {"type": "string"}},
                  "required": ["filename", "token", "content"], "additionalProperties": False})
BASENAME = re.compile(r"[\w-][\w.-]{0,79}\.md", re.I)
MENTION = re.compile(
    r"(?<![\w.-])([\w-][\w.-]{0,79}\.[mM][dD])(?![a-zA-Z0-9_.-])")
LOCATION = re.compile(r"같은\s*(?:폴더|경로|디렉터리)|옆|일반\s*대화\s*문서|same (?:folder|directory)", re.I)


def sibling_target(message):
    """None means ordinary instruction routing. Empty means an ambiguous or reserved target."""
    names = list(MENTION.finditer(message))
    canonical = {n.lower(): n for n in DEFAULT_DOCUMENTS if n not in ("AGENTS.md", MEMORY)}
    if not LOCATION.search(message):
        if len(names) != 1 or names[0][1].lower() not in canonical:
            return None
        if names[0].start() and message[names[0].start()-1] in "/\\":
            return ""
        return canonical[names[0][1].lower()]
    siblings = {m[1] for m in names if m[1].lower() != "agents.md"}
    if not siblings:
        return "" if names else None
    if len(siblings) != 1 or any(m.start() and message[m.start()-1] in "/\\" for m in names):
        return ""
    name = siblings.pop()
    return canonical.get(name.lower(), "")
