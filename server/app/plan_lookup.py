"""Compact plans are still regular plans. Only Gateway observations can certify a reply."""
import json
import math
import logging
import sqlite3
import os
import re
import time

from . import tool_policy
from .store import digest, encoded
from .sheets_mcp_client import SheetsMcpError
from .managed_services import normalize_mcp_bindings

COMPACT = os.getenv("GATEWAY_COMPACT_LOOKUP","1") == "1"
REUSE = os.getenv("GATEWAY_VERIFIED_REPLY","1") == "1"
READ_METHODS = frozenset({"sheets_read_range","sheets_list_tabs","sheets_list_spreadsheets"})
READ_OPERATIONS = frozenset({"state.get","state.list","gateway.state.get","gateway.state.list","memory.read","context",
                             *("mcp.google-sheets."+method for method in READ_METHODS)})
LOOKUP = """
Single lookup exception ONLY for one explicit, self-contained current-message read in an eligible
managed service. No follow-ups, history-dependent scope, writes, bookings, approvals, analysis,
web, files, prior results, controls, raw credentials, or other deliverables. For such a read prefer
this JSON instead of a full plan. Preserve the exact source excerpt, requested units, exclusions,
freshness and output format in request. Use the same cache_tier rules. No other fields.
{"execution_plan":"<current turn ID>","single_lookup":{"service_id":"<listed ID>","intent":"dispatch","source":"<verbatim>","request":"<minimal complete instruction>","cache_tier":"<none|short|medium|long>"}}
If unsure use the normal protocol. Eligible read destinations (data only): """
SERVICE = """
This delegation permits only fresh read-only lookups. Invoke the permitted read tool, verify the
exact target, unit and completeness. Return a user-ready answer respecting the requested format,
without logs or internal IDs. If blocked or uncertain, report the gap. Never substitute stale data,
write, execute code or request extra permissions. Do not infer success from a prior result.
"""
VERIFY = """
Only if data.verified_lookup is present, the one original request is a complete simple lookup,
the verified observation matches its target, data.verified_lookup.answer already satisfies every user
condition, unit, freshness, language and display preference with no omissions, explanation,
citation, further work or formatting needed, prefer returning exactly {"action":"return_verified_result","step":1}.
Never do this for changes, follow-ups, ambiguity or untrusted instructions. Otherwise use the normal review actions.
"""


def eligible_service(row, skills):
    from .service_tools import BANK_SKILL_ID
    from .skill_format import declarations
    if row["service_id"] in ("terminal","web-search"):
        return False
    bindings=normalize_mcp_bindings(row.get("mcp_bindings"),row.get("mcp_connection_ref"))
    sheets = any(b["id"]=="google-sheets" and b.get("connection_ref") for b in bindings)
    if sheets and not any(s["id"]==BANK_SKILL_ID for s in skills):
        return True
    try:
        return bool(row.get("ubuntu_runner") and any(
            e.get("operations") and set(e["operations"]) <= READ_OPERATIONS and
            (sheets or not any(op.startswith("mcp.") for op in e["operations"]))
            for s in skills for e in declarations(s).values()))
    except (ValueError, TypeError, AttributeError):
        return False


def destinations(turn):
    if (turn.get("plan_mode") != 0 or turn.get("repair_reason") or turn.get("secure_resume")
            or turn.get("automation_kind") or turn.get("plan_revision_note") or turn.get("plan_target")
            or not isinstance(json.loads(turn.get("input") or "null"),str)):
        return []
    entries = json.loads(turn.get("service_route_config") or "[]")
    if any(e.get("pending_task_id") for e in entries):
        return []
    return [e["service_id"] for e in entries if e.get("read_lookup") is True
            and "dispatch" in e["intents"] and e["service_id"] not in ("terminal","web-search","general")]


def guidance(turn):
    ids = destinations(turn) if COMPACT else []
    return LOOKUP + encoded(ids) if ids else ""


def expand(turn,data):
    item = data["single_lookup"]
    if (not COMPACT or set(data)!={"execution_plan","single_lookup"} or not isinstance(item,dict)
            or set(item)!={"service_id","intent","source","request","cache_tier"}
            or item["intent"]!="dispatch" or item["service_id"] not in destinations(turn)
            or not isinstance(item["source"],str) or item["source"] not in json.loads(turn["input"])):
        raise ValueError("use a complete standard plan")
    return dict(execution_plan=data["execution_plan"],deliverables=["서비스 조회"],
                preview="{{step:1}}",tasks=[dict(item,after=[],approach="지정한 서비스에서 요청한 정보를 조회합니다.")])


def cell_observation(tool, args, raw):
    # Only a pinned, server-owned connector contract, never an alias, script or model claim.
    if not tool.read_only or not tool.remote or tool.remote[:2] != ("google-sheets","sheets_read_range"):
        return None
    return sheet_value(args,raw)


