import asyncio
import json
import time
import sys
from datetime import datetime

import pytest

from app import skill_files,tool_optimization as opt,tool_policy,tool_library
from app.store import Store
from test_gateway import KEY,OTHER,server,session
from test_tool_execution import LIB,setup,save
from test_runner_files import setup as runner

pytestmark=pytest.mark.asyncio
DAY=86400
PATH=opt.PATH


async def linked(server,**rule):
    path,tool,cfg=await setup(server)
    await server.gateway.db.run("UPDATE skill_versions SET origin='tool' WHERE owner_id='first'")
    tid=tool["id"]
    response=await save(server,cfg,{tid:dict({"key":"on_demand","links":["general"]},**rule)})
    assert response.is_success,response.text
    return tid,path


async def instant(server):
    sid=(await session(server)).split("/")[-1]
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE sessions SET instant=1 WHERE session_id=?",(sid,))
    return sid


async def record(db,tid,count=10,offset=0):
    async with db.tx():
        for i in range(count):
            for repeat in range(2):
                await tool_policy.account(db,"first",tid,"stable","general",True,1,time.time()-(i%3)*DAY,
                                          "turn-"+str(offset+i))


async def run(server,marker="test-request-1"):
    response=await server.post(PATH,headers=KEY,json={"request_id":marker})
    assert response.is_success,response.text
    for _ in range(100):
        status=(await server.get(PATH,headers=KEY)).json()["last"]
        if status["state"] in ("done","failed"):
            assert status["state"]=="done",status
            return status
        await asyncio.sleep(.03)
    pytest.fail("optimizer did not finish")


async def test_daily_and_lifetime_retention(server):
    db=server.gateway.db
    now=time.time()
    async with db.tx():
        for ok,age in [(True,7),(False,7),(False,14),(True,89),(True,90)]:
            await tool_policy.account(db,"first","t","v","general",ok,.5,now-age*DAY,str(age))
        await opt.configure(db,"first",opt.Policy(weekly=False),now)
    await opt.maintain(db,now)
    assert [r["success"] for r in await db.all("SELECT * FROM tool_invocations")]==[0]
    assert (await db.one("SELECT sum(calls) n FROM tool_daily"))["n"]==4
    await opt.maintain(db,now+91*DAY)
    assert not await db.one("SELECT * FROM tool_invocations")
    assert not await db.one("SELECT * FROM tool_daily")
    assert not await db.one("SELECT * FROM tool_request_days")
    assert (await db.one("SELECT calls,successes,elapsed FROM tool_counts"))==dict(calls=5,successes=3,elapsed=2.5)
    assert not await db.one("SELECT * FROM tool_optimizations")


async def test_request_dedup_automatic_overlay_and_release(server):
    tid,path=await linked(server)
    db=server.gateway.db
    sid=await instant(server)
    await record(db,tid,9)
    assert not (await run(server))["changes"]
    await record(db,tid,1,9)
    result=await run(server,"test-request-2")
    assert [c["action"] for c in result["changes"]]==["promote"]
    cfg=await tool_policy.settings(db,"first")
    assert tool_policy.mode(cfg,tid,"general")=="always"
    assert tool_policy.mode(cfg,tid,"instant")=="on_demand"
    assert cfg["rules"][tid]["key"]=="on_demand"
    r=await server.post(PATH,headers=KEY,json={"request_id":"test-request-2"})
    assert r.json()["id"]==result["id"]
    for _ in range(2):
        messages=(await server.get("/v1/sessions/automation/messages?sid="+sid,headers=KEY)).json()["data"]
        assert sum(t.get("optimization",{}).get("id")==result["id"] for t in messages)==1
    assert not (await server.get(PATH,headers=OTHER)).json()["last"]
    assert len(await db.all("SELECT id FROM tool_optimizations"))==2
    async with db.tx():
        await db.run("UPDATE tool_daily SET day=day-31,last_used=last_used-31*86400")
        await db.run("UPDATE tool_request_days SET day=day-31")
    await opt.maintain(db,time.time())
    assert (await run(server,"test-request-3"))["changes"][0]["action"]=="release"
    assert tool_policy.mode(await tool_policy.settings(db,"first"),tid,"general")=="on_demand"


@pytest.mark.parametrize("rule",[{"protected":True},{"general":"disabled"},{"general":"on_demand"},{"general":"always"}])
async def test_protection_and_channel_precedence(server,rule):
    tid,path=await linked(server,**rule)
    await record(server.gateway.db,tid)
    result=await run(server)
    assert not result["changes"] and not result["archive"]


