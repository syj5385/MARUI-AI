import asyncio
from contextlib import asynccontextmanager
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from openai import AsyncOpenAI

from app import backend as backend_module
from app.backend import BackendError, Codex
from app.keys import remember_original, rotate
from app.general_context import SHARED_RULES, SHARED_HEADING, merge_shared_rules, seed_custom_instructions
from app.main import CHAT_COOKIE, create_app
from app.store import Store, digest
from app.web_login import COOKIE, set_password

KEY = {"Authorization": "Bearer first"}
OTHER = {"Authorization": "Bearer second"}
FAKE = Path(__file__).with_name("fake_app_server.py")


@pytest_asyncio.fixture
async def server(tmp_path, monkeypatch):
    monkeypatch.setattr(backend_module, "WORKSPACE", tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path.resolve() / "codex"))
    db = Store(tmp_path / "db")
    app = create_app(db, Codex([sys.executable, str(FAKE)]))
    async with app.router.lifespan_context(app):
        async with db.tx():
            await db.run("INSERT INTO clients (owner_id,token_hash,role,enabled,created_at) VALUES ('first',?,'operator',1,0)", (digest("first"),))
            await db.run("INSERT INTO clients (owner_id,token_hash,role,enabled,created_at) VALUES ('second',?,'user',1,0)", (digest("second"),))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            client.gateway = app.state.gateway
            yield client


def schedule_model(monkeypatch, *changes):
    """Simulate separate intent JSON and the main model's list + write calls."""
    from app import instant
    queue = iter(changes)
    pending = []
    async def classify(service, turn, text, **kwargs):
        data=json.loads(text)
        assert "AGENTS.md" not in data["documents"] and "direct_tools" not in data
        change=next(queue)
        if change is None:
            return '{"action":"none"}'
        pending.append(change)
        return '{"action":"schedule","topics":[],"cache_ids":[]}'
    original=backend_module.Connection.call
    async def call(self,method,params=None):
        if method=="turn/start" and pending:
            params=dict(params,input=[dict(params["input"][0],text="fixture-schedule "+json.dumps(pending.pop(0))),*params["input"][1:]])
        return await original(self,method,params)
    monkeypatch.setattr(instant,"auxiliary",classify)
    monkeypatch.setattr(backend_module.Connection,"call",call)


async def inbox_details(server):
    base = "/v1/sessions/automation/inbox"
    response = await server.get(base, headers=KEY)
    assert response.is_success, response.text
    return [(await server.get(base+"/"+r["turn_id"],headers=KEY)).json() for r in reversed(response.json()["data"])]


async def put_settings(server,key,body):
    view=(await server.get("/v1/settings",headers=key)).json()
    return await server.put("/v1/settings",headers=key,json=dict(body,expected_revision=view["revision"]))


async def session(client, **body):
    response = await client.post("/v1/sessions", json=body, headers=KEY)
    assert response.status_code == 201, response.text
    return "/v1/sessions/" + response.json()["session_id"]


async def wait_status(client, path, status):
    for _ in range(100):
        response = await client.get(path, headers=KEY)
        if response.json()["status"] == status:
            return response.json()
        await asyncio.sleep(0.03)
    pytest.fail("Turn failed to reach " + status)


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["chat", "form", "offline", "disabled", "edit_routine", "history", "delete_time", "multiple"])
async def test_legacy_app_schedule_transport_without_prompting(server, monkeypatch, entry):
    from app import schedules
    db = server.gateway.db
    device = KEY | {"X-Service-Token": "ab" * 32}
    receiver = (await server.post("/v1/service-connections/marui/start", headers=device, json={"model":"test"})).json()
    connection = "/v1/service-connections/" + receiver["connection_id"]
    await server.post(connection + "/claim", headers=device)
    path = await session(server, model="test")
    text = "내일 밤 11시에 거실 조명 꺼줘" if entry == "form" else "2분뒤에 아일랜드 조명 켜줘"
    text = {
        "edit_routine": "기상 루틴에서 주말 실행만 꺼줘",
        "history": "어제 취침 루틴 실행 결과 알려줘",
        "delete_time": "기상 루틴에서 토요일 오전 9시만 삭제해 줘",
        "multiple": "매일 오전 8시 거실 조명 켜고 환기 켜줘",
    }.get(entry, text)
    if entry == "offline":
        async with db.tx():
            await db.run("UPDATE sessions SET marui_seen_at=0 WHERE session_id=?", (receiver["session_id"],))

    async def classify(service, turn, prompt, *, instructions):
        assert json.loads(prompt)["request"] == text
        # The transport can still accept an older decision, but new prompts must not suggest it.
        assert "marui_schedule" not in instructions and "Marui Home" not in instructions
        assert "prepare_tools" in instructions
        return '{"action":"marui_schedule"}'

    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    # Older clients and the command form use the original full contract.
    monkeypatch.setattr(schedules, "lean_chat", lambda session: False)
    if entry == "form":
        response = await server.post(path+"/schedules/command", headers=KEY, json={"text":text})
    else:
        response = await server.post(path+"/chat", headers=KEY, json={"message":text,"plan_mode":False,
            "marui_auto_route":entry != "disabled"})
    assert response.status_code == 200, response.text
    async with db.lock:
        assert not await db.one("SELECT 1 FROM schedules")
        assert not await db.one("SELECT 1 FROM automation_cards")
    claim = (await server.post(connection+"/claim", headers=device)).json()["request"]
    if entry in ("offline", "disabled"):
        assert claim is None
        assert "못했습니다" in response.json()["message"]["content"]
        return
    assert claim["message"] == text
    assert (await server.post(connection+"/claim", headers=device)).json()["request"] is None
    reply = "마루이 앱에 등록했습니다."
    result = await server.post(connection+"/requests/"+claim["request_id"]+"/result",headers=device,
        json={"claim_id":claim["claim_id"],"ok":True,"reply":reply})
    assert result.status_code == 200
    turn = (await server.get(path+"/turns/"+response.json()["turn_id"], headers=KEY)).json()
    assert turn["message"]["content"] == reply
    assert turn["marui_forward"]["status"] == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize("kind,text", [("message","2분 뒤 아일랜드 조명 끄라고 알려줘"), ("ai","30분 뒤 보고서 작성해 줘")])
async def test_other_schedules_remain_local(server, monkeypatch, kind, text):
    from app import schedules
    path = await session(server, model="test")

    schedule_model(monkeypatch, dict(action="create",specs=[dict(notify=True,kind=kind,title="작업",content=text,delay_seconds=120)]))
    response = await server.post(path+"/chat", headers=KEY, json={"message":text,"plan_mode":False})
    assert response.json()["schedule"]["kind"] == kind
    assert not response.json().get("marui_forward")


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["ok", "failed", "timeout", "offline"])
async def test_scheduled_connected_service(server, monkeypatch, outcome):
    from app import schedules
    db = server.gateway.db
    device = KEY | {"X-Service-Token": "ab" * 32}
    receiver = (await server.post("/v1/service-connections/marui/start", headers=device, json={"model":"test"})).json()
    connection = "/v1/service-connections/" + receiver["connection_id"]
    await server.post(connection + "/claim", headers=device)
    path = await session(server, model="test")
    sid = path.split("/")[-1]
    overview = "/v1/sessions/automation/overview"
    assert (await server.get(overview, headers=KEY)).json()["services"][0]["service_id"] == "marui"
    assert not (await server.get(overview, headers=OTHER)).json()["services"]

    schedule_model(monkeypatch, dict(action="create",specs=[dict(notify=True,kind="service",title="조명 상태 확인",
        service_id="marui",content="아일랜드 조명 상태 확인해줘",delay_seconds=1800)]))
    response = await server.post(path+"/chat", headers=KEY, json={"message":"30분뒤에 아일랜드 조명 상태 확인해줘","plan_mode":False})
    assert response.json()["schedule"]["service_id"]=="marui",response.text
    assert (await server.post(connection+"/claim", headers=device)).json()["request"] is None
    async with db.tx():
        row = await db.one("SELECT * FROM schedules WHERE session_id=?", (sid,))
        assert 1780 < row["next_run_at"] - time.time() <= 1801
        await db.run("UPDATE sessions SET status='expired' WHERE session_id=?", (sid,))
        if outcome == "offline":
            await db.run("UPDATE sessions SET marui_seen_at=0 WHERE session_id=?", (receiver["session_id"],))
        await db.run("UPDATE schedules SET next_run_at=?", (time.time()-1,))
    await schedules.tick(server.gateway)
    if outcome == "offline":
        async with asyncio.timeout(5):
            while True:
                await schedules.tick(server.gateway)
                async with db.lock:
                    if await db.one("SELECT 1 FROM schedules WHERE attempts=1 AND retry_at IS NOT NULL"):
                        assert not await db.one("SELECT 1 FROM marui_requests")
                        break
                await asyncio.sleep(.05)
        await server.post(connection+"/claim", headers=device)
        async with db.tx():
            await db.run("UPDATE schedules SET retry_at=?", (time.time()-1,))
        await schedules.tick(server.gateway)
    async with asyncio.timeout(5):
        while not (claim := (await server.post(connection+"/claim", headers=device)).json()["request"]):
            await asyncio.sleep(.05)
    assert claim["message"] == "아일랜드 조명 상태 확인해줘"
    await schedules.tick(server.gateway)
    async with db.tx():
        assert not await db.one("SELECT 1 FROM automation_messages WHERE ready IS NOT NULL")
        if outcome == "timeout":
            await db.run("UPDATE marui_requests SET claimed_at=0")
    ok = outcome in ("ok", "offline")
    if outcome != "timeout":
        result = await server.post(connection+"/requests/"+claim["request_id"]+"/result",headers=device,
            json={"claim_id":claim["claim_id"],"ok":ok,"reply":"전등 꺼짐" if ok else "기기 오류"})
        assert result.status_code == 200
    await schedules.tick(server.gateway)
    async with db.lock:
        run = await db.one("SELECT * FROM automation_runs WHERE session_id=? ORDER BY id DESC", (sid,))
        assert run["status"] == ("completed" if ok else "failed")
        assert ("전등 꺼짐" if ok else "기기 상태" if outcome == "timeout" else "기기 오류") in run["detail"]
        assert not await db.one("SELECT 1 FROM schedules WHERE retry_at IS NOT NULL")
        assert (await db.one("SELECT count(*) AS n FROM marui_requests"))["n"] == 1
        assert (await db.one("SELECT status FROM marui_requests"))["status"] == run["status"]


@pytest.mark.asyncio
async def test_schedule_card_notification(server):
    path = await session(server, model="test")
    other = await session(server, model="test")
    url = path + "/schedules"
    spec = dict(title="카드", content="알림", at="2099-01-01T00:00:00Z", repeat="daily", limit=3)
    item = (await server.post(url, headers=KEY, json=spec)).json()
    suffix = "/" + item["schedule_id"]
    await server.post(url + suffix + "/pause", headers=KEY)
    before = (await server.get(url, headers=KEY)).json()["data"][0]
    assert before["status"] == "paused" and before["notify"] is True
    route = suffix + "/notification"
    for prefix, headers in [(other + "/schedules", KEY), (url, OTHER)]:
        assert (await server.put(prefix + route, headers=headers, json={"notify": False})).status_code == 404
    assert (await server.put(url + route, headers=KEY, json={"notify": "false"})).status_code == 422
    assert (await server.put(url + route, headers=KEY, json={"notify": False})).is_success
    assert (await server.get(url, headers=KEY)).json()["data"] == [dict(before, notify=False)]


@pytest.mark.asyncio
async def test_session_schedules(server):
    path = await session(server, model="test")
    other = await session(server, model="test")
    db = server.gateway.db
    async with db.tx():
        for status, timestamp in [("paused", None), ("active", 200), ("completed", 50),
                                  ("cancelled", 60), ("active", 100)]:
            await db.run("""INSERT INTO schedules(schedule_id,session_id,content,status,next_run_at)
                            VALUES (?,?,?,?,?)""", (str(timestamp), path.split("/")[-1], "예약", status, timestamp))
    items = (await server.get(path + "/schedules", headers=KEY)).json()["data"]
    assert [item["schedule_id"] for item in items] == ["100", "200", "None"]
    assert items[0]["next_run_at"] == "1970-01-01T00:01:40Z"
    assert (await server.get(other + "/schedules", headers=KEY)).json()["data"] == []
    assert (await server.get(path + "/schedules", headers=OTHER)).status_code == 404


@pytest.mark.asyncio
async def test_conversation_pins_are_saved_and_order_the_paginated_list(server):
    older = await session(server, model="test", name="Older")
    newer = await session(server, model="test", name="Newer")
    listing = "/v1/sessions?limit=1"

    async def first():
        return (await server.get(listing, headers=KEY)).json()["data"][0]

    assert (await first())["name"] == "Newer"
    assert (await server.patch(older, headers=OTHER, json={"pinned": True})).status_code == 404
    pinned = await server.patch(older, headers=KEY, json={"pinned": True})
    assert pinned.status_code == 200, pinned.text
    pinned_at = pinned.json()["pinned_at"]
    assert pinned_at and pinned.json()["name"] == "Older"
    assert (await first())["name"] == "Older"
    next_page = (await server.get(listing + "&offset=1", headers=KEY)).json()
    assert next_page["data"][0]["name"] == "Newer"

    assert (await server.patch(older, headers=KEY, json={"pinned": True})).json()["pinned_at"] == pinned_at
    renamed = await server.patch(older, headers=KEY, json={"name": "Renamed"})
    assert renamed.json()["pinned_at"] == pinned_at
    assert (await first())["name"] == "Renamed"
    assert (await server.patch(newer, headers=KEY, json={"pinned": True})).status_code == 200
    assert (await first())["name"] == "Newer"
    assert (await server.patch(newer, headers=KEY, json={"pinned": False})).json()["pinned_at"] is None

    replacement = await server.post(older + "/restart", headers=KEY | {"Idempotency-Key": "restart-pinned"},
                                    json={"model": "test", "name": "Renamed"})
    assert replacement.status_code == 200, replacement.text
    assert replacement.json()["pinned_at"] == pinned_at
    replacement_path = "/v1/sessions/" + replacement.json()["session_id"]
    assert (await server.patch(replacement_path, headers=KEY, json={"pinned": False})).json()["pinned_at"] is None


@pytest.mark.asyncio
async def test_separate_codex_messages_keep_markdown_heading_on_its_own_line(server):
    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={"message": "test-multipart-markdown"})
    assert response.status_code == 200, response.text
    turn = response.json()
    expected = "마루이의 역할을 확인해서 설명할게요.\n\n## 나는 마루이예요\n\n우리 집의 AI 비서예요."
    assert turn["message"]["content"] == expected

    events = await server.get(f"{path}/turns/{turn['turn_id']}/events", headers=KEY)
    assert events.status_code == 200, events.text
    deltas = []
    for frame in events.text.split("\n\n"):
        if "event: message.delta" in frame.splitlines():
            data = next(line.removeprefix("data: ") for line in frame.splitlines() if line.startswith("data: "))
            deltas.append(json.loads(data)["delta"])
    assert "".join(deltas) == expected

    history = await server.get(path + "/history", headers=KEY)
    assert history.json()["data"][0]["message"]["content"] == expected
    assert turn["message"]["progress"] == expected.split("##")[0]
    assert history.json()["data"][0]["message"] == turn["message"]
    fork = (await server.post(path + "/fork", headers=KEY, json={})).json()
    copied = await server.get("/v1/sessions/" + fork["session_id"] + "/history", headers=KEY)
    assert copied.json()["data"][0]["message"] == turn["message"]


@pytest.mark.asyncio
async def test_model_downloads_are_private_and_remain_in_chat_history(server):
    from urllib.parse import quote

    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={"message": "test-download"})
    turn = response.json()
    assert turn["message"]["content"] == "CSV를 첨부했습니다."
    file, = turn["message"]["attachments"]
    assert file["name"] == "자료.csv"
    download = await server.get(file["url"], headers=KEY)
    assert download.content == "name,count\n예시,1\n".encode()
    assert download.headers["content-disposition"] == "attachment; filename*=UTF-8''" + quote("자료.csv")
    assert download.headers["x-content-type-options"] == "nosniff"
    assert (await server.get(file["url"])).status_code == 401
    assert (await server.get(file["url"], headers=OTHER)).status_code == 404
    for key, status in [(OTHER, 404), (KEY, 200)]:
        login = await server.post("https://test/v1/browser/login", headers={**key, "Origin": "https://test"})
        assert login.status_code == 200
        clicked = await server.get("https://test" + file["url"])
        assert clicked.status_code == status
        if status == 200:
            assert clicked.content == download.content
    assert (await server.get("https://test" + path + "/history")).status_code == 401
    events = (await server.get(f"{path}/turns/{turn['turn_id']}/events", headers=KEY)).text
    assert "MARUI_FILE" not in events and "name,count" not in events
    assert file["url"] in events
    history = (await server.get(path + "/history", headers=KEY)).json()
    assert history["data"][0]["message"]["attachments"] == [file]
    fork = (await server.post(path + "/fork", headers=KEY, json={})).json()
    fork_history = (await server.get("/v1/sessions/" + fork["session_id"] + "/history", headers=KEY)).json()
    fork_file, = fork_history["data"][0]["message"]["attachments"]
    assert fork_file["url"] != file["url"]
    assert (await server.get(fork_file["url"], headers=KEY)).content == download.content


@pytest.mark.asyncio
async def test_chat_updates_only_the_current_keys_general_instructions(server):
    initial = "답변에 근거를 적습니다."
    assert (await put_settings(server,KEY,{"default_instructions": initial})).status_code == 200
    path = await session(server)
    chat = path + "/chat"
    for message in [
        "일반 세션 지침을 어떻게 업데이트할 수 있어?",
        '다음 문장을 번역해줘. "일반 세션 지침을 업데이트해줘."',
        "일반 세션 지침을 업데이트해줘: 잘못된 응답",
        "일반 세션 지침을 업데이트해줘.",
    ]:
        assert (await server.post(chat, headers=KEY, json={"message": message})).status_code == 200
        assert (await server.get("/v1/settings", headers=KEY)).json()["default_instructions"] == initial

    result = (await server.post(chat, headers=KEY, json={
        "message": "일반 세션 지침에 한국어로 답하라고 추가해줘.",
    })).json()
    stream = (await server.get(f"{path}/turns/{result['turn_id']}/events", headers=KEY)).text
    assert "지침을 저장했습니다" in result["message"]["content"]
    assert "event: settings.instructions_updated" in stream
    assert "approval.requested" not in stream
    expected = initial + "\n한국어로 답합니다."
    assert (await server.get("/v1/settings", headers=KEY)).json()["default_instructions"] == expected
    assert (await server.get("/v1/settings", headers=OTHER)).json()["default_instructions"] is None
    later = await server.post(chat, headers=KEY, json={"message": "check-key-instructions"})
    assert later.json()["message"]["content"] == expected
    standing_request = (
        "우리집에는 다양한 스마트기기가 있어. 난 앞으로 이 일반 대화 채널을 통해서 우리집에 있는 다양한 기기에 대한 요청을 하게될거야. "
        "그럼 너는 앞으로 나의 요청을 마루이 서비스 채널로 전달을 해서 마루이 서비스 채널에서 오는 응답을 나에게 알려주면 돼. "
        "이 내용을 기억해줘"
    )
    remembered = await server.post(chat, headers=KEY, json={"message": standing_request})
    assert remembered.json()["notices"] == ["general_profile_updated"]
    assert (await server.get("/v1/settings", headers=KEY)).json()["default_instructions"] == expected
    assert "스마트기기 요청" in server.gateway.db.general_context.markdown("first", "USER.md")
    cleared = await server.post(chat, headers=KEY, json={"message": "Clear the general session instructions."})
    assert "지침을 저장했습니다" in cleared.json()["message"]["content"]
    assert (await server.get("/v1/settings", headers=KEY)).json()["default_instructions"] == ""


@pytest.mark.asyncio
async def test_model_can_remember_a_preference_without_an_explicit_request(server):
    path = await session(server)
    chat = path + "/chat"
    preference = "나는 답변을 표로 보는 게 편해."
    remembered = (await server.post(chat, headers=KEY, json={"message": preference})).json()
    assert remembered["message"]["content"] == "응답 " + preference
    assert remembered["notices"] == ["general_profile_updated"]
    stream = (await server.get(f"{path}/turns/{remembered['turn_id']}/events", headers=KEY)).text
    assert "settings.memory_updated" in stream
    assert "MARUI_MEMORY" not in stream
    memories_path = "/v1/settings/memory"
    assert "적절할 때 표로 답변합니다." in server.gateway.db.general_context.markdown("first", "USER.md")
    for message in (preference, "보통 긴 문장은 읽기 어려워.", "서울 날씨는 어때?"):
        result = (await server.post(chat, headers=KEY, json={"message": message})).json()
        if message == "보통 긴 문장은 읽기 어려워.":
            assert "general_profile_updated" not in result.get("notices",[])
        else:
            assert "notices" not in result
        assert "적절할 때" not in (await server.get("/v1/settings", headers=KEY)).json()["default_instructions"]
        assert (await server.get(memories_path, headers=KEY)).json()["topics"] == []
    await put_settings(server,KEY,{"default_instructions": "보고서 요청은 notes로 전달해."})
    managed = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id": "notes", "display_name": "보고서", "model": "test",
    })
    assert managed.status_code == 201
    routed = (await server.post(chat, headers=KEY, json={
        "message": "test-service:notes:보고서는 월요일에 작성해.",
    })).json()
    assert routed["service_forward"]["service_id"] == "notes"
    assert routed["notices"] == ["general_instruction_remembered"]
    assert (await server.get(memories_path, headers=KEY)).json()["topics"] == [
        {"name": "MEMORY.md", "entries": ["보고서는 월요일에 작성합니다."]},
    ]
    assert (await server.get("/v1/settings", headers=OTHER)).json()["default_instructions"] is None
    assert (await server.get(memories_path, headers=OTHER)).json()["topics"] == []


@pytest.mark.asyncio
async def test_general_context_is_injected_on_change_and_only_relevant_memories_are_read(server, monkeypatch):
    path = await session(server)
    chat = path + "/chat"
    initial = "기억할 필요가 있다고 판단되면 일반 대화 지침에 자동으로 저장해."
    await put_settings(server,KEY,{"default_instructions": initial})
    saved = (await server.post(chat, headers=KEY, json={"message": '침실 조명 이름은 "별빛등"이야.'})).json()
    assert saved["notices"] == ["general_instruction_remembered"]
    async def context(text):
        answer = await server.post(chat, headers=KEY, json={"message": "test-context:" + text})
        return json.loads(answer.json()["message"]["content"])

    result=await context("침실 조명을 켜줘")
    assert any("별빛등" in f["excerpt"] for f in result["files"])
    assert (await context("수학 질문"))["memories"]==[]
    changed=initial+"\n간결하게 답하세요."
    await put_settings(server,KEY,{"default_instructions": changed})
    assert await context("수학 질문") == {"injections": 2, "memories": []}
    await context("compact")
    assert await context("수학 질문") == {"injections": 3, "memories": []}
    scope = server.gateway.db.general_context.scope("first")
    assert (scope / "AGENTS.md").read_text().strip() == changed
    assert "별빛등" in (scope / "MEMORY.md").read_text()


@pytest.mark.asyncio
async def test_new_general_chat_can_read_saved_memory_on_request(server):
    store = server.gateway.db.general_context
    store.remember("first", "MEMORY", "주간 보고서는 월요일에 작성합니다.", ["보고서"])
    path=await session(server)
    response=await server.post(path+"/chat",headers=KEY,json={"message":"MEMORY.md 읽어줘."})
    assert "월요일" in json.loads(response.json()["message"]["content"])["lookup"]["content"]


@pytest.mark.asyncio
async def test_general_memory_reference_is_owner_scoped(server):
    from app.general_context import journal_name
    from app.service_memory import MemoryError
    store = server.gateway.db.general_context
    name = journal_name()
    store.remember("second", name, "다른 키의 정보")
    rule = f"관련 진행은 [일지]({name})를 참고합니다."
    with pytest.raises(MemoryError, match="Missing memory reference"):
        store.remember("first", "MEMORY", rule)
    store.remember("first", name, "실제 진행")
    assert store.remember("first", "MEMORY", rule)
    assert store.relevant("first", "관련 진행")[0]["reference_topics"] == [name]
    assert "다른 키의 정보" not in str(store.lookup("first", [name]))


@pytest.mark.asyncio
async def test_general_memory_can_store_only_allowed_current_lookup_fields(server):
    from app.service_tools import Connector

    class DeviceConnector:
        read_only = True
        calls = 0

        async def list_tools(self, owner, ref):
            assert (owner, ref) == ("first", "home-ref")
            return [{"name": "list_devices", "annotations": {"readOnlyHint": self.read_only},
                     "inputSchema": {"type": "object", "additionalProperties": False}}]

        async def call_tool(self, owner, ref, tool, arguments):
            assert (owner, ref, tool, arguments) == ("first", "home-ref", "list_devices", {})
            self.calls += 1
            return {"devices": [{"name": "별빛등", "room": "침실", "status": "on"}]}

    gateway = server.gateway
    db = gateway.db
    connector = DeviceConnector()
    gateway.connectors["home-mcp"] = Connector(connector, frozenset({"list_devices"}), {
        "list_devices": ["devices.*.name", "devices.*.room"],
    })
    created = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id": "smart-home", "display_name": "스마트홈", "model": "test",
    })
    assert created.status_code == 201, created.text
    async with db.tx():
        await db.run("""
            UPDATE managed_service_profiles SET mcp_bindings=? WHERE registration_id IN (
                SELECT registration_id FROM managed_services WHERE owner_id=? AND service_id=?
            )
        """, (json.dumps([{"id": "home-mcp", "connection_ref": "home-ref"}]), "first", "smart-home"))
    path = await session(server)

    async def ask(message):
        response = await server.post(path + "/chat", headers=KEY, json={"message": message})
        assert response.status_code == 200, response.text
        body = response.json()
        return json.loads(body["message"]["content"]), body.get("notices", [])

    assert (await ask("시험용 기기를 조회해줘."))[0] == {"error": "general_fact_source_not_allowed"}
    assert connector.calls == 0
    instructions = (
        "다음 대화에 필요할 때 기기 이름만 장기기억에 자동 저장합니다.\n\n"
        "```marui-memory\n"
        '{"smart-home/home-mcp/list_devices":["devices.*.name","devices.*.status"]}\n'
        "```"
    )
    assert (await put_settings(server,KEY,{"default_instructions": instructions})).status_code == 200
    assert (await ask("시험용 기기를 조회해줘."))[0] == {"error":"general_fact_source_not_allowed"}
    policy = "/v1/settings/workspace-permissions"
    rev = (await server.get(policy, headers=KEY)).json()["revision"]
    assert (await server.put(policy,headers=KEY,json={"content":instructions,"expected_revision":rev})).is_success
    assert not (await server.get(policy,headers=OTHER)).json()["content"]
    connector.read_only = False
    assert (await ask("시험용 기기를 조회해줘."))[0] == {"error": "general_fact_source_not_read_only"}
    assert connector.calls == 0
    connector.read_only = True
    assert (await ask("시험용 기기를 조회해줘. 상태가 궁금해."))[0] ["error"] == "general_fact_evidence_unverified"
    assert (await ask("시험용 기기를 조회해줘. 위치가 궁금해."))[0] ["error"] == "general_fact_evidence_unverified"
    assert db.general_context.read_topics("first") == []
    result, notices = await ask("시험용 기기를 조회해줘.")
    assert result["status"] == "updated"
    assert notices == ["general_instruction_remembered"]
    assert db.general_context.read_topics("first") == [{
        "name": "MEMORY.md", "entries": ['smart-home/home-mcp/list_devices: devices.0.name="별빛등"'],
    }]
    assert db.general_context.instructions("first") == instructions
    assert (await ask("다른 턴의 조회 결과를 써줘."))[0] ["error"] == "general_fact_evidence_unverified"


