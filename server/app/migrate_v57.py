"""Move existing Plan links and chat defaults within Store.open's startup transaction."""


async def migrate(db):
    columns = {r["name"] for r in await db.all("PRAGMA table_info(sessions)")}
    if "tool_signature" not in columns:
        await db.run("ALTER TABLE sessions RENAME COLUMN service_tool_signature TO tool_signature")

    await db.run("""INSERT INTO general_model_settings
        (owner_id, default_backend, default_model, default_reasoning_effort,
         auxiliary_backend, auxiliary_model, auxiliary_reasoning_effort)
        SELECT owner_id, default_backend, default_model, default_reasoning_effort,
               auxiliary_backend, auxiliary_model, auxiliary_reasoning_effort
        FROM general_cache_settings WHERE true ON CONFLICT(owner_id) DO NOTHING""")

    if await db.one("""SELECT 1 FROM service_batch_parts b JOIN chat_plans p ON p.turn_id=b.batch_turn_id
        JOIN turns root ON root.turn_id=p.turn_id JOIN turns step ON step.turn_id=b.part_turn_id
        WHERE root.session_id<>step.session_id OR root.turn_id=step.turn_id LIMIT 1"""):
        raise ValueError("invalid_plan_step_session")

    # Include review (negative positions), external dispatch and summary steps.
    # Do not synthesize missing steps for cancelled plans or replay any action.
    await db.run("""INSERT INTO plan_steps(plan_id,turn_id,position,target,display_name)
        SELECT b.batch_turn_id,b.part_turn_id,b.position,b.service_id,b.display_name
        FROM service_batch_parts b JOIN chat_plans p ON p.turn_id=b.batch_turn_id""")
    # Move only the old relationships. Neither source nor child turns are deleted.
    await db.run("DELETE FROM service_batch_parts WHERE batch_turn_id IN (SELECT turn_id FROM chat_plans)")
    await db.run("DELETE FROM service_batches WHERE turn_id IN (SELECT turn_id FROM chat_plans) AND general_reply=''")

    # The previous table had one UNIQUE child constraint for both kinds of turn.
    for action in ("INSERT", "UPDATE"):
        await db.run(f"""CREATE TRIGGER IF NOT EXISTS plan_child_{action} BEFORE {action} ON plan_steps
            WHEN NEW.plan_id=NEW.turn_id OR EXISTS (
                SELECT 1 FROM service_batch_parts WHERE part_turn_id=NEW.turn_id
            ) OR NOT EXISTS (
                SELECT 1 FROM turns root JOIN turns child USING(session_id)
                WHERE root.turn_id=NEW.plan_id AND child.turn_id=NEW.turn_id
            ) BEGIN SELECT RAISE(ABORT,'invalid_plan_step'); END""")
        await db.run(f"""CREATE TRIGGER IF NOT EXISTS batch_child_{action} BEFORE {action} ON service_batch_parts
            WHEN EXISTS (SELECT 1 FROM plan_steps WHERE turn_id=NEW.part_turn_id)
            BEGIN SELECT RAISE(ABORT,'duplicate_child_turn'); END""")
