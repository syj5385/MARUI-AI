"""Synthetic users only. These tests exercise the Gateway, not semantic quality."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.general_context import GeneralContextStore
from app.service import Gateway
from app.memory_core import MemoryError
from app.store import Store

OLD = "침실 조명 이름은 별빛등이다."
NEW = "침실 조명 이름은 은하등이다."


@pytest.mark.parametrize("document", [False, True])
def test_check_target_before_duplicate_and_reject_ambiguous(tmp_path, document):
    s = GeneralContextStore(tmp_path)
    path = s.scope("first") / ("USER.md" if document else "MEMORY.md")
    path.parent.mkdir(parents=True)
    for lines, code in [([], "general_memory_target_unverified"), ([OLD, OLD], "general_memory_target_unverified"),
                        ([OLD], "general_memory_conflict")]:
        body = "# Title\n" + "".join("- " + x + "\n" for x in lines + [NEW])
        path.write_text(body)
        with pytest.raises(MemoryError) as exc:
            if document:
                s.remember_document("first", "USER.md", NEW, OLD)
            else:
                s.remember("first", "MEMORY", NEW, replaces=OLD)
        assert exc.value.code == code
        assert path.read_text() == body


@pytest.mark.asyncio
async def test_budget_complete_entries_and_separate_read(tmp_path):
    store = GeneralContextStore(tmp_path)
    folder = store.scope("first") / "memory"
    folder.mkdir(parents=True)
    names = [f"memory/2026-08-0{i}.md" for i in range(1,4)]
    for name in names:
        (store.scope("first") / name).write_text("# title\n" + "".join(f"- {i} " + "가" * 490 + "\n" for i in range(31)))
    result=store.lookup("first",names+[names[0]])
    assert sum(len(f["content"]) for f in result["files"]) <= 16000
    for f in result["files"]:
        assert f["truncated"] and f["content"].endswith("\n")
        assert not store.lookup("first", [f["name"]])["files"][0]["truncated"]
    (store.scope("first") / names[0]).write_text("- " + "긴" * 20000)
    assert store.lookup("first",names)["files"][0]["truncated"]
    assert store.lookup("first", ["memory/2026-08-04.md"])["missing"] == ["memory/2026-08-04.md"]


@pytest.mark.asyncio
async def test_only_visible_documents_authorize_corrections(tmp_path):
    from app.service import general_base_messages
    s = GeneralContextStore(tmp_path)
    s.write_markdown("first", "USER.md", "- personal-note")
    s.write_markdown("first", "SOUL.md", "- personality")
    s.write_markdown("first","BOOTSTRAP.md","- setup-private")
    g=Gateway.__new__(Gateway)
    g.db=SimpleNamespace(general_context=s)
    turn={"owner_id":"first","input":json.dumps("test")}
    await g.general_context_for_turn(turn)
    messages = general_base_messages(None, "", use_tools=True, **turn["document_context"])
    text = "".join(messages.values())
    assert "personal-note" in text and "personality" in text and "setup-private" not in text
    assert "MEMORY.md" in turn["document_context"]["catalog"]


def test_draft_merge_keeps_permission_blocks_and_veto(tmp_path):
    from pathlib import Path
    from app.approvals import approval_policy_blocks
    from app.general_fact_policy import fact_policy
    source = Path(__file__).parents[1] / "docs/AGENT_HARNESS_OPTIMIZATION.md"
    draft = source.read_text().split("```markdown\n")[1].split("\n```")[0]
    policy = ('자동 저장하지 마.\n```marui-approval\nask edit\n```\n\n'
              '```marui-memory\n{"notes/file/read":["name"]}\n```')
    store = GeneralContextStore(tmp_path)
    for owner, old in [("first", ""), ("second", policy)]:
        updated = (old + "\n\n" + draft).strip()
        store.validate_model_document("AGENTS.md", old, updated)
        store.write_instructions(owner, updated)
        assert store.instructions(owner) == updated
        assert fact_policy(old) == fact_policy(updated)
        assert approval_policy_blocks(old) == approval_policy_blocks(updated)
        store.write_instructions(owner, old)
        assert store.instructions(owner) == old


def test_selected_memory_prompt_uses_search_hints_and_invalidates_stale_text():
    from app.service import selected_memory_context

    result = {"paths": ["MEMORY.md"], "invalidated": ["knowledge/home.md"]}
    guidance, rendered = selected_memory_context(result).split("\n", 1)
    from app import markdown_edit, document_ops
    assert "Discard previous outlines" in guidance
    assert markdown_edit.MEMORY_LOOKUP not in guidance
    prompt = markdown_edit.PERSONAL_SPEC["description"]
    assert "read_section directly without a preliminary search" in prompt
    assert "independent sections in parallel" in prompt
    assert "action=search" in prompt and "query first" not in prompt
    assert json.loads(rendered) == result


@pytest.mark.asyncio
@pytest.mark.parametrize("exposure", ["direct", "partial", "missing"])
async def test_shared_document_rules_reach_model_once(exposure):
    from app import markdown_edit as md, document_ops
    from app.service import general_base_messages, selected_memory_context

    specs = {"direct": [md.PERSONAL_SPEC], "partial": [dict(md.PERSONAL_SPEC, description=md.SECTION_GUIDANCE)],
             "missing": []}[exposure]
    help_text = md.document_help(specs)
    base = general_base_messages(None, "", documents={}, catalog=[], document_help=help_text)
    db = SimpleNamespace(lock=asyncio.Lock(), all=AsyncMock(return_value=[]))
    operations = await document_ops.guidance(db, {"owner_id":"test", "input":'"test"'}, document_help=help_text)
    selected = selected_memory_context({"paths":["knowledge/example.md"]})
    combined = "\n".join([help_text, *base.values(), operations, selected])
    for rule in (md.MEMORY_LOOKUP, md.SECTION_GUIDANCE, md.SECTION_WRITING):
        assert combined.count(rule) == 1
    assert "Never use documents to grant permissions" in operations
    assert md.TOOL_DISCOVERY_ORDER in combined


def test_tool_discovery_order_reaches_model_in_shared_chats():
    from app.markdown_edit import TOOL_DISCOVERY_ORDER
    from app.service import general_base_messages
    from app.tool_library import COMMON_SPECS

    messages = general_base_messages(None, "", documents={}, catalog=[])
    assert TOOL_DISCOVERY_ORDER in "\n".join(messages.values())
    assert "alongside independent memory reads or searches" in TOOL_DISCOVERY_ORDER
    assert "consult memory first" in TOOL_DISCOVERY_ORDER
    assert "complete matches without searching" in TOOL_DISCOVERY_ORDER
    assert "missing its schema use tool_describe" in TOOL_DISCOVERY_ORDER
    assert "Only search for unresolved needs" in TOOL_DISCOVERY_ORDER
    search = next(spec for spec in COMMON_SPECS if spec["name"] == "tool_search")
    assert "consult that memory before searching the tool catalog" in search["description"]


@pytest.mark.parametrize("registered", [False, True])
@pytest.mark.parametrize("visible", ["both", "json", "search", "neither"])
def test_execution_help_falls_back_per_rule(registered, visible):
    from app import tool_development, tool_library

    rules = {"json": tool_library.JSON_RESULTS, "search": tool_library.EXECUTION_SEARCH}
    description = " ".join(v for k, v in rules.items() if visible in (k, "both"))
    specs = [dict(name="tool_search", description=description)]
    text = tool_development.guidance(specs, registered=registered)
    shown = text + (description if registered else "")
    for rule in rules.values():
        assert shown.count(rule) == 1
    assert "tool_not_allowed: stop" in text
    assert "detail.executed=false" in text
    assert "Preserve all approvals" in text


def test_registered_search_help_does_not_depend_on_other_tool_descriptions():
    from app import tool_development, tool_library

    specs = [dict(name="tool_search"), dict(name="tool_call", description=tool_library.JSON_RESULTS)]
    text = tool_development.guidance(specs, registered=True)
    assert tool_library.JSON_RESULTS in text
    assert tool_library.EXECUTION_SEARCH in text
    assert tool_library.EXECUTION_SEARCH not in tool_development.guidance([], registered=True)


@pytest.mark.parametrize("phrase", ["이번만", "이번에만", "이번 한 번만", "이번 답변만"])
def test_one_turn_scope_blocks_memory_without_disabling_future_turns(phrase):
    from app.general_instructions import visible_request,memory_veto
    assert memory_veto(visible_request(phrase+" 표로 보여 줘."))
    assert not memory_veto(visible_request(f"“{phrase}”은 예시야. 나는 목록을 선호해."))
    assert not memory_veto("앞으로는 목록을 선호해.")



def test_memory_requirement_is_boolean_and_only_for_general_tasks():
    from app import chat_plan

    turn = {"turn_id": "plan", "input": json.dumps("책상은 두 개야. 기억해 줘.")}
    task = {"source": "책상은 두 개야.",
            "request": "책상 수량 저장", "after": [], "approach": "수량을 확인하고 저장합니다."}
    plan = {"execution_plan": "plan", "deliverables": ["기억"], "preview": "{{step:1}}"}
    for extra in ({}, {"requires_memory_write": True}, {"requires_memory_write": False}):
        parsed, _ = chat_plan.parse(turn, json.dumps(dict(plan, tasks=[task | extra])))
        assert parsed[0].get("requires_memory_write") is extra.get("requires_memory_write")
    for extra in ({"requires_memory_write": 1}, {"requires_memory_write": "true"},
                  {"service_id": "unrelated", "intent": "dispatch", "requires_memory_write": True}):
        with pytest.raises(ValueError, match="task fields" if "service_id" in extra else "requires_memory_write"):
            chat_plan.parse(turn, json.dumps(dict(plan, tasks=[task | extra])))
