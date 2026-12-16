"""Opt-in Docker integration for an isolated synthetic owner. No real device or external request."""
import asyncio
import uuid

import pytest
from aiohttp import web
from app.runner_controller import Controller,command,IMAGE
from app.store import digest
from app.tool_controller import Pool
from app import extension_deploy as deploy,extension_flow as flow, tool_runtime, tool_testing, tool_history,skill_files
from test_gateway import server
from test_extension_deploy import prepare,approve_install

@pytest.mark.asyncio
async def test_adapter_docker(server,tmp_path,monkeypatch):
    root=tmp_path/"controller"
    root.mkdir()
    ctl=Controller(root,"tmp"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    controller=web.AppRunner(app)
    await controller.setup()
    import tempfile
    with tempfile.TemporaryDirectory(dir="/tmp") as sockets:
        path=sockets+"/controller.sock"
        await web.UnixSite(controller,path).start()
        db=server.gateway.db
        runtime=tool_runtime.Runtime(db,path)
        runtime.gateway=server.gateway
        monkeypatch.setattr(db,"tool_runtime",runtime)
        await runtime.start()
        try:
            rid,_=await prepare(server,monkeypatch,"install",docker=True)
            await deploy.deploy(server.gateway,rid)
            row=await flow.get(db,rid)
            assert row["state"]=="resuming",row["state"]
            await approve_install(server,rid,"install")
            async with db.lock:
                receipt=await db.one("SELECT * FROM tool_extension_installs WHERE request_id=?",(rid,))
                script=tool_history.target("first",await skill_files.load(db,"first"),receipt["tool_id"])
            payload=tool_runtime.job_payload({"bridge":True},script,{"n":21})
            assert "gateway.example" in payload["sdk"]
            value=await tool_testing.isolated(runtime,"first",payload,[])
            assert value=={"sum":23},value
            deploy.unpublish("gateway.example")
            await deploy.recover(server.gateway)
            assert "gateway.example" in deploy.caps.ADAPTERS
            await deploy.restore(db,rid,row["release"])
            assert not (await runtime.api("GET","/sdk"))["active"]
            assert not pool.active and not await pool.containers()
        finally:
            deploy.unpublish("gateway.example")
            await runtime.close()
            await controller.cleanup()
