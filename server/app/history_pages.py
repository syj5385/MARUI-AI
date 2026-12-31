"""Read-only transcript pagination. Model context and the legacy offset API are independent."""
import json
from cryptography.fernet import InvalidToken

ELIGIBLE = """
    t.session_id=? AND t.archived=0 AND t.superseded_by_turn_id IS NULL
    AND NOT EXISTS (SELECT 1 FROM external_reports WHERE turn_id=t.turn_id)
    AND NOT EXISTS (SELECT 1 FROM schedule_outbox WHERE turn_id=t.turn_id)
    AND NOT EXISTS (SELECT 1 FROM plan_steps WHERE turn_id=t.turn_id)
"""
TERMINAL = "(t.status='completed' OR (? AND t.status IN ('failed','cancelled','timed_out','unknown')))"
COLUMNS = """t.*, EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=t.turn_id) AS automated,
    EXISTS(SELECT 1 FROM vault_resumes WHERE turn_id=t.turn_id) AS resumed"""


async def page(db, owner, sid, topics, incomplete, limit, cursor):
    scope = [owner, sid, topics, incomplete]
    if cursor:
        try:
            saved, through, before = json.loads(db.key_cipher.decrypt(cursor.encode()))
            if saved != scope:
                raise ValueError
        except (InvalidToken, ValueError, TypeError) as exc:
            raise ValueError("invalid history cursor") from exc
    else:
        through = (await db.one("SELECT coalesce(max(ordinal),0) AS last FROM turns WHERE session_id=?", (sid,)))["last"]
        before = through + 1

    if not topics:
        rows = await db.all(f"""SELECT {COLUMNS} FROM turns t
            WHERE {ELIGIBLE} AND {TERMINAL} AND t.ordinal < ?
            ORDER BY t.ordinal DESC LIMIT ?""", (sid, incomplete, before, limit+1))
        more = len(rows)>limit
        rows = rows[:limit][::-1]
        if more:
            before = rows[0]["ordinal"]
    else:
        # Rank only lightweight IDs. Include pending replies in the activity of their
        # root; clients restore the actual pending rows separately from session state.
        # Secure continuations follow the same earlier-only chain as resume_parent.
        # Materialize links once so SQLite indexes resume_from instead of rescanning
        # the session for every member of the recursion.
        rows = await db.all(f"""
            WITH RECURSIVE visible AS (
                SELECT t.ordinal,t.turn_id,t.intent_parent,{TERMINAL} AS terminal
                FROM turns t WHERE {ELIGIBLE} AND t.ordinal<=?
            ), links AS MATERIALIZED (
                SELECT v.*,source.turn_id AS resume_from
                FROM visible v LEFT JOIN vault_resumes r ON r.turn_id=v.turn_id
                LEFT JOIN vault_cards c ON c.id=r.card_id AND c.sid=?
                LEFT JOIN plan_steps p ON p.turn_id=c.turn_id AND p.target='general'
                LEFT JOIN visible source ON source.turn_id=coalesce(p.plan_id,c.turn_id)
                    AND source.ordinal<v.ordinal
            ), members(ordinal,turn_id,topic,terminal) AS (
                SELECT ordinal,turn_id,coalesce(nullif(intent_parent,''),turn_id),terminal
                FROM links WHERE resume_from IS NULL
                UNION ALL
                SELECT l.ordinal,l.turn_id,m.topic,l.terminal
                FROM members m JOIN links l ON l.resume_from=m.turn_id
            ), recent AS (
                SELECT topic,max(ordinal) AS activity FROM members
                GROUP BY topic HAVING max(terminal)=1 AND max(ordinal)<?
                ORDER BY activity DESC LIMIT ?
            )
            SELECT {COLUMNS}, g.activity, (SELECT count(*) FROM recent) AS topic_count
            FROM (SELECT * FROM recent ORDER BY activity DESC LIMIT ?) g
            JOIN members m ON m.topic=g.topic AND m.terminal
            JOIN turns t ON t.ordinal=m.ordinal
            ORDER BY g.activity,m.ordinal""", (incomplete,sid,through,sid,before,limit+1,limit))
        more = bool(rows and rows[0]["topic_count"]>limit)
        if more:
            before = rows[0]["activity"]
    token = db.key_cipher.encrypt(json.dumps([scope,through,before]).encode()).decode() if more else None
    return rows,token
