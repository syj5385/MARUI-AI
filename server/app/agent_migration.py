"""One-time separation of shipped AGENTS.md rules from personal Markdown."""
import hashlib
import json
import re
from pathlib import Path

from . import general_context as gc

REVISION = "personal-agents-v1"
# Frozen SHA-256 of complete bullet lines in released workspace/AGENTS.md
# templates through 1d60fcb. Future policy edits must never expand this set.
_SHIPPED = set(json.loads(Path(__file__).with_name("shipped_agent_lines.json").read_text()))
_SHIPPED.update(gc.RETIRED_GUIDANCE)
_LEGACY = set(gc._legacy_agent.splitlines()) | set(gc.SHARED_RULES)
_HEADINGS = {line for line in _LEGACY if line.startswith("#")} | {
    "# Operating instructions", "## Scope and authority", "## Work and verification",
    "## Replies", "## Tools and schedules", "## Memory and procedure lookup",
    "## Memory save language", "## Smartphone privacy", "## Memory retrieval",
    "## 상세 지침을 읽는 기준", gc.ENGLISH_SHARED_HEADING,
}


def personal_text(raw):
    # Keep unknown lines byte-for-byte, including CRLF, indentation and trailing spaces.
    legacy_template = raw.startswith(("# 일반 대화의 행동 원칙", "# 일반 대화와 Instant의 행동 원칙"))
    result = []
    section = []
    removed = False
    fence = None

    def flush():
        if removed and section and section[0].rstrip("\r\n") in _HEADINGS and not any(
                line.strip() for line in section[1:]):
            return
        result.extend(section)

    for line in raw.splitlines(keepends=True):
        text = line.rstrip("\r\n")
        if fence:
            section.append(line)
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}[ \t]*", text):
                fence = None
            continue
        marker = re.match(r" {0,3}(`{3,}|~{3,})", text)
        if marker:
            fence = marker[1]
        if text.startswith("#"):
            flush()
            section = []
            removed = False
        if legacy_template and text and not text.startswith("#") and text in _LEGACY:
            removed = True
        elif text.startswith("- ") and (text in _LEGACY or hashlib.sha256(text.encode()).hexdigest() in _SHIPPED):
            removed = True
        else:
            section.append(line)
    flush()
    personal = "".join(result)
    if personal != raw and personal.strip() in {"# Operating instructions", "# 일반 대화의 행동 원칙", "# 일반 대화와 Instant의 행동 원칙"}:
        return (gc.KEY_DEFAULTS / gc.AGENTS).read_text(encoding="utf-8")
    return personal
