"""End-to-end tests for cloning a Gateway key (memory docs, skills, tool library, vault, fresh BOOTSTRAP.md)."""

from __future__ import annotations

import copy
import json
import time

import pytest

from app import (
    execution_approval,
    first_setup,
    keys,
    secret_contract as spec,
    skill_files,
    tool_development as dev,
    tool_history,
    tool_policy,
    vault,
)
from app.general_context import AGENTS, BOOTSTRAP, IDENTITY, KEY_DEFAULTS, PROFILE, SOUL
from app.store import Store, encoded
from scripts.clone_key import clone_key


def _candidate_script():
    raw = copy.deepcopy(spec.CONTRACT)
    raw.pop("kinds")
    return dict(
        raw,
        name="device_check",
        description="Check device",
        source=(
            "def run(job, operation):\n"
            "    if not operation('gateway.network')['live']:\n"
            "        return {'ok': operation('gateway.secret', field='password')['value'] == 'synthetic-fixture'}\n"
            "    return {'ok': bool(operation('gateway.secret', field='password')['value'])}\n"
        ),
    )


@pytest.mark.asyncio
async def test_clone_key_copies_all_state_reencrypts_vault_and_seeds_bootstrap(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        # 1. Create source key "영준" with full permissions, completed bootstrap, custom docs, skill, tool prefs & vault
        async with db.tx():
            src_owner, _ = await keys.issue(
                db,
                "영준",
                codex=True,
                antigravity=True,
                claude=True,
                shell=True,
                general_tools=True,
                marui_execution=True,
            )
            await db.run(
                """UPDATE clients SET runner_enabled=1, runner_disk_gib=16, runner_external_network=1,
                   general_tool_approval_mode='auto' WHERE owner_id=?""",
                (src_owner,),
            )
            await db.run("INSERT OR REPLACE INTO workspace_permissions(owner_id, rules) VALUES (?, ?)", (src_owner, "allow:all"))
            await db.run("INSERT OR REPLACE INTO memory_language_settings(owner_id, language) VALUES (?, ?)", (src_owner, "conversation"))
            await db.run("INSERT OR REPLACE INTO chat_attachment_settings(owner_id, limit_mib) VALUES (?, ?)", (src_owner, 80))
            await db.run("""INSERT INTO general_model_settings(owner_id, default_backend, default_model,
                default_reasoning_effort, auxiliary_backend, auxiliary_model, auxiliary_reasoning_effort)
                VALUES (?, 'codex', 'gpt-5.4', 'high', 'codex', 'helper', 'low')""", (src_owner,))
            await db.run(
                """INSERT OR REPLACE INTO general_cache_settings(owner_id, enabled, service_session_cache_enabled,
                   disabled_service_ids, updated_at) VALUES (?, 1, 1, '[]', ?)""",
                (src_owner, time.time()),
            )

            # Complete bootstrap on source (deletes BOOTSTRAP.md and marks card_saved)
            await first_setup.save(
                db,
                src_owner,
                first_setup.Submission(name="마루이", address="영준님", personality="다정하게"),
            )
            assert not db.general_context.markdown_path(src_owner, BOOTSTRAP).exists()

            # Write custom memory docs
            db.general_context.write_markdown(src_owner, "knowledge/home.md", "# 집 정보\n- 거실 조명 연동\n")
            db.general_context.write_markdown(src_owner, "memory/2026-12-25.md", "# 오늘 기록\n- 테스트\n")

            # Install custom script skill + tool library rules + auto-load + execution preference + tool state record
            src_script = dev.make(src_owner, _candidate_script())
            await skill_files.save(db, src_owner, 1, [src_script.skill], notify=True, reason="ai_build")
            await tool_history.record(db, src_owner, 1, [src_script.skill], "ai_build")
            await db.run(
                "INSERT INTO tool_rules(owner_id, revision, rules) VALUES (?, 1, ?)",
                (src_owner, encoded({src_script.tool_id: {"key": "on_demand", "general": "always", "links": ["general"], "services": {}, "protected": False, "timeout": 120}})),
            )
            await db.run("INSERT INTO tool_auto_load(owner_id, tool_id, channel) VALUES (?, ?, 'general')", (src_owner, src_script.tool_id))
            src_spec = execution_approval.descriptor(
                src_script.tool_id,
                src_script.version,
                src_script.name,
                src_script.entry.get("operations", []),
            )
            await db.run(
                """INSERT INTO execution_preferences(owner_id, tool_id, stamp, activation, mode, revision)
                   VALUES (?, ?, ?, 1, 'auto', 'exec_src')""",
                (src_owner, src_script.tool_id, execution_approval.signature(src_spec)),
            )
            await db.run(
                """INSERT INTO tool_records(owner_id, tool_id, scope, item, revision, current, body, updated, session_id)
                   VALUES (?, ?, 'tool', 'last_status', 1, 1, ?, ?, NULL)""",
                (src_owner, src_script.tool_id, db.key_cipher.encrypt(b'{"ok":true}'), time.time()),
            )

            # Create vault secret item + link it to the script tool
            snap = await vault.catalog(db, src_owner)
            await vault.change(
                db,
                src_owner,
                dict(
                    action="bind",
                    revision=snap["revision"],
                    scope="chat",
                    tool_id=src_script.tool_id,
                    version=src_script.version,
                    target="livingroom-hub",
                    mode="auto",
                    label="공유 기기 계정",
                    values={"username": "admin", "password": "top-secret-password"},
                ),
            )

        # 2. Clone "영준" -> "은주"
        summary = await clone_key(db, source_purpose="영준", purpose="은주")
        dst_owner = summary["owner_id"]
        assert summary["purpose"] == "은주"
        assert summary["token"].startswith("gw_")
        assert summary["copied_skills"] == 1
        assert summary["copied_script_tools"] == 1
        assert summary["copied_vault_items"] == 1
        assert summary["copied_vault_links"] == 1

        # 3. Verify permissions & key settings cloned
        dst_client = await db.one("SELECT * FROM clients WHERE owner_id=?", (dst_owner,))
        assert dst_client["purpose"] == "은주"
        assert dst_client["antigravity_access"] == 1
        assert dst_client["claude_access"] == 1
        assert dst_client["shell_access"] == 1
        assert dst_client["service_development_access"] == 1
        assert dst_client["marui_execution"] == 1
        assert dst_client["runner_enabled"] == 1
        assert dst_client["runner_disk_gib"] == 16
        assert dst_client["general_tool_approval_mode"] == "auto"

        assert (await db.one("SELECT rules FROM workspace_permissions WHERE owner_id=?", (dst_owner,)))["rules"] == "allow:all"
        assert (await db.one("SELECT language FROM memory_language_settings WHERE owner_id=?", (dst_owner,)))["language"] == "conversation"
        assert (await db.one("SELECT limit_mib FROM chat_attachment_settings WHERE owner_id=?", (dst_owner,)))["limit_mib"] == 80
        cache_row = await db.one("SELECT * FROM general_cache_settings WHERE owner_id=?", (dst_owner,))
        assert cache_row["enabled"] == 1
        models = await db.one("SELECT * FROM general_model_settings WHERE owner_id=?", (dst_owner,))
        assert models == dict(owner_id=dst_owner, default_backend="codex", default_model="gpt-5.4",
                              default_reasoning_effort="high", auxiliary_backend="codex",
                              auxiliary_model="helper", auxiliary_reasoning_effort="low")

        # 4. Verify all memory docs copied AND fresh initial BOOTSTRAP.md installed for General chat first_setup
        assert db.general_context.markdown(dst_owner, "knowledge/home.md") == "# 집 정보\n- 거실 조명 연동\n"
        assert db.general_context.markdown(dst_owner, "memory/2026-12-25.md") == "# 오늘 기록\n- 테스트\n"
        assert db.general_context.markdown(dst_owner, BOOTSTRAP) == (KEY_DEFAULTS / BOOTSTRAP).read_text(encoding="utf-8").rstrip("\n")
        assert db.general_context.markdown(dst_owner, AGENTS) == db.general_context.markdown(src_owner, AGENTS)
        assert "defaults" in await first_setup.view(db, dst_owner)
        # Source key must remain untouched (no BOOTSTRAP.md recreated on 영준)
        assert not db.general_context.markdown_path(src_owner, BOOTSTRAP).exists()

        # 5. Verify skills and remapped script tool_id across tool_rules, auto_load, execution_preferences, tool_records
        dst_catalog = await skill_files.load(db, dst_owner)
        assert dst_catalog["skills"] == (await skill_files.load(db, src_owner))["skills"]
        dst_scripts = list(tool_history.scripts(dst_owner, dst_catalog["skills"]))
        assert len(dst_scripts) == 1
        dst_tid = dst_scripts[0].tool_id
        assert dst_tid != src_script.tool_id

        dst_policy = await tool_policy.settings(db, dst_owner)
        assert dst_tid in dst_policy["rules"]
        assert dst_policy["rules"][dst_tid]["timeout"] == 120
        assert dst_policy["automatic"].get(dst_tid) == ["general"]

        dst_spec = execution_approval.descriptor(
            dst_tid,
            dst_scripts[0].version,
            dst_scripts[0].name,
            dst_scripts[0].entry.get("operations", []),
        )
        dst_exec = await execution_approval.state(db, dst_owner, dst_spec, "auto")
        assert dst_exec["selected"] == "auto"
        assert dst_exec["stamp"] == execution_approval.signature(dst_spec)

        dst_rec = await db.one(
            "SELECT body FROM tool_records WHERE owner_id=? AND tool_id=? AND scope='tool' AND item='last_status'",
            (dst_owner, dst_tid),
        )
        assert json.loads(db.key_cipher.decrypt(dst_rec["body"])) == {"ok": True}

        # 6. Verify Vault secrets are re-encrypted under dst_owner and links remain active (review=False)
        dst_vault_row = await db.one("SELECT * FROM vault_items WHERE owner_id=?", (dst_owner,))
        assert dst_vault_row["label"] == "공유 기기 계정"
        assert vault.open_values(db, dst_vault_row) == {"username": "admin", "password": "top-secret-password"}

        dst_vault_cat = await vault.catalog(db, dst_owner)
        assert len(dst_vault_cat["items"]) == 1
        assert len(dst_vault_cat["links"]) == 1
        link = dst_vault_cat["links"][0]
        assert link["tool_id"] == dst_tid
        assert link["target"] == "livingroom-hub"
        assert link["mode"] == "auto"
        assert link["review"] is False
        resolved = await vault.resolve(db, dst_owner, dst_scripts[0], {"device": "livingroom-hub"}, "general")
        assert resolved["ask"] is False
        assert resolved["item"] == dst_vault_row["id"]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_clone_key_reset_persona_flag(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            src_owner, _ = await keys.issue(db, "영준")
            await first_setup.save(
                db,
                src_owner,
                first_setup.Submission(name="마루이", address="영준님", personality="차분하게"),
            )
            db.general_context.write_markdown(src_owner, "knowledge/custom.md", "# 유지할 지식\n")

        summary = await clone_key(
            db,
            source_purpose="영준",
            purpose="은주",
            bootstrap_mode="chat",
            reset_persona=True,
        )
        dst_owner = summary["owner_id"]
        assert db.general_context.markdown(dst_owner, "knowledge/custom.md") == "# 유지할 지식\n"
        for name in (IDENTITY, SOUL, PROFILE):
            assert db.general_context.markdown(dst_owner, name) == (KEY_DEFAULTS / name).read_text(encoding="utf-8").rstrip("\n")
        ws = await db.one("SELECT state FROM workspace_setup WHERE owner_id=?", (dst_owner,))
        assert ws["state"] == "new"
    finally:
        await db.close()
