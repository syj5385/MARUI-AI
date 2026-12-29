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
