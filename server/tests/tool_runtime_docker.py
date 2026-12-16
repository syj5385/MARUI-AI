"""Opt-in Docker integration checks. Run PYTHONPATH=. python tests/tool_runtime_docker.py."""
import asyncio
import io
import json
import tempfile
import uuid
import zipfile
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from app import tool_runtime, tool_history, skill_files, tool_policy, key_runner, service_tools
from app.runner_controller import Controller, command, IMAGE
from app.store import Store, digest
from app.tool_controller import Pool, canonical, checksum, FINISHED, limits


async def controller(root):
    ctl=Controller(root,"test"+uuid.uuid4().hex[:8])
    scope="b"*64
    ctl.allowed={scope}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    async with TestClient(TestServer(app)) as c:
        async def submit(i,code="import time,os\ndef run(a):\n time.sleep(1)\n return {'uid':os.getuid(),'ok':a}",timeout=15):
            p=dict(files=[dict(path="scripts/t.py",source=code)],input={"x":i},bridge=False)
            spec=dict(scope=scope,payload_hash=checksum(canonical(p)),wheels=[],timeout=timeout)
            path="/jobs/"+uuid.uuid4().hex
            r=await c.put(path,json=spec)
            return path,p,r.status,spec
        async def wait(path,status):
            async with asyncio.timeout(55):
                while True:
                    row=await (await c.get(path)).json()
                    if row["status"] in status:return row
                    assert row["status"] not in FINISHED,row
                    await asyncio.sleep(.1)
        async def launch(job):
            path,p,*_=job
            await wait(path,{"ready"})
            r=await c.post(path+"/send",json={"sequence":0,"value":p})
            assert r.status==200
        early=await submit(0)
        await c.post(early[0]+"/cancel")
        await wait(early[0],{"cancelled"})
        assert not await pool.containers()
        group=await asyncio.gather(*(submit(i) for i in range(6)))
        accepted=[j for j in group if j[2]==200]
        assert len(accepted)==4 and sum(j[2]==429 for j in group)==2,group
        await asyncio.gather(*(wait(j[0],{"ready"}) for j in accepted))
        print("ready",len(await pool.containers()),"fifth offline 429",flush=True)
        assert len(await pool.containers())==4
        path="/jobs/"+uuid.uuid4().hex
        payload=dict(bridge=True,files=[dict(path="net.py",source="""import socket
def run(job,op):
    try: socket.socket()
    except PermissionError: return op('gateway.http',connection='test')
    return {'unsafe':True}""")],input={})
        spec=dict(scope=scope,payload_hash=checksum(canonical(payload)),wheels=[],timeout=20,network=True)
        assert (await c.put(path,json=spec)).status==200
        assert (await c.put("/jobs/"+uuid.uuid4().hex,json=spec)).status==429
        await launch((path,payload))
        async with asyncio.timeout(12):
            while not (row:=(await (await c.get(path)).json())).get("operation"):
                assert row["status"] not in FINISHED,row
                await asyncio.sleep(.1)
        assert len(await pool.containers())==4
        other="/jobs/"+uuid.uuid4().hex
        assert (await c.put(other,json=spec)).status==200
        await wait(other,{"ready"})
        assert len(await pool.containers())==5
        assert (await c.post(path+"/resume",json={"sequence":1})).status==429
        await c.post(other+"/cancel")
        await wait(other,{"cancelled"})
        assert (await c.post(path+"/resume",json={"sequence":1})).status==200
        assert len(await pool.containers())==5
        bad=dict(sequence=1,target=dict(url="https://127.0.0.1/",method="GET",fields="[]"))
        assert (await (await c.post(path+"/exchange",json=bad)).json())=={"error":"http_result_unknown"}
        assert (await c.post(path+"/exchange",json=bad)).status==409
        await c.post(path+"/cancel")
        await wait(path,{"cancelled"})
        print("4 offline + 1 network, second relay queued, raw socket blocked, duplicate blocked",flush=True)
        j=accepted.pop()
        assert (await c.put(j[0],json=j[3])).status==200
        assert (await c.put(j[0],json=j[3]|{"timeout":3})).status==409
        await c.post(j[0]+"/cancel")
        await wait(j[0],{"cancelled"})
        await asyncio.gather(*(launch(j) for j in accepted))
        for j in accepted:
            data=await wait(j[0],{"completed"})
            assert data["data"]=={"uid":65534,"ok":j[1]["input"]}
            await c.post(j[0]+"/ack")
        j=await submit(7,"import time\ndef run(a):\n time.sleep(8)\n return {}",1)
        await launch(j)
        await wait(j[0],{"timeout"})
        assert not await pool.containers()
        print("execution, idempotence, timeout, cancellation and cleanup OK")