@pytest.mark.asyncio
async def test_remember_verified_web_passage(server, monkeypatch):
    from app import web_research

    url = "https://example.org/official-contact"

    async def download(target):
        if target.host == "www.bing.com":
            return str(target), "application/rss+xml", (
                "<rss><channel><item><link>https://example.org/contact</link></item></channel></rss>"
            )
        return url, "text/html", "<title>시험 기관</title><p>시험 기관 주소는 서울시 중구입니다.</p>"

    from app.service_tools import skill_package
    from app.builtin_skills.web_search.scripts.public_web import run

    async def workflow(_, files, job, operations):
        return await run(job, lambda action, **kwargs: operations(action, kwargs))

    monkeypatch.setattr("app.key_runner.SkillRunner.workflow", workflow)
    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
    monkeypatch.setattr(web_research, "download", download)
    skill = skill_package(None, "web-search", Path(web_research.__file__).parent / "builtin_skills/web_search")
    saved = await server.put("/v1/skills", headers=KEY, json={"revision": 0, "skills": [skill]})
    assert saved.status_code == 200, saved.text
    managed = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id": "web-search", "model": "test", "display_name": "웹 서치", "ubuntu_runner": True,
        "skill_ids": [saved.json()["skills"][0]["id"]]})
    assert managed.status_code == 201, managed.text
    await put_settings(server,KEY,{"default_instructions": "인터넷 검색은 web-search에 위임한다."})
    path = await session(server)
    db = server.gateway.db

    async def ask(message):
        response = await server.post(path + "/chat", headers=KEY, json={"message": message})
        assert response.status_code == 200, response.text
        turn = response.json()
        if message.startswith("시험 기관"):
            async with asyncio.timeout(8):
                assert "plan" in turn, turn
                while turn["plan"]["phase"] != "done":
                    await asyncio.sleep(.05)
                    turn = (await server.get(path + "/turns/" + turn["turn_id"], headers=KEY)).json()
            assert turn["plan"]["deliveries"][0]["service_id"] == "web-search"
        return json.loads(turn["message"]["content"])

    assert (await ask("시험 기관의 공식 주소를 검색해줘."))["error"] in ("storage_declined","general_fact_evidence_unverified")
    assert (await ask("시험 기관의 공식 주소를 검색하되 기억하지 마."))["error"] in ("storage_declined","general_fact_evidence_unverified")
    assert (await ask("시험 기관의 공식 주소를 검색해서 기억해줘. 불일치"))["error"] == "general_fact_evidence_unverified"
    assert db.general_context.read_topics("first") == []
    assert (await ask("시험 기관의 공식 주소를 검색해서 기억해줘."))["status"] == "updated"
    source = await db.one("SELECT retrieved_at FROM web_sources WHERE url=? ORDER BY retrieved_at DESC LIMIT 1", (url,))
    note = db.general_context.read_topics("first")[0]["entries"][0]
    assert "시험 기관 주소는 서울시 중구입니다." in note and url in note and source["retrieved_at"][:10] in note
    assert db.general_context.read_topics("second") == []
    assert (await ask("다른 턴의 조회 결과를 기억해줘."))["error"] == "general_fact_evidence_unverified"
    async with db.tx():
        await db.run("UPDATE managed_service_profiles SET skill_ids='[]' WHERE registration_id=?",
                     (managed.json()["registration_id"],))
    response = await server.post(path + "/chat", headers=KEY, json={"message": "일반 질문"})
    record = await db.one("SELECT service_route_config FROM turns WHERE turn_id=?", (response.json()["turn_id"],))
    assert "web-search" not in (record["service_route_config"] or "")


@pytest.mark.asyncio
async def test_general_memory_editor_reads_and_updates_only_existing_owned_files(server):
    from app.general_context import journal_name
    ctx = server.gateway.db.general_context
    for name in ("MEMORY.md", journal_name()):
        ctx.remember("first", name, "보고서는 월요일에 작성합니다.", ["월요일"])
        path = "/v1/settings/memory/documents/" + name
        original = (await server.get(path, headers=KEY)).json()
        assert "월요일" in original["content"]
        assert "월요일" not in (await server.get(path, headers=OTHER)).text
        body = {"content":"# 새 내용", "expected_revision":original["revision"]}
        assert (await server.put(path, headers=KEY, json=body)).is_success
        assert (await server.put(path, headers=KEY, json=body)).status_code == 409
        assert ctx.markdown("first", name) == "# 새 내용"
    assert (await server.get("/v1/settings/memory/documents/memory/2026-02-29.md", headers=KEY)).status_code == 404


@pytest.mark.asyncio
async def test_legacy_general_context_is_preserved_and_never_loaded(tmp_path):
    legacy = tmp_path / "general_context" / "old"
    (legacy / "topics").mkdir(parents=True)
    originals = {name: ("old-" + name).encode() for name in ("AGENT.md","USER.md","memory.md","topics/example.md")}
    for name, value in originals.items():
        (legacy / name).write_bytes(value)
    db = Store(tmp_path)
    await db.open()
    async with db.tx():
        await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES ('old','test','user',0)")
    await db.close()
    await db.open()
    try:
        ctx = db.general_context
        assert "old-" not in str([ctx.markdown("old", n) for n in ctx.documents("old")])
        ctx.remember("old", "MEMORY", "새로 저장한 정보")
        assert all((legacy / n).read_bytes() == value for n, value in originals.items())
    finally:
        await db.close()

def test_model_cannot_change_document_permissions_or_store_secrets(tmp_path):
    from app.general_context import GeneralContextStore
    from app.service_memory import MemoryError

    store = GeneralContextStore(tmp_path)
    for block in ("marui-approval", "marui-memory"):
        policy = f"```{block}\nallow edit\n```"
        with pytest.raises(MemoryError, match="permissions"):
            store.validate_model_document("AGENTS.md", "", policy)
        with pytest.raises(MemoryError, match="permissions"):
            store.validate_model_document("AGENTS.md", policy, "")
    with pytest.raises(MemoryError):
        store.remember_document("first", "USER.md", "gw_" + "a" * 40, None)
    assert store.markdown("first", "USER.md") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_model_routes_and_edits_markdown_without_opt_in(server, instant):
    store = server.gateway.db.general_context
    store.write_markdown("first", "USER.md", "# 기존 문구")
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server)

    async def ask(text):
        response = await server.post(path + "/chat", headers=KEY, json={"message": text})
        assert response.status_code == 200, response.text
        return response.json()

    declined = await ask("Instant에서는 두 문장이 편해. 저장하지 마.")
    assert "general_profile_updated" not in declined.get("notices", [])
    assert store.markdown("first", "USER.md") == "# 기존 문구"
    answer = await ask("Instant에서는 두 문장이 편해.")
    assert answer["notices"] == ["general_profile_updated"]
    steps = answer["work_history"]["items"]
    assert [row["label"] for row in steps] == ["문서 읽기 · markdown_document", "문서 수정 · markdown_document"]
    assert "USER.md" not in str(steps) and "두 문장" not in str(steps)
    history = (await server.get(path + "/history", headers=KEY)).json()["data"]
    assert history[-1]["work_history"] == answer["work_history"]
    assert store.markdown("first", "USER.md") == "# 기존 문구\n- 두 문장으로 답한다."
    assert "저장했습니다" not in (await ask("USER.md를 읽을 수 있어?"))["message"]["content"]
    assert (await ask("USER.md에서 두 문장을 한 문장으로 바꿔줘."))["message"]["content"] == "USER.md 지침을 저장했습니다."
    assert (await ask("Instant는 세 문장이 좋아."))["notices"] == ["general_profile_updated"]
    assert store.markdown("first", "USER.md") == "# 기존 문구\n- 세 문장으로 답한다."
    assert (await ask("예약은 보통 아침 8시가 좋아."))["notices"] == ["general_profile_updated"]
    assert store.markdown("first", "USER.md").endswith("- 기본 예약 시간은 아침 8시다.")
    assert "두 문장" not in store.instructions("first")
    assert store.read_topics("first") == []
    assert "세 문장" not in (store.markdown("second", "USER.md") or "")


@pytest.mark.asyncio
async def test_profile_memory_write_commits_to_user_document(server):
    path = await session(server)
    shot = await server.post(path + "/chat", headers=KEY, json={"message": "내 모니터는 A 모델이야. 장기기억에 저장해줘."})
    assert shot.json()["notices"] == ["general_profile_updated"]
    store = server.gateway.db.general_context
    assert "모니터는 A 모델입니다." in store.markdown("first", "USER.md")
    assert "document-user" not in store.index("first")


@pytest.mark.asyncio
async def test_old_workspace_connector_cannot_write_gateway_files(server):
    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={"message": "test-workspace-edit"})
    assert response.status_code == 200
    assert "workspace_tool_retired" in response.json()["message"]["content"]
    root = server.gateway.db.general_context.scope("first")
    assert not (root / "workspace" / "notes.txt").exists()


@pytest.mark.asyncio
async def test_general_document_tree_reads_and_revision_checked_writes(server):

    root = "/v1/settings/memory/documents"
    paths = (await server.get(root, headers=KEY)).json()["paths"]
    assert {"AGENTS.md", "SOUL.md", "IDENTITY.md", "USER.md", "MEMORY.md", "BOOTSTRAP.md", "memory/"} <= set(paths)
    path = root + "/USER.md"
    first = (await server.get(path, headers=KEY)).json()
    body = {"content": "# 장비\n- 모니터 A", "expected_revision": first["revision"]}
    assert (await server.put(path, headers=KEY, json=body)).status_code == 200
    assert (await server.put(path, headers=KEY, json=body)).status_code == 409
    assert (await server.get(path, headers=OTHER)).json()["content"] == first["content"]
    store = server.gateway.db.general_context
    assert store.markdown("first","USER.md")==body["content"]
    assert store.remember_document("first", "USER.md", "모니터 B", "모니터 A")
    assert not store.remember_document("first", "USER.md", "모니터 B", None)
    assert store.markdown("first", "USER.md") == "# 장비\n- 모니터 B"
    assert (await server.get(root + "/memory.md", headers=KEY)).status_code == 404


@pytest.mark.asyncio
async def test_tts_authentication_and_audio(server, monkeypatch):
    calls = []

    class Speech:
        def __init__(self, text, *, voice, rate):
            calls.append((text, voice, rate))

        async def stream(self):
            yield {"type": "audio", "data": b"first"}
            yield {"type": "WordBoundary"}
            yield {"type": "audio", "data": b"second"}

    monkeypatch.setattr("app.main.edge_tts.Communicate", Speech)
    path = "/v1/tts"
    body = {"text": " 안녕하세요. "}
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        result = await server.post(path, json=body, headers=headers)
        assert result.status_code == 401
        assert result.json()["error"]["code"] == "invalid_api_key"
    assert calls == []

    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE clients SET codex_access=0, antigravity_access=1 WHERE owner_id='second'")
    result = await server.post(path, headers=OTHER, json=body)
    assert result.status_code == 200
    assert result.headers["content-type"] == "audio/mpeg"
    assert result.headers["cache-control"] == "no-store"
    assert result.content == b"firstsecond"
    assert calls == [("안녕하세요.", "ko-KR-SunHiNeural", "+0%")]

    body = {"text": "가 " * 2000, "voice": "ko-KR-HyunsuMultilingualNeural", "rate": "-15%"}
    assert (await server.post(path, headers=KEY, json=body)).status_code == 200
    assert calls[-1] == (body["text"].strip(), body["voice"], body["rate"])
    for invalid, param in [({"text": " \t "}, "text"), ({"text": "가" * 2001}, "text"),
                           ({"text": "안녕하세요", "rate": "15%"}, "rate")]:
        result = await server.post(path, headers=KEY, json=invalid)
        assert result.status_code == 422
        assert result.json()["error"]["param"] == f"body.{param}"
    assert len(calls) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,status,code", [
    ("empty", 502, "tts_empty_audio"),
    ("upstream", 502, "tts_upstream_error"),
    ("timeout", 503, "tts_timeout"),
])
async def test_tts_upstream_failures(server, monkeypatch, failure, status, code):
    from edge_tts.exceptions import IncompleteAudio

    class Speech:
        def __init__(self, *_args, **_kwargs):
            pass

        async def stream(self):
            yield {"type": "WordBoundary"}
            if failure == "upstream":
                yield {"type": "audio", "data": b"partial"}
                raise IncompleteAudio("upstream details")
            if failure == "timeout":
                await asyncio.sleep(1)

    monkeypatch.setattr("app.main.edge_tts.Communicate", Speech)
    monkeypatch.setattr("app.main.TTS_TIMEOUT", 0.01)
    result = await server.post("/v1/tts", headers=KEY, json={"text": "안녕하세요"})
    assert result.status_code == status
    assert result.json()["error"]["code"] == code
    assert "upstream details" not in result.text


@pytest.mark.asyncio
@pytest.mark.parametrize("delegated", [False, True])
async def test_existing_chat_runner_switch_keeps_history(server, monkeypatch, delegated):
    db = server.gateway.db
    owner_id, headers = ("second", OTHER) if delegated else ("first", KEY)
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id=?", (owner_id,))
    calls = []
    async def execute(db, owner, channel, arguments, signal):
        calls.append((owner, channel, arguments))
        return {"stdout": "/workspace", "exit_code": 0}
    monkeypatch.setattr("app.key_runner.execute", execute)
    sid = (await server.post("/v1/sessions", headers=headers, json={})).json()["session_id"]
    path = f"/v1/sessions/{sid}/chat"
    async def probe(message):
        response = await server.post(path, headers=headers, json={"message":message})
        assert response.status_code == 200, response.text
        return json.loads(response.json()["message"]["content"])
    assert not (await probe("runner-probe before"))["connected"]
    for state in [True, False]:
        changed = await server.put("/v1/settings/general/runner/general",headers=headers,json={"connected":state})
        assert changed.status_code == 200
        result = await probe("runner-probe " + str(state))
        if state:
            assert result["stdout"] == "/workspace"
        else:
            assert not result["connected"] and "runner-probe before" in result["history"]
    assert calls == [(owner_id, "general", {"script":"pwd"})]
    assert not server.gateway.approvals.pending


@pytest.mark.asyncio
async def test_empty_response_remains_visible_and_can_be_retried(server):
    path = await session(server)
    empty = await server.post(path + "/chat", headers=KEY, json={"message": "no-answer", "async": True})
    original = path + "/turns/" + empty.json()["turn_id"]
    result = await wait_status(server, original, "failed")
    assert result["error"] == "empty_response" and result["message"] is None
    assert (await server.get(path + "/history", headers=KEY)).json()["data"] == []
    history = (await server.get(path + "/history?include_incomplete=true", headers=KEY)).json()["data"]
    assert history[0]["input"]["content"] == "no-answer" and history[0]["error"] == "empty_response"
    headers = KEY | {"Idempotency-Key": "retry-test"}
    assert (await server.post(original + "/retry", headers=OTHER)).status_code == 404
    retried = await server.post(original + "/retry", headers=headers)
    assert retried.status_code == 202
    assert (await server.post(original + "/retry", headers=headers)).json()["turn_id"] == retried.json()["turn_id"]
    result = await wait_status(server, path + "/turns/" + retried.json()["turn_id"], "completed")
    assert result["message"]["content"] == "응답 no-answer"


@pytest.mark.asyncio
async def test_bearer_instructions_update_existing_codex_session(server):
    console = "/v1/admin/keys"
    payload = {"purpose": "지침 테스트", "access": "codex"}
    issued = (await server.post(console, headers=KEY, json=payload | {"default_instructions": " 처음 "})).json()
    assert issued["default_instructions"] == seed_custom_instructions("처음")
    bearer = {"Authorization": "Bearer " + issued["token"]}
    route = console + "/" + issued["owner_id"]
    created = await server.post("/v1/sessions", headers=bearer, json={"instructions": "대화 지침"})
    session_path = "/v1/sessions/" + created.json()["session_id"]

    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE workspace_setup SET state='done' WHERE owner_id=?", (issued["owner_id"],))
    async def answer():
        response = await server.post(session_path + "/chat", headers=bearer, json={"message": "check-key-instructions"})
        return response.json()["message"]["content"]

    from app.context_guides import split
    core, detail = split(seed_custom_instructions("처음"))
    assert detail and (await answer()) == "대화 지침\n" + core
    assert (await server.patch(route + "/instructions", headers=bearer,
                               json={"default_instructions": "금지"})).status_code == 403
    saved = await server.patch(route, headers=KEY, json=payload | {"default_instructions": "새 지침"})
    assert saved.json()["default_instructions"] == "새 지침"
    assert (await answer()).splitlines()[-1] == "새 지침"
    assert (await server.patch(route, headers=KEY, json=payload)).json()["default_instructions"] == "새 지침"
    assert (await server.patch(route, headers=KEY, json=payload | {"default_instructions": "  "})).json()["default_instructions"] is None
    assert await answer() == "대화 지침"

    protected = console + "/first"
    assert (await server.patch(protected, headers=KEY, json=payload)).status_code == 409
    assert (await server.patch(protected + "/instructions", headers=KEY,
                               json={"default_instructions": "운영 지침"})).json()["default_instructions"] == "운영 지침"
    assert (await server.patch(protected + "/instructions", headers=KEY,
                               json={"default_instructions": "X" * 10001})).status_code == 200


@pytest.mark.asyncio
async def test_key_skills_isolation_and_updates(server):
    route = "/v1/skills"
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    path = await session(server)
    created = await server.post("/v1/sessions", headers=OTHER, json={})
    other_path = "/v1/sessions/" + created.json()["session_id"]

    async def skills_from_model(session_path=path, headers=KEY):
        response = await server.post(session_path + "/chat", headers=headers, json={"message": "check-key-skills"})
        assert response.status_code == 200, response.text
        return json.loads(response.json()["message"]["content"])

    # Admin key-page skill endpoints are removed; skills are managed only via /v1/skills.
    assert (await server.get("/v1/admin/keys/first/skills", headers=KEY)).status_code == 404
    assert (await server.put("/v1/admin/keys/first/skills", headers=KEY, json={"revision": 0, "skills": []})).status_code == 404

    skill = {"name": "보고서", "content": "# 보고서\n\n결론부터 작성합니다."}
    initial = (await server.get(route, headers=KEY)).json()
    assert initial["revision"] == 0
    assert [item["id"] for item in initial["skills"]] == ["terminal"]
    assert await skills_from_model() is None

    assert (await server.put(route, headers=KEY, json={"revision": 0, "skills": [skill, skill]})).status_code == 422

    saved = await server.put(route, headers=KEY, json={"revision": 0, "skills": [skill]})
    assert saved.status_code == 200, saved.text
    skill_id = saved.json()["skills"][0]["id"]
    assert saved.json()["revision"] == 1
    from app.skill_format import standard
    skill["content"]=standard(skill["content"],skill["name"])
    assert saved.json()["skills"] == [skill | {"id": skill_id, "files": []}]
    assert (await server.put(route, headers=KEY, json={"revision": 0, "skills": []})).status_code == 409
    assert await skills_from_model() == [skill]
    assert await skills_from_model(other_path, OTHER) is None

    updated = skill | {"id": skill_id, "content": "결론을 한 문장으로 작성합니다."}
    assert (await server.put(route, headers=KEY, json={"revision": 1, "skills": [updated]})).status_code == 200
    assert await skills_from_model() == [skill | {"content": standard(updated["content"],skill["name"])}]
    removed = await server.put(route, headers=KEY, json={"revision": 2, "skills": []})
    assert removed.json()["revision"] == 3 and removed.json()["skills"] == []
    assert await skills_from_model() == []


@pytest.mark.asyncio
async def test_chat_skill_files_preserve_owner_identity_and_require_admin(server):
    route = "/v1/skills"
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    legacy = {"name": "보고서", "content": "요약을 작성합니다."}
    db = server.gateway.db
    response = await server.put(route, headers=OTHER, json={"revision": 0, "skills": [legacy]})
    assert response.status_code == 200
    connected = await server.post("/v1/browser/login", headers=origin | OTHER)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={connected.cookies[CHAT_COOKIE]}"}
    state = await server.get(route, headers=browser)
    assert state.headers["cache-control"] == "no-store"
    state = state.json()
    assert state["can_edit"] is True
    skill = state["skills"][0]
    skill_id = skill["id"]
    from app.skill_format import standard
    legacy["content"]=standard(legacy["content"],legacy["name"])
    assert skill == legacy | {"id": skill_id, "files": []}
    assert [item["id"] for item in (await server.get(route, headers=KEY)).json()["skills"]] == [
        "terminal",
    ]
    assert (await server.get(route)).status_code == 401

    file = {"path": "references/가이드/작성 기준.md", "content": "파일 전용 텍스트"}
    files = [file, {"path": "other/내부 메모.md", "content": "대화에 전달하지 않는 파일"}]
    second_skill = {"name": "체크리스트", "content": "항목을 점검합니다.", "files": []}
    body = {"revision": state["revision"], "skills": [skill | {"files": files}, second_skill]}
    assert (await server.put(route, json=body)).status_code == 401
    editor = browser
    unsafe = body | {"skills": [skill | {"files": [file | {"path": "../private.md"}]}]}
    assert (await server.put(route, headers=editor, json=unsafe)).status_code == 422
    collision = body | {"skills": [skill | {"files": [file, {"path": "REFERENCES", "content": ""}]}]}
    assert (await server.put(route, headers=editor, json=collision)).status_code == 422

    saved = await server.put(route, headers=editor, json=body)
    assert saved.status_code == 200, saved.text
    second_skill_id = saved.json()["skills"][1]["id"]
    second_skill["content"]=standard(second_skill["content"],second_skill["name"])
    assert saved.json()["skills"] == [skill | {"files": files}, second_skill | {"id": second_skill_id}]
    assert (await server.put(route, headers=editor, json=body)).status_code == 409

    renamed = await server.put(route, headers=editor, json={
        "revision": saved.json()["revision"],
        "skills": [skill | {"name": "이름 변경", "files": files}, second_skill | {"id": second_skill_id}],
    })
    assert renamed.status_code == 200, renamed.text
    current = (await server.get(route, headers=browser)).json()
    assert current["skills"][0] == skill | {"name": "이름 변경", "files": files}
    created = await server.post("/v1/sessions", headers=OTHER, json={})
    path = "/v1/sessions/" + created.json()["session_id"]
    response = await server.post(path + "/chat", headers=OTHER, json={"message": "check-key-skills"})
    expected = [
        legacy | {"name": "이름 변경", "references": [file]},
        {"name": "체크리스트", "content": second_skill["content"]},
    ]
    assert json.loads(response.json()["message"]["content"]) == expected

    # Managed service with multiple skills and per-MCP connection_ref binding
    managed = await server.post("/v1/managed-services", headers=OTHER, json={
        "service_id": "notes", "display_name": "보고서 서비스", "model": "test",
        "skill_ids": [skill_id, second_skill_id],
        "mcp_bindings": [{"id": "google-sheets", "connection_ref": "mcpconn_notes_1"}],
    })
    assert managed.status_code == 201, managed.text
    managed_body = managed.json()
    assert managed_body["skill_ids"] == [skill_id, second_skill_id]
    assert managed_body["mcp_bindings"] == [{"id": "google-sheets", "connection_ref": "mcpconn_notes_1"}]
    assert managed_body["mcp_connection_ref"] == "mcpconn_notes_1"
    assert managed_body["ready"] is True

    settings = await put_settings(server,OTHER,{"default_instructions": "보고서 요청을 notes로 전달한다."})
    assert settings.status_code == 200, settings.text
    forwarded = await server.post(path + "/chat", headers=OTHER, json={"message": "test-service:notes:check-key-skills"})
    task_id = forwarded.json()["service_forward"]["task_id"]
    async with asyncio.timeout(5):
        while True:
            result = (await server.get("/v1/services/tasks/" + task_id, headers=OTHER)).json()
            if result["status"] not in {"queued", "running"}:
                break
            await asyncio.sleep(.05)
    assert result["status"] == "completed", result
    assert json.loads(result["reply"]) == [
        expected[0] | {"skill_id": skill_id, "paths": ["SKILL.md", *(f["path"] for f in files)]},
        expected[1] | {"skill_id": second_skill_id, "paths": ["SKILL.md"]},
    ]

    # Session-scoped lifecycle & memory APIs from chat UI
    svc_sid = managed_body["session_id"]
    paused = await server.post(f"/v1/sessions/{svc_sid}/service-pause", headers=OTHER)
    assert paused.status_code == 200 and paused.json()["enabled"] is False
    resumed = await server.post(f"/v1/sessions/{svc_sid}/service-resume", headers=OTHER)
    assert resumed.status_code == 200 and resumed.json()["enabled"] is True
    file="/service-workspace/documents/MEMORY.md"
    original=(await server.get(f"/v1/sessions/{svc_sid}"+file,headers=OTHER)).json()
    saved=await server.put(f"/v1/sessions/{svc_sid}"+file,headers=OTHER,json={"expected_revision":original["revision"],"content":"- 요약 우선"})
    assert saved.is_success
    restarted = await server.post(f"/v1/sessions/{svc_sid}/service-restart", headers=OTHER)
    assert restarted.status_code == 200 and restarted.json()["session_id"] != svc_sid
    new_svc_sid = restarted.json()["session_id"]
    assert (await server.get(f"/v1/sessions/{new_svc_sid}"+file, headers=OTHER)).json()["content"]=="- 요약 우선"
    assert (await server.delete(f"/v1/sessions/{new_svc_sid}/service", headers=OTHER)).status_code == 200
    assert (await server.get("/v1/managed-services", headers=OTHER)).json()["data"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("service_id,allowed,connected", [
    ("notes", True, True), ("notes", True, False), ("notes", False, True),
    ("terminal", True, True), ("terminal", True, False), ("terminal", False, True),
])
async def test_service_runner_access_and_output(server, monkeypatch, service_id, allowed, connected):
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=? WHERE owner_id='first'", (int(allowed),))
    calls = []
    async def execute(db, owner, channel, args, signal):
        calls.append((owner, channel))
        script = args["script"]
        stdout = (base64.b64encode(b"print(6 * 7)\n").decode() if "os.fdopen" in script else "Linux\n42\n") if service_id == "notes" else (
            "SGVsbG8gV29ybGQK" if "base64 -w0" in script else "Hello World\n")
        if "picture.jpg" in script:
            stdout = base64.b64encode(b"\xff\xd8\xff\xd9").decode()
        return {"stdout":stdout, "stderr":"", "exit_code":0}
    async def workflow(_, files, job, operations):
        try:
            return await operations("terminal.run", job["arguments"])
        finally:
            await operations.close()
    monkeypatch.setattr("app.key_runner.execute",execute)
    monkeypatch.setattr("app.key_runner.SkillRunner.workflow", workflow)
    source = await session(server)
    response = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id":service_id,"display_name":service_id,"model":"test","ubuntu_runner":connected,
        "runner_shell_mode":"auto", "runner_file_mode":"auto",
        "skill_ids":["terminal"] if service_id == "terminal" else []})
    assert response.status_code == 201, response.text
    sid = response.json()["session_id"]
    await put_settings(server,KEY,{"default_instructions":f"테스트 요청을 {service_id}로 전달한다."})
    message = "test-service:" + service_id + (":bash" if service_id == "notes" else ":hello")
    sent = await server.post(source+"/chat", headers=KEY,json={"message":message})
    path = "/v1/services/tasks/" + sent.json()["service_forward"]["task_id"]
    assert (await server.get(path, headers=OTHER)).status_code == 404
    async with asyncio.timeout(10):
        while True:
            task = (await server.get(path, headers=KEY)).json()
            assert not task.get("approvals")
            if task["status"] not in ("running","queued"):
                break
            await asyncio.sleep(.05)
    assert task["status"] == "completed", task
    if not (allowed and connected):
        assert not calls
    elif service_id == "notes":
        assert calls == [("first","service:"+sid)] * 3
        artifact, picture = task["attachments"]
        assert picture["name"] == "picture.jpg" and picture["preview"] == "image"
        inline = await server.get(picture["url"]+"?preview=true", headers=KEY)
        assert inline.status_code == 200 and inline.headers["content-type"] == "image/jpeg"
        assert (await server.get(picture["url"]+"?preview=true", headers=OTHER)).status_code == 404
        assert artifact["name"] == "calc.py"
        assert (await server.get(artifact["url"],headers=KEY)).content == b"print(6 * 7)\n"
        assert (await server.get(artifact["url"],headers=OTHER)).status_code == 404
        assert json.loads(task["reply"])["attached_files"] == ["calc.py", "picture.jpg"]
        assert json.loads(task["reply"])["stdout"] == "Linux\n42\n"
    else:
        assert calls == [("first","service:"+sid)] * 2
        assert json.loads(task["reply"])["run"]["exit_code"] == 0
        artifact, = task["attachments"]
        assert artifact["url"].startswith(source+"/turns/")
        assert (await server.get(artifact["url"],headers=KEY)).content == b"Hello World\n"
        assert (await server.get(artifact["url"],headers=OTHER)).status_code == 404


@pytest.mark.asyncio
async def test_gateway_starts_without_private_skills(tmp_path, monkeypatch):
    from app import service_tools, skill_files
    monkeypatch.setattr(service_tools, "BANK_DIRECTORY", tmp_path / "missing")
    monkeypatch.delenv("LEGACY_LEDGER_OWNER_ID", raising=False)
    db = Store(tmp_path / "new")
    app = create_app(db, Codex([sys.executable, str(FAKE)]))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/health")).json() == {"status": "ok"}
        initial = await skill_files.load(db, "new-owner")
        assert [s["id"] for s in initial["skills"]] == ["terminal"]
        assert not await db.one("SELECT 1 FROM skill_catalogs")


def sample_skill():
    return {"id": "skill_" + "a" * 32, "name": "Sample", "content": "Example", "files": [
        {"path": "scripts.json", "content": json.dumps({"sample": {
            "path": "scripts/sample.py", "input_schema": {"type": "object"}}})},
        {"path": "scripts/sample.py", "content": "def run(arguments):\n    return {}\n"},
    ]}


