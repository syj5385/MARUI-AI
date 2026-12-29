"""Build an isolated pre-retirement fixture before exercising a real upgrade."""
from unittest.mock import patch

from app.migrate_legacy import upgrade


async def open_v57(db):
    with patch.object(db, "_initialize", lambda: upgrade(db, 0)):
        await db.open()
