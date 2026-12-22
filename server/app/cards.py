"""Card state and narrowly scoped access to the registered household expense workflow."""
import asyncio
import json
import time
from datetime import date, timedelta

from . import key_runner, skill_files
from .service_tools import BANK_SKILL_ID, script_tools, selected_service_skills
from .sheets_mcp_client import SheetsMcpError
from .skill_bridge import SkillBridge, SkillOperations
from .store import encoded


async def read(db, turn, position):
    row = await db.one("SELECT revision,payload FROM card_state WHERE turn_id=? AND position=?", (turn, position))
    return {"revision": row["revision"], "state": json.loads(row["payload"])} if row else {"revision": 0, "state": {}}


async def save(db, turn, position, revision, state):
    if revision == 0:
        return await db.run("INSERT OR IGNORE INTO card_state VALUES (?,?,1,?)", (turn, position, encoded(state)))
    return await db.run("""UPDATE card_state SET revision=revision+1,payload=?
        WHERE turn_id=? AND position=? AND revision=?""", (encoded(state), turn, position, revision))


async def registration(db, owner, session, turn):
    return await db.one("""
        SELECT m.registration_id,m.service_id,m.session_id,m.mcp_connection_ref,m.ledger_ref,
               p.skill_ids,p.mcp_bindings,k.revision
        FROM managed_services m JOIN clients c USING(owner_id)
        JOIN managed_service_profiles p USING(registration_id)
        JOIN skill_catalogs k USING(owner_id)
        JOIN sessions s ON s.session_id=m.session_id AND s.status IN ('active','idle')
        JOIN sessions src ON src.owner_id=m.owner_id AND src.session_id=?
        JOIN turns t ON t.session_id=src.session_id AND t.turn_id=?
        JOIN runner_channels r ON r.owner_id=m.owner_id AND r.channel=CASE WHEN src.instant THEN 'instant' ELSE 'general' END
        WHERE m.owner_id=? AND m.service_id='household-ledger' AND m.enabled=1 AND m.ubuntu_runner=1
          AND c.enabled=1 AND c.runner_enabled=1 AND ((m.backend='codex' AND c.codex_access=1) OR (m.backend='claude' AND c.claude_access=1)) AND r.connected=1
          AND (c.role='operator' OR c.service_development_access=1)
          AND src.status IN ('active','idle','expired') AND src.managed_service_id IS NULL AND src.service_connection_id IS NULL AND t.status='completed' AND t.superseded_by_turn_id IS NULL
    """, (session, turn, owner))


class CardOperations(SkillOperations):
    async def active_service(self):
        async with self.bridge.db.lock:
            current = await registration(self.bridge.db, self.scope[0], self.scope[3], self.bridge.turn["turn_id"])
        return current if current == self.bridge.registration else None


class CardBridge(SkillBridge):
    def bind(self, skill_id, permissions):
        allowed = {"context", "state.get", "state.put", "mcp.google-sheets.sheets_list_spreadsheets",
                   "mcp.google-sheets.sheets_read_range"}
        if self.read_only:
            allowed.difference_update({"state.get", "state.put"})
        if self.confirming:
            allowed.update({"mcp.google-sheets.sheets_batch_update", "mcp.google-sheets.sheets_ensure_row"})
        return CardOperations(self, skill_id, allowed.intersection(permissions))


