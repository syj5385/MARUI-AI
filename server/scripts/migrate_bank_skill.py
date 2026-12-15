"""Move earlier household ledger drafts into the conversation-scoped skill store."""
import argparse
import asyncio
import json
import sqlite3
from pathlib import Path

from app.managed_services import HOUSEHOLD_LEDGER_SERVICE_ID
from app.service_tools import BANK_SKILL_ID
from app.store import DATA, Store, encoded


async def migrate(db, legacy_path=None):
    remote_rows = []
    if legacy_path is not None:
        if not legacy_path.is_file():
            raise FileNotFoundError(legacy_path)
        with sqlite3.connect(legacy_path.as_uri() + "?mode=ro", uri=True) as source:
            source.row_factory = sqlite3.Row
            remote_rows = [dict(row) for row in source.execute("SELECT * FROM ledger_drafts")]
    imported = 0
    skipped = 0
    converted = 0
    async with db.tx():
        local_rows = await db.all("SELECT * FROM ledger_drafts")
        seen = {}
        for row in local_rows + remote_rows:
            key = row["draft_id"]
            prior = seen.get(key)
            if prior is not None and prior != row:
                raise ValueError("Conflicting draft copies in previous databases")
            seen[key] = row
        for row in seen.values():
            owner_id, registration_id, session_id = row["owner_id"], row["registration_id"], row["source_session_id"]
            scope = await db.one("""
                SELECT 1 FROM managed_services m
                JOIN sessions s ON s.owner_id=m.owner_id
                WHERE m.registration_id=? AND m.owner_id=? AND s.session_id=?
            """, (registration_id, owner_id, session_id))
            if not scope:
                skipped += 1
                continue
            value = {
                "version": row["version"],
                "status": "needs_verification" if row["status"] == "recording" else row["status"],
                "transaction_id": row["transaction_id"],
                "entry": json.loads(row["payload_json"]),
                "expires_at": row["expires_at"],
                "created_at": row["created_at"],
            }
            if row["sheet_result_json"]:
                value["sheet"] = json.loads(row["sheet_result_json"])
            imported += await db.run("""
                INSERT INTO skill_state VALUES (?,?,?,?,?,1,?,?) ON CONFLICT DO NOTHING
            """, (owner_id, registration_id, BANK_SKILL_ID, session_id, row["draft_id"], encoded(value), row["updated_at"]))

        services = await db.all("""
            SELECT m.registration_id, m.service_id, p.skill_ids, p.mcp_bindings
            FROM managed_services m LEFT JOIN managed_service_profiles p USING (registration_id)
        """)
        for service in services:
            old_ids = json.loads(service["skill_ids"] or "[]")
            old_bindings = json.loads(service["mcp_bindings"] or "[]")
            if service["service_id"] != HOUSEHOLD_LEDGER_SERVICE_ID and "household-ledger" not in old_bindings:
                continue
            ids = list(dict.fromkeys([*old_ids, BANK_SKILL_ID]))
            bindings = list(dict.fromkeys([item for item in old_bindings if item != "household-ledger"] + ["google-sheets"]))
            if ids == old_ids and bindings == old_bindings:
                continue
            await db.run("""
                INSERT INTO managed_service_profiles(registration_id, skill_ids, mcp_bindings, revision)
                VALUES (?,?,?,1) ON CONFLICT(registration_id) DO UPDATE SET
                    skill_ids=excluded.skill_ids, mcp_bindings=excluded.mcp_bindings, revision=revision+1
            """, (service["registration_id"], encoded(ids), encoded(bindings)))
            converted += 1
    return imported, skipped, converted


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy", type=Path, help="Read-only database from the previous ledger MCP.")
    args = parser.parse_args()
    db = Store(DATA)
    await db.open()
    try:
        imported, skipped, converted = await migrate(db, args.legacy.resolve() if args.legacy else None)
        print(f"Imported drafts: {imported}. Orphaned rows retained in the original databases: {skipped}. Updated services: {converted}.")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
