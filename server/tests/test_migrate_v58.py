"""Upgrade from R-3 without routing a private request into a general chat."""
import json
import sqlite3

import pytest

from app import migrate_v58
from app.store import Store
from legacy_db import open_v57
from test_general_core import seed


async def structure(db):
    return {r["name"]: " ".join(r["sql"].split()) for r in await db.all(
        "SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")}


@pytest.mark.asyncio
async def test_upgrade_matches_new_database_and_preserves_general_state(tmp_path):
    fresh = Store(tmp_path / "fresh")
    await fresh.open()
    try:
        expected = await structure(fresh)
        assert not set(migrate_v58.RETIRED_TABLES).intersection(expected)
        for table, removed in migrate_v58.RETIRED_COLUMNS.items():
            assert not set(removed).intersection(r["name"] for r in await fresh.all(f"PRAGMA table_info({table})"))
    finally:
        await fresh.close()

    db = Store(tmp_path / "upgrade")
    await open_v57(db)
    try:
        async with db.tx():
            await seed(db)
            await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at)
                VALUES('r','one','old','other','test',1,1)""")
            await db.run("UPDATE sessions SET managed_service_id='r' WHERE session_id='other'")
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds,service_connection_id)
                VALUES('connected','one','test','active',0,0,0,60,NULL)""")
            await db.run("INSERT INTO service_connections VALUES('c','one','old','hash','connected')")
            await db.run("UPDATE sessions SET service_connection_id='c' WHERE session_id='connected'")
            await db.run("UPDATE turns SET status='running' WHERE turn_id='foreign'")
            await db.run("INSERT INTO service_batches VALUES('batch','saved')")
            await db.run("INSERT INTO service_batch_parts VALUES('batch','part',0,'old','old')")
            await db.run("INSERT INTO plan_steps VALUES('p','step',0,'general','조회')")
            task = dict(request="read", after=[], source="read", approach="read")
            await db.run("UPDATE chat_plans SET phase='approval',tasks=? WHERE turn_id='p'",
                         (json.dumps([dict(task, service_id="general",intent="answer",cache_tier="short")]),))
            await db.run("INSERT INTO general_model_settings(owner_id,default_model) VALUES('one','custom')")
            await db.run("INSERT INTO tool_rules VALUES('one',3,?)",
                         (json.dumps({"a":{"links":["general"],"services":{"old":"always"}}}),))
            await db.run("INSERT INTO vault_items VALUES('one','i','a','test','[]',?,'r',NULL)",(b"fixture",))
            for scope in ("chat","service:r"):
                await db.run("INSERT INTO vault_links VALUES('one','a',?,'x','i','stamp','ask','{}','rev')",(scope,))
            await db.run("""INSERT INTO scheduled_tool_runs(id,session_id,title,spec,marker,created,state,detail,version,channel,target,delivery)
                VALUES('run','other','old','{}','x',0,'queued','','v','service:r','a','pending')""")
            await db.run("""INSERT INTO tool_jobs(job_id,owner_id,session_id,request_id,tool_id,version,name,channel,backend,
                priority,created,expires,timeout,status,approval,background,bridge)
                VALUES('job','one','other','req','a','v','test','service:r','codex',1,0,99,5,'running','',0,0)""")
    finally:
        await db.close()

    for _ in range(2):
        await db.open()
        try:
            assert await structure(db) == expected
            assert not await db.all("PRAGMA foreign_key_check")
            assert await db.one("PRAGMA integrity_check") == {"integrity_check":"ok"}
            assert await db.all("SELECT session_id FROM sessions WHERE NOT archived") == [{"session_id":"chat"}]
            assert await db.one("SELECT 1 FROM turns WHERE archived AND turn_id='foreign' AND status='unknown'")
            assert await db.one("SELECT 1 FROM turns WHERE archived AND turn_id='part' AND output='saved'")
            assert await db.one("SELECT 1 FROM turns WHERE NOT archived AND turn_id='batch' AND output='saved'")
            assert await db.one("SELECT 1 FROM plan_steps WHERE turn_id='step'")
            assert json.loads((await db.one("SELECT tasks FROM chat_plans WHERE phase='approval'"))["tasks"]) == [task]
            assert await db.one("SELECT 1 FROM general_model_settings WHERE default_model='custom'")
            assert await db.all("SELECT scope FROM vault_links") == [{"scope":"chat"}]
            assert json.loads((await db.one("SELECT rules FROM tool_rules"))["rules"]) == {"a":{"links":["general"]}}
            assert await db.one("SELECT 1 FROM tool_jobs WHERE cancel AND status='unknown'")
            assert not await db.one("SELECT 1 FROM unfinished_tool_runs")
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_ddl_failure_leaves_v57_intact(tmp_path,monkeypatch):
    db = Store(tmp_path)
    await open_v57(db)
    before = await structure(db)
    await db.close()
    run = db.run

    async def fail(sql, *args):
        if sql == "DROP TABLE managed_services":
            raise sqlite3.OperationalError("fixture failure")
        return await run(sql, *args)

    with monkeypatch.context() as patch:
        patch.setattr(db, "run", fail)
        with pytest.raises(sqlite3.OperationalError, match="fixture failure"):
            await db.open()
    conn = sqlite3.connect(tmp_path / "gateway.sqlite3")
    try:
        assert conn.execute("PRAGMA user_version").fetchone() == (57,)
        assert set(before) == {n for n, in conn.execute(
            "SELECT name FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'")}
    finally:
        conn.close()
    await db.open()
    await db.close()
