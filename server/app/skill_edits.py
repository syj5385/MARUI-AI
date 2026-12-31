"""Foreground package edits. Consent follows the session and skill; refusals follow the request."""
import asyncio
import copy
import json
from dataclasses import dataclass

from . import (execution_approval, document_context, skill_review, skill_format, session_skills, session_tools, skill_storage, skill_files, skill_history, tool_capabilities, tool_history,
               tool_management, tool_packages, tool_policy, tool_testing, tool_assertions)
from .backend import BackendError
from .skill_runtime import script_tools
from .sheets_mcp_client import SheetsMcpError
from .store import encoded, uid

ACTIONS = ("skill_create","skill_promote","skill_list","skill_read","skill_history","skill_apply","skill_restore")
fingerprint = tool_history.fingerprint


def require(condition, code="tool_not_allowed"):
    if not condition:
        raise SheetsMcpError(code)



def scripts(owner,skill):
    return {s.tool_id:s for s in tool_history.scripts(owner,[skill])}


def manageable(config,ch,item):
    return (ch in tool_policy.rule(config,item.tool_id)["links"]
            and set(item.entry.get("operations",())) <= tool_capabilities.GENERAL)


def linked(config,ch,item):
    return manageable(config,ch,item) and tool_policy.mode(config,item.tool_id,ch)!="disabled"


def visible(owner,config,ch,skill):
    if not skill_format.declarations(skill):
        return True
    items = scripts(owner,skill)
    return bool(items) and all(manageable(config,ch,s) for s in items.values())


def channels(config,items):
    if not items:
        return list(tool_policy.CHAT_CHANNELS)
    return sorted({ch for tid in items for ch in tool_policy.rule(config,tid)["links"]})


def sensitive(path):
    return path.split("/")[0].casefold()=="keys"


