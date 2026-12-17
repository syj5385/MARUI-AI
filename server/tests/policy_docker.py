"""Opt-in smoke test of chat SDK jobs. Only local fixtures are used."""
import asyncio
import tempfile
import uuid
import pytest
from aiohttp import web
from app.runner_controller import Controller, command, IMAGE
from app.store import digest
from app.tool_controller import Pool
from app.tool_runtime import Runtime
from test_gateway import server
from test_tool_development import context, ARGS
from test_execution_approval import wait_card, decide

@pytest.mark.asyncio
async def test_live_sdk_mix(server,tmp_path,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    ctl=Controller(tmp_path,"policy"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application(client_max_size=0)
    pool.register(app)
    controller=web.AppRunner(app)
    await controller.setup()
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        path=folder+"/controller.sock"
        await web.UnixSite(controller,path).start()
        runtime=Runtime(db,path)
        runtime.gateway=server.gateway
        monkeypatch.setattr(db,"tool_runtime",runtime)
        await runtime.start()
        try:
            await flow.handle({"action":"search"})
            ops=["gateway.network","gateway.runtime","gateway.state.put","gateway.sqlite.create","gateway.sqlite.execute"]
            code="""def run(job,operation):
    if operation('gateway.network')['live']:
        import subprocess
        assert subprocess.check_output(['/bin/sh','-c','echo hello'],stdin=subprocess.DEVNULL).strip()==b'hello'
        assert operation('gateway.runtime')['network']
        operation('gateway.sqlite.create', name='weather')
        value=operation('gateway.sqlite.execute',name='weather',sql='select 2')['rows'][0][0]
        operation('gateway.state.put',key='fixture',scope='key',revision=0,value={'data':'x'*550000})
        return {'sum':job['arguments']['n']+value}
    return {'sum':job['arguments']['n']+2}"""
            candidate=ARGS|{"scope":"turn","operations":ops,"mocks":{op:{"live":False} for op in ops},"source":code}
            h=await flow.handle(candidate)
            task=asyncio.create_task(flow.handle({"action":"run","tool_id":h["tool_id"],"version":h["version"],"arguments":{"n":3}}))
            card=await wait_card(flow)
            assert (await decide(server,flow,card,"tool_auto")).is_success
            assert await asyncio.wait_for(task,45)=={"sum":5}
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            networks=await command("docker","network","ls","--filter","label=local.marui.key-runner="+ctl.namespace,"--format","{{.Name}}")
            if ctl.namespace+"-tool-egress" in networks.splitlines():
                await command("docker","network","rm",ctl.namespace+"-tool-egress")

@pytest.mark.asyncio
async def test_five_simultaneous_live_slots(tmp_path):
    from app.tool_controller import CAP,canonical,checksum
    from aiohttp.test_utils import TestClient,TestServer
    ctl=Controller(tmp_path,"slots"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("fixture")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application(client_max_size=0)
    pool.register(app)
    paths=["/jobs/"+uuid.uuid4().hex for i in range(CAP)]
    src="import socket\ndef run(args): return {'lan': any(name!='lo' for _,name in socket.if_nameindex())}"
    payload={"files":[{"path":"demo.py","source":src}],"bridge":False,"input":{}}
    spec={"scope":digest("fixture"),"wheels":[],"timeout":60,"network":"direct","payload_hash":checksum(canonical(payload))}
    try:
        async with TestClient(TestServer(app)) as client:
            async def wait(path,status):
                async with asyncio.timeout(35):
                    while True:
                        row=await (await client.get(path)).json()
                        if row["status"]==status:return row
                        assert row["status"] not in ("failed","timeout","cancelled"),row
                        await asyncio.sleep(.1)
            for path in paths:
                assert (await client.put(path,json=spec)).status==200
            await asyncio.gather(*(wait(path,"ready") for path in paths))
            assert len(await pool.containers())==CAP
            for path in paths:
                assert (await client.post(path+"/send",json={"sequence":0,"value":payload})).status==200
            results=await asyncio.gather(*(wait(path,"completed") for path in paths))
            assert all(x["data"]["lan"] for x in results)
    finally:
        names=await command("docker","network","ls","--filter","label=local.marui.key-runner="+ctl.namespace,"--format","{{.Name}}")
        if ctl.namespace+"-tool-egress" in names.splitlines():
            await command("docker","network","rm",ctl.namespace+"-tool-egress")
