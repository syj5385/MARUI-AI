"""Catalog upgrades use stored identities, never display names or package text."""
import json
import sqlite3
from unittest.mock import patch

import pytest

from app import migrate_v58, skill_files, skill_history, tool_history
from app.legacy_skills import BANK_SKILL_ID
from app.migrate_legacy import upgrade
from app.store import Store
from test_gateway import KEY, OTHER, sample_skill, server

PROFILE = '{ "methods": ["A", "B"], "설정": {"한도": 0} }'


async def old_catalog(db):
    async def initialize():
        await upgrade(db, 0)
        await migrate_v58.migrate(db)
        await db.run("PRAGMA user_version=58")

    with patch.object(db, "_initialize", initialize):
        await db.open()
    try:
        async with db.tx():
            for owner, sid, value in [
                ("a", BANK_SKILL_ID, PROFILE),
                ("b", BANK_SKILL_ID, '{"other":true}'),
                ("c", "skill_" + "f"*32, None),
                ("d", "unrelated", PROFILE),
            ]:
                await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES(?,?,'user',1)",(owner,owner))
                skill = sample_skill() | {"id":sid, "name":"가계부"}
                await skill_files.save(db, owner, 9, [skill], origins={sid:"import"})
                await db.run("UPDATE skill_catalogs SET ledger_profile=? WHERE owner_id=?", (value,owner))
        return await db.all("SELECT owner_id,skills,revision FROM skill_catalogs ORDER BY owner_id")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_v59_identity_settings_and_removal(tmp_path):
    db = Store(tmp_path)
    before = await old_catalog(db)
    for _ in range(2):
        await db.open()
        try:
            assert (await db.one("PRAGMA user_version"))["user_version"] == 59
            assert "ledger_profile" not in {c["name"] for c in await db.all("PRAGMA table_info(skill_catalogs)")}
            assert before == await db.all("SELECT owner_id,skills,revision FROM skill_catalogs ORDER BY owner_id")
            assert (await db.one("SELECT settings FROM skill_settings WHERE owner_id='a'"))["settings"] == PROFILE
            assert await skill_files.settings(db,"b",BANK_SKILL_ID) == {"other":True}
            assert not await db.one("SELECT 1 FROM skill_settings WHERE owner_id='c'")
            assert await skill_files.settings(db,"d","unrelated") == {}
            assert await skill_files.settings(db,"d",BANK_SKILL_ID) == json.loads(PROFILE)
            assert await skill_history.origin(db, "a", BANK_SKILL_ID) == "import"
            assert skill_history.initial(BANK_SKILL_ID) == "unknown"
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()

    await db.open()
    try:
        async with db.tx():
            item, = (await skill_files.load(db,"a"))["skills"]
            old, = tool_history.scripts("a",[item])
            renamed = item | {"name":"새 이름"}
            await skill_files.save(db,"a",10,[renamed])
            new, = tool_history.scripts("a",[renamed])
            assert (old.tool_id,old.version) == (new.tool_id,new.version)
            assert await skill_files.settings(db,"a",BANK_SKILL_ID) == json.loads(PROFILE)
            await skill_files.save(db,"a",11,[renamed | {"id":"replacement"}])
            assert not await db.one("SELECT 1 FROM skill_settings WHERE owner_id='a'")
            assert await skill_files.settings(db,"b",BANK_SKILL_ID) == {"other":True}
            await db.run("DELETE FROM clients WHERE owner_id='b'")
            assert not await db.one("SELECT 1 FROM skill_settings WHERE owner_id='b'")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_v59_atomic_rollback(tmp_path):
    db = Store(tmp_path)
    await old_catalog(db)
    run = db.run

    async def fail(sql, *args):
        if sql == "PRAGMA user_version=59":
            raise sqlite3.OperationalError("injected")
        return await run(sql,*args)

    with patch.object(db,"run",fail), pytest.raises(sqlite3.OperationalError,match="injected"):
        await db.open()
    conn = sqlite3.connect(tmp_path/"gateway.sqlite3")
    try:
        assert conn.execute("PRAGMA user_version").fetchone() == (58,)
        assert conn.execute("SELECT ledger_profile FROM skill_catalogs WHERE owner_id='a'").fetchone() == (PROFILE,)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='skill_settings'").fetchone()
    finally:
        conn.close()
    await db.open()
    try:
        assert await skill_files.settings(db,"a",BANK_SKILL_ID) == json.loads(PROFILE)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_only_previously_assigned_ids_are_editable(server):
    db = server.gateway.db
    item = {"name":"등록 문서","content":"# 예시","files":[],"id":"old_catalog-id"}
    async with db.tx():
        await skill_files.save(db,"first",1,[item])
    route="/v1/skills"
    saved = await server.put(route,headers=KEY,json={"revision":1,"skills":[item | {"name":"변경"}]})
    assert saved.status_code == 200
    assert saved.json()["skills"][0]["id"] == item["id"]
    for sid in (item["id"],"../bad",BANK_SKILL_ID):
        response=await server.put(route,headers=OTHER,json={"revision":0,"skills":[item | {"id":sid}]})
        assert response.status_code == 422
