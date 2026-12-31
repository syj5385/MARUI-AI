"""Build an isolated pre-retirement fixture before exercising a real upgrade."""
from unittest.mock import patch

from app.migrate_legacy import upgrade


async def open_v57(db):
    with patch.object(db, "_initialize", lambda: upgrade(db, 0)):
        await db.open()
    # Store.open also adds current compatibility columns after _initialize.
    # Restore the historical shape so the upgrade actually exercises them.
    async with db.tx():
        await db.run("ALTER TABLE sessions DROP COLUMN chat_style")
        await db.run("ALTER TABLE improvements DROP COLUMN title")
