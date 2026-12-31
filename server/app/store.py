"""SQLite transactions for turns, events, client keys, and recovery."""
import asyncio
import hashlib
import json
import os
import time
from contextlib import ExitStack, asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import aiosqlite
from cryptography.fernet import Fernet

from .general_context import AGENTS, GeneralContextStore, SHARED_REVISIONS

DATA = Path(os.getenv("DATA_DIR", "data"))
TERMINAL = {"completed", "failed", "cancelled", "timed_out", "unknown"}
SCHEMA_VERSION = 59


def uid(prefix):
    return prefix + "_" + uuid4().hex


def utc(value):
    if value is None:
        return None
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def encoded(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Store:
    def __init__(self, path=DATA):
        self.path = path
        self.lock = asyncio.Lock()
        self.tool_database_locks = {}
        self.general_context = GeneralContextStore(Path(path))

    async def open(self):
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.chmod(0o700)
        self.db = await aiosqlite.connect(self.path / "gateway.sqlite3", isolation_level=None)
        self.db.row_factory = aiosqlite.Row
        await self.db.execute("PRAGMA busy_timeout=5000")
        await self.db.execute("PRAGMA foreign_keys=ON")
        await self.db.execute("PRAGMA secure_delete=ON")
        await self.db.execute("PRAGMA journal_mode=WAL")
        try:
            await self.run("BEGIN IMMEDIATE")
            version = (await self.one("PRAGMA user_version"))["user_version"]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Unsupported database version")
            self.rollback_actions = ExitStack()
            self.document_commits = []
            if await self.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='markdown_commits'"):
                from .document_files import recover
                await recover(self)
            if not version and not await self.one("SELECT 1 FROM sqlite_master WHERE type='table'"):
                await self._initialize()
            else:
                if version < 57:
                    from .migrate_legacy import upgrade
                    await upgrade(self, version)
                if version < 58:
                    from .migrate_v58 import migrate
                    await migrate(self)
                if version < 59:
                    from .migrate_v59 import migrate
                    await migrate(self)
                    await self.run("PRAGMA user_version=59")
            await self._schema_script(Path(__file__).with_name("external_jobs.sql").read_text())
            from .external_jobs import restore_reports
            await restore_reports(self)
            if not any(c["name"] == "title" for c in await self.all("PRAGMA table_info(improvements)")):
                await self.run("ALTER TABLE improvements ADD COLUMN title TEXT NOT NULL DEFAULT ''")
                await self.run("UPDATE improvements SET title=substr(replace(replace(trim(content),char(13),' '),char(10),' '),1,50)")
            # NULL preserves the device preference for conversations created before the picker.
            if not any(c["name"] == "chat_style" for c in await self.all("PRAGMA table_info(sessions)")):
                await self.run("ALTER TABLE sessions ADD COLUMN chat_style TEXT CHECK(chat_style IN ('original','intent'))")
            if not any(c["name"] == "runner_file_access" for c in await self.all("PRAGMA table_info(clients)")):
                await self.run("ALTER TABLE clients ADD COLUMN runner_file_access INTEGER NOT NULL DEFAULT 0")
            if not any(c["name"] == "tool_runner_ram_gib" for c in await self.all("PRAGMA table_info(clients)")):
                await self.run("""ALTER TABLE clients ADD COLUMN tool_runner_ram_gib INTEGER NOT NULL
                    DEFAULT 1 CHECK(tool_runner_ram_gib IN (1,2,3))""")
            await self.run("CREATE INDEX IF NOT EXISTS turn_history_page ON turns(session_id,ordinal)")
            await self.run("""CREATE TABLE IF NOT EXISTS memory_receipts(
                owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
                marker TEXT NOT NULL, fingerprint TEXT NOT NULL, result TEXT NOT NULL,
                PRIMARY KEY(owner_id, marker))""")
            await self.run("""CREATE TABLE IF NOT EXISTS mobile_action_records(
                sid TEXT NOT NULL REFERENCES mobile_executions(sid) ON DELETE CASCADE,
                record TEXT NOT NULL, due INTEGER NOT NULL, PRIMARY KEY(sid,record))""")
            # Existing action records remain immutable exclusions, including legacy claims.
            await self.run("""CREATE TABLE IF NOT EXISTS mobile_action_states(
                sid TEXT NOT NULL REFERENCES mobile_executions(sid) ON DELETE CASCADE,
                record TEXT NOT NULL, due INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('processing','failed','unknown','completed')),
                PRIMARY KEY(sid,record))""")
            stored = await self.one("SELECT 1 FROM clients WHERE token_ciphertext IS NOT NULL LIMIT 1")
            self.key_cipher = self.load_key_cipher(existing=bool(stored or await self.one("SELECT 1 FROM vault_items LIMIT 1")
                or await self.one("SELECT 1 FROM android_devices LIMIT 1")
                or await self.one("SELECT 1 FROM temporary_secrets WHERE cipher IS NOT NULL LIMIT 1")))
            for row in await self.all("SELECT owner_id FROM clients"):
                await self.apply_shared_instructions(row["owner_id"])
            await self.commit_documents()
        except BaseException:
            await self.db.rollback()
            if getattr(self,"rollback_actions",None):
                self.rollback_actions.close()
            await self.db.close()
            raise
        (self.path / "gateway.sqlite3").chmod(0o600)

    async def _initialize(self):
        await self._schema_script(Path(__file__).with_name("schema_v59.sql").read_text())
        await self._schema_script(Path(__file__).with_name("skill_settings.sql").read_text())
        await self.run("PRAGMA user_version=59")

    async def _schema_script(self, script):
        import sqlite3
        # executescript commits a pending transaction. Keep the version check and DDL under one lock.
        statement = ""
        for chunk in script.split(";"):
            statement += chunk + ";"
            if sqlite3.complete_statement(statement):
                if statement.strip() != ";":
                    await self.run(statement)
                statement = ""

    async def workspace_permissions(self, owner_id):
        row = await self.one("SELECT rules FROM workspace_permissions WHERE owner_id=?", (owner_id,))
        return row["rules"] if row else ""

    async def apply_shared_instructions(self, owner_id, *, template_seeded=False):
        from . import agent_migration, document_files, document_ops, general_context as gc

        self.general_context.ensure_documents(owner_id)
        await self.run("INSERT OR IGNORE INTO workspace_setup(owner_id) VALUES (?)", (owner_id,))
        # Record the revision even when already present, so later personal edits survive restart.
        applied = await self.all("SELECT revision FROM key_instruction_updates WHERE owner_id=?", (owner_id,))
        revisions = {item["revision"] for item in applied}
        context = self.general_context
        if agent_migration.REVISION not in revisions:
            if not template_seeded:
                original = context.markdown(owner_id, AGENTS)
                if original and (personal := agent_migration.personal_text(original)) != original:
                    await document_ops.publish(self, owner_id, "shared", context.scope(owner_id),
                                               {AGENTS: original}, {AGENTS: personal}, "gateway",
                                               "공통 운영 지침 분리 전 원문")
            await self.run("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                           (owner_id, agent_migration.REVISION))

        # Historical migrations still maintain the separate procedure documents.
        if gc.MEMORY_SEARCH_REVISION not in revisions or gc.MEMORY_TOOL_ORDER_REVISION not in revisions:
            for name in gc.LEGACY_LOOKUP_RULES:
                if name == AGENTS:
                    continue
                original = context.markdown(owner_id, name)
                if original and (updated := gc.upgrade_lookup_rules(name, original)) != original:
                    document_files.publish(self, context.scope(owner_id), {name: original}, {name: updated})
            for revision in (gc.MEMORY_SEARCH_REVISION, gc.MEMORY_TOOL_ORDER_REVISION):
                await self.run("INSERT OR IGNORE INTO key_instruction_updates VALUES (?,?)", (owner_id, revision))
        if "native-mobile-schedule-v3" not in revisions:
            name = gc.SCHEDULE_DOCUMENT
            guide = context.markdown(owner_id, name)
            if guide:
                changed = "".join(line.replace(line.strip(), gc.PHONE_DOCUMENT_RULE)
                                  if line.strip() in (gc.LEGACY_PHONE_GUIDE, gc.PREVIOUS_PHONE_GUIDE) else line
                                  for line in guide.splitlines(keepends=True))
                if changed != guide:
                    document_files.publish(self, context.scope(owner_id), {name: guide}, {name: changed})
            await self.run("INSERT INTO key_instruction_updates VALUES (?,?)", (owner_id, "native-mobile-schedule-v3"))
        for revision, names, replacements in gc.GUIDE_UPDATES:
            if revision in revisions:
                continue
            context = self.general_context
            for name in names:
                if name == AGENTS:
                    continue
                raw = context.markdown(owner_id, name)
                if raw and (updated := gc.upgrade_guide_lines(raw, replacements)) != raw:
                    document_files.publish(self, context.scope(owner_id), {name: raw}, {name: updated})
            await self.run("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                           (owner_id, revision))
        if "skill-scoped-guidance-v1" not in revisions:
            context = self.general_context
            for name in gc.INSTRUCTION_DOCUMENTS:
                raw = context.markdown(owner_id, name)
                if not raw:
                    continue
                lines = []
                for line in raw.splitlines(keepends=True):
                    text = line.rstrip("\r\n")
                    updated = gc.RETIRED_GUIDANCE.get(digest(text), text)
                    if updated or not text:
                        lines.append(updated + line[len(text):])
                content = "".join(lines)
                if content != raw:
                    document_files.publish(self, context.scope(owner_id), {name: raw}, {name: content})
            await self.run("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                           (owner_id, "skill-scoped-guidance-v1"))
        batch_revision = next(k for k, rule in SHARED_REVISIONS.items() if rule == gc.BATCH_RULE)
        if batch_revision not in revisions:
            name = gc.MEMORY_GUIDE
            original = context.markdown(owner_id, name)
            if not template_seeded and original:
                updated = gc.insert_batch_rule(original, "## 문서 선택", gc.BATCH_GUIDE)
                if updated != original:
                    document_files.publish(self, context.scope(owner_id), {name: original}, {name: updated})
            await self.run("INSERT INTO key_instruction_updates VALUES (?,?)", (owner_id, batch_revision))

    def load_key_cipher(self, *, existing):
        override = os.getenv("GATEWAY_KEY_COPY_DIR")
        directory = Path(override) if override else self.path / "key-copy"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / "fernet.key"
        if not path.exists():
            if existing:
                raise RuntimeError("Gateway key-copy encryption key is missing")
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as output:
                output.write(Fernet.generate_key())
                output.flush()
                os.fsync(output.fileno())
        path.chmod(0o600)
        material=path.read_bytes()
        self.vault_root_key=material
        return Fernet(material)

    async def commit_documents(self):
        for key,_ in self.document_commits:
            await self.run("INSERT INTO markdown_commits VALUES(?)",(key,))
        await self.db.commit()
        for key,journal in self.document_commits:
            try:
                journal.unlink(missing_ok=True)
            except OSError:
                continue
            await self.run("DELETE FROM markdown_commits WHERE id=?",(key,))
        self.rollback_actions.pop_all()

    @asynccontextmanager
    async def tx(self):
        async with self.lock:
            await self.db.execute("BEGIN IMMEDIATE")
            # Issuing a key also creates files. Undo these if later validation fails.
            self.rollback_actions = ExitStack()
            self.document_commits = []
            try:
                yield self
                await self.commit_documents()
            except BaseException:
                if self.db.in_transaction:
                    await self.db.rollback()
                    self.rollback_actions.close()
                raise
            finally:
                self.rollback_actions = None

    async def run(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            return cursor.rowcount

    async def all(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def one(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def event(self, turn, kind, **body):
        turn_id = turn["turn_id"]
        row = await self.one("SELECT MAX(sequence) AS last FROM events WHERE turn_id=?", (turn_id,))
        seq = (row["last"] or 0) + 1
        at = time.time()
        payload = {
            **body, "turn_id": turn_id, "session_id": turn["session_id"],
            "sequence": seq, "timestamp": utc(at),
        }
        if kind == "approval.requested" and body["approval"].get("scope") != "time_extension":
            await self.run("""INSERT INTO android_events(session_id,created,approval,turn_id)
                VALUES(?,?,?,?)""",(turn["session_id"],at,body["approval"]["id"],turn_id))
        elif kind == "approval.resolved":
            await self.run("DELETE FROM android_events WHERE approval=? AND turn_id=?", (body.get("approval_id"),turn_id))
        await self.run("INSERT INTO events VALUES (?,?,?,?,?)", (turn_id, seq, kind, encoded(payload), at))

    async def notice(self, turn, code):
        if await self.run("INSERT OR IGNORE INTO turn_notices VALUES (?,?)", (turn["turn_id"], code)):
            await self.event(turn, "turn.notice", code=code)

    async def close(self):
        await self.db.close()
