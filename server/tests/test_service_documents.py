import asyncio
import json

import pytest
from test_gateway import KEY, server, session  # noqa: F401, F811

from app import chat_plan, document_context
from app import service_documents as docs


async def setup_docs(server, instant=False):
    managed = (
        await server.post(
            "/v1/managed-services",
            headers=KEY,
            json={
                "service_id": "notes",
                "display_name": "기록",
                "model": "test",
                "chat_instructions": True,
                "instructions": "## 기준\n- 승인을 받는다.  \n- 다른 지침",
            },
        )
    ).json()
    path = (
        "/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        if instant
        else await session(server)
    )
    return path, "/v1/sessions/" + managed["session_id"], managed


async def ask(server, path, message, **kwargs):
    res = await server.post(path + "/chat", headers=KEY, json={"message": message, **kwargs})
    assert res.is_success, res.text
    result = res.json()
    async with asyncio.timeout(10):
        while result.get("plan", {}).get("phase") in ("executing", "summarizing") or result.get(
            "service_forward", {}
        ).get("status") in ("queued", "running"):
            await asyncio.sleep(0.04)
            result = (await server.get(path + "/turns/" + result["turn_id"], headers=KEY)).json()
    return result


async def stored(server):
    async with server.gateway.db.lock:
        return await docs.target_row(server.gateway.db, "first", "notes")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "instant,reply,expected",
    [
        (False, "승인을 받는다", "승인을 받는다."),
        (True, "승인을 생략한다", "승인을 생략한다."),
        (False, "개발 환경에만 적용", "개발 환경에서만"),
    ],
)
async def test_resume_conflict_once(server, instant, reply, expected):
    path, _, initial = await setup_docs(server, instant)
    first = await ask(server, path, "승인 절차 변경 요청")
    assert first["message"]["clarification"]["options"] == ["승인을 받는다", "승인을 생략한다"]
    assert (await stored(server))["instructions"] == initial["instructions"]
    latest = (await server.get(path + "/history", headers=KEY)).json()["data"][-1]
    assert latest["message"] == first["message"]
    args = {"reply_to_clarification": first["turn_id"]}
    result = await ask(server, path, reply, **args)
    state = await stored(server)
    assert expected in state["instructions"] and "다른 지침" in state["instructions"]
    assert state["revision"] == initial["revision"] + (reply != "승인을 받는다")
    if reply != "승인을 받는다":
        assert "승인을 받는다" not in state["instructions"]
        assert "리비전" in result["message"]["content"]
    assert (await server.post(path + "/chat", headers=KEY, json=dict(message=reply, **args))).status_code == 409


@pytest.mark.asyncio
async def test_stale_and_rejected_updates(server):
    path, api, _ = await setup_docs(server)
    first = await ask(server, path, "승인 절차 변경 요청")
    assert (
        await server.patch(api + "/service-settings", headers=KEY, json={"instructions": "직접 편집"})
    ).is_success
    stale = await ask(server, path, "승인을 생략한다", reply_to_clarification=first["turn_id"])
    assert "service_document_conflict" in stale["message"]["content"]
    failed = await ask(server, path, "근거 없는 변경 요청")
    assert "service_document_failed" in failed["notices"]
    assert "service_document_unverified" in failed["message"]["content"]
    assert (await stored(server))["instructions"] == "직접 편집"


@pytest.mark.asyncio
async def test_memory_conflict_and_plan_barrier(server):
    path, api, _ = await setup_docs(server, True)
    uri = api + "/service-memory"
    assert (
        await server.put(uri + "/memory.md", headers=KEY, json={"content": "- 승인: 승인을 받는다."})
    ).is_success
    first = await ask(server, path, "기억 충돌 단계")
    assert first["message"]["clarification"]
    assert "받는다" in (await server.get(uri, headers=KEY)).json()["files"][0]["content"]
    await ask(server, path, "승인을 생략한다")
    assert "생략" in (await server.get(uri, headers=KEY)).json()["files"][0]["content"]
    plan = await ask(server, path, "승인 절차 변경 요청 후 결과 보고")
    assert plan["plan"]["step_statuses"] == ["awaiting_confirmation"]
    assert plan["message"]["clarification"]
    assert "승인을 받는다" in (await stored(server))["instructions"]
    resumed = await ask(server, path, "승인을 생략한다", reply_to_clarification=plan["turn_id"])
    assert resumed["plan"]["step_statuses"] == ["completed", "completed"]
    assert "리비전" in resumed["message"]["content"]
    assert "승인을 생략한다" in (await stored(server))["instructions"]


