import asyncio
import json
import time

import pytest
from test_gateway import KEY, OTHER, session
from test_gateway import server as server_fixture

from app import external_jobs as ext

server = server_fixture

pytestmark = pytest.mark.asyncio
W = "/v1/workers"
J = "/v1/external-jobs"
LINK = "https://github.com/example/thing/pull/"


async def setup(client):
    sid = (await session(client)).split("/")[-1]
    db = client.gateway.db
    async with db.tx():
        await db.run(
            """INSERT INTO turns(turn_id,session_id,request_id,status,input,created_at)
                    VALUES('user_turn',?,'unique','completed','"test"',?)""",
            (sid, time.time()),
        )
    r = await client.post(W, headers=KEY, json={"worker": "mac", "kinds": ["review"], "link_prefix": LINK})
    assert r.status_code == 201, r.text
    auth = {"Authorization": "Bearer " + r.json()["token"]}
    data = {
        "session_id": sid,
        "turn_id": "user_turn",
        "task": "Check tests",
        "worker": "mac",
        "kind": "review",
    }
    return sid, auth, data


async def submit(c, data):
    r = await c.post(J, headers=KEY, json=data)
    assert r.status_code == 201, r.text
    return r.json()["job_id"]


async def claim(c, auth):
    r = await c.post(W + "/claim", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["job"]


async def test_isolated_delivery_and_retries(server):
    sid, a, data = await setup(server)
    jid = await submit(server, data)
    assert jid == await submit(server, data)
    assert (await server.post(J, headers=KEY, json=dict(data, task="other"))).status_code == 409
    assert (await server.post(J, headers=OTHER, json=data)).status_code == 404
    assert (await server.post(W + "/claim", headers=KEY)).status_code == 401
    assert (await server.get(J, headers=a, params={"session_id": sid})).status_code == 401
    claims = await asyncio.gather(claim(server, a), claim(server, a))
    (job,) = [j for j in claims if j]
    assert job["job_id"] == jid and "session_id" not in job
    base = W + "/jobs/" + jid
    lease = {"attempt": 1, "lease": job["lease"]}
    p = dict(lease, sequence=1, stage="test")
    assert (await server.post(base + "/progress", headers=a, json=p)).status_code == 200
    assert (await server.post(base + "/progress", headers=a, json=p)).status_code == 409
    assert (
        await server.post(base + "/heartbeat", headers=a, json=dict(lease, attempt=2))
    ).status_code == 409
    done = dict(lease, status="completed", summary="Reviewed", url=LINK + "42")
    assert (
        await server.post(base + "/complete", headers=a, json=dict(done, url="https://other.test/1"))
    ).status_code == 422
    for _ in range(2):
        assert (await server.post(base + "/complete", headers=a, json=done)).status_code == 200
    assert (
        await server.post(base + "/complete", headers=a, json=dict(done, summary="changed"))
    ).status_code == 409
    result = await server.get("/v1/sessions/automation/messages", headers=KEY, params={"sid": sid})
    (item,) = result.json()["data"]
    assert LINK + "42" in item["message"]["content"] and item["session_id"] == sid
    assert (
        len(
            (await server.get(J + "/" + jid + "/logs", headers=KEY, params={"session_id": sid})).json()[
                "events"
            ]
        )
        == 4
    )


async def test_controls_and_expiry(server):
    sid, a, data = await setup(server)
    jid = await submit(server, data)
    path = J + "/" + jid
    worker = W + "/jobs/" + jid
    body = {"session_id": sid, "expected_attempt": 1}
    job = await claim(server, a)
    lease = {"attempt": 1, "lease": job["lease"]}
    assert (await server.post(path + "/cancel", headers=OTHER, json=body)).status_code == 404
    assert (await server.post(path + "/cancel", headers=KEY, json=body)).json()[
        "status"
    ] == "cancel_requested"
    assert (await server.post(worker + "/heartbeat", headers=a, json=lease)).json()["action"] == "cancel"
    assert (
        await server.post(
            worker + "/complete", headers=a, json=dict(lease, status="cancelled", summary="Stopped")
        )
    ).is_success
    assert (await server.post(path + "/resume", headers=KEY, json=body)).json()["attempt"] == 2
    assert (await server.post(path + "/resume", headers=KEY, json=body)).status_code == 409
    assert (await claim(server, a))["attempt"] == 2
    assert (await server.post(worker + "/heartbeat", headers=a, json=lease)).status_code == 409
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE external_jobs SET deadline=1")
        await ext.expire(db)
    assert await claim(server, a) is None
    assert (await server.get(path, headers=KEY, params={"session_id": sid})).json()[
        "status"
    ] == "interrupted"
    assert (
        await server.post(path + "/resume", headers=KEY, json=dict(body, expected_attempt=2))
    ).is_success
    third = await claim(server, a)
    irreversible = {
        "attempt": 3,
        "lease": third["lease"],
        "sequence": 1,
        "stage": "publishing",
        "irreversible": True,
    }
    assert (await server.post(worker + "/progress", headers=a, json=irreversible)).is_success
    assert (
        await server.post(path + "/cancel", headers=KEY, json=dict(body, expected_attempt=3))
    ).status_code == 409
    assert (await server.delete(W + "/mac", headers=KEY)).is_success
    assert (await server.post(W + "/claim", headers=a)).status_code == 401


async def test_agent_permissions_and_origin(server, monkeypatch):
    sid, a, _data = await setup(server)
    db = server.gateway.db
    turn = {"owner_id": "first", "turn_id": "user_turn", "session_id": sid, "input": '"test"'}
    cmd = {"action": "start", "kind": "review", "worker": "mac", "task": "Check"}

    async def decision(*args, **kw):
        return approved

    monkeypatch.setattr(server.gateway.approvals, "request", decision)
    async with db.tx():
        await db.run("UPDATE turns SET status='running' WHERE turn_id='user_turn'")
    for approved in [False, True]:
        success, result = await server.gateway.call_general_tool(turn, asyncio.Event(), ext.NAME, cmd)
        assert success == approved, result
    assert json.loads(result)["status"] == "queued"
    async with db.tx():
        await db.run("UPDATE turns SET archived=1 WHERE turn_id='user_turn'")
    assert await claim(server, a) is None


async def test_chat_dispatch_to_worker(server, monkeypatch):
    from app import schedules

    async def classify(*args, **kw):
        return '{"action":"none"}'

    monkeypatch.setattr(schedules.auxiliary, "auxiliary", classify)
    sid, auth, _data = await setup(server)
    async with server.gateway.db.tx():
        await server.gateway.db.run(
            "UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'"
        )
    message = "external-job-probe " + json.dumps(
        {"action": "start", "worker": "mac", "kind": "review", "task": "Inspect"}
    )
    result = await server.post("/v1/sessions/" + sid + "/chat", headers=KEY, json={"message": message})
    assert result.is_success and "queued" in result.text, result.text
    job = await claim(server, auth)
    assert job and job["task"] == "Inspect"


async def test_worker_scope_rotation_and_duplicate_registration(server):
    _sid, a, data = await setup(server)
    second = await server.post(W, headers=OTHER, json={"worker": "mac", "kinds": ["review"]})
    auth = {"Authorization": "Bearer " + second.json()["token"]}
    assert (
        await server.post(W, headers=KEY, json={"worker": "mac", "kinds": ["other"]})
    ).status_code == 409
    assert (await server.post(J, headers=KEY, json=dict(data, kind="other"))).status_code == 403
    await submit(server, data)
    assert not await claim(server, auth)
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET token_hash='changed' WHERE owner_id='first'")
    assert (await server.post(W + "/claim", headers=a)).status_code == 401


async def test_diagnostics_scoped_and_cancel_before_claim(server):
    sid, auth, data = await setup(server)
    db = server.gateway.db
    async with db.tx():
        r = await ext.command(
            db, "first", sid, None, ext.Command(action="diagnose", turn_id=data["turn_id"])
        )
        assert r["status"] == "completed" and "input" not in r
        with pytest.raises(ext.Rejected):
            await ext.command(
                db, "second", sid, None, ext.Command(action="diagnose", turn_id=data["turn_id"])
            )
    jid = await submit(server, data)
    body = {"session_id": sid, "expected_attempt": 1}
    for _ in range(2):
        rc = await server.post(J + "/" + jid + "/cancel", headers=KEY, json=body)
        assert rc.json()["status"] == "cancelled"
    assert await claim(server, auth) is None
    notes = await server.get("/v1/sessions/automation/messages", headers=KEY, params={"sid": sid})
    assert len(notes.json()["data"]) == 1


async def test_enrollment_cli(server, monkeypatch):
    from app import register_worker

    db = server.gateway.db
    monkeypatch.setattr(register_worker, "Store", lambda: ext_store(db))
    token = "ew_" + "z" * 43
    await register_worker.enroll(
        {
            "owner_id": "first",
            "worker_hash": ext.digest(token),
            "registration": {"worker": "local", "kinds": ["analysis"]},
        }
    )
    assert await claim(server, {"Authorization": "Bearer " + token}) is None


def ext_store(db):
    return type(db)(db.path)


async def test_worker_replaced_during_approval(server, monkeypatch):
    sid, auth, _ = await setup(server)
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE turns SET status='running' WHERE turn_id='user_turn'")

    async def approve(*args, **kw):
        assert (await server.delete(W + "/mac", headers=KEY)).is_success
        assert (await server.post(W, headers=KEY, json={"worker": "mac", "kinds": ["review"]})).is_success
        return True

    monkeypatch.setattr(server.gateway.approvals, "request", approve)
    turn = {"owner_id": "first", "turn_id": "user_turn", "session_id": sid, "input": '"test"'}
    ok, result = await server.gateway.call_general_tool(
        turn,
        asyncio.Event(),
        ext.NAME,
        {"action": "start", "worker": "mac", "kind": "review", "task": "Check"},
    )
    assert not ok and "worker_changed" in result
    assert (await server.post(W + "/claim", headers=auth)).status_code == 401


async def test_development_card_lifecycle(server, monkeypatch):
    from app import schedules

    async def classify(*args, **kw):
        return '{"action":"none"}'

    monkeypatch.setattr(schedules.auxiliary, "auxiliary", classify)
    sid = (await session(server, model="test")).split("/")[-1]
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
    registration = await server.post(
        W, headers=KEY, json={"worker": "local-mac", "kinds": ["marui-pr"], "link_prefix": LINK}
    )
    auth = {"Authorization": "Bearer " + registration.json()["token"]}
    data = {
        "action": "start",
        "worker": "local-mac",
        "kind": "marui-pr",
        "task": "Check",
        "title": "외부 작업 관리 API 구현",
    }
    reply = await server.post(
        "/v1/sessions/" + sid + "/chat",
        headers=KEY,
        json={"message": "external-job-probe " + json.dumps(data)},
    )
    assert reply.is_success, reply.text
    (item,) = reply.json()["message"]["attachments"]
    assert item["external_card"] and item["inline"]
    path = item["url"]
    preview = await server.get(path + "?preview=true", headers=KEY | {"sec-fetch-dest": "iframe"})
    assert preview.is_success and "window.marui = Object.freeze" in preview.text
    assert (await server.get(path + "/state", headers=OTHER)).status_code == 404
    assert (await server.get(path + "/state", headers=KEY)).json()["state"]["status"] == "queued"
    first = await claim(server, auth)
    jid = first["job_id"]
    base = W + "/jobs/" + jid
    lease = {"attempt": 1, "lease": first["lease"]}
    assert (
        await server.post(
            base + "/progress", headers=auth, json=dict(lease, sequence=1, stage="testing", message="6/8")
        )
    ).is_success
    state = (await server.get(path + "/state", headers=KEY)).json()
    assert state["state"]["history"][-1]["message"] == "6/8"
    cancel = {"revision": 1, "state": {"action": "cancel", "job_id": jid, "attempt": 1}}
    assert (await server.put(path + "/state", headers=OTHER, json=cancel)).status_code == 404
    assert (await server.put(path + "/state", headers=KEY, json=cancel)).is_success
    assert (await server.post(base + "/heartbeat", headers=auth, json=lease)).json()["action"] == "cancel"
    assert (
        await server.post(
            base + "/complete", headers=auth, json=dict(lease, status="cancelled", summary="Stopped")
        )
    ).is_success
    assert (
        await server.post(
            J + "/" + jid + "/resume", headers=KEY, json={"session_id": sid, "expected_attempt": 1}
        )
    ).is_success
    assert (await server.put(path + "/state", headers=KEY, json=cancel)).status_code == 409
    second = await claim(server, auth)
    lease = {"attempt": 2, "lease": second["lease"]}
    assert (
        await server.post(
            base + "/progress",
            headers=auth,
            json=dict(lease, sequence=1, stage="publishing", irreversible=True),
        )
    ).is_success
    cancel["revision"] = cancel["state"]["attempt"] = 2
    assert (await server.put(path + "/state", headers=KEY, json=cancel)).status_code == 409
    assert (
        await server.post(
            base + "/complete",
            headers=auth,
            json=dict(lease, status="completed", summary="Done", url=LINK + "321"),
        )
    ).is_success
    restored = (await server.get(path + "/state", headers=KEY)).json()["state"]
    assert restored["result"]["url"] == LINK + "321"
    t = await server.get(path.split("/artifacts/")[0], headers=KEY)
    assert t.json()["message"]["attachments"] == [item]
    notes = (await server.get("/v1/sessions/automation/messages", headers=KEY, params={"sid": sid})).json()[
        "data"
    ]
    assert len(notes) == 2
    assert "Stopped" in notes[0]["message"]["content"]
    assert "Done" in notes[1]["message"]["content"] and LINK + "321" in notes[1]["message"]["content"]
    assert restored["result"]["reported_in_chat"]
    async with db.tx():
        await db.run("DELETE FROM external_reports WHERE job=?", (jid,))
        await db.run("DELETE FROM migration_markers WHERE name='external-reports-v1'")
        await ext.restore_reports(db)
    restored = (await server.get(path + "/state", headers=KEY)).json()["state"]
    assert restored["report"].index("Stopped") < restored["report"].index("Done")
    assert restored["report"].count(LINK + "321") == 1


DM = "/v1/settings/development-models"
DEFAULTS = {k: {"model": "primary", "effort": "high"} for k in ["analysis", "edit", "pr", "review"]}
AD = {
    "development": {
        "models": {"primary": ["medium", "high"], "fast": ["low", "medium"]},
        "defaults": DEFAULTS,
    }
}


async def paired(server):
    response = await server.post(
        W, headers=KEY, json={"worker": "local-mac", "kinds": ["marui-review", "marui-edit", "marui-pr"]}
    )
    auth = {"Authorization": "Bearer " + response.json()["token"]}
    config = (await server.post(W + "/claim", headers=auth, json=AD)).json()["development"]
    return auth, config


async def test_settings_snapshot(server):
    sid, _, data = await setup(server)
    auth, config = await paired(server)
    assert (await server.get(DM, headers=OTHER)).json() == {}
    assert (await server.get(DM, headers=auth)).status_code == 401
    assert (await server.get("/v1/settings/general", headers=KEY)).json()["development_models"] == config
    assert (await server.post(W + "/claim", headers=auth, json=AD)).json()["development"] == config
    change = {"revision": config["revision"], "role": "review", "model": "fast", "effort": "low"}
    assert (await server.put(DM, headers=OTHER, json=change)).status_code == 404
    assert (await server.put(DM, headers=KEY, json=dict(change, effort="high"))).status_code == 422
    updated = (await server.put(DM, headers=KEY, json=change)).json()
    assert updated["revision"] != config["revision"]
    assert (await server.put(DM, headers=KEY, json=change)).status_code == 409
    jid = await submit(server, dict(data, worker="local-mac", kind="marui-pr"))
    first = (await server.post(W + "/claim", headers=auth, json=AD)).json()["job"]
    assert first["profiles"] == {"pr": DEFAULTS["pr"], "review": {"model": "fast", "effort": "low"}}
    reset = await server.put(DM, headers=KEY, json={"revision": updated["revision"], "reset": True})
    assert reset.is_success
    assert (
        await server.post(
            W + "/jobs/" + jid + "/complete",
            headers=auth,
            json={"attempt": 1, "lease": first["lease"], "status": "failed", "summary": "missing tests"},
        )
    ).is_success
    assert (
        await server.post(
            J + "/" + jid + "/resume", headers=KEY, json={"session_id": sid, "expected_attempt": 1}
        )
    ).is_success
    second = await claim(server, auth)
    assert second["profiles"]["review"] == DEFAULTS["review"]
    assert second["attempt"] == 2


async def test_settings_chat_approval(server, monkeypatch):
    sid, _, _ = await setup(server)
    auth, config = await paired(server)
    db = server.gateway.db
    turn = {"owner_id": "first", "turn_id": "user_turn", "session_id": sid, "input": '"test"'}
    async with db.tx():
        await db.run("UPDATE turns SET status='running' WHERE turn_id='user_turn'")

    async def approval(*args, **kwargs):
        return allowed

    monkeypatch.setattr(server.gateway.approvals, "request", approval)

    async def invoke(**args):
        ok, raw = await server.gateway.call_general_tool(turn, asyncio.Event(), ext.NAME, args)
        return ok, json.loads(raw)

    ok, cfg = await invoke(action="models")
    assert ok and cfg == config
    for allowed in (False, True):
        ok, result = await invoke(
            action="set_model", revision=config["revision"], role="analysis", effort="medium"
        )
        assert ok == allowed
    assert result["profiles"][0]["effort"] == "medium"
    assert result["profiles"][1]["effort"] == "high"
    assert (await server.post(W + "/claim", headers=auth, json=AD)).json()["development"] == result


async def test_followup_verification_report(server):
    sid, _, data = await setup(server)
    db = server.gateway.db
    auth, _ = await paired(server)
    async with db.tx():
        await db.run(
            """INSERT INTO turns(turn_id,session_id,request_id,status,input,output,created_at,intent_parent)
                 VALUES('follow',?,'next','completed','"edit"','ok',?,'user_turn')""",
            (sid, time.time()),
        )
    jid = await submit(
        server, dict(data, turn_id="follow", worker="local-mac", kind="marui-edit", title="버튼 수정")
    )
    job = await claim(server, auth)
    assert job["supports_verification_required"]
    body = dict(lease=job["lease"], attempt=1, status="verification_required", summary="버튼을 옮겼습니다.")
    endpoint = W + "/jobs/" + jid + "/complete"
    for reason in (None, "missing tests"):
        assert (
            await server.post(endpoint, headers=auth, json=dict(body, verification_reason=reason))
        ).status_code == 422
    body["verification_reason"] = "Java 실행 환경이 없어 빌드를 확인하지 못했습니다."
    for _ in range(2):
        assert (await server.post(endpoint, headers=auth, json=body)).is_success
    async with db.tx():
        # Simulate a legacy failure with independently verified edit metadata.
        legacy = await db.one(
            "SELECT j.*,c.title FROM external_jobs j JOIN external_cards c ON c.job=j.id WHERE j.id=?",
            (jid,),
        )
        await db.run("UPDATE external_jobs SET status='failed' WHERE id=?", (jid,))
        await db.run(
            "UPDATE external_events SET event='failed' WHERE job=? AND event='verification_required'",
            (jid,),
        )
        await db.run(
            "UPDATE turns SET output=?,intent_parent=NULL WHERE turn_id IN (SELECT turn_id FROM external_reports WHERE job=?)",
            (ext.report_text(legacy, legacy, "failed", json.loads(legacy["result"])), jid),
        )
        await db.run("DELETE FROM external_reports WHERE job=?", (jid,))
        await db.run("DELETE FROM migration_markers WHERE name='external-reports-v1'")
        await ext.restore_reports(db)
        await ext.restore_reports(db)
    notes = (await server.get("/v1/sessions/automation/messages", headers=KEY, params={"sid": sid})).json()[
        "data"
    ]
    (note,) = notes
    assert note["external_report_for"] == "follow" and note["intent_parent"] == "user_turn"
    path = "/v1/sessions/" + sid
    for suffix in ("", "?recent=topics", "?recent=turns"):
        history = (await server.get(path + "/history" + suffix, headers=KEY)).json()["data"]
        assert [t["turn_id"] for t in history] == ["user_turn", "follow"]
    state = (await server.get(path + "/turns/follow/artifacts/1000000000/state", headers=KEY)).json()[
        "state"
    ]
    assert state["status"] == "verification_required"
    assert "수정 완료 · 검증 필요" in state["report"] and body["verification_reason"] in state["report"]
    assert state["report"].count(body["summary"]) == 1
    assert (
        await server.post(
            J + "/" + jid + "/resume", headers=KEY, json={"session_id": sid, "expected_attempt": 1}
        )
    ).is_success
