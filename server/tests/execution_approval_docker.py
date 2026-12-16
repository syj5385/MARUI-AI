"""Opt-in test using a temporary owner, disposable Docker jobs and no network or model."""
import asyncio
import tempfile
import uuid
import pytest
from aiohttp import web
from app.runner_controller import Controller, command, IMAGE
from app.store import digest
from app.tool_controller import Pool
from app.tool_runtime import Runtime
from test_gateway import server, KEY
from test_tool_development import context, ARGS
from test_execution_approval import BASE, run, wait_card, decide


@pytest.mark.asyncio
async def test_14_isolated_cases_per_mode(server,tmp_path,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    ctl=Controller(tmp_path,"policy"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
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
            handle=await flow.handle(ARGS|{"name":"boundary_fixture","reusable":False})
            assert handle["scope"]=="turn"
            for mode,expected in (("auto",0),("ask",1)):
                assert (await server.put(BASE,headers=KEY,json={"mode":mode})).is_success
                for n in range(14):
                    task=asyncio.create_task(run(flow,handle,n))
                    if mode=="ask" and not n:
                        card=await wait_card(flow)
                        assert (await decide(server,flow,card,"tool_turn")).is_success
                    assert await asyncio.wait_for(task,15)=={"sum":n+2}
                assert len(await db.all("SELECT * FROM events WHERE event_type='approval.requested'"))==expected
                print(mode, "14 correct results, approval prompts",expected,flush=True)
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
