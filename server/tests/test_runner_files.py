import asyncio
import base64
import io
import shlex
import sys
import zipfile

import pytest

from app import key_runner
from test_gateway import KEY,OTHER,server,session

PATH="/v1/settings/general/runner/"


async def setup(server,tmp_path,monkeypatch):
    db=server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=1,runner_file_access=1 WHERE owner_id='first'")
        await db.run("INSERT INTO runner_channels VALUES('first','general',1)")
    root=tmp_path/"work"
    root.mkdir()
    monkeypatch.setattr(key_runner,"available",lambda *_:True)

    async def local(owner,command,**kw):
        assert owner=="first"
        src=shlex.split(command)[3].replace("/workspace",str(root))
        if sys.platform=="darwin":
            # Mirror a Linux guest without a protection attribute on the temporary files.
            src=src.replace("SDK=False","SDK=False\nif not hasattr(os, 'getxattr'):\n    def noattr(*args): raise OSError(errno.ENODATA, 'no attribute')\n    os.getxattr=noattr")
        return await asyncio.create_subprocess_exec(sys.executable,"-IB","-c",src,
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,**kw)
    monkeypatch.setattr(key_runner,"ssh_process",local)

    async def call(action,status=200,headers=KEY,**body):
        response=await server.post(PATH+("upload" if action=="upload" else "files"),headers=headers,
                                   json=dict(action=action,channel="general",**body))
        assert response.status_code==status,response.text[:350]
        return response.json()

    async def listing(path="",trash=False):
        r=await server.get(PATH+"files",headers=KEY,params=dict(channel="general",path=path,trash=trash))
        assert r.status_code==200,r.text
        return {i["name"]:{k:i[k] for k in ("path","token","trash") if k in i} for i in r.json()["files"]}
    return root,call,listing


@pytest.mark.asyncio
async def test_runner_roundtrip(server,tmp_path,monkeypatch):
    root,call,listing=await setup(server,tmp_path,monkeypatch)
    await call("mkdir",target="projects")
    await call("upload",target="projects/한 글.txt",content="aGk=")
    await call("upload",409,target="projects/한 글.txt",content="eA==")
    item=(await listing("projects"))["한 글.txt"]
    await call("edit",item=item,content="수정")
    await call("edit",409,item=item,content="lost")
    item=(await listing("projects"))["한 글.txt"]
    assert (await call("read",item=item,session=(await session(server)).split("/")[-1]))["content"]==base64.b64encode("수정".encode()).decode()
    await call("read",403,item=item,session="wrong")
    await call("copy",item=item,target="copy")
    await call("zip",target="bundle.zip",items=[item,(await listing())["copy"]])
    await call("unzip",target="unpack",item=(await listing())["bundle.zip"])
    assert (root/"unpack/copy").read_text()=="수정"
    project=(await listing())["projects"]
    info=await call("inspect",item=project)
    assert info["project"] and info["files"]==1
    (root/"projects/한 글.txt").write_text("a")
    await call("trash",409,item=project,tree=info["tree"])
    async def apply(op,it,code=200,**kw):
        await call(op,code,item=it,tree=(await call("inspect",item=it))["tree"],**kw)
    await apply("trash",project)
    assert not (root/"projects").exists()
    trash=(await listing(trash=True))["projects"]
    await call("mkdir",target="projects")
    await apply("restore",trash,409,target="projects")
    await apply("restore",trash,target="other")
    await apply("move",(await listing())["other"],target="renamed")
    await apply("trash",(await listing())["renamed"])
    trash=(await listing(trash=True))["renamed"]
    await apply("purge",trash,409)
    await apply("purge",trash,confirm="permanent")
    assert not await listing(trash=True)


@pytest.mark.asyncio
async def test_runner_boundaries(server,tmp_path,monkeypatch):
    root,call,listing=await setup(server,tmp_path,monkeypatch)
    (root/"link").symlink_to(tmp_path)
    for dest in ("../outside","link/outside","/outside",".marui-trash/test"):
        await call("mkdir",409,target=dest)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w") as z:
        z.writestr("ok",b"abc")
        z.writestr("../outside",b"def")
    (root/"bad.zip").write_bytes(stream.getvalue())
    item=(await listing())["bad.zip"]
    await call("unzip",409,item=item,target="failed")
    assert not (root/"failed").exists() and not (root/"outside").exists()
    assert not list(root.glob(".marui-stage-*"))
    db=server.gateway.db
    url=(await call("download",item=item))["url"]
    assert (await server.get(url,headers=OTHER)).status_code==404
    assert (await server.get(url,headers=KEY)).content==stream.getvalue()
    assert (await server.get(url,headers=KEY)).status_code==404
    url=(await call("download",item=item))["url"]
    async with db.tx():
        await db.run("UPDATE clients SET role='client',runner_file_access=0 WHERE owner_id='first'")
    assert (await server.get(url,headers=KEY)).status_code==403
    await call("read",403,item=item)
    await call("trash",403,item=item)