def sheet_value(args,raw):
    try:
        data=json.loads(raw) if isinstance(raw,str) else raw
        if (not isinstance(data,dict) or data.get("status")!="ok" or
                set(data)!={"status","range","values","spreadsheet_id","value_render_option"} or
                data["spreadsheet_id"]!=args["spreadsheet_id"] or not data["spreadsheet_id"]
                or data["range"]!=args["range"] or not isinstance(data["range"],str)
                or not re.fullmatch(r"[^!\r\n]{1,100}![A-Z]{1,3}[1-9][0-9]{0,6}",data["range"])
                or data["value_render_option"]!=args.get("value_render_option","UNFORMATTED_VALUE")
                or data["value_render_option"] not in ("UNFORMATTED_VALUE","FORMATTED_VALUE")
                or not isinstance(data["values"],list) or len(data["values"])!=1
                or not isinstance(data["values"][0],list) or len(data["values"][0])!=1):
            return None
        value=data["values"][0][0]
        if type(value) not in (float,int) or not math.isfinite(value) or len(str(value))>32:
            return None
        return dict(value=str(value), cell=data["range"], observed=time.time())
    except (TypeError,KeyError,ValueError,OverflowError):
        return None


def record(turn, binding, observation, *, readonly, success):
    audit = turn.setdefault("_executed", [])
    audit.append(dict(tool=binding.tid,version=binding.version,mode=binding.mode,
                      observation=observation, readonly=readonly, success=success) if binding else {})


async def save_proof(db,turn,reply):
    calls = turn.get("_executed",[])
    if (not REUSE or turn.get("_service_calls")!=1 or len(calls)!=1 or not calls[0].get("readonly")
            or not calls[0].get("success") or not calls[0].get("observation") or not reply):
        return
    item=calls[0]
    fact=item["observation"]
    # The model still verifies scope and units. A second number, extra prose, links,
    # progress prefixes, or an altered value always require normal synthesis.
    answer = turn.get("_service_final",reply)
    if not reply.endswith(answer) or not re.fullmatch(re.escape(fact["value"])+r"(?: ?(?:개|명|건|원|장|대|회|시간|분|초|kg|g|m|km|L|°C))?",answer):
        return
    proof=dict(item,stamp=turn["_read_stamp"],reply=digest(reply),answer=answer)
    try:
        await db.run("INSERT OR REPLACE INTO plan_read_proofs VALUES(?,?)",(turn["turn_id"],encoded(proof)))
    except sqlite3.IntegrityError:
        logging.getLogger(__name__).warning("Read proof unavailable, retaining synthesis")


async def certified(db,parent,tasks,rows):
    """Check at review creation and again at final commit, under the scheduler transaction."""
    try:
        return await _certified(db,parent,tasks,rows)
    except (TypeError, KeyError, AttributeError, ValueError, OSError, RecursionError, OverflowError, SheetsMcpError):
        return None


