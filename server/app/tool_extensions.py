"""Durable request-to-install binding. No credential or candidate source is persisted here."""
import json
import time

from .sheets_mcp_client import SheetsMcpError
from .store import digest


def candidate_hash(args):
    fields = {k: v for k, v in args.items() if k not in ("action", "request_id")}
    return digest(json.dumps(fields, sort_keys=True, separators=(",", ":"), allow_nan=False))


async def check_release(db,turn,rid):
    from . import extension_flow as flow,sdk_library
    row=await flow.get(db,rid)
    if not row or not row["release"]:
        return  # Pre-automation review of an existing built-in.
    if (not flow.retryable(row) or not await flow.permitted(db,row)
            or row["owner_id"]!=turn["owner_id"] or row["session_id"]!=turn["session_id"]
            or row["state"]!="resuming" or row["resume_turn"]!=turn["turn_id"]):
        raise SheetsMcpError("tool_binding_changed")
    await sdk_library.check(db,turn["owner_id"],[row["capability"]])


async def claim_install(db, turn, channel, args, proposal_id):
    """Called inside the owner's write transaction, before asking for installation consent."""
    rid = args.get("request_id")
    row = await db.one("""SELECT r.*, i.candidate_hash, i.proposal_id, i.state, i.error,
                i.tool_id, i.version
        FROM tool_extension_requests r LEFT JOIN tool_extension_installs i ON i.request_id=r.id
        WHERE r.id=? AND r.owner_id=? AND r.session_id=? AND r.channel=? AND r.tool_name=?""",
        (rid, turn["owner_id"], turn["session_id"], channel, args["name"]))
    if not row:
        raise SheetsMcpError("gateway_capability_pending")
    fingerprint = candidate_hash(args)
    if row["state"]:
        if row["candidate_hash"] != fingerprint:
            raise SheetsMcpError("tool_binding_changed")
        if row["state"] == "pending":
            raise SheetsMcpError("installation_in_progress")
        previous = {"proposal_id": row["proposal_id"], "status": row["state"],
                    "channel": channel, "request_id": rid, "replayed": True}
        if row["state"] == "installed":
            # A receipt describes a past decision. It never grants a fresh callable handle.
            return True, dict(previous, tool_id=row["tool_id"], version=row["version"],
                              next="Search again to confirm this version is still linked before use.")
        return False, dict(previous, error=row["error"], next="Do not automatically repeat the installation.")
    if row["status"] != "reviewed":
        raise SheetsMcpError("gateway_capability_pending")
    await check_release(db,turn,rid)
    await db.run("""INSERT INTO tool_extension_installs
        (request_id,candidate_hash,proposal_id,turn_id,state,updated)
        VALUES (?,?,?,?,'pending',?)""",
        (rid, fingerprint, proposal_id, turn["turn_id"], time.time()))


async def finish_install(db, proposal_id, *, item=None, error=None):
    await db.run("""UPDATE tool_extension_installs SET state=?,error=?,tool_id=?,version=?,updated=?
        WHERE proposal_id=? AND state='pending'""",
        ("installed" if item else "rejected", error, item.tool_id if item else None,
         item.version if item else None, time.time(), proposal_id))

    from . import extension_flow
    record=await db.one("SELECT request_id FROM tool_extension_installs WHERE proposal_id=?",(proposal_id,))
    if record and (row:=await extension_flow.get(db,record["request_id"])):
        await extension_flow.change(db,row,"installed" if item else "denied","installation")


async def release_claim(db, proposal_id):
    # An invalid draft or failed validation can be corrected. An explicit denial is retained.
    await db.run("DELETE FROM tool_extension_installs WHERE proposal_id=? AND state='pending'", (proposal_id,))
