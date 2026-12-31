import json
import pytest

from app import auxiliary as helpers, schedules, intent_chips
from test_gateway import server, KEY
from test_preflight import setup


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general"])
async def test_optional_chip_uses_existing_call(server, monkeypatch, channel):
    path = await setup(server, channel, "done")
    calls = []
    chip = {"title": "일정 확인", "icon": "calendar", "keywords": ["오늘"]}
    async def model(service, turn, text, *, instructions):
        calls.append(intent_chips.GUIDE in instructions)
        return json.dumps({"action": "none", "intent_chip": chip})
    monkeypatch.setattr(helpers, "auxiliary", model)
    async def send(**args):
        result = await server.post(path+"/chat", headers=KEY, json={"message":"ping", **args})
        assert result.is_success, result.text
        return result.json()
    assert "intent_chip" not in await send()
    root = await send(show_intent=True)
    assert root["intent_chip"] == chip
    follow = await send(show_intent=True, intent_parent=root["turn_id"],
                        attachments=[{"kind":"text","name":"thread.txt","text":"follow-up only"}])
    assert follow["intent_parent"] == root["turn_id"]
    assert calls == [False, True, False]
    page = (await server.get(path+"/history", headers=KEY)).json()["data"]
    assert "topic" not in page[0]
    assert page[-1]["intent_parent"] == root["turn_id"]
    assert [f["name"] for f in page[-1]["input"]["attachments"]] == ["thread.txt"]
    assert not page[-2]["input"].get("attachments")
    assert "topic" not in await send()
    assert calls == [False, True, False, False]
    assert page[-2]["intent_chip"] == chip and page[-1]["input"]["content"] == "ping"
    assert (await server.put(schedules.BASE+"/settings", headers=KEY,json={"chat":False})).is_success
    assert "intent_chip" not in await send(show_intent=True)
    assert len(calls) == 4
    other = (await server.post("/v1/sessions", headers=KEY, json={})).json()["session_id"]
    bad = await server.post("/v1/sessions/"+other+"/chat", headers=KEY,
                            json={"message":"ping","show_intent":True,"intent_parent":root["turn_id"]})
    assert bad.status_code == 422


def test_chip_metadata_is_optional_and_bounded():
    assert intent_chips.clean({"title": []}) is None
    assert intent_chips.clean({"title": "x"*41}) is None
    assert intent_chips.clean({"title":"a","icon":[], "keywords":["a","a",1,"b","c","d","e","f"]}) == {
        "title":"a","icon":"chat","keywords":list("ab")}


@pytest.mark.asyncio
async def test_bad_metadata_does_not_retry_or_change_original(server, monkeypatch):
    path = await setup(server, "general", "done")
    calls = []
    async def model(service, turn, text, *, instructions):
        calls.append(text)
        return '{"action":"none","intent_chip":{"title":["wrong type"]}}'
    monkeypatch.setattr(helpers,"auxiliary",model)
    result = await server.post(path+"/chat", headers=KEY, json={"message":"ping","show_intent":True})
    assert result.is_success and "intent_chip" not in result.json()
    history = (await server.get(path+"/history",headers=KEY)).json()
    assert history["data"][-1]["input"]["content"] == "ping"
    assert len(calls)==1


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general"])
async def test_topic_switch_reuses_session_and_calls(server, monkeypatch, channel):
    from app.backend import Connection
    path = await setup(server, channel, "done")
    decisions, starts, contexts = [], [], []
    async def model(service, turn, text, *, instructions):
        decisions.append(json.loads(text))
        return '{"action":"none"}'
    monkeypatch.setattr(helpers, "auxiliary", model)
    original = Connection.call
    async def capture(self, method, params=None):
        if method == "turn/start":
            starts.append(params)
        if method == "thread/inject_items":
            contexts.append(json.dumps(params, ensure_ascii=False))
        return await original(self, method, params)
    monkeypatch.setattr(Connection, "call", capture)
    ids = []
    for text, parent in [("공기질 확인", None), ("집 온도", None), ("그거 꺼 줘", 0), ("몇 도야?", 1)]:
        payload = {"message":text, "show_intent": True}
        if parent is not None:
            payload["intent_parent"] = ids[parent]
        result = await server.post(path+"/chat", headers=KEY, json=payload)
        assert result.is_success, result.text
        ids.append(result.json()["turn_id"])
    topics = ["T1","T2","T1","T2"]
    assert [c["topic"] for c in decisions] == topics
    assert len(starts) == 4
    assert [h["topic"] for h in decisions[-1]["history"]] == topics[:-1]
    assert all("earlier user question" not in g for g in contexts)
    assert sum("Current topic [T1]" in g for g in contexts) == 2
    assert sum("Current topic [T2]" in g for g in contexts) == 2
    rows = (await server.get(path+"/history", headers=KEY)).json()["data"]
    assert [r["topic"] for r in rows] == topics
    assert [r["input"]["content"] for r in rows]==["공기질 확인","집 온도","그거 꺼 줘","몇 도야?"]


