"""Quiesce old work on upgrade. Never reissue an uncertain external operation."""
import time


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
    await db.run("""UPDATE schedules SET status='paused',pause_until=NULL,retry_at=NULL
        WHERE status IN ('active','paused') AND (
          json_extract(spec,'$.kind')='service' OR json_extract(spec,'$.service_id') IS NOT NULL
          OR COALESCE(json_extract(spec,'$.execution_channel'),'general')<>'general'
          OR session_id IN (SELECT session_id FROM sessions WHERE managed_service_id IS NOT NULL
              OR service_connection_id IS NOT NULL OR marui_seen_at IS NOT NULL))""")
    # Previously loaded threads can contain obsolete tools and dispatch instructions.
    await db.run("""UPDATE sessions SET tool_signature='unconfirmed-interrupt'
        WHERE managed_service_id IS NULL AND service_connection_id IS NULL
        AND EXISTS(SELECT 1 FROM turns t WHERE t.session_id=sessions.session_id
                   AND (t.service_route_config IS NOT NULL OR t.marui_policy IS NOT NULL))""")
