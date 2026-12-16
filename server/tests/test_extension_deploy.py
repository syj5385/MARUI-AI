"""Use real ASGI approval routes, SQLite, scheduler and install receipts. Model and Docker are fixtures."""
import asyncio
import json
import time

import pytest

from app import extension_flow as flow, extension_deploy as deploy, extension_runtime as sdk
from app import extension_agent, instant, tool_capabilities as caps, tool_testing, web_login
from test_gateway import KEY, OTHER, server
from test_tool_development import ARGS
from test_extension_agent import SAMPLE, base, enqueue


class Registry:
    def __init__(self,case):
        self.active={}
        self.state="absent"
        self.case=case
        self.calls=[]

    async def api(self,method,path,body=None):
        self.calls.append((method,path))
        if path=="/sdk":
            return {"active":self.active}
        if method=="PUT":
            self.manifest=body
            self.state="staged"
        if path.endswith("/activate"):
            self.active[path.split("/")[2]]=self.manifest
            self.state="active"
        if path.endswith("/restore"):
            if self.case=="unknown":
                raise OSError()
            self.state="restored"
            self.active.clear()
        return {"status":self.state}


def tool_candidate():
    return {**{k:ARGS[k] for k in ("tests","description","input_schema","output_schema")},
        "source":"def run(job,operation): return operation('gateway.example',**job['arguments'])",
        "mocks":{"gateway.example":{"sum":4}}}


async def prepare(server,monkeypatch,case,*,docker=False):
    dev,rid=await enqueue(server)
    db=dev.db
    registry=Registry(case)
    async def generate(*a):
        if case == "direct":
            return json.dumps(dict(SAMPLE,transport="direct",source="""import socket
def adapt(arguments,exchange):
    if exchange is not None:
        return exchange(arguments)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as peer:
        peer.settimeout(2)
        peer.bind(("127.0.0.1",0))
        peer.sendto(str(arguments["n"]+2).encode(),peer.getsockname())
        return {"sum":int(peer.recv(16))}
""",tests=[dict(arguments={"n":n},request={"n":n},response={"sum":n+2},expected={"sum":n+2}) for n in (2,3)]))
        return json.dumps(dict(SAMPLE,contract="Add two to the input integer.",source="def adapt(arguments,exchange): return {'sum':arguments['n']+2}",
            tests=[dict(arguments={"n":n},expected={"sum":n+2}) for n in (2,3)]))
    async def auxiliary(*a,**kwargs):
        return json.dumps(tool_candidate())
    async def check(*args):
        await args[-1]()
        return {"check":"failed"} if registry.active and case in ("rollback","unknown") else {"check":"passed","count":2}
    async def verify(*args):
        pass
    monkeypatch.setattr(extension_agent,"generate",generate)
    monkeypatch.setattr(instant,"auxiliary",auxiliary)
    if not docker:
        monkeypatch.setattr(sdk,"baseline",base)
        monkeypatch.setattr(sdk,"verify",check)
        monkeypatch.setattr(db.tool_runtime,"api",registry.api)
        monkeypatch.setattr(tool_testing,"verify",verify)
        async def isolated(*a):
            return {"sum":a[2]["input"]["arguments"]["n"]+2}
        monkeypatch.setattr(tool_testing,"isolated",isolated)
    await extension_agent.develop(server.gateway,rid)
    row=await flow.get(db,rid)
    assert row["state"]=="review",row
    await web_login.set_password(db,"testing-only")
    body=dict(request_id=rid,revision=row["revision"],release=row["release"],password="testing-only",action="deploy")
    if case == "direct":
        assert json.loads(row["review"])["direct"]
        body["execution_mode"]="conditional"
    reply=await server.post(caps.PATH,headers=dict(KEY,origin="https://test"),json=body)
    assert reply.is_success,reply.text
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
    return rid,registry


async def approve_install(server,rid,case,timeout=25):
    db=server.gateway.db
    row=await flow.get(db,rid)
    path="/v1/sessions/"+row["session_id"]+"/turns/"
    async with asyncio.timeout(timeout):
        while True:
            card=(await server.get(path+row["card_turn"],headers=KEY)).json()["extension"]
            if "installation" in card:
                break
            assert card["state"]=="resuming",card
            await asyncio.sleep(.5 if timeout==25 else 2)
        endpoint=path+card["resume_turn"]+"/approvals/"+card["installation"]["id"]
        body={"decision":"deny" if case=="decline" else "allow"}
        assert (await server.post(endpoint,headers=OTHER,json=body)).status_code in (403,404)
        reply=await server.post(endpoint,headers=KEY,json=body)
        assert reply.is_success,reply.text
        while True:
            card=(await server.get(path+row["card_turn"],headers=KEY)).json()["extension"]
            if card["state"]!="resuming":
                break
            await asyncio.sleep(.5)
    assert card["state"]==("denied" if case=="decline" else "installed"),card
    assert card["receipt"]["proposal_id"]
    if case!="decline":
        from app import tool_policy
        receipt=await db.one("SELECT tool_id FROM tool_extension_installs WHERE request_id=?",(rid,))
        cfg=await tool_policy.settings(db,row["owner_id"])
        assert cfg["rules"][receipt["tool_id"]]=={"links":["general","instant"],"key":"on_demand"}
    await deploy.deploy(server.gateway,rid)
    assert len(await db.all("SELECT * FROM tool_extension_installs"))==1
    assert len(await db.all("SELECT * FROM automation_messages WHERE kind='extension_resume'"))==1


