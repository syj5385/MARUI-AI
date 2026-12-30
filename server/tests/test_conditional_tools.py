"""7-2C-3B/4. No real accounts, downstream jobs, or model calls."""
import json

import pytest

from app import (calendar_contract, context_guides, markdown_edit, secure_actions, skill_authoring,
                 skill_review, tool_development, tool_library, tool_policy, tool_presentation)
from app.general_context import AGENTS, KEY_DEFAULTS
from app.store import digest
from test_gateway import server


def test_conditional_default_lines_and_user_edits():
    raw = (KEY_DEFAULTS / AGENTS).read_text()
    rules = {line: context_guides.CONDITIONAL_RULES[digest(line)] for line in raw.splitlines()
             if digest(line) in context_guides.CONDITIONAL_RULES}
    assert len(rules) == 4
    custom = "\n".join(line + " 개인 문구" for line in rules)
    fenced = "```\n" + "\n".join(rules) + "\n```"
    for phone in (False, True):
        turn = dict(_lean=True, _compact_general=True, _phone_context=phone)
        result = context_guides.prepare(turn,raw+"\n"+custom+"\n"+fenced,
                                        [markdown_edit.PERSONAL_SPEC,*tool_library.COMMON_SPECS])
        assert result.endswith(custom+"\n"+fenced)
        assert ("originating signed device" in turn["_guide_index"]) != phone
        for line, kind in rules.items():
            assert result.splitlines().count(line) == 1 + int(phone and kind == "no_phone")


def test_only_equal_guides_in_same_skill_and_batch_are_shared():
    a = dict(tool_id="one",skill_name="example",skill_usage="read",input_schema={},secret_fields=["password"])
    b = dict(a,tool_id="two")
    c = dict(a,tool_id="three",skill_name="other")
    first, second, third = tool_presentation.hints([a,b,c])
    assert first == a and third == c
    assert second["skill_usage_from_tool_id"] == "one" and "skill_usage" not in second
    assert second["input_schema"] == {} and second["secret_fields"] == ["password"]
    assert tool_presentation.hints([b]) == [b] and b["skill_usage"] == "read"


def test_secure_help_and_authoring_contract():
    full = tool_presentation.compact([secure_actions.SPEC],defer_help=True)[0]
    brief = tool_presentation.compact([secure_actions.SPEC,*tool_library.COMMON_SPECS],defer_help=True)[0]
    assert full["inputSchema"] == brief["inputSchema"] == secure_actions.SPEC["inputSchema"]
    assert len(brief["description"]) < len(full["description"])
    assert secure_actions.REVIEW_GUIDE in brief["description"]
    assert all(word in brief["description"] for word in ("awaiting_user","attachment_ref","gateway.tool_secure_input"))
    assert "references/tool-usage.md" in skill_authoring.TEMPLATE and "staged_html" in skill_authoring.GUIDE
    skill = {"content":"# Example","tools":{"x":{}},"files":[{"path":"references/tool-usage.md","content":"a"*1001}]}
    assert skill_review.warnings(skill)[0]["code"]=="usage_too_long"
    skill["files"][0]["content"]="a"*1000
    assert not skill_review.warnings(skill)


@pytest.mark.asyncio
async def test_native_discovery_and_revocation(server):
    db=server.gateway.db
    specs=[*calendar_contract.SPECS,tool_development.SPEC]
    cfg=await tool_policy.settings(db,"first")
    d=tool_policy.Dispatch(db,"first","general",cfg,specs,compact=True)
    assert set(d.discover)==tool_policy.DEFERRED
    assert d.direct==tool_library.COMMON_SPECS
    items,refs=tool_policy.candidate_catalog({},cfg,native=specs)
    assert len(items)==5 and all(set(item)=={"name","description"} for item in items)
    cal,dev=await d.suggested_tools([refs["calendar_list"],refs["tool_develop"]])
    assert cal["input_schema"] == specs[0]["inputSchema"]
    assert dev["description"] == tool_development.DIRECT_DESCRIPTION
    ok, full=await d.call("tool_describe",{"tool_id":dev["tool_id"]},None)
    assert ok and skill_authoring.GUIDE in json.loads(full)["description"]
    invoked=[]
    async def invoke(name,args):
        invoked.append((name,args))
        return True,"{}"
    args=dict(tool_id=cal["tool_id"],version=cal["version"],arguments={"month":"2030-01"})
    assert (await d.call("tool_call",args,invoke))[0]
    assert not (await d.call("tool_call",dict(args,version="stale"),invoke))[0]
    assert not (await d.call("calendar_list",args["arguments"],invoke))[0]
    for setting in ("always","disabled"):
        rules={args["tool_id"]:{"key":setting}}
        async with db.tx():
            await db.run("INSERT OR REPLACE INTO tool_rules VALUES(?,?,?)",("first",1,json.dumps(rules)))
        assert not (await d.call("tool_call",args,invoke))[0]
        cfg=await tool_policy.settings(db,"first")
        assert "calendar_list" not in tool_policy.candidate_catalog({},cfg,native=specs)[1]
        new=tool_policy.Dispatch(db,"first","general",cfg,specs,compact=True)
        assert (specs[0] in new.direct)==(setting=="always")
    assert invoked == [("calendar_list",args["arguments"])]