@pytest.mark.asyncio
async def test_service_skill_edits_are_scoped_to_the_current_key(server):
    from app.service_tools import selected_service_skills

    route = "/v1/skills"
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    from app import skill_files
    from app.service_tools import terminal_skill
    db = server.gateway.db
    async with db.tx():
        await skill_files.save(db, "second", 1, [sample_skill(), terminal_skill()])
    state = (await server.get(route, headers=OTHER)).json()
    bank, terminal = state["skills"]
    assert terminal["id"] == "terminal" and "terminal_run_code" in terminal["content"]
    assert {file["path"] for file in terminal["files"]} == {"scripts/run_code.py"} and terminal["tools"]
    assert bank["id"] == "skill_" + "a" * 32
    assert bank["name"] == "Sample"
    assert {"scripts.json", "scripts/sample.py"} <= {item["path"] for item in bank["files"]}
    body = {"revision": state["revision"], "skills": [
        bank | {"content": "변경된 업무 지침"}, terminal | {"name": "코드 실행", "content": "변경된 실행 지침"},
    ]}
    assert (await server.put(route, json=body)).status_code == 401
    editor = OTHER
    bad_files = [{"path": "scripts.json", "content": "!"}]
    assert (await server.put(route, headers=editor, json=body | {
        "skills": [bank | {"files": bad_files}],
    })).json()["error"]["code"] == "invalid_service_skill_files"
    body["skills"][0]["files"] = [
        item if item["path"] != "scripts/sample.py" else item | {"content": "def run(arguments):\n    return {'updated': True}\n"}
        for item in bank["files"]
    ]
    saved = await server.put(route, headers=editor, json=body)
    assert saved.status_code == 200, saved.text
    from app.skill_format import normalize
    body["skills"]=[normalize(s) for s in body["skills"]]
    assert saved.json()["skills"] == body["skills"]
    assert (await server.get(route, headers=KEY)).json()["skills"] == [terminal]
    catalog = (await server.get("/v1/managed-services", headers=OTHER)).json()
    assert catalog["skills"] == [{"id": bank["id"], "name": bank["name"]}, {"id": "terminal", "name": "코드 실행"}]
    assert catalog["mcp_bindings"] == [{"id": "google-sheets", "name": "google-sheets"}]
    assert selected_service_skills(None, {"skill_ids": json.dumps([bank["id"]])}) == []
    assert selected_service_skills(json.dumps(saved.json()["skills"]), {
        "skill_ids": '["terminal"]',
    }) == body["skills"][1:]
    assert (await server.put(route, headers=editor, json=body)).status_code == 409


@pytest.mark.asyncio
async def test_portable_skill_migration_preserves_files_and_owner(tmp_path, monkeypatch):
    from app import skill_files
    from app.service_tools import BANK_SKILL_ID
    from app.store import LEGACY_SKILLS_SCHEMA
    db = Store(tmp_path)
    await db.open()
    monkeypatch.setenv("LEGACY_LEDGER_OWNER_ID", "first")
    bank = sample_skill() | {"id": BANK_SKILL_ID}
    custom = {"name": "메모", "content": "# 메모", "files": [{"path": "references/note.md", "content": "첫째\r\n둘째"}]}
    await db.db.executescript(LEGACY_SKILLS_SCHEMA)
    async with db.tx():
        for owner, purpose in [("first", "테스트"), ("second", "다른 키")]:
            await db.run("INSERT INTO clients(owner_id,purpose,token_hash,role,created_at) VALUES (?,?,?,'user',0)",
                         (owner,purpose,digest(owner)))
            await db.run("INSERT INTO client_skills VALUES (?,?,4)", (owner,json.dumps([bank, custom])))
        await db.run("PRAGMA user_version=36")
    await db.close()
    for _ in range(2):
        await db.open()
        try:
            first = await skill_files.load(db, "first")
            second = await skill_files.load(db, "second")
            from app.skill_format import normalize
            normalize(bank)
            assert first["revision"] == 5 and first["skills"][0] == bank
            assert [s["name"] for s in second["skills"]] == ["메모"]
            assert second["skills"][0]["files"] == custom["files"]
            row = await db.one("SELECT skills FROM skill_catalogs WHERE owner_id='first'")
            assert json.loads(row["skills"])[0] == bank
            assert not skill_files.snapshot_root(db, "first").exists()
            assert not await db.one("SELECT name FROM sqlite_master WHERE name='client_skills'")
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_sdk_and_stream(server):
    sdk = AsyncOpenAI(base_url="http://test/v1", api_key="first", http_client=server)
    assert (await sdk.models.list()).data[0].id == "test"
    params = {"model": "codex", "messages": [{"role": "user", "content": "한글"}]}
    result = await sdk.chat.completions.create(**params)
    assert result.choices[0].message.content == "응답 한글"
    assert result.usage.total_tokens == 5
    stream = await sdk.chat.completions.create(**params, stream=True, stream_options={"include_usage": True})
    chunks = [chunk async for chunk in stream]
    assert chunks[0].choices[0].delta.role == "assistant"
    assert chunks[1].choices[0].delta.content == "응답 한글"
    assert chunks[-2].choices[0].finish_reason == "stop"
    assert chunks[-1].usage.total_tokens == 5


@pytest.mark.asyncio
async def test_chat_attachments(server):
    path = await session(server)
    files = [
        {"kind": "text", "name": "source.txt", "text": "file body"},
        {"kind": "image", "name": "photo.jpg", "frames": ["/9j//9k="]},
    ]
    response = await server.post(path + "/chat", headers=KEY, json={"message": "check-attachments", "attachments": files})
    assert response.status_code == 200, response.text
    history = (await server.get(path + "/history", headers=KEY)).json()["data"]
    assert history[0]["input"]["attachments"] == [
        {"name": "source.txt", "kind": "text", "url": f"{path}/turns/{response.json()['turn_id']}/uploads/0"},
        {"name": "photo.jpg", "kind": "image", "url": f"{path}/turns/{response.json()['turn_id']}/images/user/1"},
    ]
    images = response.json()["message"]["images"]
    assert len(images) == 2 and history[0]["message"]["images"] == images
    for image in images:
        data = await server.get(image["url"], headers=KEY)
        assert data.headers["content-type"] == "image/jpeg"
        assert data.content == base64.b64decode("/9j//9k=")
    assert "/9j/" not in str(history) and "file body" not in str(history)
    # Existing attachment URLs must stop working outside the installation after conversion.
    async with server.gateway.db.tx():
        await server.gateway.db.run("INSERT INTO mobile_sessions VALUES(?,?)", (path.split("/")[-1],"private"))
    for file in history[0]["input"]["attachments"] + images:
        assert (await server.get(file["url"],headers=KEY)).status_code==404
    async with server.gateway.db.tx():
        await server.gateway.db.run("DELETE FROM mobile_sessions WHERE device='private'")
    bad = {"message": "bad", "attachments": [{"kind": "image", "name": "bad.jpg", "frames": ["invalid-data"]}]}
    assert (await server.post(path + "/chat", headers=KEY, json=bad)).status_code == 422


@pytest.mark.asyncio
async def test_runner_key_preferences(server):
    admin = "/v1/admin/keys"
    form = {"purpose": "runner settings", "access": "codex"}
    key = (await server.post(admin, json=form, headers=KEY)).json()
    assert key["runner_disk_gib"] == 8 and not key["runner_external_network"]
    path = admin + "/" + key["owner_id"]
    configured = {"runner_enabled": True, "runner_disk_gib": 14, "runner_external_network": True}
    assert (await server.patch(path, json=form | configured, headers=KEY)).status_code == 200
    edited = (await server.patch(path, json=form, headers=KEY)).json()
    assert all(edited[k] == v for k, v in configured.items())
    assert (await server.patch(path, json=form | {"runner_disk_gib": 0}, headers=KEY)).status_code == 422
    edited = (await server.patch(path, json=form | {"runner_external_network": False}, headers=KEY)).json()
    assert edited["runner_disk_gib"] == 14 and not edited["runner_external_network"]


@pytest.mark.asyncio
async def test_key_console_management_and_scopes(server):
    path = "/v1/admin/keys"
    form = {"purpose": " Android 테스트 ", "access": "antigravity"}
    redirect = await server.get("/")
    assert redirect.status_code == 307 and redirect.headers["location"] == "/marui"
    homepage = await server.get("/guides")
    assert homepage.status_code == 200 and 'href="/keys"' in homepage.text
    assert all(path in homepage.text for path in ("GET /v1/capabilities", "POST /v1/chat/completions", "GET /v1/antigravity/models"))
    assert (await server.get("/guides/style.css")).status_code == 200
    assert (await server.get("/guides/app.js")).status_code == 200
    assert 'href="/conversions"' in homepage.text
    chat_page = await server.get("/conversions")
    assert chat_page.status_code == 200 and "모델과 대화하기" in chat_page.text
    marui_page = await server.get("/marui")
    assert marui_page.status_code == 200 and "모델과 대화하기" in marui_page.text
    assert "img-src 'self' blob:" in marui_page.headers["content-security-policy"]
    assert (await server.get("/conversions/cat-icon.svg")).status_code == 200
    assert (await server.get("/conversions/cat-touch-icon.png")).status_code == 200
    assert 'id="delete-dialog"' in chat_page.text and 'aria-label="응답 중지"' in chat_page.text
    assert 'id="drawer-backdrop"' in chat_page.text
    groups = ("pinned-sessions-group", "tag-sessions-group", "sessions-title", "more-sessions", "service-sessions-group")
    positions = [chat_page.text.index(f' id="{group}"') for group in groups]
    assert positions == sorted(positions)
    assert (await server.get("/conversions/app.js")).status_code == 200
    assert (await server.get("/conversions/theme.js")).status_code == 200
    assert (await server.get("/conversions/markdown-it.js")).status_code == 200
    detailed = await server.get("/v1/models?details=true", headers=KEY)
    assert detailed.json()["data"][0]["reasoning_efforts"] == ["low"]
    rejected = await server.post("/v1/sessions", json={}, headers=KEY | {"Origin": "https://another-host"})
    assert rejected.status_code == 403
    started = await server.post("/v1/sessions", json={"reasoning_effort": "low"}, headers=KEY | {"Origin": "https://test"})
    assert started.status_code == 201 and started.json()["reasoning_effort"] == "low"
    page = await server.get("/keys")
    assert page.status_code == 200 and "Gateway 키 관리" in page.text
    assert re.search(r'<input\b(?=[^>]*\bid="purpose")(?=[^>]*\bname="purpose")', page.text)
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert (await server.get("/keys/app.js")).status_code == 200
    assert (await server.get(path)).status_code == 401
    assert (await server.post(path, json=form, headers=OTHER)).status_code == 403
    assert (await server.post(path, json=form, headers=KEY | {"Origin": "https://other"})).status_code == 403
    assert (await server.delete(path + "/first", headers=KEY)).status_code == 409

    created = await server.post(path, json=form, headers=KEY | {"Origin": "https://test"})
    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store"
    key = created.json()
    assert key["backends"] == ["antigravity"] and key["purpose"] == "Android 테스트"
    token = {"Authorization": "Bearer " + key["token"]}
    listing = await server.get(path, headers=KEY)
    assert key["token"] not in listing.text and "token_hash" not in listing.text
    assert (await server.get("/v1/models", headers=token)).json()["data"] == []
    assert (await server.post("/v1/sessions", json={}, headers=token)).status_code == 403
    body = {"model": "codex", "messages": [{"role": "user", "content": "test"}]}
    assert (await server.post("/v1/chat/completions", json=body, headers=token)).status_code == 403

    target = path + "/" + key["owner_id"]
    edited = await server.patch(target, json=form | {"access": "both"}, headers=KEY)
    assert edited.json()["backends"] == ["codex", "antigravity"]
    assert (await server.get("/v1/models", headers=token)).json()["data"][0]["id"] == "test"
    created_session = await server.post("/v1/sessions", json={}, headers=token)
    assert created_session.status_code == 201
    session_path = "/v1/sessions/" + created_session.json()["session_id"]
    assert (await server.patch(target, json=form, headers=KEY)).status_code == 200
    for suffix, payload in [("/chat", {"message": "blocked"}), ("/resume", None), ("/fork", {})]:
        assert (await server.post(session_path + suffix, json=payload, headers=token)).status_code == 403
    deleted = (await server.delete(target, headers=KEY)).json()
    assert deleted["status"] == "deleted" and deleted["enabled"] is False
    assert (await server.get("/v1/capabilities", headers=token)).status_code == 401
    assert (await server.delete(target, headers=KEY)).status_code == 404
    assert all(row["owner_id"] != key["owner_id"] for row in (await server.get(path, headers=KEY)).json()["data"])


@pytest.mark.asyncio
async def test_console_password_sessions(tmp_path):
    db = Store(tmp_path / "password-db")
    app = create_app(store=db)
    origin = {"Origin": "https://test"}
    login = "/v1/admin/login"
    keys = "/v1/admin/keys"
    password = {"password": "test-pw-10"}
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
            assert (await client.post(login, headers=origin, json=password)).status_code == 503
            await set_password(db, password["password"])
            assert (await client.post(login, json=password)).status_code == 403
            assert (await client.post(login, headers=origin, json={"password": "wrong"})).status_code == 401
            result = await client.post(login, headers=origin, json=password)
            assert result.status_code == 200
            cookie = result.headers["set-cookie"]
            assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"))
            original = client.cookies[COOKIE]
            assert (await client.get(keys)).status_code == 200
            assert (await client.get("/v1/capabilities")).status_code == 401
            create = {"purpose": "console test", "access": "codex"}
            assert (await client.post(keys, json=create)).status_code == 403
            issued = await client.post(keys, headers=origin, json=create)
            assert issued.status_code == 201 and "token" not in issued.json()
            target = keys + "/" + issued.json()["owner_id"]
            assert issued.json()["can_copy"] is True
            assert (await client.post(target + "/copy")).status_code == 403
            assert (await client.post(target + "/copy", headers=origin | KEY)).status_code == 401
            assert (await client.get(target + "/copy", headers=origin)).status_code == 405
            copied = await client.post(target + "/copy", headers=origin)
            assert copied.status_code == 200 and copied.headers["cache-control"] == "no-store"
            token = copied.json()["token"]
            assert (await client.get("/v1/capabilities", headers={"Authorization": "Bearer " + token})).status_code == 200
            listing = await client.get(keys)
            assert token not in listing.text and "token_ciphertext" not in listing.text

            async with db.tx():
                await db.run("""
                    INSERT INTO clients (owner_id, token_hash, role, enabled, created_at)
                    VALUES ('legacy',?,'user',1,0)
                """, (digest("gw_original_fixture"),))
                assert await remember_original(db, "gw_wrong_value") is None
            legacy = keys + "/legacy/copy"
            assert (await client.post(legacy, headers=origin)).status_code == 404
            async with db.tx():
                assert await remember_original(db, "gw_original_fixture") == "legacy"
                saved = await db.one("SELECT token_ciphertext FROM clients WHERE owner_id='legacy'")
                assert b"gw_original_fixture" not in saved["token_ciphertext"]
            assert (await client.post(legacy, headers=origin)).json()["token"] == "gw_original_fixture"
            async with db.tx():
                replacement_token = await rotate(db, "legacy")
            assert (await client.post(legacy, headers=origin)).json()["token"] == replacement_token
            assert (await client.delete(keys + "/legacy", headers=origin)).status_code == 200
            assert (await client.post(legacy, headers=origin)).status_code == 404
            assert (await client.post("/v1/admin/logout", headers=origin)).status_code == 200
            assert (await client.get(keys, headers={"Cookie": f"{COOKIE}={original}"})).status_code == 401
            assert (await client.post(login, headers=origin, json=password)).status_code == 200
            replacement = {"password": "new unique test passphrase"}
            await set_password(db, replacement["password"])
            assert (await client.get(keys)).status_code == 401
            assert (await client.post(login, headers=origin, json=password)).status_code == 401
            assert (await client.post(login, headers=origin, json=replacement)).status_code == 200


@pytest.mark.asyncio
async def test_persistent_browser_chat_login(tmp_path):
    db = Store(tmp_path / "db")
    origin = {"Origin": "https://test"}
    page = {"X-Chat-Client": "web"}
    login = "/v1/browser/login"
    capabilities = "/v1/capabilities"
    app = create_app(store=db)
    async with app.router.lifespan_context(app):
        async with db.tx():
            await db.run("INSERT INTO clients (owner_id,token_hash,role,created_at) VALUES ('browser',?,'operator',0)",
                         (digest("first"),))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
            assert (await client.post(login, headers=KEY)).status_code == 403
            accepted = await client.post(login, headers=KEY | origin)
            assert accepted.status_code == 200
            assert "Max-Age=2592000" in accepted.headers["set-cookie"]
            assert all(flag in accepted.headers["set-cookie"] for flag in ("HttpOnly", "Secure", "SameSite=strict"))
            saved_cookie = client.cookies[CHAT_COOKIE]
            path = "/v1/settings/workspace-permissions"
            assert (await client.get(path)).status_code == 401
            revision = (await client.get(path, headers=page)).json()["revision"]
            payload = {"content": "test rule", "expected_revision": revision}
            assert (await client.put(path, headers=page, json=payload)).status_code == 403
            assert (await client.put(path, headers=page | origin, json=payload)).is_success
            assert (await client.get(path, headers=page)).json()["content"] == "test rule"
            assert (await client.get(capabilities)).status_code == 401
            assert (await client.get("/v1/admin/keys", headers=page)).status_code == 401
            assert (await client.get("/metrics", headers=page)).status_code == 401
            assert (await client.post("/v1/sessions", headers=page, json={})).status_code == 403
            assert (await client.get(capabilities, headers=page)).status_code == 200

    restarted = create_app(store=db)
    async with restarted.router.lifespan_context(restarted):
        session = {"Cookie": f"{CHAT_COOKIE}={saved_cookie}"} | page
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=restarted), base_url="https://test") as client:
            assert (await client.get(capabilities, headers=session)).status_code == 200
            assert (await client.post("/v1/browser/logout", headers=session | origin)).status_code == 200
            assert (await client.get(capabilities, headers=session)).status_code == 401
            assert (await client.post(login, headers=KEY | origin)).status_code == 200
            async with db.tx():
                await db.run("UPDATE clients SET token_hash=? WHERE owner_id='browser'", (digest("new-key"),))
            assert (await client.get(capabilities, headers=page)).status_code == 401


@pytest.mark.asyncio
async def test_isolation_replay_fork_and_management(server):
    a = await session(server, name="One")
    b = await session(server)
    assert (await server.get(a, headers=OTHER)).status_code == 404
    assert (await server.get("/metrics", headers=OTHER)).status_code == 403
    assert (await server.get("/ready")).status_code == 401
    key = {**KEY, "Idempotency-Key": "one"}
    body = {"message": "표식", "stream": True}
    first = await server.post(a + "/chat", headers=key, json=body)
    assert first.status_code == 200 and "event: turn.completed" in first.text
    tid = first.headers["X-Turn-ID"]
    retry = await server.post(a + "/chat", headers=key, json=body)
    assert retry.headers["X-Turn-ID"] == tid
    assert (await server.post(a + "/chat", headers=key, json={"message": "other"})).status_code == 409
    replay = await server.get(a + "/turns/" + tid + "/events", headers={**KEY, "Last-Event-ID": "2"})
    assert "event: turn.queued" not in replay.text and "표식" in replay.text
    for path, answer in ((a, "응답 표식"), (b, "응답 previous")):
        response = await server.post(path + "/chat", headers=KEY, json={"message": "previous"})
        assert response.json()["message"]["content"] == answer
    assert (await server.post(a + "/close", headers=KEY)).json()["status"] == "closed"
    assert (await server.post(a + "/resume", headers=KEY)).json()["status"] == "active"
    branch = await server.post(a + "/fork", headers=KEY, json={"name": "Branch"})
    assert branch.status_code == 201 and branch.json()["session_id"] != a.split("/")[-1]
    assert (await server.delete(a, headers=KEY)).json()["codex_history_deleted"] is False
    assert (await server.get(a, headers=KEY)).status_code == 404


@pytest.mark.asyncio
async def test_fifo_parallel_cancel_failure(server, monkeypatch):
    a, b = await session(server), await session(server)
    first = await server.post(a + "/chat", headers=KEY, json={"message": "hold", "async": True})
    second = await server.post(a + "/chat", headers=KEY, json={"message": "later", "async": True})
    hold = a + "/turns/" + first.json()["turn_id"]
    queued = a + "/turns/" + second.json()["turn_id"]
    await wait_status(server, hold, "running")
    session_view = (await server.get(a, headers=KEY)).json()
    assert session_view["current_turn"] == {
        "turn_id": first.json()["turn_id"], "status": "running",
    }
    assert [(item["turn_id"], item["status"], item["input"]) for item in session_view["pending_turns"]] == [
        (first.json()["turn_id"], "running", {"role": "user", "content": "hold"}),
        (second.json()["turn_id"], "queued", {"role": "user", "content": "later"}),
    ]
    assert (await server.get(queued, headers=KEY)).json()["status"] == "queued"
    assert (await server.post(a + "/close", headers=KEY)).status_code == 409
    assert (await server.post(b + "/chat", headers=KEY, json={"message": "parallel"})).status_code == 200
    with monkeypatch.context() as changes:
        changes.setattr("app.service.MAX_TURNS", 1)
        pending = await server.post(b + "/chat", headers=KEY, json={"message": "queued in another session", "async": True})
        pending_id = pending.json()["turn_id"]
        assert (await server.get(b, headers=KEY)).json()["current_turn"] == {"turn_id": pending_id, "status": "queued"}
        assert (await server.post(b + f"/turns/{pending_id}/cancel", headers=KEY)).json()["status"] == "cancelled"
    assert (await server.post(queued + "/cancel", headers=KEY)).json()["status"] == "cancelled"
    await server.post(hold + "/cancel", headers=KEY)
    await wait_status(server, hold, "cancelled")
    response = await server.post("/v1/chat/completions", headers=KEY, json={
        "model": "codex", "messages": [{"role": "user", "content": "fail"}], "stream": True,
    })
    assert "backend_error" in response.text and "[DONE]" not in response.text


@pytest.mark.asyncio
async def test_same_session_queued_turn_waits_until_previous_finishes(server):
    a = await session(server)
    first = await server.post(a + "/chat", headers=KEY, json={"message": "hold", "async": True})
    second = await server.post(a + "/chat", headers=KEY, json={"message": "followup", "async": True})
    hold = a + "/turns/" + first.json()["turn_id"]
    queued = a + "/turns/" + second.json()["turn_id"]
    await wait_status(server, hold, "running")
    assert (await server.get(queued, headers=KEY)).json()["status"] == "queued"
    await server.post(hold + "/cancel", headers=KEY)
    await wait_status(server, hold, "cancelled")
    done = await wait_status(server, queued, "completed")
    assert done["message"]["content"] == "응답 followup"


@pytest.mark.asyncio
async def test_send_queued_now_cancels_running_and_merges_inputs(server):
    a = await session(server)
    first = await server.post(a + "/chat", headers=KEY, json={"message": "hold", "async": True})
    second = await server.post(a + "/chat", headers=KEY, json={"message": "other-queued", "async": True})
    third = await server.post(a + "/chat", headers=KEY, json={"message": "urgent-followup", "async": True})
    hold_id = first.json()["turn_id"]
    other_id = second.json()["turn_id"]
    third_id = third.json()["turn_id"]
    await wait_status(server, a + "/turns/" + hold_id, "running")
    manual = await server.post(a + "/chat", headers=KEY, json={"message": "cancel separately", "async": True})
    manual_id = manual.json()["turn_id"]
    await server.post(a + f"/turns/{manual_id}/cancel", headers=KEY)
    response = await server.post(a + f"/turns/{third_id}/send-now", headers=KEY)
    assert response.status_code == 202
    payload = response.json()
    assert payload["superseded_turn_ids"] == [hold_id, third_id]
    assert payload["input"] == {"role": "user", "content": "hold\n\nurgent-followup"}
    merged_id = payload["turn"]["turn_id"]
    pending = (await server.get(a, headers=KEY)).json()["pending_turns"]
    assert {turn["turn_id"] for turn in pending}.isdisjoint({hold_id, third_id})
    for original_id in (hold_id, third_id):
        original = await wait_status(server, a + "/turns/" + original_id, "cancelled")
        assert original["superseded_by_turn_id"] == merged_id
    merged_done = await wait_status(server, a + "/turns/" + merged_id, "completed")
    assert merged_done["message"]["content"] == "응답 hold\n\nurgent-followup"
    other_done = await wait_status(server, a + "/turns/" + other_id, "completed")
    assert other_done["message"]["content"] == "응답 other-queued"
    history = (await server.get(a + "/history?include_incomplete=true", headers=KEY)).json()["data"]
    assert {turn["turn_id"]: turn["status"] for turn in history} == {
        other_id: "completed", manual_id: "cancelled", merged_id: "completed",
    }


@pytest.mark.asyncio
async def test_rpc_disconnect_recovery_and_validation(server):
    a = await session(server)
    response = await server.post(a + "/chat", headers=KEY, json={"message": "stop-process"})
    assert response.status_code == 502
    history = await server.get(a + "/turns", headers=KEY)
    assert history.json()["data"][0]["status"] == "unknown"
    readiness = await server.get("/ready", headers=KEY)
    assert readiness.status_code == 503
    await asyncio.sleep(2.1)
    assert (await server.get("/ready", headers=KEY)).status_code == 200
    assert (await server.post(a + "/chat", headers=KEY, json={"message": "again"})).status_code == 200
    assert (await server.get("/health", headers={"Origin": "https://foreign.example"})).status_code == 403
    response = await server.post("/v1/chat/completions", headers=KEY, json={
        "model": "codex", "messages": [{"role": "user", "content": "hello"}], "temperature": 1,
    })
    assert response.status_code == 501
    assert response.json()["error"]["param"] == "body.temperature"


@pytest.mark.asyncio
async def test_stateless_idempotency_and_session_results(server):
    key = {**KEY, "Idempotency-Key": "completion-retry"}
    body = {"model": "codex", "messages": [{"role": "user", "content": "only once"}]}
    first = await server.post("/v1/chat/completions", headers=key, json=body)
    retry = await server.post("/v1/chat/completions", headers=key, json=body)
    assert first.status_code == retry.status_code == 200
    assert first.json()["id"] == retry.json()["id"]
    assert (await server.get("/v1/sessions", headers=KEY)).json()["data"] == []
    assert (await server.post("/v1/chat/completions", headers=key,
                              json={**body, "messages": [{"role": "user", "content": "different"}]})).status_code == 409


@pytest.mark.asyncio
async def test_live_backend_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("LIVE_INFERENCE", raising=False)
    db = Store(tmp_path)
    app = create_app(db)
    async with app.router.lifespan_context(app):
        async with db.tx():
            await db.run("INSERT INTO clients (owner_id,token_hash,role,enabled,created_at) VALUES ('first',?,'user',1,0)", (digest("first"),))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/health")).status_code == 200
            response = await client.get("/ready", headers=KEY)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "inference_disabled"
            spec = await client.get("/openapi.json", headers=KEY)
            assert "/v1/sessions/{session_id}/turns/{turn_id}/events" in spec.json()["paths"]
            assert (await client.get("/openapi.json")).status_code == 401


@pytest.mark.asyncio
async def test_marui_external_execution_uses_key_permission_and_claims_once(server):
    issued = await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "마루이 테스트", "access": "codex", "marui_execution": True,
    })
    assert issued.status_code == 201
    key = issued.json()
    assert key["marui_execution"] is True
    device = {"Authorization": f"Bearer {key['token']}"}
    session_response = await server.post("/v1/sessions", headers=device, json={"name": "marui-assistant"})
    assert session_response.status_code == 201
    sid = session_response.json()["session_id"]
    path = "/v1/sessions/" + sid
    relay = path + "/marui"
    request = {"request_id": "64aec980-6808-4638-ad52-808a161c1eab", "message": "거실 조명 상태 알려줘"}
    assert (await server.post(relay + "/claim", headers=OTHER)).status_code == 404
    assert (await server.get("/v1/sessions?marui_only=true", headers=device)).json()["data"] == []
    assert (await server.post(relay + "/requests", headers=device, json=request)).json()["error"]["code"] == "marui_app_offline"
    assert (await server.post(relay + "/claim", headers=device)).json() == {"request": None}
    paired = (await server.get(path, headers=device)).json()
    assert paired["marui_execution"] is True and paired["marui_online"] is True
    choices = (await server.get("/v1/sessions?marui_only=true", headers=device)).json()["data"]
    assert [(session["session_id"], session["marui_online"]) for session in choices] == [(sid, True)]
    assert (await server.get("/v1/sessions?marui_only=true", headers=OTHER)).json()["data"] == []

    browser_origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    signed_in = await server.post("/v1/browser/login", headers={**browser_origin, **device})
    assert signed_in.status_code == 200
    browser = {**browser_origin, "Cookie": f"{CHAT_COOKIE}={signed_in.cookies[CHAT_COOKIE]}"}
    assert (await server.post(relay + "/claim", headers=browser)).status_code == 403
    enqueued = await server.post(relay + "/requests", headers=browser, json=request)
    assert enqueued.status_code == 202
    assert enqueued.json()["status"] == "queued"
    assert enqueued.json()["created_at"] and enqueued.json()["completed_at"] is None
    assert (await server.post(relay + "/requests", headers=browser, json=request)).json() == enqueued.json()

    claims = await asyncio.gather(*(server.post(relay + "/claim", headers=device) for _ in range(2)))
    claimed, = [response.json()["request"] for response in claims if response.json()["request"]]
    assert claimed["message"] == request["message"]
    status_path = relay + "/requests/" + request["request_id"]
    assert (await server.get(status_path, headers=OTHER)).status_code == 404
    assert (await server.get(status_path, headers=browser)).json()["status"] == "running"
    assert (await server.post(path + "/chat", headers=browser, json={"message": "별도 대화"})).status_code == 409

    completed = await server.post(path + "/chat", headers={**device, "X-Marui-Claim": claimed["claim_id"]},
                                  json={"message": "앱 전용 도구 지침과 내부 메시지"})
    assert completed.status_code == 200
    waited = await server.post(path + "/chat", headers={**device, "X-Marui-Claim": claimed["claim_id"]},
                               json={"message":"sleep-display"})
    assert waited.status_code == 200 and "sleep-display" in waited.json()["message"]["content"]
    endpoint = status_path + "/result"
    result = {"claim_id": claimed["claim_id"], "ok": True, "reply": "거실 조명 상태를 확인했어요."}
    assert (await server.post(endpoint, headers=browser, json=result)).status_code == 403
    assert (await server.post(endpoint, headers=device, json=result)).status_code == 200
    assert (await server.post(endpoint, headers=device, json={**result, "reply": "중복 보고"})).status_code == 200
    finished = (await server.get(status_path, headers=browser)).json()
    assert finished["reply"] == result["reply"]
    assert finished["completed_at"] >= finished["created_at"]
    history = (await server.get(path + "/history", headers=browser)).json()["data"]
    assert len(history) == 1
    assert history[0]["input"]["content"] == request["message"]
    assert history[0]["message"]["content"] == result["reply"]
    assert history[0]["created_at"] == finished["created_at"]
    assert history[0]["completed_at"] == finished["completed_at"]

    management_path = "/v1/admin/keys/" + key["owner_id"]
    pending = request | {"request_id": "82d5d352-a943-4c60-813b-e6a6744b050d"}
    assert (await server.post(relay + "/requests", headers=browser, json=pending)).status_code == 202
    assert (await server.patch(management_path, headers=KEY, json={
        "purpose": key["purpose"], "access": "codex", "marui_execution": False,
    })).json()["marui_execution"] is False
    assert (await server.get("/v1/capabilities", headers=device)).json()["features"]["marui_execution"] is False
    assert (await server.post(relay + "/claim", headers=device)).status_code == 403
    assert (await server.post(relay + "/requests", headers=browser, json=request)).status_code == 403

    assert (await server.patch(management_path, headers=KEY, json={
        "purpose": key["purpose"], "access": "codex", "marui_execution": True,
    })).json()["marui_execution"] is True
    cancelled = await server.get(relay + "/requests/" + pending["request_id"], headers=device)
    assert cancelled.json()["status"] == "failed"
    assert (await server.post(relay + "/claim", headers=device)).json() == {"request": None}

