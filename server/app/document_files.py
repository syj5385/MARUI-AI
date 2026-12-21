"""Confined Markdown files. Writers hold Store.tx through verification and commit."""
import hashlib
import json
import os
import posixpath
import re
import uuid
from pathlib import Path
from urllib.parse import unquote

from .service_memory import MemoryError, _atomic_write_text

RESERVED = {"workspace", "tool_databases", "skills", "imports"}
LINK = re.compile(r'\]\(<?([^)>\n]+?\.md)(?:#[^)>\n]*)?>?\)', re.I)


def path(root, name):
    parts = name.split("/")
    if (not name.lower().endswith(".md") or not name.isprintable() or "\\" in name
            or any(c in name for c in "?#:") or parts[0].casefold() in RESERVED
            or any(not x or x.startswith(".") or x.strip()!=x or len(x.encode())>255 for x in parts)):
        raise MemoryError("invalid_markdown_filename", status=422)
    p = root
    for part in parts:
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise MemoryError("invalid_memory_path")
        p = p / part
    if p.is_symlink() or (p.exists() and (not p.is_file() or p.stat().st_nlink!=1)):
        raise MemoryError("invalid_memory_path")
    return p


def files(root):
    if root.is_symlink():
        raise MemoryError("invalid_memory_path")
    for directory, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.casefold() not in RESERVED)
        for n in sorted(names):
            if not n.startswith(".") and n.lower().endswith(".md"):
                key = (Path(directory)/n).relative_to(root).as_posix()
                try:
                    path(root,key)
                except MemoryError:
                    continue
                yield key


def read(root,name):
    p = path(root,name)
    return p.read_bytes().decode() if p.exists() else None


def revision(text):
    return None if text is None else hashlib.sha256(text.encode()).hexdigest()


def links(name, text):
    for ref in LINK.findall(text or ""):
        if "://" not in ref:
            yield posixpath.normpath(posixpath.join(posixpath.dirname(name),unquote(ref)))


def put(file, text):
    if text is None:
        file.unlink(missing_ok=True)
    else:
        _atomic_write_text(file,text)


def undo(root, previous, journal):
    for name, content in previous.items():
        put(path(root,name),content)
    journal.unlink(missing_ok=True)


def publish(db, root, previous, changes):
    # A committed transaction leaves its id in SQLite. An interrupted transaction
    # without that id restores the originals before any sessions are resumed.
    key=uuid.uuid4().hex
    journal=db.path/(".markdown-"+key+".json")
    _atomic_write_text(journal,json.dumps([str(root.relative_to(db.path)),previous],ensure_ascii=False))
    db.rollback_actions.callback(undo,root,previous,journal)
    db.document_commits.append((key,journal))
    for name,text in changes.items():
        put(path(root,name),text)
        if read(root,name)!=text:
            raise MemoryError("document_verify_failed")


async def recover(db):
    for journal in db.path.glob(".markdown-*.json"):
        key=journal.stem.removeprefix(".markdown-")
        if await db.one("SELECT 1 FROM markdown_commits WHERE id=?", (key,)):
            journal.unlink()
        else:
            sub, previous=json.loads(journal.read_text())
            root=db.path/sub
            if (not root.resolve().is_relative_to(db.path.resolve()) or root.resolve()!=root.absolute()
                    or Path(sub).parts[0] not in {"agent_workspaces","service_memory"}):
                raise MemoryError("invalid_recovery_path")
            undo(root,previous,journal)
    await db.run("DELETE FROM markdown_commits")
