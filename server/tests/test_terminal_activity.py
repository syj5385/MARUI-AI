import pytest

from app.store import Store
from app.terminal_activity import activity


@pytest.mark.asyncio
async def test_historical_activity_is_scoped_and_resumable(tmp_path):
    db = Store(tmp_path / "state")
    await db.open()
    try:
        await db.run("INSERT INTO clients(owner_id, token_hash, role, created_at) VALUES('owner','hash','user',0)")
        await db.run("""INSERT INTO sessions(session_id, owner_id, model, status, created_at, updated_at,
            last_used_at, ttl_seconds) VALUES('source','owner','test','ready',0,0,0,3600)""")
        await db.run("""INSERT INTO managed_services(registration_id, owner_id, service_id, model,
            created_at, updated_at) VALUES('reg','owner','terminal','test',0,0)""")
        for task in ("a", "b"):
            await db.run("""INSERT INTO turns(turn_id, session_id, status, request_id, created_at)
                VALUES(?, 'source','completed',?,0)""", (task, task))
            await db.run("""INSERT INTO service_tasks(task_id, owner_id, registration_id, service_id,
                source_session_id, source_turn_id, request_id, message, status, created_at)
                VALUES(?, 'owner','reg','terminal','source',?,?,'example','completed',0)""", (task, task, task))
        for task, message in [("a", "started"), ("b", "other"), ("a", "finished")]:
            await db.run("INSERT INTO terminal_activity(task_id, at, text) VALUES(?, 0, ?)", (task, message))
        rows = await activity(db, "a")
        assert [row["text"] for row in rows] == ["started", "finished"]
        assert await activity(db, "a", after=rows[0]["id"]) == rows[1:]
        assert await activity(db, None) == []
    finally:
        await db.close()
