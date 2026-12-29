"""Clone an existing Gateway key (permissions, memory docs, skills, tool library, vault) with fresh BOOTSTRAP.md."""
import argparse
import asyncio
import json
import secrets
import shutil
import time
from pathlib import Path

from app import execution_approval, skill_files, tool_history, vault
from app.general_context import (
    BOOTSTRAP,
    IDENTITY,
    KEY_DEFAULTS,
    PERSONA,
    SOUL,
    PROFILE,
)
from app.store import Store, digest, encoded, uid


COPYABLE_CLIENT_COLUMNS = (
    "role",
    "codex_access",
    "antigravity_access",
    "claude_access",
    "shell_access",
    "service_development_access",
    "default_instructions",
    "marui_execution",
    "ledger_execution",
    "general_tool_approval_mode",
    "runner_enabled",
    "runner_disk_gib",
    "runner_external_network",
    "runner_ram_gib",
    "tool_runner_root",
    "runner_file_access",
)


def purpose_label(value):
    value = value.strip()
    if not value or not value.isprintable():
        raise argparse.ArgumentTypeError("purpose must be non-empty printable text")
    return value


async def _table_exists(db, name):
    return bool(await db.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)))


async def _resolve_source_owner(db, *, source_owner=None, source_purpose=None):
    if source_owner:
        row = await db.one("SELECT * FROM clients WHERE owner_id=? AND enabled=1", (source_owner,))
        if not row:
            raise ValueError(f"Active source key not found for owner_id={source_owner}")
        return row
    if not source_purpose:
        raise ValueError("Provide either source_owner or source_purpose")
    rows = await db.all(
        "SELECT * FROM clients WHERE enabled=1 AND trim(COALESCE(purpose, ''))=? ORDER BY created_at",
        (source_purpose.strip(),),
    )
    if not rows:
        raise ValueError(f"Active source key not found for purpose={source_purpose!r}")
    if len(rows) > 1:
        ids = ", ".join(r["owner_id"] for r in rows)
        raise ValueError(f"Multiple active keys match purpose={source_purpose!r}: {ids}. Use --source-owner.")
    return rows[0]


def _copy_workspace_files(context, src_owner, dst_owner, *, reset_persona=False):
    src_root = context.scope(src_owner)
    dst_root = context.scope(dst_owner)
    dst_root.mkdir(parents=True, mode=0o700, exist_ok=False)
    copied_docs = 0
    if src_root.is_dir():
        for entry in sorted(src_root.rglob("*")):
            rel = entry.relative_to(src_root)
            if rel.parts and rel.parts[0] == ".uploads":
                continue
            target = dst_root / rel
            if entry.is_dir():
                target.mkdir(parents=True, mode=0o700, exist_ok=True)
            elif entry.is_file() and not entry.is_symlink():
                target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
                shutil.copy2(entry, target)
                if entry.suffix == ".md":
                    copied_docs += 1
    (dst_root / "memory").mkdir(parents=True, mode=0o700, exist_ok=True)
    if reset_persona:
        for name in (IDENTITY, SOUL, PROFILE):
            content = (KEY_DEFAULTS / name).read_text(encoding="utf-8").rstrip("\n")
            context.write_markdown(dst_owner, name, content)
    bootstrap_text = (KEY_DEFAULTS / BOOTSTRAP).read_text(encoding="utf-8").rstrip("\n")
    context.write_markdown(dst_owner, BOOTSTRAP, bootstrap_text)
    if not (dst_root / ".initialized").is_file():
        (dst_root / ".initialized").write_text("2", encoding="utf-8")
    return copied_docs


