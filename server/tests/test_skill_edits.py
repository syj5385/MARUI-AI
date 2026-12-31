import asyncio
import json
import time

import pytest

from app import skill_files, skill_history, tool_development as dev, tool_history, tool_testing, tool_policy
from app.keys import issue, rotate
from app.store import Store
from app.sheets_mcp_client import SheetsMcpError
from test_execution_approval import wait_card, decide
from test_tool_development import server, context, ARGS, KEY, OTHER

pytestmark=pytest.mark.asyncio


async def packages(server,flow,n=1):
    data=[dict(name=f"demo{i}",content="original",files=[dict(path="references/a.md",content="first")]) for i in range(n)]
    response=await server.put("/v1/skills",headers=KEY,json=dict(revision=0,skills=data,imported_index=0))
    assert response.is_success,response.text
    return (await flow.handle({"action":"skill_list"}))["skills"]


def apply(s,text="updated",purpose="날짜 지원"):
    return dict(action="skill_apply",skill_id=s["skill_id"],version=s["version"],purpose=purpose,
                arguments={"changes":[dict(path="SKILL.md",content=text)]})


@pytest.mark.parametrize("channel",["general"])
async def test_scope_history_replay_and_restore(server,channel):
    flow=await context(server,channel)
    s,=await packages(server,flow)
    assert s["origin"]=="import" and s["approval"]
    assert (await flow.handle(dict(action="skill_read",skill_id=s["skill_id"],version=s["version"])))["content"].endswith("---\noriginal")
    assert (await flow.handle(apply(s,"original")))["status"]=="unchanged"
    args=apply(s)
    args["arguments"]["changes"]+=[dict(path="references/a.md",move="references/b.md"),dict(path="a.txt",content="ok")]
    jobs=[asyncio.create_task(flow.call(args)) for _ in range(2)]
    card=await wait_card(flow)
    assert card["skill_edit"] and card["single_use"] and "날짜 지원" in card["details"]
    assert not (await decide(server,flow,card,"allow",OTHER)).is_success
    assert not (await decide(server,flow,card,"allow_turn")).is_success
    assert (await decide(server,flow,card,"allow")).is_success
    a,b=await asyncio.wait_for(asyncio.gather(*jobs),3)
    assert a[0] and b[0] and json.loads(b[1])["already_saved"]
    assert not (await decide(server,flow,card,"allow")).is_success
    r=json.loads(a[1])
    r2=await asyncio.wait_for(flow.handle(apply(r,"third")),2)
    assert r2["revision"]==3
    rows=await skill_history.history(flow.db,"first",s["skill_id"])
    assert len(rows)==3
    restored=await flow.handle(dict(action="skill_restore",skill_id=s["skill_id"],version=r2["version"],
                                    purpose="날짜 지원",arguments={"revision":1}))
    assert restored["version"]==s["version"]
    req=dict(revision=4,skills=[],restore_skill=s["skill_id"],restore_revision=3)
    assert not (await server.put("/v1/skills",headers=OTHER,json=req)).is_success
    result=(await server.put("/v1/skills",headers=KEY,json=req)).json()
    assert result["skills"][0]["content"].endswith("---\nthird") and result["skill_info"][s["skill_id"]]["origin"]=="import"
    assert (await server.put("/v1/skills",headers=KEY,json=req)).status_code==409
    r,=(await flow.handle(dict(action="skill_list")))["skills"]
    assert not r["approval"]
    assert (await asyncio.wait_for(flow.call(apply(r,purpose="새 목적")),2))[0]
    assert len(await flow.db.all("SELECT * FROM skill_session_grants"))==1


