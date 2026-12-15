import asyncio
import json
import time

import pytest

from app import development, key_runner, runner_controller
from app.store import digest
from test_gateway import KEY, OTHER, server, session


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_development_handoff(server, instant):
    created = await server.post("/v1/managed-services", headers=KEY, json={"service_id":"terminal","model":"test"})
    assert created.status_code == 201, created.text
    profile = created.json()
    assert profile["display_name"] == "개발 에이전트" and profile["skill_ids"] == ["terminal"]
    assert profile["instructions"] == development.DEFAULT
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server)
        sid = path.split("/")[-1]
    for message in ["unrelated", "dark mode"]:
        res = await server.post(path+"/chat", headers=KEY,json={"message":message})
        assert res.status_code == 200, res.text
    files = [{"kind":"text","name":"example.py","text":"print(42)"},
             {"kind":"text","name":"ignore.txt","text":"unrelated"}]
    res = await server.post(path+"/chat", headers=KEY,json={"message":"test-developer-plan", "attachments":files})
    assert res.status_code == 200, res.text
    url = path+"/turns/"+res.json()["turn_id"]
    async with asyncio.timeout(10):
        while True:
            row = (await server.get(url, headers=KEY)).json()
            assert "plan" in row, row
            if row["plan"]["phase"] == "done":
                break
            await asyncio.sleep(.05)
    assert row["message"]["content"] == "개발 요약 완료"
    assert row["plan"]["step_statuses"] == ["completed"]
    db = server.gateway.db
    async with db.lock:
        turn = await db.one("SELECT input,output FROM turns WHERE service_task_id IS NOT NULL")
        assert turn["output"] == "개발 에이전트에 전달됨"
        data = json.loads(turn["input"])
        assert data["attachments"] == [dict(files[0],frames=[])] and "unrelated" not in turn["input"]
        assert '"ordinal"' in data["message"] and "녹화" in data["message"]
        assert (await db.one("SELECT project FROM terminal_projects WHERE session_id=?", (sid,)))["project"] == "camera"
        source = dict(turn_id=res.json()["turn_id"], session_id=sid, owner_id="first")
        task = {"request":"build","development_context":{"references":[{"role":"assistant","quote":"응답 dark mode"}]}}
        with pytest.raises(ValueError):
            await development.verify(db, dict(source,owner_id="second"), task)
        with pytest.raises(ValueError):
            await development.verify(db,source,{"request":"x","development_context":{"references":[{"role":"user","quote":"응답 dark mode"}]}})
    if instant:
        await server.delete("/v1/sessions/instant/history",headers=KEY)
        async with db.lock:
            assert not await db.one("SELECT project FROM terminal_projects WHERE session_id=?", (sid,))
            with pytest.raises(ValueError):
                await development.verify(db, source, task)


@pytest.mark.parametrize("ctx", [
    {"project":"../other"}, {"select_project":True}, {"references":[{"role":"system","quote":"hidden"}]},
    {"requirements":["password=private"]}, {"files":["a"]*5}, {"owner_id":"second"},
])
def test_reject_invalid_context(ctx):
    with pytest.raises(ValueError):
        development.validate({"development_context":ctx,"request":"develop"})


@pytest.mark.asyncio
async def test_ram_preferences_and_capacity(server):
    url="/v1/admin/keys"
    form={"purpose":"ram","access":"codex","runner_enabled":True}
    first=(await server.post(url,headers=KEY,json=form)).json()
    second=(await server.post(url,headers=KEY,json=dict(form,runner_ram_gib=4))).json()
    assert first["runner_ram_gib"]==1 and second["runner_ram_gib"]==4
    path = url+"/"+first["owner_id"]
    for invalid in [0,True,"2",3,32]:
        assert (await server.patch(path,headers=KEY,json=dict(form,runner_ram_gib=invalid))).status_code == 422
    assert (await server.patch(path,headers=OTHER,json=dict(form,runner_ram_gib=2))).status_code == 403
    assert (await server.patch(path,headers=KEY,json=dict(form,runner_ram_gib=2))).json()["runner_disk_gib"]==8
    assert (await server.patch(path,headers=KEY,json=form)).json()["runner_ram_gib"]==2
    db = server.gateway.db
    db.runner_capacity=4*2**30
    assert (await server.patch(path,headers=KEY,json=dict(form,runner_ram_gib=8))).status_code==422
    assert (await server.patch(path+"/instructions",headers=KEY,json={"default_instructions":None,"runner_ram_gib":1})).json()["runner_ram_gib"]==1
    assert (await server.get(url,headers=KEY)).json()["data"][0]["runner_ram_gib"]==4


