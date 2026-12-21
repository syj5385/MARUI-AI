"""Foreground package edits. Consent follows the session and skill; refusals follow the request."""
import asyncio
import copy
import json
from dataclasses import dataclass

from . import (document_context, session_skills, session_tools, skill_files, skill_history, tool_capabilities, tool_history,
               tool_management, tool_optimization, tool_packages, tool_policy, tool_testing, tool_assertions)
from .backend import BackendError
from .service_tools import script_tools
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

ACTIONS = ("skill_list","skill_read","skill_history","skill_apply","skill_restore")
fingerprint = tool_history.fingerprint


def require(condition, code="tool_not_allowed"):
    if not condition:
        raise SheetsMcpError(code)


async def shared(db,owner,sid):
    return bool(await db.one("""SELECT 1 FROM managed_services m JOIN managed_service_profiles p
        USING(registration_id),json_each(p.skill_ids) x WHERE owner_id=? AND x.value=?""",(owner,sid)))


def scripts(owner,skill):
    return {s.tool_id:s for s in tool_history.scripts(owner,[skill])}


def linked(config,ch,item):
    return (ch in tool_policy.rule(config,item.tool_id)["links"]
            and tool_policy.mode(config,item.tool_id,ch)!="disabled"
            and set(item.entry.get("operations",())) <= tool_capabilities.GENERAL)


def visible(owner,config,ch,skill):
    if not any(f["path"].casefold()=="scripts.json" for f in skill["files"]):
        return True
    items = scripts(owner,skill)
    return bool(items) and all(linked(config,ch,s) for s in items.values())


def channels(config,items):
    if not items:
        return list(tool_policy.CHAT_CHANNELS)
    return sorted({ch for tid in items for ch in tool_policy.rule(config,tid)["links"]})


def sensitive(path):
    return path.split("/")[0].casefold()=="keys"