async def test_batch_partial_approval(server):
    flow=await context(server,"general")
    entries=await packages(server,flow,2)
    await flow.db.run("UPDATE skill_versions SET origin='import' WHERE origin='manual'")
    edits=[dict(skill_id=s["skill_id"],version=s["version"],purpose="오류 수정",changes=apply(s)["arguments"]["changes"]) for s in entries]
    task=asyncio.create_task(flow.call(dict(action="skill_apply",arguments=dict(edits=edits))))
    card=await wait_card(flow)
    url="/v1/sessions/"+flow.turn["session_id"]+"/turns/turn_demo/approvals/"+card["id"]
    assert not (await decide(server,flow,card,"allow")).is_success
    for sid,ok in [("bad",False),(entries[1]["skill_id"],True)]:
        assert (await server.post(url,headers=KEY,json=dict(decision="skill_choices",skills=[sid]))).is_success==ok
    ok,raw=await task
    assert ok,raw
    a,b=json.loads(raw)["results"]
    assert a["error"]=="skill_edit_denied" and b["status"]=="saved"
    assert [s["content"].split("---\n")[-1] for s in (await skill_files.load(flow.db,"first"))["skills"]]==["original","updated"]


@pytest.mark.parametrize("mode",["same","different","cancel"])
async def test_conflict_while_waiting(server,mode):
    flow=await context(server,"general")
    a,b=await packages(server,flow,2)
    task=asyncio.create_task(flow.call(apply(a)))
    card=await wait_card(flow)
    if mode=="cancel":
        flow.signal.set()
    else:
        catalog=await skill_files.load(flow.db,"first")
        catalog["skills"][int(mode=="different")]["content"]="external"
        assert (await server.put("/v1/skills",headers=KEY,json=catalog)).is_success
        assert (await decide(server,flow,card,"allow")).is_success
    ok,raw=await task
    assert ok==(mode=="different"),raw
    contents=[s["content"].split("---\n")[-1] for s in (await skill_files.load(flow.db,"first"))["skills"]]
    assert contents=={"same":["external","original"],"different":["updated","external"]}.get(mode,["original","original"])


async def test_script_approval_repair_and_shared_rollback(server,monkeypatch):
    flow=await context(server,"general")
    item=dev.make("first",ARGS)
    manifest=item.manifest
    manifest["also"]=item.entry
    item.skill["tools"]=manifest
    body=dict(revision=0,skills=[{k:v for k,v in item.skill.items() if k!="id"}],imported_index=0)
    stored=(await server.put("/v1/skills",headers=KEY,json=body)).json()
    first,second=tool_history.scripts("first",stored["skills"])
    async with flow.db.tx():
        rules={s.tool_id:tool_policy.chat_install_rule() for s in (first,second)}
        await flow.db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',2,?)",(json.dumps(rules),))
    await flow.handle(dict(action="search"))
    calls=[]
    async def verify(rt,owner,item):
        calls.append(item.name)
        if item.name=="also" and "bad" in item.files[item.entry["path"]]:
            raise SheetsMcpError("tool_test_failed")
    monkeypatch.setattr(tool_testing,"verify",verify)
    args=dict(action="repair",tool_id=first.tool_id,version=first.version,tests=ARGS["tests"],
              source=ARGS["source"]+"\n# bad",purpose="날짜 지원")
    task=asyncio.create_task(flow.call(args))
    card=await wait_card(flow)
    assert "also" in card["details"] and first.name in card["details"]
    assert (await decide(server,flow,card,"allow")).is_success
    assert not (await task)[0]
    assert (await skill_files.load(flow.db,"first"))["revision"]==1
    args["source"]=ARGS["source"]+"\n# good"
    ok,raw=await asyncio.wait_for(flow.call(args),3)
    assert ok,raw
    assert set(json.loads(raw)["affected_versions"])==set(rules)
    assert set(calls)=={first.name,"also"}
    assert len(await flow.db.all("SELECT * FROM tool_check_failures"))==1
    async with flow.db.tx():
        await tool_policy.prune(flow.db,time.time()+31*86400)
    assert not await flow.db.all("SELECT * FROM tool_check_failures")
    assert len(await skill_history.history(flow.db,"first",first.skill["id"]))==2


