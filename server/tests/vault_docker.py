"""Simulated C211-like account workflow. No real device, service, password or published port."""
import json
import asyncio
import tempfile
import uuid
import pytest
from aiohttp import web
from app.runner_controller import Controller, command, IMAGE, ensure_network
from app.store import digest
from app.tool_controller import Pool
from app.tool_runtime import Runtime
from test_gateway import server
from test_vault import candidate,modify
from app import vault
from test_tool_development import context, ARGS
from test_execution_approval import run, wait_card, decide


@pytest.mark.asyncio
async def test_vault_http(server,tmp_path,monkeypatch):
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
            network=ctl.namespace+"-tool-egress"
            await ensure_network(network,ctl.namespace,False)
            peer=await command("docker","run","-d","--rm","--network",network,"--network-alias","fixture",
                "--read-only","--user","65534:65534","--cap-drop","ALL","--entrypoint","/usr/bin/python3",IMAGE,"-IB","-c","""
import socket, http.server, threading
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.headers.get("X-Fixture")=="isolated-dummy-value" else 401)
        self.end_headers()
        self.wfile.write(b"1")
s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
s.bind(("",8778))
threading.Thread(target=http.server.HTTPServer(("",8777),H).serve_forever,daemon=True).start()
while True:
    data,addr=s.recvfrom(256)
    s.sendto(data,addr)
""")
            source="""def run(job,op):
    if not op('gateway.network')['live']:
        if job["arguments"]["device"].startswith("negative"):
            return {"ok":False,"reason":"not_available"}
        return {'ok':True}
    import http.client
    value=op('gateway.secret', field='password')['value']
    if job["arguments"]["device"]=="echo":
        return {"ok": True,"body":value}
    conn=http.client.HTTPConnection("fixture",8777,timeout=3)
    conn.request("GET","/fixture",headers={"X-Fixture":value})
    ok=conn.getresponse().status==200
    conn.close()
    return {"ok":ok}
"""
            assert not (await flow.handle({"action":"proposals"}))["proposals"]
            submission=candidate()|dict(name="c211_fixture",source=source,action="submit",reusable=True)
            # Reproduce the camera candidate's exact SDK set and temporary scope.
            for op in ("gateway.runtime","gateway.attachment","gateway.preview"):
                submission["operations"].append(op)
                submission["mocks"][op]={}
            submission["output_schema"]["properties"]["reason"]={"type":"string"}
            submission["tests"]=[{"input":{"device":"fixture"+str(i) if i<4 else "negative"+str(i)},
                                  "expected":{"ok":True} if i<4 else {"ok":False,"reason":"not_available"}}
                                 for i in range(9)]
            preflight=dict(submission,action="build",scope="turn")
            preflight.pop("reusable")
            ok,raw=await asyncio.wait_for(flow.call(preflight),30)
            assert ok,raw
            preview=json.loads(raw)
            assert preview["status"]=="validated_only" and preview["tests_passed"]==9
            assert not preview["runnable"] and not flow.handles and not await pool.containers()
            assert not (await flow.handle({"action":"proposals"}))["proposals"]
            assert not (await vault.catalog(db,"first"))["tools"]
            build=asyncio.create_task(flow.call(submission))
            card=await wait_card(flow)
            assert (await decide(server,flow,card,"allow")).is_success
            ok,raw=await asyncio.wait_for(build,30)
            assert ok,raw
            handle=json.loads(raw)
            assert handle["status"]=="installed" and handle["linked_channels"]==["general","instant"]
            assert (await flow.handle({"action":"proposals"}))["proposals"][0]["id"]==handle["proposal_id"]
            data=await vault.catalog(db,"first")
            t=data["tools"][0]
            assert (handle["tool_id"],handle["version"])==(t["id"],t["version"])
            opts=dict(scope="chat",tool_id=t["id"],version=t["version"],mode="auto")
            item=(await modify(db,"first","bind",target="fixture",label="Camera",values={"username":"synthetic-user","password":"isolated-dummy-value"},**opts))["item"]
            await modify(db,"first","bind",target="echo",item=item,**opts)
            def invoke(device):
                return flow.handle(dict(action="run",tool_id=t["id"],version=t["version"],arguments={"device":device}))
            task=asyncio.create_task(invoke("fixture"))
            card=await wait_card(flow)
            assert (await decide(server,flow,card,"tool_auto")).is_success
            assert await asyncio.wait_for(task,30)=={"ok":True}
            with pytest.raises(Exception,match="private_output"):
                await asyncio.wait_for(invoke("echo"),30)
            await modify(db,"first","replace",item=item,confirm=True,values={"password":"synthetic-rejected"})
            assert await asyncio.wait_for(invoke("fixture"),30)=={"ok":False}
            assert (await vault.catalog(db,"first"))["items"][0]["id"]==item
            await modify(db,"first","replace",item=item,confirm=True,values={"password":"isolated-dummy-value"})
            assert await asyncio.wait_for(invoke("fixture"),30)=={"ok":True}
            for table in ("tool_jobs","vault_items","events","reply_artifacts"):
                assert "isolated-dummy-value" not in str(await db.all("SELECT * FROM "+table))
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            if "peer" in locals():
                await command("docker","stop","-t","1",peer)
            if "network" in locals():
                await command("docker","network","rm",network)
