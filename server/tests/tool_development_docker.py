"""Run with PYTHONPATH=. python tests/tool_development_docker.py, using synthetic owners only."""
import asyncio
import json
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

from app import tool_capabilities, skill_files, tool_history, tool_testing, tool_runtime
from app.runner_controller import Controller, command, IMAGE
from app.tool_controller import Pool
from app.tool_development import Development
from app.store import Store, digest

async def scenario(root):
    scope="test"
    ctl=Controller(root,"test"+uuid.uuid4().hex[:8])
    ctl.allowed={digest(scope)}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    controller=web.AppRunner(app)
    await controller.setup()
    path=str(root/"ctl")
    await web.UnixSite(controller,path).start()
    db=Store(root/"db")
    await db.open()
    rt=db.tool_runtime=tool_runtime.Runtime(db,path)
    await rt.start()
    try:
        async with db.tx():
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at,runner_enabled) VALUES('test',?,'operator',0,1)",(digest(scope),))
            await db.run("INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds) VALUES('sid','test','test','active',1,1,1,3600)")
            await db.run("INSERT INTO runner_channels VALUES('test','general',1)")
            await db.run("INSERT INTO turns(turn_id,session_id,status,request_id,created_at) VALUES('t','sid','running','r',0)")
            await db.run("INSERT INTO tool_development_settings VALUES('test',1,1)")
        async def approved(*args,**kwargs):
            return True
        gateway=SimpleNamespace(db=db,approvals=SimpleNamespace(request=approved))
        flow=Development(gateway,dict(owner_id=scope,session_id="sid",turn_id="t",backend="codex"),asyncio.Event())
        await flow.handle({"action":"search"})
        args={"action":"build","name":"calculator","description":"Return a number","reusable":True,"scope":"library",
              "input_schema":{"type":"object","properties":{"n":{"type":"integer"}},"required":["n"]},
              "output_schema":{"type":"object","properties":{"n":{"type":"integer"}},"required":["n"]},
              "source":"def run(a): return {'n':a['n']}","tests":[{"input":{"n":2},"expected":{"n":2}}]}
        sdk=dict(args,name="sandbox_info",operations=["gateway.runtime"],
                 mocks={"gateway.runtime":{"memory_mib":256}},
                 source="def run(job,operation): return {'n': operation('gateway.runtime')['memory_mib']}",
                 tests=[{"input":{"n":2},"expected":{"n":256}}])
        general_sdk=handle=await flow.handle(sdk)
        value=await flow.handle({"action":"run","tool_id":handle["tool_id"],"version":handle["version"],"arguments":{"n":2}})
        assert value=={"n":256}
        print("service-free approved tool SDK roundtrip passed")
        await flow.handle({"action":"search"})
        state=dict(args,name="state_roundtrip",operations=["gateway.state.put","gateway.state.get"],
                   mocks={"gateway.state.put":{"revision":1},"gateway.state.get":{"value":{"n":2}}},
                   source=("def run(job,operation):\n"
                           " operation('gateway.state.put',key='example',revision=0,value=job['arguments'])\n"
                           " return operation('gateway.state.get',key='example')['value']"))
        saved=await flow.handle(state)
        result=await flow.handle(dict(action="run",tool_id=saved["tool_id"],version=saved["version"],arguments={"n":9}))
        assert result=={"n":9}
        assert (await flow.handle(dict(action="usage",tool_id=saved["tool_id"],version=saved["version"])))["state_bytes"]>0
        print("encrypted SDK state roundtrip passed")
        await flow.handle({"action":"search"})
        first=await flow.handle(args)
        assert first["verified"]
        tid=first["tool_id"]
        assert await flow.handle(dict(action="run",tool_id=tid,version=first["version"],arguments={"n":7}))=={"n":7}
        await flow.handle({"action":"search"})
        second=await flow.handle({"action":"repair","tool_id":tid,"version":first["version"],
                "source":"def run(a): return {'n':a['n'] + 0//a['n']}",
                "tests":[{"input":{"n":1},"expected":{"n":1}}]})
        assert first["version"]!=second["version"]
        job=await rt.enqueue(scope,"sid",tid,second["version"],{"n":0},"req")
        async with asyncio.timeout(70):
            while True:
                async with db.lock:
                    row=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(job["job_id"],))
                if row["finished"]:
                    break
                await asyncio.sleep(.2)
        assert row["error"]=="tool_rollback_ready",row["error"]
        async with db.lock:
            catalog=await skill_files.load(db,scope)
            item=tool_history.target(scope,catalog,tid)
            assert item.version==first["version"]
        async with db.tx():
            await tool_testing.mark(db,scope,item,"user","pending")
        start=pool.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        await asyncio.gather(*(tool_testing.first_use(rt,scope,item) for _ in range(6)))
        assert pool.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]==start+1
        print("isolated build, verified update, exception reproduction, compatible rollback, single-flight validation passed")
        for channel in ("instant","service"):
            async with db.tx():
                await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds,instant)
                    VALUES(?,'test','test','active',1,1,1,3600,?)""",(channel,int(channel=="instant")))
                await db.run("INSERT INTO turns(turn_id,session_id,status,request_id,created_at) VALUES(?,?,'running',?,0)",
                             (channel,channel,channel))
                if channel=="instant":
                    await db.run("INSERT INTO runner_channels VALUES('test','instant',1)")
                else:
                    await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at,ubuntu_runner)
                        VALUES('rid','test','demo','service','test',0,0,1)""")
                    await db.run("INSERT INTO managed_service_profiles(registration_id) VALUES('rid')")
                    await db.run("UPDATE sessions SET managed_service_id='rid' WHERE session_id='service'")
            turn=dict(owner_id=scope,session_id=channel,turn_id=channel,backend="codex",
                      managed_service_id="rid" if channel=="service" else None)
            other=Development(gateway,turn,asyncio.Event())
            discovery=await other.handle({"action":"search"})
            if channel=="instant":
                assert any(t["tool_id"]==general_sdk["tool_id"] and t["linked"] for t in discovery["tools"])
                job=await rt.enqueue(scope,channel,general_sdk["tool_id"],general_sdk["version"],{"n":2},
                    "shared-instant",turn=channel,background=False,
                    operations=tool_capabilities.GeneralOperations(gateway,turn,["gateway.runtime"]))
                assert await rt.wait(job["job_id"],scope,asyncio.Event())=={"n":256}
            else:
                assert all(t["tool_id"]!=general_sdk["tool_id"] for t in discovery["tools"])
            handle=await other.handle(args|{"name":"calculate_"+channel})
            response=await other.handle(dict(action="run",tool_id=handle["tool_id"],version=handle["version"],arguments={"n":9}))
            assert response=={"n":9},response
            if channel=="instant":
                job=await rt.enqueue(scope,"sid",handle["tool_id"],handle["version"],{"n":35},
                                     "shared-general",turn="t",background=False)
                assert await rt.wait(job["job_id"],scope,asyncio.Event())=={"n":35}
                print("General SDK -> Instant and Instant script -> General passed")
        assert not await pool.containers()
        print("same-turn development -> invocation passed for General, Instant and managed service")
    finally:
        await rt.close()
        await controller.cleanup()
        await db.close()

if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        asyncio.run(scenario(Path(tmp)))