async def test_default_personal_empty_and_restart(tmp_path):
    db=Store(tmp_path/"db")
    from legacy_db import open_v57
    await open_v57(db)
    owners=[]
    try:
        async with db.tx():
            for initial in (None,"내 개인 지침",""):
                owner,_=await issue(db,"test",default_instructions=initial)
                owners.append(owner)
                await rotate(db,owner)
            await db.run("PRAGMA user_version=52")
    finally:
        await db.close()
    for _ in range(2):
        db=Store(tmp_path/"db")
        await db.open()
        try:
            for owner in owners:
                text=db.general_context.instructions(owner)
                assert "skill-management.md" not in text
                guide = db.general_context.markdown(owner, "instructions/skill-management.md")
                assert guide.count("tool_develop skill_list") == 1
                development = db.general_context.markdown(owner, "instructions/skill-development.md")
                assert development.count("Check execution_approved") == 1
            assert "내 개인 지침" in db.general_context.instructions(owners[1])
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()


async def test_scope_and_service_visibility(server,monkeypatch):
    flow=await context(server,"general")
    s,=await packages(server,flow)
    calls=[]
    async def allow(*args,**kwargs):
        calls.append(args[2])
        return True
    monkeypatch.setattr(flow.gateway.approvals,"request",allow)
    saved=await flow.handle(apply(s))
    async with flow.db.tx():
        await flow.db.run("""INSERT INTO turns(turn_id,session_id,status,created_at,request_id)
            VALUES('turn_new',?,'running',0,'r2')""",(flow.turn["session_id"],))
    flow.turn["turn_id"]="turn_new"
    await flow.handle(apply(saved,"new"))
    assert len(calls)==1
    for tag in ("read_only_plan","automation_kind"):
        flow.turn[tag]=True
        assert not (await flow.call(dict(action="skill_list")))[0]
        del flow.turn[tag]
    assert "skill_apply" not in dev.TURN_SPEC["inputSchema"]["properties"]["action"]["enum"]
    assert "skill_apply" in dev.guidance([dev.SPEC]) and "skill_apply" not in dev.guidance([dev.TURN_SPEC])


async def test_card_reference_and_independent_optimization(server,monkeypatch):
    from app import interactive_view,tool_optimization as opt
    from app.tool_controller import checksum,canonical
    from app.store import digest,encoded
    flow=await context(server,"general")
    db=flow.db
    item=dev.make("first",dict(ARGS,wheels=["1"*64]))
    sid=flow.turn["session_id"]
    raw=encoded({"actions":[{"id":"demo","label":"Do","tool_id":item.tool_id,"version":item.version}]}).encode()
    async with db.tx():
        await db.run("INSERT INTO temporary_scripts VALUES(?,?,?,?)",(sid,item.tool_id,item.version,encoded(item.skill)))
        await db.run("INSERT INTO reply_artifacts VALUES('turn_demo',0,'demo.marui.json',?)",(raw,))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('turn_demo',0,?)",(interactive_view.MIME,))
    assert (item.tool_id,item.version) in await opt.card_versions(db,"first")
    assert not await opt.card_versions(db,"second")
    eid=checksum(canonical([digest("first"),"image",item.entry["wheels"],"pure-python-v1"]))
    assert eid in await opt.retained_environments(db,"first","image")
    assert eid not in await opt.retained_environments(db,"second","image")
    path="/v1/tool-library/optimization"
    for body in (dict(environments=True),dict(versions=True)):
        assert (await server.put(path,headers=KEY,json=body)).is_success
        policy=(await server.get(path,headers=KEY)).json()["policy"]
        assert policy["environments"]==bool(body.get("environments"))
        assert policy["versions"]==bool(body.get("versions"))