async def gateway(root):
    ctl=Controller(root,"test"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("alpha"),digest("beta")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    server=web.AppRunner(app)
    await server.setup()
    path=str(root/"ctl")
    await web.UnixSite(server,path).start()
    db=Store(root/"db")
    await db.open()
    rt=tool_runtime.Runtime(db,path)
    await rt.start()
    try:
        skills=[{"id":"demo","name":"Demo","content":"demo","files":[{"path":"scripts.json","content":json.dumps({"demo":{"path":"scripts/demo.py","input_schema":{"type":"object"}}})},{"path":"scripts/demo.py","content":"import time,os\ndef run(a):\n time.sleep(3)\n return {'n':a['n']*2,'uid':os.getuid()}"}]}]
        async with db.tx():
            for k in ("alpha","beta"):
                await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at,runner_enabled) VALUES(?,?,'operator',0,1)",(k,digest(k)))
                await db.run("INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds) VALUES(?,?,'test','active',1,1,1,3600)",(k,k))
                await db.run("INSERT INTO runner_channels VALUES(?,'general',1)",(k,))
                await skill_files.save(db,k,1,skills)
                item=next(tool_history.scripts(k,skills))
                await db.run("INSERT INTO tool_rules VALUES(?,1,?)",(k,json.dumps({item.tool_id:{"links":["general"]}})))
        ids=[]
        for i in range(6):
            k="alpha" if i%2 else "beta"
            item=next(tool_history.scripts(k,skills))
            job=await rt.enqueue(k,k,item.tool_id,item.version,{"n":i},str(i))
            ids.append(job["job_id"])
        async with asyncio.timeout(65):
            peak=0
            restarted=False
            while True:
                async with db.lock:
                    rows=await db.all("SELECT * FROM tool_jobs ORDER BY created")
                states=[r["status"] for r in rows]
                n=len(await pool.containers())
                peak=max(peak,n)
                assert n<=4
                if not restarted and n==4 and "running" in states:
                    await rt.close()
                    rt=tool_runtime.Runtime(db,path)
                    await rt.start()
                    restarted=True
                if all(r["finished"] for r in rows):break
                await asyncio.sleep(.3)
            print("peak",peak,states,[r["error"] for r in rows],flush=True)
            assert restarted and peak==4 and all(s=="completed" for s in states)
            assert all(json.loads(db.key_cipher.decrypt(r["result"]))=={"uid":65534,"n":i*2} for i,r in enumerate(rows))
            assert not await pool.containers()
            print("two keys, six queued, results verified; containers removed")
    finally:
        await rt.close()
        await server.cleanup()
        await db.close()


async def environment(root):
    ctl=Controller(root,"test"+uuid.uuid4().hex[:8])
    scope="e"*64
    ctl.allowed={scope}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    src=io.BytesIO()
    with zipfile.ZipFile(src,"w") as z:z.writestr("demo_env.py","number=45")
    sha=checksum(src.getvalue())
    (root/"approved-wheels").mkdir()
    (root/"approved-wheels"/(sha+".whl")).write_bytes(src.getvalue())
    async with TestClient(TestServer(app)) as c:
        async def job():
            code="import demo_env\ndef run(job, operation):\n return {'answer':demo_env.number+operation('state.get',key='test')['x']}"
            p=dict(files=[dict(path="scripts/t.py",source=code)],input={},bridge=True)
            spec=dict(scope=scope,payload_hash=checksum(canonical(p)),wheels=[sha],timeout=20)
            path="/jobs/"+uuid.uuid4().hex
            r=await c.put(path,json=spec)
            assert r.status==200
            sequence=-1
            async with asyncio.timeout(65):
                while True:
                    row=await (await c.get(path)).json()
                    if row["status"]=="completed":break
                    assert row["status"] in ("ready","running","preparing"),row
                    if row["status"]=="ready" and sequence==-1:
                        await c.post(path+"/send",json={"sequence":0,"value":p})
                        sequence=0
                    if row["operation"]:
                        assert row["operation"]=={"operation":"state.get","arguments":{"key":"test"}} and sequence==0
                        await c.post(path+"/send",json={"sequence":1,"value":{"ok":True,"value":{"x":7}}})
                        sequence=1
                    await asyncio.sleep(.1)
                assert row["data"]=={"answer":52}
                await c.post(path+"/ack")
        try:
            await asyncio.gather(job(),job())
            caps=await (await c.get("/capabilities?scope="+scope)).json()
            print("shared environments",caps["environments"])
            assert len(caps["environments"])==1
            assert not await pool.containers()
            endpoint="/environments/"+caps["environments"][0]["id"]+"/delete"
            assert (await c.post(endpoint,json={"scope":"f"*64})).status==403
            recent=caps["environments"][0]["last_used"]
            assert (await c.post(endpoint,json={"scope":scope,"unused_since":recent})).status==409
            old=recent-8*86400
            pool.db.execute("UPDATE environment_sources SET last_used=?",(old,))
            assert (await c.post(endpoint,json={"scope":scope,"unused_since":recent})).status==409
            package=root/"approved-wheels"/(sha+".whl")
            package.write_bytes(b"changed")
            assert (await c.post(endpoint,json={"scope":scope,"unused_since":old})).status==409
            package.write_bytes(src.getvalue())
            assert (await c.post(endpoint,json={"scope":scope,"unused_since":old})).status==200
            assert not (await (await c.get("/capabilities?scope="+scope)).json())["environments"]
        finally:
            for s in list(pool.active.values()):s["cancel"].set()
            await asyncio.gather(*(s["task"] for s in list(pool.active.values())))
            await pool.reconcile({})
            assert not pool.db.execute("select * from environments").fetchall()