@pytest.mark.asyncio
async def test_development_guide_migrates_once_without_touching_user_text(tmp_path):
    from app import keys, general_context as gc
    from app.store import Store

    db = Store(tmp_path)
    await db.open()
    name = "instructions/skill-development.md"
    expected = {}
    try:
        for custom in (None, "", "개인 지침"):
            async with db.tx():
                owner, _ = await keys.issue(db,"test",default_instructions=custom)
                guide = db.general_context.markdown(owner, name)
                current = next(s for s in guide.splitlines() if "references/tool-usage.md" in s)
                old, new = next(iter(gc._AUTHORING_LINES.values()))
                previous = current.replace(new, old)
                assert current != previous
                edited = previous+" 개인 설정"
                db.general_context.write_markdown(owner, name, previous+"\n"+edited)
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                             (owner,gc.AUTHORING_REVISION))
                await db.apply_shared_instructions(owner)
                await keys.rotate(db,owner)
                expected[owner] = current+"\n"+edited
                assert db.general_context.markdown(owner,name) == expected[owner]
        await db.close()
        await db.open()
        for owner, text in expected.items():
            assert db.general_context.markdown(owner,name) == text
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_deferred_developer_requests_use_live_contract(server,monkeypatch):
    from app import sdk_packages
    from test_tool_development import context

    flow = await context(server, "general")
    async def no_network(*args):
        return {}
    monkeypatch.setattr(sdk_packages,"tool_inventory",no_network)
    d = tool_policy.Dispatch(flow.db,"first","general",await tool_policy.settings(flow.db,"first"),
                             [tool_development.SPEC],authoring=flow,compact=True)
    ok, raw = await d.call("tool_search",dict(query="tool_develop",detail="execution"),None)
    assert ok
    entry, = json.loads(raw)["tools"]
    assert entry["tool_id"] == "gateway.tool_develop"
    async def invoke(name,args):
        assert name=="tool_develop"
        return await flow.call(args)
    ok, raw = await d.call("tool_call",dict(tool_id=entry["tool_id"],version=entry["version"],
                                          arguments={"action":"requests"}),invoke)
    assert ok
    assert json.loads(raw)["skill_template"] == skill_authoring.TEMPLATE
    assert json.loads(raw)["test_contract"] == tool_development.TEST_CONTRACT


def test_no_deferred_native_alias_collision_and_no_non_codex_override():
    tid = "gateway.calendar_create"
    cfg = {"rules":{"skill.fixture":tool_policy.chat_install_rule()}}
    links = {"alias":dict(name="calendar_create",id="skill.fixture",version="opaque",search={"description":"sample"})}
    items,refs=tool_policy.candidate_catalog(links,cfg,native=calendar_contract.SPECS)
    assert "calendar_create" not in refs and len(items)==3
    assert tool_policy.presentation_mode(cfg,tid,"general",False)=="always"
    cfg["automatic"]={tid:["general"]}
    assert tool_policy.presentation_mode(cfg,tid,"general",True)=="always"
    cfg["rules"][tid]={"key":"disabled"}
    assert tool_policy.presentation_mode(cfg,tid,"general",True)=="disabled"


def test_choice_and_installation_precede_long_contracts():
    dev = tool_development
    full = dev.SPEC["description"]
    assert full.startswith(skill_authoring.CHOICE)
    assert full.index(skill_authoring.REGISTRATION) < full.index(dev.SDK_BOUNDARY)
    assert full.index("skill_create") < full.index(dev.SOURCE_GUIDANCE)
    assert full.index("Prefer an executable") < full.index("skill_create")
    for piece in (skill_authoring.CHOICE, skill_authoring.REGISTRATION, skill_authoring.GUIDE,
                  dev.TEST_GUIDANCE, dev.SKILL_GUIDE):
        assert full.count(piece) == 1
        assert piece not in dev.guidance([dev.SPEC], registered=True)
    assert dev.TEST_CONTRACT not in full
    assert "requests.test_contract" in full and "tests[i].steps" in dev.TEST_CONTRACT
    assert "skill_create" not in dev.TURN_SPEC["description"]
    assert skill_authoring.CHOICE not in dev.guidance([])
    assert "160" in skill_authoring.TEMPLATE and "160" in skill_authoring.GUIDE


@pytest.mark.asyncio
async def test_skill_choice_guide_upgrade_with_custom_and_empty_keys(tmp_path):
    from app import general_context as gc, keys
    from app.store import Store

    old = {
        "instructions/skill-development.md": '- In General, compare existing skills and tools by purpose, inputs, and outputs before extending one or creating a skill. Before development, edits, restoration, or library registration, state the target and change in chat. The notice needs no response. Request any required approval separately.',
        "instructions/skill-management.md": '- Search with tool_develop before creating a skill, then validate it in the session with build(scope=session), documenting usage and verification in instructions. Determine whether reuse is needed and respect a request to keep it session-only. Check proposals and search before registration. Use promote to move an existing session skill as a whole, and submit for an explicitly requested new permanent installation. Wait for the user to resolve a name collision.',
    }
    db = Store(tmp_path)
    await db.open()
    expected = {}
    try:
        for custom in (None, "", "내가 정한 규칙"):
            async with db.tx():
                owner, _ = await keys.issue(db, "test", default_instructions=custom)
                context = db.general_context
                personal = context.instructions(owner)
                for name, previous in old.items():
                    current = context.markdown(owner, name)
                    assert "separately" in current or "independently" in current
                    edited = previous + " 개인 문구"
                    context.write_markdown(owner, name, previous + "\n" + edited)
                    await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                                 (owner, gc.SKILL_CHOICE_REVISION + ":" + name.split("/")[-1]))
                await db.apply_shared_instructions(owner)
                await keys.rotate(db, owner)
                assert context.instructions(owner) == personal
                for name, previous in old.items():
                    saved = context.markdown(owner, name)
                    assert saved.splitlines()[0] in (gc.KEY_DEFAULTS / name).read_text().splitlines()
                    assert saved.splitlines()[1:] == [previous + " 개인 문구"]
                    expected[owner, name] = saved
        await db.close()
        await db.open()
        for (owner, name), saved in expected.items():
            assert db.general_context.markdown(owner, name) == saved
    finally:
        await db.close()
