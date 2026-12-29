"""Move pre-v59 catalog defaults without rewriting installed packages or tool handles."""
from pathlib import Path


async def migrate(db):
    await db._schema_script(Path(__file__).with_name("skill_settings.sql").read_text())
    # Earlier gateways bound this column exclusively to this historical ID.
    # Even an orphaned value must not be assigned by guessing from a skill name.
    await db.run("""INSERT INTO skill_settings(owner_id,skill_id,settings)
        SELECT owner_id,'google-sheet-bank-account',ledger_profile FROM skill_catalogs
        WHERE ledger_profile IS NOT NULL""")
    if await db.one("""SELECT 1 FROM skill_catalogs c LEFT JOIN skill_settings s USING(owner_id)
            WHERE c.ledger_profile IS NOT s.settings LIMIT 1"""):
        raise ValueError("skill_settings_migration_mismatch")
    await db.run("ALTER TABLE skill_catalogs DROP COLUMN ledger_profile")
    if await db.one("PRAGMA foreign_key_check"):
        raise ValueError("invalid_foreign_keys_after_v59")
