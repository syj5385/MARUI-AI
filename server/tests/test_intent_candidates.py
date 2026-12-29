"""Local fixtures only. No live models, vault or skill execution."""
import json
import pytest
from app import preflight, schedules, tool_policy
from test_gateway import server


def test_projection_ignores_hidden_direct_and_ambiguous_names():
    names = ["ok", "disabled", "unlinked", "direct", "twice", "twice"]
    links = {str(i): dict(id=str(i), name=n, version="v1", search={"description": "x"*200},
                          spec={"inputSchema": {"secret": "absent"}}) for i, n in enumerate(names)}
    cfg = dict(rules={tid: tool_policy.chat_install_rule() for tid in links})
    cfg["rules"]["1"]["general"] = "disabled"
    cfg["rules"]["2"]["links"] = []
    cfg["rules"]["3"]["key"] = "always"
    catalog, refs = tool_policy.candidate_catalog(links, cfg)
    assert catalog == [dict(name="ok", description="x"*160)]
    assert refs == {"ok": ("0", "v1")}


def test_bad_optional_hints_do_not_drop_memory_or_schedule():
    intent = schedules.Intent(action="schedule", topics=["note.md"], tool_candidates="invalid")
    assert intent.tool_candidates == [] and intent.topics == ["note.md"] and intent.action == "schedule"
    refs = {k: ("id"+k, "v") for k in "abcd"}
    request = schedules.Classification(None, [], {}, "", refs)
    assert request.selected_tools(["bad", "c", "c", "a", "b", "d"]) == [refs[k] for k in "cab"]
    assert request.selected_tools([]) == []


def test_candidate_projection_is_bounded_and_sent_on_followup():
    links = {str(i): dict(id=str(i), name="a"+str(i), version="v1", search={"description":"가"*200})
             for i in range(200)}
    cfg = dict(rules={tid: tool_policy.chat_install_rule() for tid in links})
    catalog, refs = tool_policy.candidate_catalog(links, cfg)
    assert 0 < len(catalog) == len(refs) < 200
    assert len(tool_policy.encoded(catalog).encode()) <= tool_policy.EXECUTION_BYTES
    state = preflight.Snapshot((), "", "", (), "", 0)
    data = {"history": [{"at":"now", "assistant":"reply"}], "tool_catalog": catalog}
    assert json.loads(preflight.incremental_input(data, state, state))["tool_catalog"] == catalog


@pytest.mark.asyncio
async def test_candidates_are_hints_with_live_access_checks(server):
    db = server.gateway.db
    tid = "service.example"
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES(?,?,?)",
                     ("first", 1, json.dumps({tid: tool_policy.chat_install_rule()})))
    cfg = await tool_policy.settings(db, "first")
    specs = [dict(name="alias", description="Read", inputSchema={"type": "object"})]
    bindings = {"alias": dict(id=tid, version="v1", name="read")}
    dispatch = tool_policy.Dispatch(db, "first", "general", cfg, specs, bindings)
    assert await dispatch.suggested_tools([(tid, "stale"), ("other", "v1")]) == []
    assert not dispatch.sent_details
    refs = [(tid, "v1")]
    assert await tool_policy.Dispatch(db, "first", "service:x", cfg, specs, bindings).suggested_tools(refs) == []
    hints = await dispatch.suggested_tools(refs)
    assert hints[0]["input_schema"] == specs[0]["inputSchema"]
    assert hints[0]["tool_id"] == tid and hints[0]["version"] == "v1"
    async with db.tx():
        await db.run("UPDATE tool_rules SET rules='{}' WHERE owner_id='first'")
    assert await dispatch.suggested_tools(refs) == []
