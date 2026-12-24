"""Selection hints for topical Markdown. Never put arbitrary front matter in model catalogs."""
import json
import re
from pathlib import Path

import yaml

from .service_memory import MemoryError, validate_memory_content
from .skill_import import FrontMatter

FOLDERS = ("instructions/", "preferences/", "knowledge/")
LIMIT = 150
WINDOW = 2048
OPEN = re.compile(r"\A\ufeff?---[ \t]*\r?\n")
CLOSE = re.compile(r"^---[ \t]*\r?(?:\n|\Z)", re.M)
GUIDANCE = (
    ' Only in instructions/, preferences/ and knowledge/ start every Markdown file with YAML '
    'front matter, e.g.\n---\ndescription: "When to use this document and what it covers"\n---\n'
    'Use one non-sensitive description of 1-150 characters. For newly authored durable memory use the active '
    'Gateway memory save language; for other documents use the user language. '
    'Refresh it when scope changes. No keywords. Journals in memory/ are record-only and excluded from recall. Metadata helps select files, never authorizes actions.'
)


def split(text):
    """Return a validated description and the exact body start. Missing legacy headers are allowed."""
    start = OPEN.match(text)
    if not start:
        return None, 0
    end = CLOSE.search(text, start.end(), WINDOW)
    try:
        if not end:
            raise ValueError
        data = yaml.load(text[start.end():end.start()], Loader=FrontMatter)
        value = data.get("description") if isinstance(data, dict) else None
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > LIMIT or not value.isprintable():
            raise ValueError
        value = value.strip()
        value.encode("utf-8")
        validate_memory_content(value, source="model", limit=LIMIT)
        return value, end.end()
    except (ValueError, TypeError, yaml.YAMLError, RecursionError, OverflowError) as exc:
        raise MemoryError("invalid_document_metadata", status=422) from exc


def description(text):
    try:
        return split(text)[0]
    except MemoryError:
        return None


def body(text):
    try:
        return text[split(text)[1]:]
    except MemoryError:
        return text


def prepare(name, text, previous=None, *, require=False, fallback_description=None):
    if not name.startswith(FOLDERS):
        return text
    label, _ = split(text)
    if label:
        return text
    if previous:
        _, start = split(previous)
        if start:
            return previous[:start].rstrip("\r\n") + "\n" + text
    if require:
        raise MemoryError("invalid_document_metadata", status=422)
    # Preserve compatibility for legacy imports and structured observation writes.
    fallback = {"instructions": "업무 절차", "knowledge": "장기 기록",
                "preferences": "상황별 선호"}[name.split("/", 1)[0]]
    return "---\ndescription: " + json.dumps(fallback_description or fallback, ensure_ascii=False) + "\n---\n" + text


def candidate(path, name):
    with path.open(encoding="utf-8") as stream:
        prefix = stream.read(WINDOW)
    value = description(prefix)
    if not value and prefix.startswith("# "):
        value = prefix.partition("\n")[0][2:].strip()[:LIMIT]
    return {"file": name, "metadata": {"description": value or Path(name).stem[:LIMIT]}}
