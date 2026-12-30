"""Per-package tool usage is never a global routing rule or a permission grant."""
import json
from pathlib import Path

import pytest

from app import (chat_plan, context_guides, general_context, keys, markdown_edit, scheduled_tools,
                 service, skill_files, skill_format, tool_development, tool_history, tool_policy)
from app.store import Store
from test_gateway import KEY, server, session
from test_tool_execution import demo


GUIDES = Path(__file__).resolve().parents[1] / "examples" / "skill-guides"


def usage(name):
    return (GUIDES / name / skill_format.USAGE_PATH).read_text().strip()


def package(name, text):
    obj = demo()
    obj["name"] = name
    obj["files"].extend([
        {"path": skill_format.USAGE_PATH, "content": text},
        {"path": "references/private-notes.md", "content": "UNRELATED_REFERENCE"},
    ])
    return obj


@pytest.mark.asyncio
async def test_only_available_packages_expose_guides(server):
    path = await session(server)
    db = server.gateway.db
    guides = [usage("budget"), usage("home-automation"), usage("video")]
    assert all(0 < len(text) <= skill_format.USAGE_LIMIT for text in guides)
    payload = [package(f"Example{i}", text) for i, text in enumerate(guides)]
    response = await server.put("/v1/skills", headers=KEY, json={"revision":0, "skills":payload})
    assert response.is_success, response.text
    raw = await skill_files.stored_json(db, "first")
    assert not any(text in service.key_skill_context(raw) for text in ("# Ledger","# Home devices","RTSP"))
    scripts = list(tool_history.scripts("first", json.loads(raw)))
    assert len(scripts) == 3
    ids = [script.tool_id for script in scripts]
    rules = {tid:dict(links=["general"], general=mode)
             for tid,mode in zip(ids, ["on_demand","always","disabled"])}
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES('first',1,?)", (json.dumps(rules),))
    cfg = await tool_policy.general_settings(db,"first")
    links = tool_policy.linked_scripts("first",raw,cfg,"general")
    assert not tool_policy.linked_scripts("second",raw,cfg,"general")
    catalog, refs = tool_policy.candidate_catalog(links,cfg)
    assert "# Ledger" not in json.dumps(catalog, ensure_ascii=False)
    dispatch = tool_policy.Dispatch(db,"first","general",cfg,[e["spec"] for e in links.values()],links)
    direct = json.dumps(dispatch.direct,ensure_ascii=False)
    assert "# Home devices" in direct and "# Ledger" not in direct and "RTSP" not in direct
    ok, summary = await dispatch.call("tool_search",{"query":"Example0"},None)
    assert ok and ids[0] in summary and "# Ledger" not in summary
    ok, detail = await dispatch.call("tool_search",{"query":"Example0","detail":"execution"},None)
    assert ok and json.loads(detail)["tools"][0]["skill_usage"] == guides[0]
    assert "UNRELATED_REFERENCE" not in direct + detail
    for i in (0,1):
        ok, body = await dispatch.call("tool_describe",{"tool_id":ids[i]},None)
        assert ok and json.loads(body)["skill_usage"] == guides[i]
        assert json.loads(body)["version"] == scripts[i].version
    ok, denied = await dispatch.call("tool_describe",{"tool_id":ids[2]},None)
    assert not ok and "RTSP" not in denied
    choices = await scheduled_tools.agent_choices(db,"first",path.split("/")[-1])
    assert {item.get("skill_usage") for item in choices} == set(guides[:2])
    async with db.tx():
        await db.run("UPDATE tool_rules SET rules='{}' WHERE owner_id='first'")
    ok, denied = await dispatch.call("tool_describe",{"tool_id":ids[0]},None)
    assert not ok and "# Ledger" not in denied