@pytest.mark.asyncio
async def test_marui_auto_routes_only_once_to_an_active_online_session(server):
    key = (await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "자동 전달 테스트", "access": "codex",
    })).json()
    headers = {"Authorization": f"Bearer {key['token']}"}
    assert (await server.get("/v1/capabilities", headers=headers)).json()["features"]["marui_execution"] is False
    assert (await server.patch(f"/v1/admin/keys/{key['owner_id']}", headers=KEY, json={
        "purpose": key["purpose"], "access": "codex", "marui_execution": True,
    })).status_code == 200
    assert (await server.get("/v1/capabilities", headers=headers)).json()["features"]["marui_execution"] is True

    async def make_chat(name, auth=headers):
        created = await server.post("/v1/sessions", headers=auth, json={"name": name})
        assert created.status_code == 201
        return "/v1/sessions/" + created.json()["session_id"]

    source = await make_chat("웹 대화")
    skip = await server.post("/v1/settings/first-setup", headers=headers, json={"later": True})
    assert skip.json()["reply"] == "다음에 필요할 때 언제든 말씀해주세요"
    active = await make_chat("활성 단말")
    secondary = await make_chat("두 번째 단말")
    closed = await make_chat("닫힌 단말")
    offline = await make_chat("접속 종료 단말")
    foreign = await make_chat("다른 키의 단말", OTHER)
    idle = await make_chat("최근에 사용한 유휴 단말")
    now = time.time()
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET marui_execution=1 WHERE owner_id='second'")
        for path, status, seen in ((active, "active", 5), (secondary, "active", 10), (idle, "idle", 0),
                                   (closed, "closed", 0), (offline, "active", 40), (foreign, "active", 0)):
            await db.run("UPDATE sessions SET status=?, marui_seen_at=? WHERE session_id=?",
                         (status, now - seen, path.rsplit("/", 1)[1]))

    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    login = await server.post("/v1/browser/login", headers={**origin, **headers})
    browser = {**origin, "Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    normal = await server.post(source + "/chat", headers=browser, json={"message": "기기 제어가 가능해?"})
    assert normal.status_code == 200 and "marui_forward" not in normal.json()
    direct = await server.post(source + "/chat", headers=headers, json={"message": "거실 조명 켜줘"})
    assert direct.status_code == 200 and "marui_forward" not in direct.json()

    plain = await server.post(source + "/chat", headers=browser, json={"message": "거실 조명 켜줘"})
    assert plain.status_code == 200 and "marui_forward" not in plain.json()
    request = {"message": "마루이 서비스에 전달해 줘. 연결 확인"}
    request_headers = {**browser, "Idempotency-Key": "marui-forwarded"}
    response = await server.post(source + "/chat", headers=request_headers, json=request)
    assert response.status_code == 200
    turn = response.json()
    relay = turn["marui_forward"]
    assert relay["session_id"] == active.rsplit("/", 1)[1]
    assert relay["status"] == "queued"
    assert (await server.post(source + "/chat", headers=request_headers, json=request)).json()["marui_forward"] == relay
    for other in (secondary, closed, offline):
        assert (await server.post(other + "/marui/claim", headers=headers)).json()["request"] is None
    claimed = (await server.post(active + "/marui/claim", headers=headers)).json()["request"]
    assert claimed["message"] == request["message"]
    assert claimed["request_id"] == relay["request_id"]
    assert (await server.post(active + "/marui/claim", headers=headers)).json()["request"] is None
    done = {"claim_id": claimed["claim_id"], "ok": True, "reply": "조명 요청 처리 완료"}
    assert (await server.post(active + "/marui/requests/" + relay["request_id"] + "/result",
                              headers=headers, json=done)).status_code == 200
    origin_turn = source + "/turns/" + turn["turn_id"]
    stored = (await server.get(origin_turn, headers=browser)).json()
    assert stored["message"]["content"] == done["reply"]
    assert stored["marui_forward"]["status"] == "completed"
    assert stored["marui_forward"]["completed_at"] >= stored["created_at"]
    history = (await server.get(source + "/history", headers=browser)).json()["data"]
    assert history[-1]["message"]["content"] == done["reply"]
    assert history[-1]["marui_forward"]["completed_at"] == stored["marui_forward"]["completed_at"]
    stream = (await server.get(origin_turn + "/events", headers=browser)).text
    assert '"marui_route"' not in stream and '"marui_forward"' in stream

    # Select the next receiver automatically, then fail cleanly if its state changes before pickup.
    async with db.tx():
        await db.run("UPDATE sessions SET status='closed' WHERE session_id=?", (relay["session_id"],))
        await db.run("UPDATE sessions SET marui_seen_at=? WHERE session_id IN (?,?)",
                     (now - 60, closed.rsplit("/", 1)[1], offline.rsplit("/", 1)[1]))
    second = await server.post(source + "/chat", headers=headers, json={**request, "marui_auto_route": True})
    assert second.status_code == 200
    turn = second.json()
    assert turn["marui_forward"]["session_id"] == secondary.rsplit("/", 1)[1]
    async with db.tx():
        await db.run("UPDATE sessions SET status='expired' WHERE session_id=?",
                     (turn["marui_forward"]["session_id"],))
    assert (await server.post(secondary + "/marui/claim", headers=headers)).json()["request"] is None
    expired = (await server.get(source + "/turns/" + turn["turn_id"], headers=headers)).json()
    assert expired["marui_forward"]["status"] == "failed"

    async with db.tx():
        await db.run("UPDATE sessions SET status='active' WHERE session_id=?", (turn["marui_forward"]["session_id"],))
    third = await server.post(source + "/chat", headers=headers, json={**request, "marui_auto_route": True})
    assert third.json()["marui_forward"]["session_id"] == secondary.rsplit("/", 1)[1]
    late = (await server.post(secondary + "/marui/claim", headers=headers)).json()["request"]
    async with db.tx():
        await db.run("UPDATE sessions SET status='closed' WHERE session_id=?", (secondary.rsplit("/", 1)[1],))
    guarded = await server.post(secondary + "/chat", headers={**headers, "X-Marui-Claim": late["claim_id"]},
                                json={"message": "This would start the delegated turn."})
    assert guarded.status_code == 409 and guarded.json()["error"]["code"] == "marui_target_inactive"

    async with db.tx():
        await db.run("UPDATE sessions SET marui_seen_at=? WHERE session_id=?", (now - 60, idle.rsplit("/", 1)[1]))
    unavailable = await server.post(source + "/chat", headers=headers, json={**request, "marui_auto_route": True})
    assert unavailable.status_code == 200
    assert "marui_forward" not in unavailable.json()
    assert "활성 상태인 마루이 대화가 없습니다" in unavailable.json()["message"]["content"]


@pytest.mark.asyncio
async def test_managed_service_reuses_memory_until_it_changes_and_reloads_updated_instructions(server):
    managed = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id": "household-ledger", "model": "test", "instructions": "업무 지침 1",
        "skill_ids": [], "mcp_connection_ref": "mcpconn_cache_test",
    })
    assert managed.status_code == 201, managed.text
    service_path = "/v1/sessions/" + managed.json()["session_id"]
    memory_path=service_path+"/service-workspace/documents/MEMORY.md"
    assert (await put_settings(server,KEY,{
        "default_instructions": "가계부 조회는 household-ledger로 전달한다.",
    })).status_code == 200
    source = await session(server, model="test")

    async def request():
        sent = await server.post(source + "/chat", headers=KEY, json={
            "message": "test-service:household-ledger:check-managed-memory",
        })
        assert sent.status_code == 200, sent.text
        task = "/v1/services/tasks/" + sent.json()["service_forward"]["task_id"]
        reply = await wait_status(server, task, "completed")
        return json.loads(reply["reply"])

    rev=(await server.get(memory_path,headers=KEY)).json()["revision"]
    assert (await server.put(memory_path, headers=KEY, json={"content": "첫 기억","expected_revision":rev})).is_success
    first = await request()
    assert first["instructions"] == "업무 지침 1"
    assert "MEMORY.md" in first["memory"]["files"] and "MEMORY.md" not in first["memory"]["documents"]
    assert "BOOTSTRAP.md" in first["memory"]["documents"]
    second = await request()
    assert "BOOTSTRAP.md" not in second["memory"]["documents"]
    assert await request() == second
    rev=(await server.get(memory_path,headers=KEY)).json()["revision"]
    assert (await server.put(memory_path, headers=KEY, json={"content":"새 기억","expected_revision":rev})).is_success
    assert (await server.get(memory_path, headers=KEY)).json()["content"]=="새 기억"
    assert "새 기억" not in str(await request())
    assert (await server.patch(service_path + "/service-settings", headers=KEY, json={
        "instructions": "업무 지침 2",
    })).status_code == 200
    restarted_context = await request()
    assert restarted_context["instructions"] == restarted_context["memory"]["documents"]["AGENTS.md"] == "업무 지침 2"
    assert restarted_context["injections"] == 1
    assert "BOOTSTRAP.md" not in restarted_context["memory"]["documents"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("online", "actions"), [(True, False), (False, False), (True, True)])
async def test_mixed_general_turn_aggregates_independent_services(server, online, actions):
    app = OTHER | {"X-Service-Token": "bd" * 32}
    managed = await server.post("/v1/managed-services", headers=OTHER, json={
        "service_id": "household-ledger", "model": "test",
        "skill_ids": [], "mcp_connection_ref": "mcpconn_batch_test",
    })
    assert managed.status_code == 201, managed.text
    assert managed.json()["ready"]
    settings = await put_settings(server,OTHER,{
        "default_instructions": "가계부 요청은 household-ledger로 보낸다.",
    })
    assert settings.status_code == 200, settings.text
    receiver = await server.post("/v1/service-connections/marui/start", headers=app, json={"model": "test"})
    assert receiver.status_code == 200, receiver.text
    connection = "/v1/service-connections/" + receiver.json()["connection_id"]
    if online:
        assert (await server.post(connection + "/claim", headers=app)).json()["request"] is None
    normal = await server.post("/v1/sessions", headers=OTHER, json={"model": "test"})
    source = "/v1/sessions/" + normal.json()["session_id"]
    message = "복합 조회: HEPA가 뭔지 설명해줘. 지난달 식비 알려줘. 마루이 서비스에 전달해 줘. 공기청정기 상태 알려줘."
    general_reply = "HEPA는 고효율 미립자 필터입니다."
    ledger_reply = "응답 지난달 식비 알려줘"
    ledger_status = "completed"
    marui_request = "공기청정기 상태 알려줘"
    marui_reply = "공기청정기 2대 모두 꺼짐"
    if actions:
        message = "내일 수원 날씨를 한번 알아보고, 가계부에 태블릿, 가방, 가방 고리는 테스트 항목이라 지우고, 마루이 서비스에 전달해 줘. 침실 전등을 꺼줘"
        general_reply = "수원 날씨 테스트 응답"
        ledger_reply = "테스트용 가계부 항목 3건을 확인했습니다. 삭제할까요?"
        ledger_status = "awaiting_confirmation"
        marui_request = "침실 전등을 꺼줘"
        marui_reply = "침실 전등을 껐습니다."
    headers = OTHER | {"Idempotency-Key": "mixed-request"}
    sent = await server.post(source + "/chat", headers=headers, json={"message": message})
    assert sent.status_code == 200, sent.text
    turn = sent.json()
    path = source + "/turns/" + turn["turn_id"]
    assert [part["service_id"] for part in turn["service_batch"]["parts"]] == ["household-ledger", "marui"]
    ledger_task = turn["service_batch"]["parts"][0]["task_id"]
    assert general_reply in turn["message"]["content"]
    assert (await server.get(path, headers=KEY)).status_code == 404
    assert (await server.post(source + "/chat", headers=headers, json={"message": message})).json()["turn_id"] == turn["turn_id"]

    async with asyncio.timeout(5):
        while True:
            partial = (await server.get(path, headers=OTHER)).json()
            if partial["service_batch"]["parts"][0]["status"] == ledger_status:
                break
            await asyncio.sleep(.05)
    assert ledger_reply in partial["message"]["content"]
    ledger = (await server.get("/v1/services/tasks/" + ledger_task, headers=OTHER)).json()
    assert ledger["reply"] == ledger_reply
    assert ledger["awaiting_confirmation"] == actions
    if online:
        assert partial["service_batch"]["status"] == "running"
        claim = (await server.post(connection + "/claim", headers=app)).json()["request"]
        assert claim["message"] == marui_request
        result = await server.post(connection + "/requests/" + claim["request_id"] + "/result", headers=app, json={
            "claim_id": claim["claim_id"], "ok": True, "reply": marui_reply,
        })
        assert result.status_code == 200, result.text
        assert (await server.post(connection + "/claim", headers=app)).json()["request"] is None
    final = (await server.get(path, headers=OTHER)).json()
    assert final["service_batch"]["status"] == "completed"
    assert final["service_batch"]["parts"][1]["status"] == ("completed" if online else "failed")
    assert general_reply in final["message"]["content"]
    assert ledger_reply in final["message"]["content"]
    assert (marui_reply if online else "### 마루이 서비스 · 실패") in final["message"]["content"]
    history = (await server.get(source + "/history", headers=OTHER)).json()["data"]
    assert len(history) == 1 and history[0]["input"]["content"] == message
    assert history[0]["message"] == final["message"]
    assert len((await server.get(source + "/turns", headers=OTHER)).json()["data"]) == 1
    assert '"service_batch"' not in (await server.get(path + "/events", headers=OTHER)).text

    if not actions:
        rejected = await server.post(source + "/chat", headers=OTHER, json={"message": "잘못된 " + message})
        assert "service_batch" not in rejected.json()
        assert "서비스별 요청을 구분하지 못했습니다" in rejected.json()["message"]["content"]
    async with server.gateway.db.lock:
        assert (await server.gateway.db.one("SELECT COUNT(*) AS count FROM service_tasks"))["count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("with_instructions", [True, False])
async def test_general_settings_route_to_registered_device_without_routing_skill(server, with_instructions):
    key = (await server.post("/v1/admin/keys", headers=KEY, json={"purpose": "일반 세션 라우팅", "access": "codex"})).json()
    owner = {"Authorization": "Bearer " + key["token"]}
    device = owner | {"X-Service-Token": "bc" * 32}
    if with_instructions:
        assert (await put_settings(server,owner,{
            "default_instructions": "test-smart-home 요청은 smart-home에 전달한다."
        })).status_code == 200
    receiver = await server.post("/v1/service-connections/smart-home/start", headers=device, json={"model": "test"})
    assert receiver.status_code == 200, receiver.text
    receiver = receiver.json()
    assert (await server.post(f"/v1/service-connections/{receiver['connection_id']}/claim", headers=device)).status_code == 200
    sender = (await server.post("/v1/sessions", headers=owner, json={"model": "test"})).json()["session_id"]
    skip = await server.post("/v1/settings/first-setup", headers=owner, json={"later": True})
    assert skip.json()["reply"] == "다음에 필요할 때 언제든 말씀해주세요"
    reply = await server.post(f"/v1/sessions/{sender}/chat", headers=owner, json={"message": "test-smart-home"})
    assert reply.status_code == 200, reply.text
    turn = reply.json()
    forward = turn["marui_forward"]
    assert forward["session_id"] == receiver["session_id"]
    source = f"/v1/sessions/{sender}/turns/{turn['turn_id']}"
    legacy_result = f"/v1/sessions/{receiver['session_id']}/marui/requests/{forward['request_id']}"
    denied = await server.get(legacy_result, headers=owner)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "marui_execution_disabled"
    assert (await server.get(source, headers=owner)).json()["marui_forward"]["status"] == "queued"

    connection = f"/v1/service-connections/{receiver['connection_id']}"
    claimed = (await server.post(connection + "/claim", headers=device)).json()["request"]
    assert claimed["message"] == "test-smart-home"
    assert claimed["request_id"] == forward["request_id"]
    assert (await server.get(source, headers=owner)).json()["marui_forward"]["status"] == "running"
    reported = await server.post(connection + f"/requests/{claimed['request_id']}/result", headers=device, json={
        "claim_id": claimed["claim_id"], "ok": True, "reply": "공기청정기 2대 모두 꺼짐",
    })
    assert reported.status_code == 200, reported.text
    finished = (await server.get(source, headers=owner)).json()
    assert finished["marui_forward"]["status"] == "completed"
    assert finished["marui_forward"]["completed_at"]
    assert finished["message"]["content"] == "공기청정기 2대 모두 꺼짐"


@pytest.mark.asyncio
async def test_service_channel_lifecycle_is_independent_of_conversation(server, monkeypatch):
    async def accept_test_model(requested, effort=None):
        assert requested in {"chat-model", "service-model", "next-chat", "next-service"}
        return requested

    monkeypatch.setattr(server.gateway.codex, "model", accept_test_model)
    key = (await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "분리된 서비스 채널", "access": "codex", "marui_execution": True,
        "default_instructions": "일반 대화 전용 지침입니다.",
    })).json()
    owner = {"Authorization": "Bearer " + key["token"]}
    app = owner | {"X-Service-Token": "ab" * 32}
    start = "/v1/service-connections/marui/start"
    model = {"model": "service-model"}
    assert (await server.post(start, headers=owner, json=model)).status_code == 403
    service = await server.post(start, headers=app, json=model)
    assert service.status_code == 200, service.text
    initial = service.json()
    assert initial["channel_type"] == "service_channel"
    assert initial["model"] == "service-model"
    assert (await server.post(start, headers=app, json=model)).json() == initial

    normal = await server.post("/v1/sessions", headers=owner, json={"model": "chat-model"})
    assert normal.status_code == 201
    conversation = normal.json()
    assert conversation["channel_type"] == "conversation"
    source = "/v1/sessions/" + conversation["session_id"]
    receiver = "/v1/sessions/" + initial["session_id"]
    connection = "/v1/service-connections/" + initial["connection_id"]
    assert (await server.post(receiver + "/chat", headers=owner, json={"message": "직접 전송"})).status_code == 403
    assert (await server.patch(receiver, headers=owner, json={"pinned": True})).status_code == 403
    assert (await server.post(receiver + "/marui/claim", headers=app)).status_code == 403
    assert (await server.post(connection + "/claim", headers=owner)).status_code == 403
    assert (await server.post(connection + "/claim", headers=app)).json()["request"] is None
    skip = await server.post("/v1/settings/first-setup", headers=owner, json={"later": True})
    assert skip.json()["reply"] == "다음에 필요할 때 언제든 말씀해주세요"
    general = await server.post(source + "/chat", headers=owner, json={"message": "check-key-instructions"})
    from app.context_guides import split
    core, detail = split(seed_custom_instructions("일반 대화 전용 지침입니다."))
    assert detail and general.json()["message"]["content"] == core

    dispatch = await server.post(source + "/chat", headers=owner, json={
        "message": "마루이 서비스에 전달해 줘. 연결 확인", "marui_auto_route": True,
    })
    assert dispatch.status_code == 200, dispatch.text
    delivery = dispatch.json()["marui_forward"]
    assert delivery["session_id"] == initial["session_id"]
    settings = {"model": "next-service", "restart_session_id": initial["session_id"]}
    assert (await server.post(start, headers=app, json=settings)).status_code == 409

    claim = (await server.post(connection + "/claim", headers=app)).json()["request"]
    assert claim["request_id"] == delivery["request_id"]
    claim_header = {"X-Marui-Claim": claim["claim_id"]}
    assert (await server.post(receiver + "/chat", headers=owner | claim_header, json={"message": "직접 전송"})).status_code == 403
    executed = await server.post(receiver + "/chat", headers=app | claim_header, json={"message": "check-key-instructions"})
    assert executed.status_code == 200, executed.text
    assert executed.json()["message"]["content"] == "NO_INSTRUCTIONS"

    work = "스마트홈 조회 결과는 방별로 정리한다."
    memory = "거실 공기청정기는 거실 큐브라고 부른다."
    config_path = receiver + "/service-settings"
    memory_path=receiver+"/service-workspace/documents/MEMORY.md"
    denied = await server.patch(config_path, headers=owner, json={"model": "next-service"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "connected_service_settings_read_only"
    saved = await server.patch(config_path, headers=owner, json={"instructions": work, "expected_revision": 0})
    assert saved.status_code == 200, saved.text
    assert saved.json()["model"] == "service-model"
    assert saved.json()["revision"] == 1
    assert (await server.patch(config_path, headers=owner, json={"instructions": None, "expected_revision": 0})).status_code == 409
    assert (await server.get(memory_path, headers=KEY)).status_code == 404
    rev=(await server.get(memory_path,headers=owner)).json()["revision"]
    assert (await server.put(memory_path, headers=owner, json={"content":memory,"expected_revision":rev})).is_success
    check = {"message": "check-connected-service-settings"}
    applied = await server.post(receiver + "/chat", headers=app | claim_header, json=check)
    assert applied.status_code == 200, applied.text
    documents = json.loads(applied.json()["message"]["content"])["documents"]
    assert documents["AGENTS.md"]==work and "MEMORY.md" not in documents
    assert (await server.patch(config_path, headers=owner, json={"instructions": None, "expected_revision": 1})).status_code == 200
    cleared = await server.post(receiver + "/chat", headers=app | claim_header, json=check)
    documents = json.loads(cleared.json()["message"]["content"])["documents"]
    assert work not in documents["AGENTS.md"] and "memory/smart-MEMORY.md" not in documents
    assert (await server.patch(config_path, headers=owner, json={"instructions": work, "expected_revision": 2})).status_code == 200
    assert (await server.get(source + "/service-memory", headers=owner)).status_code == 404
    reported = await server.post(connection + "/requests/" + claim["request_id"] + "/result", headers=app, json={
        "claim_id": claim["claim_id"], "ok": True, "reply": "기기 상태 확인 완료",
    })
    assert reported.status_code == 200
    history = (await server.get(source + "/history", headers=owner)).json()["data"]
    assert history[-1]["message"]["content"] == "기기 상태 확인 완료"

    restarted = await server.post(start, headers=app, json=settings)
    assert restarted.status_code == 200, restarted.text
    replacement = restarted.json()
    assert replacement["connection_id"] == initial["connection_id"]
    assert replacement["session_id"] != initial["session_id"]
    assert replacement["model"] == "next-service"
    assert (await server.post(start, headers=app, json=settings)).json() == replacement
    catalog = (await server.get("/v1/managed-services", headers=owner)).json()
    assert catalog["data"] == []
    assert [(entry["service_id"], entry["session_id"], entry["model"])
            for entry in catalog["connected_services"]] == [("marui", replacement["session_id"], "next-service")]
    assert catalog["connected_services"][0]["instructions"] == work
    replacement_path = "/v1/sessions/" + replacement["session_id"]
    assert (await server.get(replacement_path+"/service-workspace/documents/MEMORY.md",headers=owner)).json()["content"]==memory
    assert (await server.get(memory_path, headers=owner)).status_code == 409
    assert (await server.get("/v1/managed-services", headers=KEY)).json()["connected_services"] == []
    visible = (await server.get("/v1/sessions", headers=owner)).json()["data"]
    assert {row["session_id"] for row in visible} == {conversation["session_id"], replacement["session_id"]}
    assert (await server.get(source, headers=owner)).json()["model"] == "chat-model"

    headers = owner | {"Idempotency-Key": "restart-normal"}
    restart = await server.post(source + "/restart", headers=headers, json={"model": "next-chat"})
    assert restart.status_code == 200, restart.text
    assert restart.json()["model"] == "next-chat"
    assert (await server.get(source, headers=owner)).status_code == 404
    assert (await server.post(source + "/restart", headers=headers, json={"model": "next-chat"})).json() == restart.json()
    assert (await server.post(connection + "/claim", headers=app)).json()["session_id"] == replacement["session_id"]

    second_app = owner | {"X-Service-Token": "cd" * 32}
    second_service = await server.post("/v1/service-connections/service1/start", headers=second_app, json=model)
    assert second_service.status_code == 200, second_service.text
    target = second_service.json()
    second_connection = "/v1/service-connections/" + target["connection_id"]
    assert (await server.post(second_connection + "/claim", headers=second_app)).status_code == 200
    assert (await put_settings(server,owner,{
        "default_instructions": "test-service1 요청은 service1으로 전달한다.",
    })).status_code == 200
    routed = await server.post("/v1/sessions/" + restart.json()["session_id"] + "/chat", headers=owner, json={
        "message": "test-service1",
    })
    assert routed.json()["marui_forward"]["session_id"] == target["session_id"]
    assert routed.json()["marui_forward"]["service_id"] == "service1"


@pytest.mark.asyncio
async def test_marui_execution_permission_creates_no_routing_skill(server):
    result = await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "기기 전달 권한", "access": "codex", "marui_execution": True})
    assert result.status_code == 201
    owner = {"Authorization": "Bearer " + result.json()["token"]}
    skills = (await server.get("/v1/skills", headers=owner)).json()["skills"]
    assert [item["id"] for item in skills] == ["terminal"]
    assert not await server.gateway.db.one("SELECT name FROM sqlite_master WHERE name='marui_routing_skills'")


@pytest.mark.asyncio
@pytest.mark.parametrize(("initial_status", "outcome"), [
    ("idle", "resumed"), ("expired", "resumed"), ("expired", "backend_failure"), ("expired", "disconnected"),
])
async def test_marui_resumes_most_recently_used_online_session(server, monkeypatch, initial_status, outcome):
    key = (await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "자동 재개 테스트", "access": "codex", "marui_execution": True,
    })).json()
    auth = {"Authorization": "Bearer " + key["token"]}
    paths = {}
    for name in ("source", "recently_used", "recent_heartbeat", "closed", "offline"):
        created = await server.post("/v1/sessions", headers=auth, json={"name": name})
        assert created.status_code == 201
        paths[name] = "/v1/sessions/" + created.json()["session_id"]
    skip = await server.post("/v1/settings/first-setup", headers=auth, json={"later": True})
    assert skip.json()["reply"] == "다음에 필요할 때 언제든 말씀해주세요"
    recent = paths["recently_used"]
    assert (await server.post(recent + "/chat", headers=auth, json={"message": "대화 기록 만들기"})).status_code == 200

    now = time.time()
    gateway = server.gateway
    db = gateway.db
    recent_id = recent.rsplit("/", 1)[1]
    async with db.tx():
        saved = await db.one("SELECT codex_thread_id FROM sessions WHERE session_id=?", (recent_id,))
        for name, status, used, seen in (
            ("recently_used", initial_status, 180, 10), ("recent_heartbeat", "idle", 240, 0),
            ("closed", "closed", 10, 0), ("offline", "idle", 5, 60),
        ):
            await db.run("UPDATE sessions SET status=?, last_used_at=?, marui_seen_at=? WHERE session_id=?",
                         (status, now - used, now - seen, paths[name].rsplit("/", 1)[1]))

    thread_id = saved["codex_thread_id"]
    assert thread_id
    await gateway.codex.unload(thread_id)
    resumes = []
    original_thread = gateway.codex.thread

    async def resume_thread(*args, **kwargs):
        if kwargs.get("old"):
            resumes.append(kwargs["old"])
            if outcome == "backend_failure":
                raise BackendError("backend_rejected", 502)
            if outcome == "disconnected":
                async with db.tx():
                    await db.run("UPDATE sessions SET marui_seen_at=? WHERE session_id=?",
                                 (now - 60, recent_id))
        return await original_thread(*args, **kwargs)

    monkeypatch.setattr(gateway.codex, "thread", resume_thread)
    headers = {**auth, "Idempotency-Key": "resume-receiver-once"}
    request = {"message": "마루이 서비스에 전달해 줘. 연결 확인", "marui_auto_route": True}
    result = await server.post(paths["source"] + "/chat", headers=headers, json=request)
    assert result.status_code == 200
    assert resumes == [thread_id]
    chosen = (await server.get(recent, headers=auth)).json()
    if outcome == "resumed":
        relay = result.json()["marui_forward"]
        assert relay["session_id"] == chosen["session_id"]
        assert chosen["status"] == "active"
        retry = await server.post(paths["source"] + "/chat", headers=headers, json=request)
        assert retry.json()["marui_forward"] == relay
        assert len(resumes) == 1
        claim = (await server.post(recent + "/marui/claim", headers=auth)).json()["request"]
        assert claim["request_id"] == relay["request_id"]
        assert claim["message"] == request["message"]
        assert (await server.post(recent + "/marui/claim", headers=auth)).json()["request"] is None
    else:
        assert "marui_forward" not in result.json()
        assert chosen["status"] == initial_status
        assert chosen["marui_active_request"] is None
    for name, status in (("recent_heartbeat", "idle"), ("offline", "idle"), ("closed", "closed")):
        candidate = (await server.get(paths[name], headers=auth)).json()
        assert candidate["status"] == status
        assert candidate["marui_active_request"] is None


