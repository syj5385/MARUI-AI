import asyncio
import json
import time
from pathlib import Path

import pytest
from aiohttp import web

from app import key_runner, tool_controller, tool_files, tool_history, tool_policy, tool_runtime, tool_schema
from app.skill_runtime import Tool as ServiceTool, tool_spec
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY, OTHER, server, session

LIB = "/v1/tool-library"


def demo():
    return {"name":"Demo", "content":"test", "files":[
        {"path":"scripts.json", "content":json.dumps({"echo":{"path":"scripts/demo.py",
            "input_schema":{"type":"object","required":["n"],"properties":{"n":{"type":"integer","maximum":8}}},
            "output_schema":{"type":"object","required":["total"]}}})},
        {"path":"scripts/demo.py","content":"def run(args): return {'total':args['n']}"}]}


async def save(client, config, edits, **kw):
    return await client.put(LIB+"/rules",headers=KEY,json=dict(revision=config["revision"],
        edits=edits,**kw))


async def setup(client):
    path=await session(client)
    assert (await client.put("/v1/skills",headers=KEY,json={"revision":0,"skills":[demo()]})).is_success
    db=client.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
        await db.run("INSERT OR REPLACE INTO runner_channels VALUES('first','general',1)")
    data=(await client.get(LIB,headers=KEY)).json()
    tool=next(t for t in data["tools"] if t["name"]=="echo")
    return path,tool,data["configuration"]


@pytest.mark.asyncio
async def test_rules_and_alias_version_recheck(server):
    path,tool,config=await setup(server)
    tid=tool["id"]
    edit={tid:{"links":["general"],"general":"on_demand","protected":True},
          "gateway.general_fact_lookup":{"general":"disabled"}}
    assert (await save(server,config,{tid:{"timeout":1801}})).status_code==422
    assert (await save(server,config,{"unknown":{}})).status_code==422
    updated=(await save(server,config,edit)).json()
    assert updated["rules"][tid]["protected"]
    assert (await save(server,config,edit)).status_code==409
    assert tid not in (await server.get(LIB,headers=OTHER)).json()["configuration"]["rules"]
    reply=await server.post(path+"/chat",headers=KEY,json={"message":"library-probe initial"})
    names=json.loads(reply.json()["message"]["content"])["names"]
    assert "general_fact_lookup" not in names and "tool_call" in names
    db=server.gateway.db
    alias="example"
    spec=tool_spec(alias,"echo",{"type":"object"})
    dispatch=tool_policy.Dispatch(db,"first","general",updated,[spec],{alias:tool})
    calls=[]
    async def execute(name,args):
        calls.append(name)
        return True,"{}"
    call={"tool_id":tid,"version":tool["version"],"arguments":{"n":5}}
    assert not (await dispatch.call(alias,{},execute))[0]
    assert not (await dispatch.call("tool_call",call|{"version":"old"},execute))[0]
    assert (await dispatch.call("tool_call",call,execute))[0]
    assert (await save(server,updated,{tid:{"general":"disabled"}})).is_success
    assert not (await dispatch.call("tool_call",call,execute))[0] and calls==[alias]


@pytest.mark.asyncio
async def test_approval_dedup_restart_cancel_and_attachment(server):
    path,tool,config=await setup(server)
    db=server.gateway.db
    runtime=db.tool_runtime
    runtime.loop=asyncio.current_task()
    route=path+"/tool-jobs"
    body={"tool_id":tool["id"],"version":tool["version"],"request_id":"abcdefgh1234","arguments":{"n":3}}
    async def submit(**kw):
        return await server.post(route,headers=KEY,json=body|kw)
    try:
        assert (await submit()).status_code==409
        updated=(await save(server,config,{tool["id"]:{"links":["general"]}})).json()
        assert (await submit(arguments={"n":10})).status_code==409
        first=(await submit()).json()
        assert first["status"]=="queued" and first["timeout"]==300
        assert (await submit()).json()==first
        assert (await submit(arguments={"n":4})).status_code==409
        assert (await server.get(route,headers=OTHER)).status_code==404
        assert (await server.post(route+"/"+first["job_id"]+"/cancel",headers=OTHER)).status_code==404
        job=await db.one("SELECT * FROM tool_jobs")
        assert job["payload"] and b'"n":3' not in job["payload"]
        resumed=tool_runtime.Runtime(db,None)
        async with db.lock:
            await resumed.check(job,{"n":3})
            with pytest.raises(SheetsMcpError,match="approval_changed"):
                await resumed.check(job,{"n":2})
        await resumed.finish(job,"completed",{"total":3,"_attachments":[{"name":"demo.txt","content":"example","purpose":"reusable"}]})
        view=(await server.get(route,headers=KEY)).json()["jobs"][0]
        assert view["turn_id"] is None
        assert view["result"]=={"total":3}
        assert view["files"][0]["purpose"]=="reusable"
        file=view["files"][0]["url"]
        assert (await server.get(file,headers=KEY)).text=="example"
        assert (await server.get(file,headers=OTHER)).status_code==404
        assert (await db.one("SELECT payload FROM tool_jobs"))["payload"] is None
        second=(await submit(request_id="abcdefgh1235")).json()
        cancelled=await server.post(route+"/"+second["job_id"]+"/cancel",headers=KEY)
        assert cancelled.json()["cancel"]
        assert (await save(server,updated,{},enabled=False)).status_code==422
        assert (await server.get(file,headers=KEY)).status_code==200
    finally:
        runtime.loop=None


