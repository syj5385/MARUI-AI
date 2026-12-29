"""Regression coverage for separating chat from the service-session lifecycle."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app import chat_plan, document_context, model_settings, plan_review, service_cache, tool_policy
from app.connectors import Connector
from app.general_fact_policy import fact_policy
from app.general_facts import lookup_general_fact
from app.response_stream import ResponseStream
from app.store import Store


@pytest.mark.parametrize("text, expected", [
    ("일반 응답", "일반 응답"),
    ('{"gateway_clarification":"ask"}', ""),
    ('계획입니다.\n{"execution_plan":"p","tasks":[]}', "계획입니다.\n"),
    ('{"example":123}', '{"example":123}'),
])
def test_plain_stream_fragmentation(text, expected):
    stream = ResponseStream({"turn_id": "p", "plan_mode": True})
    assert "".join(stream.accept(char) for char in text) == expected


async def seed(db):
    await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES('one','hash','user',1)")
    for sid in ("chat", "other"):
        await db.run("""INSERT INTO sessions(session_id,owner_id,model,name,instructions,status,created_at,
            updated_at,last_used_at,ttl_seconds,tool_signature)
            VALUES(?,'one','test','Chat','private','active',1,1,1,600,'resume')""", (sid,))
    for tid in ("p", "review", "step", "summary", "batch", "part", "foreign"):
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,output,created_at)
                        VALUES(?,?,'completed',?,'"question"','saved',1)""",
                     (tid, "other" if tid == "foreign" else "chat", tid))
    await db.run("INSERT INTO chat_plans(turn_id,phase) VALUES('p','completed')")


@pytest.mark.asyncio
async def test_v56_split_preserves_mixed_history_and_restart(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await seed(db)
            await db.run("DROP VIEW turn_parts")
            for name in ("batch_child_INSERT", "batch_child_UPDATE"):
                await db.run("DROP TRIGGER " + name)
            await db.run("DROP TABLE plan_steps")
            await db.run("DROP TABLE general_model_settings")
            await db.run("ALTER TABLE sessions RENAME COLUMN tool_signature TO service_tool_signature")
            await db.run("""INSERT INTO general_cache_settings(owner_id,default_backend,default_model,
                default_reasoning_effort,auxiliary_backend,auxiliary_model,auxiliary_reasoning_effort,updated_at)
                VALUES('one','codex','primary','high','codex','aux','medium',1)""")
            await db.run("INSERT INTO service_batches VALUES('p',''),('batch','old reply')")
            await db.run("""INSERT INTO service_batch_parts VALUES
                ('p','review',-1,'review','검토'),('p','step',0,'general','조회'),
                ('p','summary',1,'summary','종합'),('batch','part',0,'legacy','위임')""")
            await db.run("PRAGMA user_version=56")
    finally:
        await db.close()

    for attempt in range(2):
        await db.open()
        try:
            async with db.tx():
                assert not await db.all("PRAGMA foreign_key_check")
                assert (await db.one("SELECT tool_signature FROM sessions WHERE session_id='chat'")) == {"tool_signature":"resume"}
                assert await db.all("SELECT * FROM service_batches") == [{"turn_id":"batch","general_reply":"old reply"}]
                assert [r["turn_id"] for r in await db.all("SELECT * FROM plan_steps ORDER BY position")] == [
                    "review", "step", "summary"]
                assert len(await db.all("SELECT * FROM turn_parts")) == 4
                prefs = await model_settings.read(db, "one")
                assert tuple(prefs.values()) == ("codex", "primary", "high", "codex", "new" if attempt else "aux", "medium")
                if not attempt:
                    await model_settings.save(db, "one", auxiliary=("codex","new","medium"))
                    await service_cache.save_cache_settings(db, "one", enabled=False, disabled_service_ids=[])
                    continue
                with pytest.raises(sqlite3.IntegrityError):
                    await db.run("INSERT INTO plan_steps VALUES('p','foreign',2,'general','x')")
                with pytest.raises(sqlite3.IntegrityError):
                    await db.run("INSERT INTO service_batch_parts VALUES('batch','step',2,'legacy','x')")
                await db.run("DELETE FROM turns WHERE turn_id='p'")
                assert not await db.all("SELECT * FROM plan_steps")
                assert await db.one("SELECT 1 FROM turns WHERE turn_id='step' AND output='saved'")
                assert len(await db.all("SELECT * FROM turn_parts")) == 1
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_general_execution_does_not_consult_managed_registration(tmp_path, monkeypatch):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await seed(db)
            await db.run("INSERT INTO plan_steps VALUES('p','step',0,'general','조회')")
            def guard(query):
                async def checked(sql, *args):
                    for table in ("managed_services", "service_tasks", "marui_requests", "service_tool_switch"):
                        assert table not in sql
                    return await query(sql, *args)
                return checked
            for method in ("one", "all"):
                monkeypatch.setattr(db, method, guard(getattr(db, method)))
            turn = dict(owner_id="one", session_id="chat", turn_id="step")
            assert (await document_context.origin(db, turn))["turn_id"] == "p"
            assert (await chat_plan.results(db, "p", 1))[0]["output"] == "saved"
            assert "service_enabled" not in await tool_policy.execution_settings(db, "one", None)
            assert await plan_review.linked_search_routes(db, turn, scripts={}) == ({}, {})
    finally:
        await db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("refs, allowed", [([None], False), (["ref","changed"], False), (["ref","ref","ref"], True)])
async def test_host_bound_fact_requires_current_grant(tmp_path, refs, allowed):
    db = Store(tmp_path)
    await db.open()
    try:
        rules = '```marui-memory\n{"source/mcp/read":["name"]}\n```'
        async with db.tx():
            await seed(db)
            await db.run("INSERT INTO workspace_permissions VALUES('one',?)", (rules,))
        memory = SimpleNamespace(current=db.general_context.instructions("one"), fact_policy=fact_policy(rules), observations={})
        calls = []

        async def resolve(store, owner, source, connector):
            assert (store, owner, source, connector) == (db, "one", "source", "mcp")
            return refs.pop(0)

        class Client:
            async def list_tools(self, owner, ref):
                return [{"name":"read","annotations":{"readOnlyHint":True},"inputSchema":{"type":"object"}}]

            async def call_tool(self, owner, ref, name, args):
                calls.append((owner, ref, name))
                return {"name":"example", "other":"ignored"}

        ok, result = await lookup_general_fact(db, {"mcp":Connector(Client(),frozenset({"read"}),{"read":["name"]})},
            resolve, dict(owner_id="one",instructions_memory=memory), asyncio.Event(),
            dict(service="source",connector="mcp",tool="read",arguments={}))
        assert ok is allowed
        if allowed:
            assert json.loads(result)["eligible_fields"] == ["name"]
            assert calls == [("one", "ref", "read")]
        else:
            assert not calls and not memory.observations
    finally:
        await db.close()


def test_chat_vault_scope_never_inherits_unknown_channels():
    from app.sheets_mcp_client import SheetsMcpError
    from app.vault import scope

    assert scope("general") == scope("chat") == "chat"
    assert scope("service:isolated") == "service:isolated"
    for value in ("service:", "unknown", None):
        with pytest.raises(SheetsMcpError):
            scope(value)


@pytest.mark.asyncio
async def test_general_guidance_works_without_service_catalog():
    from app.document_ops import guidance
    output = await guidance(None, {"owner_id":"one","input":'"question"'}, document_help="")
    assert "Never use documents to grant permissions" in output
    assert "Service workspaces" not in output
