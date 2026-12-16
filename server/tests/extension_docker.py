"""Opt-in, no live model, host secrets or camera. Only uses its own random container namespace."""
import asyncio
import json
import tempfile
import uuid
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from app import extension_runtime as sdk
from app.runner_controller import Controller, command, IMAGE
from app.store import digest
from app.tool_controller import Pool, canonical, checksum, FINISHED


async def run(root):
    ctl=Controller(root,"dev"+uuid.uuid4().hex[:8])
    scope=digest("fixture")
    ctl.allowed={scope}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    async with TestClient(TestServer(app)) as client:
        class Runtime:
            async def api(self,method,url,body=None):
                async with client.request(method,url,json=body) as resp:
                    if resp.status==429:
                        return {"status":"busy"}
                    resp.raise_for_status()
                    return await resp.json()
        runtime=Runtime()
        base=await sdk.baseline(runtime,"fixture")
        candidate=sdk.parse(json.dumps({"transport":"none","source":"def adapt(arguments,exchange): return {'sum':arguments['n']+1}",
            "contract":"Increment a number.","tests":[{"arguments":{"n":i},"expected":{"sum":i+1}} for i in range(2)]}))
        async def noop():
            pass
        async def mixed():
            assert len(pool.active)==1
            payload={"bridge":False,"files":[{"path":"demo.py","source":"def run(a): return {}"}],"input":{}}
            spec=dict(scope=scope,wheels=[],payload_hash=checksum(canonical(payload)),timeout=30)
            assert (await client.put("/development/"+uuid.uuid4().hex,json=dict(spec,image=base["image"]))).status==429
            assert (await client.put("/jobs/"+uuid.uuid4().hex,json=dict(spec,image=base["image"]))).status==400
            for i in range(5):
                result=await client.put("/jobs/"+uuid.uuid4().hex,json=dict(spec,network=i>=3))
                assert result.status==(200 if i<4 else 429)
            async with asyncio.timeout(35):
                while len(await pool.containers())<5:
                    await asyncio.sleep(.1)
            for jid,state in list(pool.active.items()):
                memory=await command("docker","inspect",state["name"],"--format","{{.HostConfig.Memory}} {{.HostConfig.NetworkMode}}")
                assert memory==str(state["profile"].memory)+(" bridge" if state["name"].endswith("-4") else " none")
                if "image" not in state["spec"]:
                    state["cancel"].set()
            print("1 development + 3 normal + 1 network. Second development and sixth job denied. Memory and network inspected.")
        report=await sdk.verify(runtime,"fixture",candidate,base,60,noop,mixed)
        assert report=={"check":"passed","count":2},report
        for code,reason in [("import os\ndef adapt(arguments,exchange): return {}", "imports"),
                            ("def adapt(arguments,exchange): return {}", "output")]:
            report=await sdk.verify(runtime,"fixture",dict(candidate,source=code),base,60,noop,noop)
            assert report["check"]==reason,report
        assert not await pool.containers()
        print("Isolated adapter, forbidden import, wrong output and teardown passed.")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(run(Path(folder)))