@pytest.mark.asyncio
async def test_chat_history_tracks_one_script_from_receipt_to_completion(server):
    from app import work_history
    path, tool, config = await setup(server)
    assert (await save(server, config, {tool["id"]: {"links": ["general"]}})).is_success
    db = server.gateway.db
    runtime = db.tool_runtime
    sid = path.split("/")[-1]
    tid = "turn_" + "d" * 32
    turn = dict(session_id=sid, turn_id=tid, owner_id="first")
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,request_id,status,created_at) VALUES(?,?,?,'running',?)",
                     (tid, sid, "demo", time.time()))
    runtime.loop = asyncio.current_task()

    async def invoke():
        receipt = await runtime.enqueue("first", sid, tool["id"], tool["version"], {"n":3},
                                        "request_demo_1", backend="codex", turn=tid)
        return True, receipt

    try:
        _, receipt = await work_history.track(db, turn, ("도구 호출", "alias"), invoke)
        history = await work_history.snapshot(db, tid)
        assert history["items"] == [{"label": "도구 실행 · echo", "status": "접수"}]
        job = await db.one("SELECT * FROM tool_jobs WHERE job_id=?", (receipt["job_id"],))
        await runtime.finish(job, "completed", {"total": 3})
        saved = await work_history.snapshot(db, tid, history["revision"])
        assert saved["items"] == [{"label": "도구 실행 · echo", "status": "실행 완료"}]
        assert await work_history.snapshot(db, tid, saved["revision"]) is None
    finally:
        runtime.loop = None


@pytest.mark.asyncio
async def test_job_card_keeps_origin_after_later_turn(server):
    path,tool,config=await setup(server)
    assert (await save(server,config,{tool["id"]:{"links":["general"]}})).is_success
    origin=(await server.post(path+"/chat",headers=KEY,json={"message":"first"})).json()["turn_id"]
    db=server.gateway.db
    runtime=db.tool_runtime
    runtime.loop=asyncio.current_task()
    try:
        receipt=await runtime.enqueue("first",path.split("/")[-1],tool["id"],tool["version"],
                                      {"n":3},"request_tool_1",backend="codex",turn=origin)
        async def card():
            return (await server.get(path+"/tool-jobs",headers=KEY)).json()["jobs"][0]
        assert (await card())["turn_id"]==origin
        assert (await server.post(path+"/chat",headers=KEY,json={"message":"next"})).is_success
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(receipt["job_id"],))
        await runtime.finish(job,"completed",{"total":3})
        view=await card()
        assert view["turn_id"]==origin and view["result"]=={"total":3}
        assert (await server.get(path+"/tool-jobs",headers=OTHER)).status_code==404
    finally:
        runtime.loop=None


def test_limits_priority_and_schema():
    assert tool_controller.CAP==5
    cmd=tool_controller.limits("test","scope")
    assert "--read-only" in cmd and "none" in cmd and "no-new-privileges" in cmd and "-v" not in cmd
    with pytest.raises(web.HTTPBadRequest):
        tool_controller.validate({"scope":"a"*64,"timeout":1801,"wheels":[],"payload_hash":"b"*64})
    now=time.time()
    rows=[dict(priority=n,created=now,seq=n) for n in reversed(range(4))]
    assert [r["priority"] for r in sorted(rows,key=lambda r:tool_runtime.ranking(r,now))]==[0,1,2,3]
    rows[0]["created"]-=4*tool_runtime.AGING
    assert min(rows,key=lambda r:tool_runtime.ranking(r,now))["priority"]==3
    with pytest.raises(SheetsMcpError):
        tool_schema.validate({"type":"object","properties":{"k":{"pattern":"x"}}})
    with pytest.raises(SheetsMcpError):
        tool_runtime.attachments({"_attachments":[{"name":"../bad","content":"x"}]})
    assert not tool_schema.matches(True,{"type":"integer"})
    assert not tool_schema.matches([4,5],{"type":"array","items":{"maximum":4}})


@pytest.mark.asyncio
async def test_runner_listing_is_read_only_and_bounded(tmp_path,monkeypatch):
    root=tmp_path/"workspace"
    root.mkdir()
    (root/"demo").write_text("hello")
    (root/"other").symlink_to(tmp_path)
    async def enabled(*_):
        return True
    async def local(owner,command,**kw):
        import shlex,sys
        args=shlex.split(command)
        assert args[:3]==["python3","-IB","-c"]
        return await asyncio.create_subprocess_exec(sys.executable,"-IB","-c",args[3].replace("/workspace",str(root)),
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,**kw)
    monkeypatch.setattr(key_runner,"ssh_process",local)
    monkeypatch.setattr(key_runner,"channel_enabled",enabled)
    data=await tool_files.browse(None,"test","general","","","size",0)
    assert [r["name"] for r in data["files"]]==["demo"] and data["files"][0]["size"]==5
    for path in ("..","other","/workspace"):
        with pytest.raises(SheetsMcpError):
            await tool_files.browse(None,"test","general",path,"","name",0)


