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
