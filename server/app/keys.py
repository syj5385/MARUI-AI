"""Persistent Gateway key operations shared by the CLI and admin API."""
import hmac
import secrets
import time

from .store import digest, uid


def can_approve_shell(key):
    return key["role"] == "operator" or bool(key["shell_access"])


can_approve_service_terminal = can_approve_shell


def can_approve_general_tools(key):
    return key is not None and key["role"] in {"operator","user"}


async def issue(db, purpose, *, display_name=None, codex=True, antigravity=False, claude=False, shell=False, general_tools=False, role="user",
                default_instructions=None, marui_execution=False):
    owner = uid("owner")
    token = "gw_" + secrets.token_urlsafe(32)
    resolved_name = (display_name or "").strip() or None
    await db.run(
        """INSERT INTO clients (owner_id, token_hash, role, created_at, purpose, display_name, codex_access, antigravity_access, claude_access,
           shell_access, service_development_access, marui_execution, token_ciphertext)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (owner, digest(token), role, time.time(), purpose, resolved_name, int(codex), int(antigravity), int(claude), int(shell),
         int(general_tools), int(marui_execution), db.key_cipher.encrypt(token.encode())),
    )
    db.general_context.initialize_key(owner, default_instructions, rollback=db.rollback_actions)
    await db.apply_shared_instructions(owner, template_seeded=True)
    await db.run("UPDATE workspace_setup SET state='card' WHERE owner_id=?", (owner,))
    return owner, token


async def revoke(db, owner):
    # Caller owns the transaction. The scheduler uses these rows until generation finishes.
    busy = await db.one("""
        SELECT 1 FROM turns JOIN sessions USING (session_id)
        WHERE sessions.owner_id=? AND turns.status IN ('queued','running') LIMIT 1
    """, (owner,))
    if busy:
        return False
    busy_task = await db.one("""
        SELECT 1 FROM service_tasks
        WHERE owner_id=? AND status IN ('queued','running') LIMIT 1
    """, (owner,))
    if busy_task:
        return False
    await db.run("DELETE FROM idempotency WHERE owner_id=?", (owner,))
    await db.run("DELETE FROM ledger_drafts WHERE owner_id=?", (owner,))
    await db.run("DELETE FROM service_tasks WHERE owner_id=?", (owner,))
    await db.run("DELETE FROM sessions WHERE owner_id=?", (owner,))
    await db.run("DELETE FROM managed_services WHERE owner_id=?", (owner,))
    deleted = await db.run("DELETE FROM clients WHERE owner_id=?", (owner,))
    if deleted:
        db.general_context.purge(owner)
    return bool(deleted)


async def rotate(db, owner):
    token = "gw_" + secrets.token_urlsafe(32)
    await db.run("UPDATE clients SET token_hash=?, token_ciphertext=?, enabled=1 WHERE owner_id=?",
                 (digest(token), db.key_cipher.encrypt(token.encode()), owner))
    return token


async def remember_original(db, token):
    token_hash = digest(token)
    row = await db.one("SELECT owner_id FROM clients WHERE token_hash=? AND enabled=1", (token_hash,))
    if not row:
        return None
    await db.run("UPDATE clients SET token_ciphertext=? WHERE owner_id=?",
                 (db.key_cipher.encrypt(token.encode()), row["owner_id"]))
    return row["owner_id"]


def copy_token(db, row):
    token = db.key_cipher.decrypt(row["token_ciphertext"]).decode()
    if not hmac.compare_digest(digest(token), row["token_hash"]):
        raise ValueError("Gateway key copy does not match its current hash")
    return token