@pytest.mark.asyncio
@pytest.mark.parametrize("case",["install","decline","rollback","unknown","rotated","drift","deferred","deleted"])
async def test_release(server,monkeypatch,case):
    db=server.gateway.db
    rid,registry=await prepare(server,monkeypatch,case)
    try:
        if case=="rotated":
            await web_login.set_password(db,"changed-password")
        if case=="drift":
            async with db.tx():
                await db.run("UPDATE extension_releases SET manifest='{}'")
        if case=="deferred":
            async with db.tx():
                await db.run("UPDATE turns SET status='running' WHERE turn_id='turn_demo'")
                await db.run("UPDATE extension_workflows SET updated=?",(time.time()-301,))
            await deploy.deploy(server.gateway,rid)
            assert (await flow.get(db,rid))["state"]=="deferred" and not registry.calls
            async with db.tx():
                await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
        if case=="deleted":
            row=await flow.get(db,rid)
            async with db.tx():
                await deploy.journal(db,rid,row["release"],"deploying")
                await db.run("DELETE FROM tool_extension_requests WHERE id=?",(rid,))
            await deploy.recover(server.gateway)
            assert (await db.one("SELECT state FROM extension_deployments"))["state"]=="restored"
            return
        await deploy.deploy(server.gateway,rid)
        row=await flow.get(db,rid)
        if case in ("rotated","drift"):
            assert row["state"]=="failed" and not registry.calls
        elif case in ("rollback","unknown"):
            assert row["state"]==("restored" if case=="rollback" else "unknown")
            assert "gateway.example" not in caps.SDK
        else:
            assert row["state"]=="resuming",row
            await approve_install(server,rid,case)
            deploy.unpublish("gateway.example")
            await deploy.recover(server.gateway)
            assert "gateway.example" in caps.GENERAL
    finally:
        deploy.unpublish("gateway.example")


@pytest.mark.asyncio
async def test_all_reviewed_examples_before_install(monkeypatch):
    from app import tool_development
    monkeypatch.setitem(caps.SDK,"gateway.example",SAMPLE["contract"])
    monkeypatch.setitem(caps.ADAPTERS,"gateway.example",SAMPLE)
    monkeypatch.setattr(caps,"GENERAL",caps.GENERAL.union({"gateway.example"}))
    item=tool_development.make("first",dict(tool_candidate(),action="resume",name="example",
        scope="library",operations=["gateway.example"],reusable=True))
    seen=[]
    async def constant(runtime,owner,payload,wheels):
        seen.append(payload["input"]["arguments"]["n"])
        return {"sum":4}
    monkeypatch.setattr(tool_testing,"isolated",constant)
    adapter=dict(SAMPLE,tests=[dict(arguments={"n":n},expected={"sum":n+2}) for n in (2,3)])
    assert await tool_testing.adapter_examples(None,"first",item,"gateway.example",adapter)==(1,"output")
    assert seen==[2,3]


def test_reserved_sdk_result():
    candidate=dict(SAMPLE,tests=[dict(arguments={"n":n},expected={"error":"bad"}) for n in (2,3)])
    with pytest.raises(ValueError,match="reserved_result"):
        sdk.parse(json.dumps(candidate))


@pytest.mark.asyncio
async def test_direct_sdk_admin_mode_bound_to_owner_and_version(server,monkeypatch):
    from app import execution_approval as policy
    rid,_=await prepare(server,monkeypatch,"direct")
    db=server.gateway.db
    row=await flow.get(db,rid)
    release=row["release"]
    assert await policy.sdk_defaults(db,row["owner_id"])=={release:"conditional"}
    assert await policy.sdk_defaults(db,"other")=={}
    op=row["capability"]
    monkeypatch.setitem(caps.ADAPTERS,op,dict(transport="direct",release=release))
    spec=policy.descriptor("a","v1","demo",[op])
    for mode in ("auto","conditional","ask"):
        result=policy.describe(spec,"auto",None,1,{release:mode})
        assert result["mode"]==mode and result["direct"]
        assert policy.describe(spec,"auto",None,2,{release:mode})["mode"]=="ask"
        assert policy.describe(spec,"auto",None,1,{"other":mode})["mode"]=="ask"
    assert caps.network_mode([op])=="direct"
    spec["operations"].append("gateway.network")
    assert policy.describe(spec,"auto",None,1,{release:"auto"})["mode"]=="ask"
