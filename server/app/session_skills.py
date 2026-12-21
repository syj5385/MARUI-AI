"""Conversation-local packages. One immutable body per revision, one binding per entry."""
import json
import time

from . import tool_history, skill_storage
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

SCHEMA = """
CREATE TABLE IF NOT EXISTS session_skill_versions (
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
 skill_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
 changed REAL NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(session_id,skill_id,revision)
);
CREATE TABLE IF NOT EXISTS session_entries (
 session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
 PRIMARY KEY(session_id,tool_id), UNIQUE(session_id,name),
 FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE VIEW IF NOT EXISTS session_sources AS
 SELECT t.session_id,t.channel,t.name,coalesce(v.body,t.skill) skill FROM session_tools t
 LEFT JOIN session_skill_versions v ON v.session_id=t.session_id
 AND v.skill_id=json_extract(t.skill,'$.id') AND v.revision=json_extract(t.skill,'$.revision');
CREATE VIEW IF NOT EXISTS local_scripts AS
 SELECT session_id,tool_id,version,skill FROM temporary_scripts
 UNION ALL SELECT e.session_id,e.tool_id,e.version,t.skill FROM session_entries e
 JOIN session_sources t USING(session_id,name);
CREATE TABLE IF NOT EXISTS skill_session_grants (
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, skill_id TEXT NOT NULL,
 origin TEXT NOT NULL, PRIMARY KEY(session_id,skill_id)
);
CREATE TRIGGER IF NOT EXISTS expire_skill_grants AFTER UPDATE OF status ON sessions
 WHEN NEW.status='closed' BEGIN
 DELETE FROM skill_session_grants WHERE session_id=NEW.session_id;
END;
"""


async def migrate(db):
    # Preserve legacy request-only scripts, including saved card and vault references.
    for row in await db.all("""SELECT t.*,s.owner_id FROM session_tools t JOIN sessions s USING(session_id)
            WHERE t.channel IN ('general','instant')"""):
        sid = row["session_id"]
        skill = json.loads(row["skill"])
        if "revision" in skill:
            continue
        items = list(tool_history.scripts(row["owner_id"], [skill]))
        if len(items)!=1 or items[0].name!=row["name"]:
            raise RuntimeError("Inconsistent session entry")
        item = items[0]
        prior = await db.one("SELECT skill,version FROM temporary_scripts WHERE session_id=? AND tool_id=?",
                             (sid,item.tool_id))
        if prior and (json.loads(prior["skill"])!=skill or prior["version"]!=item.version):
            raise RuntimeError("Inconsistent session snapshot")
        await save(db,row["owner_id"],sid,row["channel"],skill,"baseline",previous=skill,migrate=True)
        await db.run("DELETE FROM temporary_scripts WHERE session_id=? AND tool_id=? AND version=?",
                     (sid,item.tool_id,item.version))


async def load(db,sid,channel):
    rows = await db.all("SELECT DISTINCT skill FROM session_sources WHERE session_id=? AND channel=?",
                        (sid,channel))
    docs=await db.all("""SELECT body skill FROM session_documents JOIN session_skill_versions
                        USING(session_id,skill_id,revision) WHERE session_id=? AND channel=?""",(sid,channel))
    return [json.loads(r["skill"]) for r in rows+docs]


async def save(db,owner,sid,channel,skill,reason,previous=None,migrate=False):
    """Called inside the writer transaction, including during the v53 upgrade."""
    key = skill["id"]
    items = list(tool_history.scripts(owner,[skill]))
    if len({t.name.lower() for t in items}) != len(items):
        raise SheetsMcpError("session_tool_conflict")
    old = {t.tool_id:t for t in tool_history.scripts(owner,[previous] if previous else [])}
    for item in items:
        row = await db.one("SELECT skill FROM session_sources WHERE session_id=? AND name=?", (sid,item.name))
        if row and json.loads(row["skill"])!=previous:
            raise SheetsMcpError("session_tool_conflict")
    revision = (await db.one("""SELECT coalesce(max(revision),0)+1 n FROM session_skill_versions
                                 WHERE session_id=? AND skill_id=?""",(sid,key)))["n"]
    if revision>1:
        last=await db.one("SELECT body FROM session_skill_versions WHERE session_id=? AND skill_id=? AND revision=?",
                          (sid,key,revision-1))
        if last and "packed" not in json.loads(last["body"]):
            packed=await skill_storage.pack(db,owner,json.loads(last["body"]),session=sid)
            await db.run("UPDATE session_skill_versions SET body=? WHERE session_id=? AND skill_id=? AND revision=?",
                         (packed,sid,key,revision-1))
    now = time.time()
    await db.run("INSERT INTO session_skill_versions VALUES(?,?,?,?,?,?)",
                 (sid,key,revision,encoded(skill),now,reason))
    await db.run("DELETE FROM session_documents WHERE session_id=? AND skill_id=?",(sid,key))
    if not items:
        await db.run("INSERT INTO session_documents VALUES(?,?,?,?)",(sid,key,channel,revision))
    pointer = encoded(dict(id=key,revision=revision))
    for tid in old.keys()-{t.tool_id for t in items}:
        await db.run("DELETE FROM session_tools WHERE session_id=? AND name=?",(sid,old[tid].name))
    for t in items:
        await db.run("""INSERT INTO session_tools VALUES(?,?,?,?) ON CONFLICT(session_id,name)
                        DO UPDATE SET skill=excluded.skill,name=excluded.name""",(sid,channel,t.name,pointer))
        await db.run("INSERT OR REPLACE INTO session_entries VALUES(?,?,?,?)",(sid,t.name,t.tool_id,t.version))
        await db.run("INSERT OR IGNORE INTO session_version_entries VALUES(?,?,?,?,?,?)",
                     (sid,key,revision,channel,t.tool_id,t.version))
        prior = old.get(t.tool_id)
        if prior and prior.version==t.version:
            continue
        if prior:
            if not await db.one("SELECT 1 FROM session_tool_history WHERE session_id=? AND name=?",(sid,t.name)):
                await db.run("""INSERT INTO session_tool_history(session_id,name,version,skill,changed_at,reason)
                                VALUES(?,?,?,?,?,?)""",(sid,t.name,prior.version,encoded(previous),now,"baseline"))
            await db.run("""INSERT INTO session_tool_settings(session_id,name,revision) VALUES(?,?,1)
                ON CONFLICT(session_id,name) DO UPDATE SET revision=revision+1,diagnosis=NULL""",(sid,t.name))
        if not migrate:
            await db.run("""INSERT INTO session_tool_history(session_id,name,version,skill,changed_at,reason)
                            VALUES(?,?,?,?,?,?)""",(sid,t.name,t.version,pointer,now,reason))
    return revision


async def clear(db,owner,sid):
    await db.run("""DELETE FROM vault_links WHERE owner_id=? AND tool_id IN
                    (SELECT tool_id FROM local_scripts WHERE session_id=?)""",(owner,sid))
    for table in ("temporary_scripts","session_tools","session_documents","session_skill_versions","session_blobs","skill_session_grants","published_sessions"):
        await db.run(f"DELETE FROM {table} WHERE session_id=?",(sid,))