@pytest.mark.asyncio
async def test_upgrade_existing_runner_clients(tmp_path):
    from app.store import Store
    db=Store(tmp_path/"store")
    await db.open()
    try:
        await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES('existing','test','user',0)")
        await db.run("ALTER TABLE clients DROP COLUMN runner_file_access")
    finally:
        await db.close()
    await db.open()
    try:
        assert (await db.one("SELECT runner_file_access FROM clients WHERE owner_id='existing'"))["runner_file_access"]==0
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_runner_input_snapshot_and_revoke(server,tmp_path,monkeypatch):
    from test_tool_execution import setup as tool_setup,save
    from app.sheets_mcp_client import SheetsMcpError
    root,call,listing=await setup(server,tmp_path,monkeypatch)
    path,tool,cfg=await tool_setup(server)
    assert (await save(server,cfg,{tool["id"]:{"links":["general"]}})).is_success
    db=server.gateway.db
    runtime=db.tool_runtime
    runtime.loop=asyncio.current_task()
    try:
        (root/"input.txt").write_text("demo")
        item=(await listing())["input.txt"]
        body={"tool_id":tool["id"],"version":tool["version"],"arguments":{"n":2},
              "request_id":"runner_demo_1","runner_input":{"item":item,"field":"text"}}
        result=await server.post(path+"/tool-jobs",headers=KEY,json=body)
        assert result.status_code in (200,202),result.text
        job=await db.one("SELECT * FROM tool_jobs")
        assert b"demo" in db.key_cipher.decrypt(job["payload"])
        (root/"input.txt").write_text("changed")
        assert (await server.post(path+"/tool-jobs",headers=KEY,json=body|{"request_id":"runner_demo_2"})).status_code==409
        async with db.tx():
            await db.run("UPDATE clients SET role='user',runner_file_access=0 WHERE owner_id='first'")
            with pytest.raises(SheetsMcpError,match="runner_file_access_required"):
                await runtime.check(job)
    finally:
        runtime.loop=None


@pytest.mark.asyncio
async def test_runner_storage_is_key_bound_and_does_not_list(server, tmp_path, monkeypatch):
    import os
    root, call, listing = await setup(server, tmp_path, monkeypatch)
    db = server.gateway.db
    async with db.tx():
        await db.run("UPDATE clients SET role='user',runner_file_access=0 WHERE owner_id='first'")
    assert (await server.get(PATH+"storage", headers=OTHER)).json()["capacity"] is None
    result = (await server.get(PATH+"storage", headers=KEY)).json()
    assert result["channels"] == {"general": True, "instant": False}
    disk = result["capacity"]
    stats = os.statvfs(root)
    assert set(disk) == {"total", "free", "used"}
    assert disk["total"] == stats.f_blocks * stats.f_frsize
    assert 0 <= disk["used"] + disk["free"] <= disk["total"]
    await call("usage", 403)
    async with db.tx():
        await db.run("UPDATE runner_channels SET channel='instant' WHERE owner_id='first'")
    assert (await server.get(PATH+"storage", headers=KEY)).json()["capacity"]["total"] == disk["total"]
    monkeypatch.setattr(key_runner, "available", lambda *_: False)
    assert (await server.get(PATH+"storage", headers=KEY)).status_code == 409


@pytest.mark.asyncio
async def test_execution_status_shared_slots_private_queue(server, monkeypatch):
    import time
    from test_tool_execution import setup as tool_setup, save
    path, tool, cfg = await tool_setup(server)
    assert (await save(server, cfg, {tool["id"]: {"links": ["general"]}})).is_success
    db = server.gateway.db
    runtime = db.tool_runtime
    caps = dict(protocol=1, max_jobs=5, occupied=dict(network=2, offline=1), image="private")

    async def api(method, route):
        assert (method, route) == ("GET", "/capabilities")
        return caps

    with monkeypatch.context() as patch:
        patch.setattr(runtime, "loop", asyncio.current_task())
        body = {"tool_id": tool["id"], "version": tool["version"], "arguments": {"n": 2}, "request_id": "test_queue_status"}
        assert (await server.post(path+"/tool-jobs", headers=KEY, json=body)).is_success
        patch.setattr(runtime, "api", api)
        async with db.tx():
            await db.run("UPDATE tool_jobs SET created=? WHERE owner_id='first'", (time.time()-45,))
        async def status(headers):
            return (await server.get(PATH+"execution", headers=headers)).json()
        first = await status(KEY)
        assert first["waiting"] == 1 and first["oldest_seconds"] >= 45
        assert await status(OTHER) == dict(slots=5, occupied=3, waiting=0, oldest_seconds=None)
        async with db.tx():
            await db.run("UPDATE tool_jobs SET cancel=1 WHERE owner_id='first'")
        assert await status(KEY) == await status(OTHER)
        caps["occupied"]["offline"] = 4
        assert (await server.get(PATH+"execution", headers=KEY)).status_code == 409
        del caps["occupied"]
        assert (await server.get(PATH+"execution", headers=KEY)).status_code == 409