@pytest.mark.asyncio
async def test_retry_keeps_followup_in_topic(server):
    from test_gateway import session, wait_status
    path = await session(server)
    root = (await server.post(path + "/chat", headers=KEY, json={"message": "ping", "show_intent": True})).json()
    reply = await server.post(path + "/chat", headers=KEY, json={
        "message": "no-answer", "show_intent": True, "intent_parent": root["turn_id"], "async": True})
    original = path + "/turns/" + reply.json()["turn_id"]
    await wait_status(server, original, "failed")
    retry = await server.post(original + "/retry", headers=KEY)
    assert retry.status_code == 202
    result = await wait_status(server, path + "/turns/" + retry.json()["turn_id"], "completed")
    assert result["intent_parent"] == root["turn_id"]
    assert result["topic"] == root["topic"]
    assert result["intent_attempts"][0]["turn_id"] == reply.json()["turn_id"]
    assert result["intent_attempts"][0]["status"] == "failed"


@pytest.mark.asyncio
async def test_edit_chip_persists_without_changing_request_or_invoking_model(server, monkeypatch):
    from test_gateway import OTHER
    path = await setup(server, "general", "done")
    calls = []
    async def model(service, turn, text, *, instructions):
        calls.append(text)
        return json.dumps({"action":"none", "intent_chip":{"title":"이전", "icon":"money", "keywords":["예산"]}})
    monkeypatch.setattr(helpers, "auxiliary", model)
    async def send(**args):
        result = await server.post(path+"/chat", headers=KEY, json={"message":"ping", **args})
        assert result.is_success, result.text
        return path+"/turns/"+result.json()["turn_id"]
    url = await send(show_intent=True)
    follow = await send(show_intent=True, intent_parent=url.split("/")[-1])
    legacy = await send()
    count = len(calls)
    before = (await server.get(path+"/history", headers=KEY)).json()["data"]
    data = {"title":"  이번 달 지출  ", "keywords":["12월","가계부"]}
    for invalid in ({"title":"  "}, {"title":"a"*41}, {"title":"x\ny"}, {"keywords":["x"*17]},
                    {"keywords":["a","b","c"]}, {"keywords":["a"," a "]}, {"icon":"home"}):
        assert (await server.put(url+"/intent-chip", headers=KEY, json=data | invalid)).status_code == 422
    assert (await server.put(url+"/intent-chip", headers=OTHER, json=data)).status_code == 404
    assert (await server.put(follow+"/intent-chip", headers=KEY, json=data)).status_code == 409
    saved = await server.put(url+"/intent-chip", headers=KEY, json=data)
    assert saved.is_success, saved.text
    chip = saved.json()["intent_chip"]
    assert chip == dict(title="이번 달 지출", keywords=data["keywords"], icon="money", edited=True)
    assert (await server.get(url, headers=KEY)).json()["intent_chip"] == chip
    after = (await server.get(path+"/history", headers=KEY)).json()["data"]
    before[0]["intent_chip"] = chip
    assert after == before
    for target in (url, legacy):
        cleared = await server.put(target+"/intent-chip", headers=KEY, json={"title":"수정", "keywords":[]})
        assert cleared.json()["intent_chip"]["keywords"] == []
    assert len(calls) == count


