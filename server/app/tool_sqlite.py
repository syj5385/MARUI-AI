"""Named, owner-local databases. Never accept a database path, owner or connection from a tool."""
import asyncio
from contextlib import closing
import json
import re
import sqlite3
import threading
import unicodedata
from .sheets_mcp_client import SheetsMcpError

OPS = {
    "gateway.sqlite.list": "no arguments -> names of this key's shared SQLite databases",
    "gateway.sqlite.create": "name -> created (false when already present); shared by tools on this key",
    "gateway.sqlite.execute": "name, sql, optional params (positional JSON array) -> columns, rows, changes, truncated; one statement, page SELECT with LIMIT/OFFSET",
    "gateway.sqlite.batch": "name, statements [{sql,params}] -> results; atomic with rollback on error",
    "gateway.sqlite.delete": "name, confirm_name (must equal name) -> deleted; permanent database removal",
}
_DENIED = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_CREATE_VTABLE,
           sqlite3.SQLITE_DROP_VTABLE, sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT}
_INFO = {"table_info", "table_xinfo", "index_info", "index_list", "foreign_key_list", "table_list"}


def authorize(action, a, b, schema, trigger):
    if (action in _DENIED or action == sqlite3.SQLITE_PRAGMA and a.lower() not in _INFO
            or action == sqlite3.SQLITE_FUNCTION and (b or "").lower() in
            {"load_extension", "readfile", "writefile", "fts3_tokenizer"}):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def check(condition):
    if not condition:
        raise SheetsMcpError("invalid_skill_arguments")


def execute(root, op, args, stop):
    check(op in OPS and isinstance(args, dict))
    check(not root.is_symlink())
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if op == "gateway.sqlite.list":
        check(not args)
        return {"names": sorted(p.stem for p in root.glob("*.sqlite3") if p.is_file() and not p.is_symlink())}
    name = args.get("name")
    check(isinstance(name, str) and re.fullmatch(r"[\w-][\w .-]{0,95}", name)
          and unicodedata.normalize("NFC",name)==name and name == name.strip())
    path = root / (name + ".sqlite3")
    check(not path.is_symlink())
    exists = path.is_file()
    if exists:
        check(path.stat().st_nlink == 1)
    if op == "gateway.sqlite.delete":
        check(set(args) == {"name", "confirm_name"} and args["confirm_name"] == name)
        if exists:
            path.unlink()
        return {"deleted": exists}
    create = op == "gateway.sqlite.create"
    if create:
        check(set(args) == {"name"})
        if exists:
            return {"created": False}
        path.touch(mode=0o600, exist_ok=False)
    elif not exists:
        raise SheetsMcpError("tool_database_missing")
    if op == "gateway.sqlite.batch":
        check(set(args) == {"name", "statements"})
        statements = args["statements"]
    else:
        statements = [{k:v for k,v in args.items() if k != "name"}]
    check(isinstance(statements,list) and statements)
    with closing(sqlite3.connect(path, isolation_level=None,timeout=5)) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("PRAGMA foreign_keys=ON")
        con.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        con.set_progress_handler(stop.is_set,1000)
        if create:
            con.execute("PRAGMA user_version=1")
            return {"created":True}
        con.execute("BEGIN")
        con.set_authorizer(authorize)
        results=[]
        try:
            for stmt in statements:
                check(isinstance(stmt,dict) and set(stmt)<={"sql","params"} and isinstance(stmt.get("sql"),str))
                params=stmt.get("params",[])
                check(isinstance(params,list) and all(type(x) in (int,float,str,bool,type(None)) for x in params))
                before=con.total_changes
                cur=con.execute(stmt["sql"], params)
                rows=cur.fetchmany(1001)
                columns=[d[0] for d in cur.description or ()]
                cur.close()
                results.append({"columns":columns,
                                "rows":[list(r) for r in rows[:1000]],"truncated":len(rows)>1000,
                                "changes":con.total_changes-before})
            json.dumps(results,allow_nan=False)
            if stop.is_set():
                raise SheetsMcpError("operation_interrupted")
            con.set_authorizer(None)
            con.commit()
        except (sqlite3.Error,TypeError,ValueError,OverflowError) as exc:
            raise SheetsMcpError("tool_database_error") from exc
    return {"results":results} if op=="gateway.sqlite.batch" else results[0]


async def apply(db, job, op, args):
    owner=job["owner_id"]
    if job["channel"] not in ("general","instant"):
        raise SheetsMcpError("skill_operation_denied")
    async with db.lock:
        if not await db.one("""SELECT 1 FROM sessions JOIN clients USING(owner_id)
            WHERE session_id=? AND owner_id=? AND enabled AND status IN ('active','idle')""",
            (job["session_id"],owner)):
            raise SheetsMcpError("tool_not_allowed")
        root=db.general_context.scope(owner)/"tool_databases"
    stop=threading.Event()
    async with db.tool_database_locks.setdefault(owner,asyncio.Lock()):
        task=asyncio.create_task(asyncio.to_thread(execute,root,op,args,stop))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            stop.set()
            await asyncio.gather(task,return_exceptions=True)
            raise
        except (sqlite3.Error,OSError) as exc:
            raise SheetsMcpError("tool_database_error") from exc
