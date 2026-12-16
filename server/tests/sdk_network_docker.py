"""Opt-in transient Docker test. No live endpoint, credential, model or device."""
import asyncio
import io
import json
import uuid
import zipfile

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
from app import tool_controller as tc,sdk_packages as pk
from app.runner_controller import Controller,command,IMAGE


@pytest.mark.asyncio
async def test_isolated_network_resume(tmp_path,monkeypatch):
    ctl=Controller(tmp_path,"network"+uuid.uuid4().hex[:8])
    scope="b"*64
    ctl.allowed={scope}
    pool=tc.Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    # Replace the remote fixture only. The controller still uses the real relay entry point and UID.
    fixture="""
class Fixture:
    status=200
    def request(self,method,path,**params):
        assert method=='GET' and path=='/sample'
        assert params['headers'].get('Authorization')=='Bearer fixture'
    def close(self):pass
    def getresponse(self):return self
    def read(self,n):return b'{"sum":10,"other":"ignored"}'
def connect(url):
    return Fixture(),'/sample'
"""
    monkeypatch.setattr(tc,"NETWORK_WORKER",tc.NETWORK_WORKER.replace('if __name__==',fixture+'\nif __name__=='))
    data=io.BytesIO()
    with zipfile.ZipFile(data,"w") as z:
        z.writestr("fixture_pkg.py","def double(n): return n*2")
        z.writestr("fixture_pkg.dist-info/METADATA","Name: fixture_pkg\nVersion: 1.0\n")
        z.writestr("fixture_pkg.dist-info/WHEEL","Root-Is-Purelib: true\nTag: py3-none-any\n")
    sha=tc.checksum(data.getvalue())
    inbox=tmp_path/"pending-wheels"
    inbox.mkdir()
    (inbox/(sha+".whl")).write_bytes(data.getvalue())
    (inbox/(sha+".json")).write_text(json.dumps(dict(source="https://example.invalid/demo",reason="fixture",tests="synthetic")))
    source="""import fixture_pkg,os
def run(job,op):
    first=op('gateway.http',connection='fixture')
    assert 'fixture' not in str(first)
    return op('gateway.http',connection='fixture',json={'n':fixture_pkg.double(first['data']['sum'])})
"""
    async with TestClient(TestServer(app)) as client:
        try:
            review=(await (await client.get("/packages?pending=1")).json())["items"][0]
            assert (await (await client.post("/packages",json=review)).json())["digest"]==sha
            async def run(code,changed=False):
                job="/jobs/"+uuid.uuid4().hex
                payload=dict(bridge=True,files=[dict(path="example.py",source=code)],input={})
                spec=dict(scope=scope,timeout=40,wheels=[sha],network=True,payload_hash=tc.checksum(tc.canonical(payload)))
                assert (await client.put(job,json=spec)).status==200
                async def wait(until):
                    async with asyncio.timeout(45):
                        while True:
                            state=await (await client.get(job)).json()
                            if until(state):return state
                            assert state["status"] not in tc.FINISHED,state
                            await asyncio.sleep(.08)
                await wait(lambda state:state["status"]=="ready")
                assert (await client.post(job+"/send",json=dict(sequence=0,value=payload))).status==200
                for i in (1,2):
                    state=await wait(lambda s:s.get("operation") and s["sequence"]==i)
                    assert not await pool.containers()
                    if i==2:
                        assert state["operation"]["arguments"]["json"]=={"n":20}
                    r=await client.post(job+"/resume",json=dict(sequence=i))
                    if changed:
                        assert r.status==409
                        failed=await wait(lambda s:s["status"]=="failed")
                        assert failed["data"]["error"]=="operation_changed"
                        return
                    assert r.status==200
                    spec=dict(sequence=i,authorization="Bearer fixture",target=dict(method="GET",
                         url="https://example.invalid/sample",fields='["sum"]'))
                    result=await (await client.post(job+"/exchange",json=spec)).json()
                    assert result=={"status":200,"data":{"sum":10}}
                    assert (await client.post(job+"/exchange",json=spec)).status==409
                    assert (await client.post(job+"/send",json=dict(sequence=i,value=dict(ok=True,value=result)))).status==200
                assert (await wait(lambda s:s["status"]=="completed"))["data"]==result
            await run(source)
            await run("import os\ndef run(job,op):return op('gateway.http',connection=os.urandom(16).hex())",True)
            assert pool.db.execute("SELECT count(*) FROM environments").fetchone()[0]==1
        finally:
            for state in list(pool.active.values()):
                state["cancel"].set()
                await state["task"]
            await pool.reconcile(set())
            assert not await pool.containers()
