"""Service v1.0 documents. All DB-facing functions run under the caller's owner-scoped lock."""
from . import document_files as md
import hashlib
import shutil
import tempfile
from pathlib import Path

from .general_context import (AGENTS, BOOTSTRAP, DEFAULT_DOCUMENTS, IDENTITY, MEMORY,
                              PROFILE, SOUL, journal_name, validate_document)
from .service_memory import (DEFAULT_TOPIC, SERVICE_DEFAULTS, SERVICE_TOPIC_PATTERN, MemoryError,
                             _atomic_write_text, _safe_segment)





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
    found=set(md.files(root))
    return [n for n in DEFAULT_DOCUMENTS if n in found]+["memory/"]+sorted(found.difference(DEFAULT_DOCUMENTS))


def read(root, name):
    text=md.read(root,name)
    if text is None:
        raise MemoryError("document_not_found", status=404)
    return dict(name=name,content=text,revision=md.revision(text))


async def runtime(db, owner, reg):
    row = await registration(db,owner,reg)
    root = workspace(db,owner,row)
    seen = await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
        WHERE s.owner_id=? AND (s.managed_service_id=? OR s.service_connection_id=?)
        AND t.status='completed' AND (t.service_task_id IS NOT NULL OR t.marui_request_id IS NOT NULL)
        LIMIT 1""", (owner,reg,reg))
    docs = {n: md.read(root,n) or "" for n in (AGENTS, IDENTITY, SOUL, PROFILE, BOOTSTRAP)
            if n != BOOTSTRAP or not seen}
    if sum(map(len, docs.values())) > 64000:
        raise MemoryError("workspace_instructions_too_large", status=422)
    return dict(documents=docs, journal=journal_name(), files=names(root), next_offsets={},
                first_request=not bool(seen))



async def upgrade_document_guidance(db):
    """One-time migration of byte-identical service defaults. Preserve user-supplied text."""
    from .managed_services import DEFAULT_HOUSEHOLD_LEDGER_INSTRUCTIONS
    from .service_documents import persist_instructions
    from .service_cache import invalidate_service_cache
    replacement=next(x for x in DEFAULT_HOUSEHOLD_LEDGER_INSTRUCTIONS.splitlines() if "markdown_document" in x)
    old_rule="8c5b6f8dbac80d2d00e5af5bc6980e2cdab5eec40a6e81f1437a08485b088ba3"
    for item in await db.all("""SELECT owner_id,registration_id FROM managed_services
        UNION ALL SELECT owner_id,connection_id FROM service_connections"""):
        owner,reg=item["owner_id"],item["registration_id"]
        row=await registration(db,owner,reg)
        root=directory(db,owner,reg)
        if not root.is_dir():
            continue
        raw=md.read(root,AGENTS)
        if raw is None:
            continue
        if hashlib.sha256(raw.rstrip().encode()).hexdigest()=="a487da6e0e84ee60153e8d8475f9da8b190dd5a5000af41c05a71010078ed613":
            updated=defaults(row["name"],None)[AGENTS]
        else:
            updated="".join(replacement+line[len(line.rstrip(chr(13)+chr(10))):]
                if hashlib.sha256(line.rstrip(chr(13)+chr(10)).encode()).hexdigest()==old_rule else line
                for line in raw.splitlines(True))
        prior_schedule="c70a685c5279f0bf0ba929557ec1259ad09f176e597baeaeab11f0eb3d495005"
        current_schedule=next(x for x in defaults(row["name"] or "",None)[AGENTS].splitlines()
                              if x.startswith("- 예약으로 위임된 작업은"))
        updated="".join(current_schedule+line[len(line.rstrip(chr(13)+chr(10))):]
            if hashlib.sha256(line.rstrip(chr(13)+chr(10)).encode()).hexdigest()==prior_schedule else line
            for line in updated.splitlines(True))
        if raw!=updated:
            md.publish(db,root,{AGENTS:raw},{AGENTS:updated})
            await persist_instructions(db,owner,reg,row["connected"],row["revision"],raw,updated,"공통 문서 지침")
            await invalidate_service_cache(db,owner,row["service_id"])
