import asyncio
import pytest

from app import friends
from test_gateway import KEY, OTHER, server


async def _wait_ai_turns(client, headers, session_id, expected_count=1, timeout=5.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        res = await client.get(f"/v1/sessions/{session_id}/history?include_incomplete=true", headers=headers)
        assert res.status_code == 200
        items = res.json()["data"]
        ai_turns = [t for t in items if not t.get("human_only") and t.get("status") == "completed"]
        if len(ai_turns) >= expected_count:
            return items, ai_turns
        await asyncio.sleep(0.05)
    raise AssertionError("Timed out waiting for AI turn in shared session")


@pytest.mark.asyncio
async def test_unified_shared_session_chat_model_lab_and_reset(server):
    client = server
    db = client.gateway.db
    master_headers = KEY
    guest_headers = OTHER

    async with db.tx():
        await db.run("UPDATE clients SET display_name='마스터영준' WHERE owner_id='first'")
        await db.run("UPDATE clients SET display_name='친구민수' WHERE owner_id='second'")

    created = await client.post(
        "/v1/admin/keys",
        headers=master_headers,
        json={"purpose": "제3자 테스트", "display_name": "제삼자철수", "access": ["codex"]},
    )
    assert created.status_code == 201
    third_headers = {"Authorization": f"Bearer {created.json()['token']}"}

    # 1. Search and friend request
    search = await client.get("/v1/friends/search?q=민수", headers=master_headers)
    assert search.status_code == 200
    target_id = search.json()["items"][0]["owner_id"]
    req = await client.post("/v1/friends/requests", headers=master_headers, json={"target_owner_id": target_id})
    assert req.status_code == 201
    fid = req.json()["friendship_id"]

    # 2. Guest accepts -> empty shared session auto-created
    acc = await client.post(f"/v1/friends/requests/{fid}/accept", headers=guest_headers)
    assert acc.status_code == 200
    sid = acc.json()["shared_session_id"]

    # 3. Both master and guest can open normal GET /v1/sessions/{sid}
    master_sess = (await client.get(f"/v1/sessions/{sid}", headers=master_headers)).json()
    guest_sess = (await client.get(f"/v1/sessions/{sid}", headers=guest_headers)).json()
    assert master_sess["name"] == "친구민수"
    assert master_sess["shared"]["is_master"] is True
    assert master_sess["shared"]["can_change_model"] is True
    assert guest_sess["name"] == "마스터영준"
    assert guest_sess["shared"]["is_master"] is False
    assert guest_sess["shared"]["can_change_model"] is True

    # Third user denied
    assert (await client.get(f"/v1/sessions/{sid}", headers=third_headers)).status_code == 404

    # 4. Guest can change model before any AI turn starts
    changed = await client.patch(
        f"/v1/friends/sessions/{sid}/model",
        headers=guest_headers,
        json={"backend": "codex", "model": master_sess["model"], "reasoning_effort": None},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["model"] == master_sess["model"]

    # 5. Human-only messages via normal POST /v1/sessions/{sid}/chat
    m1 = await client.post(
        f"/v1/sessions/{sid}/chat",
        headers=master_headers,
        json={"message": "오늘 저녁 뭐 먹을까?"},
    )
    assert m1.status_code == 200
    assert m1.json()["human_only"] is True
    assert m1.json()["message"] is None

    m2 = await client.post(
        f"/v1/sessions/{sid}/chat",
        headers=guest_headers,
        json={"message": "파스타 어때?"},
    )
    assert m2.status_code == 200
    assert m2.json()["human_only"] is True

    # History shows is_self accurately for both master and guest
    master_hist = (await client.get(f"/v1/sessions/{sid}/history?include_incomplete=true", headers=master_headers)).json()["data"]
    guest_hist = (await client.get(f"/v1/sessions/{sid}/history?include_incomplete=true", headers=guest_headers)).json()["data"]
    assert master_hist[0]["is_self"] is True and master_hist[1]["is_self"] is False
    assert master_hist[1]["sender_name"] == "친구민수"
    assert guest_hist[0]["is_self"] is False and guest_hist[0]["sender_name"] == "마스터영준"
    assert guest_hist[1]["is_self"] is True

    # 6. invoke_ai=True with lab toggle ON (default) includes prior human context in model input, clean display_input in history
    m3 = await client.post(
        f"/v1/sessions/{sid}/chat",
        headers=guest_headers,
        json={"message": "강남역 파스타 추천해줘", "invoke_ai": True},
    )
    assert m3.status_code == 200, m3.text
    assert not m3.json().get("human_only")
    tid3 = m3.json()["turn_id"]
    items = (await client.get(f"/v1/sessions/{sid}/history?include_incomplete=true", headers=master_headers)).json()["data"]
    ai_turn_in_hist = next(t for t in items if t["turn_id"] == tid3)
    assert ai_turn_in_hist["input"]["content"] == "강남역 파스타 추천해줘"
    assert ai_turn_in_hist["sender_name"] == "친구민수"
    raw_turn = await db.one("SELECT input FROM turns WHERE turn_id=?", (tid3,))
    assert "[공유 대화 맥락]" in raw_turn["input"]
    assert "오늘 저녁 뭐 먹을까?" in raw_turn["input"]

    # After an AI turn, model change is locked until reset
    locked = await client.patch(
        f"/v1/friends/sessions/{sid}/model",
        headers=guest_headers,
        json={"backend": "codex", "model": master_sess["model"], "reasoning_effort": None},
    )
    assert locked.status_code == 409

    # 7. Lab toggle OFF -> invoke_ai=True sends only the triggering message
    assert (await client.put("/v1/settings/lab", headers=master_headers, json={"shared_ai_include_context": False})).status_code == 200
    await client.post(f"/v1/sessions/{sid}/chat", headers=master_headers, json={"message": "맥락 제외 테스트"})
    m4 = await client.post(
        f"/v1/sessions/{sid}/chat",
        headers=guest_headers,
        json={"message": "단건 질문 테스트", "invoke_ai": True},
    )
    assert m4.status_code == 200
    tid4 = m4.json()["turn_id"]
    raw_turn2 = await db.one("SELECT input FROM turns WHERE turn_id=?", (tid4,))
    assert "[공유 대화 맥락]" not in raw_turn2["input"]
    assert "맥락 제외 테스트" not in raw_turn2["input"]

    # 8. Reset clears turns completely -> empty welcome screen + model selection unlocked again
    reset = await client.post(f"/v1/friends/sessions/{sid}/reset", headers=master_headers)
    assert reset.status_code == 200
    after_hist = (await client.get(f"/v1/sessions/{sid}/history?include_incomplete=true", headers=guest_headers)).json()["data"]
    assert after_hist == []
    after_sess = (await client.get(f"/v1/sessions/{sid}", headers=guest_headers)).json()
    assert after_sess["shared"]["can_change_model"] is True
    unlocked = await client.patch(
        f"/v1/friends/sessions/{sid}/model",
        headers=guest_headers,
        json={"backend": "codex", "model": master_sess["model"], "reasoning_effort": None},
    )
    assert unlocked.status_code == 200

    # Both guest and master can pin and rename the shared session (excluding delete)
    renamed = await client.patch(f"/v1/sessions/{sid}", headers=guest_headers, json={"name": "우리 공유방", "pinned": True})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "우리 공유방"
    assert renamed.json()["pinned_at"] is not None

    flist_after = (await client.get("/v1/friends", headers=master_headers)).json()["friends"]
    assert flist_after[0]["session_name"] == "우리 공유방"
    assert flist_after[0]["pinned_at"] is not None

    # Guest cannot delete the shared session
    guest_delete = await client.delete(f"/v1/sessions/{sid}", headers=guest_headers)
    assert guest_delete.status_code == 404


def test_ai_mention_regex():
    assert friends.has_ai_mention("@ai 안녕") is True
    assert friends.has_ai_mention("안녕 @AI!") is True
    assert friends.has_ai_mention("test@ai.com") is False
    assert friends.has_ai_mention("그냥 사람끼리 대화") is False
