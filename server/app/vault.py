"""Key-owned credential metadata and capability grants. Callers hold the Store lock."""
import base64
import hmac
import json
from cryptography.fernet import Fernet
import time
from .store import uid, encoded, digest
from .sheets_mcp_client import SheetsMcpError
from . import execution_approval, skill_files, tool_history, tool_policy, secret_contract

from . import temporary_secrets as temporary

SCHEMA = """
CREATE TABLE IF NOT EXISTS vault_items(
 owner_id TEXT REFERENCES clients ON DELETE CASCADE, id TEXT PRIMARY KEY,
 label TEXT NOT NULL, category TEXT NOT NULL, fields TEXT NOT NULL, cipher BLOB NOT NULL,
 revision TEXT NOT NULL, last_use REAL, UNIQUE(owner_id,label), UNIQUE(owner_id,id));
CREATE TABLE IF NOT EXISTS vault_interactive_items(
 owner_id TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY(owner_id,item),
 FOREIGN KEY(owner_id,item) REFERENCES vault_items(owner_id,id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS vault_links(
 owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, scope TEXT NOT NULL, target TEXT NOT NULL,
 item TEXT NOT NULL, stamp TEXT NOT NULL, mode TEXT NOT NULL, conditions TEXT NOT NULL,
 revision TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,scope,target),
 FOREIGN KEY(owner_id,item) REFERENCES vault_items(owner_id,id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS vault_field_maps(
 owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, scope TEXT NOT NULL, target TEXT NOT NULL,
 mapping TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,scope,target),
 FOREIGN KEY(owner_id,tool_id,scope,target) REFERENCES vault_links(owner_id,tool_id,scope,target) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS vault_cards(
 id TEXT PRIMARY KEY, owner_id TEXT REFERENCES clients ON DELETE CASCADE,
 sid TEXT REFERENCES sessions ON DELETE CASCADE, turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, target TEXT NOT NULL,
 revision TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS vault_link_reviews(
 turn_id TEXT NOT NULL, sequence INTEGER NOT NULL, challenge TEXT, expires REAL, renewed REAL,
 PRIMARY KEY(turn_id,sequence), FOREIGN KEY(turn_id,sequence) REFERENCES events ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS vault_resumes(
 card_id TEXT PRIMARY KEY REFERENCES vault_cards(id) ON DELETE CASCADE,
 turn_id TEXT NOT NULL UNIQUE REFERENCES turns(turn_id) ON DELETE CASCADE,
 link_revision TEXT NOT NULL, item_revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vault_jobs(
 id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE, stamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vault_schedules(
 id TEXT PRIMARY KEY REFERENCES schedules ON DELETE CASCADE, owner_id TEXT REFERENCES clients ON DELETE CASCADE,
 tool_id TEXT NOT NULL, target TEXT NOT NULL, item TEXT NOT NULL, blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS vault_runs(
 id TEXT PRIMARY KEY REFERENCES scheduled_tool_runs ON DELETE CASCADE, stamp TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS vault_service_removed AFTER DELETE ON managed_services BEGIN
 DELETE FROM vault_links WHERE owner_id=OLD.owner_id AND scope='service:'||OLD.registration_id;
END;
""" + temporary.SCHEMA
PATH="/v1/tool-library/vault"


def require(ok, code="vault_invalid"):
    if not ok:
        raise SheetsMcpError(code)


def text(value, size=128):
    require(isinstance(value,str) and value.isprintable() and value.strip() and len(value)<=size)
    return value


async def enabled(db,owner):
    require(await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled",(owner,))
            ,"tool_not_allowed")


async def stamp(db,owner,script):
    spec=execution_approval.descriptor(script.tool_id,script.version,script.name,script.entry["operations"])
    row=await db.one("SELECT MAX(sequence) seq FROM tool_activations WHERE owner_id=? AND tool_id=? AND version=?",(owner,script.tool_id,script.version))
    return tool_history.fingerprint([execution_approval.signature(spec),row["seq"]])


async def expire_reactivated(db,owner,script):
    if fields(script):
        await db.run("UPDATE vault_links SET stamp='' WHERE owner_id=? AND tool_id=? AND stamp=?",
                     (owner,script.tool_id,await stamp(db,owner,script)))


def fields(script):
    return script.entry.get("secret_fields",[])


def device(script,args):
    return text(args.get(script.entry["target_field"]))


def scope(channel):
    # Execution uses general. Approval renewal can pass the stored scope itself.
    if channel in ("general", "chat"):
        return "chat"
    require(isinstance(channel, str) and channel.startswith("service:") and channel[8:], "tool_not_allowed")
    return channel