async def clone_key(
    db,
    *,
    purpose,
    source_owner=None,
    source_purpose=None,
    bootstrap_mode="card",
    reset_persona=False,
):
    """Clone all settings, memory documents, skills, tool library state, and vault secrets to a new key."""
    if bootstrap_mode not in ("card", "chat"):
        raise ValueError("bootstrap_mode must be 'card' or 'chat'")

    async with db.tx():
        src = await _resolve_source_owner(db, source_owner=source_owner, source_purpose=source_purpose)
        src_owner = src["owner_id"]
        dst_owner = uid("owner")
        token = "gw_" + secrets.token_urlsafe(32)

        # 1. Insert new client with cloned access flags & settings
        existing_cols = {c["name"] for c in await db.all("PRAGMA table_info(clients)")}
        copy_cols = [c for c in COPYABLE_CLIENT_COLUMNS if c in existing_cols]
        insert_cols = ["owner_id", "token_hash", "enabled", "created_at", "purpose", "token_ciphertext", *copy_cols]
        values = [
            dst_owner,
            digest(token),
            1,
            time.time(),
            purpose,
            db.key_cipher.encrypt(token.encode()),
            *(src[c] for c in copy_cols),
        ]
        placeholders = ", ".join("?" for _ in insert_cols)
        await db.run(f"INSERT INTO clients ({', '.join(insert_cols)}) VALUES ({placeholders})", values)

        # 2. Clone memory workspace files + write fresh initial BOOTSTRAP.md
        db.rollback_actions.callback(db.general_context.purge, dst_owner)
        copied_docs = _copy_workspace_files(
            db.general_context,
            src_owner,
            dst_owner,
            reset_persona=reset_persona,
        )

        # Configure workspace_setup so first login triggers bootstrap in General chat
        setup_state = "card" if bootstrap_mode == "card" else "new"
        await db.run(
            """INSERT OR REPLACE INTO workspace_setup(owner_id, state, session_id, revision, last_turn, pending)
               VALUES (?, ?, NULL, 0, NULL, NULL)""",
            (dst_owner, setup_state),
        )

        # 3. Clone key-level preferences & permissions
        for table, cols in (
            ("workspace_permissions", ("rules",)),
            ("key_instruction_updates", ("revision",)),
            ("memory_language_settings", ("language",)),
            (
                "general_cache_settings",
                (
                    "enabled",
                    "service_session_cache_enabled",
                    "disabled_service_ids",
                    "updated_at",
                ),
            ),
            ("general_model_settings", ("default_backend", "default_model", "default_reasoning_effort",
                                        "auxiliary_backend", "auxiliary_model", "auxiliary_reasoning_effort")),
            ("chat_attachment_settings", ("limit_mib",)),
            ("calendar_filters", ("personal", "tools")),
            ("first_use_settings", ("operations",)),
            ("tool_development_settings", ("retries", "service_register")),
            ("tool_optimization_settings", ("policy", "next_run")),
            ("service_tool_switch", ("enabled",)),
            ("marui_routing_skills", ("policy",)),
            ("runner_channels", ("channel", "connected")),
            ("secure_targets", ("connection", "url", "scheme", "revision")),
            ("tool_media", ("connection", "mime")),
            ("tool_endpoints", ("connection", "method", "url", "fields", "auth")),
        ):
            if not await _table_exists(db, table):
                continue
            rows = await db.all(f"SELECT {', '.join(cols)} FROM {table} WHERE owner_id=?", (src_owner,))
            if not rows:
                continue
            col_list = ", ".join(("owner_id", *cols))
            ph = ", ".join("?" for _ in range(len(cols) + 1))
            for row in rows:
                await db.run(
                    f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({ph})",
                    (dst_owner, *(row[c] for c in cols)),
                )

        # 4. Clone skills catalog, blobs, and version history
        catalog = await skill_files.load(db, src_owner)
        src_skills = catalog["skills"]
        cat_row = await db.one(
            "SELECT skills, revision, ledger_profile FROM skill_catalogs WHERE owner_id=?",
            (src_owner,),
        )
        if cat_row:
            await db.run(
                "INSERT INTO skill_catalogs(owner_id, skills, revision, ledger_profile) VALUES (?, ?, ?, ?)",
                (dst_owner, cat_row["skills"], cat_row["revision"], cat_row["ledger_profile"]),
            )
        for table, cols in (
            ("skill_blobs", ("sha", "content")),
            ("skill_versions", ("skill_id", "revision", "origin", "stamp", "body", "changed", "reason")),
            ("client_skills", ("skills", "revision")),
            ("client_service_skill_overrides", ("skill_id", "skill_json")),
        ):
            if not await _table_exists(db, table):
                continue
            rows = await db.all(f"SELECT {', '.join(cols)} FROM {table} WHERE owner_id=?", (src_owner,))
            if not rows:
                continue
            col_list = ", ".join(("owner_id", *cols))
            ph = ", ".join("?" for _ in range(len(cols) + 1))
            for row in rows:
                await db.run(
                    f"INSERT OR IGNORE INTO {table} ({col_list}) VALUES ({ph})",
                    (dst_owner, *(row[c] for c in cols)),
                )

        # 5. Build old_tool_id -> new_tool_id map (script tool_id hashes owner_id!)
        tool_id_map = {}
        src_scripts = {}
        dst_scripts = {}
        for s in tool_history.scripts(src_owner, src_skills):
            new_tid = tool_history.script_id(dst_owner, s.skill["id"], s.name)
            tool_id_map[s.tool_id] = new_tid
            src_scripts[s.tool_id] = s
        for s in tool_history.scripts(dst_owner, src_skills):
            dst_scripts[s.tool_id] = s

        if await _table_exists(db, "tool_parents"):
            for row in await db.all(
                "SELECT tool_id, skill_id, name FROM tool_parents WHERE owner_id=?",
                (src_owner,),
            ):
                mapped = tool_id_map.setdefault(
                    row["tool_id"],
                    tool_history.script_id(dst_owner, row["skill_id"], row["name"]),
                )
                await db.run(
                    "INSERT OR IGNORE INTO tool_parents(owner_id, tool_id, skill_id, name) VALUES (?, ?, ?, ?)",
                    (dst_owner, mapped, row["skill_id"], row["name"]),
                )

        def remap_tid(tid):
            return tool_id_map.get(tid, tid)

        # Clone tool library source blobs, versions, snapshots, activations, checks, verification
        for row in await db.all("SELECT sha, content FROM tool_source_files WHERE owner_id=?", (src_owner,)):
            await db.run(
                "INSERT OR IGNORE INTO tool_source_files(owner_id, sha, content) VALUES (?, ?, ?)",
                (dst_owner, row["sha"], row["content"]),
            )
        for row in await db.all(
            "SELECT tool_id, version, first_seen FROM tool_library_versions WHERE owner_id=?",
            (src_owner,),
        ):
            await db.run(
                "INSERT OR IGNORE INTO tool_library_versions(owner_id, tool_id, version, first_seen) VALUES (?, ?, ?, ?)",
                (dst_owner, remap_tid(row["tool_id"]), row["version"], row["first_seen"]),
            )
        for row in await db.all(
            "SELECT tool_id, version, entry, hashes FROM tool_snapshots WHERE owner_id=?",
            (src_owner,),
        ):
            await db.run(
                "INSERT OR IGNORE INTO tool_snapshots(owner_id, tool_id, version, entry, hashes) VALUES (?, ?, ?, ?, ?)",
                (dst_owner, remap_tid(row["tool_id"]), row["version"], row["entry"], row["hashes"]),
            )
        for row in await db.all(
            "SELECT tool_id, revision, version, changed_at, reason, sequence FROM tool_activations WHERE owner_id=? ORDER BY sequence",
            (src_owner,),
        ):
            await db.run(
                """INSERT OR IGNORE INTO tool_activations(owner_id, tool_id, revision, version, changed_at, reason, sequence)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    dst_owner,
                    remap_tid(row["tool_id"]),
                    row["revision"],
                    row["version"],
                    row["changed_at"],
                    row["reason"],
                    row["sequence"],
                ),
            )
        # Ensure all live scripts have an activation record under dst_owner
        await tool_history.record(db, dst_owner, catalog["revision"], src_skills, "baseline")

        for row in await db.all(
            "SELECT tool_id, version, environment, used FROM tool_verification WHERE owner_id=?",
            (src_owner,),
        ):
            await db.run(
                "INSERT OR IGNORE INTO tool_verification(owner_id, tool_id, version, environment, used) VALUES (?, ?, ?, ?, ?)",
                (dst_owner, remap_tid(row["tool_id"]), row["version"], row["environment"], row["used"]),
            )
        for row in await db.all(
            "SELECT tool_id, version, origin, status, error, updated FROM tool_checks WHERE owner_id=?",
            (src_owner,),
        ):
            await db.run(
                """INSERT OR IGNORE INTO tool_checks(owner_id, tool_id, version, origin, status, error, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    dst_owner,
                    remap_tid(row["tool_id"]),
                    row["version"],
                    row["origin"],
                    row["status"],
                    row["error"],
                    row["updated"],
                ),
            )

        # Clone tool_rules with remapped script tool_ids (clear dangling service bindings)
        rules_row = await db.one("SELECT revision, rules FROM tool_rules WHERE owner_id=?", (src_owner,))
        if rules_row:
            src_rules = json.loads(rules_row["rules"])
            dst_rules = {}
            for old_tid, rule_val in src_rules.items():
                new_rule = dict(rule_val)
                if "services" in new_rule:
                    new_rule["services"] = {}
                dst_rules[remap_tid(old_tid)] = new_rule
            await db.run(
                "INSERT INTO tool_rules(owner_id, revision, rules) VALUES (?, ?, ?)",
                (dst_owner, rules_row["revision"], encoded(dst_rules)),
            )

        # Clone tool_auto_load (non-service channels)
        for row in await db.all("SELECT tool_id, channel FROM tool_auto_load WHERE owner_id=?", (src_owner,)):
            if row["channel"].startswith("service:"):
                continue
            await db.run(
                "INSERT OR IGNORE INTO tool_auto_load(owner_id, tool_id, channel) VALUES (?, ?, ?)",
                (dst_owner, remap_tid(row["tool_id"]), row["channel"]),
            )

        # Clone execution_preferences with remapped tool_id and recomputed signature stamp
        for row in await db.all(
            "SELECT tool_id, stamp, activation, mode FROM execution_preferences WHERE owner_id=?",
            (src_owner,),
        ):
            new_tid = remap_tid(row["tool_id"])
            new_stamp = row["stamp"]
            dst_script = dst_scripts.get(new_tid)
            if dst_script and row["stamp"]:
                spec = execution_approval.descriptor(
                    new_tid,
                    dst_script.version,
                    dst_script.name,
                    dst_script.entry.get("operations", []),
                )
                new_stamp = execution_approval.signature(spec)
            act_row = await db.one(
                "SELECT COALESCE(MAX(sequence), 0) seq FROM tool_activations WHERE owner_id=? AND tool_id=?",
                (dst_owner, new_tid),
            )
            await db.run(
                """INSERT OR REPLACE INTO execution_preferences(owner_id, tool_id, stamp, activation, mode, revision)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (dst_owner, new_tid, new_stamp, act_row["seq"] or row["activation"], row["mode"], uid("exec")),
            )

        # Clone persistent tool-scoped & key-scoped tool_records (body is encrypted with DB-wide key_cipher)
        for row in await db.all(
            """SELECT tool_id, scope, item, revision, current, body, updated
               FROM tool_records WHERE owner_id=? AND session_id IS NULL""",
            (src_owner,),
        ):
            await db.run(
                """INSERT OR IGNORE INTO tool_records(owner_id, tool_id, scope, item, revision, current, body, updated, session_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
                (
                    dst_owner,
                    remap_tid(row["tool_id"]),
                    row["scope"],
                    row["item"],
                    row["revision"],
                    row["current"],
                    row["body"],
                    row["updated"],
                ),
            )

        # 6. Clone Vault secrets (decrypt under src_owner -> re-seal under dst_owner)
        item_id_map = {}
        vault_items = await db.all("SELECT * FROM vault_items WHERE owner_id=? ORDER BY label", (src_owner,))
        for row in vault_items:
            values = vault.open_values(db, row)
            new_item_id = uid("vault")
            new_rev = uid("vrev")
            new_cipher = vault.seal(db, dst_owner, new_item_id, new_rev, values)
            await db.run(
                """INSERT INTO vault_items(owner_id, id, label, category, fields, cipher, revision, last_use)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    dst_owner,
                    new_item_id,
                    row["label"],
                    row["category"],
                    row["fields"],
                    new_cipher,
                    new_rev,
                    None,
                ),
            )
            item_id_map[row["id"]] = new_item_id

        for row in await db.all("SELECT item FROM vault_interactive_items WHERE owner_id=?", (src_owner,)):
            mapped_item = item_id_map.get(row["item"])
            if mapped_item:
                await db.run(
                    "INSERT OR IGNORE INTO vault_interactive_items(owner_id, item) VALUES (?, ?)",
                    (dst_owner, mapped_item),
                )

        copied_links = 0
        for row in await db.all("SELECT * FROM vault_links WHERE owner_id=?", (src_owner,)):
            if row["scope"].startswith("service:"):
                continue
            mapped_item = item_id_map.get(row["item"])
            if not mapped_item:
                continue
            old_tid = row["tool_id"]
            new_tid = remap_tid(old_tid)
            new_stamp = ""
            src_script = src_scripts.get(old_tid)
            dst_script = dst_scripts.get(new_tid)
            if src_script and dst_script and row["stamp"]:
                expected_src_stamp = await vault.stamp(db, src_owner, src_script)
                if row["stamp"] == expected_src_stamp:
                    new_stamp = await vault.stamp(db, dst_owner, dst_script)
            await db.run(
                """INSERT INTO vault_links(owner_id, tool_id, scope, target, item, stamp, mode, conditions, revision)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    dst_owner,
                    new_tid,
                    row["scope"],
                    row["target"],
                    mapped_item,
                    new_stamp,
                    row["mode"],
                    row["conditions"],
                    uid("vlink"),
                ),
            )
            copied_links += 1
            fmap = await db.one(
                "SELECT mapping FROM vault_field_maps WHERE owner_id=? AND tool_id=? AND scope=? AND target=?",
                (src_owner, old_tid, row["scope"], row["target"]),
            )
            if fmap:
                await db.run(
                    """INSERT INTO vault_field_maps(owner_id, tool_id, scope, target, mapping)
                       VALUES (?, ?, ?, ?, ?)""",
                    (dst_owner, new_tid, row["scope"], row["target"], fmap["mapping"]),
                )

    return {
        "source_owner_id": src_owner,
        "source_purpose": src["purpose"],
        "owner_id": dst_owner,
        "purpose": purpose,
        "token": token,
        "bootstrap_mode": bootstrap_mode,
        "reset_persona": reset_persona,
        "copied_documents": copied_docs,
        "copied_skills": len(src_skills),
        "copied_script_tools": len(dst_scripts),
        "copied_vault_items": len(item_id_map),
        "copied_vault_links": copied_links,
    }


