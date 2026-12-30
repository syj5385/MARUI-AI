"""Authoring behavior without a live model, devices, accounts or network."""
import json
import re
from pathlib import Path

import pytest

from app import (general_context, key_runner, sdk_packages, skill_runtime,
                 skill_authoring, skill_edits, skill_import, tool_development as dev,
                 tool_schema, tool_testing, tool_history, session_skills)
from test_gateway import server
from test_tool_development import ARGS, context


def examples(text):
    return [json.loads(value) for value in re.findall(r"```json\n(.+?)\n```",text,re.S)]


def test_default_packages_and_examples():
    root=Path(skill_runtime.__file__).parent/"builtin_skills"
    for skill in (skill_runtime.terminal_skill(), skill_runtime.skill_package("web","web-search",root/"web_search")):
        text=skill["content"]
        data=skill_import.metadata(text)
        assert not re.search("[가-힣]", text)
        assert data["name"]==skill["name"].lower() and data["description"]
        paths={f["path"] for f in skill["files"]}
        assert set(re.findall(r"\]\((scripts/[^)]+)\)",text))==paths
        inputs=examples(text)
        assert len(inputs)==2
        schemas=[entry["input_schema"] for entry in skill["tools"].values()]
        if skill["id"]=="terminal":
            schemas.append(key_runner.SPEC["inputSchema"])
        for value,schema in zip(inputs,schemas,strict=True):
            assert tool_schema.matches(value,schema)
        _,archive=skill_import.export("test",skill)
        assert skill_import.package(skill_import.zip_entries(archive),"test")["content"]==text


def test_legacy_fallback_uses_contract_without_copying_data():
    sentinel="private-fixture-748"
    schema={"type":"object","properties":{"label":{"type":"string","default":sentinel}},
            "required":["label"]}
    args=dict(ARGS,input_schema=schema,tests=[{"input":{"label":sentinel},"expected":{"sum":4}}])
    original=dev.make("test",args)
    for item in (original,dev.make("test",dict(args,instructions=ARGS["description"]))):
        text=item.skill["content"]
        assert sentinel not in text and item.entry["path"] in text
        assert item.name in text and skill_import.metadata(text)["description"]==ARGS["description"]
        assert tool_schema.matches(examples(text)[0],schema)
        assert item.version==original.version
    protected=dict(original.entry,secret_fields=[{"id":"api_key"}])
    assert not examples(skill_authoring.executable(original.name,protected))
    schema["properties"]["label"]["enum"]=[sentinel]
    assert not examples(skill_authoring.executable(original.name,original.entry))


def test_edit_keeps_metadata_and_updates_related_files_together():
    header="---\r\nname: sum-pair\r\ndescription: Add two numbers\r\nmetadata:\r\n  owner: demo\r\n---\r\n"
    item=dev.make("test",dict(ARGS,instructions=header+"Before"))
    skill=item.skill
    skill_edits.apply_files(skill,dict(changes=[
        dict(path="SKILL.md",content="After [code](scripts/add_two.py)"),
        dict(path="scripts/add_two.py",content=ARGS["source"]+"\n# v2")]))
    assert skill["content"]==header+"After [code](scripts/add_two.py)"
    new=next(tool_history.scripts("test",[skill]))
    assert new.tool_id==item.tool_id and new.version!=item.version
    updated=header.replace("Add two numbers","Updated use")+"After"
    skill_edits.apply_files(skill,dict(changes=[dict(path="SKILL.md",content=updated)]))
    assert skill["content"]==updated


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general"])
async def test_authoring_in_visible_contract_and_saved_skill(server,monkeypatch,channel):
    flow=await context(server,channel)
    async def no_packages(*args):return {}
    async def verified(*args):pass
    monkeypatch.setattr(sdk_packages,"tool_inventory",no_packages)
    monkeypatch.setattr(tool_testing,"verify",verified)
    spec=dev.TURN_SPEC if channel=="service" else dev.SPEC
    result=await flow.handle({"action":"requests"})
    assert result["skill_template"]==skill_authoring.TEMPLATE
    assert "skill_template" in spec["inputSchema"]["properties"]["instructions"]["description"]
    for text in (spec["description"],dev.guidance([spec])):
        assert skill_authoring.GUIDE in text
        assert ("skill_apply" in text)==(channel!="service")
    assert skill_authoring.GUIDE not in dev.guidance([])
    await flow.handle({"action":"search"})
    text="---\nname: add-two\ndescription: Add two to an integer\n---\n# Add\nFor n=2 check sum=4. [code](scripts/add_two.py)"
    ok,raw=await flow.call(dict(ARGS,scope="session",instructions=text))
    assert ok,raw
    skill,=await session_skills.load(flow.db,flow.turn["session_id"],"service:rid" if channel=="service" else channel)
    assert skill["content"]==text
    if channel!="service":
        ok,result=await flow.call(dict(action="skill_create",name="정리",description="회의 결정 요약",instructions="담당자와 기한을 확인한다."))
        assert ok,result
        stored=await session_skills.load(flow.db,flow.turn["session_id"],channel)
        doc=next(s for s in stored if s["name"]=="정리")
        assert skill_import.metadata(doc["content"])["description"]=="회의 결정 요약"
        assert not doc.get("tools") and not doc["files"]


def test_shared_authoring_rules_reach_default_and_custom_text_once():
    rules=[s for s in general_context.SHARED_RULES if "스킬 작성 기준" in s or "스킬을 수정하기 전에" in s]
    assert len(rules)==2
    default=(Path(skill_runtime.__file__).parent/"general_defaults/AGENT.md").read_text()
    for personal in (default,"개인 지침",""):
        merged=general_context.merge_shared_rules(personal)
        assert all(merged.splitlines().count(rule)==1 for rule in rules)
        assert general_context.merge_shared_rules(merged)==merged


def test_decision_contract_is_in_full_authoring_guidance_only():
    hint = skill_authoring.DECISION_GUIDE
    for spec in (dev.SPEC, dev.TURN_SPEC):
        assert spec["description"].count(hint) == 1
        assert hint not in dev.guidance([spec], registered=True)
        assert hint in dev.guidance(dev.advertised([spec]))
    assert hint not in dev.guidance([])
    assert hint not in dev.DIRECT_DESCRIPTION
    for field in ("confirmed", "reason", "next_action"):
        assert field in hint and field in skill_authoring.TEMPLATE


def test_authoring_language_preserves_literal_user_data():
    assert "concise English" in skill_authoring.GUIDE
    assert not re.search("[가-힣]", skill_authoring.TEMPLATE)
    text = skill_authoring.executable("sample", dict(ARGS, path="scripts/sample.py"))
    assert not re.search("[가-힣]", text)
    assert "그대로" in skill_authoring.executable("sample", dict(ARGS, path="scripts/sample.py", description="그대로"))
