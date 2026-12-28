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
    assert page[-2]["intent_chip"] == chip and page[-1]["input"]["content"] == "ping"
    assert (await server.put(schedules.BASE+"/settings", headers=KEY,json={"chat":False})).is_success
    assert "intent_chip" not in await send(show_intent=True)
    assert len(calls) == 3
    other = (await server.post("/v1/sessions", headers=KEY, json={})).json()["session_id"]
    bad = await server.post("/v1/sessions/"+other+"/chat", headers=KEY,
                            json={"message":"ping","show_intent":True,"intent_parent":root["turn_id"]})
    assert bad.status_code == 422


def test_chip_metadata_is_optional_and_bounded():
    assert intent_chips.clean({"title": []}) is None
    assert intent_chips.clean({"title": "x"*41}) is None
    assert intent_chips.clean({"title":"a","icon":[], "keywords":["a","a",1,"b","c","d","e","f"]}) == {
        "title":"a","icon":"chat","keywords":list("abcde")}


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
