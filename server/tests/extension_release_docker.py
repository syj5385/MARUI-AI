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
@pytest.mark.parametrize("case",["install","direct"])
async def test_adapter_docker(server,tmp_path,monkeypatch,case):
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
            rid,_=await prepare(server,monkeypatch,case,docker=True)
            await deploy.deploy(server.gateway,rid)
            row=await flow.get(db,rid)
            assert row["state"]=="resuming",row["state"]
            await approve_install(server,rid,"install")
            async with db.lock:
                receipt=await db.one("SELECT * FROM tool_extension_installs WHERE request_id=?",(rid,))
                script=tool_history.target("first",await skill_files.load(db,"first"),receipt["tool_id"])
            payload=tool_runtime.job_payload({"bridge":True},script,{"n":21})
            assert "gateway.example" in payload["sdk"]
            if case=="direct":
                async def unexpected_bridge(*args):
                    raise AssertionError("direct adapter used relay")
                job=await runtime.enqueue("first",row["session_id"],script.tool_id,script.version,{"n":21},
                    "test-live",turn=row["card_turn"],background=False,operations=unexpected_bridge)
                assert await asyncio.wait_for(runtime.wait(job["job_id"],"first",asyncio.Event()),30)=={"sum":23}
                await deploy.restore(db,rid,row["release"])
                return
            value=await tool_testing.isolated(runtime,"first",payload,[])
            assert value=={"sum":23},value
            # Exercise the offline direct fixture with a real worker. Changing the second
            # request must fail before an installation is offered, with no live bridge.
            import copy
            probe=copy.deepcopy(script)
            probe.entry["input_schema"]={"type":"object"}
            adapter=dict(transport="direct",source=(
                "def adapt(arguments,exchange): return exchange({'label':arguments['name']})"),
                tests=[dict(arguments={"name":str(n),"connection":"fixture"},request={"label":str(n)},
                    response={"sum":n},expected={"sum":n}) for n in (3,4)])
            with monkeypatch.context() as scoped:
                scoped.setitem(deploy.caps.ADAPTERS,"gateway.example",adapter)
                check=tool_testing.adapter_examples
                assert await check(runtime,"first",probe,"gateway.example",adapter) is None
                adapter["tests"][1]["request"]={"label":"wrong"}
                assert await check(runtime,"first",probe,"gateway.example",adapter)==(1,"execution")
                assert adapter["transport"]=="direct"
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
            network=ctl.namespace+"-tool-egress"
            if case=="direct" and network in (await command("docker","network","ls","--format","{{.Name}}")).splitlines():
                await command("docker","network","rm",network)