async def context(flow):
    from .tool_development import access
    db,turn = flow.db,flow.turn
    cfg,ch = await access(db,turn)
    require(await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled AND role IN ('operator','user')",(flow.owner,)))
    require(not turn.get("automation_kind") and not flow.signal.is_set()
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
            UNION SELECT plan_id FROM plan_steps WHERE turn_id=?)""",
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
        if all(set(t.entry.get("operations",())) <= tool_capabilities.GENERAL
               for t in scripts(flow.owner,skill).values()):
            yield skill,True


async def disabled_entries(db,owner,session,cfg,ch,skill,local):
    result=[]
    for item in scripts(owner,skill).values():
        if (tool_policy.mode(cfg,item.tool_id,ch)=="disabled" or
                (local and (await session_tools.settings(db,session,item.name))["mode"]=="disabled")):
            result.append(item.name)
    return result


async def read(flow,args):
    async with flow.db.lock:
        cfg,ch,_,catalog = await context(flow)
        result = []
        async for skill,local in packages(flow,cfg,ch,catalog):
            sid = skill["id"]
            if args["action"]=="skill_list":
                description=skill_format.description(skill)
                query=args.get("arguments",{}).get("query","")
                require(isinstance(query,str),"invalid_skill_arguments")
                names=list(skill.get("tools",{}))
                if query.strip().casefold() not in " ".join([skill["name"],description,*names]).casefold():
                    continue
                origin = "tool" if local else await skill_history.origin(flow.db,flow.owner,sid)
                disabled=await disabled_entries(flow.db,flow.owner,flow.turn["session_id"],cfg,ch,skill,local)
                result.append(dict(skill_id=sid,name=skill["name"],description=description,version=fingerprint(skill),
                    origin=origin,scope="session" if local else "library",approval=await needs_approval(flow,sid,origin),
                    editable=True,tools=names,disabled_tools=disabled))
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
            disabled=await disabled_entries(flow.db,flow.owner,flow.turn["session_id"],cfg,ch,skill,local)
            return dict(skill_id=sid,version=args["version"],warnings=skill_review.warnings(skill),
                        entries=[dict(name=t.name,tool_id=t.tool_id,version=t.version,disabled=t.name in disabled)
                                 for t in scripts(flow.owner,skill).values()],
                        tools=skill.get("tools",{}),paths=[p for p in entries if not sensitive(p)],
                        path=path,content=text[offset:offset+12000],encoding=entry.get("encoding","text"),
                        next_offset=offset+12000 if len(text)>offset+12000 else None,executed=False)
        require(args["action"]=="skill_list")
        return {"skills":result,"executed":False}


def apply_files(skill,opts):
    changes=opts.get("changes",[])
    require(isinstance(changes,list) and (changes or "tools" in opts),"invalid_skill_arguments")
    if "tools" in opts:
        require(isinstance(opts["tools"],dict),"invalid_skill_arguments")
        skill["tools"]=opts["tools"]
    entries = files(skill)
    for change in changes:
        require(isinstance(change,dict) and isinstance(change.get("path"),str),"invalid_skill_arguments")
        path = change["path"]
        require(not sensitive(path) and path.casefold()!=skill_format.LEGACY)
        if set(change)=={"path","delete"} and change["delete"] is True:
            require(path in entries and path!="SKILL.md","skill_file_not_found")
            del entries[path]
        elif set(change)=={"path","move"}:
            dest=change["move"]
            require(isinstance(dest,str) and not sensitive(dest) and dest.casefold()!=skill_format.LEGACY and dest not in entries
                    and path in entries and path!="SKILL.md","invalid_skill_arguments")
            entries[dest]=dict(entries.pop(path),path=dest)
        else:
            require(isinstance(change.get("content"),str) and set(change)<={"path","content","encoding","sha256"}
                    and (path!="SKILL.md" or len(change)==2),"invalid_skill_arguments")
            entries[path]=change
    main=entries.pop("SKILL.md")["content"]
    require(main.strip(),"invalid_skill_arguments")
    if main!=skill["content"]:
        skill["content"]=skill_format.edit_main(skill["content"],main)
    skill["files"]=list(entries.values())
    skill_format.normalize(skill)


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
    revision:int | None
    session_settings:dict

    @property
    def sid(self):
        return self.before["id"]

    @property
    def expanded(self):
        return [tid for tid, info in self.scope["tools"].items() if info["added"]]

    @property
    def request(self):
        return fingerprint(self.args)


async def session_state(db,sid,skill):
    row=await db.one("SELECT MAX(revision) rev FROM session_skill_versions WHERE session_id=? AND skill_id=?",
                     (sid,skill["id"]))
    state={name:(await session_tools.settings(db,sid,name))["revision"] for name in skill.get("tools",{})}
    return row["rev"],state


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
    if edit.local:
        state=await session_state(db,flow.turn["session_id"],current)
        require(state==(edit.revision,edit.session_settings),"tool_binding_changed")
    else:
        latest=await skill_history.latest(db,owner,edit.sid)
        require((latest and latest["revision"])==edit.revision,"tool_binding_changed")
    old,new=scripts(owner,current),scripts(owner,edit.after)
    for tid in old.keys()|new.keys():
        require(tool_policy.rule(cfg,tid)==tool_policy.rule(edit.config,tid),"tool_binding_changed")
        if tid in edit.expanded:
            info = edit.scope["tools"][tid]
            require(sorted(new[tid].entry.get("operations", [])) == info["operations"], "tool_binding_changed")
            spec = execution_approval.descriptor(tid, new[tid].version, new[tid].name, info["operations"], not edit.local)
            preference = await execution_approval.state(db, owner, spec, "ask")
            # Snapshot before prompting. A later settings change must win over this decision.
            revision = preference["revision"]
            require(info.setdefault("revision", revision) == revision, "approval_changed")
        if tid not in old and not edit.local:
            require(tid not in cfg["rules"] or ch in tool_policy.rule(cfg,tid)["links"],"tool_binding_changed")
        if tid in old and not edit.local:
            require(manageable(cfg,ch,old[tid]),"tool_binding_changed")
    changed=set(edit.affected)|(old.keys()-new.keys())
    if edit.local:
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
        require(item and item.skill["id"] in accessible and (local or manageable(cfg,ch,item)))
        require(item.version==args["version"],"tool_version_changed")
        if action=="repair":
            require(flow.searched==(catalog["revision"],cfg["revision"],ch),"search_required_or_limit")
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
            after=row and await skill_storage.unpack(db,owner,row["body"],session=flow.turn["session_id"])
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
    if after==before and action!="repair":
        return dict(status="unchanged",executed=False,skill_id=sid,version=args["version"],warnings=skill_review.warnings(before))
    # Validate shape, paths, manifests and dependencies before any installation.
    db.validate_skill_shape(after)
    script_tools([after])
    old,new=scripts(owner,before),scripts(owner,after)
    affected=sorted(t for t in new if t not in old or old[t].version!=new[t].version)
    if action=="repair" and after==before:
        affected=[args["tool_id"]]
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
        previous = old[tid].entry.get("operations", []) if tid in old else []
        added = sorted(set(ops) - set(previous))
        impact[tid]={"name":new[tid].name,"operations":sorted(ops),"added":added,
                     "account_changed":any(entry.get(k)!=(old[tid].entry.get(k) if tid in old else None)
                                           for k in ("secret_fields","target_field"))}
    scope=dict(purpose=purpose,tools=impact,channels=[ch] if local else channels(cfg,old),
               removed=[old[t].name for t in old.keys()-new.keys()],
               transfer=args.get("transfer",""))
    require(isinstance(scope["transfer"],str) and len(scope["transfer"])<=300,"invalid_skill_arguments")
    if local:
        revision,settings=await session_state(db,flow.turn["session_id"],before)
    else:
        latest=await skill_history.latest(db,owner,sid)
        revision,settings=latest and latest["revision"],{}
    edit=Edit(args,root,before,after,origin,scope,affected,ch,cfg,local,revision,settings)
    await guard(flow,edit)
    return edit


def summary(edit):
    scope=edit.scope
    lines=[edit.before["name"]+" · "+scope["purpose"],
           "적용 범위 · "+("일반 대화" if scope["channels"] else "")]
    for tool in scope["tools"].values():
        lines.append(tool["name"]+" · "+(", ".join(tool["operations"]) or "SDK 없음")
                     +(" · 계정 입력 변경" if tool["account_changed"] else ""))
        if tool["added"]:
            lines.append("추가 SDK · " + ", ".join(tool["added"]))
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
            if not edit.expanded and not await needs_approval(flow,edit.sid,edit.origin):
                allowed.add(edit.sid)
            else:
                pending.append(edit)
    if not pending:
        return allowed
    many=len(pending)>1
    expanded = any(edit.expanded for edit in pending)
    details = "\n\n".join(map(summary, pending))
    if expanded:
        details += ("\n\n추가 SDK가 표시된 도구는 검증과 저장이 끝나면 이 키에서 이후 실행이 자동 허용됩니다. "
                    "지금 실행하지는 않습니다. SDK를 더 추가할 때는 다시 확인합니다.")
    if any(edit.origin in PROTECTED for edit in pending):
        details += "\n이 세션에서 선택한 설치·기본 스킬의 파일 수정과 복원을 허용합니다."
    details += "\n패키지 설치·계정 확인은 별도이며 비활성 도구는 계속 중지됩니다."
    request={"single_use":True,"skill_edit":True,"sdk_expansion":expanded,
             "title":"수정할 스킬을 선택하세요" if many else "‘"+pending[0].before["name"]+"’ 스킬을 수정해도 될까요?",
             "details":details}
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
                if edit.origin in PROTECTED:
                    await db.run("INSERT OR REPLACE INTO skill_session_grants VALUES(?,?,?)",
                                 (flow.turn["session_id"],edit.sid,edit.origin))
                allowed.add(edit.sid)
            else:
                await db.run("INSERT OR IGNORE INTO skill_denials VALUES(?,?)",(edit.root,edit.sid))
    return allowed


async def commit(flow,edit):
    from . import tool_development as dev, skill_outcomes, vault as credentials
    db,owner,args=flow.db,flow.owner,edit.args
    async with db.lock:
        await guard(flow,edit)
    old=scripts(owner,edit.before)
    items=scripts(owner,edit.after)
    for tid in edit.affected:
        await tool_packages.install(flow,items[tid])
    # Auto-fix only a main source already in scope. Shared includes may affect several
    # scripts, so run the complete affected suite again after any automatic changes.
    reports={}
    verified={}
    recoveries={}
    check_only=edit.before==edit.after
    for tid in edit.affected:
        item=scripts(owner,edit.after)[tid]
        regression=args.get("tests") if args.get("tool_id")==tid else None
        if check_only or args["action"] in ("restore","skill_restore") or item.entry["path"] in item.shared:
            attempts=0
        else:
            attempts=edit.config["retries"]
        recovery=await dev.validate_candidate(flow.gateway,flow.turn,item,attempts,regression,
                                              args.get("mocks") if regression else None,reports=reports)
        if recovery:
            recoveries[tid]=recovery
        verified[tid]=item.version
    items=scripts(owner,edit.after)
    for tid in edit.affected:
        if verified[tid]!=items[tid].version:
            regression=args.get("tests") if args.get("tool_id")==tid else None
            await dev.validate_candidate(flow.gateway,flow.turn,items[tid],0,regression,
                                         args.get("mocks") if regression else None,reports=reports)
    async with db.tx():
        catalog=await guard(flow,edit)
        await skill_outcomes.record(db,flow.turn,reports)
        if check_only:
            return dict(test_coverage=reports,status="unchanged",skill_id=edit.sid,tool_id=args["tool_id"],version=args["version"],
                        verified=True,executed=False,verification="synthetic_only",
                        scope="session" if edit.local else "library")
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
            # Unchanged links may still authorize an existing pin. A new activation
            # must pass its own vault review, including a rollback to old source.
            if edit.local:
                await credentials.expire_reactivated(db,owner,items[tid])
            vault |= bool(await db.one("SELECT 1 FROM vault_links WHERE owner_id=? AND tool_id=?",(owner,tid)))
        result=dict(test_coverage=reports,status="saved",warnings=skill_review.warnings(edit.after),skill_id=edit.sid,version=fingerprint(edit.after),revision=revision,
                    verified=True,executed=False,scope="session" if edit.local else "library",removed_tools=sorted(old.keys()-items.keys()),verification="synthetic_only" if edit.affected else "structure",
                    vault_review_required=vault,affected_versions={tid:items[tid].version for tid in edit.affected})
        if recoveries:
            result["recoveries"]=recoveries
        result["disabled_tools"]=await disabled_entries(db,owner,flow.turn["session_id"],edit.config,edit.channel,edit.after,edit.local)
        if edit.expanded:
            result["execution_approved"] = []
            for tid in edit.expanded:
                item = items[tid]
                if item.name in result["disabled_tools"]:
                    continue
                spec = execution_approval.descriptor(tid, item.version, item.name, item.entry["operations"], not edit.local)
                state = await execution_approval.state(db, owner, spec, "ask")
                await execution_approval.remember(db, owner, spec, state)
                result["execution_approved"].append(tid)
        if args.get("tool_id"):
            tid=args["tool_id"]
            result.update(tool_id=tid,version=items[tid].version,next="disabled" if items[tid].name in result["disabled_tools"] else "review_vault" if vault else "run",linked_channels=[] if edit.local else tool_policy.rule(edit.config,tid)["links"])
        await db.run("INSERT INTO skill_receipts VALUES(?,?,?)",(edit.root,edit.request,encoded(result)))
    for tid in edit.affected:
        if items[tid].name in result["disabled_tools"]:
            flow.handles.pop(tid,None)
            continue
        flow.handles[tid]=(items[tid],not edit.local)
        if edit.local:
            flow.session_ids.add(tid)
    await credentials.after_edit(flow,result["affected_versions"],result)
    if result.get("vault_reapproved"):
        async with db.tx():
            await db.run("UPDATE skill_receipts SET result=? WHERE root=? AND request=?",
                         (encoded(result),edit.root,edit.request))
    return result


async def document_target(db,owner,sid,skill_id,version,channel=None):
    """Both UI and foreground promotion operate on one owner, session and exact revision."""
    from . import keys
    row=await db.one("""SELECT c.role,c.codex_access,c.claude_access,c.antigravity_access,
        s.backend FROM sessions s JOIN clients c USING(owner_id)
        WHERE owner_id=? AND session_id=? AND c.enabled AND s.status IN ('active','idle')
        AND NOT s.ephemeral AND s.archived=0""",(owner,sid))
    require(row and keys.can_approve_general_tools(row) and row[row["backend"]+"_access"])
    ch="general"
    cfg=await tool_policy.settings(db,owner)
    require(channel in (None,ch) and tool_policy.mode(cfg,"gateway.tool_develop",ch)!="disabled")
    catalog=await skill_files.load(db,owner)
    record=await db.one("""SELECT v.body,d.revision FROM session_documents d JOIN session_skill_versions v
        USING(session_id,skill_id,revision) WHERE d.session_id=? AND d.skill_id=? AND d.channel=?""",
        (sid,skill_id,ch))
    if not record:
        return ch,catalog,None,None
    skill=json.loads(record["body"])
    require(not skill_format.declarations(skill) and fingerprint(skill)==version,"tool_version_changed")
    stamp=fingerprint([owner,sid,ch,skill_id,version,record["revision"],cfg["revision"],catalog["revision"]])
    return ch,catalog,skill,stamp


async def publish_document(db,owner,sid,skill_id,version,name=None,*,channel=None,state=None,preview=False):
    """Caller holds the transaction. No executable registration or synthetic tool ID."""
    import time
    ch,catalog,skill,stamp=await document_target(db,owner,sid,skill_id,version,channel)
    request=fingerprint([state,name])
    if not skill:
        row=await db.one("SELECT result FROM published_sessions WHERE session_id=? AND tool_id=? AND version=?",
                         (sid,skill_id,version))
        require(row,"tool_version_changed")
        prior=json.loads(row["result"])
        current=next((s for s in catalog["skills"] if s["id"]==skill_id),None)
        require(prior["request"]==request and prior["channel"]==ch and current
                and fingerprint(current)==prior["version"],"tool_binding_changed")
        return dict(prior,already_saved=True)
    require(state is None or state==stamp,"tool_binding_changed")
    if name is not None:
        require(isinstance(name,str) and name.isprintable() and 1<=len(name.strip())<=80,"invalid_candidate_name")
        skill=dict(skill,name=name.strip())
    require(not any(s["id"]==skill_id or s["name"].casefold()==skill["name"].casefold()
                    for s in catalog["skills"]),"duplicate_skill_tool")
    if preview:
        return {"library_name":skill["name"],"state":stamp}
    saved=await db.save_managed_skills(owner,catalog,[*catalog["skills"],skill],"ai_build",{skill_id:"tool"})
    await db.run("DELETE FROM session_documents WHERE session_id=? AND skill_id=?",(sid,skill_id))
    result=dict(status="installed",warnings=skill_review.warnings(skill),proposal_id=uid("install"),channel=ch,library_name=skill["name"],
                linked_channels=list(tool_policy.CHAT_CHANNELS),scope="library",skill_id=skill_id,
                version=fingerprint(skill),source_version=version,revision=saved["revision"],verification="structure",
                executed=False,promoted=True,request=request,instructions_only=True)
    await db.run("INSERT INTO tool_install_receipts VALUES(?,?,?,?,?,'installed',NULL,NULL,?,?)",
                 (result["proposal_id"],owner,sid,ch,skill["name"],result["version"],time.time()))
    await db.run("INSERT INTO published_sessions VALUES(?,?,?,?)",(sid,skill_id,version,encoded(result)))
    return result


async def document(flow,args):
    db,owner,sid=flow.db,flow.owner,flow.turn["session_id"]
    create=args["action"]=="skill_create"
    if create:
        require(set(args)-{"description"}=={"action","name","instructions"},"invalid_skill_arguments")
        name=args["name"].strip()
        summary=args.get("description","").strip()
        require(args["instructions"].strip() and len(summary)<=1024,"invalid_skill_arguments")
        skill=dict(id=uid("skill"),name=name,files=[],
                   content=skill_format.standard(args["instructions"],name,summary))
        db.validate_skill_shape(skill)
    else:
        require(set(args)-{"name"}=={"action","skill_id","version"},"invalid_skill_arguments")
        ref=(db,owner,sid,args["skill_id"],args["version"],args.get("name"))
    async with db.lock:
        _,ch,root,_=await context(flow)
        if not create:
            plan=await publish_document(*ref,channel=ch,preview=True)
            if plan.get("already_saved"):
                return plan
    await tool_management.skill_notice(flow,skill["name"] if create else plan["library_name"],"개발" if create else "등록")
    async with db.tx():
        _,channel,current,_=await context(flow)
        require(ch==channel and current==root,"tool_binding_changed")
        if not create:
            return await publish_document(*ref,channel=ch)
        sessions=await session_skills.load(db,sid,ch)
        require(all(s["name"].casefold()!=skill["name"].casefold() for s in sessions),"duplicate_skill_tool")
        revision=await session_skills.save(db,owner,sid,ch,skill,"build")
    return dict(status="saved",warnings=skill_review.warnings(skill),scope="session",skill_id=skill["id"],version=fingerprint(skill),
                revision=revision,verification="structure",executed=False)


async def handle(flow,args):
    if args["action"] in ("skill_create","skill_promote"):
        return await document(flow,args)
    if args["action"] in ("skill_list","skill_read","skill_history"):
        return await read(flow,args)
    batch=args["action"]=="skill_apply" and "edits" in args.get("arguments",{})
    calls=args["arguments"]["edits"] if batch else [args]
    require(isinstance(calls,list) and calls and all(isinstance(c,dict) for c in calls),"invalid_skill_arguments")
    if batch:
        require(all(set(c)<={"skill_id","version","purpose","transfer","changes","tools"} for c in calls),"invalid_skill_arguments")
        calls=[dict(action="skill_apply",skill_id=c["skill_id"],version=c["version"],purpose=c["purpose"],
                    transfer=c.get("transfer",""),arguments={k:c[k] for k in ("changes","tools") if k in c}) for c in calls]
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
                failed=dict(skill_id=edit.sid,error=exc.code,executed=False)
                if exc.code=="tool_test_failed" and getattr(exc,"detail",None):
                    failed["detail"]=exc.detail
                results.append(failed)
        return {"results":results} if batch else results[0]