async def context(flow):
    from .tool_development import access
    db,turn = flow.db,flow.turn
    cfg,ch,service = await access(db,turn)
    require(await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled AND role IN ('operator','user')",(flow.owner,)))
    require(service is None and not turn.get("automation_kind") and not flow.signal.is_set()
            and tool_policy.mode(cfg,"gateway.tool_develop",ch)!="disabled")
    src = await document_context.origin(db,turn)
    require(src and src["session_id"]==turn["session_id"] and src["ordinal"]>=src["context_start"])
    root = src["turn_id"]
    # Resolve secure-input continuations and plan steps to their original user turn.
    seen = set()
    while root not in seen:
        seen.add(root)
        row = await db.one("""SELECT t.turn_id FROM turns t WHERE session_id=? AND ordinal>=?
            AND t.turn_id IN (SELECT original_id FROM document_continuations WHERE turn_id=?
            UNION SELECT c.turn_id FROM vault_cards c JOIN vault_resumes r ON c.id=r.card_id WHERE r.turn_id=?
            UNION SELECT batch_turn_id FROM service_batch_parts WHERE part_turn_id=?)""",
            (turn["session_id"],src["context_start"],root,root,root))
        if not row:
            break
        root = row["turn_id"]
    require(not await db.one("SELECT 1 FROM automation_messages WHERE turn_id IN (?,?)",(turn["turn_id"],root)))
    return cfg,ch,root,await skill_files.load(db,flow.owner)


def files(skill):
    return {"SKILL.md":{"content":skill["content"]}, **{f["path"]:f for f in skill["files"]}}


PROTECTED = {"import", "builtin"}


async def needs_approval(flow, sid, origin):
    return origin in PROTECTED and not await flow.db.one(
        "SELECT 1 FROM skill_session_grants WHERE session_id=? AND skill_id=? AND origin=?",
        (flow.turn["session_id"],sid,origin))


async def packages(flow,cfg,ch,catalog):
    for skill in catalog["skills"]:
        if visible(flow.owner,cfg,ch,skill):
            yield skill,False
    sid=flow.turn["session_id"]
    for skill in await session_skills.load(flow.db,sid,ch):
        for item in scripts(flow.owner,skill).values():
            if (tool_policy.mode(cfg,item.tool_id,ch)=="disabled" or
                    (await session_tools.settings(flow.db,sid,item.name))["mode"]=="disabled"):
                break
        else:
            yield skill,True


async def read(flow,args):
    async with flow.db.lock:
        cfg,ch,_,catalog = await context(flow)
        result = []
        async for skill,local in packages(flow,cfg,ch,catalog):
            sid = skill["id"]
            if args["action"]=="skill_list":
                origin = "tool" if local else await skill_history.origin(flow.db,flow.owner,sid)
                result.append(dict(skill_id=sid,name=skill["name"],version=fingerprint(skill),origin=origin,
                    scope="session" if local else "library",approval=await needs_approval(flow,sid,origin),service_linked=await shared(flow.db,flow.owner,sid),
                    tools=[s.name for s in scripts(flow.owner,skill).values()]))
                continue
            if sid!=args.get("skill_id"):
                continue
            require(args.get("version")==fingerprint(skill),"tool_version_changed")
            if args["action"]=="skill_history":
                if local:
                    return {"versions":await flow.db.all("""SELECT revision,reason,changed FROM session_skill_versions
                        WHERE session_id=? AND skill_id=? ORDER BY revision DESC""",(flow.turn["session_id"],sid))}
                return {"versions":await skill_history.history(flow.db,flow.owner,sid)}
            opts = args.get("arguments",{})
            path,offset=opts.get("path","SKILL.md"),opts.get("offset",0)
            entries = files(skill)
            require(isinstance(path,str) and path in entries and not sensitive(path),"skill_file_not_found")
            entry = entries[path]
            text = entry["content"]
            require(type(offset) is int and 0<=offset<=len(text),"invalid_skill_arguments")
            return dict(skill_id=sid,version=args["version"],paths=[p for p in entries if not sensitive(p)],
                        path=path,content=text[offset:offset+12000],encoding=entry.get("encoding","text"),
                        next_offset=offset+12000 if len(text)>offset+12000 else None,executed=False)
        require(args["action"]=="skill_list")
        return {"skills":result,"executed":False}


def apply_files(skill,opts):
    changes = opts.get("changes")
    require(isinstance(changes,list) and changes,"invalid_skill_arguments")
    entries = files(skill)
    for change in changes:
        require(isinstance(change,dict) and isinstance(change.get("path"),str),"invalid_skill_arguments")
        path = change["path"]
        require(not sensitive(path))
        if set(change)=={"path","delete"} and change["delete"] is True:
            require(path in entries and path!="SKILL.md","skill_file_not_found")
            del entries[path]
        elif set(change)=={"path","move"}:
            dest=change["move"]
            require(isinstance(dest,str) and not sensitive(dest) and dest not in entries
                    and path in entries and path!="SKILL.md","invalid_skill_arguments")
            entries[dest]=dict(entries.pop(path),path=dest)
        else:
            require(isinstance(change.get("content"),str) and set(change)<={"path","content","encoding","sha256"}
                    and (path!="SKILL.md" or len(change)==2),"invalid_skill_arguments")
            entries[path]=change
    skill["content"]=entries.pop("SKILL.md")["content"]
    skill["files"]=list(entries.values())


@dataclass
class Edit:
    args:dict
    root:str
    before:dict
    after:dict
    origin:str
    scope:dict
    affected:list
    channel:str
    config:dict
    local:bool

    @property
    def sid(self):
        return self.before["id"]

    @property
    def request(self):
        return fingerprint(self.args)


async def check_references(db,owner,old,changed):
    if not changed:
        return
    require(not set(changed).intersection(await tool_optimization.references(db,owner)),"tool_in_use")
    refs=await tool_optimization.card_versions(db,owner)
    require(not any((tid,old[tid].version) in refs for tid in changed if tid in old),"tool_in_use")


async def guard(flow,edit):
    db,owner=flow.db,flow.owner
    cfg,ch,root,catalog=await context(flow)
    current=None
    async for s,local in packages(flow,cfg,ch,catalog):
        if s["id"]==edit.sid and local==edit.local:
            current=s
            break
    require(root==edit.root and ch==edit.channel and current==edit.before
            and (edit.local or edit.origin==await skill_history.origin(db,owner,edit.sid)),"tool_binding_changed")
    require(not await shared(db,owner,edit.sid),"skill_service_linked")
    old,new=scripts(owner,current),scripts(owner,edit.after)
    for tid in old.keys()|new.keys():
        require(tool_policy.rule(cfg,tid)==tool_policy.rule(edit.config,tid)
                and tool_policy.mode(cfg,tid,ch)!="disabled","tool_binding_changed")
        if tid not in old and not edit.local:
            require(tid not in cfg["rules"] or ch in tool_policy.rule(cfg,tid)["links"],"tool_binding_changed")
        if tid in old and not edit.local:
            require(linked(cfg,ch,old[tid]),"tool_binding_changed")
    changed=set(edit.affected)|(old.keys()-new.keys())
    await check_references(db,owner,old,changed)
    if edit.local:
        require(bool(new),"session_tool_conflict")
        for item in new.values():
            require(isinstance(item.entry.get("description"),str) and item.entry.get("output_schema")
                    and item.entry.get("tests"),"invalid_skill_manifest")
        for tid in changed:
            require(not tool_policy.rule(cfg,tid)["protected"])
        catalog=dict(skills=await session_skills.load(db,flow.turn["session_id"],ch))
    return catalog


async def prepare(flow,args):
    from . import tool_development as dev
    db,owner=flow.db,flow.owner
    cfg,ch,root,catalog=await context(flow)
    accessible={s["id"]:(s,local) async for s,local in packages(flow,cfg,ch,catalog)}
    action=args["action"]
    receipt=await db.one("SELECT result FROM skill_receipts WHERE root=? AND request=?",(root,fingerprint(args)))
    if receipt:
        saved=json.loads(receipt["result"])
        current,_=accessible.get(saved["skill_id"],(None,None))
        require(current)
        return dict(saved,already_saved=True,current_version=fingerprint(current))
    local=False
    if action in ("repair","restore"):
        item=tool_history.target(owner,catalog,args["tool_id"])
        if item is None:
            item=await flow.session_target(args,cfg,ch)
            local=True
        require(item and item.skill["id"] in accessible and (local or linked(cfg,ch,item)))
        require(item.version==args["version"],"tool_version_changed")
        if action=="repair":
            require(flow.searched==(catalog["revision"],cfg["revision"],ch,None),"search_required_or_limit")
        before=item.skill
    else:
        before,local=accessible.get(args.get("skill_id"),(None,None))
        require(before)
        require(fingerprint(before)==args.get("version"),"tool_version_changed")
    sid=before["id"]
    after=copy.deepcopy(before)
    opts=args.get("arguments",{})
    if action.startswith("skill_"):
        require(set(args)<={"action","skill_id","version","purpose","transfer","arguments"},"invalid_skill_arguments")
    if action=="skill_restore":
        revision=opts.get("revision")
        require(type(revision) is int,"invalid_skill_arguments")
        if local:
            row=await db.one("SELECT body FROM session_skill_versions WHERE session_id=? AND skill_id=? AND revision=?",
                             (flow.turn["session_id"],sid,revision))
            after=row and json.loads(row["body"])
        else:
            after=await skill_history.previous(db,owner,sid,revision)
        require(after,"tool_restore_not_found")
        require({p:v for p,v in files(before).items() if sensitive(p)}==
                {p:v for p,v in files(after).items() if sensitive(p)})
    elif action=="skill_apply":
        apply_files(after,opts)
    else:
        target=scripts(owner,after)[args["tool_id"]]
        if action=="restore":
            if local:
                previous=await session_tools.previous(db,owner,flow.turn["session_id"],target,args["target_version"])
                require(not target.shared.intersection(tool_history.sources(target.entry)), "tool_restore_shared_source")
                require(previous.entry==target.entry, "tool_restore_contract_changed")
                for file in after["files"]:
                    if file["path"] in tool_history.sources(target.entry):
                        file["content"]=previous.files[file["path"]]
            else:
                error=await tool_history.restore(db,owner,target.tool_id,target,args["target_version"])
                require(not error,"tool_restore_"+str(error))
        else:
            require(args.get("tests") and all(tool_assertions.asserted(t) for t in args["tests"]),"test_example_required")
            if "packages" in args:
                dev.set_packages(target,args["packages"])
            dev.replace_source(target,args["source"])
    if after==before:
        return dict(status="unchanged",executed=False,skill_id=sid,version=args["version"])
    # Validate shape, paths, manifests and dependencies before any installation.
    db.validate_skill_shape(after)
    script_tools([after])
    old,new=scripts(owner,before),scripts(owner,after)
    affected=sorted(t for t in new if t not in old or old[t].version!=new[t].version)
    origin="tool" if local else await skill_history.origin(db,owner,sid)
    purpose=args.get("purpose") or ("이전 버전 복원" if "restore" in action else "도구 오류 수정")
    require(isinstance(purpose,str) and purpose.strip() and len(purpose)<=300 and purpose.isprintable(),
            "invalid_skill_arguments")
    if action.startswith("skill_"):
        require(args.get("purpose"),"invalid_skill_arguments")
    impact={}
    for tid in affected:
        entry=new[tid].entry
        ops=entry.get("operations",[])
        require(set(ops)<=tool_capabilities.GENERAL and not tool_capabilities.missing(ops),"skill_operation_denied")
        tool_capabilities.network_mode(ops)
        impact[tid]={"name":new[tid].name,"operations":sorted(ops),
                     "account_changed":any(entry.get(k)!=(old[tid].entry.get(k) if tid in old else None)
                                           for k in ("secret_fields","target_field"))}
    scope=dict(purpose=purpose,tools=impact,channels=[ch] if local else channels(cfg,old),
               removed=[old[t].name for t in old.keys()-new.keys()],
               transfer=args.get("transfer",""))
    require(isinstance(scope["transfer"],str) and len(scope["transfer"])<=300,"invalid_skill_arguments")
    edit=Edit(args,root,before,after,origin,scope,affected,ch,cfg,local)
    await guard(flow,edit)
    return edit


def summary(edit):
    scope=edit.scope
    lines=[edit.before["name"]+" · "+scope["purpose"],
           "적용 범위 · "+", ".join("일반 대화" if ch=="general" else "Instant" for ch in scope["channels"])]
    for tool in scope["tools"].values():
        lines.append(tool["name"]+" · "+(", ".join(tool["operations"]) or "SDK 없음")
                     +(" · 계정 입력 변경" if tool["account_changed"] else ""))
    if scope["removed"]:
        lines.append("삭제할 실행 기능 · "+", ".join(scope["removed"]))
    elif not scope["tools"]:
        lines.append("지침 또는 참고 파일 변경 · 실행 코드 변경 없음")
    if scope["transfer"]:
        lines.append("외부 전송 · "+scope["transfer"])
    return "\n".join(lines)


async def authorize(flow,edits):
    db=flow.db
    pending=[]
    allowed=set()
    async with db.lock:
        for edit in edits:
            if await db.one("SELECT 1 FROM skill_denials WHERE root=? AND skill_id=?",(edit.root,edit.sid)):
                continue
            if not await needs_approval(flow,edit.sid,edit.origin):
                allowed.add(edit.sid)
            else:
                pending.append(edit)
    if not pending:
        return allowed
    many=len(pending)>1
    request={"single_use":True,"skill_edit":True,
             "title":"수정할 스킬을 선택하세요" if many else "‘"+pending[0].before["name"]+"’ 스킬을 수정해도 될까요?",
             "details":("\n\n".join(map(summary,pending))+"\n\n이 세션이 끝날 때까지 선택한 스킬의 모든 구성 파일과 실행 기능을 수정·확장·복원할 수 있습니다. "
                        "저장 결과와 동일 ID의 기존 실행 자동 승인은 유지됩니다. 설치와 계정 확인은 별도입니다.")}
    if many:
        request["skill_choices"]=[{"id":e.sid,"name":e.before["name"]} for e in pending]
    choice=await flow.gateway.approvals.request(flow.turn,flow.signal,request,scope="general_other")
    async with db.tx():
        await context(flow)
        for edit in pending:
            yes=edit.sid in choice if many and isinstance(choice,list) else choice is True and not many
            if yes:
                # Never turn a stale approval into a grant for a replaced package.
                await guard(flow,edit)
                await db.run("INSERT OR REPLACE INTO skill_session_grants VALUES(?,?,?)",
                             (flow.turn["session_id"],edit.sid,edit.origin))
                allowed.add(edit.sid)
            else:
                await db.run("INSERT OR IGNORE INTO skill_denials VALUES(?,?)",(edit.root,edit.sid))
    return allowed


async def commit(flow,edit):
    from . import tool_development as dev
    db,owner,args=flow.db,flow.owner,edit.args
    async with db.lock:
        await guard(flow,edit)
    old=scripts(owner,edit.before)
    items=scripts(owner,edit.after)
    for tid in edit.affected:
        await tool_packages.install(flow,items[tid])
    # Auto-fix only a main source already in scope. Shared includes may affect several
    # scripts, so run the complete affected suite again after any automatic changes.
    verified={}
    for tid in edit.affected:
        item=scripts(owner,edit.after)[tid]
        regression=args.get("tests") if args.get("tool_id")==tid else None
        if args["action"] in ("restore","skill_restore") or item.entry["path"] in item.shared:
            attempts=0
        else:
            attempts=edit.config["retries"]
        await dev.validate_candidate(flow.gateway,flow.turn,item,attempts,regression)
        verified[tid]=item.version
    items=scripts(owner,edit.after)
    for tid in edit.affected:
        if verified[tid]!=items[tid].version:
            await tool_testing.verify(db.tool_runtime,owner,items[tid])
    async with db.tx():
        catalog=await guard(flow,edit)
        updated=[edit.after if s["id"]==edit.sid else s for s in catalog["skills"]]
        require(len({s["name"].casefold() for s in updated})==len(updated),"duplicate_skill_tool")
        require(not await needs_approval(flow,edit.sid,edit.origin),"skill_edit_denied")
        reason="restore" if "restore" in args["action"] else "repair"
        vault=False
        if edit.local:
            revision=await session_skills.save(db,owner,flow.turn["session_id"],edit.channel,edit.after,reason,edit.before)
        else:
            saved=await db.save_managed_skills(owner,catalog,updated,reason)
            revision=saved["revision"]
            added=items.keys()-old.keys()
            if added:
                cfg=await tool_policy.settings(db,owner)
                for tid in added:
                    cfg["rules"].setdefault(tid,dict(links=edit.scope["channels"],key="on_demand"))
                await db.run("INSERT OR REPLACE INTO tool_rules VALUES(?,?,?)",
                             (owner,cfg["revision"]+1,encoded(cfg["rules"])))
        for tid in old.keys()-items.keys():
            await db.run("DELETE FROM execution_preferences WHERE owner_id=? AND tool_id=?",(owner,tid))
            await db.run("DELETE FROM vault_links WHERE owner_id=? AND tool_id=?",(owner,tid))
        for tid in edit.affected:
            if not edit.local:
                author=await dev.author(db,owner,old[tid]) if tid in old else "ai"
                await tool_testing.mark(db,owner,items[tid],author,"verified")
            vault |= bool(await db.run("UPDATE vault_links SET stamp='' WHERE owner_id=? AND tool_id=?",(owner,tid)))
        result=dict(status="saved",skill_id=edit.sid,version=fingerprint(edit.after),revision=revision,
                    verified=True,executed=False,scope="session" if edit.local else "library",removed_tools=sorted(old.keys()-items.keys()),verification="synthetic_only" if edit.affected else "structure",
                    vault_review_required=vault,affected_versions={tid:items[tid].version for tid in edit.affected})
        if args.get("tool_id"):
            tid=args["tool_id"]
            result.update(tool_id=tid,version=items[tid].version,linked_channels=[] if edit.local else tool_policy.rule(edit.config,tid)["links"])
        await db.run("INSERT INTO skill_receipts VALUES(?,?,?)",(edit.root,edit.request,encoded(result)))
    for tid in edit.affected:
        flow.handles[tid]=(items[tid],not edit.local)
        if edit.local:
            flow.session_ids.add(tid)
    return result


async def handle(flow,args):
    if args["action"] in ("skill_list","skill_read","skill_history"):
        return await read(flow,args)
    batch=args["action"]=="skill_apply" and "edits" in args.get("arguments",{})
    calls=args["arguments"]["edits"] if batch else [args]
    require(isinstance(calls,list) and calls and all(isinstance(c,dict) for c in calls),"invalid_skill_arguments")
    if batch:
        require(all(set(c)<={"skill_id","version","purpose","transfer","changes"} for c in calls),"invalid_skill_arguments")
        calls=[dict(action="skill_apply",skill_id=c["skill_id"],version=c["version"],purpose=c["purpose"],
                    transfer=c.get("transfer",""),arguments={"changes":c["changes"]}) for c in calls]
    async with flow.db.lock:
        _,_,root,_=await context(flow)
    lock=flow.gateway.approvals.locks.setdefault(("skill_edit",flow.owner,flow.turn["session_id"]),asyncio.Lock())
    async with lock:
        async with flow.db.lock:
            try:
                plans=[await prepare(flow,c) for c in calls]
            except BackendError as exc:
                raise SheetsMcpError(exc.code) from exc
        edits=[e for e in plans if isinstance(e,Edit)]
        require(len({e.sid for e in edits})==len(edits),"invalid_skill_arguments")
        for edit in edits:
            verb = "복원" if "restore" in edit.args["action"] else (
                "확장" if scripts(flow.owner,edit.after).keys()-scripts(flow.owner,edit.before).keys() else "수정")
            await tool_management.skill_notice(flow,edit.before["name"],verb)
        allowed=await authorize(flow,edits)
        results=[]
        for edit in plans:
            if not isinstance(edit,Edit):
                results.append(edit)
                continue
            try:
                require(edit.sid in allowed,"skill_edit_denied")
                results.append(await commit(flow,edit))
            except (SheetsMcpError,BackendError) as exc:
                if not batch:
                    if isinstance(exc,SheetsMcpError):
                        raise
                    raise SheetsMcpError(exc.code) from exc
                results.append(dict(skill_id=edit.sid,error=exc.code,executed=False))
        return {"results":results} if batch else results[0]
