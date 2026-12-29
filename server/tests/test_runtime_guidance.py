"""Exercise the actual default lines and the general-chat rendering path."""
import pytest

from app import context_guides, markdown_edit as md, memory_language, reply_preferences, task_progress
from app.general_context import AGENTS, KEY_DEFAULTS
from app.service import general_base_messages
from app.store import digest


DEFAULTS = (KEY_DEFAULTS / AGENTS).read_text(encoding="utf-8")
RULES = {line: context_guides.RUNTIME_RULES[digest(line)] for line in DEFAULTS.splitlines()
         if digest(line) in context_guides.RUNTIME_RULES}
TOOLS = [md.PERSONAL_SPEC, task_progress.SPEC]


def ordinary_turn():
    return dict(_lean=True, phase_guidance=reply_preferences.PREFERENCE.format(channel="general chat"),
                memory_write_guidance=memory_language.guidance("conversation"))


def test_runtime_dedup_keeps_personal_edits_fences_and_stored_source():
    assert len(RULES) == len(context_guides.RUNTIME_RULES) == 7
    edited = "".join(line + " 개인 설정\r\n" for line in RULES)
    fenced = "~~~md\n" + "\n".join(RULES) + "\n~~~\n"
    raw = DEFAULTS + "\n" + edited + fenced
    result = context_guides.prepare(ordinary_turn(), raw, TOOLS)
    assert result.endswith(edited + fenced)
    assert all(result.splitlines().count(line) == 1 for line in RULES)
    assert (KEY_DEFAULTS / AGENTS).read_text(encoding="utf-8") == DEFAULTS
    assert context_guides.prepare(ordinary_turn(), result, TOOLS) == result
    assert context_guides.prepare(ordinary_turn(), raw, []) == raw
    assert all(line in context_guides.prepare({}, DEFAULTS, TOOLS) for line in RULES)


@pytest.mark.parametrize("missing,retained", [
    ("phase_guidance", {"reply"}), ("memory_write_guidance", {"language"}),
    ("report", {"progress"}), ("partial", {"sections", "progress"}), ("none", set()),
])
def test_suppression_only_when_guidance_is_covered(missing, retained):
    turn = ordinary_turn()
    turn.pop(missing, None)
    tools = TOOLS
    if missing == "report":
        tools = [md.PERSONAL_SPEC]
    if missing == "partial":
        tools = [dict(spec, description="partial") for spec in TOOLS]
    core = context_guides.prepare(turn, DEFAULTS, tools)
    for line, kind in RULES.items():
        assert (line in core.splitlines()) == (kind in retained)
    help_text = md.document_help(tools)
    messages = general_base_messages(core, "", documents={}, catalog=[], document_help=help_text)
    model_view = help_text + "\n".join(messages.values())
    assert model_view.count(md.MEMORY_LOOKUP) == 1
    assert model_view.count(md.TOOL_DISCOVERY_ORDER) == 1


def test_report_and_reply_contracts_keep_limits_and_card_delivery():
    assert task_progress.has_report_contract(TOOLS)
    assert not task_progress.has_report_contract([dict(task_progress.SPEC, description="partial")])
    for phrase in ("15 minutes", "5-minute expiry", "without replaying writes", "private data"):
        assert phrase in task_progress.GENERAL_GUIDANCE
    for phrase in ("USER.md", "display_block", "download_block", "without rerunning actions",
                   "one short sentence", "numbered Markdown list", "approval"):
        assert phrase in " ".join(ordinary_turn()["phase_guidance"].split())
