import asyncio
import pytest

from app import friends
from test_gateway import KEY, OTHER, server


async def _wait_ai_message(client, headers, session_id, expected_count=1, timeout=5.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        res = await client.get(f"/v1/friends/sessions/{session_id}", headers=headers)
        assert res.status_code == 200
        body = res.json()
        ai_msgs = [m for m in body["messages"] if m["sender_type"] == "ai"]
        if len(ai_msgs) >= expected_count and body.get("active_turn_id") is None:
            return body, ai_msgs
        await asyncio.sleep(0.05)
    raise AssertionError("Timed out waiting for AI message in shared session")


@pytest.mark.asyncio
async def test_friend_search_request_shared_chat_lab_toggle_and_reset(server):
    client = server
    db = client.gateway.db
    master_headers = KEY
    guest_headers = OTHER

    # 1. Admin creates a third key with display_name, and sets display_name on master/guest
    async with db.tx():
        await db.run("UPDATE clients SET display_name='마스터영준' WHERE owner_id='first'")
        await db.run("UPDATE clients SET display_name='친구민수' WHERE owner_id='second'")

    created = await client.post(
        "/v1/admin/keys",
        headers=master_headers,
        json={"purpose": "제3자 테스트", "display_name": "제삼자철수", "access": ["codex"]},
    )
    assert created.status_code == 201
    third_token = created.json()["token"]
    assert created.json()["display_name"] == "제삼자철수"
    third_headers = {"Authorization": f"Bearer {third_token}"}

    # 2. Search by name
    search = await client.get("/v1/friends/search?q=민수", headers=master_headers)
    assert search.status_code == 200
    items = search.json()["items"]
    assert len(items) == 1
    assert items[0]["display_name"] == "친구민수"
    assert items[0]["relation"] == "none"

    # 3. Master sends friend request to guest
    req = await client.post(
        "/v1/friends/requests",
        headers=master_headers,
        json={"target_owner_id": items[0]["owner_id"]},
    )
    assert req.status_code == 201
    fid = req.json()["friendship_id"]

    # Guest sees incoming request
    guest_list = await client.get("/v1/friends", headers=guest_headers)
    assert guest_list.status_code == 200
    assert len(guest_list.json()["incoming"]) == 1
    assert guest_list.json()["incoming"][0]["requester_name"] == "마스터영준"

    # 4. Guest accepts -> shared session auto-created on master's account
    acc = await client.post(f"/v1/friends/requests/{fid}/accept", headers=guest_headers)
    assert acc.status_code == 200
    sid = acc.json()["shared_session_id"]
    assert sid

    # Shared session is excluded from personal /v1/sessions list
    personal_sessions = await client.get("/v1/sessions", headers=master_headers)
    assert personal_sessions.status_code == 200
    assert all(s["session_id"] != sid for s in personal_sessions.json()["data"])

    # Third party cannot access shared session
    denied = await client.get(f"/v1/friends/sessions/{sid}", headers=third_headers)
    assert denied.status_code == 404

    # 5. Human-to-human messaging without @ai does not trigger AI
    m1 = await client.post(
        f"/v1/friends/sessions/{sid}/messages",
        headers=master_headers,
        json={"content": "오늘 저녁 뭐 먹을까?"},
    )
    assert m1.status_code == 201
    assert m1.json()["ai_triggered"] is False
    assert m1.json()["ai_turn_id"] is None

    m2 = await client.post(
        f"/v1/friends/sessions/{sid}/messages",
        headers=guest_headers,
        json={"content": "파스타 어때?"},
    )
    assert m2.status_code == 201
    assert m2.json()["ai_triggered"] is False

    # Master sees guest message as is_self=False with guest's name; guest sees master message as is_self=False with master's name
    master_view = (await client.get(f"/v1/friends/sessions/{sid}", headers=master_headers)).json()
    guest_view = (await client.get(f"/v1/friends/sessions/{sid}", headers=guest_headers)).json()
    assert master_view["is_master"] is True
    assert guest_view["is_master"] is False
    user_msgs_master = [m for m in master_view["messages"] if m["sender_type"] == "user"]
    user_msgs_guest = [m for m in guest_view["messages"] if m["sender_type"] == "user"]
    assert user_msgs_master[0]["is_self"] is True and user_msgs_master[1]["is_self"] is False
    assert user_msgs_master[1]["sender_name"] == "친구민수"
    assert user_msgs_guest[0]["is_self"] is False and user_msgs_guest[0]["sender_name"] == "마스터영준"
    assert user_msgs_guest[1]["is_self"] is True

    # 6. Lab setting default ON (include context): guest mentions @ai
    lab = await client.get("/v1/settings/lab", headers=master_headers)
    assert lab.status_code == 200
    assert lab.json()["shared_ai_include_context"] is True

    m3 = await client.post(
        f"/v1/friends/sessions/{sid}/messages",
        headers=guest_headers,
        json={"content": "@ai 강남역 파스타 추천해줘"},
    )
    assert m3.status_code == 201
    assert m3.json()["ai_triggered"] is True
    assert m3.json()["ai_turn_id"]

    _, ai_msgs = await _wait_ai_message(client, master_headers, sid)
    assert len(ai_msgs) == 1
    turn_row = await db.one("SELECT input FROM turns WHERE turn_id=?", (m3.json()["ai_turn_id"],))
    assert "[공유 대화 맥락]" in turn_row["input"]
    assert "오늘 저녁 뭐 먹을까?" in turn_row["input"]

    # 7. Lab toggle OFF (mention only)
    put_lab = await client.put(
        "/v1/settings/lab",
        headers=master_headers,
        json={"shared_ai_include_context": False},
    )
    assert put_lab.status_code == 200
    assert put_lab.json()["shared_ai_include_context"] is False

    await client.post(
        f"/v1/friends/sessions/{sid}/messages",
        headers=master_headers,
        json={"content": "이 메시지는 맥락에 안 들어가야 해"},
    )
    m4 = await client.post(
        f"/v1/friends/sessions/{sid}/messages",
        headers=guest_headers,
        json={"content": "@ai 단건 질문 테스트"},
    )
    assert m4.status_code == 201
    assert m4.json()["ai_turn_id"]
    turn_row2 = await db.one("SELECT input FROM turns WHERE turn_id=?", (m4.json()["ai_turn_id"],))
    assert "[공유 대화 맥락]" not in turn_row2["input"]
    assert "이 메시지는 맥락에 안 들어가야 해" not in turn_row2["input"]
    assert "@ai 단건 질문 테스트" in turn_row2["input"]

    await _wait_ai_message(client, master_headers, sid, expected_count=2)

    # 8. Direct reset clears messages and turns
    reset = await client.post(f"/v1/friends/sessions/{sid}/reset", headers=master_headers)
    assert reset.status_code == 200
    after_reset = (await client.get(f"/v1/friends/sessions/{sid}", headers=guest_headers)).json()
    assert len(after_reset["messages"]) == 1
    assert after_reset["messages"][0]["sender_type"] == "system"
    assert "초기화" in after_reset["messages"][0]["content"]


def test_ai_mention_regex():
    assert friends.has_ai_mention("@ai 안녕") is True
    assert friends.has_ai_mention("안녕 @AI!") is True
    assert friends.has_ai_mention("test@ai.com") is False
    assert friends.has_ai_mention("그냥 사람끼리 대화") is False