async def _main(args):
    db = Store(Path(args.data_dir) if args.data_dir else None)
    await db.open()
    try:
        result = await clone_key(
            db,
            purpose=args.purpose,
            source_owner=args.source_owner,
            source_purpose=args.source_purpose,
            bootstrap_mode=args.bootstrap_mode,
            reset_persona=args.reset_persona,
        )
    finally:
        await db.close()

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Cloned {result['source_purpose'] or result['source_owner_id']} ({result['source_owner_id']}) -> {result['purpose']} ({result['owner_id']})")
        print(f"Token: {result['token']}")
        print(
            f"Copied: documents={result['copied_documents']}, skills={result['copied_skills']}, "
            f"script_tools={result['copied_script_tools']}, vault_items={result['copied_vault_items']}, "
            f"vault_links={result['copied_vault_links']}, bootstrap_mode={result['bootstrap_mode']}"
        )


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--source-purpose", type=purpose_label, help="Purpose label of the source key (e.g. 영준)")
    src.add_argument("--source-owner", help="owner_id of the source key (e.g. owner_...)")
    parser.add_argument("--purpose", type=purpose_label, required=True, help="Purpose label for the new key (e.g. 은주)")
    parser.add_argument(
        "--bootstrap-mode",
        choices=("card", "chat"),
        default="card",
        help="Bootstrap mode for the cloned key (default: card in General chat)",
    )
    parser.add_argument(
        "--reset-persona",
        action="store_true",
        help="Also reset IDENTITY.md, SOUL.md, and USER.md to blank initial templates",
    )
    parser.add_argument("--data-dir", help="Optional override for DATA_DIR")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    return parser


if __name__ == "__main__":
    asyncio.run(_main(build_parser().parse_args()))
