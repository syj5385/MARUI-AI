"""Old clients cannot create work. Existing requests must not be replayed on upgrade."""
import json

import pytest

from app import interactive_view, markdown_edit, schedules
from app.store import Store
from test_gateway import KEY, server, session
from test_general_core import seed


@pytest.mark.asyncio
async def test_removed_contracts_and_general_chat(server):
    path = await session(server)
    for method, endpoint in [
        ("GET", "/v1/admin/services/catalog"),
        ("GET", "/v1/admin/keys/first/services"),
        ("POST", "/v1/managed-services"),
        ("POST", "/v1/service-connections/demo/start"),
        ("POST", "/v1/service-connections/demo/claim"),
        ("GET", "/v1/services/tasks/old"),
        ("GET", path + "/service-workspace"),
        ("POST", path + "/marui/requests"),
        ("POST", path + "/marui/claim"),
        ("DELETE", "/v1/settings/general/cache"),
    ]:
        assert (await server.request(method, endpoint, headers=KEY)).status_code == 404
    for field in ("marui_auto_route", "service_id"):
        response = await server.post(path+"/chat", headers=KEY, json={"message":"old",field:True})
        assert response.status_code == 422
    for header in ("X-Marui-Claim","X-Service-Token"):
        assert (await server.post(path+"/chat", headers=KEY | {header:"retired"}, json={"message":"old"})).status_code == 403
    rejected = await server.post(path+"/schedules",headers=KEY,json={
        "kind":"service", "service_id":"old", "content":"legacy", "title":"old","at":"2099-01-01T09:00"})
    assert rejected.status_code == 422
    assert not (await server.get(path+"/history",headers=KEY)).json()["data"]
    turn = await server.post(path+"/chat",headers=KEY,json={"message":"일반 대화"})
    assert turn.is_success and turn.json()["status"]=="completed"
    assert not {"service_batch","service_forward","marui_forward"}.intersection(turn.json())
    assert len((await server.get(path+"/history",headers=KEY)).json()["data"])==1
    assert "service_id" not in markdown_edit.PERSONAL_SCHEMA["properties"]
    assert interactive_view.parse(json.dumps({"actions":[{"id":"a","label":"old","service_id":"foo","message":"old"}]})) is None


@pytest.mark.asyncio
async def test_retired_sessions_hidden_with_original_history_intact(server):
    managed, connected, general = [await session(server) for _ in range(3)]
    db = server.gateway.db
    async with db.tx():
        sid = managed.split("/")[-1]
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at)
            VALUES('r','first','legacy',?,'test',1,1)""",(sid,))
        await db.run("UPDATE sessions SET managed_service_id='r' WHERE session_id=?", (sid,))
        sid = connected.split("/")[-1]
        await db.run("INSERT INTO service_connections VALUES('c','first','demo','inactive',?)",(sid,))
        await db.run("UPDATE sessions SET service_connection_id='c' WHERE session_id=?", (sid,))
    items=(await server.get("/v1/sessions",headers=KEY)).json()["data"]
    assert [item["session_id"] for item in items] == [general.split("/")[-1]]
    for old in (managed, connected):
        assert (await server.get(old,headers=KEY)).status_code==404
        assert (await server.post(old+"/chat",headers=KEY,json={"message":"blocked"})).status_code==404
        assert await db.one("SELECT 1 FROM sessions WHERE session_id=?",(old.split("/")[-1],))


@pytest.mark.asyncio
async def test_upgrade_quiesces_old_work_and_preserves_personal_rules(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await seed(db)
            await db.run("DELETE FROM migration_markers WHERE name='general-only-v1'")
            await db.run("""UPDATE chat_plans SET phase='executing',tasks=? WHERE turn_id='p'""",
                         (json.dumps([{"service_id":"demo","intent":"dispatch"}]),))
            await db.run("INSERT INTO chat_plans(turn_id,phase,tasks) VALUES('review','executing',?)",
                         (json.dumps([{"service_id":"general","intent":"answer","managed_search":{"id":"old"}}]),))
            await db.run("INSERT INTO plan_steps VALUES('p','step',0,'demo','old')")
            await db.run("UPDATE turns SET status='running' WHERE turn_id='step'")
            for key, kind in [("old","service"),("keep","message")]:
                await db.run("INSERT INTO schedules(schedule_id,session_id,content,spec,status,next_run_at) VALUES (?,'chat','test',?,'active',9999999999)",
                             (key,json.dumps({"kind":kind})))
            db.general_context.write_instructions("one","개인 문구 유지\n- 서비스 이름은 사용자 메모입니다.\n")
    finally:
        await db.close()
    for _ in range(2):
        await db.open()
        try:
            assert await db.one("SELECT 1 FROM chat_plans WHERE turn_id='p' AND phase='cancelled'")
            assert await db.one("SELECT 1 FROM chat_plans WHERE turn_id='review' AND phase='cancelled'")
            assert await db.one("SELECT 1 FROM turns WHERE turn_id='step' AND status='unknown' AND error='channel_retired'")
            assert await db.one("SELECT 1 FROM schedules WHERE schedule_id='old' AND status='paused' AND retry_at IS NULL")
            assert await db.one("SELECT 1 FROM schedules WHERE schedule_id='keep' AND status='active'")
            assert db.general_context.instructions("one").count("개인 문구 유지")==1
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()
