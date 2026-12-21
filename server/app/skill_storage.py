"""v55 storage. Authoring files never double as Gateway registrations."""
import json
from . import skill_format, tool_history
from .store import digest, encoded

SCHEMA = """
CREATE TABLE IF NOT EXISTS retired_skill_entries(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 skill_id TEXT NOT NULL, removed REAL NOT NULL, PRIMARY KEY(owner_id,tool_id));
CREATE INDEX IF NOT EXISTS retired_skill_age ON retired_skill_entries(owner_id,removed);
CREATE TABLE IF NOT EXISTS tool_parents(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 skill_id TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id));
CREATE TABLE IF NOT EXISTS session_version_entries(
 session_id TEXT NOT NULL, skill_id TEXT NOT NULL, revision INTEGER NOT NULL, channel TEXT NOT NULL,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version),
 FOREIGN KEY(session_id,skill_id,revision) REFERENCES session_skill_versions ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS skill_blobs(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 sha TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY(owner_id,sha));
CREATE TABLE IF NOT EXISTS session_blobs(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
 sha TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY(session_id,sha));
CREATE TABLE IF NOT EXISTS package_receipts(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, request TEXT NOT NULL,
 signature TEXT NOT NULL, PRIMARY KEY(owner_id,request));
CREATE TABLE IF NOT EXISTS session_documents(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, skill_id TEXT NOT NULL,
 channel TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(session_id,skill_id),
 FOREIGN KEY(session_id,skill_id,revision) REFERENCES session_skill_versions ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS published_sessions(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, tool_id TEXT NOT NULL,
 version TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version));
"""


async def pack(db,owner,skill,*,session=None):
    """Archive immutable file contents once within their retention boundary."""
    table="session_blobs" if session else "skill_blobs"
    key=session or owner
    data=dict(skill)
    blobs={}
    def put(text):
        sha=digest(text)
        blobs[sha]=text
        return sha
    data["content"]=put(skill["content"])
    data["files"]=[dict(f,content=put(f["content"])) for f in skill["files"]]
    if "tools" in data:
        data["tools"]=put(encoded(data["tools"]))
    async with db.db.executemany(f"INSERT OR IGNORE INTO {table} VALUES(?,?,?)",
                                  [(key,sha,body) for sha,body in blobs.items()]):
        pass
    return encoded({"packed":data})


async def unpack(db,owner,body,*,session=None):
    parsed=json.loads(body)
    if "packed" not in parsed:
        return parsed
    data=parsed["packed"]
    table,key=("session_blobs","session_id") if session else ("skill_blobs","owner_id")
    hashes={data["content"],*(f["content"] for f in data["files"])}
    if "tools" in data:
        hashes.add(data["tools"])
    rows=await db.all(f"SELECT sha,content FROM {table} WHERE {key}=? AND sha IN (SELECT value FROM json_each(?))",
                      (session or owner,encoded(list(hashes))))
    values={r["sha"]:r["content"] for r in rows if digest(r["content"])==r["sha"]}
    if values.keys()!=hashes:
        raise ValueError("skill_version_missing")
    data["content"]=values[data["content"]]
    for f in data["files"]:
        f["content"]=values[f["content"]]
    if "tools" in data:
        data["tools"]=json.loads(values[data["tools"]])
    return data


def convert(owner,skill):
    before={(s.tool_id,s.version) for s in tool_history.scripts(owner,[skill])}
    skill_format.normalize(skill)
    after={(s.tool_id,s.version) for s in tool_history.scripts(owner,[skill])}
    if before!=after or len(after)!=len(skill.get("tools",{})):
        raise ValueError("skill_migration_mismatch")
    return skill


async def migrate(db):
    for row in await db.all("SELECT owner_id,skills FROM skill_catalogs"):
        owner=row["owner_id"]
        skills=[convert(owner,s) for s in json.loads(row["skills"])]
        for t in tool_history.scripts(owner,skills):
            await db.run("INSERT OR IGNORE INTO tool_parents VALUES(?,?,?,?)",(owner,t.tool_id,t.skill["id"],t.name))
        await db.run("UPDATE skill_catalogs SET skills=? WHERE owner_id=?",(encoded(skills),owner))
    for r in await db.all("SELECT rowid,owner_id,body,stamp FROM skill_versions"):
        owner=r["owner_id"]
        raw=await unpack(db,owner,r["body"])
        if tool_history.fingerprint(raw)!=r["stamp"]:
            raise ValueError("skill_history_corrupt")
        skill=convert(owner,raw)
        await db.run("UPDATE skill_versions SET body=?,stamp=? WHERE rowid=?",
                     (await pack(db,owner,skill),tool_history.fingerprint(skill),r["rowid"]))
    for table in ("session_tools","temporary_scripts","session_tool_history","session_skill_versions"):
        col="body" if table=="session_skill_versions" else "skill"
        for r in await db.all(f"""SELECT t.rowid,t.session_id,owner_id,t.{col} body FROM {table} t
                                   JOIN sessions USING(session_id)"""):
            old=json.loads(r["body"])
            if "files" not in old:
                continue  # a pointer to a session revision
            body=convert(r["owner_id"],old)
            await db.run(f"UPDATE {table} SET {col}=? WHERE rowid=?",(encoded(body),r["rowid"]))
    for r in await db.all("""SELECT v.*,s.owner_id,s.instant FROM session_skill_versions v
        JOIN sessions s USING(session_id) WHERE s.managed_service_id IS NULL"""):
        skill=await unpack(db,r["owner_id"],r["body"],session=r["session_id"])
        for item in tool_history.scripts(r["owner_id"],[skill]):
            await db.run("INSERT OR IGNORE INTO session_version_entries VALUES(?,?,?,?,?,?)",
                         (r["session_id"],r["skill_id"],r["revision"],"instant" if r["instant"] else "general",item.tool_id,item.version))
    for row in await db.all("""SELECT rowid,session_id,body FROM session_skill_versions v WHERE
            revision<(SELECT max(revision) FROM session_skill_versions WHERE session_id=v.session_id
            AND skill_id=v.skill_id)"""):
        if "packed" not in json.loads(row["body"]):
            await db.run("UPDATE session_skill_versions SET body=? WHERE rowid=?",
                         (await pack(db,None,json.loads(row["body"]),session=row["session_id"]),row["rowid"]))
    await db.run("DELETE FROM tool_library_index")
    await db.run("DELETE FROM service_response_cache")
