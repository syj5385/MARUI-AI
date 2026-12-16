"""Legacy endpoints must remain unavailable, even when a Docker pool is active."""
import uuid
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
from app import tool_controller as tc
from app.runner_controller import Controller,command,IMAGE

@pytest.mark.asyncio
async def test_no_relay(tmp_path):
    ctl=Controller(tmp_path,"network"+uuid.uuid4().hex[:8])
    ctl.allowed={"b"*64}
    pool=tc.Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    async with TestClient(TestServer(app)) as client:
        job="/jobs/"+uuid.uuid4().hex
        for path in (job+"/exchange",job+"/resume","/network/probe"):
            assert (await client.post(path,json={})).status==404
        assert (await client.put(job,json={"network":True})).status==400
        assert not await pool.containers()
