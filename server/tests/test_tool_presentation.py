"""Check the actual built-in wire contracts separately from dispatch."""
from copy import deepcopy
import json

import pytest

from app import (calendar_contract, markdown_edit, notification_tool, schedule_contract,
                 secure_actions, task_progress, tool_development, tool_library, tool_presentation)
from app.backend import TERMINAL_SPEC
from app.general_memory_tools import GENERAL_MEMORY_TOOLS


def general_specs():
    return [*GENERAL_MEMORY_TOOLS, markdown_edit.PERSONAL_SPEC, TERMINAL_SPEC, secure_actions.SPEC,
            notification_tool.SPEC, schedule_contract.GENERAL_SPEC, *calendar_contract.SPECS,
            tool_development.SPEC, task_progress.SPEC, *tool_library.COMMON_SPECS]


def validation(schema):
    """Remove annotations and inline local refs for comparison of these nonrecursive schemas."""
    def visit(x):
        if isinstance(x, list):
            return [visit(v) for v in x]
        if not isinstance(x, dict):
            return x
        if "$ref" in x:
            assert list(x) == ["$ref"]
            return visit(schema["$defs"][x["$ref"].split("/")[-1]])
        return {k: visit(v) for k, v in x.items()
                if k != "$defs" and not (k in ("title", "description") and isinstance(v, str))}
    return visit(schema)


def test_wire_size_and_contracts():
    original = general_specs()
    saved = deepcopy(original)
    before = tool_development.advertised(original)
    after = tool_presentation.compact(before)
    assert len(after) == len(before) == 15
    assert original == saved
    for src, wire in zip(before, after):
        assert (src["name"],src["type"]) == (wire["name"],wire["type"])
        assert validation(src["inputSchema"]) == validation(wire["inputSchema"])
    def size(items):
        return len(json.dumps(items, ensure_ascii=False, separators=(",", ":")))
    assert size(after) < size(before) * .85
    assert after == tool_presentation.compact(tool_development.advertised(original))
    assert after[10] == before[10]
    assert "작업 내역" in after[-1]["description"] and "display_block" in after[-1]["description"]
    assert "download_block" in after[-1]["description"]


def test_keep_calendar_fields_and_reachable_defs():
    listing, create, update, delete = (t["inputSchema"] for t in tool_presentation.compact(calendar_contract.SPECS))
    assert "$defs" not in listing
    assert set(create["$defs"]) == {"Event"}
    assert set(update["$defs"]) == {"Event", "Change"}
    assert set(delete["$defs"]) == {"Change"}
    assert "title" not in create
    assert create["$defs"]["Event"]["properties"]["title"]["maxLength"] == 150
    assert "title" in create["$defs"]["Event"]["required"]
    assert delete["$defs"]["Change"]["required"] == ["event_id","revision","scope","occurrence"]
    assert listing["required"] == ["month"]


def test_document_batch_annotations_and_key_rules():
    original = dict(markdown_edit.PERSONAL_SPEC)
    original["description"] += " Key-specific footer."
    wire, = tool_presentation.compact([original])
    fields = wire["inputSchema"]["properties"]
    nested = fields["changes"]["items"]["properties"]
    assert "description" in fields["path"] and "description" not in nested["path"]
    assert nested["observation"] == fields["observation"]
    assert "description" in original["inputSchema"]["properties"]["changes"]["items"]["properties"]["path"]
    for text in ("Key-specific footer.", markdown_edit.MEMORY_LOOKUP, markdown_edit.SECTION_GUIDANCE,
                 markdown_edit.SECTION_WRITING, "expected_revision"):
        assert text in wire["description"]


@pytest.mark.parametrize("secure", [True,False])
def test_common_help_without_losing_security(secure):
    group = list(tool_library.COMMON_SPECS)
    if secure:
        group.append(secure_actions.SPEC)
    wire = tool_presentation.compact(group)
    text = " ".join(s["description"] for s in wire)
    for rule in (secure_actions.REVIEW_GUIDE, tool_library.JSON_RESULTS, tool_library.EXECUTION_SEARCH):
        assert text.count(rule) == 1
    for key in ("tool_id", "version", "input_schema", "never", "approval"):
        assert key in text.lower()
    if secure:
        for key in ("awaiting_user", "attachment_ref", "binding=session", "attachment_binding_required"):
            assert key in text


def test_custom_tools_and_partial_sets():
    assert tool_presentation.compact(None) is None
    for spec in tool_library.COMMON_SPECS:
        assert tool_library.JSON_RESULTS in tool_presentation.compact([spec])[0]["description"]
    custom = deepcopy(calendar_contract.SPECS[0])
    custom["description"] = "Private tool"
    assert tool_presentation.compact([custom]) == [custom]
    assert tool_presentation.compact([tool_development.SPEC]) == [tool_development.SPEC]
    mobile = dict(schedule_contract.GENERAL_SPEC,description="phone-specific rules")
    assert tool_presentation.compact([mobile])[0]["description"] == mobile["description"]