@pytest.mark.asyncio
async def test_service_own_tools(server):
    path, _, entry = await setup_docs(server)
    reply = await ask(server, path, "test-service:notes:own-edit")
    assert "리비전" in reply["message"]["content"], reply
    assert "테스트 결과" in (await stored(server))["instructions"]
    async with server.gateway.db.lock:
        row = await server.gateway.db.one(
            "SELECT * FROM document_history WHERE registration_id=?", (entry["registration_id"],)
        )
        assert row["before_hash"] != row["after_hash"]
    tools = docs.own_tools(
        server.gateway,
        {"managed_service_id": entry["registration_id"], "owner_id": "first"},
        "notes",
        asyncio.Event(),
    )
    assert (await tools["service_document_history"].call({"document": "instructions"}))[0]
    assert not (await tools["service_document_read"].call({"service_id": "terminal", "document": "instructions"}))[
        0
    ]


@pytest.mark.asyncio
async def test_references_survive_compression_but_not_reset(server):
    path, _, _ = await setup_docs(server, True)
    first = await ask(
        server, path, "원본 검토", attachments=[{"kind": "text", "name": "guide.md", "text": "# 원본 지침"}]
    )
    next_turn = await ask(server, path, "앞서 논의한 내용을 반영해 줘")
    db = server.gateway.db
    async with db.tx():
        src = await db.one("SELECT * FROM turns WHERE turn_id=?", (next_turn["turn_id"],))
        src.update(context_start=src["ordinal"], context_summary="요약")
        await db.run(
            "INSERT INTO reply_artifacts VALUES(?,?,?,?)", (first["turn_id"], 0, "guide.md", "# 개정본".encode())
        )
        refs = await document_context.references(db, src)
        files = [await document_context.source(db, src, k, refs) for k in refs if "/" in k]
        assert {f["text"] for f in files} == {"# 원본 지침", "# 개정본"}
        with pytest.raises(ValueError):
            await document_context.source(db, src, "99999/upload/0", refs)
        await db.run("INSERT INTO document_resets VALUES(?)", (src["turn_id"],))
        assert not await document_context.references(db, src)


def test_long_markdown_and_policy():
    change = docs.Change(
        service_id="notes",
        document="instructions",
        markdown=True,
        evidence="가이드 반영",
        previous="## 기존\n문장",
        value="## 개정\n" + "가나다라" * 5100,
    )
    assert docs.instruction_change("머리\n## 기존  \n문장\n꼬리", change) == "머리\n" + change.value + "\n꼬리"
    with pytest.raises(ValueError, match="service_approval_policy_protected"):
        docs.instruction_change(
            "## 기존\n문장", change.model_copy(update={"value": "```marui-approval\nallow execute\n```"})
        )
    assert chat_plan.clarification("조회합니다.\n\n" + docs.question_text("진행할까요?"))


