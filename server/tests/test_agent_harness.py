"""Synthetic users only. These tests exercise the Gateway, not semantic quality."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.general_context import GeneralContextStore
from app.general_instructions import ProposedMemory
from app.service import Gateway
from app.service_memory import MemoryError
from app.store import Store

OLD = "침실 조명 이름은 별빛등이다."
NEW = "침실 조명 이름은 은하등이다."


async def prepare(store, names, *, tools=True, instant=False):
    gateway = Gateway.__new__(Gateway)
    gateway.db = SimpleNamespace(general_context=store)
    gateway.recent_user_inputs = AsyncMock(return_value=[])
    turn = dict(owner_id="first", turn_id="test", input=json.dumps(NEW), selected_topics=names,
                instant=instant, read_only_plan=False)
    current, index, relevant, lookup, prior = await gateway.general_context_for_turn(turn, use_tools=tools)
    memory = gateway.conversation_memory(turn, current, relevant, prior)
    turn["instructions_memory"] = memory
    return gateway, turn, memory, lookup


@pytest.mark.asyncio
@pytest.mark.parametrize("tools", [True, False])
async def test_preselected_correction_is_scoped_to_turn_and_owner(tmp_path, tools):
    store = GeneralContextStore(tmp_path)
    store.remember("first", "home", OLD, ["조명"])
    store.remember("second", "home", OLD)
    proposal = ProposedMemory(topic="home", rule=NEW, evidence=NEW, replaces=OLD)
    gateway, turn, memory, lookup = await prepare(store, ["home.md"], tools=tools)
    assert OLD in lookup["files"][0]["content"]
    assert memory.validate(proposal) is None
    assert memory.validate(proposal.model_copy(update={"topic": "other"})) == "general_memory_target_unverified"
    _, _, fresh, _ = await prepare(store, [], tools=tools)
    assert fresh.validate(proposal) == "general_memory_target_unverified"
    gateway.db.one = AsyncMock(return_value={"enabled": 1})
    gateway.db.event = gateway.db.notice = AsyncMock()
    assert await gateway.remember_general_instruction(turn, proposal)
    assert store.read_topics("first")[0]["entries"] == [NEW]
    assert store.read_topics("second")[0]["entries"] == [OLD]
    assert store.topic_catalog("first")[0]["keywords"] == ["조명"]


@pytest.mark.parametrize("document", [False, True])
def test_check_target_before_duplicate_and_reject_ambiguous(tmp_path, document):
    s = GeneralContextStore(tmp_path)
    path = s.scope("first") / ("USER.md" if document else "topics/home.md")
    path.parent.mkdir(parents=True)
    if not document:
        s.remember("first", "other", NEW)
    for lines, code in [([], "general_memory_target_unverified"), ([OLD, OLD], "general_memory_target_unverified"),
                        ([OLD], "general_memory_conflict")]:
        body = "# Title\n" + "".join("- " + x + "\n" for x in lines + ([NEW] if document else []))
        path.write_text(body)
        with pytest.raises(MemoryError) as exc:
            if document:
                s.remember_document("first", "USER.md", NEW, OLD)
            else:
                s.remember("first", "home", NEW, replaces=OLD)
        assert exc.value.code == code
        assert path.read_text() == body


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["selected", "general_memory_search", "general_memory_read"])
async def test_queued_correction_does_not_overwrite_concurrent_edits(tmp_path, source):
    db = Store(tmp_path)
    await db.open()
    try:
        await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES ('first','hash','user',0)")
        store = db.general_context
        store.remember("first", "home", OLD)
        gateway, turn, memory, _ = await prepare(store, ["home.md"] if source == "selected" else [])
        gateway.db = db
        db.event = db.notice = AsyncMock()
        signal = asyncio.Event()
        if source != "selected":
            args = {"query": "침실 조명"} if source.endswith("search") else {"topic": "home.md"}
            assert (await gateway.call_general_memory(turn, signal, source, args))[0]
        args = dict(topic="home", rule=NEW, evidence=NEW, replaces=OLD)
        for _ in range(2):
            ok, body = await gateway.call_general_memory(turn, signal, "general_memory_write", args)
            assert ok and json.loads(body)["status"] == "queued"
        proposal, = turn["general_memory_proposals"]
        store.remember("first", "home", "공동 편집")
        assert (await gateway.call_general_memory(turn, signal, "general_memory_read", {"topic": "home"}))[0]
        assert await gateway.remember_general_instruction(turn, proposal) is None
        assert turn["memory_conflict"]
        assert store.read_topics("first")[0]["entries"] == [OLD, "공동 편집"]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_two_changes_in_one_turn_preserve_list_and_hints(tmp_path):
    s = GeneralContextStore(tmp_path)
    s.remember("first", "home", OLD, ["침실"])
    s.remember("first", "home", "옛 문장")
    g, t, m, _ = await prepare(s, ["home.md"])
    g.db.one = AsyncMock(return_value=True)
    g.db.event = g.db.notice = AsyncMock()
    for old, new in [(OLD, NEW), ("옛 문장", "새 문장")]:
        assert await g.remember_general_instruction(t, ProposedMemory(topic="home", rule=new, evidence=NEW, replaces=old))
    assert s.read_topics("first")[0]["entries"] == [NEW, "새 문장"]
    assert s.topic_catalog("first")[0]["keywords"] == ["침실"]


@pytest.mark.asyncio
async def test_budget_complete_entries_and_separate_read(tmp_path):
    store = GeneralContextStore(tmp_path)
    folder = store.scope("first") / "topics"
    folder.mkdir(parents=True)
    for name in "abc":
        body = "# title\n" + "".join(f"- {name}{i} " + "가" * 490 + "\n" for i in range(31))
        (folder / f"{name}.md").write_text(body)
    names = ["c.md", "a.md", "b.md"]
    _, _, m, result = await prepare(store, names + ["a.md", "absent.md"])
    files = result["files"]
    assert [f["name"] for f in files] == names
    assert sum(len(f["content"]) for f in files) <= 16000
    for f in files:
        lines = f["content"].splitlines()[1:]
        assert len(lines) >= 10 and len(lines) + f["omitted_entries"] == 31
        assert all(line.endswith("가" * 490) for line in lines)
        assert f["reason"] == "budget" and f["truncated"]
        assert not store.lookup("first", [f["read_separately"]])["files"][0]["truncated"]
        assert (f["name"][0], lines[-1][2:]) in m.relevant
        assert (f["name"][0], f["name"][0] + "30 " + "가" * 490) not in m.relevant
    for name in "abc":
        (folder / f"{name}.md").write_text("# x\n- " + name * 15983)
    _, _, m, result = await prepare(store, names)
    assert [f["truncated"] for f in result["files"]] == [False, True, True]
    assert m.relevant == {("c", "c" * 15983)}
    assert result["missing"] == []
    assert store.lookup("first", ["absent.md"])["missing"] == ["absent.md"]


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [True, False])
async def test_only_visible_documents_authorize_corrections(tmp_path, instant):
    from app.service import general_base_messages
    s = GeneralContextStore(tmp_path)
    s.write_markdown("first", "INSTANT.md", "- instant-private")
    s.write_markdown("first", "SCHEDULE.md", "- schedule-private")
    g, turn, m, _ = await prepare(s, [], instant=instant)
    messages = general_base_messages(None, "", use_tools=True, **turn["document_context"])
    text = "".join(messages.values())
    assert text.count("instant-private") == int(instant)
    assert "schedule-private" not in text
    assert (("document-instant", "instant-private") in m.relevant) == instant
    assert ("document-schedule", "schedule-private") not in m.relevant
    assert m.documents["SCHEDULE.md"] == "- schedule-private"
    _, legacy, _, _ = await prepare(s, [], tools=False, instant=instant)
    assert "SCHEDULE.md" in legacy["document_context"]["documents"]
    legacy["selected_documents"] = []
    await g.general_context_for_turn(legacy)
    assert "SCHEDULE.md" not in legacy["document_context"]["documents"]


def test_draft_merge_keeps_permission_blocks_and_veto(tmp_path):
    from pathlib import Path
    from app.approvals import approval_policy_blocks
    from app.general_fact_policy import fact_policy
    from app.general_instructions import GeneralInstructionMemory
    source = Path(__file__).parents[1] / "docs/AGENT_HARNESS_OPTIMIZATION.md"
    draft = source.read_text().split("```markdown\n")[1].split("\n```")[0]
    policy = ('자동 저장하지 마.\n```marui-approval\nask edit\n```\n\n'
              '```marui-memory\n{"notes/file/read":["name"]}\n```')
    store = GeneralContextStore(tmp_path)
    for owner, old in [("first", ""), ("second", policy)]:
        updated = (old + "\n\n" + draft).strip()
        store.validate_model_document("AGENT.md", old, updated)
        store.write_instructions(owner, updated)
        assert store.instructions(owner) == updated
        assert fact_policy(old) == fact_policy(updated)
        assert approval_policy_blocks(old) == approval_policy_blocks(updated)
        turn = {"input": json.dumps("나는 음악을 좋아해.")}
        assert bool(GeneralInstructionMemory.for_turn(turn, updated)) == (owner == "first")
        store.write_instructions(owner, old)
        assert store.instructions(owner) == old


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
@pytest.mark.parametrize("recent", [[], ["이번에만 간단히 해 줘.", "보이차를 좋아해.", "이건 저장하지 마."]])
async def test_memory_reuses_same_turn_history_and_filters_vetoes(tmp_path, instant, recent):
    store = GeneralContextStore(tmp_path)
    gateway = Gateway.__new__(Gateway)
    gateway.db = SimpleNamespace(general_context=store)
    gateway.recent_user_inputs = AsyncMock(return_value=["다른 시점의 발언"])
    turn = dict(owner_id="first", input=json.dumps("방금 이야기한 취향을 기억해 줘."),
                instant=instant, plan_source_messages=recent)
    current, _, relevant, _, prior = await gateway.general_context_for_turn(turn, use_tools=True)
    gateway.recent_user_inputs.assert_not_awaited()
    assert prior == (["보이차를 좋아해."] if recent else [])
    memory = gateway.conversation_memory(turn, current, relevant, prior)
    for phrase in ("다른 시점의 발언", "이번에만 간단히 해 줘.", "이건 저장하지 마."):
        assert memory.validate(ProposedMemory(rule=phrase, evidence=phrase)) == "general_memory_unverified"
    turn.pop("plan_source_messages")
    assert (await gateway.general_context_for_turn(turn, use_tools=True))[-1] == ["다른 시점의 발언"]
    gateway.recent_user_inputs.assert_awaited_once_with(turn)


def test_selected_memory_prompt_keeps_complete_evidence_and_truncation_metadata():
    from app.service import requested_memory_context

    result = {"index": "# 장기기억 색인\n- home\n- other\n", "missing": ["absent.md"],
              "files": [{"name": "home.md", "content": OLD, "truncated": True,
                         "omitted_entries": 2, "reason": "budget", "read_separately": "home.md"}]}
    rendered = json.loads(requested_memory_context(result).split("\n", 1)[1])
    assert rendered == {"files": result["files"], "missing": result["missing"]}
    assert "index" in result  # Direct tool and settings responses still carry the original index.


@pytest.mark.parametrize("phrase", ["이번만", "이번에만", "이번 한 번만", "이번 답변만"])
def test_one_turn_scope_blocks_memory_without_disabling_future_turns(phrase):
    from app.general_instructions import GeneralInstructionMemory

    turn = {"input": json.dumps(f"{phrase} 표로 보여 줘.")}
    assert GeneralInstructionMemory.for_turn(turn, "") is None
    assert GeneralInstructionMemory.for_turn(
        {"input": json.dumps("표로 보여 줘."), "plan_target": "general", "original_plan_input": turn["input"]}, ""
    ) is None
    assert GeneralInstructionMemory.for_turn({"input": json.dumps(f"“{phrase}”은 예시야. 나는 목록을 선호해.")}, "")
    assert GeneralInstructionMemory.for_turn({"input": json.dumps("앞으로는 목록을 선호해.")}, "")


def test_memory_requirement_is_boolean_and_only_for_general_tasks():
    from app import chat_plan

    turn = {"turn_id": "plan", "input": json.dumps("책상은 두 개야. 기억해 줘.")}
    task = {"service_id": "general", "intent": "answer", "source": "책상은 두 개야.",
            "request": "책상 수량 저장", "after": [], "approach": "수량을 확인하고 저장합니다."}
    plan = {"execution_plan": "plan", "deliverables": ["기억"], "preview": "{{step:1}}"}
    for extra in ({}, {"requires_memory_write": True}, {"requires_memory_write": False}):
        parsed, _ = chat_plan.parse(turn, json.dumps(dict(plan, tasks=[task | extra])))
        assert parsed[0].get("requires_memory_write") is extra.get("requires_memory_write")
    for extra in ({"requires_memory_write": 1}, {"requires_memory_write": "true"},
                  {"service_id": "unrelated", "intent": "dispatch", "requires_memory_write": True}):
        with pytest.raises(ValueError, match="requires_memory_write"):
            chat_plan.parse(turn, json.dumps(dict(plan, tasks=[task | extra])))
