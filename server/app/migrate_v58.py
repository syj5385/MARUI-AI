"""Retire private channels inside the same transaction as the schema version change."""
import json
import time

RETIRED_TABLES = (
    "terminal_activity", "service_tasks", "service_response_cache", "service_batch_parts",
    "service_batches", "ledger_drafts", "skill_state", "tool_remote", "managed_service_profiles",
    "connected_service_settings", "marui_requests", "service_tool_switch", "general_cache_settings",
    "document_history", "markdown_grants", "terminal_storage_scopes", "terminal_storage_cleanup", "managed_services", "service_connections",
)
RETIRED_COLUMNS = {
    "sessions": ("managed_service_id", "service_connection_id", "marui_seen_at", "service_config_revision"),
    "turns": ("service_task_id", "marui_request_id", "marui_auto_route", "marui_policy", "service_route_config"),
    "clients": ("marui_execution", "ledger_execution", "service_development_access", "shell_access"),
    "work_reports": ("task_id",),
    "tool_development_settings": ("service_register",),
}


async def retire(db):
    now = time.time()
    # Preserve source messages, receipts, account references and plan evidence.
    await db.run("""UPDATE chat_plans SET phase='cancelled'
        WHERE phase IN ('approval','executing','planning','summarizing') AND (
          EXISTS (SELECT 1 FROM plan_steps p WHERE p.plan_id=chat_plans.turn_id
                  AND p.target NOT IN ('general','summary','review'))
          OR EXISTS (SELECT 1 FROM json_each(chat_plans.tasks) step
              WHERE json_extract(step.value,'$.service_id') IS NOT 'general'
              OR json_extract(step.value,'$.managed_search') IS NOT NULL
              OR json_extract(step.value,'$.intent') IS NOT 'answer'))""")
    await db.run("""UPDATE turns SET status='unknown',error='channel_retired',completed_at=?
        WHERE status IN ('queued','running') AND (
          service_task_id IS NOT NULL OR marui_request_id IS NOT NULL
          OR session_id IN (SELECT session_id FROM sessions WHERE managed_service_id IS NOT NULL
                OR service_connection_id IS NOT NULL OR marui_seen_at IS NOT NULL)
          OR (plan_mode IS NULL AND service_route_config IS NOT NULL)
          OR turn_id IN (SELECT turn_id FROM chat_plans WHERE phase='cancelled')
          OR turn_id IN (SELECT turn_id FROM automation_messages WHERE kind='service')
          OR turn_id IN (SELECT p.turn_id FROM plan_steps p JOIN chat_plans c ON c.turn_id=p.plan_id
                         WHERE c.phase='cancelled'))""", (now,))
    # Previously loaded threads can contain obsolete tools and dispatch instructions.
    await db.run("""UPDATE sessions SET tool_signature='unconfirmed-interrupt'
        WHERE managed_service_id IS NULL AND service_connection_id IS NULL
        AND EXISTS(SELECT 1 FROM turns t WHERE t.session_id=sessions.session_id
                   AND (t.service_route_config IS NOT NULL OR t.marui_policy IS NOT NULL))""")


