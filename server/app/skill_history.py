"""Key-local package provenance and complete revisions. Called inside catalog transactions."""
import json
import time

from . import tool_history, skill_storage
from .store import encoded

SCHEMA = """
CREATE TABLE IF NOT EXISTS skill_versions(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 skill_id TEXT NOT NULL, revision INTEGER NOT NULL, origin TEXT NOT NULL,
 stamp TEXT NOT NULL, body TEXT NOT NULL, changed REAL NOT NULL, reason TEXT NOT NULL,
 PRIMARY KEY(owner_id,skill_id,revision));
CREATE TABLE IF NOT EXISTS skill_denials(
 root TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, skill_id TEXT NOT NULL,
 PRIMARY KEY(root,skill_id));
CREATE TABLE IF NOT EXISTS skill_receipts(
 root TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, request TEXT NOT NULL,
 result TEXT NOT NULL, PRIMARY KEY(root,request));
CREATE TABLE IF NOT EXISTS tool_check_failures(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 version TEXT NOT NULL, stage TEXT NOT NULL, code TEXT NOT NULL, retries INTEGER NOT NULL,
 created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS check_failure_age ON tool_check_failures(created);
CREATE TABLE IF NOT EXISTS tool_check_diagnostics(
 check_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, created REAL NOT NULL,
 first_failure TEXT NOT NULL, latest_failure TEXT NOT NULL, repair TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS check_diagnostic_age ON tool_check_diagnostics(created);
"""


def initial(sid):
    return "builtin" if sid in ("terminal", "google-sheet-bank-account") else "unknown"


async def migrate(db):
    for row in await db.all("SELECT * FROM skill_catalogs"):
        owner = row["owner_id"]
        for skill in json.loads(row["skills"]):
            sid = skill["id"]
            items = list(tool_history.scripts(owner, [skill]))
            origin = initial(sid)
            if origin == "unknown" and len(items) == 1:
                item = items[0]
                history = await db.all("""SELECT sequence,reason,version FROM tool_activations
                    WHERE owner_id=? AND tool_id=? ORDER BY sequence""", (owner, item.tool_id))
                if (history and history[0]["sequence"] == 1 and history[0]["reason"] == "ai_build"
                        and history[-1]["sequence"] == len(history) and history[-1]["version"] == item.version
                        and all(h["reason"] in ("ai_build","repair","rollback","restore") for h in history)
                        and {f["path"] for f in skill["files"]} == {"scripts.json", item.entry["path"]}):
                    origin = "tool"
            await record(db,owner,row["revision"],[skill],"baseline",{sid:origin})


async def latest(db, owner, sid):
    return await db.one("""SELECT origin,revision,stamp FROM skill_versions
        WHERE owner_id=? AND skill_id=? ORDER BY revision DESC LIMIT 1""",(owner,sid))


async def origin(db, owner, sid):
    row = await latest(db,owner,sid)
    return row["origin"] if row else initial(sid)


async def record(db, owner, revision, skills, reason, origins=None):
    for skill in skills:
        sid = skill["id"]
        stamp = tool_history.fingerprint(skill)
        last = await latest(db,owner,sid)
        source = (origins or {}).get(sid) or (last["origin"] if last else initial(sid))
        if last and stamp == last["stamp"] and source == last["origin"] and not (reason=="reinstall" and sid in (origins or {})):
            continue
        if last and source!=last["origin"]:
            await db.run("""DELETE FROM skill_session_grants WHERE skill_id=? AND session_id IN
                            (SELECT session_id FROM sessions WHERE owner_id=?)""",(sid,owner))
        await db.run("INSERT INTO skill_versions VALUES(?,?,?,?,?,?,?,?)",
                     (owner,sid,revision,source,stamp,await skill_storage.pack(db,owner,skill),time.time(),reason))


async def history(db, owner, sid):
    return await db.all("""SELECT revision,origin,stamp AS version,changed,reason FROM skill_versions
        WHERE owner_id=? AND skill_id=? ORDER BY revision DESC""",(owner,sid))


async def previous(db,owner,sid,revision):
    row = await db.one("""SELECT body,stamp FROM skill_versions
        WHERE owner_id=? AND skill_id=? AND revision=?""",(owner,sid,revision))
    if row:
        skill = await skill_storage.unpack(db,owner,row["body"])
        if skill["id"] == sid and tool_history.fingerprint(skill) == row["stamp"]:
            return skill


async def failure(db,owner,item,stage,code,retries,*,check_id,diagnostic):
    # Keep the old event format readable by rollback images. Every candidate has
    # its own check ID even when concurrent attempts share a tool and version.
    now=time.time()
    async with db.tx():
        await db.run("INSERT INTO tool_check_failures VALUES(?,?,?,?,?,?,?)",
                     (owner,item.tool_id,item.version,stage,code,retries,now))
        await db.run("""INSERT INTO tool_check_diagnostics VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(check_id) DO UPDATE SET latest_failure=excluded.latest_failure""",
            (check_id,owner,item.tool_id,item.version,now,encoded(diagnostic),encoded(diagnostic),
             encoded({"status":"failed","attempts":retries})))


async def finish_check(db,owner,check_id,repair):
    async with db.tx():
        await db.run("UPDATE tool_check_diagnostics SET repair=? WHERE check_id=? AND owner_id=?",
                     (encoded(repair),check_id,owner))
