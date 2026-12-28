import json
import pytest

from app import instant, schedules, intent_chips
from test_gateway import server, KEY
from test_preflight import setup


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant"])
async def test_optional_chip_uses_existing_call(server, monkeypatch, channel):
    path = await setup(server, channel, "done")
    calls = []
    chip = {"title": "일정 확인", "icon": "calendar", "keywords": ["오늘"]}
    async def model(service, turn, text, *, instructions):
        calls.append(intent_chips.GUIDE in instructions)
        return json.dumps({"action": "none", "intent_chip": chip})
    monkeypatch.setattr(instant, "auxiliary", model)
    async def send(**args):
        result = await server.post(path+"/chat", headers=KEY, json={"message":"ping", **args})
        assert result.is_success, result.text
        return result.json()
    assert "intent_chip" not in await send()
    root = await send(show_intent=True)
    assert root["intent_chip"] == chip
    follow = await send(show_intent=True, intent_parent=root["turn_id"])
    assert follow["intent_parent"] == root["turn_id"]
    assert calls == [False, True, False]
    page = (await server.get(path+"/history", headers=KEY)).json()["data"]
    assert "topic" not in page[0]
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
    monkeypatch.setattr(instant,"auxiliary",model)
    result = await server.post(path+"/chat", headers=KEY, json={"message":"ping","show_intent":True})
    assert result.is_success and "intent_chip" not in result.json()
    history = (await server.get(path+"/history",headers=KEY)).json()
    assert history["data"][-1]["input"]["content"] == "ping"
    assert len(calls)==1


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant"])
async def test_topic_switch_reuses_session_and_calls(server, monkeypatch, channel):
    from app.backend import Connection
    path = await setup(server, channel, "done")
    decisions, starts, contexts = [], [], []
    async def model(service, turn, text, *, instructions):
        decisions.append(json.loads(text))
        return '{"action":"none","reset_context":false}'
    monkeypatch.setattr(instant, "auxiliary", model)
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
    if channel=="instant":
        replay = json.dumps(starts[-1]["input"], ensure_ascii=False)
        assert "[T1] 공기질 확인" in replay and "[T2] 집 온도" in replay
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