def cipher(db,owner):
    key=hmac.digest(db.vault_root_key,b"marui-vault-v1\x00"+owner.encode(),"sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def seal(db,owner,item,rev,values):
    return cipher(db,owner).encrypt(encoded([owner,item,rev,values]).encode())


def open_values(db,record):
    try:
        owner,item,rev,values=json.loads(cipher(db,record["owner_id"]).decrypt(record["cipher"]))
        require((owner,item,rev)==(record["owner_id"],record["id"],record["revision"]))
        return values
    except Exception:
        raise SheetsMcpError("vault_unavailable") from None


async def catalog(db,owner,*,secure=False,chat_only=False):
    await enabled(db,owner)
    skills=(await skill_files.load(db,owner))["skills"]
    services=[] if chat_only else await db.all("""SELECT m.registration_id,m.session_id,p.skill_ids,COALESCE(p.display_name,m.service_id) name
        FROM managed_services m JOIN managed_service_profiles p USING(registration_id)
        WHERE m.owner_id=? AND m.enabled AND m.ubuntu_runner""",(owner,))
    tools=[]
    local_rows=await db.all("""SELECT DISTINCT skill,session_id,managed_service_id,service_connection_id FROM local_scripts JOIN sessions USING(session_id)
                    WHERE owner_id=? AND status IN ('active','idle')""",(owner,))
    if chat_only:
        local_rows = [row for row in local_rows if not row["managed_service_id"] and not row["service_connection_id"]]
    sessions={json.loads(r["skill"])["id"]:r["session_id"] for r in local_rows}
    managed={json.loads(r["skill"])["id"]:r["managed_service_id"] for r in local_rows if r["managed_service_id"]}
    for s in tool_history.scripts(owner,skills+[json.loads(r["skill"]) for r in local_rows]):
        if not fields(s): continue
        permanent,_=temporary.partition(fields(s))
        if not secure and not permanent:continue
        scopes=[] if s.skill["id"] in managed else [{"id":"chat","name":"일반"}]
        scopes.extend({"id":"service:"+r["registration_id"],"name":r["name"]} for r in services
                      if s.skill["id"] in json.loads(r["skill_ids"]) or
                      (managed.get(s.skill["id"])==r["registration_id"] and sessions.get(s.skill["id"])==r["session_id"]))
        tools.append(dict(id=s.tool_id,name=s.name,version=s.version,fields=fields(s) if secure else permanent,
                          **(dict(local_file=secret_contract.local_file(s.entry),binding=secret_contract.binding(s.entry),file_input="gateway.file.input" in s.entry["operations"],
                                  target_schema=s.entry["input_schema"]["properties"][s.entry["target_field"]]) if secure else {}),
                          **({"session":sessions[s.skill["id"]]} if s.skill["id"] in sessions else {}),
                          target=s.entry["target_field"],stamp=await stamp(db,owner,s),scopes=scopes))
    items=await db.all("SELECT id,label,category,fields,revision,last_use FROM vault_items WHERE owner_id=? ORDER BY label",(owner,))
    for i in items:i["fields"]=json.loads(i["fields"])
    links=await db.all("""SELECT l.*, m.mapping FROM vault_links l LEFT JOIN vault_field_maps m
        USING(owner_id,tool_id,scope,target) WHERE l.owner_id=? ORDER BY l.tool_id,l.scope,l.target""",(owner,))
    if chat_only:
        links = [row for row in links if row["scope"] == "chat"]
    for link in links:
        mapping=link.pop("mapping")
        if mapping:
            link["mapping"]=json.loads(mapping)
        link["conditions"]=json.loads(link["conditions"])
        link["review"]=not any(t["id"]==link["tool_id"] and t["stamp"]==link["stamp"] for t in tools)
        link.pop("owner_id")
    schedules=await db.all("""SELECT v.id,v.tool_id,v.target,v.item,v.blocked,s.status,s.next_run_at,
      json_extract(s.spec,'$.title') title FROM vault_schedules v JOIN schedules s ON s.schedule_id=v.id
      WHERE v.owner_id=? ORDER BY v.id""",(owner,))
    revision=tool_history.fingerprint([tools,links,schedules,[(i["id"],i["revision"]) for i in items]])
    return dict(tools=tools,items=items,links=links,schedules=schedules,revision=revision)


FIELD_LABELS = {"username":"사용자 이름", "password":"비밀번호", "api_key":"API 키",
                "access_token":"액세스 토큰", "ssh_key":"SSH 키", "certificate":"인증서", "custom":"사용자 지정"}


def standalone_fields(fields):
    # Only identifiers and types are public metadata. Never copy submitted values into it.
    require(isinstance(fields, list) and 1 <= len(fields) <= 12)
    defs = []
    seen = set()
    for field in fields:
        require(isinstance(field, dict) and set(field) == {"id", "kind"})
        name, kind = field["id"], field["kind"]
        require(isinstance(name, str) and secret_contract.FIELD.fullmatch(name) and name not in seen)
        require(kind in secret_contract.KINDS)
        seen.add(name)
        defs.append(dict(id=name, kind=kind, label=FIELD_LABELS[kind], purpose=name))
    return defs


def mapped_values(required, stored, values, mapping):
    """Only release fields declared by the tool and explicitly linked by the user."""
    kinds = {f["id"]: f["kind"] for f in stored}
    require(isinstance(mapping, dict) and set(mapping) <= {f["id"] for f in required})
    result = {}
    for field in required:
        name = field["id"]
        source = mapping.get(name, name)
        require(isinstance(source, str) and kinds.get(source) == field["kind"]
                and (source in values or not field.get("required", True)), "vault_fields_missing")
        if source in values:
            result[name] = values[source]
    return result


def checked_values(defs,values):
    require(isinstance(values,dict) and len(values)<=12 and len(encoded(values).encode())<=65536)
    require(all(isinstance(v,str) and v and "\x00" not in v for v in values.values()))
    require(set(values)<={f["id"] for f in defs} and all(f["id"] in values for f in defs if f.get("required",True)))
    return values


async def change(db,owner,body,*,card=None):
    """Settings edits require a fresh impact snapshot. A card may only create or link."""
    data=await catalog(db,owner,secure=bool(card))
    require(body.get("revision")==data["revision"],"vault_changed")
    action=body.get("action")
    item=body.get("item")
    meta=next((i for i in data["items"] if i["id"]==item),None)
    links=[l for l in data["links"] if l["item"]==item]
    if card:
        require(action=="bind" and body.get("tool_id")==card["tool_id"] and body.get("target")==card["target"]
                and body.get("scope")=="chat" and not any(l["tool_id"]==card["tool_id"] and
                l["target"]==card["target"] and l["scope"]=="chat" for l in data["links"]),"vault_settings_required")
    if action in ("delete","replace"):
        require(meta and body.get("confirm") is True)
        if action=="delete":
            await invalidate(db,owner,links,permanent=True)
            await db.run("DELETE FROM vault_items WHERE owner_id=? AND id=?",(owner,item))
        else:
            rec=await db.one("SELECT * FROM vault_items WHERE owner_id=? AND id=?",(owner,item))
            prior=open_values(db,rec)
            updates=body.get("values",{})
            require(isinstance(updates,dict))
            values=checked_values(meta["fields"],prior|updates)
            changed={k for k in updates if prior.get(k)!=updates[k]}
            password_only=all(f["kind"]=="password" for f in meta["fields"] if f["id"] in changed)
            rev=uid("value")
            label=text(body.get("label",meta["label"]),80)
            require(not any(i["label"]==label and i["id"]!=item for i in data["items"]),"vault_duplicate")
            await db.run("UPDATE vault_items SET cipher=?,revision=?,label=?,category=? WHERE owner_id=? AND id=?",
                (seal(db,owner,item,rev,values),rev,label,text(body.get("category",meta["category"]),48),owner,item))
            if not password_only:
                await invalidate(db,owner,links,permanent=True)
                await db.run("UPDATE vault_links SET stamp='' WHERE owner_id=? AND item=?",(owner,item))
            elif changed:
                await invalidate(db,owner,links,permanent=False)
        return {"ok":True,"affected":len(links)}
    if action in ("detach","policy"):
        selected=body.get("links")
        require(isinstance(selected,list) and selected)
        matches=[l for l in data["links"] if l["revision"] in selected]
        require(len(matches)==len(selected))
        await invalidate(db,owner,matches,permanent=action=="detach")
        for l in matches:
            if action=="detach":
                await db.run("DELETE FROM vault_links WHERE owner_id=? AND revision=?",(owner,l["revision"]))
            else:
                mode,conditions=policy(body)
                require(not l["review"],"vault_review_required")
                await db.run("UPDATE vault_links SET mode=?,conditions=?,revision=? WHERE owner_id=? AND revision=?",
                             (mode,conditions,uid("link"),owner,l["revision"]))
        return {"ok":True,"affected":len(matches)}
    require(action in ("bind","create"))
    mapping=body.get("mapping", {})
    require(isinstance(mapping,dict) and (not mapping or (item and not card and action=="bind")))
    if action=="create" and "tool_id" not in body:
        require(not item and set(body)<={"action","revision","fields","label","category","values"})
        defs=standalone_fields(body.get("fields"))
    else:
        tool=next((t for t in data["tools"] if t["id"]==body.get("tool_id")),None)
        require(tool and tool["version"]==body.get("version"),"tool_version_changed")
        defs=temporary.partition(tool["fields"])[0]
        require(defs)
    if not item:
        label=text(body.get("label"),80)
        require(not any(i["label"]==label for i in data["items"]),"vault_duplicate")
        item,rev=uid("account"),uid("value")
        values=checked_values(defs,body.get("values"))
        await db.run("INSERT INTO vault_items VALUES(?,?,?,?,?,?,?,NULL)",
            (owner,item,label,text(body.get("category") or "일반",48),encoded(defs),seal(db,owner,item,rev,values),rev))
    else:
        require(meta and action=="bind" and not body.get("values"))
        rec=await db.one("SELECT * FROM vault_items WHERE owner_id=? AND id=?",(owner,item))
        values=open_values(db,rec)
        mapped_values(defs,meta["fields"],values,mapping)
    if action=="create":return {"ok":True,"item":item}
    target,area=text(body.get("target")),body.get("scope")
    require(any(s["id"]==area for s in tool["scopes"]))
    mode,conditions=policy(body)
    old=[l for l in data["links"] if (l["tool_id"],l["scope"],l["target"])==(tool["id"],area,target)]
    # A settings edit may move a link. Never transfer its schedules to another target
    # or replace a different link. The enclosing settings transaction covers both ends.
    if "edit_link" in body:
        require(not card and body.get("confirm") is True)
        revision=body["edit_link"]
        if revision is not None:
            previous=next((l for l in data["links"] if l["revision"]==revision),None)
            require(previous and previous["tool_id"]==tool["id"],"vault_changed")
            if (previous["scope"],previous["target"])!=(area,target):
                require(not old,"vault_link_exists")
                await invalidate(db,owner,[previous],permanent=True)
                await db.run("DELETE FROM vault_links WHERE owner_id=? AND revision=?",(owner,revision))
        else:
            require(not old,"vault_link_exists")
    await invalidate(db,owner,old,permanent=False)
    await db.run("INSERT OR REPLACE INTO vault_links VALUES(?,?,?,?,?,?,?,?,?)",
        (owner,tool["id"],area,target,item,tool["stamp"],mode,conditions,uid("link")))
    # REPLACE cascades the old mapping, including when reconnecting with matching IDs.
    if mapping:
        await db.run("INSERT INTO vault_field_maps VALUES(?,?,?,?,?)",
                     (owner,tool["id"],area,target,encoded(mapping)))
    if area=="chat":
        selected=body.get("schedules",[])
        require(isinstance(selected,list))
        for s in data["schedules"]:
            if s["tool_id"]!=tool["id"] or s["target"]!=target:continue
            if s["id"] in selected:
                if s["blocked"]==1:
                    from .schedules import StoredSpec
                    saved=await db.one("SELECT spec FROM schedules WHERE schedule_id=?",(s["id"],))
                    due=StoredSpec.model_validate_json(saved["spec"]).next_time(time.time())
                    if due:
                        await db.run("UPDATE schedules SET status='active',next_run_at=? WHERE schedule_id=? AND status='paused'",(due,s["id"]))
                await db.run("UPDATE vault_schedules SET item=?,blocked=0 WHERE id=?",(item,s["id"]))
            elif s["item"]!=item:
                await block_schedule(db,s["id"])
    return {"ok":True,"item":item}


async def review_links(db,session,versions,target=None):
    """Called under the store lock. Never include plaintext or stored field values."""
    from . import tool_schema
    owner,sid = session["owner_id"],session["session_id"]
    service = session["managed_service_id"]
    channel = tool_policy.execution_channel(session)
    if session["service_connection_id"] or session["ephemeral"] or session["status"] not in ("active","idle"):
        return []
    if service and not await db.one("""SELECT 1 FROM managed_services WHERE owner_id=? AND registration_id=?
            AND session_id=? AND enabled AND ubuntu_runner""",(owner,service,sid)):
        return []
    data = await catalog(db,owner,secure=True,chat_only=not service)
    config = await tool_policy.execution_settings(db,owner,service)
    disabled = {r["name"] for r in await db.all(
        "SELECT name FROM session_tool_settings WHERE session_id=? AND mode='disabled'", (sid,))}
    tools = {t["id"]:t for t in data["tools"]}
    accounts = {i["id"]:i for i in data["items"]}
    reviews = []
    for link in data["links"]:
        if (link["scope"]!=scope(channel) or not link["review"]
                or (target is not None and link["target"]!=target)):
            continue
        tool = tools.get(link["tool_id"])
        if not tool or versions.get(tool["id"])!=tool["version"] or tool_policy.mode(config,tool["id"],channel)=="disabled":
            continue
        if tool.get("session"):
            if (tool["session"]!=sid or tool["name"] in disabled
                    or tool_policy.mode(config,"gateway.tool_develop",channel)=="disabled"):
                continue
        elif not service and channel not in tool_policy.rule(config,tool["id"])["links"]:
            continue
        audience = next((s["name"] for s in tool["scopes"] if s["id"]==link["scope"]),None)
        fields,_ = temporary.partition(tool["fields"])
        if not audience or not fields or not tool_schema.matches(link["target"],tool["target_schema"]):
            continue
        account = accounts[link["item"]]
        mapping = link.get("mapping",{})
        try:
            mapped_values(fields,account["fields"],{f["id"]:True for f in account["fields"]},mapping)
        except SheetsMcpError:
            continue
        public = dict(tool_id=tool["id"],name=tool["name"],version=tool["version"],
                      scope="이 대화" if tool.get("session") and not service else audience,
                      target=link["target"],target_field=tool["target"],alias=account["label"],
                      mode=link["mode"],conditions=link["conditions"],
                      fields=[dict(id=f["id"],label=f["label"],purpose=f["purpose"],
                                   source=mapping.get(f["id"],f["id"])) for f in fields],
                      snapshot=tool_history.fingerprint([owner,sid,tool,link,account["revision"]]))
        reviews.append((public,link,tool,account))
    return reviews


async def current_link(db, session, review):
    matches = await review_links(db, session, {review["tool_id"]:review["version"]}, review["target"])
    require(len(matches)==1 and matches[0][0]==review,"vault_changed")
    return matches[0]


async def renew_link(db,session,review):
    """Validate the exact grant again within the browser decision transaction."""
    owner = session["owner_id"]
    _,link,tool,account = await current_link(db,session,review)
    record = await db.one("SELECT * FROM vault_items WHERE owner_id=? AND id=?",(owner,account["id"]))
    fields,_ = temporary.partition(tool["fields"])
    mapped_values(fields,account["fields"],open_values(db,record),link.get("mapping",{}))
    await invalidate(db,owner,[link],permanent=False)
    changed = await db.run("""UPDATE vault_links SET stamp=?,revision=?
        WHERE owner_id=? AND tool_id=? AND scope=? AND target=? AND revision=?""",
        (tool["stamp"],uid("link"),owner,tool["id"],link["scope"],link["target"],link["revision"]))
    require(changed==1,"vault_changed")


async def timed_out_reviews(db, tid):
    # Read the host's paired events, including timeouts before this feature shipped.
    # Never infer an approval from a model reply or a generic timeout notice.
    return await db.all("""SELECT a.sequence, a.payload, r.challenge, r.expires, r.renewed
        FROM events a JOIN events b ON b.turn_id=a.turn_id AND b.sequence>a.sequence
        LEFT JOIN vault_link_reviews r ON r.turn_id=a.turn_id AND r.sequence=a.sequence
        WHERE a.turn_id=? AND a.event_type='approval.requested' AND b.event_type='approval.resolved'
        AND json_extract(a.payload,'$.approval.vault_review') IS NOT NULL
        AND json_extract(a.payload,'$.approval.id')=json_extract(b.payload,'$.approval_id')
        AND json_extract(b.payload,'$.decision')='deny'
        AND json_extract(b.payload,'$.reason')='approval_timed_out'""", (tid,))


async def expired_cards(db, tid):
    # The visible chat may own a plan step or a managed service's internal turn.
    sources = await db.all("""WITH roots(id) AS (
            SELECT ? UNION SELECT part_turn_id FROM turn_parts WHERE batch_turn_id=?),
        sources(id) AS (SELECT id FROM roots UNION SELECT t.turn_id FROM service_tasks j
            JOIN turns t ON t.service_task_id=j.task_id AND t.session_id=j.service_session_id
            WHERE j.source_turn_id IN roots)
        SELECT t.turn_id, t.session_id FROM turns t JOIN sessions s USING(session_id)
        JOIN turn_notices n USING(turn_id) WHERE t.turn_id IN sources AND n.code='approval_timed_out'
            AND t.status='completed' AND NOT t.cancel_requested AND t.superseded_by_turn_id IS NULL
            AND t.ordinal>=s.context_start AND s.status IN ('active','idle')
            AND s.owner_id=(SELECT owner_id FROM turns JOIN sessions USING(session_id) WHERE turn_id=?)""",
        (tid, tid, tid))
    cards = []
    for source in sources:
        for row in await timed_out_reviews(db, source["turn_id"]):
            approval = json.loads(row["payload"])["approval"]
            review = approval["vault_review"]
            cards.append(dict(source,id=approval["id"],name=review["name"],target=review["target"],
                              renewed=bool(row["renewed"])))
    return cards


async def link_decision(db, session, turn, login, approval_id, action, nonce):
    """Fresh link-only consent. No turn creation, resumption, execution or scheduling."""
    from .approvals import scheduled_turn
    tid = turn["turn_id"]
    require(turn["status"]=="completed" and not turn["cancel_requested"] and not turn["superseded_by_turn_id"]
            and turn["ordinal"]>=session["context_start"]
            and not await scheduled_turn(db,session["owner_id"],tid), "approval_closed")
    for row in await timed_out_reviews(db, tid):
        approval = json.loads(row["payload"])["approval"]
        if approval["id"]==approval_id:
            break
    else:
        raise SheetsMcpError("approval_closed")
    require(not row["renewed"], "approval_closed")
    key = (tid, row["sequence"])
    review = approval["vault_review"]
    if action=="open":
        require(nonce is None)
        await current_link(db, session, review)
        nonce = uid("review")
        await db.run("""INSERT INTO vault_link_reviews(turn_id,sequence,challenge,expires)
            VALUES(?,?,?,?) ON CONFLICT(turn_id,sequence) DO UPDATE SET
            challenge=excluded.challenge,expires=excluded.expires""",
            (*key, digest(login+nonce), time.time()+execution_approval.CONSENT_SECONDS))
        return dict(vault_review=review, nonce=nonce)
    require(nonce and row["challenge"]==digest(login+nonce) and row["expires"]>time.time(), "approval_closed")
    if action=="cancel":
        await db.run("DELETE FROM vault_link_reviews WHERE turn_id=? AND sequence=?", key)
        return dict(cancelled=True)
    require(action=="renew")
    await renew_link(db,session,review)
    await db.run("UPDATE vault_link_reviews SET renewed=?,challenge=NULL,expires=NULL WHERE turn_id=? AND sequence=?",
                 (time.time(), *key))
    return dict(renewed=True, executed=False)


async def request_reviews(gateway,turn,signal,versions,target=None):
    """Suspend the original call before execution. No new turn or replay on approval."""
    from .approvals import scheduled_turn
    if any(turn.get(k) for k in ("automation_kind","read_only_plan","marui_request_id","ephemeral")):
        return False
    db = gateway.db
    async with db.lock:
        if await scheduled_turn(db,turn["owner_id"],turn["turn_id"]):
            return False
        session = await db.one("""SELECT s.* FROM sessions s JOIN turns t USING(session_id)
            WHERE s.owner_id=? AND s.session_id=? AND t.turn_id=? AND t.status='running'
            AND NOT t.cancel_requested AND t.superseded_by_turn_id IS NULL AND t.ordinal>=s.context_start""",
            (turn["owner_id"],turn["session_id"],turn["turn_id"]))
        if not session:
            return False
        reviews = await review_links(db,session,versions,target)
    if not reviews:
        return False
    for review,_,_,_ in reviews:
        # Do not reprompt for the same binding after denial or expiry in this request.
        asked = turn.setdefault("_vault_reviews",[])
        key = tool_history.fingerprint([review["tool_id"],review["target"]])
        if key in asked or signal.is_set():
            return False
        asked.append(key)
        request = dict(title="비밀값 재승인",details=review["name"],single_use=True,vault_review=review)
        if not await gateway.approvals.request(turn,signal,request,scope="general_other"):
            return False
        asked.remove(key)
    return not signal.is_set()


async def after_edit(flow,versions,result):
    if not result.get("vault_review_required"):
        return result
    if await request_reviews(flow.gateway,flow.turn,flow.signal,versions):
        result.update(vault_review_required=False,vault_reapproved=True)
        if result.get("next")=="review_vault":
            result["next"]="done" if result.get("promoted") else "run"
    else:
        async with flow.db.lock:
            for row in await timed_out_reviews(flow.db, flow.turn["turn_id"]):
                review = json.loads(row["payload"])["approval"]["vault_review"]
                if versions.get(review["tool_id"])==review["version"]:
                    result.update(vault_review_expired=True, next="stop")
                    break
    return result


async def resolve_for_call(gateway,turn,signal,owner,sid,tid,version,args,channel,*,library=False):
    """Only retry the credential lookup, never a job. Release the store lock while waiting."""
    db = gateway.db
    for attempt in range(2):
        async with db.lock:
            script = tool_history.target(owner,await skill_files.load(db,owner),tid)
            if not script and not library:
                from .tool_runtime import temporary_target
                script = await temporary_target(db,owner,sid,tid,version)
            if not script or not fields(script):
                return script,None,None
            require(script.version==version,"tool_version_changed")
            target = device(script,args)
            cid = await temporary.for_turn(db,turn,script,target) if channel in tool_policy.CHAT_CHANNELS else None
            try:
                auth = await resolve(db,owner,script,args,channel,session=sid,turn_id=turn["turn_id"],cid=cid)
                return script,auth,cid
            except SheetsMcpError as exc:
                if (attempt or exc.code!="vault_review_required" or turn.get("secure_resume")
                        or turn.get("selected_attachment") or turn.get("owner_id")!=owner
                        or turn.get("session_id")!=sid):
                    raise
        require(await request_reviews(gateway,turn,signal,{tid:version},target),"vault_review_required")


def policy(body):
    mode=body.get("mode","ask")
    rule=body.get("conditions",{})
    require(mode in ("ask","auto","conditional") and isinstance(rule,dict) and len(encoded(rule))<=2048)
    if mode=="conditional":
        require(rule and set(rule)<= {"channel","field","equals"} and "field" in rule and "equals" in rule)
        text(rule["field"],64)
        require(isinstance(rule["equals"],(str,int,bool)) and rule.get("channel") in (None,"general","service","schedule"))
    else:rule={}
    return mode,encoded(rule)


async def block_schedule(db,key):
    # Keep manually paused and completed schedules inactive on re-link.
    paused=await db.run("""UPDATE schedules SET status='paused',pause_until=NULL,retry_at=NULL
                         WHERE schedule_id=? AND status='active'""",(key,))
    await db.run("UPDATE vault_schedules SET blocked=? WHERE id=? AND NOT blocked",(1 if paused else 2,key))


async def invalidate(db,owner,links,*,permanent):
    for l in links:
        if l["scope"]!="chat":continue
        args=(owner,l["tool_id"],l["target"])
        sub="SELECT id FROM vault_schedules WHERE owner_id=? AND tool_id=? AND target=?"
        from .scheduled_tools import cancel_pending
        for row in await db.all(sub,args):
            if permanent:await block_schedule(db,row["id"])
            await cancel_pending(db,row["id"])

async def resolve(db,owner,script,args,channel,*,schedule=False,session=None,turn_id=None,cid=None):
    if not fields(script):
        return None
    await enabled(db,owner)
    if schedule and channel.startswith("service:"):raise SheetsMcpError("vault_review_required")
    secret_contract.validate(script.entry)
    require(not any(f["id"] in args for f in fields(script)),"vault_argument_forbidden")
    if cid:
        require(not schedule,"temporary_secret_unavailable")
        return await temporary.resolve(db,owner,script,args,channel,session,turn_id,cid)
    require(not secret_contract.binding(script.entry),temporary.REQUIRED)
    return await permanent_auth(db,owner,script,args,channel,schedule=schedule)


async def permanent_auth(db,owner,script,args,channel,*,schedule=False):
    target=device(script,args)
    row=await db.one("""SELECT l.*,v.label,v.revision AS value_revision,
        EXISTS(SELECT 1 FROM vault_interactive_items i WHERE i.owner_id=l.owner_id AND i.item=l.item) AS interactive
        FROM vault_links l JOIN vault_items v ON v.id=l.item AND v.owner_id=l.owner_id
        WHERE l.owner_id=? AND l.tool_id=? AND l.scope=? AND l.target=?""",
        (owner,script.tool_id,scope(channel),target))
    require(row,"credential_required")
    require(row["stamp"]==await stamp(db,owner,script),"vault_review_required")
    # A copied credential requiring individual consent must never inherit
    # the automatic execution grant for an unattended reservation.
    interactive = bool(row["interactive"] and row["mode"]=="ask")
    require(not (schedule and interactive), "vault_interactive_required")
    rule=json.loads(row["conditions"])
    context="schedule" if schedule else "service" if scope(channel)!="chat" else channel
    allowed=row["mode"]=="auto" or (row["mode"]=="conditional"
        and rule.get("channel",context)==context and rule["field"] in args
        and encoded(args[rule["field"]])==encoded(rule["equals"]))
    return dict(item=row["item"],target=target,alias=row["label"],ask=not allowed,interactive=interactive,
                proof=tool_history.fingerprint([owner,script.tool_id,channel,target,row["item"],
                    row["stamp"],row["revision"],row["value_revision"],context]))


async def approve(gateway,turn,signal,request,spec,args,*,operations=None):
    """Bind a chat approval to a single credential revision before entering the queue."""
    auth=retry=None
    if spec["operations"]:
        db,owner=gateway.db,turn["owner_id"]
        script,auth,cid = await resolve_for_call(gateway,turn,signal,owner,turn["session_id"],
            spec["id"],spec["version"],args,"general",library=spec["library"])
        if auth:
            async with db.lock:
                # The model may spend time reasoning between resume and tool use.
                # A replacement account must not inherit this particular submit.
                selected = turn.get("selected_attachment") if "gateway.file.input" in spec["operations"] else None
                if cid:
                    require(operations is not None,"temporary_secret_unavailable")
                    request["single_use"]=True
                    request["temporary_secret"]=True
                    request["title"]+=" · 임시 비밀값 사용"
                    request["details"]+="\n"+encoded({"현재 대화에서 이번 실행만 허용":auth["file"],
                        "도구 버전":script.version})
                elif turn.get("secure_resume") or selected:
                    from . import secure_actions
                    resume_id = selected["resume_id"] if selected else turn["turn_id"]
                    saved = await secure_actions.resume_card(db,turn,resume_id)
                    require(saved,"secure_target_unavailable")
                    if saved["tool_id"]==script.tool_id:
                        link=await secure_actions.binding(db,saved)
                        require(link and saved["version"]==script.version and saved["target"]==auth["target"]
                                and all(link[k]==saved[k] for k in ("link_revision","item_revision")),
                                "vault_review_required")
                        if selected:
                            require(operations is not None,"attachment_unavailable")
                            retry = selected
                            request["details"]+="\n"+encoded({"이전 첨부 파일":retry["name"],"참조":retry["ref"]})
                            request["title"]+=" · 이전 첨부 사용"
                            request["single_use"]=True
                            auth["ask"]=True
            request["details"]+="\n"+encoded({"대상":auth["target"],**({"계정 별칭":auth["alias"]} if auth["alias"] else {}),
                "허용 필드":[f["label"] for f in fields(script)]})
            if secret_contract.local_file(script.entry):
                spec=dict(spec,local_file=True)
                request["details"]+="\n도구와 패키지가 허용 필드 원문을 받습니다. 실행 중 외부·LAN 통신은 차단됩니다."
            else:
                request["details"]+="\n도구와 패키지가 허용 필드 원문을 받아 외부·LAN으로 전송할 수 있습니다."
            if auth["ask"] and auth.get("temporary"):
                request["vault_confirmation"]=True
            elif auth["ask"]:
                if auth.get("interactive"):
                    request["single_use"]=True
                    request["requires_presence"]=True
                if not retry and not auth.get("interactive"):
                    # Only the live approval holds this callback. Never serialize account identifiers.
                    async def approve_link():
                        channel = "general"
                        current = await permanent_auth(db,owner,script,args,channel)
                        require(current["proof"] == auth["proof"], "vault_changed")
                        data = await catalog(db,owner,secure=True,chat_only=True)
                        link = next((l for l in data["links"] if l["tool_id"] == script.tool_id
                                     and l["scope"] == "chat" and l["target"] == auth["target"]), None)
                        require(link and not link["review"] and link["mode"] != "auto","vault_changed")
                        require(not any(s["tool_id"] == script.tool_id and s["target"] == auth["target"]
                                        for s in data["schedules"]),"vault_settings_required")
                        revision = uid("link")
                        await db.run("""UPDATE vault_links SET mode='auto',conditions='{}',revision=?
                            WHERE owner_id=? AND revision=?""",(revision,owner,link["revision"]))
                        await db.run("""UPDATE vault_resumes SET link_revision=?
                            WHERE turn_id=? AND link_revision=?""",(revision,turn["turn_id"],link["revision"]))
                        auth.update(await permanent_auth(db,owner,script,args,channel))
                    if not await db.one("SELECT 1 FROM vault_schedules WHERE owner_id=? AND tool_id=? AND target=?",
                                        (owner,script.tool_id,auth["target"])):
                        spec = dict(spec,approve_link=approve_link)
                        request["vault_auto_available"] = True
                request["title"]+=" · 이 실행에 계정 사용 허용"
                request["vault_confirmation"]=True
    require(await gateway.approvals.request(turn,signal,request,scope="general_other",execution=spec),
            "cancelled" if signal.is_set() else "tool_approval_denied")
    if auth and auth.get("temporary"):
        operations.temporary_card=auth["temporary"]
    if retry:
        # The grant belongs only to this invocation, never to concurrent or later jobs.
        operations.approved_attachment = retry
    return auth and auth["proof"]


async def check_job(db,j,script,args):
    saved=await db.one("SELECT stamp FROM vault_jobs WHERE id=?",(j["job_id"],))
    if not saved and not fields(script):return
    grant=await db.one("SELECT card_id FROM temporary_secret_jobs WHERE job_id=?",(j["job_id"],))
    auth=await resolve(db,j["owner_id"],script,args,j["channel"],schedule=j["request_id"].startswith("scheduled:"),
                       session=j.get("session_id"),turn_id=j.get("turn_id"),cid=grant and grant["card_id"])
    require(saved and auth and auth["proof"]==saved["stamp"],"vault_changed")
    return auth


async def supply(db,j,script,args):
    auth=await check_job(db,j,script,args)
    if not auth:return {}
    scoped={}
    if auth.get("temporary"):
        scoped=await temporary.supply(db,j["owner_id"],auth)
        auth=auth["permanent"]
        if not auth:return scoped
    row=await db.one("SELECT * FROM vault_items WHERE owner_id=? AND id=?",(j["owner_id"],auth["item"]))
    values=open_values(db,row)
    await db.run("UPDATE vault_items SET last_use=? WHERE id=?",(time.time(),row["id"]))
    mapped=await db.one("""SELECT mapping FROM vault_field_maps
        WHERE owner_id=? AND tool_id=? AND scope=? AND target=?""",
        (j["owner_id"],script.tool_id,scope(j["channel"]),auth["target"]))
    return scoped | mapped_values(temporary.partition(fields(script))[0],json.loads(row["fields"]),values,
                         json.loads(mapped["mapping"]) if mapped else {})



async def migrate_v49_links(db):
    """Preserve validated credentials only if both source and activation are unchanged."""
    contracts = {'gateway.network': "Direct outbound LAN/Internet access in the single network slot. No protocol or destination filter. operation('gateway.network') -> {live:true}, mock {live:false} offline. For credentials declare secret_fields and target_field. Read only declared fields locally using operation('gateway.secret',field=id)['value']. For video, check requests.tool_modules for av and PIL. Keep authentication and decoding in the tool, never log private URLs.", 'gateway.preview': "General direct jobs can repeatedly publish JPEGs (content as base64, <=192 KiB each). Ordinary previews last 15s. For approved stream cards declare only gateway.network and gateway.preview, check job.get('preview_card'), limit to 3 fps, <=100 KiB each, <=300s or tool timeout. Never return frames to the model.", 'gateway.runtime': 'no arguments -> limits and declared SDK operations', 'gateway.progress': 'current, optional title/next/completed/total -> published', 'gateway.attachment': 'name, content, optional encoding/purpose -> validated attachment for _attachments'}
    for key in await db.all("SELECT DISTINCT owner_id FROM vault_links"):
        owner=key["owner_id"]
        for item in tool_history.scripts(owner,(await skill_files.load(db,owner))["skills"]):
            if not fields(item):
                continue
            ops=sorted(item.entry["operations"])
            if not set(ops)<=contracts.keys():
                continue
            version=tool_history.fingerprint([item.tool_id,item.version,[(op,None,contracts[op]) for op in ops]])
            seq=await db.one("SELECT MAX(sequence) seq FROM tool_activations WHERE owner_id=? AND tool_id=?",(owner,item.tool_id))
            before=tool_history.fingerprint([version,seq["seq"]])
            await db.run("UPDATE vault_links SET stamp=? WHERE owner_id=? AND tool_id=? AND stamp=?",
                         (await stamp(db,owner,item),owner,item.tool_id,before))
