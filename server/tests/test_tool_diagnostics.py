import asyncio
import pytest
from app import tool_testing,tool_policy
from test_gateway import KEY, OTHER, server
from test_tool_execution import setup,save

pytestmark=pytest.mark.asyncio
PATH="/v1/tool-library/diagnostics"


async def done(server):
    async with asyncio.timeout(4):
        while (data:=(await server.get(PATH,headers=KEY)).json())["running"]:
            await asyncio.sleep(.01)
    return {r["tool_id"]:r for r in data["items"]}


async def test_all_only_contracts_and_owner(server):
    assert (await server.get(PATH)).status_code==401
    assert (await server.post(PATH,headers=KEY,json={})).status_code==202
    rows=await done(server)
    assert rows["gateway.tool_search"]["status"]=="declared"
    assert rows["gateway.tool_secure_input"]["status"]=="declared"
    assert rows["gateway.ubuntu_runner_shell"]["status"]=="blocked"
    assert (await server.get(PATH,headers=OTHER)).json()["items"]==[]
    assert not await server.gateway.db.one("SELECT 1 FROM tool_jobs")


async def test_validate_scope_and_syntax(server,monkeypatch):
    _,tool,cfg=await setup(server)
    tid=tool["id"]
    assert (await save(server,cfg,{tid:tool_policy.DEFAULT|{"links":["general"]}})).is_success
    body={"tool_id":tid,"version":tool["version"]}
    assert (await server.post(PATH,headers=KEY,json={"tool_id":tid})).status_code==422
    assert (await server.post(PATH,headers=OTHER,json=body)).status_code==409
    assert (await server.post(PATH,headers=KEY,json=body|{"version":"0"*64})).status_code==409
    start=asyncio.Event()
    resume=asyncio.Event()
    async def isolated(rt,owner,payload,wheels):
        assert owner=="first" and not payload["bridge"]
        start.set()
        await resume.wait()
        return {"valid":True}
    monkeypatch.setattr(tool_testing,"isolated",isolated)
    assert (await server.post(PATH,headers=KEY,json=body)).status_code==202
    await asyncio.wait_for(start.wait(),3)
    assert (await server.post(PATH,headers=KEY,json={})).status_code==409
    resume.set()
    assert (await done(server))[tid]["reason"]=="test_example_required"
    assert (await server.gateway.db.one("SELECT status FROM tool_checks WHERE tool_id=?",(tid,)))["status"]=="pending"