@pytest.mark.asyncio
async def test_controller_resize_and_defer(monkeypatch):
    calls = []
    limit = 2**30
    async def fake(*cmd, **opts):
        nonlocal limit
        calls.append(cmd)
        if cmd[1]=="inspect": return str(limit)
        if cmd[1]=="exec": return str(2**30)
        if cmd[1]=="update": limit=int(cmd[3][:-1])*2**30
    monkeypatch.setattr(runner_controller, "command",fake)
    assert await runner_controller.set_memory("example",2)
    assert not await runner_controller.set_memory("example",1)
    assert await runner_controller.set_memory("example",2)
    assert [cmd for cmd in calls if cmd[1]=="update"]==[("docker","update","--memory","2g","--memory-swap","4g","example")]


@pytest.mark.asyncio
async def test_controller_state_staleness(server,monkeypatch):
    db=server.gateway.db
    monkeypatch.setenv("KEY_RUNNER_CONTROL_SOCKET","/missing")
    assert not key_runner.available(db,"first")
    db.runner_checked=time.monotonic()
    db.runner_states={digest("first"):{"state":"ready","ram_gib":2}}
    assert key_runner.available(db,"first") and not key_runner.available(db,"second")
    assert key_runner.status(db,"first",4)=="pending"
    db.runner_checked-=60
    assert not key_runner.available(db,"first")


@pytest.mark.asyncio
async def test_developer_approval_before_code(server,monkeypatch):
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
    calls=[]
    async def execute(db,owner,channel,args,signal):
        calls.append(channel)
        return {"exit_code":0, "stdout":"SGVsbG8K", "stderr":""}
    async def workflow(_,files,job,operations):
        try:
            return await operations("terminal.run",job["arguments"])
        finally:
            await operations.close()
    monkeypatch.setattr(key_runner,"execute",execute)
    monkeypatch.setattr(key_runner.SkillRunner,"workflow",workflow)
    profile=(await server.post("/v1/managed-services",headers=KEY,json={
        "service_id":"terminal","model":"test","ubuntu_runner":True})).json()
    path=await session(server)
    sent=await server.post(path+"/chat",headers=KEY,json={"message":"test-service:terminal:hello"})
    url="/v1/services/tasks/"+sent.json()["service_forward"]["task_id"]
    async with asyncio.timeout(8):
        while True:
            task=(await server.get(url,headers=KEY)).json()
            if task.get("approvals"):
                break
            await asyncio.sleep(.05)
    assert not calls
    internal=task["approval_turn"]
    assert internal["session_id"]==profile["session_id"]
    route=f'/v1/sessions/{internal["session_id"]}/turns/{internal["turn_id"]}/approvals/{task["approvals"][0]["id"]}'
    assert (await server.post(route,headers=OTHER,json={"decision":"allow"})).status_code==404
    assert (await server.post(route,headers=KEY,json={"decision":"deny"})).status_code==200
    async with asyncio.timeout(8):
        while (await server.get(url,headers=KEY)).json()["status"]=="running":
            await asyncio.sleep(.05)
    assert not calls


@pytest.mark.asyncio
async def test_existing_profile_upgrade(tmp_path):
    from app.store import Store
    db=Store(tmp_path)
    await db.open()
    async with db.tx():
        for owner,title in [("a","터미널"),("b","맞춤 개발팀")]:
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES (?,?,'user',0)",(owner,digest(owner)))
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,name,status,created_at,updated_at,last_used_at,ttl_seconds)
                 VALUES (?,?,'test',?,'active',1,1,1,600)""",(owner,owner,title+" 서비스"))
            await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,instructions,session_id,created_at,updated_at)
                VALUES (?,?,'terminal','test','custom',?,1,1)""",(owner,owner,owner))
            await db.run("INSERT INTO managed_service_profiles(registration_id,display_name,revision) VALUES (?,?,7)",(owner,title))
        await db.run("ALTER TABLE clients DROP COLUMN runner_ram_gib")
        await db.run("PRAGMA user_version=47")
    await db.close()
    await db.open()
    try:
        rows=await db.all("""SELECT s.name,p.display_name,p.revision,m.instructions,c.runner_ram_gib
            FROM managed_services m JOIN managed_service_profiles p USING(registration_id)
            JOIN sessions s ON m.session_id=s.session_id JOIN clients c ON c.owner_id=m.owner_id ORDER BY m.owner_id""")
        assert [r["display_name"] for r in rows]==["개발 에이전트","맞춤 개발팀"]
        for r in rows:
            assert r["name"]==r["display_name"]+" 서비스"
            assert r["revision"]==7 and r["instructions"]=="custom" and r["runner_ram_gib"]==1
    finally:
        await db.close()
