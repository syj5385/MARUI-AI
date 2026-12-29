"""Private package and snapshot readers for upgrades of pre-v47 databases."""
import json
import os
from pathlib import Path
from .memory_core import _safe_segment
from .skill_runtime import default_skills, skill_package
from .skill_files import load, save
from .store import digest, encoded

BANK_SKILL_ID = "google-sheet-bank-account"
BANK_DIRECTORY = Path(__file__).with_name("legacy") / "google_sheet_bank_account"
BANK_PACKAGE_VERSION = 2


def bank_skill(override=None):
    # Only pre-v37 migrations and optional local integration tests use the old bundle.
    if not (BANK_DIRECTORY / "SKILL.md").is_file():
        saved = json.loads(override) if override else {}
        if saved.get("id") == BANK_SKILL_ID and saved.get("content") and saved.get("files"):
            saved.pop("package_version", None)
            return saved
        raise RuntimeError("Incomplete legacy override: restore the private skill before migration")
    defaults = skill_package(BANK_SKILL_ID, "GoogleSheetBankAccount", BANK_DIRECTORY)
    if override is None:
        return defaults
    saved = json.loads(override)
    if saved.pop("package_version", 0) >= BANK_PACKAGE_VERSION:
        return saved
    files = {item["path"]: item["content"] for item in defaults["files"]}
    custom = {item["path"]: item["content"] for item in saved["files"]}
    previous_manifest = json.loads(custom.pop("scripts.json", "{}"))
    saved["tools"] = defaults["tools"] | previous_manifest
    files.update(custom)
    saved["files"] = [{"path": path, "content": content} for path, content in files.items()]
    return saved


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


async def migrate_snapshots(db):
    # Store.open holds BEGIN IMMEDIATE. A missing file rolls back the entire upgrade.
    if not any(c["name"] == "folder" for c in await db.all("PRAGMA table_info(skill_catalogs)")):
        return
    from .migrate_legacy import CATALOG_SCHEMA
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