@pytest.mark.asyncio
async def test_manual_chip_wins_during_classification(server, monkeypatch):
    path = await setup(server, "general", "done")
    async def classify(service, turn, text, *, instructions):
        url = path+"/turns/"+turn["turn_id"]+"/intent-chip"
        result = await server.put(url, headers=KEY, json={"title":"내 제목","keywords":[]})
        assert result.is_success
        return '{"action":"none","intent_chip":{"title":"automatic"}}'
    monkeypatch.setattr(helpers, "auxiliary", classify)
    sent = await server.post(path+"/chat", headers=KEY, json={"message":"ping","show_intent":True})
    assert sent.json()["intent_chip"]["title"] == "내 제목"


@pytest.mark.asyncio
async def test_chip_edit_excludes_shared_and_service_sessions(server):
    from test_gateway import OTHER
    request = await server.post("/v1/friends/requests", headers=KEY, json={"target_owner_id":"second"})
    friendship = request.json()["friendship_id"]
    accepted = await server.post(f"/v1/friends/requests/{friendship}/accept", headers=OTHER)
    shared = accepted.json()["shared_session_id"]
    change = {"title":"표시 제목","keywords":[]}
    for headers in (KEY, OTHER):
        result = await server.put(f"/v1/sessions/{shared}/turns/test/intent-chip", headers=headers, json=change)
        assert result.status_code == 403

    assert (await server.post("/v1/service-connections/marui/start",headers=KEY,json={})).status_code==404


@pytest.mark.asyncio
async def test_session_chat_style_is_scoped_and_survives_replacement(server):
    from test_gateway import OTHER
    path = "/v1/sessions"
    legacy = await server.post(path, headers=KEY, json={})
    assert "chat_style" not in legacy.json()
    invalid = await server.post(path, headers=KEY, json={"chat_style": "unknown"})
    assert invalid.status_code == 422
    styles = {}
    for style in ("intent", "original"):
        headers = KEY | {"Idempotency-Key": "choose-" + style}
        body = {"chat_style": style}
        result = await server.post(path, headers=headers, json=body)
        assert result.status_code == 201, result.text
        sid = result.json()["session_id"]
        styles[sid] = style
        assert result.json()["chat_style"] == style
        assert (await server.post(path, headers=headers, json=body)).json()["session_id"] == sid
        assert (await server.post(path, headers=headers, json={})).status_code == 409
        url = f"{path}/{sid}"
        assert (await server.get(url, headers=KEY)).json()["chat_style"] == style
        assert (await server.get(url, headers=OTHER)).status_code == 404
        fork = await server.post(url+"/fork", headers=KEY, json={})
        assert fork.json()["chat_style"] == style
    listed = (await server.get(path, headers=KEY)).json()["data"]
    assert {s["session_id"]: s["chat_style"] for s in listed if s["session_id"] in styles} == styles
    for sid, style in styles.items():
        restarted = await server.post(f"{path}/{sid}/restart",
            headers=KEY | {"Idempotency-Key": "restart-" + style}, json={})
        assert restarted.json()["chat_style"] == style


@pytest.mark.asyncio
async def test_legacy_chat_style_upgrade_and_reopen(tmp_path):
    from app.store import Store
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await db.run("ALTER TABLE sessions DROP COLUMN chat_style")
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES('legacy','old','user',1)")
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,
                         updated_at,last_used_at,ttl_seconds) VALUES('prior','legacy','demo','active',1,1,1,60)""")
    finally:
        await db.close()
    for expected in (None, "intent"):
        db = Store(tmp_path)
        await db.open()
        try:
            row = await db.one("SELECT owner_id, chat_style FROM sessions WHERE session_id='prior'")
            assert row == {"owner_id": "legacy", "chat_style": expected}
            if expected is None:
                await db.run("UPDATE sessions SET chat_style='intent' WHERE session_id='prior'")
        finally:
            await db.close()
