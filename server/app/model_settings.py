"""Model choices for general chat, independent of service reply caching."""

FIELDS = ("default_backend", "default_model", "default_reasoning_effort",
          "auxiliary_backend", "auxiliary_model", "auxiliary_reasoning_effort")


async def read(db, owner):
    row = await db.one("SELECT * FROM general_model_settings WHERE owner_id=?", (owner,))
    return {key: (row or {}).get(key) or None for key in FIELDS}


async def save(db, owner, *, primary=None, auxiliary=None):
    """Update only explicitly supplied triples inside the caller's transaction."""
    for prefix, values in (("default", primary), ("auxiliary", auxiliary)):
        if values is None:
            continue
        backend, model, effort = (value.strip() or None if value else None for value in values)
        if not model:
            backend = effort = None
        await db.run(f"""INSERT INTO general_model_settings
            (owner_id, {prefix}_backend, {prefix}_model, {prefix}_reasoning_effort)
            VALUES (?,?,?,?)
            ON CONFLICT(owner_id) DO UPDATE SET
                {prefix}_backend=excluded.{prefix}_backend,
                {prefix}_model=excluded.{prefix}_model,
                {prefix}_reasoning_effort=excluded.{prefix}_reasoning_effort""",
            (owner, backend, model, effort))
