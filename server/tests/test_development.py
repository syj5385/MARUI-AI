import asyncio
import json
import time

import pytest

from app import key_runner, runner_controller
from app.store import digest
from test_gateway import KEY, OTHER, server, session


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
async def test_per_key_tool_memory(server):
    root = "/v1/admin/keys"
    body = {"purpose":"tool memory", "access":"codex"}
    existing = (await server.get(root,headers=KEY)).json()["data"]
    assert existing and all(k["tool_runner_ram_gib"] == 1 for k in existing)
    created = (await server.post(root,headers=KEY,json=body)).json()
    assert created["tool_runner_ram_gib"] == 1
    path = root + "/" + created["owner_id"]
    for invalid in (0, 4, True, 1.5, "2", None):
        assert (await server.patch(path,headers=KEY,json=dict(body,tool_runner_ram_gib=invalid))).status_code == 422
    assert (await server.patch(path,headers=OTHER,json=dict(body,tool_runner_ram_gib=2))).status_code == 403
    for value in (2, 1, 3):
        saved = await server.patch(path,headers=KEY,json=dict(body,tool_runner_ram_gib=value))
        assert saved.json()["tool_runner_ram_gib"] == value
        assert saved.json()["runner_ram_gib"] == 1 and not saved.json()["runner_enabled"]
    assert (await server.patch(path,headers=KEY,json=body)).json()["tool_runner_ram_gib"] == 3
    assert (await server.patch(path+"/instructions",headers=KEY,json={"tool_runner_ram_gib":2,"default_instructions":None})).json()["tool_runner_ram_gib"] == 2
    second = await server.post(root,headers=KEY,json=dict(body,purpose="second",tool_runner_ram_gib=3))
    assert second.json()["tool_runner_ram_gib"] == 3


@pytest.mark.asyncio
async def test_tool_memory_is_fixed_at_admission(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from app import tool_controller as tc
    from aiohttp import web

    async def command(*args, **kwargs):
        return str(12 * 2**30) if "info" in args else ""

    async def wait(jid,state):
        await state["cancel"].wait()

    pool = tc.Pool(SimpleNamespace(namespace="test",root=tmp_path),command,"test")
    monkeypatch.setattr(pool,"supervise",wait)
    a,b = "a"*64,"b"*64
    async def reserve(key, seq, **options):
        async def body():
            return dict(scope=key,payload_hash="c"*64,timeout=30,wheels=[],**options)
        req = SimpleNamespace(match_info={"jid":str(seq)*32}, json=body)
        await pool.submit(req)
        return pool.active[req.match_info["jid"]]

    try:
        await pool.reconcile({a:{"tool_ram_gib":3}, b:{}})
        with pytest.raises(web.HTTPBadRequest):
            await reserve(a,4,tool_ram_gib=3)
        first = await reserve(a,1,network="direct")
        await pool.reconcile({a:{"tool_ram_gib":2}, b:{}})
        second = await reserve(a,2)
        third = await reserve(b,3)
        for job, ram in [(first,3),(second,2),(third,1)]:
            assert not job["cancel"].is_set()
            profile = job["profile"]
            assert profile.memory == ram * 2**30
            cmd = tc.limits("job","test",profile,direct=job["direct"])
            assert cmd[cmd.index("--memory")+1] == cmd[cmd.index("--memory-swap")+1] == str(ram*2**30)
            assert cmd[cmd.index("--network")+1] == ("test-tool-egress" if job is first else "none")
        assert tc.free_slot("t",set(),{"t0":first["profile"]},second["profile"],
                            memory=4*2**30, available=4*2**30, disk=2**30) is None
    finally:
        await pool.close(None)