@pytest.mark.asyncio
async def test_key_revocation_erases_owned_gateway_records_only(server):
    keys = "/v1/admin/keys"
    created = (await server.post(keys, headers=KEY, json={"purpose": "purge test", "access": "codex"})).json()
    owner = created["owner_id"]
    key = {"Authorization": "Bearer " + created["token"]}
    origin = {"Origin": "https://test"}
    assert (await server.post("/v1/browser/login", headers=key | origin)).status_code == 200
    session = (await server.post("/v1/sessions", headers=key, json={})).json()["session_id"]
    control = (await server.post("/v1/sessions", headers=OTHER, json={})).json()["session_id"]
    chat = "/v1/sessions/" + session + "/chat"
    sent = await server.post(chat, headers=key | {"Idempotency-Key": "purge-idempotency"}, json={"message": "hello"})
    assert sent.status_code == 200
    turn = sent.json()["turn_id"]
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE turns SET status='running' WHERE turn_id=?", (turn,))
    pending = await server.delete(keys + "/" + owner, headers=KEY)
    assert pending.status_code == 409 and pending.json()["error"]["code"] == "key_sessions_busy"
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id=?", (turn,))
    assert (await server.delete(keys + "/" + owner, headers=KEY)).json()["status"] == "deleted"
    async with db.lock:
        for table in ("clients", "chat_logins", "sessions", "idempotency"):
            assert await db.one(f"SELECT 1 FROM {table} WHERE owner_id=?", (owner,)) is None
        assert await db.one("SELECT 1 FROM turns WHERE session_id=?", (session,)) is None
        for table in ("events", "metrics"):
            assert await db.one(f"SELECT 1 FROM {table} WHERE turn_id=?", (turn,)) is None
        assert await db.one("SELECT 1 FROM sessions WHERE session_id=?", (control,))
        assert await db.one("SELECT 1 FROM clients WHERE owner_id='second'")


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["ok", "invalid", "veto", "disk", "duplicate", "skipped"])
async def test_general_plan_memory(server, monkeypatch, case):
    path = await session(server)
    context = server.gateway.db.general_context
    url = "https://www.musinsa.com/products/7562179"
    message = url + " 이 장갑을 저장해. 앞으로 사고 싶은 물건은 같은 파일에 추가해."
    if case == "disk":
        def fail(*args, **kwargs):
            raise OSError("disk full")
        monkeypatch.setattr("app.document_files.publish",fail)
    elif case == "duplicate":
        context.remember("first", "MEMORY", "장갑 " + url)
    elif case == "veto":
        message += " 저장하지 마."
    elif case in ("invalid", "skipped"):
        message += " " + case
    response = await server.post(path + "/chat", headers=KEY, json={"message":message, "plan_mode":False})
    endpoint = path + "/turns/" + response.json()["turn_id"]
    async with asyncio.timeout(8):
        while (turn := (await server.get(endpoint, headers=KEY)).json())["plan"]["phase"] != "done":
            await asyncio.sleep(.05)
    ok = case in ("ok", "duplicate")
    assert turn["plan"]["step_statuses"] == (["completed"] if ok else ["failed"]) * 2
    assert turn["message"]["content"] == ("저장 완료" if ok else "저장 실패")
    if ok:
        assert turn["notices"] == ["general_instruction_remembered"]
    else:
        assert "general_instruction_remembered" not in turn["notices"]
        assert any(code.startswith("general_memory_") for code in turn["notices"])
    history = (await server.get(path + "/history", headers=KEY)).json()["data"]
    restored = next(item for item in history if item["turn_id"] == turn["turn_id"])
    assert restored["notices"] == turn["notices"]
    assert context.read_topics("second") == []
    if ok:
        assert (context.scope("first") / "MEMORY.md").read_text().count(url) == 1
        assert "[MEMORY.md](MEMORY.md)" in (context.scope("first") / "MEMORY.md").read_text()
    else:
        assert context.read_topics("first") == []


@pytest.mark.asyncio
@pytest.mark.parametrize("plan_mode", [False, True])
async def test_clarification_waits_and_accepts_one_reply(server, plan_mode):
    path = await session(server)
    result = await server.post(path + "/chat", headers=KEY, json={"message":"test-clarification", "plan_mode":plan_mode})
    assert result.status_code == 200, result.text
    turn = result.json()
    assert "plan" not in turn and "service_forward" not in turn
    assert turn["message"]["clarification"]["options"] == ["터미널", "일반 대화"]
    history = (await server.get(path + "/history", headers=KEY)).json()["data"]
    assert history[-1]["message"] == turn["message"]
    events = await server.get(path + "/turns/" + turn["turn_id"] + "/events", headers=KEY)
    assert "gateway_clarification" not in events.text
    answer = {"reply_to_clarification":turn["turn_id"], "message":"터미널\n\n추가 의견: 읽기만"}
    accepted = await server.post(path + "/chat", headers=KEY, json=answer)
    assert accepted.status_code == 200, accepted.text
    assert (await server.post(path + "/chat", headers=KEY, json=answer)).status_code == 409


@pytest.mark.asyncio
@pytest.mark.parametrize("approve_first", [True, False])
async def test_general_execution_plan(server, approve_first):
    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={"message":"test-approved-plan","plan_mode":approve_first})
    assert response.status_code == 200, response.text
    turn = response.json()
    url = path + "/turns/" + turn["turn_id"]
    if approve_first:
        assert turn["plan"]["phase"] == "approval"
        db = server.gateway.db
        async with db.lock:
            assert not await db.one("SELECT 1 FROM service_batch_parts WHERE batch_turn_id=?", (turn["turn_id"],))
        decision = {"action":"revise", "revision":1, "note":"간단하게 답해줘"}
        assert (await server.post(url + "/plan", headers=OTHER,json=decision)).status_code == 404
        assert (await server.post(url + "/plan", headers=KEY,json=decision)).status_code == 200
        async with asyncio.timeout(5):
            while (await server.get(url,headers=KEY)).json()["plan"]["phase"] != "approval":
                await asyncio.sleep(.05)
        approve = {"action":"approve","revision":2}
        assert (await server.post(url+"/plan",headers=KEY,json={**approve,"revision":1})).status_code == 409
        assert (await server.post(url+"/plan",headers=KEY,json=approve)).status_code == 200
        assert (await server.post(url+"/plan",headers=KEY,json=approve)).status_code == 409
    async with asyncio.timeout(8):
        while (turn := (await server.get(url,headers=KEY)).json())["plan"]["phase"] != "done":
            await asyncio.sleep(.05)
    assert turn["message"]["content"] == "최종 인사입니다."
    assert turn["reports"][0]["current"] == "인사말 작성 중"
    assert turn["reports"][0]["label"] == "일반 대화"
    assert turn["plan"]["step_statuses"] == ["completed"]
    history = (await server.get(path+"/history",headers=KEY)).json()["data"]
    assert [t["turn_id"] for t in history] == [turn["turn_id"]]


@pytest.mark.asyncio
async def test_progress_message_before_automatic_ledger_dispatch(server):
    managed = await server.post("/v1/managed-services", headers=OTHER, json={
        "service_id": "household-ledger", "model": "test", "skill_ids": [], "mcp_connection_ref": "mcpconn_plan_test"})
    assert managed.status_code == 201
    assert not server.gateway.db.general_context.instructions("second")
    session = await server.post("/v1/sessions", headers=OTHER, json={"model": "test"})
    path = "/v1/sessions/" + session.json()["session_id"]
    response = await server.post(path + "/chat", headers=OTHER, json={"message": "우리집 통장 계좌들 알아?", "plan_mode": False})
    url = path + "/turns/" + response.json()["turn_id"]
    assert "plan" in response.json(), response.text
    async with asyncio.timeout(8):
        while (turn := (await server.get(url, headers=OTHER)).json())["plan"]["phase"] != "done":
            await asyncio.sleep(.05)
    delivery, = turn["plan"]["deliveries"]
    assert (delivery["service_id"], delivery["status"]) == ("household-ledger", "completed")
    assert turn["message"]["content"] == "등록 계좌 조회가 완료되었습니다."
    cached = await server.gateway.db.one("SELECT ttl_tier FROM service_response_cache WHERE owner_id='second'")
    assert cached and cached["ttl_tier"] == "short"
    events = await server.get(url + "/events", headers=OTHER)
    assert "execution_plan" not in events.text


@pytest.mark.asyncio
async def test_execution_plan_dispatch_and_synthesis(server):
    device = OTHER | {"X-Service-Token": "de" * 32}
    managed = await server.post("/v1/managed-services", headers=OTHER, json={
        "service_id": "household-ledger", "model": "test", "skill_ids": [], "mcp_connection_ref": "mcpconn_plan_test"})
    assert managed.status_code == 201
    await put_settings(server,OTHER,{"default_instructions":"전등은 marui, 생활비는 household-ledger"})
    receiver = await server.post("/v1/service-connections/marui/start", headers=device, json={"model":"test"})
    connection = "/v1/service-connections/" + receiver.json()["connection_id"]
    await server.post(connection + "/claim",headers=device)
    sender = await server.post("/v1/sessions",headers=OTHER,json={"model":"test"})
    path = "/v1/sessions/" + sender.json()["session_id"]
    response = await server.post(path+"/chat",headers=OTHER,json={"message":"전등 점검, 생활비 조회, 인사","plan_mode":True})
    turn = response.json()
    url = path+"/turns/"+turn["turn_id"]
    assert turn["plan"]["phase"] == "approval"
    assert "**작업 계획**" in turn["message"]["content"]
    assert "{{step:" not in turn["message"]["content"]
    assert "거실 전등의 현재 상태를 확인합니다." in turn["message"]["content"]
    assert "거실 전등 상태를 조회해 주세요." not in turn["message"]["content"]
    assert (await server.post(connection+"/claim",headers=device)).json()["request"] is None
    await server.post(url+"/plan",headers=OTHER,json={"action":"approve","revision":1})
    async with asyncio.timeout(6):
        while not (claim := (await server.post(connection+"/claim",headers=device)).json()["request"]):
            await asyncio.sleep(.05)
        assert claim["message"] == "거실 전등 상태를 조회해 주세요."
        await server.post(connection+"/requests/"+claim["request_id"]+"/result",headers=device,
                          json={"claim_id":claim["claim_id"],"ok":True,"reply":"전등 꺼짐"})
        while (turn := (await server.get(url,headers=OTHER)).json())["plan"]["phase"] != "done":
            await asyncio.sleep(.05)
    assert turn["message"]["content"] == "전등과 생활비를 확인했습니다."
    deliveries = turn["plan"]["deliveries"]
    assert {d["service_id"] for d in deliveries} == {"marui", "household-ledger"}
    assert next(d for d in deliveries if d["service_id"] == "marui")["request"] == claim["message"]
    assert all(d["status"] == "completed" for d in deliveries)
    history = (await server.get(path + "/history", headers=OTHER)).json()
    assert next(t for t in history["data"] if t["turn_id"] == turn["turn_id"])["plan"]["deliveries"] == deliveries


@pytest.mark.asyncio
async def test_model_splits_plan_before_approval(server):
    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={
        "message": "먼저 기준을 정하고 마지막으로 비교해줘", "plan_mode": True})
    assert response.status_code == 200, response.text
    turn = response.json()
    assert turn["plan"]["phase"] == "approval"
    assert turn["message"]["content"].endswith("기준\n비교")
    async with server.gateway.db.lock:
        assert not await server.gateway.db.one(
            "SELECT 1 FROM service_batch_parts WHERE batch_turn_id=?", (turn["turn_id"],))


@pytest.mark.asyncio
async def test_instant_lifecycle(server):
    api = "/v1/sessions/instant"
    async def create(key):
        resp = await server.post(api, headers=key)
        assert resp.status_code == 200, resp.text
        return resp.json()
    first, second, other = await asyncio.gather(create(KEY), create(KEY), create(OTHER))
    assert first == second and first["instant"] and first["session_id"] != other["session_id"]
    assert first["context_minutes"] == 30 and first["context_limit"] == 32768
    path = "/v1/sessions/" + first["session_id"]
    assert (await server.delete(path, headers=KEY)).status_code == 409
    assert (await server.patch(path, headers=KEY, json={"pinned":True})).status_code == 409
    assert (await server.get(path, headers=OTHER)).status_code == 404
    assert "USER.md" in (await server.get("/v1/settings/memory/documents", headers=KEY)).json()["paths"]
    cfg = dict(backend="codex", model="test", reasoning_effort="low", context_minutes=5, context_limit=8192)
    assert (await server.put(api, headers=KEY, json=cfg)).status_code == 200
    assert (await server.put(api, headers=KEY, json={**cfg, "context_limit":123})).status_code == 422

    async def chat(message):
        res = await server.post(path+"/chat", headers=KEY, json={"message":message})
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "completed", res.text
        return res.json()

    await chat("test-previous-123")
    assert "test-previous-123" in (await chat("instant-history"))["message"]["content"]
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE turns SET context_tokens=8300 WHERE session_id=?", (first["session_id"],))
    compressed = await chat("instant-history")
    assert "압축" in compressed["context_event"]
    assert "summary-42" in compressed["message"]["content"]
    reset = await chat("새 주제로 시작하자. 2+2?")
    assert "사용자 요청" in reset["context_event"]
    assert "summary-42" not in (await chat("instant-history"))["message"]["content"]
    async with db.tx():
        await db.run("UPDATE turns SET completed_at=1 WHERE session_id=?", (first["session_id"],))
        await db.run("UPDATE sessions SET last_used_at=1 WHERE instant=1")
    await server.gateway.expire()
    expired = await chat("instant-history")
    assert "5분" in expired["context_event"]
    assert expired["message"]["content"] == "instant-history"
    history = (await server.get(path+"/history",headers=KEY)).json()["data"]
    assert len(history) == 6 and history[2]["context_event"] == compressed["context_event"]
    async with db.lock:
        row = await db.one("SELECT * FROM sessions WHERE session_id=?", (first["session_id"],))
        assert not row["codex_thread_id"] and not row["context_summary"]
    recent = (await server.get(path+"/history?before=99999&limit=2", headers=KEY)).json()
    assert recent["data"] == history[-2:]
    prev = (await server.get(path+"/history?before="+str(recent["before"])+"&limit=2", headers=KEY)).json()
    assert prev["data"] == history[-4:-2]
    assert (await server.delete(api+"/history", headers=KEY)).status_code == 200
    assert not (await server.get(path+"/history", headers=KEY)).json()["data"]
    assert (await create(KEY))["session_id"] == first["session_id"]


@pytest.mark.asyncio
async def test_web_auto_title(server):
    path = await session(server)
    async def submit(message):
        response = await server.post(path + "/chat", headers=KEY,
                                     json={"message": message, "async": True, "auto_title": True})
        assert response.status_code == 202
        await asyncio.gather(*server.gateway.title_tasks.values())
        return (await server.get(path, headers=KEY)).json()["name"]

    assert await submit("안녕하세요!\n제주도 3박 4일 일정을 짜줘") == "제주도 여행 일정"
    assert await submit("다른 질문") == "제주도 여행 일정"
    path = await session(server)
    assert await submit("긴   질문\n두 번째 줄") == "긴 질문 두 번째 줄"
    path = await session(server, name="직접 지정")
    assert await submit("제주도") == "직접 지정"


@pytest.mark.asyncio
async def test_auto_title_respects_rename(server, monkeypatch):
    ready = asyncio.Event()
    async def delayed(*args, **kwargs):
        await ready.wait()
        return "자동 제목"
    monkeypatch.setattr("app.instant.auxiliary", delayed)
    path = await session(server)
    response = await server.post(path + "/chat", headers=KEY,
                                 json={"message": "질문", "async": True, "auto_title": True})
    assert response.status_code == 202
    assert (await server.get(path, headers=KEY)).json()["title_pending"]
    await server.patch(path, headers=KEY, json={"name": "수동 제목"})
    ready.set()
    await asyncio.gather(*server.gateway.title_tasks.values())
    assert (await server.get(path, headers=KEY)).json()["name"] == "수동 제목"


@pytest.mark.asyncio
@pytest.mark.parametrize("question,status,detail", [
    ("capacity", "timed_out", "Selected model is at capacity. Please try a different model."),
    ("capacity-recovered", "completed", None),
    ("provider-failure", "failed", "Provider temporarily unavailable."),
])
async def test_backend_message_progress_and_history(server, monkeypatch, question, status, detail):
    path = await session(server)
    if question == "capacity":
        monkeypatch.setattr("app.service.TURN_TIMEOUT", 1.5)
        monkeypatch.setattr("app.approvals.APPROVAL_TIMEOUT", .08)
    response = await server.post(path + "/chat", headers=KEY, json={"message": question, "async": True})
    turn_path = path + "/turns/" + response.json()["turn_id"]
    stream = (await server.get(turn_path + "/events", headers=KEY)).text
    assert 'event: turn.progress' in stream and '"stage":"model_wait"' in stream
    if question.startswith("capacity"):
        assert '"stage":"retry"' in stream and 'Selected model is at capacity.' in stream
    turn = (await server.get(turn_path, headers=KEY)).json()
    assert turn["status"] == status
    assert turn.get("backend_message") == detail
    history = (await server.get(path + "/history?include_incomplete=true", headers=KEY)).json()["data"]
    assert history[-1].get("backend_message") == detail
    if detail:
        assert turn["message"] is None
    else:
        assert turn["message"]["content"] == "Recovered"


def test_backend_error_filters_private_data():
    from app.backend import backend_message
    assert backend_message({"message": "Authorization: Bearer secret"}) is None
    assert backend_message({"message": "Bad request", "data": {"token": "secret"}}) == "Bad request"


@pytest.mark.asyncio
async def test_scheduled_message_delivery_and_purge(server):
    from app import schedules
    base = schedules.BASE
    path = await session(server, model="test")
    sid = path.split("/")[-1]
    db = server.gateway.db
    overview = (await server.get(base + "/overview", headers=KEY)).json()
    assert not overview["settings"]["proactive"]
    assert overview["sessions"][0]["session_id"] == sid
    spec = {"title": "아침", "content": "좋은 아침!", "at": "2099-01-01T08:00", "repeat": "daily"}
    url = path + "/schedules"
    created = (await server.post(url, headers=KEY, json=spec)).json()
    key = created["schedule_id"]
    assert (await server.post(url + "/" + key + "/pause", headers=OTHER)).status_code == 404
    for verb in ("pause", "resume"):
        assert (await server.post(url + "/" + key + "/" + verb, headers=KEY)).status_code == 200
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?", (time.time()-1, key))
    for _ in range(3):
        await schedules.tick(server.gateway)
    assert not (await server.get(path + "/history", headers=KEY)).json()["data"]
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    path = "/v1/sessions/" + sid
    await asyncio.gather(schedules.tick(server.gateway), schedules.tick(server.gateway))
    history = await inbox_details(server)
    assert len(history) == 1
    assert history[0]["message"]["content"] == spec["content"]
    assert history[0]["schedule_result"] == {"source_session_id":url.split("/")[-2]}
    inbox = (await server.get(base+"/messages?sid="+sid, headers=KEY)).json()
    assert not inbox["data"] and inbox["inbox_unread"] == 1
    assert (await server.post(base+"/seen", headers=KEY, json=[history[0]["turn_id"]])).is_success
    assert not (await server.get(base+"/messages", headers=KEY)).json()["unread"]
    assert len((await server.get(base+"/runs", headers=KEY)).json()["data"]) == 1
    assert (await server.delete(base+"/runs", headers=OTHER)).json()["deleted"] == 0
    assert (await server.delete(base+"/runs", headers=KEY)).json()["deleted"] == 1
    assert (await server.get(url, headers=KEY)).json()["data"]
    assert not (await server.get(path+"/history", headers=KEY)).json()["data"]
    assert len(await inbox_details(server))==1
    assert len((await server.get(base+"/push", headers=KEY)).json()["key"]) == 87
    assert (await server.post(url + "/" + key + "/delete", headers=KEY)).is_success


@pytest.mark.asyncio
async def test_schedule_model_receives_scoped_markdown_and_recent_context(server, monkeypatch):
    from app import schedules
    root = "/v1/settings/memory/documents"
    assert "USER.md" in (await server.get(root, headers=KEY)).json()["paths"]
    path = root + "/USER.md"
    default = (await server.get(path, headers=KEY)).json()
    update = {"content":"진료는 출발 시간을 포함한다.", "expected_revision":default["revision"]}
    assert (await server.put(path, headers=KEY, json=update)).is_success
    assert (await server.put(path, headers=KEY, json=update)).status_code == 409
    assert (await server.get(path, headers=OTHER)).json()["content"] == default["content"]

    db = server.gateway.db
    context = db.general_context
    context.write_instructions("first", "첫 키 지침")

    context.write_markdown("first", "SOUL.md", "일관된 말투")

    context.remember("first", "MEMORY", "진료 이동에 삼십 분이 걸립니다.", ["진료"])
    context.remember("second", "MEMORY", "다른 키 정보", ["진료"])
    captured = []

    async def classify(service, turn, text, **kwargs):
        data = json.loads(text)
        captured.append(data)
        if data["request"] == "한 시간 전에 알려줘" and "memory" not in data:
            assert "삼십 분" not in text and "다른 키 정보" not in text
            return '{"action":"read_memory","topics":["../other.md","MEMORY.md"]}'
        return '{"action":"none"}'

    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    general = await session(server, model="test")
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    instant = "/v1/sessions/" + sid
    assert (await server.post(general+"/chat", headers=KEY, json={"message":"내일 오전 10시 진료야"})).is_success
    assert (await server.post(general+"/chat", headers=KEY, json={"message":"한 시간 전에 알려줘"})).is_success
    data = captured[-1]
    assert "AGENTS.md" not in data["documents"]
    assert len(captured) == 2 and "memory" not in data
    assert [r["user"] for r in data["history"]] == ["내일 오전 10시 진료야"]
    assert any(f["file"] == "MEMORY.md" for f in data["topic_catalog"])
    assert (await server.post(instant+"/chat", headers=KEY, json={"message":"테스트"})).is_success
    assert captured[-1]["documents"]["SOUL.md"] == "일관된 말투"
    assert not captured[-1]["history"]
    async with db.tx():
        await db.run("UPDATE turns SET completed_at=1 WHERE session_id=?", (sid,))
    assert (await server.post(instant+"/schedules/command", headers=KEY, json={"text":"한 시간 전에 알려줘"})).is_success
    assert not captured[-1]["history"]
    managed = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id":"household-ledger", "model":"test", "instructions":"업무 지침",
        "skill_ids":[], "mcp_connection_ref":"mcpconn_cache_test"})
    url = "/v1/sessions/" + managed.json()["session_id"] + "/schedules/command"
    assert (await server.post(url, headers=KEY, json={"text":"진료 알림"})).is_success
    assert captured[-1]["service_channel"]
    assert not {"documents", "history", "memory"}.intersection(captured[-1])


@pytest.mark.asyncio
async def test_schedule_created_only_after_selected_memory_read(server, monkeypatch):
    from app import schedules

    db = server.gateway.db
    db.general_context.remember("first", "MEMORY", "평소 출발 준비에 30분이 걸린다.", ["이동"])
    from app.general_context import journal_name
    db.general_context.remember("first", journal_name(), "무관한 기억")
    calls = []

    async def classify(service, turn, text, **kwargs):
        payload = json.loads(text)
        calls.append(payload)
        assert "무관한 기억" not in text
        async with db.lock:
            assert not await db.one("SELECT 1 FROM schedules")
        if "memory" not in payload:
            assert "30분" not in text
            return '{"action":"read_memory","topics":["MEMORY.md"]}'
        assert "30분" in payload["memory"]["files"][0]["content"]
        return json.dumps({"action":"create", "spec":{"notify":True,"title":"출발", "content":"출발해요", "delay_seconds":1800}})

    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    path = await session(server)
    reply = await server.post(path + "/schedules/command", headers=KEY, json={"text":"평소 준비 시간 뒤에 알려줘"})
    assert reply.is_success and "등록" in reply.json()["message"]
    assert len(calls) == 2
    async with db.lock:
        assert (await db.one("SELECT count(*) AS n FROM schedules"))["n"] == 1


@pytest.mark.asyncio
async def test_chat_schedule_follows_model_decision(server, monkeypatch):
    from app import schedules

    path = await session(server, model="test")
    schedule_model(monkeypatch,None,
        dict(action="create",specs=[dict(notify=True,title="휴식",content="쉬자",delay_seconds=300)]),
        dict(action="delete",schedule_id="unknown"),dict(action="delete",schedule_id="first"))
    async def chat(message):
        response = await server.post(path+"/chat", headers=KEY, json={"message":message})
        assert response.is_success, response.text
        return response.json()

    assert not (await chat("1분뒤에 안녕이라고 인사")).get("schedule")
    assert (await chat("Give me a nudge in five minutes to take a break"))["schedule"]["title"] == "휴식"
    await chat("그건 없애 줘")
    assert len((await server.get(path+"/schedules", headers=KEY)).json()["data"]) == 1
    await chat("그건 없애 줘")
    assert not (await server.get(path+"/schedules", headers=KEY)).json()["data"]
    async def malformed(*args,**kwargs):
        return "invalid"
    monkeypatch.setattr(schedules.instant,"auxiliary",malformed)
    assert "예약" not in (await chat("안녕하세요"))["message"]["content"]
    assert (await server.put(schedules.BASE+"/settings",headers=KEY,json={"chat":False})).is_success
    assert "꺼져" not in (await chat("일반 질문"))["message"]["content"]
    assert not (await server.get(path+"/schedules",headers=KEY)).json()["data"]


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [True, False])
async def test_relative_greeting_delivered_once(server, monkeypatch, instant):
    from app import schedules
    async def classify(service, turn, text, **kwargs):
        assert json.loads(text)["request"] == "1분뒤에 안녕이라고 인사"
        return '{"action":"create","spec":{"notify":true,"title":"인사","content":"안녕","delay_seconds":60}}'
    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server, model="test")
        schedule_model(monkeypatch,dict(action="create",specs=[dict(notify=True,title="인사",content="안녕",delay_seconds=60)]))
    target = "/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    before = time.time()
    reply = await server.post(path+"/chat", headers=KEY, json={"message":"1분뒤에 안녕이라고 인사"})
    card = reply.json()["schedule"]
    assert card["content"] == "안녕" and card["kind"] == "message"
    db = server.gateway.db
    async with db.tx():
        row = await db.one("SELECT next_run_at FROM schedules WHERE schedule_id=?", (card["schedule_id"],))
        assert before + 60 <= row["next_run_at"] <= time.time() + 60
        await db.run("UPDATE schedules SET next_run_at=?", (time.time()-1,))
    for _ in range(3):
        await schedules.tick(server.gateway)
    if not instant:
        registration, = (await server.get(path+"/history", headers=KEY)).json()["data"]
        assert json.loads(registration["message"]["content"])["message"] == "예약을 등록했습니다."
        assert "schedule_result" not in registration
    history = await inbox_details(server)
    assert history[-1]["schedule_result"] == {"source_session_id":path.split("/")[-1]}
    assert [t["message"]["content"] for t in history] == ["안녕"]


