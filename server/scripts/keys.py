"""Issue, rotate, list and revoke API keys from the operator's terminal."""
import argparse
import asyncio
import getpass
import os
import sys

from app.keys import can_approve_service_terminal, issue, remember_original, revoke, rotate
from app.store import Store
from app.web_login import PASSWORD_MAX, PASSWORD_MIN, set_password


def purpose_label(value):
    value = value.strip()
    if not value or not value.isprintable():
        raise argparse.ArgumentTypeError("purpose must be non-empty printable text")
    return value


async def manage(args):
    if args.action == "web-password":
        if not sys.stdin.isatty():
            raise SystemExit("Run this command in an interactive terminal.")
        password = getpass.getpass("Web console password: ")
        if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX or not password.strip():
            raise SystemExit(f"Enter a password of {PASSWORD_MIN}–{PASSWORD_MAX} characters.")
        if password != getpass.getpass("Confirm web console password: "):
            raise SystemExit("The passwords do not match.")
        db = Store()
        await db.open()
        try:
            await set_password(db, password)
        finally:
            await db.close()
        print("Web console password saved. Existing browser sessions have been signed out.")
        return

    db = Store()
    await db.open()
    try:
        if args.action == "purge-revoked":
            async with db.tx():
                owners = await db.all("SELECT owner_id FROM clients WHERE enabled=0")
                removed = 0
                for row in owners:
                    if await revoke(db, row["owner_id"]):
                        removed += 1
            print(f"Deleted {removed} of {len(owners)} revoked keys and their Gateway records.")
            return
        async with db.tx():
            if args.action == "remember-original":
                raw = sys.stdin.readline(257).strip()
                owner = await remember_original(db, raw) if raw.startswith("gw_") else None
                if owner is None:
                    raise SystemExit("No active Gateway key matches the supplied original")
                print("Original preserved:", owner)
                return
            if args.action == "list":
                configured_owner = os.getenv("ANTIGRAVITY_OWNER_ID")
                for row in await db.all("""
                    SELECT owner_id, role, enabled, purpose, antigravity_access, codex_access, shell_access
                    FROM clients WHERE enabled=1 ORDER BY created_at
                """):
                    has_access = row["enabled"] and (row["antigravity_access"] or row["owner_id"] == configured_owner)
                    print(row["owner_id"], row["role"], "enabled" if row["enabled"] else "revoked",
                          row["purpose"] or "미지정", "antigravity" if has_access else "-",
                          "codex" if row["enabled"] and row["codex_access"] else "-",
                          "service-terminal" if row["enabled"] and can_approve_service_terminal(row) else "-", sep="\t")
                return
            if args.action in {"allow-antigravity", "deny-antigravity"}:
                allow = args.action == "allow-antigravity"
                if not allow and args.owner_id == os.getenv("ANTIGRAVITY_OWNER_ID"):
                    raise SystemExit("This key is configured by ANTIGRAVITY_OWNER_ID in .env")
                row = await db.one("SELECT enabled, codex_access FROM clients WHERE owner_id=?", (args.owner_id,))
                if row and row["enabled"] and not allow and not row["codex_access"]:
                    raise SystemExit("Antigravity is the key's only backend. Revoke the key or change its permissions in the web console.")
                updated = await db.run(
                    "UPDATE clients SET antigravity_access=? WHERE owner_id=? AND (enabled=1 OR ?=0)",
                    (int(allow), args.owner_id, int(allow)),
                )
                if not updated:
                    raise SystemExit("Owner ID not found or key revoked")
                print(args.owner_id, "antigravity" if allow else "antigravity-disabled")
                return
            if args.action == "create":
                owner, token = await issue(
                    db, args.purpose, role=args.role, antigravity=args.antigravity, shell=args.shell,
                    marui_execution=args.marui_execution,
                )
            else:
                owner = args.owner_id
                if not await db.one("SELECT 1 FROM clients WHERE owner_id=?", (owner,)):
                    raise SystemExit("Unknown owner ID")
                if args.action == "revoke":
                    if not await revoke(db, owner):
                        raise SystemExit("A conversation using this key is still in progress. Retry when it finishes.")
                else:
                    token = await rotate(db, owner)
        if args.action == "revoke":
            print(owner, "deleted")
        else:
            print(owner)
            print(token)
    finally:
        await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("purge-revoked", help="Delete previously revoked keys and their Gateway records")
    actions.add_parser("web-password")
    actions.add_parser("remember-original", help="Securely store an existing key read from stdin")
    create = actions.add_parser("create")
    create.add_argument("--role", choices=("user", "operator"), default="user")
    create.add_argument("--purpose", type=purpose_label, help="Label identifying where this key is used")
    create.add_argument("--antigravity", action="store_true", help="Allow access to the signed-in Antigravity account")
    create.add_argument("--shell", action="store_true", help="Allow the key to approve service code execution on the Ubuntu runner")
    create.add_argument("--marui-execution", action="store_true", help="Allow external requests to run on Marui")
    for name in ("rotate", "revoke", "allow-antigravity", "deny-antigravity"):
        actions.add_parser(name).add_argument("owner_id")
    asyncio.run(manage(parser.parse_args()))
