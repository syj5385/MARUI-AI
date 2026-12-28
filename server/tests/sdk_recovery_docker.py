"""Opt-in smoke test of chat SDK jobs. Only local fixtures are used."""
import asyncio
import tempfile
import uuid
import pytest
from aiohttp import web
from app.runner_controller import Controller, command
from app.store import digest
from app.tool_controller import Pool
from app.tool_runtime import Runtime
from test_gateway import server
from test_tool_development import context, ARGS

@pytest.mark.asyncio
@pytest.mark.parametrize("mode,scope",[("python","session"),("javascript","library"),("deny","session"),("functional","session")])
async def test_sdk_recovery(server,tmp_path,monkeypatch,mode,scope):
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
            from app import tool_development as dev, tool_history, skill_files, job_operations
            from app.sheets_mcp_client import SheetsMcpError
            from app import tool_data
            await flow.handle({"action":"search"})
            writes=[]
            initial=tool_data.apply
            async def counted(*a):
                writes.append(a[-2])
                return await initial(*a)
            monkeypatch.setattr(tool_data,"apply",counted)
            op="gateway.state.put"
            if mode=="deny":
                op="gateway.confirm"
                async def denied(*a):
                    writes.append("denied")
                    return {"approved":False}
                monkeypatch.setattr(job_operations,"dispatch",denied)
            code="""def run(job,operation):
    n=job["arguments"]["n"]
    operation("OP",key="fixture",revision=0,value={"n":n})
    if n!=2: raise ValueError("test")
    return {"sum":n+2}
""".replace("OP",op)
            fixed=code.replace('if n!=2: raise ValueError("test")','')
            if mode=="javascript":
                code="""async function run(job,operation) {
                    const n=job.arguments.n;
                    await operation('gateway.state.put',{key:'fixture',revision:0,value:{n}});
                    if(n!==2)throw Error();
                    return {sum:n+2};
                }"""
                fixed=code.replace('if(n!==2)throw Error();','')
            calls=[]
            async def model(g,t,text,**kw):
                assert "913554" not in text
                calls.append(text)
                return fixed
            monkeypatch.setattr(dev.auxiliary,"auxiliary",model)
            args=dict(ARGS,scope=scope,operations=[op],source=code,language="javascript" if mode=="javascript" else "python",
                      mocks={op:{"revision":1}})
            if mode=="functional":
                args.update(source=code.replace('raise ValueError("test")','return {"ok":False,"reason":"incompatible"}').replace('return {"sum":n+2}', 'return {"ok":True}'),
                    output_schema={"type":"object","required":["ok"],"properties":{"ok":{"type":"boolean"},"reason":{"type":"string"}}},
                    tests=[{"input":{"n":2},"expected":{"ok":True}}])
            h=await flow.handle(args)
            run=dict(action="run",tool_id=h["tool_id"],version=h["version"],arguments={"n":913554})
            if mode=="functional":
                import json
                from test_tool_publication import dispatch
                d=await dispatch(flow,"general")
                async def invoke(name,args):return await flow.call(args)
                ok,raw=await asyncio.wait_for(d.call("tool_develop",run,invoke),35)
                data=json.loads(raw)
                assert ok and data["ok"] is False and data["reason"]=="incompatible"
                review=data["_gateway_review"]
                assert review["test_coverage"]["suites"]["baseline"]["operations"]=={op:[0]}
                assert not review["replayed"] and "913554" not in raw
                assert not calls and writes==[op] and len(await db.all("SELECT * FROM skill_negative_results"))==1
                return
            ok,raw=await asyncio.wait_for(flow.call(run),35)
            assert not ok,raw
            if mode=="deny":
                assert "script_exception" in raw and not calls and writes==["denied"],raw
            else:
                assert "tool_sdk_repair_ready" in raw,(raw,calls,await db.all("select status,error from tool_jobs"))
                assert writes==[op] and len(calls)==1
                current=(tool_history.target("first",await skill_files.load(db,"first"),h["tool_id"]) if scope=="library"
                         else (await flow._stored_scripts("general"))[0])
                assert current.version!=h["version"] and current.entry["operations"]==[op]
                with pytest.raises(SheetsMcpError,match="tool_sdk_repair_ready"):
                    await runtime.enqueue("first",flow.turn["session_id"],h["tool_id"],current.version,
                        {"n":913554},"retry",turn="turn_demo",operations=object())
                assert len(await db.all("select job_id from tool_jobs"))==1
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            networks=await command("docker","network","ls","--filter","label=local.marui.key-runner="+ctl.namespace,"--format","{{.Name}}")
            if ctl.namespace+"-tool-egress" in networks.splitlines():
                await command("docker","network","rm",ctl.namespace+"-tool-egress")

