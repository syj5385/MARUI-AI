"""Per-key search preferences. Document and skill access are independent."""
import json
from unicodedata import normalize

from . import document_files as md, topic_search
from .memory_core import MemoryError, _atomic_write_text

# Outside the Markdown namespace so neither document edits nor SDK calls can grant access.
SETTINGS = ".memory-search.json"


def in_folder(name):
    return (isinstance(name, str) and "/" in name
            and name.split("/", 1)[0].casefold() not in md.RESERVED | {"memory", "system"}
            and all(part and not part.startswith(".") for part in name.rstrip("/").split("/")))


def topic(name):
    return in_folder(name) and name.lower().endswith(".md")


def exclusions(root):
    path = root / SETTINGS
    if path.is_symlink():
        raise MemoryError("invalid_memory_path")
    if not path.exists():
        return ()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(isinstance(p, str) and p.endswith("/") for p in data):
        raise MemoryError("invalid_search_settings")
    return tuple(data)


def hidden(name, excluded):
    return bool(excluded) and normalize("NFC", name).startswith(excluded)


def settings(root, paths, *, change=None):
    """Caller serializes updates. Keep child choices when a parent is switched off."""
    excluded = set(exclusions(root))
    folders = set(excluded)
    for name in paths:
        if not in_folder(name):
            continue
        prefix = ""
        for part in normalize("NFC", name).split("/")[:-1]:
            prefix += part + "/"
            folders.add(prefix)
    if change is not None:
        folder = normalize("NFC", change.path)
        if folder not in folders:
            raise MemoryError("unknown_memory_folder", status=422)
        if change.enabled:
            excluded.discard(folder)
        else:
            excluded.add(folder)
        _atomic_write_text(root / SETTINGS, json.dumps(sorted(excluded), ensure_ascii=False))
        if not change.enabled:
            topic_search.invalidate(root, [n for n in paths if topic(n) and hidden(n, (folder,))])
    return [dict(path=p, enabled=p not in excluded, inherited=hidden(p.rstrip("/"), tuple(excluded)))
            for p in sorted(folders)]
