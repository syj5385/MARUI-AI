"""Local administrator enrollment. Send a worker credential digest, never the secret, via stdin."""

import asyncio
import json
import re
import sys

import aiosqlite

from .external_jobs import Registration, provision
from .store import Store


async def enroll(data):
    body = Registration.model_validate(data["registration"])
    fingerprint = data["worker_hash"]
    if not re.fullmatch("[0-9a-f]{64}", fingerprint):
        raise ValueError("invalid worker hash")
    store = Store()
    store.db = await aiosqlite.connect(store.path / "gateway.sqlite3", isolation_level=None)
    store.db.row_factory = aiosqlite.Row
    try:
        await store.run("PRAGMA foreign_keys=ON")
        async with store.tx():
            owner = data["owner_id"]
            client = await store.one(
                "SELECT token_hash FROM clients WHERE owner_id=? AND enabled", (owner,)
            )
            if not client:
                raise ValueError("owner unavailable")
            await provision(store, owner, body, fingerprint, client["token_hash"])
    finally:
        await store.db.close()


if __name__ == "__main__":
    asyncio.run(enroll(json.load(sys.stdin)))
