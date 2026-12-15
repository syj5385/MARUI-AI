"""Historical execution events shown in service task conversations."""


async def activity(db, task, after=0):
    if not task:
        return []
    return await db.all("SELECT id, at, text FROM terminal_activity WHERE task_id=? AND id>? ORDER BY id",
                        (task, after))