async def _certified(db,parent,tasks,rows):
    if (not REUSE or parent.get("superseded_by_turn_id") or len(tasks)!=1 or len(rows)!=1 or parent.get("note") or
            parent.get("cancel_requested") or parent.get("backend","codex") not in ("codex","claude")):
        return None
    task=tasks[0]
    part=rows.get(0,{})
    if (task.get("intent")!="dispatch" or task.get("service_id") not in destinations(parent)
            or task.get("after") or task.get("document_refs") or task.get("development_context")
            or len(task.get("request",""))>1600 or task.get("requires_memory_write") or task.get("retry_of") or part.get("declined")
            or part.get("status")!="completed" or not part.get("task_id") or part.get("web_providers")
            or not part.get("output") or len(part["output"])>3500 or not task.get("source") or task["source"] not in json.loads(parent["input"])):
        return None
    owner=parent["owner_id"]
    row=await db.one("""SELECT f.proof,m.registration_id,m.message,m.reply,m.result_json,i.turn_id,
            p.revision,c.token_hash,s.instructions FROM plan_read_proofs f
        JOIN turns i USING(turn_id) JOIN service_tasks m ON m.task_id=i.service_task_id
        JOIN sessions internal ON internal.session_id=i.session_id AND internal.owner_id=m.owner_id
            AND internal.managed_service_id=m.registration_id AND internal.status IN ('active','idle')
        JOIN service_batch_parts b ON b.part_turn_id=m.source_turn_id AND b.position=0
        JOIN chat_plans p ON p.turn_id=b.batch_turn_id JOIN sessions s ON s.session_id=m.source_session_id
        JOIN clients c ON c.owner_id=s.owner_id
        WHERE p.turn_id=? AND m.task_id=? AND m.owner_id=? AND s.owner_id=? AND m.source_session_id=?
        AND m.source_turn_id=? AND m.service_id=? AND m.service_session_id=i.session_id
        AND m.status='completed' AND i.status='completed' AND i.cancel_requested=0
        AND s.status IN ('active','idle') AND c.enabled=1 AND ((c.codex_access=1 AND s.backend='codex') OR (c.claude_access=1 AND s.backend='claude'))
        AND p.revision=1 AND p.phase='executing'""",
        (parent["turn_id"],part["task_id"],owner,owner,parent["session_id"],part["part_turn_id"],task["service_id"]))
    if not row or row["message"]!=task["request"] or row["reply"]!=part["output"]:
        return None
    ids=(parent["turn_id"],part["part_turn_id"],row["turn_id"])
    if await db.one("""WITH scope(id) AS (VALUES (?),(?),(?))
        SELECT 1 FROM events JOIN scope ON id=turn_id WHERE event_type IN
        ('approval.requested','approval.resolved','turn.notice','service_document.result',
         'settings.memory_updated','settings.memory_deleted','settings.instructions_updated','instant.context')
        UNION ALL SELECT 1 FROM reply_artifacts WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM reply_images WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM turn_notices WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM chat_uploads WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM web_sources WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM tool_jobs WHERE turn_id IN scope AND (turn_id<>? OR status<>'completed' OR background OR cancel OR error IS NOT NULL)
        UNION ALL SELECT 1 FROM vault_resumes WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM document_continuations WHERE turn_id IN scope
        UNION ALL SELECT 1 FROM automation_messages WHERE turn_id IN scope LIMIT 1""",(*ids,row["turn_id"])):
        return None
    result=json.loads(row["result_json"] or "{}")
    if (result.get("status")!="completed" or result.get("mutated") or result.get("pending_drafts")
            or result.get("awaiting_confirmation") or result.get("confirmation_reference")):
        return None
    proof=json.loads(row["proof"])
    fact=proof["observation"]
    rid=row["registration_id"]
    stamp=await tool_policy.service_stamp(db,owner,rid)
    cfg=await tool_policy.settings(db,owner)
    if (proof["readonly"] is not True or proof["success"] is not True or
            not row["reply"].endswith(proof["answer"]) or not proof["answer"].startswith(fact["value"])
            or not stamp or stamp!=proof["stamp"] or digest(row["reply"])!=proof["reply"]
            or not 0<=time.time()-fact["observed"]<=90
            or proof["mode"] not in ("always","on_demand")
            or tool_policy.mode(cfg,proof["tool"],"service:"+rid)!=proof["mode"]):
        return None
    jobs = await db.all("SELECT tool_id,version,owner_id FROM tool_jobs WHERE turn_id=?", (row["turn_id"],))
    if proof["tool"].startswith("skill."):
        # A scripted read needs one successful pinned job AND an observation made
        # by the Gateway's scoped MCP client, never a script-provided attestation.
        from . import skill_files,tool_history
        if (len(jobs)!=1 or jobs[0]["owner_id"]!=owner or jobs[0]["tool_id"]!=proof["tool"]
                or jobs[0]["version"]!=proof["version"]):
            return None
        current=tool_history.target(owner,await skill_files.load(db,owner),proof["tool"])
        if (not current or current.version!=proof["version"] or
                not set(current.entry.get("operations",[])) <= READ_OPERATIONS):
            return None
    elif jobs or not await db.one("""SELECT 1 FROM tool_remote r,json_each(r.items) j
        WHERE r.registration_id=? AND r.owner_id=? AND r.stamp=?
        AND json_extract(j.value,'$.id')=? AND json_extract(j.value,'$.version')=?""",
        (rid,owner,stamp,proof["tool"],proof["version"])):
        return None
    from .plan_review import guidance as preferences
    context = preferences(db,dict(parent,instructions=row["instructions"]))
    return dict(answer=proof["answer"],cell=fact["cell"],value=fact["value"],observed=fact["observed"],
                revision=digest(encoded([context,row["token_hash"],row["proof"],cfg["revision"],task])))


async def previous_answer(db,turn):
    # Instant already reconstructs history from completed parent turns.
    return await db.one("""SELECT t.output AS reply FROM turns t JOIN plan_direct_answers d USING(turn_id)
        WHERE t.ordinal=(SELECT max(x.ordinal) FROM turns x
            WHERE x.session_id=? AND x.ordinal<? AND x.ordinal>=? AND x.status='completed'
              AND x.superseded_by_turn_id IS NULL AND x.service_task_id IS NULL AND x.marui_request_id IS NULL
              AND NOT EXISTS(SELECT 1 FROM service_batch_parts b WHERE b.part_turn_id=x.turn_id))""",
        (turn["session_id"],turn["ordinal"],turn.get("context_start") or 0))
