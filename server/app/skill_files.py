"""Owner-scoped SQLite skill packages. Read old file snapshots only during upgrade."""
import json
import os
import re
from pathlib import Path

from .store import digest, encoded
from .memory_core import _safe_segment
from .skill_runtime import default_skills
from .service_tools import BANK_SKILL_ID, bank_skill


def child(root, name):
    parts = name.split("/")
    if (not name.isprintable() or "\\" in name or any(p in ("", ".", "..") for p in parts)):
        raise ValueError("invalid_skill_path")
    path = root.joinpath(*parts)
    if path.resolve() != root.resolve().joinpath(*parts):
        raise ValueError("invalid_skill_path")
    return path


def snapshot_root(db, owner):
    return (db.path / "general_context" / _safe_segment(owner, "owner")) / "skills"


def read_snapshot(path):
    result = []
    for item in json.loads(child(path, "catalog.json").read_bytes()):
        folder = child(path, item["id"])
        files = [{"path": name, "content": child(folder, name).read_bytes().decode()}
                 for name in item["files"]]
        result.append({"id": item["id"], "name": item["name"],
                       "content": child(folder, "SKILL.md").read_bytes().decode(), "files": files})
    return result


async def load(db, owner):
    row = await db.one("SELECT skills,revision FROM skill_catalogs WHERE owner_id=?", (owner,))
    if row is None:
        return {"revision": 0, "skills": default_skills()}
    return {"revision": row["revision"], "skills": json.loads(row["skills"])}


async def stored_json(db, owner):
    row = await db.one("SELECT skills FROM skill_catalogs WHERE owner_id=?", (owner,))
    return row["skills"] if row else None


async def ledger_profile(db, owner):
    row = await db.one("SELECT ledger_profile FROM skill_catalogs WHERE owner_id=?", (owner,))
    return json.loads(row["ledger_profile"]) if row and row["ledger_profile"] else {}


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
    from . import vault, tool_history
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
        await db.run("DELETE FROM service_response_cache WHERE owner_id=?", (owner,))
        await db.run("DELETE FROM tool_library_index WHERE owner_id=?", (owner,))
    await db.run("""INSERT INTO skill_catalogs(owner_id,revision,skills) VALUES(?,?,?)
        ON CONFLICT(owner_id) DO UPDATE SET skills=excluded.skills, revision=excluded.revision,
        ledger_profile=CASE WHEN ? THEN ledger_profile END""",
        (owner, revision, encoded(skills), BANK_SKILL_ID in ids))


async def migrate_snapshots(db):
    # Store.open holds BEGIN IMMEDIATE. A missing file rolls back the entire upgrade.
    if not any(c["name"] == "folder" for c in await db.all("PRAGMA table_info(skill_catalogs)")):
        return
    from .store import CATALOG_SCHEMA
    await db.run("ALTER TABLE skill_catalogs RENAME TO old_skill_catalogs")
    await db.run(CATALOG_SCHEMA)
    # An operator may supply owner-specific UI defaults from a pre-47 installation.
    # They are never read from an imported skill or applied to a different key.
    source = os.getenv("LEGACY_LEDGER_PROFILES_FILE")
    profiles = json.loads(Path(source).read_text(encoding="utf-8")) if source else {}
    for row in await db.all("SELECT * FROM old_skill_catalogs"):
        owner = row["owner_id"]
        snapshot = child(snapshot_root(db, owner), row["folder"])
        skills = read_snapshot(snapshot)
        await save(db, owner, row["revision"], skills,notify=False)
        profile = profiles.get(digest(owner))
        if profile and any(s["id"] == BANK_SKILL_ID for s in skills):
            await db.run("UPDATE skill_catalogs SET ledger_profile=? WHERE owner_id=?", (encoded(profile), owner))
        if await load(db, owner) != {"revision": row["revision"], "skills": skills}:
            raise ValueError("skill_snapshot_verification_failed")
    await db.run("DROP TABLE old_skill_catalogs")


async def migrate(db):
    owners = await db.all("""SELECT c.owner_id,s.skills,s.revision,o.skill_json
        FROM clients c LEFT JOIN client_skills s USING(owner_id)
        LEFT JOIN client_service_skill_overrides o ON o.owner_id=c.owner_id AND o.skill_id=?""", (BANK_SKILL_ID,))
    # Old installations copied this optional skill across keys. Never guess its owner.
    target = os.getenv("LEGACY_LEDGER_OWNER_ID")
    if target and owners and not any(row["owner_id"] == target for row in owners):
        raise RuntimeError("Unknown LEGACY_LEDGER_OWNER_ID")
    for row in owners:
        owner = row["owner_id"]
        personal = owner == target
        if not target and (row["skill_json"] or any(
                s.get("id") == BANK_SKILL_ID for s in json.loads(row["skills"] or "[]"))):
            raise RuntimeError("Set LEGACY_LEDGER_OWNER_ID before migrating a legacy ledger database")
        if row["skills"] is None and not personal:
            continue
        items = json.loads(row["skills"]) if row["skills"] is not None else default_skills()
        if personal and row["skill_json"] and not any(s.get("id") == BANK_SKILL_ID for s in items):
            items.insert(0, bank_skill(row["skill_json"]))
        for item in items:
            if "id" not in item:
                item["id"] = "skill_" + digest(encoded([owner, item["name"]]))[:32]
            item.setdefault("files", [])
        await save(db, owner, (row["revision"] or 0) + 1,
                   [s for s in items if personal or s["id"] != BANK_SKILL_ID],notify=False)
    await db.run("DROP TABLE client_skills")
    await db.run("DROP TABLE client_service_skill_overrides")
