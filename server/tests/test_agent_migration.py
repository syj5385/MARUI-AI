import pytest

from app import agent_migration as migration, general_context as gc, keys
from app.store import Store


def test_exact_defaults_and_personal_markdown():
    default = (gc.KEY_DEFAULTS / gc.AGENTS).read_text()
    assert migration.personal_text(gc._legacy_agent) == default
    line = gc.THREAD_RULE
    for fence in ("~~~~", "````"):
        custom = f"# My policy\r\n{line} edited  \r\n{fence}md\r\n{line}\r\n{fence}\r\n"
        raw = custom + gc.ENGLISH_SHARED_HEADING + "\r\n\r\n" + line
        assert migration.personal_text(raw) == custom


@pytest.mark.asyncio
async def test_migrate_existing_keep_history_then_never_rewrite(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            owner, _ = await keys.issue(db, "existing")
            personal = "내 규칙  \r\n\r\n```marui-memory\n{}\n```\n\n"
            original = personal + gc.ENGLISH_SHARED_HEADING + "\n\n" + gc.THREAD_RULE
            db.general_context.write_instructions(owner, original)
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=?", (owner,))
        await db.close()
        await db.open()
        assert db.general_context.instructions(owner) == personal
        assert not (db.general_context.scope(owner) / "SYSTEM.md").exists()
        async with db.tx():
            db.general_context.write_instructions(owner, original)
            await keys.rotate(db, owner)
        await db.close()
        await db.open()
        assert db.general_context.instructions(owner) == original
        history = await db.all("SELECT original FROM markdown_versions WHERE owner_id=? AND path='AGENTS.md'", (owner,))
        assert [row["original"] for row in history] == [original]
    finally:
        await db.close()