@pytest.mark.asyncio
async def test_schedule_chat_and_instant_only(server, monkeypatch):
    from app import schedules
    base = schedules.BASE
    path = await session(server, model="test")
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    async def fake(service, turn, text, **kwargs):
        if "schedules" in json.loads(text):
            if json.loads(text)["request"] == "hello":
                return '{"action":"none"}'
            return json.dumps({"action": "create", "spec": {"notify": True, "title": "기상", "content": "일어나세요",
                              "at": "2099-01-01T08:00", "repeat": "daily"}})
        return '{"message":"잘 지내세요?"}'
    schedule_model(monkeypatch,dict(action="create",specs=[dict(notify=True,title="기상",content="일어나세요",at="2099-01-01T08:00",repeat="daily")]))
    result = await server.post(path + "/chat", headers=KEY, json={"message":"매일 오전 8시에 깨워줘"})
    assert result.json()["schedule"]["title"] == "기상", result.text
    instant_path = "/v1/sessions/" + sid
    monkeypatch.setattr(schedules.instant,"auxiliary",fake)
    await server.post(instant_path + "/chat", headers=KEY, json={"message":"hello"})
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE turns SET completed_at=?,created_at=?", (time.time()-400,time.time()-401))
    assert (await server.put(base+"/settings",headers=KEY,json={
        "proactive":True, "quiet":False, "start":"00:00","end":"00:00"})).is_success
    await schedules.proactive(server.gateway, path.split("/")[-1])
    await schedules.proactive(server.gateway, sid)
    await schedules.tick(server.gateway)
    history = (await server.get(instant_path+"/history",headers=KEY)).json()["data"]
    assert history[-1]["message"]["content"] == "잘 지내세요?"
    from app import schedule_push
    feed = base + "/notifications"
    assert (await server.get(feed, headers=KEY)).json() == {"cursor": 0, "data": []}
    async with db.tx():
        await db.run("UPDATE automation_messages SET ready=ready-10")
    await schedule_push.send_pending(db)
    page = (await server.get(feed+"?after=0", headers=KEY)).json()
    assert len(page["data"]) == 1
    event = page["data"][0]
    assert event["session"] == sid and event["body"] == "새 메시지가 도착했습니다."
    assert (await server.get(feed+"?after=0", headers=OTHER)).json()["data"] == []
    assert (await server.get(feed+"?after=0", headers=KEY)).json() == page
    assert (await server.get(feed+"?after="+str(page["cursor"]), headers=KEY)).json()["data"] == []
    assert (await server.get(feed, headers=KEY)).json()["data"] == []
    assert (await server.get(feed+"?after=-1", headers=KEY)).status_code == 422
    await server.put(instant_path+"/schedules", headers=KEY, json={"push":False})
    assert not (await server.get(feed+"?after=0", headers=KEY)).json()["data"]
    assert len((await server.get(path+"/history",headers=KEY)).json()["data"]) == 1
    await server.delete(base+"/runs",headers=KEY)
    async with db.lock:
        assert (await db.one("SELECT count FROM automation_settings"))["count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("late", [False, True])
async def test_managed_message_inbox_card(server, late):
    from app import schedules
    managed = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id":"household-ledger","model":"test","instructions":"업무 지침",
        "skill_ids":[], "mcp_connection_ref":"mcpconn_cache_test"})
    source = managed.json()["session_id"]
    path = "/v1/sessions/" + source
    target = (await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
    key = (await server.post(path+"/schedules", headers=KEY, json={
        "title":"테스트","content":"테스트","at":"2099-01-01T08:00"})).json()["schedule_id"]
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?",(time.time()-(4000 if late else 1),key))
    for _ in range(3):
        await schedules.tick(server.gateway)
    assert not (await server.get(path+"/history",headers=KEY)).json()["data"]
    msg, = await inbox_details(server)
    assert msg["schedule_result"] == {"source_session_id":source}
    assert msg["message"]["content"] == ("테스트 · 복구 허용 시간이 지나 실행하지 않았습니다." if late else "테스트")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["ai","service"])
async def test_schedule_ai_and_service(server,kind):
    from app import schedules
    path = await session(server, model="test", instructions="예약한 대화의 개별 지침")
    if kind == "service":
        managed = await server.post("/v1/managed-services", headers=KEY, json={
            "service_id":"household-ledger","model":"test","instructions":"업무 지침",
            "skill_ids":[], "mcp_connection_ref":"mcpconn_cache_test"})
        assert managed.is_success
    url = path+"/schedules"
    created = await server.post(url, headers=KEY, json={"title":"test","at":"2099-01-01T09:00",
        "kind":kind,"service_id":"household-ledger","content":"test-service:household-ledger:check-managed-memory" if kind=="service" else "check-schedule-body"})
    assert created.is_success
    run = await server.post(url+"/"+created.json()["schedule_id"]+"/run",headers=KEY)
    assert run.is_success,run.text
    for _ in range(100):
        await schedules.tick(server.gateway)
        results = (await server.get(schedules.BASE+"/runs",headers=KEY)).json()["data"]
        if results:
            break
        await asyncio.sleep(.05)
    assert results and results[0]["status"]=="completed",results
    from app.approvals import scheduled_turn
    from app.execution_approval import descriptor
    db=server.gateway.db
    executed=await db.one("""SELECT t.*,s.owner_id FROM turns t JOIN sessions s USING(session_id)
        WHERE t.service_task_id IS NOT NULL OR EXISTS(
            SELECT 1 FROM automation_messages a WHERE a.turn_id=t.turn_id AND a.kind='ai')""")
    assert executed and await scheduled_turn(db,executed["owner_id"],executed["turn_id"])
    assert not await scheduled_turn(db,"another-owner",executed["turn_id"])
    # User-configured manual account use is resolved only for this scheduled run.
    async with asyncio.timeout(2):
        assert await server.gateway.approvals.request(executed,asyncio.Event(),
            {"title":"test","vault_confirmation":True},scope="general_other",
            execution=descriptor("skill."+"a"*64,"b"*64,"example",["gateway.network"]))
        assert not await server.gateway.approvals.request(executed,asyncio.Event(),
            {"title":"admin operation","single_use":True},scope="general_other")
    assert not await db.one("SELECT 1 FROM events WHERE event_type='approval.requested'")
    assert not await db.one("SELECT 1 FROM execution_preferences")
    # Finished before Instant was first opened. Deliver only once, even after a tick or log purge.
    assert not (await server.get(path+"/history",headers=KEY)).json()["data"]
    sid = (await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
    target = "/v1/sessions/" + sid
    for _ in range(2):
        await schedules.tick(server.gateway)
    await server.delete(schedules.BASE+"/runs",headers=KEY)
    history = await inbox_details(server)
    assert len(history)==1
    assert history[0]["schedule_result"] == {"source_session_id":path.split("/")[-1]}
    assert (await server.get(target+"/history",headers=OTHER)).status_code==404
    inbox = (await server.get(schedules.BASE+"/messages?sid="+sid,headers=KEY)).json()
    assert inbox["inbox_unread"]==1 and not inbox["data"] and not inbox["unread"]
    assert not (await server.get(schedules.BASE+"/messages?sid="+path.split("/")[-1],headers=KEY)).json()["data"]
    if kind=="service":
        assert "업무 지침" in history[0]["message"]["content"]
    else:
        assert history[0]["message"]["content"] == "응답 확인한 결과"
    assert (await server.delete("/v1/sessions/instant/history",headers=KEY)).is_success
    await schedules.tick(server.gateway)
    assert not (await server.get(target+"/history",headers=KEY)).json()["data"]



@pytest.mark.asyncio
@pytest.mark.parametrize("same", [True, False])
async def test_schedule_card_origin_and_attachments(server, same):
    from app import schedules
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    target = "/v1/sessions/" + sid
    path = target if same else await session(server, model="test")
    spec = {"title":"파일","content":"test-download","kind":"ai","at":"2099-01-01T08:00"}
    key = (await server.post(path+"/schedules", headers=KEY, json=spec)).json()["schedule_id"]
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?", (time.time()-1,key))
    async with asyncio.timeout(8):
        while True:
            await schedules.tick(server.gateway)
            msgs = await inbox_details(server)
            if msgs:
                break
            await asyncio.sleep(.05)
    async with db.tx():
        await db.run("DELETE FROM schedules WHERE schedule_id=?", (key,))
    card, = await inbox_details(server)
    assert card["turn_id"] == msgs[0]["turn_id"]
    assert card["schedule_result"]["source_session_id"] == path.split("/")[-1]
    assert card["message"]["content"] == "CSV를 첨부했습니다."
    file, = card["message"]["attachments"]
    assert (await server.get(file["url"],headers=KEY)).content == "name,count\n예시,1\n".encode()
    assert (await server.get(file["url"],headers=OTHER)).status_code == 404
    if not same:
        assert not (await server.get(path+"/history",headers=KEY)).json()["data"]
        async with db.tx():
            await db.run("DELETE FROM sessions WHERE session_id=?", (path.split("/")[-1],))
        saved, = await inbox_details(server)
        assert saved["schedule_result"] == {"source_session_id":None}
        assert saved["message"]["content"] == card["message"]["content"]
        assert saved["message"]["attachments"] == card["message"]["attachments"]
        assert (await server.get(file["url"],headers=KEY)).status_code==200


@pytest.mark.asyncio
@pytest.mark.parametrize("muted", [True, False])
async def test_schedule_failure_only_notifies_inbox(server, muted):
    from app import schedules, schedule_push
    path = await session(server, model="test")
    sid = path.split("/")[-1]
    target = (await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
    if muted:
        assert (await server.put(path+"/schedules",headers=KEY,json={"push":False})).is_success
    db = server.gateway.db
    spec = {"title":"실패","content":"provider-failure","kind":"ai","at":"2099-01-01T08:00"}
    key = (await server.post(path+"/schedules",headers=KEY,json=spec)).json()["schedule_id"]
    assert (await server.post(path+"/schedules/"+key+"/run",headers=KEY)).is_success
    async with asyncio.timeout(8):
        while True:
            await asyncio.gather(schedules.tick(server.gateway), schedules.tick(server.gateway))
            inbox = (await server.get(schedules.BASE+"/inbox",headers=KEY)).json()
            if inbox["data"]:
                break
            await asyncio.sleep(.05)
    msg, = await inbox_details(server)
    assert msg["schedule_result"]["source_session_id"]==sid and msg["message"]["content"]
    assert inbox["unread"] == 1
    async with db.tx():
        await db.run("UPDATE automation_messages SET ready=ready-10")
    await schedule_push.send_pending(db)
    await schedule_push.send_pending(db)
    events = (await server.get(schedules.BASE+"/notifications?after=0",headers=KEY)).json()["data"]
    assert [e["result"] for e in events] == ([] if muted else [msg["turn_id"]])
    if events:
        assert events[0]["body"]=="예약 실행 실패"


@asynccontextmanager
async def server_context(tmp_path):
    db = Store(tmp_path / "restart-db")
    app = create_app(db, Codex([sys.executable, str(FAKE)]))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://test") as client:
            client.gateway = app.state.gateway
            yield client, db


@pytest.mark.asyncio
async def test_schedule_restart_and_encrypted_push(tmp_path, monkeypatch):
    import aiohttp
    from app import schedule_push, schedules
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    monkeypatch.setattr(backend_module, "WORKSPACE", tmp_path)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    async with server_context(tmp_path) as (client, db):
        async with db.tx():
            await db.run("INSERT INTO clients(owner_id,token_hash,role,enabled,created_at) VALUES ('first',?,'user',1,0)",
                         (digest("first"),))
        path = await session(client, model="test")
        target = (await client.post("/v1/sessions/instant",headers=KEY)).json()["session_id"]
        schedule = await client.post(path+"/schedules", headers=KEY, json={
            "title":"알림", "content":"비공개 메시지", "at":"2099-05-06T20:00"})
        assert schedule.is_success
        await client.put(schedules.BASE+"/settings", headers=KEY, json={"push":True, "preview":True})
        saved = await client.put(schedules.BASE+"/settings?keep_web_push=true", headers=KEY,
                                 json={"push":False, "preview":True})
        assert saved.json()["push"] is True
        public = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        device = {"endpoint":"https://fcm.googleapis.com/fcm/send/test", "keys":{
            "p256dh":base64.urlsafe_b64encode(public).decode().rstrip("="),
            "auth":base64.urlsafe_b64encode(os.urandom(16)).decode().rstrip("=")}}
        assert (await client.put(schedules.BASE+"/push",headers=KEY,json=device)).is_success
        async with db.tx():
            await db.run("UPDATE schedules SET next_run_at=?", (time.time()-10,))
    posted = []

    class Reply:
        status = 201

        async def text(self):
            return ""

    async def capture(self, endpoint, **kwargs):
        posted.append((endpoint,kwargs))
        return Reply()

    monkeypatch.setattr(aiohttp.ClientSession, "post", capture)
    async with server_context(tmp_path) as (client,db):
        for _ in range(3):
            await schedules.tick(client.gateway)
        async with db.tx():
            await db.run("UPDATE automation_messages SET ready=ready-10")
        await schedule_push.send_pending(db)
        await schedule_push.send_pending(db)
        assert len(posted) == 1
        assert posted[0][0] == device["endpoint"]
        native = (await client.get(schedules.BASE+"/notifications?after=0", headers=KEY)).json()
        assert len(native["data"]) == 1 and native["data"][0]["body"] == "비공개 메시지"
        assert "비공개 메시지".encode() not in posted[0][1]["data"]
        assert native["data"][0]["session"] != target
        assert not (await client.get(path+"/history", headers=KEY)).json()["data"]
        card, = await inbox_details(client)
        assert native["data"][0]["result"] == card["turn_id"]
        assert card["schedule_result"]["source_session_id"] == path.split("/")[-1]
        assert (await client.get(path+"/schedules", headers=KEY)).json()["data"] == []


def test_schedule_monthly_and_custom():
    from datetime import datetime
    from app.schedules import Spec, KST

    def timestamp(value):
        return datetime.fromisoformat(value).replace(tzinfo=KST).timestamp()

    spec = Spec(title="월말",content="테스트",at="2028-01-31T08:00",repeat="monthly")
    assert spec.next_time(timestamp("2028-01-31T08:00")) == timestamp("2028-02-29T08:00")
    assert spec.next_time(timestamp("2028-02-29T08:00")) == timestamp("2028-03-31T08:00")
    spec = Spec(title="요일",content="테스트",at="2028-01-01T08:00",repeat="custom",days=[0,2])
    assert spec.next_time(timestamp("2028-01-01T00:00")) == timestamp("2028-01-03T08:00")

def test_one_cohesive_task_allowed_with_sequencing_words():
    from app.chat_plan import parse
    text = "먼저 기준을 정하고 마지막으로 비교해줘"
    turn = {"input": json.dumps(text), "turn_id": "plan-1"}
    task = {"service_id":"general", "intent":"answer", "source":text,
            "request":"비교표", "approach":"하나의 비교표", "after":[]}
    data = {"execution_plan":"plan-1", "deliverables":["비교표"], "tasks":[task], "preview":"{{step:1}}"}
    assert parse(turn, json.dumps(data))[0] == [task | {"title":"비교표"}]
    task["after"] = [1]
    with pytest.raises(ValueError):
        parse(turn, json.dumps(data))


@pytest.mark.asyncio
@pytest.mark.parametrize("schedule_chat", [True, False])
async def test_model_decides_reset_without_trigger_words(server, monkeypatch, schedule_chat):
    from app import schedules
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    path = "/v1/sessions/" + sid + "/chat"
    assert (await server.put(schedules.BASE + "/settings", headers=KEY, json={"chat":schedule_chat})).is_success
    await server.post(path, headers=KEY, json={"message":"처음 대화"})
    seen = []
    async def classify(service, turn, text, **kwargs):
        data = json.loads(text)
        seen.append(data["request"])
        assert ("schedules" in data) == schedule_chat
        if data["request"] == "고장":
            return "invalid"
        return json.dumps({"action":"none", "reset_context":data["request"] == "여기서부터 백지로 가자"})
    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    for message in ("새 주제로 시작하자.", "고장", "여기서부터 백지로 가자"):
        response = (await server.post(path, headers=KEY, json={"message":message})).json()
        assert response["status"] == "completed"
        assert bool(response.get("context_event")) == (schedule_chat and message == "여기서부터 백지로 가자")
    assert seen == (["새 주제로 시작하자.", "고장", "여기서부터 백지로 가자"] if schedule_chat else [])


@pytest.mark.asyncio
async def test_document_catalog_does_not_load_unselected_files(server):
    gateway=server.gateway
    gateway.db.general_context.remember("first","MEMORY","물을 하루 두 번 준다.")
    turn={"owner_id":"first","input":json.dumps("화초 관리")}
    assert (await gateway.general_context_for_turn(turn))[3] is None
    assert "물을 하루" not in str(turn["document_context"])
    turn["selected_topics"]=["MEMORY.md","../private.md"]
    selected = (await gateway.general_context_for_turn(turn, use_tools=True))[3]
    assert selected["paths"] == ["MEMORY.md"]
    assert "물을 하루" not in str(selected) and "../private.md" not in str(selected)


@pytest.mark.asyncio
async def test_model_selects_topic_and_cache_by_meaning(server, monkeypatch):
    from app import schedules
    from app.service_cache import record_service_cache
    db = server.gateway.db
    db.general_context.remember("first", "MEMORY", "튤립에는 일주일에 두 번 물을 준다.", ["화초"])
    db.general_context.remember("second", "MEMORY", "다른 소유자 정보")
    path = await session(server)
    assert (await server.post("/v1/managed-services", headers=KEY, json={
        "service_id":"notes", "display_name":"메모", "model":"test"})).status_code == 201
    async with db.tx():
        item = await record_service_cache(db, "first", service_id="notes", display_name="메모",
                                          source_type="managed", query="예식장 위치", reply="서울 강남구")
    async def classify(service, turn, text, **kwargs):
        data = json.loads(text)
        assert [t["file"] for t in data["topic_catalog"]] == ["MEMORY.md"]
        assert "preview" not in data["topic_catalog"][0]
        if data["request"] == "봄 식물 돌봄":
            return '{"action":"none","topics":["../private.md","MEMORY.md"]}'
        assert data["cache"][0]["cache_id"] == item["cache_id"] and "reply" not in data["cache"][0]
        return json.dumps({"action":"none","cache_ids":["bogus",item["cache_id"]]})
    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    async def ask(message):
        response = await server.post(path + "/chat", headers=KEY, json={"message":message})
        return json.loads(response.json()["message"]["content"])
    hints = (await ask("봄 식물 돌봄"))["lookup"]
    assert hints["paths"] == ["MEMORY.md"]
    assert "튤립" not in str(hints) and "다른 소유자" not in str(hints)
    cache = await ask("test-cache-payload")
    assert [c["reply"] for c in cache] == ["서울 강남구"]


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
@pytest.mark.parametrize("needs_body", [False, True])
async def test_smart_home_saved_id_search_without_headings(server, monkeypatch, needs_body, instant):
    from app import schedules, service_documents

    context = server.gateway.db.general_context
    document = "knowledge/smart-home-devices.md"
    device_id = "test-saved-light-id"
    intro = "unclear reference to 마루이방 조명\n" if needs_body else ""
    context.write_markdown("first", document, "---\ndescription: Smart home devices\n---\n"
                           + "unrelated opening\n" * 30 + intro + "unrelated passage\n" * 30
                           + f"| 마루이방 조명 | {device_id} |\n")
    context.write_markdown("first", "knowledge/other.md", "| 마루이방 조명 | another-light |\n")
    context.write_markdown("second", document, f"| 마루이방 조명 | other-owner-light |\n")

    async def classify(*args, **kwargs):
        return json.dumps({"action": "none", "topics": [document]})

    calls = []
    run = service_documents.run

    async def observe(service, turn, signal, args):
        result = await run(service, turn, signal, args)
        calls.append((args, result))
        return result

    monkeypatch.setattr(schedules.instant, "auxiliary", classify)
    monkeypatch.setattr(service_documents, "run", observe)
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server)
    response = await server.post(path + "/chat", headers=KEY, json={"message": "마루이방 조명 꺼봐"})
    assert response.is_success
    assert json.loads(response.json()["message"]["content"]) == {
        "mode": "control", "device": device_id, "command": "off",
    }
    assert [args["action"] for args, _ in calls] == (["search", "read"] if needs_body else ["search"])
    args, result = calls[0]
    assert args["action"] == "search" and args["path"] == document
    match, = result["files"]
    assert match["offset"] > 0 and len(match["excerpt"]) <= 240
    assert "other-owner-light" not in match["excerpt"]
    assert (device_id in match["excerpt"]) != needs_body

@pytest.mark.asyncio
async def test_guidance_edit_preserves_markdown_and_other_settings(server):
    from app.schedules import BASE

    await server.put(BASE + "/settings", headers=KEY, json={"chat": False, "maximum": 5})
    original = (await server.get(BASE + "/overview", headers=KEY)).json()["settings"]
    text = "    목록 예시\n\n**발화**  \n"
    assert (await server.put(BASE + "/settings/guidance", headers=KEY, json={"guidance": text})).is_success
    assert (await server.get(BASE + "/overview", headers=KEY)).json()["settings"] == {**original, "guidance": text}
    assert (await server.get(BASE + "/overview", headers=OTHER)).json()["settings"]["guidance"] != text
    assert (await server.put(BASE + "/settings/guidance", headers=KEY, json={"guidance":"가"*2001})).status_code == 422


@pytest.mark.asyncio
async def test_proactive_context_respects_each_opt_in_and_quiet_hours(server, monkeypatch):
    from app import schedules

    db = server.gateway.db
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    await server.post(f"/v1/sessions/{sid}/chat", headers=KEY, json={"message":"과거 발언"})
    db.general_context.write_markdown("first", "USER.md", "사용자 프로필")
    db.general_context.remember("first", "MEMORY", "식물 키우기가 취미다.")
    db.general_context.remember("second", "MEMORY", "다른 키의 기억")
    seen = []

    async def decide(service, turn, text, **kwargs):
        seen.append(json.loads(text))
        return '{"message":null}'

    monkeypatch.setattr(schedules.instant, "auxiliary", decide)
    for recent, memory, quiet in [(True, False, False), (False, True, False), (True, True, True)]:
        settings = {"proactive": True, "recent": recent, "memory": memory, "quiet": quiet,
                    "quiet_start":"00:00", "quiet_end":"00:00", "start":"00:00", "end":"00:00"}
        assert (await server.put(schedules.BASE+"/settings", headers=KEY, json=settings)).is_success
        async with db.tx():
            await db.run("UPDATE automation_settings SET checked=0")
            await db.run("UPDATE turns SET completed_at=?, created_at=?", (time.time()-400,time.time()-401))
        await schedules.proactive(server.gateway, sid)
    assert len(seen) == 2
    assert "과거 발언" in str(seen[0]["history"])
    assert "memory" not in seen[0] and "documents" not in seen[0]
    assert "history" not in seen[1] and seen[1]["documents"]["USER.md"] == "사용자 프로필"
    assert [entry["file"] for entry in seen[1]["memory"]] == ["MEMORY.md"]
    assert "다른 키의 기억" not in str(seen)


@pytest.mark.asyncio
@pytest.mark.parametrize("delegated", [False, True])
async def test_work_reports_are_scoped_and_replace_the_previous_snapshot(server, delegated):
    path = await session(server, model="test")
    other = await session(server, model="test")
    if delegated:
        response = await server.post("/v1/managed-services", headers=KEY, json={
            "service_id": "notes", "display_name": "보고서", "model": "test",
        })
        assert response.status_code == 201
    response = await server.post(path + "/chat", headers=KEY, json={
        "message": "test-service:notes:test-report" if delegated else "test-report",
    })
    assert response.status_code == 200, response.text
    turn = response.json()
    url = path + "/turns/" + turn["turn_id"]
    if delegated:
        task = "/v1/services/tasks/" + turn["service_forward"]["task_id"]
        assert (await server.get(task, headers=OTHER)).status_code == 404
        async with asyncio.timeout(5):
            while True:
                result = (await server.get(task, headers=KEY)).json()
                if result["status"] not in {"queued", "running"}:
                    break
                await asyncio.sleep(.05)
        assert result["status"] == "completed", result
        assert result["reports"][0]["label"] == "보고서"
    else:
        events = (await server.get(url + "/events", headers=KEY)).text
        assert events.count("event: turn.report") == 2
    turn = (await server.get(url, headers=KEY)).json()
    report, = turn["reports"]
    assert report["title"] == "자료 분류" and report["completed"] == 2 and not report["active"]
    assert turn["message"]["content"] == "분류했습니다."
    assert (await server.get(url + "/progress", headers=OTHER)).status_code == 404
    assert (await server.get(url.replace(path, other) + "/progress", headers=KEY)).status_code == 404
    stream = (await server.get(url + "/progress", headers=KEY)).text
    latest = next(f for f in stream.split("\n\n") if f.startswith("event: work.reports"))
    assert "분류 중" in latest and "데이터 확인 중" not in latest
    history = turn["work_history"]
    assert len(history["items"]) == 2
    assert "데이터 확인 중" in history["items"][0]["label"]
    assert "분류 중" in history["items"][1]["label"]
    assert "work.history" in stream
    if delegated:
        assert result["work_history"] == history and "보고서" in history["items"][0]["label"]
    saved = (await server.get(path + "/history", headers=KEY)).json()["data"][-1]
    assert saved["work_history"] == history


def test_report_validation():
    from app.task_progress import Report
    for invalid in [{"completed": 4, "total": 2}, {"total": 2}, {"task_id": "other"},
                    {"next": "Bearer abc"}, {"next": "line1\nline2"}, {"title": "a" * 43}]:
        with pytest.raises(ValueError):
            Report.model_validate({"current": "확인 중", **invalid})


@pytest.mark.asyncio
async def test_web_search_key_editor(server, monkeypatch, tmp_path):
    from app import web_research
    from app.service_tools import skill_package

    key = tmp_path / "brave-key.log"
    monkeypatch.setattr(web_research, "BRAVE_KEY", key)
    monkeypatch.setenv("BRAVE_KEY_OWNER_ID", "first")
    skill = skill_package(None, "web-search", Path(web_research.__file__).parent / "builtin_skills/web_search")
    route = "/v1/skills"
    saved = (await server.put(route, headers=KEY, json={"revision": 0, "skills": [skill]})).json()
    sid = saved["skills"][0]["id"]
    edit = {"skill_id": sid, "value": "mock-test-secret"}
    assert (await server.put(route + "/brave-key", headers=KEY, json=edit)).status_code == 403
    response = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id": "web-search", "model": "test", "display_name": "웹 서치", "skill_ids": [sid]})
    assert response.status_code == 201
    assert (await server.get(route, headers=KEY)).json()["brave_key"] == {"skill_id": sid, "configured": False}
    assert (await server.put(route + "/brave-key", headers=OTHER, json=edit)).status_code == 403
    assert (await server.put(route + "/brave-key", headers=KEY, json=edit | {"value": "a b"})).status_code == 422
    result = await server.put(route + "/brave-key", headers=KEY, json=edit)
    assert result.json() == {"configured": True}
    assert key.read_text().strip() == edit["value"]
    view = await server.get(route, headers=KEY)
    assert edit["value"] not in view.text and view.json()["brave_key"]["configured"]
    assert "brave_key" not in (await server.get(route, headers=OTHER)).json()
    skill["files"].append({"path": "keys/brave-key.log", "content": edit["value"]})
    assert (await server.put(route, headers=KEY, json={"revision": 1, "skills": [skill]})).status_code == 422
    assert (await server.put(route + "/brave-key", headers=KEY, json=edit | {"value": None})).json() == {"configured": False}
    assert key.read_text() == ""


@pytest.mark.asyncio
async def test_skill_import_preview_install_and_key_isolation(server):
    import io
    import zipfile
    from app import skill_import
    from app.skill_files import load

    def archive(files):
        result = io.BytesIO()
        with zipfile.ZipFile(result, "w") as out:
            for path, content in files:
                out.writestr(path, content)
        return base64.b64encode(result.getvalue()).decode()

    entries = [("외부/SKILL.md", "---\nname: 요약\n---\n요약 지침"), ("외부/references/예.md", "UTF-8 예시")]
    request = {"source": "zip", "name": "example.zip", "archive": archive(entries)}
    preview = await server.post("/v1/skills", headers=OTHER, json=request)
    assert preview.status_code == 200, preview.text
    skill = preview.json()
    assert skill["name"] == "요약" and skill["files"][0]["path"] == "references/예.md"
    folder = {"source":"folder", "name":"외부","files":[{"path":p,"content":c} for p,c in entries]}
    assert (await server.post("/v1/skills", headers=OTHER, json=folder)).json() == skill
    db = server.gateway.db
    root = skill_import.inbox(db, "second")
    (root / "external.zip").write_bytes(base64.b64decode(request["archive"]))
    local = {"source":"inbox","name":"external.zip"}
    assert (await server.post("/v1/skills",headers=OTHER,json=local)).json() == skill
    assert (await server.post("/v1/skills",headers=KEY,json=local)).status_code == 422
    assert (await server.post("/v1/skills",json=request)).status_code == 401
    assert (await server.post("/v1/skills",headers=OTHER,json=request | {"archive":archive([("../SKILL.md","bad")])})).status_code == 422
    assert (await server.post("/v1/skills",headers=OTHER,json=request | {"archive":"AAAA"})).status_code == 422
    state = await load(db,"second")
    assert [s["id"] for s in state["skills"]] == ["terminal"]
    saved = await server.put("/v1/skills", headers=OTHER, json={"revision":0,"skills":[*state["skills"],skill]})
    assert saved.status_code == 200 and saved.json()["skills"][-1]["name"] == "요약"
    assert not await db.one("SELECT 1 FROM managed_service_profiles")
    assert len((await load(db,"first"))["skills"]) == 1


@pytest.mark.asyncio
async def test_service_document_routing_and_next_service_context(server):
    path = await session(server)
    new = await server.post("/v1/managed-services", headers=KEY, json={
        "service_id":"notes", "display_name":"정산", "instructions":"금액을 확인합니다.", "model":"test"})
    assert new.status_code == 201, new.text
    entry = new.json()
    service = "/v1/sessions/" + entry["session_id"]

    async def say(text):
        response = await server.post(path + "/chat", headers=KEY, json={"message":text})
        assert response.status_code == 200, response.text
        return response.json()

    fact = "정산 수수료는 500원이에요."
    rule = "정산 전에 미분류 항목을 확인해."
    assert json.loads((await say(fact))["message"]["content"])["status"]=="updated"
    assert json.loads((await say(rule))["message"]["content"])["status"]=="updated"
    assert "storage_declined" in (await say(fact+" 저장하지 마."))["message"]["content"]
    flags = await server.patch(service + "/service-settings", headers=KEY, json={"chat_instructions":True})
    assert flags.status_code==422
    row = await server.gateway.db.one("SELECT instructions FROM managed_services WHERE registration_id=?", (entry["registration_id"],))
    assert row["instructions"] == "금액을 확인합니다.\n- " + rule
    assert not await server.gateway.db.one("SELECT 1 FROM service_tasks")
    assert fact not in (server.gateway.db.general_context.instructions("first") or "")
    forwarded = await say("test-service:notes:check-managed-memory")
    for _ in range(100):
        answer = (await server.get(path+"/turns/"+forwarded["turn_id"],headers=KEY)).json()
        if answer.get("service_forward",{}).get("status") == "completed":
            break
        await asyncio.sleep(.03)
    snapshot = json.loads(answer["message"]["content"])
    assert "MEMORY.md" in snapshot["memory"]["files"] and rule in snapshot["instructions"]
    assert fact in (await server.get(service+"/service-workspace/documents/MEMORY.md",headers=KEY)).json()["content"]


@pytest.mark.asyncio
async def test_service_topic_creation_and_legacy_filename(tmp_path):
    from app.service_memory import ServiceMemoryStore
    memory = ServiceMemoryStore(tmp_path)
    scope = tmp_path / "service_memory" / "owner" / "service"
    scope.mkdir(parents=True)
    (scope / "response_style.md").write_text("# 기존 답변 스타일\n")
    for name in ("RESPONSE_STYLE.md", "MONTHLY_REPORT.md", "monthly_report.md"):
        await memory.upsert_entry("owner", "service", topic=name, key="형식", value="표")
    files = (await memory.list_files("owner", "service"))["files"]
    assert {f["topic"] for f in files} == {"response_style.md", "MONTHLY_REPORT.md"}
    assert "기존 답변 스타일" in (await memory.read_topic("owner","service","RESPONSE_STYLE"))["content"]
    assert not (await memory.list_files("owner", "other"))["files"]


@pytest.mark.asyncio
async def test_connected_documents_from_general_and_instant(server):
    connected = await server.post("/v1/service-connections/marui/start",
                                  headers=KEY | {"X-Service-Token": "ab" * 32}, json={})
    assert connected.is_success, connected.text
    entry = connected.json()
    receiver = "/v1/sessions/" + entry["session_id"]
    general = await session(server)
    sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    instant = "/v1/sessions/" + sid
    fact, rule = "거실 공기질은 거실 큐브로 측정해.", "거실 조회 전에 센서를 확인해."

    async def say(path, text):
        response = await server.post(path + "/chat", headers=KEY, json={"message": text})
        assert response.is_success, response.text
        return response.json()["message"]["content"]

    assert "updated" in await say(instant,fact)
    assert "updated" in await say(general,rule)
    for name,value in [("AGENTS.md",rule),("MEMORY.md",fact)]:
        url=receiver+"/service-workspace/documents/"+name
        assert value in (await server.get(url,headers=KEY)).json()["content"]
        assert (await server.get(url,headers=OTHER)).status_code==404



def test_runner_conditional_policy():
    from app.approvals import runner_decision
    row = {"runner_file_mode": "conditional", "runner_shell_mode": "conditional",
           "instructions": '```marui-approval\nallow execute "pwd"\ndeny edit\n```'}
    assert runner_decision(row, {"language":"bash", "source":"pwd"}) == "allow"
    assert runner_decision(row, {"language":"bash", "source":"pwd > a"}) == "deny"
    assert runner_decision(row, {"language":"python", "source":"print(1)"}) == "deny"
    assert runner_decision(row, {"language":"bash", "source":"ls"}) == "ask"


@pytest.mark.asyncio
async def test_inline_views_are_opt_in_private_seekable_and_reusable(server):
    path = await session(server)

    async def chat(message):
        result = await server.post(path + "/chat", headers=KEY, json={"message": message})
        assert result.status_code == 200, result.text
        return result.json()

    ui = await chat("test-inline-ui")
    file, = ui["message"]["attachments"]
    assert file["preview"] == "ui" and file["preview_width"] == "small"
    inline = file["url"] + "?preview=true"
    assert (await server.get(inline, headers=KEY)).status_code == 403
    frame = await server.get(inline, headers={**KEY, "sec-fetch-dest": "iframe"})
    assert frame.status_code == 200 and b"<button" in frame.content
    assert "sandbox allow-scripts;" in frame.headers["content-security-policy"]
    assert (await server.get(inline, headers=OTHER)).status_code == 404

    from app import reply_views
    from app.artifacts import ArtifactOutput
    export = ArtifactOutput()
    ref = ui["turn_id"] + "/0"
    export.catalog = {ref: file["name"]}
    read = await reply_views.read_html(server.gateway.db, export, {"ref": ref})
    assert read["source"] == (await server.get(file["url"], headers=KEY)).text
    assert read["next_offset"] is None and frame.text.startswith(read["source"])
    assert "marui-preview-height" in frame.text and "marui-preview-height" not in read["source"]
    assert "marui-card-theme" in frame.text and "marui-card-theme" not in read["source"]
    assert "event.source !== parent" in frame.text and "marui-fields" in frame.text
    assert "error" in await reply_views.read_html(server.gateway.db, export, {"ref": "unlisted/0"})

    media = await chat("test-inline-wav")
    audio, = media["message"]["attachments"]
    assert audio["preview"] == "audio"
    assert audio["preview_width"] == "medium"
    same = await chat("test-reuse " + ref)
    assert same["message"]["attachments"][0]["preview_width"] == "small"
    play = audio["url"] + "?preview=true"
    partial = await server.get(play, headers={**KEY, "Range": "bytes=0-3"})
    assert partial.status_code == 206 and partial.content == b"RIFF"
    assert partial.headers["content-type"] == "audio/wav"
    assert (await server.get(play, headers={**KEY, "Range": "bytes=999999-"})).status_code == 416
    reused = await chat("test-reuse " + media["turn_id"] + "/0")
    reused_file, = reused["message"]["attachments"]
    assert reused_file["preview"] == "audio" and reused_file["url"] != audio["url"]
    fork = (await server.post(path + "/fork", headers=KEY, json={})).json()
    history = (await server.get("/v1/sessions/" + fork["session_id"] + "/history", headers=KEY)).json()
    assert {a["preview"] for t in history["data"] for a in t["message"]["attachments"]} == {"audio", "ui"}
    assert all(a["preview_width"] == "small" for t in history["data"]
               for a in t["message"]["attachments"] if a["preview"] == "ui")
    plain = await chat("test-download")
    assert (await server.get(plain["message"]["attachments"][0]["url"] + "?preview=true", headers=KEY)).status_code == 404


@pytest.mark.asyncio
async def test_attach_existing_runner_files_reports_partial_errors(monkeypatch):
    from app import key_runner
    from app.artifacts import ArtifactOutput

    files = ArtifactOutput()
    commands = []
    async def read_file(db, owner, channel, arguments, cancel):
        commands.append(arguments["script"])
        if "large.zip" in arguments["script"]:
            return {"exit_code": 3}
        return {"exit_code": 0, "stdout": "UEsDAA=="}
    monkeypatch.setattr(key_runner, "execute", read_file)
    async def attach(*paths):
        return await key_runner.shell_with_files(None, "owner", "general", {"output_files":list(paths)},
                                                asyncio.Event(), files)
    result = await attach("build/archive.zip", "/workspace/large.zip")
    assert result["attached_files"] == ["archive.zip"]
    assert result["attachment_errors"] == {"/workspace/large.zip":"file_unreadable"}
    assert files.files == {"archive.zip":b"PK\x03\x00"}
    assert "stdout" not in result
    assert await attach("../outside") == {"error":"invalid_output_files"}
    assert len(commands) == 2


@pytest.mark.asyncio
async def test_interactive_preview_action_and_stream(server, monkeypatch):
    import shlex
    from uuid import uuid4
    from app import interactive_view, key_runner

    path = await session(server)
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        await db.run("INSERT OR REPLACE INTO runner_channels VALUES ('first','general',1)")
    response = await server.post(path + "/chat", headers=KEY, json={"message": "test-interactive-runner"})
    file, = response.json()["message"]["attachments"]
    assert file["preview"] == "interactive"
    url = file["url"]
    controls = (await server.get(url + "/controls", headers=KEY)).json()
    assert controls["actions"][0]["inputs"][0]["id"] == "n" and "python" not in controls["actions"][0]
    assert (await server.get(url + "/controls", headers=OTHER)).status_code == 404

    async def local_worker(owner, remote, stderr):
        assert owner == "first"
        command = shlex.split(remote.split(" && exec ", 1)[1])
        assert command[:4] == ["timeout", "-k", "2", "30"]
        return await asyncio.create_subprocess_exec(*command[4:], stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=stderr)
    monkeypatch.setattr(key_runner, "ssh_process", local_worker)
    args = {"inputs": {"n": "41"}, "request_id": str(uuid4())}
    invoke = url + "/actions/count"
    assert (await server.post(invoke, headers=KEY, json=args | {"inputs": {"unregistered": "1"}})).status_code == 422
    assert (await server.post(invoke, headers=OTHER, json=args)).status_code == 404
    assert (await server.post(invoke, headers=KEY, json=args)).json() == {"value": 42}
    assert (await server.post(invoke, headers=KEY, json=args)).status_code == 409
    assert (await server.post(url + "/live", headers=KEY)).status_code == 403
    async with db.tx():
        await db.run("UPDATE clients SET runner_external_network=1 WHERE owner_id='first'")

    jpeg = bytes.fromhex("ffd8ffe0ffd9")
    frames = b"--ffmpeg\r\nContent-type: image/jpeg\r\nContent-length: 6\r\n\r\n" + jpeg + b"\r\n"
    async def local_stream(owner, source):
        assert (owner, source) == ("first", "front")
        return await asyncio.create_subprocess_exec(sys.executable, "-c", "import sys; sys.stdout.buffer.write("
                                                    + repr(frames * 2) + ")", stdout=asyncio.subprocess.PIPE)
    monkeypatch.setattr(interactive_view, "start_stream", local_stream)
    live = await server.post(url + "/live", headers=KEY)
    assert live.status_code == 200 and live.content.splitlines() == [base64.b64encode(jpeg)] * 2
    async with db.tx():
        await db.run("UPDATE runner_channels SET connected=0 WHERE owner_id='first'")
    assert (await server.post(invoke, headers=KEY, json=args | {"request_id": str(uuid4())})).status_code == 403
    assert (await server.post(url + "/live", headers=KEY)).status_code == 403


def test_followup_plan_can_cite_recent_user_request():
    from app import chat_plan
    turn = {"turn_id": "retry", "input": json.dumps("다시해봐"), "plan_source_messages": ["최근 지출 내역도 표시해줘"]}
    task = {"service_id": "general", "intent": "answer", "source": "최근 지출 내역", "approach": "내역을 확인합니다.",
            "request": "내역을 표시해줘", "after": []}
    plan = {"execution_plan": "retry", "deliverables": ["내역"], "tasks": [task], "preview": "{{step:1}}"}
    assert chat_plan.parse(turn, json.dumps(plan))[0][0]["source"] == "최근 지출 내역"
    with pytest.raises(ValueError, match="quote the current user message"):
        chat_plan.parse({**turn, "plan_source_messages": []}, json.dumps(plan))


def test_codex_inventory_event_requires_empty_builtin_result():
    from app.backend import is_empty_resource_lookup
    item = {"type": "mcpToolCall", "server": "codex", "tool": "list_mcp_resources", "arguments": {},
            "result": {"content": [{"type": "text", "text": '{"resources":[]}'}]}}
    assert is_empty_resource_lookup(item, "item/completed")
    assert not is_empty_resource_lookup({**item, "tool": "read_mcp_resource"}, "item/completed")
    assert not is_empty_resource_lookup({**item, "server": "other"}, "item/started")
    item["result"]["content"][0]["text"] = '{"resources":[{"name":"other"}]}'
    assert not is_empty_resource_lookup(item, "item/completed")


@pytest.mark.asyncio
async def test_invalid_upload_card_has_static_companion_and_no_runner_actions(server):
    path = await session(server)
    reply = await server.post(path + "/chat", headers=KEY, json={"message": "test-invalid-upload-card"})
    card, page = reply.json()["message"]["attachments"]
    assert card["preview_unavailable"] and "preview" not in card
    assert page["preview"] == "ui"
    assert (await server.get(card["url"] + "/controls", headers=KEY)).status_code != 200
    frame = await server.get(page["url"] + "?preview=true", headers={**KEY, "sec-fetch-dest": "iframe"})
    assert frame.status_code == 200 and "<button>업로드</button>" in frame.text
    assert "sandbox allow-scripts;" in frame.headers["content-security-policy"]
    assert (await server.get(page["url"] + "?preview=true", headers=OTHER)).status_code == 404
    history = (await server.get(path + "/history", headers=KEY)).json()
    assert history["data"][-1]["message"]["attachments"] == [card, page]

    # A version-45 gateway stored this pair as downloads. Opening it should recover only the HTML.
    db = server.gateway.db
    async with db.tx():
        await db.run("DELETE FROM reply_views WHERE turn_id=?", (reply.json()["turn_id"],))
        await db.run("PRAGMA user_version=45")
    migrated = Store(db.path)
    await migrated.open()
    await migrated.close()
    history = (await server.get(path + "/history", headers=KEY)).json()
    assert history["data"][-1]["message"]["attachments"] == [card, page]


def test_runner_can_repair_invalid_preview_under_original_filename():
    from app.artifacts import ArtifactOutput
    output = ArtifactOutput()
    output.catalog = {}
    name = "expense.marui.json"
    valid = base64.b64encode(b'{"actions":[{"id":"upload","label":"Upload","python":"def run(args): return {}"}]}').decode()
    assert output.add_runner_file(name, "e30=")
    assert name in output.preview_errors
    assert output.add_runner_file(name, valid)
    assert not output.preview_errors and output.display[name] == "medium"
    assert not output.add_runner_file(name, "e30=")


@pytest.mark.asyncio
async def test_card_state_and_expense_workflow(server, monkeypatch):
    from ledger_runner import ledger_controller
    ledger_controller(monkeypatch)
    # This fixture starts before the test, so start and close the test transport here.
    runtime=server.gateway.db.tool_runtime
    await runtime.start()
    import shlex
    from uuid import uuid4
    from app import key_runner, skill_files, interactive_view
    from app.service_tools import BANK_DIRECTORY, bank_skill, Connector

    assert not interactive_view.parse(b'{"template":"shared_expense","html":"x"}')
    assert not interactive_view.parse(b'{"inline":true,"html":"x"}')
    path = await session(server)
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        await db.run("INSERT OR REPLACE INTO runner_channels VALUES ('first','general',1)")
        if (BANK_DIRECTORY / "SKILL.md").is_file():
            await skill_files.save(db, "first", 1, [bank_skill()])
    if (BANK_DIRECTORY / "SKILL.md").is_file():
        response = await server.post("/v1/managed-services", headers=KEY, json={
            "service_id":"household-ledger","model":"test","ubuntu_runner":True,
            "skill_ids":["google-sheet-bank-account"],"mcp_connection_ref":"mcpconn_card_test"})
        assert response.status_code == 201, response.text
    reply = await server.post(path+"/chat",headers=KEY,json={"message":"test-interactive-runner"})
    url = reply.json()["message"]["attachments"][0]["url"]
    turn = reply.json()["turn_id"]
    async def worker(owner, remote, stderr):
        assert owner == "first"
        command = shlex.split(remote.split(" && exec ", 1)[1])
        return await asyncio.create_subprocess_exec(*command[4:], stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=stderr)
    monkeypatch.setattr(key_runner, "ssh_process", worker)
    async with db.tx():
        await db.run("UPDATE reply_artifacts SET data=CAST(json_set(data,'$.inline',json('true')) AS BLOB) WHERE turn_id=?", (turn,))
    frame = await server.get(url+"?preview=true", headers={**KEY,"sec-fetch-dest":"iframe"})
    assert "window.marui" in frame.text
    payload = {"revision":0,"state":{"count":42}}
    assert (await server.put(url+"/state",headers=OTHER,json=payload)).status_code == 404
    assert (await server.put(url+"/state",headers=KEY,json=payload)).status_code == 200
    assert (await server.put(url+"/state",headers=KEY,json=payload)).status_code == 409
    assert (await server.get(url+"/state",headers=KEY)).json()["state"] == payload["state"]
    arg = {"inputs":{"n":"41"},"request_id":str(uuid4())}
    for _ in range(2):
        assert (await server.post(url+"/actions/count",headers=KEY,json=arg)).json() == {"value":42}
    async with db.tx():
        await db.run("DELETE FROM card_state WHERE turn_id=?", (turn,))
        await db.run("UPDATE reply_artifacts SET data=? WHERE turn_id=?", (b'{"template":"shared_expense"}',turn))
    assert (await server.put(url+"/state",headers=KEY,json=payload)).status_code == 422
    history = await server.get(path+"/history",headers=KEY)
    assert history.json()["data"][-1]["message"]["attachments"][0]["template"] == "shared_expense"
    if not (BANK_DIRECTORY / "SKILL.md").is_file():
        denied = await server.post(url+"/expense/refresh", headers=KEY,
                                   json={"inputs":{"date":"2026-12-15"}, "request_id":str(uuid4())})
        assert denied.status_code == 409
        return
    writes = []
    class Sheets:
        async def call_tool(self,owner,ref,tool,args):
            assert owner=="first" and ref=="mcpconn_card_test"
            if tool=="sheets_list_spreadsheets":
                return {"spreadsheet_ids":["testdoc","otherdoc"]}
            if tool=="sheets_batch_update":
                writes.append(args["updates"][0]["values"][0])
                return {}
            assert tool=="sheets_read_range"
            if args["spreadsheet_id"] == "otherdoc":
                return {"values":[]}
            rows = [[] for _ in range(24)]
            rows[1] = [""]*8+["2026-11-21 ~ 2026-12-20"]
            rows[23] = [""]*4+["결제수단","정산상태"]
            return {"values":{"A1:M144":rows+writes,"A3:K6":[["=SUM(D25:D124)"]],
                              "A25:G25":writes,"A2:I124":rows[1:]+writes}[args["range"].split("!")[1]]}
    server.gateway.connectors["google-sheets"] = Connector(Sheets(),frozenset({
        "sheets_read_range","sheets_list_spreadsheets","sheets_batch_update"}))
    async def send(op,inputs,request_id=None,headers=KEY,status=200):
        r = await server.post(url+"/expense/"+op,headers=headers,json={"inputs":inputs,"request_id":request_id or str(uuid4())})
        assert r.status_code==status, r.text
        return r.json()
    # A terminal service step can contribute only the trusted template to an expired
    # general conversation, even when the service did not register a preview.
    async with db.tx():
        await db.run("DELETE FROM reply_views WHERE turn_id=?", (turn,))
        await db.run("UPDATE sessions SET status='expired' WHERE session_id=?", (path.split("/")[-1],))
    history = await server.get(path+"/history",headers=KEY)
    assert history.json()["data"][-1]["message"]["attachments"][0]["template"] == "shared_expense"
    day = {"date":"2026-12-15"}
    await send("refresh",day,headers=OTHER,status=404)
    refreshed = await send("refresh",day)
    assert refreshed["summary"]["total"] == 0
    assert "생활비통장" in refreshed["payment_methods"]
    data = dict(day,item="테스트",amount="4100",category="공동 식비",spreadsheet="testdoc")
    result = await send("prepare",data)
    draft = result["draft"]
    assert not writes
    await send("confirm",{"draft_id":"wrong","version":"1"},status=409)
    request = str(uuid4())
    confirm = {"draft_id":draft["draft_id"],"version":"1"}
    for _ in range(2):
        assert (await send("confirm",confirm,request))["receipt"]["range"]=="12월!A25:G25"
    assert len(writes)==1
    assert (await send("refresh",day))["summary"]["total"] == 4100
    assert (await server.get(url+"/state",headers=KEY)).json()["state"]["receipt"]["entry"]["amount"]==4100
    async with db.tx():
        await db.run("UPDATE managed_services SET enabled=0 WHERE owner_id='first'")
    await send("prepare",data,status=409)


@pytest.mark.asyncio
async def test_v46_skill_catalog_upgrade_is_atomic_and_owner_scoped(tmp_path, monkeypatch):
    import sqlite3
    from app import skill_files
    from app.service_tools import BANK_SKILL_ID
    db = Store(tmp_path)
    await db.open()
    original = sample_skill() | {"id": BANK_SKILL_ID, "content": "# private\r\n"}
    profile = tmp_path / "profiles.json"
    profile.write_text(json.dumps({digest("first"): {"payment_methods": ["A"]}}))
    monkeypatch.setenv("LEGACY_LEDGER_PROFILES_FILE", str(profile))
    folder = skill_files.snapshot_root(db, "first") / "packages-test"
    package = folder / original["id"]
    (package / "scripts").mkdir(parents=True)
    (folder / "catalog.json").write_text(json.dumps([{
        "id": original["id"], "name": original["name"], "files": [f["path"] for f in original["files"]]
    }]))
    (package / "SKILL.md").write_bytes(original["content"].encode())
    async with db.tx():
        for owner in ("first", "second"):
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES (?,?,'user',0)",
                         (owner, digest(owner)))
        await db.run("DROP TABLE skill_catalogs")
        await db.run("CREATE TABLE skill_catalogs(owner_id TEXT PRIMARY KEY,folder TEXT,revision INTEGER)")
        await db.run("INSERT INTO skill_catalogs VALUES ('first','packages-test',27)")
        await db.run("PRAGMA user_version=46")
    await db.close()
    with pytest.raises(FileNotFoundError):
        await db.open()
    with sqlite3.connect(tmp_path / "gateway.sqlite3") as old:
        assert old.execute("PRAGMA user_version").fetchone()[0] == 46
        assert old.execute("SELECT folder FROM skill_catalogs").fetchone()[0] == folder.name
    old.close()
    for f in original["files"]:
        (package / f["path"]).write_bytes(f["content"].encode())
    await db.open()
    try:
        from app.skill_format import normalize
        normalize(original)
        assert await skill_files.load(db, "first") == {"revision": 27, "skills": [original]}
        assert await skill_files.ledger_profile(db, "first") == {"payment_methods": ["A"]}
        profile.unlink()
        async with db.tx():
            await skill_files.save(db, "first", 28, [original])
            await skill_files.save(db, "second", 1, [])
    finally:
        await db.close()
    folder.rename(folder.with_name("offline"))
    await db.open()
    try:
        assert await skill_files.load(db, "first") == {"revision": 28, "skills": [original]}
        assert await skill_files.load(db, "second") == {"revision": 1, "skills": []}
        assert await skill_files.ledger_profile(db, "first") == {"payment_methods": ["A"]}
        assert await skill_files.ledger_profile(db, "second") == {}
        async with db.tx():
            await skill_files.save(db, "first", 29, [])
            assert await skill_files.ledger_profile(db, "first") == {}
            await db.run("DELETE FROM clients WHERE owner_id='first'")
        assert await skill_files.stored_json(db, "first") is None
        assert await skill_files.stored_json(db, "second") == "[]"
    finally:
        await db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("direct", [True, False])
