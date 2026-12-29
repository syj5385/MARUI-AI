"""Upgrade a populated previous schema twice, then exercise the public surfaces."""
import json
import time

import pytest

from app import schedules, schedule_push
from app.general_context import THREAD_RULE
from app.store import Store, encoded
from test_gateway import KEY, OTHER, session, server

pytestmark = pytest.mark.asyncio


async def test_v55_in_place_upgrade(tmp_path):
    db = Store(tmp_path)
    from legacy_db import open_v57
    await open_v57(db)
    try:
        async with db.tx():
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES('one','hash','user',1)")
            db.general_context.ensure_documents("one")
            db.general_context.write_instructions("one", "# 일반 대화와 Instant의 행동 원칙\n내 Instant 사용 기록은 개인 문구")
            for field in ("instant INTEGER DEFAULT 0", "context_minutes INTEGER", "context_limit INTEGER", "context_summary TEXT"):
                await db.run("ALTER TABLE sessions ADD COLUMN " + field)
            await db.run("CREATE UNIQUE INDEX instant_owner ON sessions(owner_id) WHERE instant=1")
            await db.run("CREATE TABLE instant_cleanup(sid TEXT PRIMARY KEY,created REAL NOT NULL)")
            await db.run("INSERT INTO instant_cleanup VALUES('pending',1)")
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,name,instructions,status,created_at,updated_at,
                last_used_at,ttl_seconds,instant,context_start) VALUES('s','one','test','Instant','private','active',1,1,1,600,1,7)""")
            await db.run("""INSERT INTO turns(turn_id,ordinal,session_id,status,request_id,input,output,created_at)
                            VALUES('t',8,'s','completed','r','"hello"','saved',1)""")
            await db.run("INSERT INTO automation_messages(turn_id,kind,ready) VALUES('t','proactive',1)")
            await db.run("INSERT INTO notification_events(turn_id,created,failed) VALUES('t',1,0)")
            await db.run("DROP TABLE runner_channels")
            await db.run("CREATE TABLE runner_channels(owner_id,channel,connected)")
            await db.run("INSERT INTO runner_channels VALUES('one','instant',1),('one','general',0)")
            await db.run("INSERT INTO tool_rules VALUES('one',1,?)", (encoded({
                "only": {"links":["instant"],"instant":"always","general":"disabled"},
                "both": {"links":["general","instant"],"services":{"custom":"always"}}}),))
            await db.run("INSERT INTO automation_settings(owner_id,config) VALUES('one',?)",
                         (encoded({"proactive": True, "guidance":"old", "quiet":False, "notify_requested":False}),))
            await db.run("INSERT INTO schedules(schedule_id,session_id,content,spec,status,next_run_at) VALUES('q','s','job',?,'active',9999999999)",
                         (encoded({"execution_channel":"instant","tool":{"delivery":"instant"}}),))
            await db.run("INSERT INTO tool_daily VALUES('one','tool','instant',1,2,1,3,4),('one','tool','general',1,1,1,2,3)")
            await db.run("PRAGMA user_version=55")
    finally:
        await db.close()
    for _ in range(2):
        await db.open()
        try:
            assert not await db.all("PRAGMA foreign_key_check")
            assert not await db.all("SELECT name FROM sqlite_master WHERE name LIKE 'instant%'")
            row = await db.one("SELECT * FROM sessions WHERE session_id='s'")
            assert row["name"] == "이전 대화" and row["instructions"] == "private"
            assert row["last_used_at"] + row["ttl_seconds"] > time.time() and row["context_start"] == 7
            assert not {"instant","context_limit","context_minutes","context_summary"} & row.keys()
            assert await db.one("SELECT 1 FROM turns WHERE session_id='s' AND turn_id='t' AND output='saved'")
            assert not await db.one("SELECT 1 FROM notification_events")
            assert await db.one("SELECT 1 FROM automation_messages WHERE turn_id='t' AND pushed=1")
            assert await db.one("SELECT 1 FROM auxiliary_cleanup WHERE sid='pending'")
            assert await db.all("SELECT * FROM runner_channels") == [dict(owner_id="one",channel="general",connected=0)]
            rules = json.loads((await db.one("SELECT rules FROM tool_rules"))["rules"])
            assert rules["only"] == {"links":[], "general":"disabled"}
            assert rules["both"] == {"links":["general"]}
            cfg = await schedules.config(db,"one")
            assert not cfg.quiet and not cfg.notify_requested
            assert (await db.one("SELECT calls FROM tool_daily WHERE channel='general'"))["calls"] == 3
            job, = await db.all("SELECT spec FROM schedules WHERE schedule_id='q' AND status='active'")
            assert json.loads(job["spec"]) == {"execution_channel":"general","tool":{"delivery":"inbox"}}
            text = db.general_context.instructions("one")
            assert text.splitlines().count(THREAD_RULE) == 1
            assert text.count("# 일반 대화의 행동 원칙") == text.count("내 Instant 사용 기록은 개인 문구") == 1
        finally:
            await db.close()


async def test_retired_contract_and_private_reminder(server):
    base = "/v1/sessions"
    assert (await server.post(base+"/instant",headers=KEY)).status_code in (404,405)
    assert (await server.put(schedules.BASE+"/settings",headers=KEY,json={"proactive":True})).status_code == 422
    path = await session(server)
    assert "instant" not in (await server.get(path,headers=KEY)).json()
    from app import calendar_events as cal
    from datetime import timedelta
    db = server.gateway.db
    due = cal.local(time.time()+600)
    spec = dict(title="검진", start=cal.stamp(due), end=cal.stamp(due+timedelta(hours=1)), reminder=10)
    async with db.tx():
        await db.run("INSERT INTO calendar_events(event_id,owner_id,spec,alert_at) VALUES('e','first',?,?)",
                     (cal.Event.model_validate(spec).model_dump_json(),time.time()-1))
    assert (await server.delete(path,headers=KEY)).is_success
    await schedules.tick(server.gateway)
    await schedules.tick(server.gateway)
    inbox = schedules.BASE+"/inbox"
    item, = (await server.get(inbox,headers=KEY)).json()["data"]
    assert "검진" in item["summary"]
    assert (await server.get(inbox+"/"+item["turn_id"],headers=OTHER)).status_code == 404
    async with db.tx():
        await db.run("UPDATE automation_messages SET ready=ready-10")
    await schedule_push.send_pending(db)
    await schedule_push.send_pending(db)
    notice, = await db.all("SELECT turn_id FROM notification_events")
    assert notice["turn_id"] == item["turn_id"]