async def migrate(db):
    await retire(db)
    # Keep historical content under its original owner, outside chat and execution.
    for table in ("sessions", "turns"):
        await db.run(f"ALTER TABLE {table} ADD COLUMN archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1))")
    await db.run("""UPDATE sessions SET archived=1 WHERE managed_service_id IS NOT NULL
        OR service_connection_id IS NOT NULL OR marui_seen_at IS NOT NULL
        OR session_id IN (SELECT session_id FROM managed_services UNION SELECT session_id FROM service_connections)""")
    await db.run("""UPDATE turns SET archived=1 WHERE service_task_id IS NOT NULL OR marui_request_id IS NOT NULL
        OR session_id IN (SELECT session_id FROM sessions WHERE archived)
        OR turn_id IN (SELECT turn_id FROM automation_messages WHERE kind='service')
        OR turn_id IN (SELECT part_turn_id FROM service_batch_parts)""")
    await db.run("""UPDATE turns SET status='unknown', error='channel_retired',completed_at=strftime('%s','now')
        WHERE archived AND status IN ('queued','running')""")
    await db.run("""UPDATE schedules SET status='cancelled',pause_until=NULL,retry_at=NULL
        WHERE status IN ('active','paused') AND (json_extract(spec,'$.kind')='service' OR json_extract(spec,'$.service_id') IS NOT NULL
        OR json_extract(spec,'$.relay') OR COALESCE(json_extract(spec,'$.execution_channel'),'general')<>'general'
        OR session_id IN (SELECT session_id FROM sessions WHERE archived))""")
    await db.run("""UPDATE schedules SET spec=json_remove(spec,'$.relay','$.service_id')
        WHERE status<>'retired' AND (json_type(spec,'$.relay') IS NOT NULL OR json_type(spec,'$.service_id') IS NOT NULL)""")
    await db.run("DELETE FROM vault_links WHERE scope LIKE 'service:%'")
    await db.run("DELETE FROM tool_auto_load WHERE channel LIKE 'service:%'")
    for row in await db.all("SELECT owner_id,rules FROM tool_rules"):
        rules = json.loads(row["rules"])
        if any("services" in value for value in rules.values()):
            for value in rules.values():
                value.pop("services", None)
            await db.run("UPDATE tool_rules SET rules=? WHERE owner_id=?", (json.dumps(rules, ensure_ascii=False), row["owner_id"]))

    await db.run("""UPDATE tool_jobs SET status='unknown',cancel=1,error='channel_retired',finished=strftime('%s','now')
        WHERE finished IS NULL AND (channel LIKE 'service:%' OR session_id IN (SELECT session_id FROM sessions WHERE archived)
            OR turn_id IN (SELECT turn_id FROM turns WHERE archived OR error='channel_retired'))""")
    await db.run("""UPDATE scheduled_tool_runs SET delivery='none',state=CASE WHEN finished IS NULL THEN 'unknown' ELSE state END,
        finished=COALESCE(finished,strftime('%s','now')) WHERE channel LIKE 'service:%'
        OR session_id IN (SELECT session_id FROM sessions WHERE archived)
        OR job_id IN (SELECT job_id FROM tool_jobs WHERE error='channel_retired')""")
    for plan in await db.all("SELECT turn_id,tasks FROM chat_plans WHERE phase IN ('approval','planning','executing','summarizing')"):
        tasks = json.loads(plan["tasks"])
        for task in tasks:
            for key in ("service_id", "intent", "cache_tier"):
                task.pop(key, None)
        await db.run("UPDATE chat_plans SET tasks=? WHERE turn_id=?", (json.dumps(tasks,ensure_ascii=False),plan["turn_id"]))
    await db.run("UPDATE automation_messages SET pushed=1,seen=1 WHERE turn_id IN (SELECT turn_id FROM turns WHERE archived)")
    await db.run("DELETE FROM migration_markers WHERE name='general-only-v1'")
    await db.run("DROP VIEW turn_parts")
    for name in ("clear_managed_services_document_history", "clear_service_connections_document_history",
                 "vault_service_removed", "batch_child_INSERT", "batch_child_UPDATE"):
        await db.run(f"DROP TRIGGER IF EXISTS {name}")
    for action in ("INSERT", "UPDATE"):
        await db.run(f"DROP TRIGGER IF EXISTS plan_child_{action}")
        await db.run(f"""CREATE TRIGGER plan_child_{action} BEFORE {action} ON plan_steps
            WHEN NEW.plan_id=NEW.turn_id OR NEW.target NOT IN ('general','review','summary') OR NOT EXISTS (
                SELECT 1 FROM turns root JOIN turns child USING(session_id)
                WHERE root.turn_id=NEW.plan_id AND child.turn_id=NEW.turn_id
                AND NOT root.archived AND NOT child.archived
            ) BEGIN SELECT RAISE(ABORT,'invalid_plan_step'); END""")
    for table, columns in RETIRED_COLUMNS.items():
        for column in columns:
            await db.run(f"ALTER TABLE {table} DROP COLUMN {column}")
    for table in RETIRED_TABLES:
        await db.run(f"DROP TABLE {table}")
    if await db.one("PRAGMA foreign_key_check"):
        raise ValueError("invalid_foreign_keys_after_v58")
