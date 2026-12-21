"""Version only declared script sources. All mutations run inside the catalog transaction."""
import json
from .skill_format import declarations
import time
from dataclasses import dataclass

from .service_tools import script_tools
from .sheets_mcp_client import SheetsMcpError
from .store import digest, encoded, utc


def fingerprint(value):
    return digest(json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True))


def script_id(owner, sid, name):
    return "skill." + fingerprint([owner, sid, name])


def sources(entry):
    return [*entry.get("includes", []), entry["path"]]


def version(entry, files):
    return fingerprint([entry, [(path, files[path]) for path in sources(entry)]])


@dataclass
class Script:
    tool_id: str
    skill: dict
    name: str
    entry: dict
    files: dict
    manifest: dict

    @property
    def version(self):
        return version(self.entry, self.files)

    @property
    def shared(self):
        return {p for other, spec in self.manifest.items() if other != self.name for p in sources(spec)}


def scripts(owner, skills):
    for skill in skills:
        try:
            script_tools([skill])
        except (SheetsMcpError, RecursionError, ValueError, KeyError, TypeError, AttributeError):
            continue  # A broken legacy manifest must not prevent other skills from being saved.
        files = {file["path"]: file["content"] for file in skill.get("files", [])}
        manifest = declarations(skill)
        for name, entry in manifest.items():
            yield Script(script_id(owner, skill["id"], name), skill, name, entry, files, manifest)


async def record(db, owner, revision, skills, reason):
    """Record the baseline or a change exactly once, even if nobody opened settings."""
    last = {row["tool_id"]: row for row in await db.all("""
        SELECT a.tool_id,s.version,a.sequence FROM tool_activations a
        JOIN (SELECT tool_id,MAX(sequence) sequence FROM tool_activations WHERE owner_id=? GROUP BY tool_id)
        USING(tool_id,sequence) LEFT JOIN tool_snapshots s ON s.owner_id=a.owner_id AND s.tool_id=a.tool_id AND s.version=a.version WHERE a.owner_id=?""", (owner, owner))}
    blobs, snapshots, changes = {}, [], []
    now = time.time()
    for script in scripts(owner, skills):
        tid, vid = script.tool_id, script.version
        entry, files = script.entry, script.files
        await db.run("INSERT OR IGNORE INTO tool_parents VALUES(?,?,?,?)",(owner,tid,script.skill["id"],script.name))
        previous = last.get(tid, {})
        if previous.get("version") == vid:
            continue
        hashes = {p: digest(files[p]) for p in sources(entry)}
        blobs.update({sha: files[p] for p, sha in hashes.items()})
        snapshots.append((owner, tid, vid, encoded(entry), encoded(hashes)))
        changes.append((owner, tid, revision, vid, now, reason, previous.get("sequence", 0) + 1))
    if not changes:
        return
    for sql, rows in [
        ("INSERT OR IGNORE INTO tool_source_files VALUES(?,?,?)",
         [(owner, sha, content) for sha, content in blobs.items()]),
        ("INSERT OR IGNORE INTO tool_library_versions VALUES(?,?,?,?)",
         [(owner, tid, vid, now) for _, tid, vid, _, _ in snapshots]),
        ("INSERT OR IGNORE INTO tool_snapshots VALUES(?,?,?,?,?)", snapshots),
        ("INSERT INTO tool_activations VALUES(?,?,?,?,?,?,?)", changes),
    ]:
        async with db.db.executemany(sql, rows):
            pass


def target(owner, catalog, tid):
    return next((script for script in scripts(owner, catalog["skills"]) if script.tool_id == tid), None)


def compare(current, saved):
    entry, files = current.entry, current.files
    previous = json.loads(saved["entry"])
    hashes = json.loads(saved["hashes"])
    changed = [p for p, sha in hashes.items() if p not in files or digest(files[p]) != sha]
    changed.extend(p for p in sources(entry) if p not in hashes)
    if fingerprint(entry) != fingerprint(previous):
        changed.append("실행 설정")
    # The restore endpoint cannot change permissions, dependencies or the calling contract.
    def contract(spec):
        return fingerprint({k: v for k, v in spec.items() if k != "description"})
    if contract(entry) != contract(previous):
        return changed, "contract_changed"
    if current.shared.intersection(changed):
        return changed, "shared_source"
    if set(hashes) != set(sources(entry)):
        return changed, "snapshot_invalid"
    return changed, None


async def history(db, owner, tid, current, before=None):
    rows = await db.all("""SELECT sequence,revision,version,changed_at,reason,entry,hashes
        FROM tool_activations JOIN tool_snapshots USING(owner_id,tool_id,version)
        WHERE owner_id=? AND tool_id=? AND (? IS NULL OR sequence<?)
        ORDER BY sequence DESC LIMIT 21""", (owner, tid, before, before))
    active = current.version
    verified = await db.all('''SELECT a.version FROM tool_activations a JOIN tool_checks c
        USING(owner_id,tool_id,version) WHERE a.owner_id=? AND a.tool_id=? AND a.version<>?
        AND c.status='verified' GROUP BY a.version ORDER BY MAX(a.sequence) DESC LIMIT 5''',(owner,tid,active))
    recent = await db.all("""SELECT version FROM tool_activations
        WHERE owner_id=? AND tool_id=? AND version<>? AND reason IN ('edit','restore')
        GROUP BY version ORDER BY MAX(sequence) DESC LIMIT 5""", (owner, tid, active))
    checked = {row["version"] for row in verified}
    protected = checked or {row["version"] for row in recent}
    items = []
    for row in rows[:20]:
        changed, blocked = compare(current, row)
        items.append({"revision": row["revision"], "version": row["version"],
                      "changed_at": utc(row["changed_at"]), "reason": row["reason"],
                      "verified":row["version"] in checked, "recent": row["version"] in protected, "changed_files": changed,
                      "blocked": "current" if row["version"] == active else blocked})
    return {"current": active, "items": items, "before": rows[19]["sequence"] if len(rows) > 20 else None}


async def restore(db, owner, tid, current, vid):
    """Modify an in-memory catalog only. The caller must validate and commit it atomically."""
    row = await db.one("SELECT entry,hashes FROM tool_snapshots WHERE owner_id=? AND tool_id=? AND version=?",
                       (owner, tid, vid))
    if not row:
        return "not_found"
    files = current.files
    if current.version == vid:
        return "current"
    _, blocked = compare(current, row)
    if blocked:
        return blocked
    saved = json.loads(row["entry"])
    for path, sha in json.loads(row["hashes"]).items():
        blob = await db.one("SELECT content FROM tool_source_files WHERE owner_id=? AND sha=?", (owner, sha))
        if not blob or digest(blob["content"]) != sha:
            return "snapshot_invalid"
        files[path] = blob["content"]
    if version(saved, files) != vid:
        return "snapshot_invalid"
    if fingerprint(current.entry) != fingerprint(saved):
        current.manifest[current.name] = saved
        current.skill["tools"] = current.manifest
    for file in current.skill["files"]:
        file["content"] = files[file["path"]]
    return None
