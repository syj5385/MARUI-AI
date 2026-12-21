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
async def test_js_job(server,tmp_path,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    ctl=Controller(tmp_path,"policy"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,"llm-gateway-tool-runtime:dev51")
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
            await db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
            ops=["gateway.network","gateway.runtime","gateway.file.write","gateway.state.put","gateway.sqlite.create"]
            code="""export async function run(job,operation) {
              if ((await operation('gateway.network')).live && !(await operation('gateway.runtime')).network) throw Error();
              if ((await operation('gateway.network')).live && job.arguments.n===2) {
                  await operation("gateway.file.write",{path:"test.txt",text:"example"});
                  const db=await operation("gateway.sqlite.create",{name:"notreal"});
                  const state=await operation("gateway.state.put",{key:"probe",revision:0,value:{a:1}});
                  if (!db.created || state.revision!==1)throw Error();
              }
              return {sum:job.arguments.n+2}
            }"""
            candidate=ARGS|{"scope":"turn","language":"javascript","operations":ops,"mocks":{op:{"live":False} for op in ops},"source":code}
            h=await flow.handle(candidate)
            task=asyncio.create_task(flow.handle({"action":"verify_live","tool_id":h["tool_id"],"version":h["version"]}))
            card=await wait_card(flow)
            assert (await decide(server,flow,card,"tool_auto")).is_success
            assert (await asyncio.wait_for(task,45))["status"]=="environment_verified"
            assert not await db.one("SELECT * FROM tool_records")
            assert not (db.general_context.scope("first")/"tool_databases"/"notreal.sqlite3").exists()
            assert await flow.handle({"action":"run","tool_id":h["tool_id"],"version":h["version"],"arguments":{"n":3}})=={"sum":5}
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            networks=await command("docker","network","ls","--filter","label=local.marui.key-runner="+ctl.namespace,"--format","{{.Name}}")
            if ctl.namespace+"-tool-egress" in networks.splitlines():
                await command("docker","network","rm",ctl.namespace+"-tool-egress")