@pytest.mark.asyncio
async def test_browser_status_polling_has_separate_limit(server, monkeypatch):
    from app.main import CHAT_COOKIE
    origin = {"Origin":"https://test", "X-Chat-Client":"web"}
    login = await server.post("/v1/browser/login", headers=origin | KEY)
    browser = origin | {"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    path = await session(server)
    monkeypatch.setattr("app.main.RATE_LIMIT", 6)
    for _ in range(6):
        assert (await server.get(path+"/tool-jobs", headers=browser)).is_success
    assert (await server.get(path+"/tool-jobs", headers=browser)).status_code == 429
    assert (await server.get(LIB, headers=browser)).is_success


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["fast", "slow", "failure", "cancel", "revoked", "file", "large", "race"])
async def test_linked_chat_job_handoff(server, monkeypatch, case):
    from unittest.mock import AsyncMock
    from app import vault
    path, tool, config = await setup(server)
    assert (await save(server, config, {tool["id"]: {"links": ["general"]}})).is_success
    db = server.gateway.db
    runtime = db.tool_runtime
    sid, tid = path.split("/")[-1], "turn_" + "b"*32
    turn = dict(session_id=sid, turn_id=tid, owner_id="first")
    script = dict(id=tool["id"], version=tool["version"], name="echo", spec={"inputSchema":{"type":"object"}})
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,request_id,status,created_at) VALUES(?,?,?,'running',?)",
                     (tid, sid, "demo", time.time()))
    signal = asyncio.Event()
    monkeypatch.setattr(vault, "approve", AsyncMock(return_value=None))
    if case in ("slow", "race"):
        monkeypatch.setattr(tool_runtime, "CHAT_WAIT_SECONDS", 0)
    payload = {"total": 3}
    if case == "file":
        payload["_attachments"] = [{"name":"out.txt", "encoding":"base64", "content":"YWJj"}]
    if case == "large":
        payload["details"] = "가"*6000
    enqueue = runtime.enqueue

    async def submit(*args, **kwargs):
        receipt = await enqueue(*args, **kwargs)
        job = await db.one("SELECT * FROM tool_jobs WHERE job_id=?", (receipt["job_id"],))
        assert not job["background"]
        if case == "cancel":
            signal.set()
        elif case == "failure":
            await runtime.finish(job, "failed", error="execution_unknown")
        elif case == "race":
            # Finish after the waiter reads a pending row but before its conditional update.
            read = db.one
            async def finish_during_read(query, params=()):
                row = await read(query, params)
                if query.startswith("SELECT * FROM tool_jobs"):
                    monkeypatch.setattr(db, "one", read)
                    await db.run("UPDATE tool_jobs SET status='completed',finished=?,result=? WHERE job_id=?",
                                 (time.time(), db.key_cipher.encrypt(b'{"total":3}'), job["job_id"]))
                return row
            monkeypatch.setattr(db, "one", finish_during_read)
        elif case != "slow":
            await runtime.finish(job, "completed", payload)
            if case == "revoked":
                async with db.tx():
                    await db.run("UPDATE turns SET cancel_requested=1 WHERE turn_id=?", (tid,))
        return receipt

    monkeypatch.setattr(runtime, "enqueue", submit)
    runtime.loop = asyncio.current_task()
    try:
        ok, raw = await server.gateway.linked_job(turn, signal, script, {"n":3}, "codex")
    finally:
        runtime.loop = None
    result = json.loads(raw)
    job, = await db.all("SELECT * FROM tool_jobs WHERE turn_id=?", (tid,))
    assert job["job_id"] not in runtime.callbacks
    if case in ("cancel", "revoked", "failure"):
        assert not ok and "total" not in raw
        assert bool(job["cancel"]) == (case == "cancel")
    elif case in ("file", "large", "slow"):
        assert ok and result["background"] and result["job_id"] == job["job_id"]
        assert job["background"] and not job["cancel"] and len(raw)<500 and "YWJj" not in raw
        if case == "slow":
            assert result["status"] == "queued"
            await runtime.finish(job, "completed", payload)
        else:
            assert result["status"] == "completed"
        card, = (await server.get(path+"/tool-jobs", headers=KEY)).json()["jobs"]
        assert card["job_id"] == job["job_id"] and card["status"] == "completed"
        if case == "file":
            url = path+"/turns/turn_"+job["job_id"]+"/artifacts/0"
            assert (await server.get(url, headers=KEY)).content == b"abc"
            assert (await server.get(url, headers=OTHER)).status_code == 404
    else:
        assert ok and result == payload
        assert not job["background"] and job["result"] is None
