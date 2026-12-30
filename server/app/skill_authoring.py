"""Model-facing authoring contract and compatibility text for executable builds."""
import json

from . import tool_schema, tool_testing
from .sheets_mcp_client import SheetsMcpError


# Keep the choice before the large SDK and editing contracts. Scope is independent.
CHOICE = (
    "Choose by outcome before writing. Honor an explicit instruction-only or executable request. "
    "Check existing skills and tools first. Reuse a match or extend it within scope. "
    "Use instructions for writing, judgment, formatting or sequencing existing tools. "
    "Prefer an executable for repeatable calculations (even simple formulas with boundaries, units or rounding), "
    "validation, batch or file processing, persistent state and new external actions. "
    "When results must be reproducible implement and test the rule, even if you can solve one example mentally. "
    "Markdown adds context to unrelated chats. Executables cost a tool call. "
    "Choose session vs library separately. Ask only about consequential ambiguity."
)
REGISTRATION = (
    "Announce changes first. For instructions only, use skill_create with name and instructions, "
    "then skill_promote with skill_id and version for library registration. "
    "For executable skills check search and requests before coding. Use build(scope=session) for local use, "
    "promote an existing session tool, or submit a new explicitly requested library tool. "
    "Check proposals and search before installing. Check saved scope and linked_channels. "
    "Report the type, scope and what was actually tested. Structural checks do not prove execution."
)
DECISION_GUIDE = (
    "For new rule-based decisions (thresholds, exceptions, holds or refusals), require status:string, "
    "confirmed:boolean and reason:string in output_schema and return all three on every branch. "
    "Set confirmed=true for authoritative values including zero. Explain the applied rule in the user's "
    "language, particularly minimums and overrides. For holds, refusals and invalid input use false, "
    "omit decision values and provide next_action:string when useful. Test these fields and omissions. "
    "Skip this for plain lookups and instruction-only skills. Preserve existing contracts."
)
GUIDE = (
    DECISION_GUIDE + " "
    "Use requests.skill_template for SKILL.md. Write SKILL.md and references in concise English. Keep exact identifiers and quoted values. Reply in the user's language. "
    "Write YAML name (lowercase hyphenated slug) and description with request phrases. "
    "For build/submit supply full instructions. Front-load the entry's purpose and distinguishing inputs "
    "in its first 160 characters. Group by outcome with required fields and a safe JSON example "
    "marked json tool=entry_name. Document approval, expected results, failures and recovery. "
    "Add references/tool-usage.md only for shared rules missing from the schema (public, up to 1000 characters). "
    "Link long exceptions separately. For cards let the model choose output, check units, totals, missing data "
    "and parity with text. Reuse one staged_html display_block. Never replay uncertain effects. "
    "Check test_coverage and advisory warnings. Keep secrets, identifiers and private data out of examples."
)
CHAT = (
    "Omit code sections for instructions only. Read skill_read before editing. "
    "For behavior changes use one skill_apply with SKILL.md, affected files, examples, tests and declarations. "
    "Preserve personal text, unrelated files and permissions. Re-read saved changes. "
    "Use repair alone for a code fix preserving documented behavior."
)
FIELD = "Full SKILL.md matching requests.skill_template. Include only applicable sections."

# Instructions for filling the sections, never installed as a skill.
TEMPLATE = """---
name: sample-skill
description: Say when to use the skill and what it returns.
---

# Task name

## Scope and prerequisites
Identify the channel, target, connections, packages, permissions, approvals and alternatives.

## Quick start
Map requests to tools, required fields and examples. Put purpose and distinguishing inputs in the first 160 characters of each tool description.
Use references/tool-usage.md for shared, public guidance missing from the schema (up to 1,000 characters). Link longer exceptions separately.

## Procedure
Show how to identify the target, choose branches, supply units and defaults, execute and verify.

## Examples
Pair fictional JSON inputs with expected results. Label the opening fence json tool=entry_name for schema validation. For instructions only, show a request and the response procedure.

## Verification and errors
Test each requirement. Explain failures, unverified paths and when to stop. For new decision tools return status, confirmed and reason on every branch. Preserve confirmed zero values. For unconfirmed results give a reason and any useful next_action without inventing a value. Skip this contract for plain lookups and instruction-only skills.
Distinguish offline tests, acceptance, display and verified external changes.

## Output
Choose a supported format for the request. For cards specify data, units, totals, empty results, errors and evidence. Test consistency with text, denial, uncertain results and restoration without duplicate writes.

## Related files
Link existing scripts, references and assets by relative path where needed.
"""


def _sample_schema(schema):
    # Defaults, constants, enumerations and examples can carry real account IDs.
    shape = {"type": schema.get("type", "object" if "properties" in schema else "string")}
    if "properties" in schema:
        shape["properties"] = {key: _sample_schema(value) for key, value in schema["properties"].items()}
        shape["required"] = schema.get("required", [])
    return shape


def _fields(schema):
    names = [key for key in schema.get("properties", {}) if key.isidentifier() and len(key) <= 64]
    return ", ".join(f"`{key}`" for key in names[:12])


def executable(name, entry):
    """Older clients may omit instructions. Never publish their test inputs or mock responses."""
    schema = entry["input_schema"]
    lines = [f"# {name}", "", "## Prerequisites", entry["description"],
             "Check the connection and execution permissions in this channel."]
    if entry.get("secret_fields"):
        from .secret_contract import binding, local_file
        if local_file(entry):
            lines.append("Local attachments only. No external or LAN access. Never return passwords or original files.")
        if scope:=binding(entry):
            lines.append(f"Use tool_secure_input with binding={scope} in General. Check the exact attachment ref, request approval each time and never schedule this operation.")
        if any(f.get("binding","tool")=="tool" for f in entry["secret_fields"]):
            lines.append("Use the Gateway account bound to the target. Check the version and field mapping on the review card. Resume only approved work. Stop on vault_review_required. After expiry, renewing the link requires a separate execution request.")
    if entry.get("operations"):
        lines.append("tool_sdk_repair_ready confirms offline checks only. Verify the original outcome before any further action.")
        lines.append("Gateway operations include " + ", ".join(entry["operations"]) + ".")
    lines.extend(["", "## Procedure", f"Check the current input schema for `{name}`."])
    if schema.get("required"):
        required = [k for k in schema["required"] if isinstance(k,str) and k in schema.get("properties", {}) and k.isidentifier() and len(k) <= 64]
        if required:
            lines.append("Check required inputs including " + ", ".join(f"`{k}`" for k in required[:12]) + ".")
    if keys := _fields(schema):
        lines.append("Inspect " + keys + " in the schema.")
    lines.append("Call once with verified values within the requested scope.")
    if not entry.get("secret_fields"):
        try:
            sample = tool_testing.sample(_sample_schema(schema))
        except SheetsMcpError:
            sample = None
        if sample is not None and tool_schema.matches(sample, schema):
            raw = json.dumps(sample, ensure_ascii=False, allow_nan=False)
            if len(raw) <= 800:
                lines.extend(["", "## Input example", "Synthetic example only. Use verified values for live calls.",
                              "```json", raw, "```"])
    lines.extend(["", "## Verification and errors"])
    if keys := _fields(entry["output_schema"]):
        lines.append("Check " + keys + " against the output schema.")
    lines.extend(["Distinguish offline tests from live execution. Report verified outcomes only.",
                  "Check missing or invalid inputs. Stop on missing access or denied approval.",
                  "If an external effect is uncertain, check its state without repeating the action.",
                  "", f"[Source]({entry['path']})"])
    return "\n".join(lines)
