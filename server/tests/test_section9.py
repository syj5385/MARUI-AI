"""End-to-end package editing, promotion and retention on disposable keys."""
import base64
import json
import time

import pytest
from app import skill_review, skill_history
from test_gateway import OTHER
from test_gateway import KEY,server
from test_tool_development import context,ARGS
from test_scheduled_tools import manual_queue,prepare,create,due
from test_tool_optimization import linked,record
from app.store import encoded
from app import tool_history,tool_policy,tool_optimization as opt,tool_library,skill_files,tool_development as dev,scheduled_tools as direct,skill_versions,tool_testing,session_skills
pytestmark=pytest.mark.asyncio


async def test_review_prune(server,monkeypatch,manual_queue):
    path,_,spec=await prepare(server,monkeypatch,review=dict(goal="한 단계 확인",max_steps=1,steps=[]))
    db=server.gateway.db
    run=await due(server,await create(server,path,spec))
    job=await db.one("select * from tool_jobs where job_id=?",(run['job_id'],))
    await db.tool_runtime.finish(job,"completed",{"total":3})
    async with db.tx():
        await direct.collect(db)
        assert (await db.one("SELECT delivery FROM scheduled_tool_runs WHERE id=?",(run["id"],)))["delivery"]=="review"
        now=time.time()+8*86400
        assert await skill_versions.references(db,"first")
        await tool_policy.prune(db,now)
        job_kept=bool(await db.one("SELECT 1 FROM tool_jobs WHERE job_id=?",(job['job_id'],)))
        await direct.prune(db,now)
        run_kept=bool(await db.one("SELECT 1 FROM scheduled_tool_runs WHERE id=?",(run["id"],)))
        assert job_kept and run_kept
        # A queued follow-up still needs evidence from a delivered ancestor.
        await db.run("UPDATE scheduled_tool_runs SET delivery='sent' WHERE id=?",(run["id"],))
        await db.run("""INSERT INTO scheduled_tool_runs
            (id,session_id,title,spec,created,state,detail,version,channel,target,marker)
            SELECT 'next_review',session_id,title,spec,created,'queued',detail,version,channel,target,'child'
            FROM scheduled_tool_runs WHERE id=?""",(run["id"],))
        await db.run("INSERT INTO schedule_reviews(id,parent,depth) VALUES('next_review',?,1)",(run["id"],))
        await direct.prune(db,now)
        await tool_policy.prune(db,now)
        assert await db.one("SELECT 1 FROM tool_jobs WHERE job_id=?",(job["job_id"],))
        assert await db.one("SELECT 1 FROM scheduled_tool_runs WHERE id=?",(run["id"],))
        await db.run("DELETE FROM scheduled_tool_runs WHERE id='next_review'")
        for delivery in ("pending","sent"):
            await db.run("UPDATE scheduled_tool_runs SET delivery=? WHERE id=?",(delivery,run["id"]))
            await direct.prune(db,now)
            await tool_policy.prune(db,now)
            for table,field,value in [("scheduled_tool_runs","id",run["id"]),("tool_jobs","job_id",job["job_id"]),
                                      ("automation_runs","id",run["history_id"])]:
                kept=await db.one(f"SELECT 1 FROM {table} WHERE {field}=?",(value,))
                assert bool(kept)==(delivery=="pending"),table

