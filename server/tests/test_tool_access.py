import json
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from app import tool_access,secure_actions,tool_testing
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY,OTHER,server
from test_tool_development import ARGS,context

pytestmark=pytest.mark.asyncio
TARGET="/v1/admin/keys/first/secure-targets"
CONFIG=dict(connection="mock",url="https://example.invalid/auth",scheme="bearer",api_path="/status",fields=["value"])


@pytest.mark.parametrize("scope",["session","permanent"])
async def test_version_bound_grant(server,monkeypatch,scope):
    flow=await context(server,"general")
    db=flow.db
    async def allow(*a,**kw):return True
    monkeypatch.setattr(flow.gateway.approvals,"request",allow)
    monkeypatch.setattr(tool_testing,"verify",allow)
    await flow.handle({"action":"search"})
    tool=await flow.handle(ARGS|{"operations":["gateway.http"],"mocks":{"gateway.http":{"status":200}},
        "source":"def run(job,operation): return {'sum':operation('gateway.http', connection='mock')['status']}"})
    assert (await server.put(TARGET,headers=KEY,json=CONFIG)).is_success
    sid=flow.turn["session_id"]
    row=await db.one("SELECT * FROM secure_targets WHERE owner_id='first'")
    proof=await secure_actions.challenge(db,'first',sid,flow.turn["turn_id"],0,SimpleNamespace(**row))
    assert proof["grant"]["tools"][0]["id"]==tool["tool_id"]
    secret="only-an-example"
    params=dict(nonce=proof["nonce"],confirm=True,secret=secret,tool_id=tool["tool_id"],version=tool["version"],retention=scope)
    async def accept(*a):return "accepted"
    monkeypatch.setattr(secure_actions,"check",accept)
    res=await secure_actions.deliver(db,"first",sid,flow.turn["turn_id"],0,SimpleNamespace(**row),secure_actions.Delivery(**params))
    assert res["outcome"]=="accepted"
    assert secret not in str(await db.all("SELECT * FROM tool_grants"))
    j=dict(owner_id="first",session_id=sid,tool_id=tool["tool_id"],version=tool["version"])
    _,ref,value=await tool_access.authorized(db,j,"mock")
    assert value=="Bearer "+secret
    for bad in [dict(version="0"*64),dict(owner_id="second"),dict(tool_id="wrong")]:
        with pytest.raises(SheetsMcpError):await tool_access.authorized(db,j|bad,"mock")
    assert (await server.delete(tool_access.PATH+"?id="+ref,headers=OTHER)).status_code==404
    if scope=="session":
        async with db.tx():await db.run("UPDATE sessions SET context_start=context_start+1 WHERE session_id=?",(sid,))
    else:
        assert (await server.put(TARGET,headers=KEY,json=CONFIG)).is_success
        assert not await db.one("SELECT 1 FROM tool_grants")
    with pytest.raises(SheetsMcpError):await tool_access.authorized(db,j,"mock")


async def test_network_contract_restricts_fields_and_redirects(monkeypatch):
    for bad in [{"fields":["api_key"]},{"api_path":"//example.invalid"},{"api_path":"/a/../b"},{"method":"TRACE"}]:
        with pytest.raises(ValidationError):secure_actions.Target(**(CONFIG|bad))
    from app import network_worker as worker
    class Client:
        status=200
        def request(self,method,path,**kw):
            assert method=="GET" and path=="/status"
        def getresponse(self):return self
        def read(self,limit):return json.dumps(response).encode()
        def close(self):pass
    monkeypatch.setattr(worker,"connect",lambda url:(Client(),"/status"))
    async def relay(method,path,body):
        assert path=="/jobs/demo/exchange" and body["sequence"]==1
        return worker.exchange(body)
    rt=SimpleNamespace(api=relay)
    job={"job_id":"demo","sequence":1}
    target=dict(url="https://example.invalid/status",method="GET",fields='["value"]')
    response={"value":10,"unused":"private"}
    assert await tool_access.send(rt,job,target,'Bearer sample',None)=={"status":200,"data":{"value":10}}
    response["value"]="sample"
    with pytest.raises(SheetsMcpError):await tool_access.send(rt,job,target,'Bearer sample',None)



async def test_http_denial_and_revocation_before_send(server,monkeypatch):
    flow=await context(server,"general")
    db=flow.db
    rt=db.tool_runtime
    j=dict(owner_id="first",session_id=flow.turn["session_id"],turn_id="turn_demo",background=False,job_id="missing",name="demo")
    assert (await server.put(TARGET,headers=KEY,json=CONFIG|{"authenticated":False})).is_success
    async def never(*a,**kw):
        raise AssertionError("unexpected network")
    monkeypatch.setattr(tool_access,"send",never)
    monkeypatch.setitem(flow.gateway.cancel_signals,"turn_demo",flow.signal)
    for decision in (False,True):
        async def approve(*a,**kw):return decision
        monkeypatch.setattr(flow.gateway.approvals,"request",approve)
        with pytest.raises(SheetsMcpError) as e:
            await tool_access.request(rt,j,{"connection":"mock"})
        assert e.value.code==("operation_interrupted" if decision else "tool_not_allowed")
    with pytest.raises(SheetsMcpError):
        await tool_access.request(rt,j,{"connection":"mock","url":"https://example.invalid"})
