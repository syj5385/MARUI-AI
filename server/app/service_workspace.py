"""Service v1.0 documents. All DB-facing functions run under the caller's owner-scoped lock."""
import hashlib
import shutil
import tempfile
from pathlib import Path

from .general_context import (AGENTS, BOOTSTRAP, DEFAULT_DOCUMENTS, IDENTITY, MEMORY,
                              PROFILE, SOUL, GeneralContextStore, journal_name, page, validate_document)
from .service_memory import (DEFAULT_TOPIC, SERVICE_DEFAULTS, SERVICE_TOPIC_PATTERN, MemoryError,
                             _atomic_write_text, _safe_segment)
from .service_cache import invalidate_service_cache

ROLE_FILES = (BOOTSTRAP, IDENTITY, SOUL)


def defaults(name, instructions):
    docs = {f: (SERVICE_DEFAULTS / f).read_text(encoding="utf-8") for f in DEFAULT_DOCUMENTS}
    docs[IDENTITY] = docs[IDENTITY].replace("{{name}}", name)
    if instructions is not None:
        docs[AGENTS] = instructions
    return docs


def directory(db, owner, reg):
    scope = db.path / "service_memory" / _safe_segment(owner, "owner") / _safe_segment(reg, "registration")
    for path in (scope.parent.parent, scope.parent, scope, scope / "v1", scope / "v1/memory"):
        if path.is_symlink():
            raise MemoryError("invalid_memory_path")
    return scope / "v1"


def ensure(db, owner, reg, name, instructions, *, creating=False, drafts=None):
    """Publish a complete directory in one rename. Never import the old flat files again."""
    root = directory(db, owner, reg)
    if root.is_dir():
        return root
    scope = root.parent
    scope.mkdir(parents=True, exist_ok=True, mode=0o700)
    docs = defaults(name, instructions)
    if creating and drafts:
        docs.update(drafts)
    tmp = Path(tempfile.mkdtemp(prefix=".service-", dir=scope))
    try:
        (tmp / "memory").mkdir(mode=0o700)
        for file in scope.glob("*.md"):
            if file.is_symlink() or not SERVICE_TOPIC_PATTERN.fullmatch(file.name):
                raise MemoryError("invalid_memory_path")
            text = file.read_bytes().decode()
            if file.name.lower() in (DEFAULT_TOPIC, "user.md"):
                docs[MEMORY if file.name.lower() == DEFAULT_TOPIC else PROFILE] = text
            elif file.name.casefold() == "response_style.md":
                docs[SOUL] += "\n## 기존 응답 방식\n\n" + text
            else:
                _atomic_write_text(tmp / "memory" / file.name, text)
        for file, text in docs.items():
            _atomic_write_text(tmp / file, text)
        tmp.rename(root)
        if creating:
            db.rollback_actions.callback(shutil.rmtree, root, True)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    return root


async def registration(db, owner, reg):
    row = await db.one("""
        SELECT m.registration_id, m.service_id, COALESCE(p.display_name,m.service_id) AS name,
               m.instructions, COALESCE(p.revision,0) AS revision, 0 AS connected, m.session_id
        FROM managed_services m LEFT JOIN managed_service_profiles p USING(registration_id)
        WHERE m.owner_id=? AND m.registration_id=?
        UNION ALL
        SELECT c.connection_id,c.service_id,COALESCE(NULLIF(s.name,''),c.service_id),d.instructions,
               COALESCE(d.revision,0),1,c.session_id
        FROM service_connections c LEFT JOIN connected_service_settings d USING(connection_id)
        LEFT JOIN sessions s ON s.session_id=c.session_id AND s.owner_id=c.owner_id
        WHERE c.owner_id=? AND c.connection_id=?
    """, (owner,reg,owner,reg))
    if not row:
        raise MemoryError("service_not_found", status=404)
    if row["name"] == row["service_id"]:
        from .managed_services import get_service_definition
        definition = get_service_definition(row["service_id"])
        if definition:
            row["name"] = definition.display_name
    return row


def workspace(db, owner, row):
    return ensure(db, owner, row["registration_id"], row["name"], row["instructions"])


def names(root):
    return [*DEFAULT_DOCUMENTS, "memory/", *sorted(
        "memory/" + f.name for f in (root / "memory").glob("*.md")
        if SERVICE_TOPIC_PATTERN.fullmatch(f.name) and not f.is_symlink())]


