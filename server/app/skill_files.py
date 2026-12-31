"""Owner-scoped SQLite skill packages and settings."""
import json
import re

from .store import encoded
from .skill_runtime import default_skills


async def load(db, owner):
    row = await db.one("SELECT skills,revision FROM skill_catalogs WHERE owner_id=?", (owner,))
    if row is None:
        return {"revision": 0, "skills": default_skills()}
    return {"revision": row["revision"], "skills": json.loads(row["skills"])}


async def stored_json(db, owner):
    row = await db.one("SELECT skills FROM skill_catalogs WHERE owner_id=?", (owner,))
    return row["skills"] if row else None


async def settings(db, owner, skill_id):
    row = await db.one("SELECT settings FROM skill_settings WHERE owner_id=? AND skill_id=?", (owner, skill_id))
    return json.loads(row["settings"]) if row else {}


async def save(db, owner, revision, skills, *, notify=True, reason="edit", origins=None):
    ids = set()
    for item in skills:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", item["id"]) or item["id"] in ids:
            raise ValueError("invalid_skill_id")
        ids.add(item["id"])
        paths = {"skill.md"}
        for file in item["files"]:
            name = file["path"].casefold()
            if (not name.isprintable() or "\\" in name or any(x in ("", ".", "..") for x in name.split("/"))
                    or name in paths):
                raise ValueError("invalid_skill_path")
            paths.add(name)
    from .tool_optimization import catalog_changed, track_removals
    from . import vault, tool_history, memory_policy
    await memory_policy.invalidate(db, owner, skills)
    links=await db.all("SELECT * FROM vault_links WHERE owner_id=?",(owner,))
    if links:
        current={s.tool_id for s in tool_history.scripts(owner,skills) if vault.fields(s)}
        # A library save must not unlink other conversations' temporary tools.
        current.update(row["tool_id"] for row in await db.all(
            "SELECT tool_id FROM local_scripts JOIN sessions USING(session_id) WHERE owner_id=?", (owner,)))
        removed=[link for link in links if link["tool_id"] not in current]
        await vault.invalidate(db,owner,removed,permanent=True)
        for link in removed:
            await db.run("DELETE FROM vault_links WHERE owner_id=? AND revision=?",(owner,link["revision"]))
    if notify:
        from . import skill_history
        before = await load(db,owner)
        if not before["revision"]:
            await skill_history.record(db,owner,0,before["skills"],"baseline")
        for removed_id in {s["id"] for s in before["skills"]}-ids:
            await db.run("""DELETE FROM skill_session_grants WHERE skill_id=? AND session_id IN
                            (SELECT session_id FROM sessions WHERE owner_id=?)""",(removed_id,owner))
        await track_removals(db,owner,before["skills"],skills)
        await skill_history.record(db,owner,revision,skills,reason,origins)
        await catalog_changed(db,owner,before["skills"],skills)
        await db.run("DELETE FROM tool_library_index WHERE owner_id=?", (owner,))
    await db.run("""INSERT INTO skill_catalogs(owner_id,revision,skills) VALUES(?,?,?)
        ON CONFLICT(owner_id) DO UPDATE SET skills=excluded.skills, revision=excluded.revision""",
        (owner, revision, encoded(skills)))
