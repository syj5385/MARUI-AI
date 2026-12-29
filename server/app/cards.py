"""Versioned state for interactive cards."""
import json
from .store import encoded


async def read(db, turn, position):
    row = await db.one("SELECT revision,payload FROM card_state WHERE turn_id=? AND position=?", (turn, position))
    return {"revision": row["revision"], "state": json.loads(row["payload"])} if row else {"revision": 0, "state": {}}


async def save(db, turn, position, revision, state):
    if revision == 0:
        return await db.run("INSERT OR IGNORE INTO card_state VALUES (?,?,1,?)", (turn, position, encoded(state)))
    return await db.run("""UPDATE card_state SET revision=revision+1,payload=?
        WHERE turn_id=? AND position=? AND revision=?""", (encoded(state), turn, position, revision))