def read(root, name):
    if name not in DEFAULT_DOCUMENTS and (not name.startswith("memory/") or
            not SERVICE_TOPIC_PATTERN.fullmatch(name[7:])):
        raise MemoryError("invalid_markdown_filename", status=422)
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise MemoryError("document_not_found", status=404)
    content = path.read_bytes()
    return dict(name=name, content=content.decode(), revision=hashlib.sha256(content).hexdigest())


def mirror(db, owner, reg, text):
    root = directory(db, owner, reg)
    if root.is_dir():
        write_file(db, root, AGENTS, text if text is not None else defaults("", None)[AGENTS])


def write_file(db, root, name, content):
    current = read(root, name)
    if current["content"] != content:
        _atomic_write_text(root / name, content)
        if db.db.in_transaction:
            db.rollback_actions.callback(_atomic_write_text, root / name, current["content"])


def role_snapshot(root, topic):
    data = read(root, topic)
    return dict(content=data["content"], revision=int(data["revision"][:13], 16))


def save_role(service, owner, reg, topic, content, source):
    if topic not in ROLE_FILES:
        raise MemoryError("invalid_markdown_filename")
    db = service.db
    root = directory(db, owner, reg)
    validate_document(topic, content)
    write_file(db, root, topic, content)
    result = role_snapshot(root, topic)
    if result["content"] != content:
        raise MemoryError("service_document_verify_failed")
    service.memory.record_profile(owner, reg, topic, result["revision"], source)
    return dict(status="updated", topic=topic, revision=result["revision"])


async def save(service, owner, row, name, body):
    """The UI uses the same hash, multipart transport and conflict handling as personal documents."""
    from .service_documents import persist_instructions
    db, reg = service.db, row["registration_id"]
    root = workspace(db, owner, row)
    current = read(root, name)
    if body.expected_revision != current["revision"]:
        raise MemoryError("memory_version_conflict", status=409)
    if hasattr(body, "chunk"):
        text = GeneralContextStore.receive_upload(root, name, body)
        if isinstance(text, dict):
            return text
    else:
        text = body.content
    validate_document(name if name in DEFAULT_DOCUMENTS else MEMORY, text)
    if text != current["content"]:
        if name == AGENTS:
            await persist_instructions(db, owner, reg, row["connected"], row["revision"],
                                       current["content"], text, "설정에서 직접 편집")
            row["revision"] += 1
        elif name in ROLE_FILES:
            save_role(service,owner,reg,name,text,"user")
        else:
            topic = {MEMORY: DEFAULT_TOPIC, PROFILE: PROFILE}.get(name, name[7:])
            await service.memory.put_topic(owner,reg,topic,text,source="user",raw=True,
                                           expected_hash=current["revision"])
        await invalidate_service_cache(db,owner,row["service_id"])
    result = read(root, name)
    if result["content"] != text:
        raise MemoryError("service_document_verify_failed")
    return dict(result, service_revision=row["revision"], changed=text != current["content"])


async def runtime(db, owner, reg):
    row = await registration(db,owner,reg)
    root = workspace(db,owner,row)
    seen = await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
        WHERE s.owner_id=? AND (s.managed_service_id=? OR s.service_connection_id=?)
        AND t.status='completed' AND (t.service_task_id IS NOT NULL OR t.marui_request_id IS NOT NULL)
        LIMIT 1""", (owner,reg,reg))
    docs = {n: read(root,n)["content"] for n in DEFAULT_DOCUMENTS if n != BOOTSTRAP or not seen}
    files = names(root)
    for name in files:
        if not name.startswith("memory/") or name == "memory/":
            continue
        if name.casefold() == "memory/response_style.md" or (row["connected"] and not name[7:8].isdigit()):
            docs[name] = read(root, name)["content"]
    # Retain complete role instructions. Long reference files are read in explicit windows.
    remaining = 64_000 - sum(len(docs.get(k,"")) for k in (AGENTS, PROFILE, *ROLE_FILES))
    if remaining < 0:
        raise MemoryError("workspace_instructions_too_large", status=422)
    continued = {}
    for name in docs:
        if name == MEMORY or name.startswith("memory/"):
            view = page(name, docs[name], budget=min(16_000, remaining))
            docs[name] = view["content"]
            remaining -= len(view["content"])
            if view["truncated"]:
                continued[name] = view["next_offset"]
    return dict(documents=docs, journal=journal_name(), files=files, next_offsets=continued,
                first_request=not bool(seen))