async def expense(gateway, owner, session, turn, position, operation, body):
    db = gateway.db
    async with db.lock:
        svc = await registration(db, owner, session, turn)
        if not svc:
            raise SheetsMcpError("service_not_active")
        skills = selected_service_skills(await skill_files.stored_json(db, owner), svc)
        profile = await skill_files.ledger_profile(db, owner) if operation == "refresh" else {}
        snapshot = await read(db, turn, position)
    package = [skill for skill in skills if skill["id"] == BANK_SKILL_ID]
    if not package:
        raise SheetsMcpError("skill_operation_denied")
    bridge = CardBridge(db, gateway.memory, gateway.connectors, gateway.session_lock, owner, svc["registration_id"],
                        {"turn_id": turn}, {"source_session_id": session}, None)
    bridge.registration = svc
    bridge.confirming = operation == "confirm"
    bridge.read_only = operation == "refresh"
    runner = key_runner.SkillRunner(db, owner, "service:" + svc["session_id"], asyncio.Event(), timeout_seconds=30)
    tools = script_tools(package, bridge, runner)

    async def call(name, args):
        if name not in tools:
            raise SheetsMcpError("skill_operation_denied")
        result = await tools[name].handler(args)
        if "error" in result:
            raise SheetsMcpError(result["error"])
        return result

    state = snapshot["state"]
    draft = state.get("draft")
    args = body.inputs
    if operation == "refresh":
        if set(args) - {"date", "spreadsheet"}:
            raise SheetsMcpError("invalid_skill_arguments")
        period = await call("skill_1_accounting_period", {"date": args.get("date", "")})
        # Only expose options from this authorized service's own skill.
        prepare = tools.get("ledger_prepare_draft")
        schema = prepare.spec["inputSchema"] if prepare else {}
        properties = schema.get("properties")
        method = properties.get("payment_method") if isinstance(properties, dict) else None
        choices = method.get("enum") if isinstance(method, dict) else None
        methods = [v for v in choices if isinstance(v, str) and v] if isinstance(choices, list) else []
        preferred = [v for v in profile.get("payment_methods", []) if v in methods]
        methods = preferred or methods
        docs = (await call("sheets_list_spreadsheets", {}))["spreadsheets"]
        selected = args.get("spreadsheet") or next((d["spreadsheet_id"] for d in docs if d["is_default"]), "")
        async def month_rows(document):
            data = await call("sheets_read_range", {"spreadsheet": document, "range": period["tab"] + "!A2:I124",
                                                   "value_render_option": "UNFORMATTED_VALUE"})
            rows = data.get("values", [])
            if not rows or len(rows[0]) < 9 or str(rows[0][8]).strip() != period["period_label"]:
                raise SheetsMcpError("sheet_period_mismatch")
            if len(rows) < 23 or rows[22][4:6] != ["결제수단", "정산상태"]:
                raise SheetsMcpError("sheet_schema_mismatch")
            return rows[23:]

        if selected:
            rows = await month_rows(selected)
        else:
            # Bound discovery on large accounts. Only preselect a unique matching layout.
            matches = {}
            if len(docs) <= 3:
                for doc in docs:
                    key = doc["spreadsheet_id"]
                    try:
                        matches[key] = await month_rows(key)
                    except SheetsMcpError as exc:
                        if exc.code not in {"sheet_period_mismatch", "sheet_schema_mismatch", "sheets_api_error"}:
                            raise
                        continue
                    if not doc.get("title"):
                        doc["title"] = period["tab"] + " 공동생활비 · …" + key[-6:]
            if len(matches) != 1:
                return {"documents": docs, "payment_methods": methods, "summary": None}
            selected, rows = next(iter(matches.items()))

        def day(value):
            if type(value) in (int, float) and 1 <= value <= 100000:
                return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
            return str(value)[:24]

        entries = [{"date": day(row[0]), "item": str(row[1])[:120], "amount": row[3]}
                   for row in rows if len(row) >= 4 and type(row[3]) in (int, float)]
        return {"documents": docs, "payment_methods": methods, "selected": selected, "summary": {"period": period["period_label"],
                "total": sum(e["amount"] for e in entries), "recent": entries[-5:][::-1]}}

    if state.get("request") == body.request_id:
        if state.get("inputs") != args or state.get("operation") != operation:
            raise SheetsMcpError("idempotency_conflict")
        return state
    if operation == "prepare":
        if draft or set(args) - {"date","item","category","payment_method","amount","memo","spreadsheet"}:
            raise SheetsMcpError("card_state_conflict")
        if not args.get("amount", "").isascii() or not args["amount"].isdigit() or len(args["amount"]) > 10:
            raise SheetsMcpError("invalid_amount")
        result = await call("ledger_prepare_draft", {**args, "amount": int(args["amount"]), "ledger": "공동생활비"})
        state = {"draft": result, "registration": svc["registration_id"]}
    else:
        if not draft or state["registration"] != svc["registration_id"] or args != {
                "draft_id": draft["draft_id"], "version": str(draft["version"])}:
            raise SheetsMcpError("card_state_conflict")
        key = draft["draft_id"]
        async with db.lock:
            row = await db.one("""SELECT value_json FROM skill_state WHERE owner_id=? AND registration_id=?
                AND skill_id=? AND source_session_id=? AND item_key=?""",
                (owner, svc["registration_id"], BANK_SKILL_ID, session, key))
        current = json.loads(row["value_json"]) if row else {}
        if current.get("entry") != draft["entry"] or current.get("version") != draft["version"]:
            raise SheetsMcpError("draft_version_mismatch")
        if current["status"] == "recorded":
            result = current
        elif operation == "cancel":
            if current["status"] != "cancelled":
                await call("ledger_cancel_draft", {"draft_id": key})
            result = None
        else:
            result = await call("ledger_confirm_draft", {"draft_id": key, "version": draft["version"]})
        state = {}
        if result:
            if result.get("status") == "blocked" and result.get("reason") in (
                    "sheet_capacity_unknown", "sheet_expansion_failed", "sheet_expansion_api_error",
                    "sheet_expansion_permission_denied", "sheet_expansion_unavailable"):
                raise SheetsMcpError(result["reason"])
            if result.get("status") != "recorded" or result.get("sheet", {}).get("verified") is not True:
                raise SheetsMcpError("write_needs_verification")
            state["receipt"] = {"entry": draft["entry"], "range": result["sheet"].get("range"), "at": time.time()}
    state.update(request=body.request_id, inputs=args, operation=operation)
    async with db.tx():
        if not await save(db, turn, position, snapshot["revision"], state):
            raise SheetsMcpError("card_state_conflict")
    return state