class Bridge:
    def __init__(self):
        self.closed = self.used = False
    def bind(self, skill_id, operations):
        assert skill_id == "demo" and operations == ["state.get"]
        return self
    async def __call__(self, operation, args):
        assert operation=="state.get" and args=={"key":"hello"} and not self.used
        self.used = True
        return {"answer": 123}
    async def close(self):
        self.closed=True

async def service(root):
    ctl=Controller(root,"test"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("demo")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    name=pool.prefix+"1"
    orphan=uuid.uuid4().hex
    pool.db.execute("INSERT INTO jobs VALUES(?,?,?,'running',NULL,0)",(orphan,"test",digest("demo")))
    await command("docker","create",*limits(name,ctl.namespace),"--user","65534:65534","--entrypoint","/usr/bin/python3",IMAGE,"-IB","-c","pass")
    assert name in await pool.containers()
    server=web.AppRunner(app)
    await server.setup()
    assert not await pool.containers()
    assert pool.db.execute("SELECT status FROM jobs WHERE id=?",(orphan,)).fetchone()[0]=="interrupted"
    print("controller restart: removed stale container and marked interrupted")
    path=str(root/"ctl")
    await web.UnixSite(server,path).start()
    db=Store(root/"db")
    await db.open()
    rt=db.tool_runtime=tool_runtime.Runtime(db,path)
    await rt.start()
    try:
        code="""import os, socket
def run(data, operation):
 assert not os.path.exists('/workspace/projects')
 assert not os.path.exists('/run/key-runner/control.sock')
 assert not os.path.exists('/var/run/docker.sock')
 assert not os.path.exists('/app/app')
 assert os.getuid()==65534
 import errno
 with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
  try:
   sock.connect(("192.0.2.1",9))  # route lookup only, no packet is sent
  except OSError as e:
   assert e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EPERM)
  else:
   raise AssertionError("unexpected route")
 return {'value':operation('state.get',key='hello')['answer'] + data['arguments']['n']}
"""
        skill={"id":"demo","name":"Demo","content":"test","files":[
            {"path":"scripts.json","content":json.dumps({"demo":{"path":"scripts/t.py","operations":["state.get"],"input_schema":{"type":"object"}}})},
            {"path":"scripts/t.py","content":code}]}
        async with db.tx():
            await db.run("PRAGMA defer_foreign_keys=ON")
            await db.run("INSERT INTO clients(owner_id,token_hash,role,created_at,runner_enabled) VALUES('demo',?,'operator',0,1)",(digest("local"),))
            await db.run("INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds,managed_service_id) VALUES('sid','demo','test','active',1,1,1,3600,'rid')")
            await db.run("INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at,ubuntu_runner) VALUES('rid','demo','test','sid','test',0,0,1)")
            await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES('rid',?)",(json.dumps(['demo']),))
            await skill_files.save(db,'demo',1,[skill])
            stamp=await tool_policy.service_stamp(db,'demo','rid')
        bridge=Bridge()
        runner=key_runner.SkillRunner(db,"demo","service:sid",asyncio.Event(),stamp=stamp)
        registered=service_tools.script_tools([skill],bridge,runner)
        async with asyncio.timeout(25):
            result=await registered["skill_1_demo"].handler({"n":3})
        assert result=={"value":126} and bridge.closed and bridge.used
        assert not await pool.containers()
        print("managed service script: stamped binding, SDK roundtrip, no network, no credentials/workspace, cleanup passed")
    finally:
        await rt.close()
        await server.cleanup()
        await db.close()


if __name__ == "__main__":
    for scenario in (controller, gateway, environment, service):
        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            asyncio.run(scenario(Path(directory)))