async def test_automatic_recovery_excludes_imports_and_keeps_pinned_code(server,monkeypatch):
    from app import tool_optimization
    flow=await context(server,"general")
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle(dict(action="search"))
    item=await flow.handle(ARGS)
    job=dict(owner_id="first",session_id=flow.turn["session_id"],channel="general",bridge=False,
             tool_id=item["tool_id"],version=item["version"])
    seen=[]
    async def verify_probe(*args):
        seen.append(args[-1].version)
    monkeypatch.setattr(tool_testing,"verify",verify_probe)
    assert await dev.recover(flow.db.tool_runtime,job,{"n":1},"script_exception") is None
    assert len(seen)==2 and seen[0]==item["version"]
    async with flow.db.tx():
        await flow.db.run("UPDATE skill_versions SET origin='import' WHERE origin='tool'")
    assert await dev.recover(flow.db.tool_runtime,job,{"n":1},"script_exception") is None
    assert len(seen)==2


@pytest.mark.parametrize("library", [False, True])
async def test_expansion_approves_edit_and_run_once(server, monkeypatch, library):
    from test_execution_approval import setup, run
    flow, handle = await setup(server, monkeypatch, library=library)

    async def expansion(ops):
        skill, = (await flow.handle(dict(action="skill_list")))["skills"]
        current = await flow.handle(dict(action="skill_read", skill_id=skill["skill_id"], version=skill["version"]))
        tools = current["tools"]
        tools["add_two"].update(operations=ops, mocks={op:{} for op in ops})
        args = apply(skill)
        args["arguments"]["tools"] = tools
        task = asyncio.create_task(flow.handle(args))
        card = await wait_card(flow)
        assert card["sdk_expansion"] and ops[-1] in card["details"]
        return task, card

    if library:
        # Even a standing session grant for an imported skill cannot approve new SDKs.
        skill, = (await flow.handle(dict(action="skill_list")))["skills"]
        await flow.db.run("UPDATE skill_versions SET origin='import' WHERE skill_id=?", (skill["skill_id"],))
        await flow.db.run("INSERT INTO skill_session_grants VALUES(?,?,'import')",
                          (flow.turn["session_id"], skill["skill_id"]))
    task, card = await expansion(["gateway.network"])
    assert (await decide(server,flow,card,"allow")).is_success
    result = await task
    tid = handle["tool_id"]
    assert result["execution_approved"] == [tid] and not result["executed"]
    handle["version"] = result["affected_versions"][tid]
    for n in (2, 3):
        assert await asyncio.wait_for(run(flow, handle, n), 2) == {"sum":n+2}
    task, card = await expansion(["gateway.network","gateway.file.list"])
    assert "추가 SDK · gateway.file.list" in card["details"]
    assert (await decide(server,flow,card,"deny")).is_success
    with pytest.raises(SheetsMcpError, match="skill_edit_denied"):
        await task
    assert await asyncio.wait_for(run(flow, handle, 4), 2) == {"sum":6}


@pytest.mark.parametrize("conflict", [False, True])
async def test_failed_expansion_never_saves_auto(server, monkeypatch, conflict):
    from test_execution_approval import setup
    flow, handle = await setup(server, monkeypatch, library=True)
    db = flow.db
    skill, = (await flow.handle(dict(action="skill_list")))["skills"]
    current = await flow.handle(dict(action="skill_read", skill_id=skill["skill_id"], version=skill["version"]))
    tools = current["tools"]
    tools["add_two"].update(operations=["gateway.network"], mocks={"gateway.network":{}})
    args = apply(skill)
    args["arguments"]["tools"] = tools
    task = asyncio.create_task(flow.handle(args))
    card = await wait_card(flow)
    if conflict:
        await db.run("INSERT INTO execution_preferences VALUES('first',?,'manual',0,'ask','new')",
                     (handle["tool_id"],))
    else:
        async def fail(*args, **kwargs):
            raise SheetsMcpError("tool_test_failed")
        monkeypatch.setattr(dev, "validate_candidate", fail)
    assert (await decide(server,flow,card,"allow")).is_success
    with pytest.raises(SheetsMcpError, match="approval_changed" if conflict else "tool_test_failed"):
        await task
    assert not await db.one("SELECT 1 FROM execution_preferences WHERE mode='auto'")
    assert tool_history.target("first", await skill_files.load(db,"first"), handle["tool_id"]).version == handle["version"]