async def test_disabled_and_mixed(server,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    test=dev.make("first",ARGS).skill
    test["tools"]["second"]=test["tools"][ARGS["name"]]
    first,second=list(tool_history.scripts("first",[test]))
    cfg={t.tool_id:tool_policy.chat_install_rule() for t in [first,second]}
    cfg[second.tool_id]["general"]="disabled"
    async with db.tx():
        await skill_files.save(db,"first",1,[test],origins={test["id"]:"tool"})
        await db.run("insert or replace into tool_rules values('first',1,?)",(encoded(cfg),))
    shown=(await flow.handle(dict(action="skill_list")))["skills"]
    executable=[t["tool_id"] for t in await direct.choices(db,"first",flow.turn["session_id"])]
    edit=dict(action="skill_apply",skill_id=test["id"],version=tool_history.fingerprint(test),purpose="설명 보완",arguments=dict(changes=[dict(path="SKILL.md",content="새 문서")]))
    ok,reply=await flow.call(edit)
    assert len(shown)==1 and shown[0]["disabled_tools"]==["second"]
    assert first.tool_id in executable and second.tool_id not in executable
    assert ok,reply
    assert json.loads(reply)["disabled_tools"]==["second"]
    assert (await flow.call(dict(action="source",tool_id=second.tool_id,version=second.version)))[0]
    assert not (await flow.call(dict(action="run",tool_id=second.tool_id,version=second.version,arguments={"n":2})))[0]
    assert not await db.one("SELECT 1 FROM tool_jobs")
    cfg[second.tool_id]["links"]=["instant"]
    await db.run("UPDATE tool_rules SET rules=? WHERE owner_id='first'",(encoded(cfg),))
    assert not (await flow.handle(dict(action="skill_list")))["skills"]
    assert not (await flow.call(dict(action="source",tool_id=second.tool_id,version=second.version)))[0]


async def make_session(server,monkeypatch,channel):
    flow=await context(server,channel)
    async def no_op(*a,**k): pass
    monkeypatch.setattr(tool_testing,"verify",no_op)
    await flow.handle({"action":"search"})
    first=await flow.handle(dict(ARGS,scope="session",instructions='original guide'))
    return flow,first

async def change_docs(flow):
    skill,=(await flow.handle({"action":"skill_list"}))["skills"]
    return await flow.handle(dict(action="skill_apply",skill_id=skill["skill_id"],version=skill["version"],purpose="지침과 참조 추가",arguments=dict(changes=[dict(path="SKILL.md",content="new guide"),dict(path="references/guide.md",content="new data")])))
async def check(flow,channel):
    skill,=await session_skills.load(flow.db,flow.turn["session_id"],channel)
    assert skill["content"].endswith("new guide")
    assert {"path":"references/guide.md","content":"new data"} in skill["files"]

@pytest.mark.parametrize("channel",["general","instant"])
async def test_restore_doc(server,monkeypatch,channel):
    flow,first=await make_session(server,monkeypatch,channel)
    latest=await flow.handle(dict(action="repair",tool_id=first['tool_id'],version=first['version'],tests=ARGS['tests'],source=ARGS['source']+"\n# v2"))
    await change_docs(flow)
    await check(flow,channel)
    ok,raw=await flow.call(dict(action="restore",tool_id=first['tool_id'],version=latest['version'],target_version=first['version']))
    assert ok and json.loads(raw)["version"]==first["version"],raw
    await check(flow,channel)

@pytest.mark.parametrize("channel",["general","instant"])
async def test_race_doc(server,monkeypatch,channel):
    flow,first=await make_session(server,monkeypatch,channel)
    called=[]
    async def edit_while_verifying(*a,**kw):
        if not called:
            # The same-session AI lock now serializes repairs. Model a separate
            # writer committing a package while verification is running.
            called.append(1)
            sid=flow.turn["session_id"]
            async with flow.db.tx():
                prior,=await session_skills.load(flow.db,sid,channel)
                updated=dict(prior,content="new guide",
                    files=[*prior["files"],dict(path="references/guide.md",content="new data")])
                await session_skills.save(flow.db,"first",sid,channel,updated,"repair",prior)
            await check(flow,channel)
    monkeypatch.setattr(tool_testing,"verify",edit_while_verifying)
    ok,raw=await flow.call(dict(action="repair",tool_id=first['tool_id'],version=first['version'],tests=ARGS['tests'],source=ARGS['source']+"\n# v2"))
    assert not ok and json.loads(raw)["error"]=="tool_binding_changed",raw
    assert called
    await check(flow,channel)


@pytest.mark.parametrize("channel",["general","instant"])
async def test_document_promotion(server,channel):
    flow=await context(server,channel)
    req=dict(action="skill_create",name="정리",description="업무 결산",instructions="문서 참조 [안내](references/absent.md)")
    item=await flow.handle(req)
    assert item["warnings"][0]["code"]=="missing_relative_link"
    ans,=(await flow.handle(dict(action="skill_list",arguments=dict(query="결산"))))["skills"]
    assert ans["description"]=="업무 결산" and ans["editable"] and not ans["tools"]
    publish=dict(action="skill_promote",skill_id=item["skill_id"],version=item["version"])
    result=await flow.handle(publish)
    replay=await flow.handle(publish)
    assert replay["proposal_id"]==result["proposal_id"] and replay["already_saved"]
    other=await flow.handle(req)
    second=dict(publish,skill_id=other["skill_id"],version=other["version"])
    assert json.loads((await flow.call(second))[1])["error"]=="duplicate_skill_tool"
    renamed=await flow.handle(dict(second,name="추가 정리"))
    assert renamed["library_name"]=="추가 정리"
    assert len((await flow.handle({"action":"proposals"}))["proposals"])==2
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")


async def test_settings_document(server):
    flow=await context(server,"general")
    item=await flow.handle(dict(action="skill_create",name="정리",instructions="회의록 요약"))
    ref=dict(session_id=flow.turn["session_id"],skill_id=item["skill_id"],version=item["version"])
    url="/v1/tool-library/"
    assert (await server.get(url+"source",params=ref,headers=OTHER)).status_code==409
    data=(await server.get(url+"source",params=ref,headers=KEY)).json()
    assert data["files"][0]["content"].endswith("회의록 요약")
    body=dict(ref,state=data["state"],confirm=True)
    for hdr,change,code in [(OTHER,{},409),(KEY,{"state":"0"*64},409),(KEY,{"confirm":False},422)]:
        assert (await server.post(url+"sessions",json=body|change,headers=hdr)).status_code==code
    for attempt in range(2):
        resp=await server.post(url+"sessions",json=body,headers=KEY)
        assert resp.is_success,resp.text
        assert resp.json()["status"]=="installed" and bool(resp.json().get("already_saved"))==bool(attempt)
    assert not (await server.get(url+"sessions",headers=KEY)).json()["items"]
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")


async def test_backup_boundary(server):
    files=[dict(path="SKILL.md",content="본문")]+[dict(path=f"references/{i}.md",content="ok") for i in range(25)]
    path="/v1/skills"
    source=await server.post(path,headers=KEY,json=dict(source="folder",name="demo",files=files))
    assert source.is_success
    saved=(await server.put(path,headers=KEY,json=dict(revision=0,skills=[source.json()]))).json()
    for backup in ("true","false"):
        zipfile=await server.get(path+"/export",headers=KEY,params=dict(backup=backup,revision=1,skill_id=saved["skills"][0]["id"]))
        assert zipfile.is_success
        check=await server.post(path,headers=KEY,json=dict(source="zip",name="demo.zip",archive=base64.b64encode(zipfile.content).decode()))
        assert check.json()==source.json()
    for extra in ("extra","folder/.marui/registration.json",".marui/registration.json"):
        bad=files+[dict(path=extra,content="{}")]
        assert (await server.post(path,headers=KEY,json=dict(source="folder",name="demo",files=bad))).status_code==422


async def test_sdk_automatic_load_respects_policy(server):
    tid,_=await linked(server)
    db=server.gateway.db
    await record(db,tid)
    for ops,expected in (([],1),(["gateway.network"],1),(["gateway.file.input"],1),(["terminal.run"],0)):
        cat=await tool_library.inventory(db,"first")
        tool=next(t for t in cat["tools"] if t["id"]==tid)
        tool["operations"]=ops
        res=await opt.plan(db,"first",cat,opt.Policy(),time.time())
        assert len(res["changes"])==expected,ops
    assert not await db.one("SELECT 1 FROM execution_preferences")
    assert not await db.one("SELECT 1 FROM tool_jobs")


async def test_retired_entries(server,monkeypatch):
    tid,path=await linked(server)
    db=server.gateway.db
    original=await skill_files.load(db,"first")
    old=tool_history.target("first",original,tid)
    cat=await skill_files.load(db,"first")
    cat["skills"][0]["tools"]={}
    assert (await server.put("/v1/skills",headers=KEY,json=cat)).is_success
    cat=await tool_library.inventory(db,"first")
    now=time.time()
    future=now+31*86400
    pin=(tid,old.version)
    assert not await opt.removable_versions(db,"first",cat,now+29*86400)
    assert await opt.removable_versions(db,"first",cat,future)=={pin}
    async def pins(*a):return {pin}
    with monkeypatch.context() as patch:
        patch.setattr(opt,"card_versions",pins)
        assert not await opt.removable_versions(db,"first",cat,future)
    async with db.tx():
        assert await opt.prune_versions(db,"first",cat,future)==1
        assert await skill_history.previous(db,"first",old.skill["id"],original["revision"])
    original["revision"]+=1
    assert (await server.put("/v1/skills",headers=KEY,json=original)).is_success
    assert await db.one("SELECT 1 FROM tool_snapshots WHERE tool_id=? AND version=?",pin)


async def test_advisory_check(server):
    entry=dev.make("first",ARGS)
    fence=chr(96)*3
    content=f"[missing](references/missing.md)\n[public](https://example.org)\n{fence}json tool=add_two\n"+'{"n":"oops"}' + f"\n{fence}\n"
    skill=dict(entry.skill,content=content)
    found=skill_review.warnings(skill)
    assert [r["code"] for r in found]==["missing_relative_link","example_schema"]
    assert not skill_review.warnings(dict(skill,content=content.replace("references/missing.md","scripts/add_two.py").replace('"oops"','2')))
    save=await server.put("/v1/skills",headers=KEY,json=dict(revision=0,skills=[{k:v for k,v in skill.items() if k!="id"}]))
    assert save.is_success
    assert len(next(iter(save.json()["skill_info"].values()))["warnings"])==2