async def test_weekly_same_plan_and_restart(server):
    tid,path=await linked(server)
    await record(server.gateway.db,tid)
    db=server.gateway.db
    now=datetime(2026,12,19,23,59,tzinfo=opt.KST).timestamp()
    due=datetime(2026,12,20,4,tzinfo=opt.KST).timestamp()
    assert opt.next_week(now)==due and opt.next_week(due)==due+7*DAY
    async with db.tx():
        await opt.configure(db,"first",opt.Policy(weekly=True),now)
        a=await opt.enqueue(db,"first","manual:abc",now)
        b=await opt.enqueue(db,"first","manual:xyz",now)
        assert a["id"]==b["id"]
        assert (await opt.settings(db,"first"))[1]==due
    row=await db.one("SELECT * FROM tool_optimizations")
    planned=await opt.prepare(db,row)
    other=Store(db.path)
    await other.open()
    try:
        assert (await other.one("SELECT * FROM tool_optimizations"))["state"]=="running"
        await opt.execute(server.gateway,await other.one("SELECT * FROM tool_optimizations"))
    finally:
        await other.close()
    async with db.tx():
        await db.run("DELETE FROM tool_auto_load")
    async with db.tx():
        assert (await opt.enqueue(db,"first","manual:xyz",now))["id"]==a["id"]
    await opt.maintain(db,due)
    await opt.maintain(db,due)
    rows=await db.all("SELECT * FROM tool_optimizations")
    assert len(rows)==2
    regular=next(r for r in rows if r["marker"].startswith("week:"))
    await opt.execute(server.gateway,regular)
    assert (await opt.status(db,"first"))["last"]["changes"]==planned["changes"]
    assert (await opt.settings(db,"first"))[1]==due+7*DAY


async def test_trash_opt_in_protection_and_actual_bytes(server,tmp_path,monkeypatch):
    root,call,listing=await runner(server,tmp_path,monkeypatch)
    db=server.gateway.db
    async def trash(name):
        item=(await listing())[name]
        inspect=await call("inspect",item=item)
        return (await call("trash",item=item,tree=inspect["tree"],unlink=True))["trash"]
    (root/"old").write_text("untouched")
    await trash("old")
    assert (await server.put(PATH,headers=KEY,json={"trash":True})).is_success
    (root/"projects").mkdir()
    (root/"projects"/"source").write_text("project")
    await trash("projects")
    (root/"protected").mkdir()
    (root/"protected"/"data").write_text("protected")
    if sys.platform=="darwin":
        # The local macOS test interpreter lacks Linux file descriptor xattrs.
        inode=(root/"protected"/"data").stat().st_ino
        monkeypatch.setattr(opt.tool_files,"WORKER",opt.tool_files.WORKER.replace(
            'PROTECT = "user.marui.protect"',f'PROTECT = "user.marui.protect"\nos.getxattr=lambda fd,key: b"1" if os.fstat(fd).st_ino=={inode} else b"0"'))
    else:
        await call("protect",item=(await listing("protected"))["data"],protected=True)
    await trash("protected")
    (root/"edited").write_text("before")
    key=await trash("edited")
    (root/".marui-trash"/key/"data").write_text("after")
    (root/"discard").write_bytes(b"x"*1048576)
    await trash("discard")
    assert len(await db.all("SELECT * FROM tool_trash"))==2
    assert not (await run(server))["removed"]
    async with db.tx():
        await db.run("UPDATE tool_trash SET removed=removed-?",(8*DAY,))
    result=await run(server,"test-cleanup")
    assert result["removed"]==1 and result["skipped"]==1
    assert result["freed"]>0
    assert set(await listing(trash=True))=={"old","projects","protected","edited"}
    assert (root/".marui-trash"/key/"data").read_text()=="after"


async def test_catalog_notice_and_no_install_on_reopen(server):
    sid=await instant(server)
    await linked(server)
    db=server.gateway.db
    catalog=await skill_files.load(db,"first")
    async with db.tx():
        await skill_files.save(db,"first",catalog["revision"]+1,[])
    for _ in range(2):
        results=(await server.get("/v1/sessions/automation/messages?sid="+sid,headers=KEY)).json()["data"]
        assert len(results)==2
        assert "스킬 라이브러리 실행 도구 등록" in results[0]["message"]["content"]
        assert "스킬 라이브러리 실행 도구 삭제" in results[1]["message"]["content"]
    assert not await db.one("SELECT 1 FROM tool_jobs")