def test_guide_limits_and_general_instructions():
    item = package("custom","x" * (skill_format.USAGE_LIMIT+1))
    item["id"]="example"
    script, = tool_history.scripts("owner",[item])
    assert skill_format.USAGE_PATH in skill_format.tool_usage(script)
    item["files"][-2]["encoding"]="base64"
    assert not skill_format.tool_usage(script)
    assert "smart-home" not in context_guides.TOPICS
    instructions = [general_context._legacy_agent, *general_context.ENGLISH_SHARED_RULES,
                    chat_plan.guidance({"turn_id":"t","plan_mode":True}),
                    tool_development.SPEC["description"], tool_development.guidance([tool_development.SPEC])]
    assert not any(word in text for text in instructions for word in
                   ("스마트홈","가계부","# Home devices","# Ledger","장부","SmartThings","camera status","device-side","RTSP"))


@pytest.mark.asyncio
async def test_only_unedited_defaults_migrate_once(tmp_path):
    db = Store(tmp_path)
    await db.open()
    old = "- Before temporary device activation, verify the timing units and off action, then submit both actions as one sequence. If the selected route cannot turn it off, explain before activating. Model waiting cannot guarantee shutoff. Verify final state independently of the command receipt before considering a retry."
    custom = old + " 개인 문구 유지"
    try:
        async with db.tx():
            owners = []
            for raw in (None, "", "사용자 맞춤 지침"):
                owner,_ = await keys.issue(db, "trial",default_instructions=raw)
                owners.append(owner)
                assert "smart-home" not in db.general_context.instructions(owner)
            db.general_context.write_instructions(owner, old+"\n"+custom+"\n")
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision='skill-scoped-guidance-v1'",(owner,))
            await db.run("INSERT OR IGNORE INTO key_instruction_updates VALUES(?,'general-only-guidance-v1')",(owner,))
    finally:
        await db.close()
    for attempt in range(2):
        await db.open()
        try:
            saved = [db.general_context.instructions(o) for o in owners]
            assert old not in saved[-1].splitlines() and saved[-1].count(custom)==1
            assert saved[-1].count("verify the stop mechanism")==1
            turn = {}
            core = context_guides.prepare(turn,saved[-1],[markdown_edit.SPEC])
            assert custom in core and "smart-home" not in turn["_guides"]
            if attempt:
                assert saved == previous
            previous = saved
            async with db.tx():
                for o in owners:
                    await keys.rotate(db,o)
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_decision_guidance_only_on_matching_chat_tools(server):
    await session(server)
    db = server.gateway.db
    payload = [package(f"Result{i}", "Keep this public note.") for i in range(4)]
    for i, obj in enumerate(payload):
        manifest = obj["files"][0]
        scripts = json.loads(manifest["content"])
        fields = {"status": "string", "confirmed": "boolean", "reason": "string"}
        if i == 3:
            fields["confirmed"] = "string"
        scripts["echo"]["output_schema"] = {
            "type": "object", "required": ["status"] if i == 2 else list(fields),
            "properties": {k: {"type": v} for k, v in fields.items()},
        }
        manifest["content"] = json.dumps(scripts)
    saved = await server.put("/v1/skills", headers=KEY, json={"revision": 0, "skills": payload})
    assert saved.is_success, saved.text
    raw = await skill_files.stored_json(db, "first")
    scripts = list(tool_history.scripts("first", json.loads(raw)))
    assert len(scripts) == 4
    rules = {s.tool_id: {"links": ["general"], "general": "always" if i == 1 else "on_demand"}
             for i, s in enumerate(scripts)}
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES('first',1,?)", (json.dumps(rules),))
    cfg = await tool_policy.general_settings(db, "first")
    links = tool_policy.linked_scripts("first", raw, cfg, "general")
    dispatch = tool_policy.Dispatch(db, "first", "general", cfg, [x["spec"] for x in links.values()], links)
    hint = skill_format.DECISION_USAGE
    assert json.dumps(dispatch.direct, ensure_ascii=False).count(hint) == 1
    assert hint not in raw
    for i, script in enumerate(scripts):
        assert skill_format.tool_usage(script) == "Keep this public note."
        ok, result = await dispatch.call("tool_describe", {"tool_id": script.tool_id}, None)
        assert ok
        usage = json.loads(result)["skill_usage"]
        assert usage.endswith("Keep this public note.")
        assert usage.count(hint) == int(i < 2)
    assert hint not in json.dumps(await scheduled_tools.agent_choices(
        db, "first", (await session(server)).split("/")[-1]))