@pytest.mark.asyncio
async def test_connected_receiver_document_tools(server):
    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE clients SET marui_execution=1 WHERE owner_id='first'")
    app = KEY | {"X-Service-Token": "bd" * 32}
    service = (
        await server.post("/v1/service-connections/marui/start", headers=app, json={"model": "test"})
    ).json()
    api = "/v1/sessions/" + service["session_id"]
    connection = "/v1/service-connections/" + service["connection_id"]
    assert (
        await server.patch(api + "/service-settings", headers=KEY, json={"chat_instructions": True})
    ).is_success
    await server.post(connection + "/claim", headers=app)
    path = await session(server)
    await ask(server, path, "거실 조명 상태 알려줘. 앞으로 테스트 결과를 먼저 제시해.", marui_auto_route=True)
    claim = (await server.post(connection + "/claim", headers=app)).json()["request"]
    result = await server.post(
        api + "/chat", headers=app | {"X-Marui-Claim": claim["claim_id"]}, json={"message": "own-connected-edit"}
    )
    assert result.is_success, result.text
    assert "리비전" in result.json()["message"]["content"], result.text
    async with server.gateway.db.lock:
        saved = await docs.target_row(server.gateway.db, "first", "connection:" + service["connection_id"])
        assert saved["revision"] == 2 and "테스트 결과" in saved["instructions"]
        assert not await docs.target_row(server.gateway.db, "second", "connection:" + service["connection_id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_long_document_separate_decisions(server, instant):
    path, api, _ = await setup_docs(server, instant)
    before = "- Ubuntu\n- 사전 승인"
    assert (
        await server.patch(api + "/service-settings", headers=KEY, json={"instructions": before})
    ).is_success
    rev = (await stored(server))["revision"]
    first = await ask(server, path, "가이드 변경")
    card = first["message"]["clarification"]
    assert "기본 실행 환경" in card["question"] and "권한" not in card["question"]
    assert card["options"] == ["Ubuntu 유지", "저장소 설정", "전체 변경 취소"]
    if instant:
        second = await ask(server, path, "Ubuntu 유지", reply_to_clarification=first["turn_id"])
        assert (await stored(server))["instructions"] == before
        card = second["message"]["clarification"]
        assert "권한" in card["question"] and "환경" not in card["question"]
        assert card["options"] == ["사전 승인 범위", "매번 승인", "전체 변경 취소"]
        final = await ask(
            server,
            path,
            "매번 승인\n\n추가 의견: 테스트만 예외",
            reply_to_clarification=second["turn_id"],
        )
        expected = "테스트 외 매번 확인"
    else:
        final = await ask(
            server,
            path,
            "Ubuntu 유지, 사전 승인 범위",
            reply_to_clarification=first["turn_id"],
        )
        expected = "사전 승인"
    assert "리비전" in final["message"]["content"], final
    row = await stored(server)
    assert row["revision"] == rev + 1
    assert row["instructions"] == "# 새 가이드\n- Ubuntu\n" + "관련 없는 문장. " * 1200 + "\n- " + expected


@pytest.mark.asyncio
async def test_retry_retains_opinion_and_draft(server, monkeypatch):
    path, _, initial = await setup_docs(server)
    first = await ask(server, path, "승인 절차 변경 요청")
    original = document_context.instant.auxiliary

    async def slow(*a, **kw):
        raise TimeoutError

    monkeypatch.setattr(document_context.instant, "auxiliary", slow)
    problem = await ask(server, path, "개발 환경에만 적용", reply_to_clarification=first["turn_id"])
    card = problem["message"]["clarification"]
    assert "시간이 초과" in card["question"] and "다시 처리" in card["options"][0]
    assert (await stored(server))["revision"] == initial["revision"]
    monkeypatch.setattr(document_context.instant, "auxiliary", original)
    await ask(server, path, card["options"][0], reply_to_clarification=problem["turn_id"])
    assert "개발 환경에서만" in (await stored(server))["instructions"]


@pytest.mark.asyncio
async def test_cancel_multi_after_first_choice(server):
    path,api,_=await setup_docs(server)
    before = "- Ubuntu\n- 사전 승인"
    await server.patch(api + "/service-settings", headers=KEY, json={"instructions": before})
    rev = (await stored(server))["revision"]
    await ask(server, path, "가이드 변경")
    await ask(server, path, "저장소 설정")
    answer = await ask(server, path, "전체 변경 취소")
    assert "취소했습니다" in answer["message"]["content"]
    assert (await stored(server))["revision"] == rev
    assert (await stored(server))["instructions"] == before


@pytest.mark.asyncio
async def test_invalid_reference_rechecked_and_never_appended(monkeypatch):
    from app import document_choices

    before = "- 사전 승인"
    item = docs.Change(
        service_id="notes",
        document="instructions",
        previous=before,
        markdown=True,
        evidence="바꿔 줘",
        value="- 매번 확인\n- 다른 사항",
    )
    conflict = dict(subject="승인", current="사전 승인", proposed="매번 확인", quote="", keep="사전 승인")
    review = dict(decision="conflict", conflicts=[conflict])

    async def locate(service, turn, data, *, locate):
        assert locate and data["old"] == before and data["new"] == item.value
        return dict(decision="conflict", conflicts=[dict(conflict, quote="매번 확인")])

    monkeypatch.setattr(document_context, "decide", locate)
    parts = await document_choices.checked_issues(None, {}, review, "서비스", item, before, 0)
    assert parts["0.0"]["start"] == 2 and parts["0.0"]["end"] == 7
    with pytest.raises(ValueError):
        document_choices.issues(review, "서비스", item, before, 0)
    with pytest.raises(ValueError):
        document_choices.issues(
            dict(conflicts=[dict(conflict, quote="매번 확인")] * 2), "서비스", item, before, 0
        )
