"""Locate ATX Markdown sections in the same character coordinates as read."""
import re
from dataclasses import dataclass

from . import document_metadata


HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


@dataclass
class Section:
    id: int
    title: str
    level: int
    start: int
    end: int
    parent_id: int | None


def outline(text):
    body = document_metadata.body(text)
    offset = len(text) - len(body)
    sections = []
    parents = []
    fence = None
    for line in body.splitlines(keepends=True):
        start = offset
        offset += len(line)
        line = line.rstrip("\r\n")
        marker = FENCE.match(line)
        if fence:
            if (marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence)
                    and not marker[2].strip()):
                fence = None
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue
        heading = HEADING.match(line)
        if not heading:
            continue
        level = len(heading[1])
        title = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", heading[2] or "").strip()
        while parents and parents[-1].level >= level:
            parents.pop().end = start
        section = Section(len(sections) + 1, title[:150], level, start, len(text),
                          parents[-1].id if parents else None)
        sections.append(section)
        parents.append(section)
    return sections
