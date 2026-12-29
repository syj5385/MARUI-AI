"""Retire the singleton chat without copying turns, launching jobs or extending grants."""
import json
import time

from . import document_files, general_context
from .store import encoded


async def migrate(db):
    if await db.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='instant_cleanup'"):
        await db.run("INSERT OR IGNORE INTO auxiliary_cleanup SELECT * FROM instant_cleanup")
        await db.run("DROP TABLE instant_cleanup")
    columns = {r["name"] for r in await db.all("PRAGMA table_info(sessions)")}
    if "instant" in columns:
        from .service import REBUILD_THREAD
        signature = "tool_signature" if "tool_signature" in columns else "service_tool_signature"
        await db.run(f"""UPDATE sessions SET last_used_at=max(last_used_at,?),
            {signature}=CASE WHEN backend IN ('codex','antigravity') THEN ? ELSE {signature} END,
            name=CASE WHEN name IS NULL OR name='Instant' THEN '이전 대화' ELSE name END
            WHERE instant=1""", (time.time(), REBUILD_THREAD))
        await db.run("DROP INDEX IF EXISTS instant_owner")
    # context_start remains the access boundary for attachments, tools and secure resumes.
    for name in ("instant", "context_minutes", "context_limit", "context_summary"):
        if name in columns:
            await db.run(f"ALTER TABLE sessions DROP COLUMN {name}")
    await db.run("ALTER TABLE runner_channels RENAME TO old_runner_channels")
    await db.run("""CREATE TABLE runner_channels (
        owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
        channel TEXT NOT NULL CHECK(channel='general'),
        connected INTEGER NOT NULL CHECK(connected IN (0,1)), PRIMARY KEY(owner_id,channel))""")
    await db.run("INSERT INTO runner_channels SELECT * FROM old_runner_channels WHERE channel='general'")
    await db.run("DROP TABLE old_runner_channels")
    await db.run("DELETE FROM tool_auto_load WHERE channel='instant'")
    await db.run("""UPDATE vault_links SET mode='ask',conditions='{}',revision=hex(randomblob(16))
                    WHERE json_extract(conditions,'$.channel')='instant'""")
    for row in await db.all("SELECT owner_id,rules FROM tool_rules"):
        rules = json.loads(row["rules"])
        before = encoded(rules)
        for rule in rules.values():
            rule.pop("instant", None)
            if "links" in rule:
                rule["links"] = [ch for ch in rule["links"] if ch != "instant"]
        if before != encoded(rules):
            await db.run("UPDATE tool_rules SET rules=?,revision=revision+1 WHERE owner_id=?",
                         (encoded(rules), row["owner_id"]))
    for table in ("session_tools", "session_version_entries", "session_documents", "tool_install_receipts", "tool_jobs", "scheduled_tool_runs",
                  "tool_trash", "tool_invocations"):
        await db.run(f"UPDATE {table} SET channel='general' WHERE channel='instant'")
    await db.run("""INSERT INTO tool_daily SELECT owner_id,tool_id,'general',day,calls,successes,elapsed,last_used
                    FROM tool_daily WHERE channel='instant' ON CONFLICT(owner_id,tool_id,channel,day)
                    DO UPDATE SET calls=calls+excluded.calls,successes=successes+excluded.successes,
                    elapsed=elapsed+excluded.elapsed,last_used=max(last_used,excluded.last_used)""")
    await db.run("DELETE FROM tool_daily WHERE channel='instant'")
    await db.run("""INSERT OR IGNORE INTO tool_request_days SELECT owner_id,tool_id,'general',day,request_hash
                    FROM tool_request_days WHERE channel='instant'""")
    await db.run("DELETE FROM tool_request_days WHERE channel='instant'")
    for table in ("schedules", "scheduled_tool_runs"):
        for path, value in (("$.tool.delivery", "inbox"), ("$.execution_channel", "general")):
            await db.run(f"""UPDATE {table} SET spec=json_set(spec,?,?)
                             WHERE json_extract(spec,?)='instant'""", (path, value, path))
    # Retain historical messages but do not send any outstanding unsolicited notifications.
    await db.run("UPDATE automation_messages SET pushed=1 WHERE kind='proactive' AND pushed=0")
    await db.run("""DELETE FROM notification_events WHERE turn_id IN
                    (SELECT turn_id FROM automation_messages WHERE kind='proactive')""")
    await db.run("""UPDATE automation_settings SET config=json_remove(config,'$.proactive','$.start','$.end',
        '$.maximum','$.gap','$.interval','$.wait_reply','$.recent','$.memory','$.guidance','$.notify_ai')""")
    for column in await db.all("PRAGMA table_info(automation_settings)"):
        if column["name"] in {"checked", "sent", "today", "count"}:
            await db.run(f"ALTER TABLE automation_settings DROP COLUMN {column['name']}")
    await upgrade_defaults(db)


async def upgrade_defaults(db):
    # Match only complete shipped lines. Leave personalized instructions and memory untouched.
    import hashlib
    from pathlib import Path
    from . import service_workspace
    from .service_documents import persist_instructions
    from .service_cache import invalidate_service_cache

    replacements = json.loads(Path(__file__).with_name("v56-defaults.json").read_text())
    def replace(raw, changes):
        lines = []
        for line in raw.splitlines(keepends=True):
            text = line.rstrip("\r\n")
            key = hashlib.sha256(text.encode()).hexdigest()
            replacement = changes.get(key, text)
            if replacement is not None:
                lines.append(replacement + line[len(text):])
        return "".join(lines)

    context = db.general_context
    for row in await db.all("SELECT owner_id FROM clients"):
        owner = row["owner_id"]
        for name in general_context.KNOWLEDGE_DOCUMENTS:
            changes = replacements.get("workspace/" + name, {})
            if name == general_context.AGENTS:
                changes = {**changes, **replacements["workspace/legacy-agent.md"]}
            raw = context.markdown(owner, name) if changes else None
            if raw and (updated := replace(raw, changes)) != raw:
                document_files.publish(db, context.scope(owner), {name: raw}, {name: updated})
    for item in await db.all("""SELECT owner_id,registration_id FROM managed_services
                                UNION ALL SELECT owner_id,connection_id FROM service_connections"""):
        owner, reg = item["owner_id"], item["registration_id"]
        root = service_workspace.directory(db, owner, reg)
        name = general_context.AGENTS
        raw = document_files.read(root, name) if root.is_dir() else None
        if raw and (updated := replace(raw, replacements["service/AGENTS.md"])) != raw:
            row = await service_workspace.registration(db, owner, reg)
            document_files.publish(db, root, {name: raw}, {name: updated})
            await persist_instructions(db, owner, reg, row["connected"], row["revision"], raw, updated, "일반 대화 전환")
            await invalidate_service_cache(db, owner, row["service_id"])