async def test_retry_and_low_space_same_card(server,monkeypatch):
    sid=await instant(server)
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        for _ in range(2):
            await opt.disk_alerts(db,time.time(),128*1024**2)
        assert len(await db.all("SELECT * FROM tool_disk_alerts"))==1
        assert len(await db.all("SELECT * FROM turns WHERE session_id=?",(sid,)))==1
        await opt.disk_alerts(db,time.time(),1024**3)
        assert not await db.one("SELECT * FROM tool_disk_alerts")
        await opt.configure(db,"first",opt.Policy(environments=True),time.time())
        a=await opt.enqueue(db,"first","manual:failed-test",time.time())
    await opt.execute(server.gateway,await db.one("SELECT * FROM tool_optimizations"))
    old=await db.one("SELECT * FROM tool_optimizations")
    assert old["state"]=="failed"
    assert (await server.post(PATH,headers=OTHER,json={"request_id":"wrong-owner","retry":a["id"]})).status_code==409
    assert (await server.put(PATH,headers=KEY,json={"environments":False})).is_success
    async with db.tx():
        await opt.enqueue(db,"first","manual:retry-me",time.time(),retry=a["id"])
    await opt.execute(server.gateway,await db.one("SELECT * FROM tool_optimizations"))
    updated=await db.one("SELECT * FROM tool_optimizations")
    assert updated["state"]=="done" and updated["turn_id"]==old["turn_id"]
    assert len(await db.all("SELECT * FROM tool_optimizations"))==1


async def test_archive_review_only_and_reference_block(server):
    _,tool,config=await setup(server)
    await server.gateway.db.run("UPDATE skill_versions SET origin='tool' WHERE owner_id='first'")
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE tool_library_versions SET first_seen=first_seen-91*86400")
    before=await skill_files.load(db,"first")
    assert (await run(server))["archive"]==["Demo / echo"]
    assert before==await skill_files.load(db,"first")
    assert (await save(server,config,{tool["id"]:{"links":["general"]}})).is_success
    assert not (await run(server,"test-request-2"))["archive"]


async def test_env_protected_or_unsupported_never_removed(server,monkeypatch):
    tid,_=await linked(server,protected=True)
    db=server.gateway.db
    scope=opt.digest("first")
    wheel="f"*64
    image="sha256:"+"d"*64
    eid=opt.checksum(opt.canonical([scope,image,[wheel],"pure-python-v1"]))
    async with db.tx():
        await db.run("UPDATE tool_snapshots SET entry=? WHERE tool_id=?",(json.dumps({"wheels":[wheel]}),tid))
        await opt.configure(db,"first",opt.Policy(environments=True),time.time())
    async def inventory(db,owner):
        return dict(free=1024**3,image=image,environments=[dict(id=k,tools=[],ready=True,last_used=t)
            for k,t in [(eid,1),("unclassified",None),("recent",time.time()),("orphan",1)]])
    removed=[]
    async def cleanup(verb,path,body):
        assert body=={"scope":scope,"unused_since":1}
        removed.append(path)
        return {"removed":True,"freed":8096}
    monkeypatch.setattr(opt.tool_files,"environments",inventory)
    monkeypatch.setattr(db.tool_runtime,"api",cleanup)
    result=await run(server)
    assert result["freed"]==8096 and removed==["/environments/orphan/delete"]


async def test_file_purpose_cannot_authorize_cleanup(server):
    from app import tool_runtime
    from app.sheets_mcp_client import SheetsMcpError
    for label in tool_runtime.FILE_PURPOSES:
        assert tool_runtime.attachments({"_attachments":[{"name":"test.txt","content":"ok","purpose":label}]})==[("test.txt",b"ok")]
    for bad in ({"purpose":"delete"},{"purpose":"cache","path":"projects/test"}):
        with pytest.raises(SheetsMcpError):
            tool_runtime.attachments({"_attachments":[{"name":"test.txt","content":"ok",**bad}]})
    assert not await server.gateway.db.one("SELECT * FROM tool_trash")


async def test_optional_diagnostics_respect_protection(server):
    tid,_=await linked(server,protected=True)
    db=server.gateway.db
    assert "diagnostics" not in await run(server,"normal-run")
    assert (await server.put(PATH,headers=KEY,json={"diagnostics":True})).is_success
    result=await run(server,"diagnose-now")
    assert result["diagnostics"]["total"]==0
    task=db.diagnostic_tasks.get("first")
    if task:
        await task
    assert not await db.one("SELECT * FROM tool_diagnostics WHERE tool_id=?",(tid,))
    assert not await db.one("SELECT * FROM tool_diagnostics WHERE owner_id='first'")
    assert not await db.one("SELECT * FROM tool_diagnostics WHERE owner_id!='first'")