async def test_gateway_browser_transport(tmp_path, monkeypatch, direct):
    if direct:
        monkeypatch.setenv("GATEWAY_DIRECT_HTTP", "1")
    else:
        monkeypatch.delenv("GATEWAY_DIRECT_HTTP", raising=False)
    db = Store(tmp_path / "transport")
    app = create_app(store=db)
    host = "192.0.2.10:8000"
    origin = ("http://" if direct else "https://") + host
    wrong = ("https://" if direct else "http://") + host
    async with app.router.lifespan_context(app):
        await set_password(db, "test-pw-10")
        async with db.tx():
            await db.run("INSERT INTO clients (owner_id,token_hash,role,enabled,created_at) VALUES ('first',?,'operator',1,0)", (digest("first"),))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=origin) as client:
            for path in ("/marui", "/keys", "/health"):
                assert (await client.get(path)).status_code == 200
            for kind, name, headers, payload in (
                ("admin", "llm-admin-http" if direct else COOKIE, {}, {"password": "test-pw-10"}),
                ("browser", "llm-chat-http" if direct else CHAT_COOKIE, KEY, None),
            ):
                url = f"/v1/{kind}/login"
                for other in (wrong, origin + "1", "null"):
                    assert (await client.post(url, headers=headers | {"Origin": other}, json=payload)).status_code == 403
                result = await client.post(url, headers=headers | {"Origin": origin}, json=payload)
                assert result.status_code == 200, result.text
                cookie = result.headers["set-cookie"]
                assert name in client.cookies and ("Secure" in cookie) == (not direct)
                assert "HttpOnly" in cookie and "SameSite=strict" in cookie
                if kind == "admin":
                    assert (await client.get("/v1/admin/keys")).status_code == 200
                else:
                    assert (await client.get("/v1/sessions", headers={"X-Chat-Client": "web"})).status_code == 200
                assert (await client.post(f"/v1/{kind}/logout", headers={"Origin": origin})).status_code == 200
                assert name not in client.cookies


@pytest.mark.asyncio
@pytest.mark.parametrize("conflict", [False, True])
async def test_preselected_correction_receipt_and_replay(server, monkeypatch, conflict):
    from app import schedules

    store = server.gateway.db.general_context
    store.remember("first", "MEMORY", "침실 조명 이름은 별빛등이다.")
    if conflict:
        store.remember("first", "MEMORY", "침실 조명 이름은 은하등이다.")
    path = await session(server)
    async def select(*args, **kwargs):
        return '{"action":"none","topics":["MEMORY.md"]}'
    monkeypatch.setattr(schedules.instant, "auxiliary", select)
    headers = KEY | {"Idempotency-Key": "select-correction-1"}
    async def send():
        return (await server.post(path + "/chat", headers=headers, json={"message": "침실 조명 이름은 은하등이다."})).json()
    first = await send()
    assert (await send())["turn_id"] == first["turn_id"]
    if conflict:
        assert "duplicate_document_segment" in first["message"]["content"]
    else:
        assert first["notices"] == ["general_instruction_remembered"]
    assert store.read_topics("first")[0]["entries"] == (["침실 조명 이름은 별빛등이다.", "침실 조명 이름은 은하등이다."] if conflict else ["침실 조명 이름은 은하등이다."])


@pytest.mark.asyncio
async def test_new_key_has_private_documents_before_first_session(server):
    from app.general_context import KNOWLEDGE_DOCUMENTS, document_fits
    from app.general_instructions import MEMORY_DISABLED
    from app.service import general_base_messages

    db = server.gateway.db
    context = db.general_context
    context.write_instructions("first", "발급자 전용 지침")
    context.remember("first", "MEMORY", "발급자 전용 기억")
    form = {"purpose": "신규 테스트", "access": "codex", "default_instructions": None}
    response = await server.post("/v1/admin/keys", headers=KEY, json=form)
    assert response.status_code == 201
    key = response.json()
    owner = key["owner_id"]
    scope = context.scope(owner)
    # Check disk before any settings endpoint or conversation can lazily create files.
    assert {p.relative_to(scope).as_posix() for p in scope.rglob("*") if p.is_file()} == {*KNOWLEDGE_DOCUMENTS, ".initialized"}
    assert not list((scope / "memory").iterdir())
    instructions = context.instructions(owner)
    assert instructions == key["default_instructions"] and document_fits("AGENTS.md", instructions)
    assert not MEMORY_DISABLED.search(instructions)
    from app.general_context import KEY_DEFAULTS, INSTRUCTION_DOCUMENTS
    assert instructions == (KEY_DEFAULTS / "AGENTS.md").read_text()
    assert len(INSTRUCTION_DOCUMENTS) == 8
    for path in INSTRUCTION_DOCUMENTS:
        assert (scope / path).read_bytes() == (KEY_DEFAULTS / path).read_bytes()
    headers = {"Authorization": "Bearer " + key["token"]}
    paths = (await server.get("/v1/settings/memory/documents", headers=headers)).json()["paths"]
    assert set(paths) == {*KNOWLEDGE_DOCUMENTS, "instructions/", "knowledge/", "memory/"}
    for instant in (True, False):
        turn = dict(owner_id=owner, input=json.dumps("확인"), instant=instant, session_id="synthetic", ordinal=1)
        current, index, *_ = await server.gateway.general_context_for_turn(turn, use_tools=True)
        prompt = "".join(general_base_messages(current, index, use_tools=True, **turn["document_context"]).values())
        assert "발급자 전용" not in prompt and prompt.count(json.dumps(instructions, ensure_ascii=False)) == 1
        assert set(turn["document_context"]["documents"]) == {"USER.md", "SOUL.md", "IDENTITY.md"}
    async with db.tx():
        await rotate(db, owner)
    assert instructions == context.instructions(owner)


