"""Opt-in disposable HTTP and UDP peer. No published ports or real device."""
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
from test_tool_development import context, ARGS
from test_execution_approval import run, wait_card, decide


@pytest.mark.asyncio
async def test_direct_http_udp(server,tmp_path,monkeypatch):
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
        self.send_response(200)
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
    n=job["arguments"]["n"]
    if not op("gateway.network")["live"]:
        return {"sum":n+2}
    import socket, http.client
    c=http.client.HTTPConnection("fixture",8777,timeout=3)
    c.request("GET","/fixture")
    a=int(c.getresponse().read())
    c.close()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(str(n+1).encode(),("fixture",8778))
        return {"sum":a+int(s.recv(256))}
"""
            build=asyncio.create_task(flow.handle(ARGS|dict(operations=["gateway.network"],source=source,
                mocks={"gateway.network":{"live":False}})))
            card=await wait_card(flow)
            assert "LAN" in card["title"]
            assert (await decide(server,flow,card,"allow")).is_success
            handle=await asyncio.wait_for(build,30)
            task=asyncio.create_task(run(flow,handle,4))
            card=await wait_card(flow)
            assert card["execution"]["direct"]
            assert (await decide(server,flow,card,"tool_auto")).is_success
            assert await asyncio.wait_for(task,30)=={"sum":6}
            assert await asyncio.wait_for(run(flow,handle,5),30)=={"sum":7}
            assert len(await db.all("SELECT * FROM events WHERE event_type='approval.requested'"))==2
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            if "peer" in locals():
                await command("docker","stop","-t","1",peer)
            if "network" in locals():
                await command("docker","network","rm",network)