@pytest.mark.asyncio
@pytest.mark.parametrize("instructions", [None, "직접 작성한 지침", ""])
async def test_new_key_personal_instructions_include_shared_rules(server, instructions):
    response = await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "사용자 지정", "access": "both", **({} if instructions is None else {"default_instructions": instructions})})
    assert response.status_code == 201
    context = server.gateway.db.general_context
    owner = response.json()["owner_id"]
    from app.general_context import ENGLISH_SHARED_RULES, KEY_DEFAULTS, INSTRUCTION_DOCUMENTS
    expected = (KEY_DEFAULTS / "AGENTS.md").read_text() if instructions is None else seed_custom_instructions(instructions)
    assert context.instructions(owner) == response.json()["default_instructions"] == expected
    for path in INSTRUCTION_DOCUMENTS:
        assert context.markdown(owner, path) == (KEY_DEFAULTS / path).read_text()
    assert not (context.scope(owner) / "MEMORY.md").exists() and not context.topics(owner)
    headers = {"Authorization": "Bearer " + response.json()["token"]}
    stored = (await server.get("/v1/settings/memory/documents/AGENTS.md", headers=headers)).json()["content"]
    assert stored == expected
    if instructions:
        assert stored.startswith(instructions)
    import re
    assert not re.search(r"[가-힣]", stored.removeprefix(instructions or ""))
    from app import context_guides, markdown_edit, service_documents
    from app.service import general_base_messages
    for instant in (True, False):
        turn = dict(owner_id=owner, input=json.dumps("확인"), instant=instant, session_id="synthetic", ordinal=1)
        current, index, *_ = await server.gateway.general_context_for_turn(turn, use_tools=True)
        core = context_guides.prepare(turn, current, [markdown_edit.SPEC])
        prompt = "".join(general_base_messages(
            core, index + turn["_guide_index"], use_tools=True, **turn["document_context"]
        ).values())
        guide = context_guides.read(turn, dict(action="guide", scope="shared", paths=["web-search"]))
        plan_review = guide["guides"]["web-search"]
        assert "search_routes" in plan_review and "search_routes" not in core
        assert all((core + "\n" + plan_review).splitlines().count(rule) == 1 for rule in ENGLISH_SHARED_RULES)
        if instructions:
            assert core.startswith(instructions)
        assert "instructions/scheduling.md" in prompt and "instructions/notifications.md" in prompt
        paths = ["instructions/scheduling.md", "instructions/notifications.md"]
        results = service_documents.read_many(
            context.scope(owner), turn, dict(action="read_many", scope="shared", paths=paths), None
        )
        assert not results["errors"] and not results["missing"]
        assert [item["path"] for item in results["files"]] == paths
        assert "tool.review" in results["files"][0]["content"]
        assert "notify=true" in results["files"][1]["content"]
    async with server.gateway.db.tx():
        await rotate(server.gateway.db, owner)
    assert context.instructions(owner) == stored


@pytest.mark.asyncio
async def test_key_seed_rollback_and_existing_scope_protection(server, monkeypatch):
    from app.keys import issue
    db = server.gateway.db
    context = db.general_context
    monkeypatch.setattr("app.keys.uid", lambda _: "fresh")
    monkeypatch.setattr(db, "runner_capacity", 2**30, raising=False)
    rejected = await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "검증 실패", "access": "codex", "runner_ram_gib": 2})
    assert rejected.status_code == 422 and not context.scope("fresh").exists()
    with monkeypatch.context() as patch:
        def fail_index(owner):
            raise OSError("index unavailable")
        patch.setattr(context, "ensure_documents", fail_index)
        with pytest.raises(OSError, match="index unavailable"):
            async with db.tx():
                await issue(db, "쓰기 실패")
    assert not context.scope("fresh").exists()
    context.write_instructions("fresh", "기존 파일")
    with pytest.raises(FileExistsError):
        async with db.tx():
            await issue(db, "충돌")
    assert context.instructions("fresh") == "기존 파일"
    assert not await db.one("SELECT 1 FROM clients WHERE owner_id='fresh'")


def test_app_delegation_removed_from_defaults_and_runtime(tmp_path):
    from app import chat_plan, schedules, schedule_contract
    from app.general_context import GeneralContextStore
    from app.routing_skill import INSTALL_POLICY
    from app.service import SERVICE_EXECUTION_CONTEXT
    current, = [line for line in SHARED_RULES if "사용자가 미래 작업을 맡기면" in line]
    prior = current.replace("연결 도구나 Gateway", "마루이 앱 예약은 모든 동작·시각을 한 요청으로 전달하고 앱에서 필요한 루틴과 시각을 모두 등록·확인한다. 연결 도구나 Gateway")
    context = GeneralContextStore(tmp_path)
    prefix = "개인 문구\n\n" + SHARED_HEADING + "\n\n"
    for original in (prior, current):
        context.write_instructions("owner", prefix + original)
        for _ in range(2):
            context.add_instruction_rules("owner", [current])
            assert context.instructions("owner") == prefix + current
    prompts = [schedules.INSTRUCTIONS, SERVICE_EXECUTION_CONTEXT, str(schedule_contract.SPEC),
               str(INSTALL_POLICY.intents), *SHARED_RULES]
    for plan in (True, False):
        prompts.append(chat_plan.guidance({"turn_id": "demo", "plan_mode": plan}))
    for hint in ("마루이 앱 예약", "집 안 기기", "marui/relay", "Marui Home", "marui_schedule",
                 "app schedules", "separate routines"):
        assert all(hint not in prompt for prompt in prompts)


def test_schedule_notification_default_upgrade(tmp_path):
    from app.general_context import GeneralContextStore
    old = '- 일반·Instant에서 작업 종류와 관계없이 사용자가 요청한 완료 알림은 실제 결과를 확인한 뒤 send_notification(title, body)으로 한 번만 보낸다. 백그라운드 작업은 같은 턴에 받은 job_id를 after_job_id에 넣고 완료를 단정하지 않는다. waiting_for_job은 대기 등록, automatic_job_alert는 기존 종료 알림 경로 사용을 뜻한다. 새 예약은 현재 요청 또는 적용되는 명시적 사용자 선호로 알림 여부가 정해져야 한다. 미정이면 저장 전에 휴대폰 알림을 받을지 묻고 답을 기다린다. schedule_tools.create의 각 specs에 notify를 true 또는 false로 지정하고 저장 결과를 확인한다. 지연 확인은 같은 예약의 tool.review에 follow_after_seconds(초), max_steps=1, allow_search=false, 승인 범위 안의 조회 steps 한 건을 넣고 명령을 반복하지 않는다. 최종 결과만 한 번 알린다. 알림을 선택한 AI 예약은 완료 전에 send_notification으로 문구를 지정할 수 있으며 staged는 문구 저장만 뜻한다. 등록·실행·수신을 구분한다. 별도 승인 없이 같은 키의 Android 앱으로 전달하며 AI 직접 알림, 세션 푸시와 방해 금지를 지킨다. 차단·실패는 이유를 알리고 중복 실행하지 않는다.'
    rule, = [line for line in SHARED_RULES if "모든 새 예약은 결과 알림" in line]
    context = GeneralContextStore(tmp_path)
    original = "개인 규칙\n" + old + " 내 문구"
    context.write_instructions("owner", original + "\n" + old)
    for _ in range(2):
        context.add_instruction_rules("owner", [rule])
        stored = context.instructions("owner")
        assert stored.startswith(original)
        assert old not in stored.splitlines()
        assert stored.count(rule)==1


def test_schedule_default_upgrade_preserves_personal_text(tmp_path):
    from app.general_context import GeneralContextStore
    context = GeneralContextStore(tmp_path)
    prior = '- 일반·Instant에서 예약한 AI·서비스 작업은 원래 대화와 실행 주체의 지침, 허용된 도구와 승인 범위를 따른다. 확인된 결과나 실패 사유만 본문으로 답한다. 채팅이 Instant에 ‘예약 실행’ 카드와 ‘대화창으로 이동’ 버튼을 표시한다. 제목·버튼을 본문에 만들거나 결과를 다시 보내지 않는다. 단순 알림과 서비스 채널은 해당 대화에서, 도구 직접 실행은 허용된 수신처에서 확인한다. 승인과 실행을 구분하고 결과가 불확실하면 다시 실행하지 않는다.'
    personal = prior + " 개인 설정"
    current, = [line for line in SHARED_RULES if "모든 예약 결과" in line]
    context.write_instructions("owner", prior + "\n" + personal)
    for _ in range(2):
        context.add_instruction_rules("owner", [current])
        lines = context.instructions("owner").splitlines()
        assert prior not in lines and lines.count(personal) == lines.count(current) == 1


@pytest.mark.asyncio
async def test_shared_rules_upgrade_existing_owners_once(tmp_path):
    db = Store(tmp_path)
    originals = {"a": "나만의 문장  \n\n" + SHARED_RULES[0], "b": "", "c": None,
                 "d": "개인 지침\n\n" + SHARED_HEADING + "\n\n" + SHARED_RULES[-1]}
    await db.open()
    try:
        async with db.tx():
            for owner, original in originals.items():
                await db.run("INSERT INTO clients(owner_id,token_hash,role,enabled,created_at) VALUES (?,?,?,?,0)",
                             (owner, digest(owner), "user", int(owner != "d")))
                if original is not None:
                    db.general_context.write_instructions(owner, original)
        db.general_context.write_markdown("a", "USER.md", "나의 프로필")
    finally:
        await db.close()
    await db.open()
    try:
        for owner, original in originals.items():
            content = db.general_context.document_view(owner, "AGENTS.md")["content"]
            assert content.startswith(original or "")
            assert content.count(SHARED_HEADING) == 1
            assert all(content.count(line) == 1 for line in SHARED_RULES)
        assert db.general_context.markdown("a", "USER.md") == "나의 프로필"
        db.general_context.write_instructions("b", "적용 후 편집")
        db.general_context.write_instructions("c", "")
    finally:
        await db.close()
    await db.open()
    try:
        assert db.general_context.instructions("b") == "적용 후 편집"
        assert db.general_context.instructions("c") == ""
        from app import memory_language
        from app.general_context import MEMORY_SEARCH_RULE, MEMORY_TOOL_ORDER_RULE, MEMORY_SECTION_RULE
        prior = merge_shared_rules(originals["a"], (memory_language.RULE,), heading="## Memory save language")
        from app.general_context import MOBILE_RULE, MOBILE_SCHEDULE_RULE
        prior = merge_shared_rules(prior, (MOBILE_RULE,), heading="## Smartphone privacy")
        prior = merge_shared_rules(prior, (MOBILE_SCHEDULE_RULE,), heading="## Smartphone privacy")
        prior = merge_shared_rules(prior, (MEMORY_SEARCH_RULE,), heading="## Memory retrieval")
        prior = merge_shared_rules(prior, (MEMORY_TOOL_ORDER_RULE,), heading="## Memory retrieval")
        prior = merge_shared_rules(prior, (MEMORY_SECTION_RULE,), heading="## Memory retrieval")
        from app.general_context import THREAD_RULE
        prior = merge_shared_rules(prior, (THREAD_RULE,), heading="## Scope and authority")
        assert db.general_context.instructions("a") == merge_shared_rules(prior)
        # Subsequent releases add only new rules and respect an earlier manual removal.
        from app.general_context import SHARED_REVISIONS
        first_revision = next(iter(SHARED_REVISIONS))
        async with db.tx():
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id='b' AND revision=?", (first_revision,))
            await db.apply_shared_instructions("b")
        assert db.general_context.instructions("b") == "적용 후 편집\n\n" + SHARED_HEADING + "\n\n" + SHARED_RULES[0]
        async with db.tx():
            await db.run("DELETE FROM clients WHERE owner_id='d'")
        assert not await db.one("SELECT 1 FROM key_instruction_updates WHERE owner_id='d'")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_full_personal_instruction_budget_and_shared_rules(server):
    from app import markdown_edit
    from app.service import general_base_messages

    personal = "가" * 20000
    key = await server.post("/v1/admin/keys", headers=KEY, json={
        "purpose": "최대 길이", "access": "codex", "default_instructions": personal})
    assert key.status_code == 201
    headers = {"Authorization": "Bearer " + key.json()["token"]}
    path = "/v1/settings/memory/documents/AGENTS.md"
    doc = (await server.get(path, headers=headers)).json()
    assert doc["content"] == seed_custom_instructions(personal)
    assert "max_length" not in doc and "instruction_limit" not in key.json()
    assert "maxLength" not in markdown_edit.SPEC["inputSchema"]["properties"]["content"]
    owner = key.json()["owner_id"]
    context = server.gateway.db.general_context
    context.validate_model_document("AGENTS.md", doc["content"], doc["content"])
    for instant in (False, True):
        turn = dict(owner_id=owner, input=json.dumps("확인"), instant=instant, session_id="synthetic", ordinal=1)
        current, index, *_ = await server.gateway.general_context_for_turn(turn, use_tools=True)
        messages = general_base_messages(current, index, use_tools=True, **turn["document_context"])
        assert json.dumps(doc["content"], ensure_ascii=False) in "".join(messages.values())
    sibling = path.replace("AGENTS.md", "USER.md")
    revision = (await server.get(sibling, headers=headers)).json()["revision"]
    assert (await server.put(sibling, headers=headers, json={
        "expected_revision": revision, "content": "가" * 20000})).status_code == 200
    async with server.gateway.db.tx():
        await rotate(server.gateway.db, owner)
    assert context.instructions(owner) == doc["content"]


def test_shared_rules_respect_personal_sections():
    original = "개인 설정\n\n" + SHARED_HEADING + "\n\n" + SHARED_RULES[1] + "\n\n## 응답 형식\n\n- 간단히"
    updated = merge_shared_rules(original)
    assert updated.endswith("## 응답 형식\n\n- 간단히")
    assert all(updated.count(rule) == 1 for rule in SHARED_RULES)
    assert merge_shared_rules(updated) == updated

@pytest.mark.asyncio
async def test_large_chat_uploads(server):
    import io
    import zipfile
    from app import chat_uploads
    path = await session(server)
    limit = 10 * 1024**2
    data = b"x" * (limit - 6) + b"END-10"
    item = {"kind": "text", "name": "big.txt", "data": base64.b64encode(data).decode()}
    body = {"message": 'chat-upload:{"offset":10485754}', "attachments": [item] * 4}
    browser = {"Origin":"https://test", "X-Chat-Client":"web"}
    login = await server.post("https://test/v1/browser/login", headers=KEY | browser)
    assert login.status_code == 200
    response = await server.post("https://test"+path+"/chat", headers=browser, json=body)
    assert response.status_code == 200, response.text[:200]
    assert json.loads(response.json()["message"]["content"])["text"] == "END-10"
    tid = response.json()["turn_id"]
    db = server.gateway.db
    async with db.lock:
        info = await db.one("SELECT count(*) n,sum(length(data)) size FROM chat_uploads WHERE turn_id=?", (tid,))
        assert info == {"n": 4, "size": limit * 4}
        entry = await db.one("SELECT input FROM turns WHERE turn_id=?", (tid,))
        assert len(entry["input"]) < 16000
        uid = json.loads(entry["input"])["attachments"][0]["upload_id"]
    history = (await server.get(path+"/history", headers=KEY)).json()
    assert uid not in str(history) and "END-10" not in str(history["data"][0]["input"])
    other = await session(server)
    r = await server.post(other+"/chat", headers=KEY, json={"message": "hi"})
    otherturn = dict(session_id=other.split("/")[-1], owner_id="first", turn_id=r.json()["turn_id"])
    assert (await chat_uploads.read(db, otherturn, {"upload_id":uid}))["error"] == "attachment_unavailable"
    bad = dict(item, data=base64.b64encode(b"x"*(chat_uploads.FILE_LIMIT+1)).decode())
    r = await server.post(path+"/chat", headers=KEY, json={"message":"bad", "attachments":[bad]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "chat_file_too_large"
    assert (await server.post(path+"/chat", json={"message":"bad", "attachments":[item]})).status_code == 401
    instant = "/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("src/검사.py", "a"*40000+"여기서 읽기")
        z.writestr("binary.bin", b"\x00\xff")
    archive = {"kind":"zip","name":"code.ZIP","data":base64.b64encode(buffer.getvalue()).decode()}
    r = await server.post(instant+"/chat", headers=KEY, json={
        "message": 'chat-upload:{"member":0,"query":"여기서"}', "attachments":[archive]})
    assert r.status_code == 200, r.text[:200]
    assert json.loads(r.json()["message"]["content"])["text"].endswith("여기서 읽기")
    assert chat_uploads.read_data("zip",buffer.getvalue(),0,1,None)["error"] == "not_utf8_text"
    assert chat_uploads.read_data("zip",buffer.getvalue(),0,None,None)["count"] == 2
    for name,code in [("../bad","chat_zip_unsafe"), ("x","chat_zip_invalid")]:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr(name, "abcde")
        raw = buf.getvalue()
        if name == "x":
            raw=raw.replace(b"abcde",b"edcba")
        r=await server.post(path+"/chat",headers=KEY,json={"message":"bad","attachments":[
            dict(archive,data=base64.b64encode(raw).decode())]})
        assert r.status_code == 422 and r.json()["error"]["code"] == code


@pytest.mark.asyncio
async def test_key_tool_runner_root(server):
    from app import tool_controller as tc
    admin = "/v1/admin/keys"
    form = {"purpose":"runner permissions", "access":"codex"}
    key = (await server.post(admin, headers=KEY, json=form)).json()
    assert key["tool_runner_root"] is False
    path = admin + "/" + key["owner_id"]
    for value in (True,False):
        r = await server.patch(path,headers=KEY,json=form | {"tool_runner_root":value})
        assert r.status_code == 200 and r.json()["tool_runner_root"] is value
        assert (await server.patch(path,headers=OTHER,json=form | {"tool_runner_root":True})).status_code == 403
    flags=tc.limits("job","demo",guest_root=True)
    assert "--read-only" not in flags and "no-new-privileges" in flags and "none" in flags
    assert not set(flags).intersection({"--privileged","SYS_ADMIN","NET_ADMIN","NET_RAW","-v","--publish"})
    assert "--read-only" in tc.limits("job","demo")

def test_chat_zip_boundaries():
    import io
    import zipfile
    from app import chat_uploads as up
    from app.attachments import Attachment
    def stored(data):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("sample.txt",data)
        return buf.getvalue()
    n=up.FILE_LIMIT-len(stored(b""))
    raw=stored(b"x"*n)
    assert len(raw)==up.FILE_LIMIT
    def archive(content):
        return Attachment(kind="zip",name="exact.zip",data=base64.b64encode(content).decode())
    files, payload = up.prepare([archive(raw)])
    assert files[0]["entries"][0]["bytes"]==n and payload[0][2]==raw
    with pytest.raises(up.UploadError,match="chat_file_too_large"):
        up.prepare([archive(stored(b"x"*(n+1)))])
    unsafe=io.BytesIO()
    with zipfile.ZipFile(unsafe,"w",zipfile.ZIP_DEFLATED) as z:
        for i in range(up.UNPACKED_LIMIT//1024**2+1):
            z.writestr(str(i),b"x"*1024**2)
    with pytest.raises(up.UploadError,match="chat_zip_limit"):
        up.zip_summary(unsafe.getvalue())
    with pytest.raises(up.UploadError, match="chat_text_invalid"):
        up.prepare([Attachment(kind="text",name="bad.txt",data="////")])


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_session_attachment_recall(server, instant):
    import io
    import zipfile
    from app import chat_uploads
    db = server.gateway.db
    path = ("/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
            if instant else await session(server))
    async def chat(message, **extra):
        r = await server.post(path + "/chat", headers=KEY, json=dict(message=message, **extra))
        assert r.is_success, r.text[:200]
        return r.json()

    async def lookup(operation, **args):
        reply = await chat("recall-file:" + json.dumps({"tool":operation, "arguments":args}))
        return json.loads(reply["message"]["content"])

    original = await chat("test-download", attachments=[dict(kind="text",name="note.txt",text="원본")])
    tid = original["turn_id"]
    session_id = path.split("/")[-1]
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("scripts/cam.py", "x"*12000+"완료")
        z.writestr("data.bin", b"\xff")
    async with db.tx():
        for i in range(1, 21):
            await db.run("INSERT INTO reply_artifacts VALUES (?,?,?,?)", (tid,i,"cam.zip",stream.getvalue()))
        await db.run("INSERT INTO reply_artifacts VALUES (?,?,?,?)", (tid,21,"bad.zip",b"bad"))
    page = await lookup("search", query="CAM.zip", role="assistant")
    assert page["next_offset"] == 16
    more = await lookup("list", query="cam.zip", offset=16)
    assert len({f["ref"] for f in page["files"] + more["files"]}) == 20
    ref = more["files"][0]["ref"]
    assert (await lookup("read", ref=ref))["entries"][0]["name"] == "scripts/cam.py"
    assert (await lookup("read", ref=ref, member=0))["next_offset"] == 12000
    assert (await lookup("read", ref=ref, member=0, offset=12000))["text"] == "완료"
    assert (await lookup("read", ref=tid+"/0"))["text"].startswith("name,count")
    user, = (await lookup("list", role="user"))["files"]
    assert (await lookup("read", ref=user["ref"]))["text"] == "원본"
    turn = dict(session_id=session_id, owner_id="first", turn_id=(await chat("hi"))["turn_id"])
    async def read(**args):
        return await chat_uploads.read(db,turn,dict({"ref":ref},**args))
    assert (await read(member=1))["error"] == "not_utf8_text"
    assert (await read(ref=tid+"/21"))["error"] == "chat_zip_invalid"
    assert (await read(upload_id="x"*32))["error"] == "invalid_attachment_arguments"
    assert (await read(member=-1))["error"] == "invalid_attachment_arguments"
    other = await session(server)
    t = (await server.post(other+"/chat", headers=KEY, json={"message":"hi"})).json()
    for invalid in [dict(turn, owner_id="second"), dict(turn, automation_kind="test"),
                    dict(turn, session_id=other.split("/")[-1], turn_id=t["turn_id"])]:
        assert (await chat_uploads.read(db,invalid,{"ref":ref}))["error"] == "attachment_unavailable"
    async with db.tx():
        await db.run("""UPDATE sessions SET context_start=(SELECT ordinal FROM turns WHERE turn_id=?),
                     context_summary='compressed' WHERE session_id=?""", (turn["turn_id"],session_id))
    assert (await read())["count"] == 2
    async with db.tx():
        await db.run("INSERT INTO document_resets VALUES (?)",(turn["turn_id"],))
    assert (await read())["error"] == "attachment_unavailable"
    assert not (await chat_uploads.read(db,turn,{},"list"))["files"]


def test_generated_attachment_safety():
    import io
    import zipfile
    from app import chat_uploads
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("../outside.py", "test")
    for name, raw, expected in [
        ("test.ZIP", data.getvalue(), "chat_zip_unsafe"),
        ("large.zip", b"x" * (chat_uploads.FILE_LIMIT+1), "chat_file_too_large"),
        ("bad.zip", b"PK\x01\x02" * (chat_uploads.ENTRY_LIMIT+1), "chat_zip_limit"),
        ("binary", b"a\x00b", "not_utf8_text"),
    ]:
        assert chat_uploads.read_page({"name":name,"data":raw}, {}) == {"error":expected}


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["unknown-item", "unknown-no-end", "invalid-sleep"])
async def test_unsupported_item_isolated_during_sleep(server, monkeypatch, bad):
    monkeypatch.setattr("app.service.INTERRUPT_GRACE", 0.3)
    a,b = await session(server), await session(server)
    async def chat(path, text, **options):
        return await server.post(path+"/chat", headers=KEY, json={"message":text, **options})
    assert (await chat(a,"sleep-display")).is_success
    held = await chat(b,"sleep-hold", **{"async":True})
    waiting = b+"/turns/"+held.json()["turn_id"]
    await wait_status(server, waiting, "running")
    codex = server.gateway.codex
    conn = codex.connection
    async with asyncio.timeout(3):
        while not conn.listeners:
            await asyncio.sleep(.01)
    async def thread():
        row = await server.gateway.db.one("SELECT codex_thread_id FROM sessions WHERE session_id=?", (a.split("/")[-1],))
        return row["codex_thread_id"]
    original = await thread()
    failure = await chat(a,bad)
    assert failure.status_code == 502 and failure.json()["error"]["code"] == "unexpected_backend_tool"
    assert (await thread()) == (None if bad=="unknown-no-end" else original)
    assert conn.alive and codex.connection is conn and codex.restarts == 0
    assert (await server.get(waiting,headers=KEY)).json()["status"] == "running"
    follow = await chat(a,"previous")
    assert follow.is_success and "sleep-display" in follow.json()["message"]["content"]
    assert (await thread() != original) == (bad=="unknown-no-end")
    await server.post(waiting+"/cancel",headers=KEY)
    await wait_status(server,waiting,"cancelled")


def test_codex_sleep_is_display_only():
    from app.backend import is_sleep_item
    item = {"type":"sleep", "id":"display", "durationMs":5000}
    assert is_sleep_item(item)
    for invalid in [None, -1, True, "5000", 1.5, 2**64]:
        assert not is_sleep_item(dict(item,durationMs=invalid))
    assert not is_sleep_item(dict(item,id=""))
    assert not is_sleep_item(dict(item,type="dynamicToolCall",tool="sleep"))


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_card_reply_order_and_failures(server, instant):
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server)
    for mode in ("first", "legacy", "truncated", "invalid", "missing"):
        request = await server.post(path + "/chat", headers=KEY,
                                    json={"message": "test-card-order-" + mode, "async": True})
        url = path + "/turns/" + request.json()["turn_id"]
        success = mode in ("first", "legacy")
        result = await wait_status(server, url, "completed" if success else "failed")
        events = (await server.get(url + "/events", headers=KEY)).text
        assert "event: message.delta" not in events and "MARUI_FILE" not in events
        assert events.index('"preview"') < events.index("event: message.completed")
        if success:
            assert result["message"]["content"] == ("카드 사용법입니다." if mode == "first" else "카드를 띄웠습니다.")
            assert result["message"]["attachments"][0]["preview"] == "ui"
            assert "event: turn.completed" in events
        else:
            assert result["error"] == "preview_generation_failed"
            assert "띄웠습니다" not in events and "event: turn.completed" not in events
            assert "event: turn.failed" in events
            if mode == "invalid":
                assert result["message"]["attachments"][0]["preview_unavailable"]
        history = (await server.get(path + "/history?include_incomplete=true", headers=KEY)).json()["data"]
        assert next(item for item in history if item["turn_id"] == result["turn_id"])["message"] == result["message"]


def test_card_output_stream_and_staged_tool():
    from app.artifacts import ArtifactOutput
    reply = ArtifactOutput()
    reply.catalog = {}
    text = "이 문장은 스트리밍을 확인하기 위한 일반 답변입니다. " * 3
    assert reply.visible(text) == text
    assert reply.visible("계속") == "계속"
    reply.display["panel.marui.json"] = "medium"
    assert not reply.visible("카드 완료")
    assert reply.preview_stage() == "preview"


@pytest.mark.asyncio
async def test_backend_usage_respects_key_and_cookie(server, monkeypatch):
    from unittest.mock import AsyncMock
    from app.backend_usage import codex_rows
    gateway = server.gateway
    gateway.antigravity.socket = "/test/acp.sock"
    gateway.antigravity.owner = None
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET antigravity_access=1,codex_access=0 WHERE owner_id='second'")
    connection = AsyncMock()
    connection.call.return_value = {"rateLimits": {"primary": {"usedPercent": 48, "windowDurationMins": 10080}},
                                    "private": "redacted"}
    monkeypatch.setattr(gateway.codex, "ready", AsyncMock(return_value=connection))
    control = AsyncMock(return_value={"groups": [{"name": "Gemini", "buckets": [
        {"window": "5h", "remaining_fraction": .94781, "reset_time": "1970-01-01T00:00:00Z"},
        {"window": "weekly", "remaining_fraction": 0}]}]})
    monkeypatch.setattr(gateway.antigravity, "control", control)
    path = "/v1/backend-usage"
    assert (await server.get(path)).status_code == 401
    reply = await server.get(path, headers=KEY)
    assert reply.json()["data"][0]["rows"][0]["remaining"] == 52
    assert "redacted" not in reply.text and len(reply.json()["data"]) == 1
    control.assert_not_awaited()
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    login = await server.post("/v1/browser/login", headers=origin | OTHER)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    response = await server.get(path, headers=browser)
    assert response.headers["cache-control"] == "no-store"
    item, = response.json()["data"]
    assert item["provider"] == "antigravity"
    assert [row["remaining"] for row in item["rows"]] == [94.8, 0]
    assert item["rows"][0]["reset"] is None
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET codex_access=1 WHERE owner_id='second'")
    assert len((await server.get(path, headers=browser)).json()["data"]) == 2
    connection.call.assert_awaited_once_with("account/rateLimits/read", {})
    control.assert_awaited_once()
    assert codex_rows({"rateLimitsByLimitId": {"other": {"secondary": {"usedPercent": 102}}}}) == []


@pytest.mark.asyncio
async def test_backend_usage_partial_failure(server, monkeypatch):
    from unittest.mock import AsyncMock
    gateway = server.gateway
    gateway.antigravity.socket = "/test/acp.sock"
    gateway.antigravity.owner = "first"
    monkeypatch.setattr(gateway.codex, "ready", AsyncMock(side_effect=BackendError()))
    monkeypatch.setattr(gateway.antigravity, "control", AsyncMock(return_value={"groups": [
        {"name": "shared", "buckets": [{"window": "5h", "remaining_fraction": 1}]}]}))
    codex, agy = (await server.get("/v1/backend-usage", headers=KEY)).json()["data"]
    assert codex["rows"] == [] and agy["rows"][0]["remaining"] == 100


@pytest.mark.asyncio
async def test_general_schedule_changes_require_current_session_view(server,monkeypatch):
    path = await session(server)
    spec=dict(title="인사",content="안녕",delay_seconds=900,notify=False)
    schedule_model(monkeypatch,dict(action="create",specs=[spec]),
        dict(action="edit",schedule_id="first",specs=[dict(title="변경",content="안녕",delay_seconds=1800)]),
        dict(action="pause",schedule_id="first"),dict(action="resume",schedule_id="first"))
    for msg,state in [("인사 등록","active"),("시간 변경","active"),("잠시 중지","paused"),("다시 시작","active")]:
        r=await server.post(path+"/chat",headers=KEY,json={"message":msg})
        assert r.is_success,r.text
        item,=(await server.get(path+"/schedules",headers=KEY)).json()["data"]
        assert item["status"]==state and item["notify"] is False
        if msg!="인사 등록":
            assert item["title"]=="변경"
