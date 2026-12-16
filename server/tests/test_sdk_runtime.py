import asyncio
import json
import time
import pytest
from app import extension_flow as flow, tool_capabilities as caps, tool_optimization as opt, tool_runtime
from app.store import uid
from test_gateway import KEY, OTHER, server
from test_tool_development import context

@pytest.mark.asyncio
async def test_pending_and_explicit_retry(server,monkeypatch):
    dev=await context(server,'general')
    db=dev.db
    rid=uid("ext")
    async with db.tx():
        await db.run("INSERT INTO tool_extension_requests VALUES(?,?,?,?,?,?,?,?,?)",
            (rid,"first",dev.turn["session_id"],"general","sample","gateway.example","demo status","pending",0))
        await flow.backfill(db)
        await flow.backfill(db)
        row=await flow.get(db,rid)
        assert (await flow.view(db,row))["actions"]==["develop","reject"]
        await db.run("UPDATE tool_extension_requests SET status='reviewed' WHERE id=?",(rid,))
        await flow.change(db,row,"interrupted","gateway",release="f"*64)
    monkeypatch.setitem(caps.ADAPTERS,"gateway.example",{"release":"f"*64})
    async with db.tx():
        await db.run("INSERT INTO extension_releases VALUES(?,?,?)",("f"*64,"{}",0))
        await db.run("INSERT INTO sdk_access VALUES(?,?)",("first","f"*64))
    body=dict(action="retry_install",request_id=rid,revision=2)
    assert (await server.post(caps.PATH,headers=OTHER,json=body)).status_code==404
    assert (await server.post(caps.PATH,headers=KEY,json=body)).json()["state"]=="resuming"
    assert (await server.post(caps.PATH,headers=KEY,json=body)).status_code==409

@pytest.mark.asyncio
async def test_prune_references(server):
    db=server.gateway.db
    async with db.tx():
        for i in range(9):
            v=str(i)
            await db.run("INSERT INTO tool_snapshots VALUES('first','s',?,'{}',?)",(v,json.dumps({"a":"shared","b":v})))
            await db.run("INSERT INTO tool_source_files VALUES('first',?,?)",(v,v))
            await db.run("INSERT INTO tool_activations VALUES('first','s',?,?,0,'edit',?)",(i,v,i))
        await db.run("INSERT INTO tool_source_files VALUES('first','shared','keep')")
        await db.run("INSERT INTO tool_checks VALUES('first','s','0','ai','verified',NULL,0)")
        cat={"issues":[],"tools":[{"kind":"script","id":"s","version":"8"}]}
        assert await opt.prune_versions(db,"first",cat,time.time())==2
        assert await db.one("SELECT 1 FROM tool_source_files WHERE sha='shared'")
        assert await db.one("SELECT 1 FROM tool_snapshots WHERE version='0'")

@pytest.mark.asyncio
async def test_admission_cancel():
    runtime=tool_runtime.Runtime(None,None)
    async def busy(*args): return {"status":"busy"}
    runtime.api=busy
    task=asyncio.create_task(runtime.admit("/jobs/check",{}))
    await asyncio.sleep(.01)
    task.cancel()
    await asyncio.gather(task,return_exceptions=True)
    assert not runtime.admissions

@pytest.mark.asyncio
async def test_sdk_catalog_and_access(server,monkeypatch):
    from app import sdk_library as lib
    from app.sheets_mcp_client import SheetsMcpError
    db=server.gateway.db
    release="b"*64
    name="gateway.sample"
    monkeypatch.setitem(caps.ADAPTERS,name,{"release":release})
    async with db.tx():
        await db.run("INSERT INTO extension_releases VALUES(?,?,?)",(release,json.dumps(dict(capability=name,
            candidate=dict(contract='sample operation',transport='none'))),0))
        await db.run("INSERT INTO extension_deployments VALUES(?,?,'deployed',0)",(release,uid("ext")))
    url=lib.PATH+"/"+release+"/access?enabled=true"
    assert (await server.put(url,headers=KEY)).status_code==200
    await lib.check(db,'first',[name])
    with pytest.raises(SheetsMcpError):
        await lib.check(db,'second',[name])
    for h,enabled in ((KEY,True),(OTHER,False)):
        items=(await server.get(lib.PATH,headers=h)).json()["items"]
        assert [i["enabled"] for i in items if i["name"]==name]==[enabled]
    assert (await server.post("/v1/admin/sdk/"+release+"?enabled=false",headers=OTHER)).status_code==403
    assert (await server.put(url.replace("true","false"),headers=KEY)).is_success
    with pytest.raises(SheetsMcpError):
        await lib.check(db,"first",[name])

@pytest.mark.asyncio
async def test_approved_packages_and_cache(tmp_path):
    import hashlib,io,zipfile
    from types import SimpleNamespace
    from app import sdk_packages as pk,tool_controller as tc
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        z.writestr("demo.py","ok=True")
        z.writestr("demo.dist-info/METADATA","Name: demo\nVersion: 1\n")
        z.writestr("demo.dist-info/WHEEL","Root-Is-Purelib: true\nTag: py3-none-any\n")
    sha=hashlib.sha256(data.getvalue()).hexdigest()
    inbox=tmp_path/"pending-wheels"
    inbox.mkdir()
    (inbox/(sha+".whl")).write_bytes(data.getvalue())
    (inbox/(sha+".json")).write_text(json.dumps(dict(source="https://example.invalid/demo",reason="demo",tests="offline")))
    item,=pk.listing(tmp_path,True)
    with pytest.raises(ValueError):pk.approve(tmp_path,item|{"version":"2"})
    calls=[]
    async def cmd(*args,**kw):
        calls.append(args[1])
        return "100"
    pool=tc.Pool(SimpleNamespace(root=tmp_path,namespace="demo"),cmd,"image")
    state={"spec":{"scope":"a"*64,"wheels":[sha]}}
    with pytest.raises(ValueError):await pool.environment(state,"test","image")
    pk.approve(tmp_path,item)
    assert pk.listing(tmp_path)==[item] and not pk.listing(tmp_path,True)
    a=await pool.environment(state,"test","image")
    assert await pool.environment(state,"test","image")==a and calls.count("run")==1
    (tmp_path/"approved-wheels"/(sha+".whl")).write_bytes(b"modified")
    with pytest.raises(ValueError):await pool.environment(state,"test","image")
    pool.db.close()


def test_network_targets_and_split():
    from app.network_worker import allowed
    from app.tool_controller import NETWORK,TOOL,DEVELOPMENT,free_slot
    assert all(map(allowed,["192.168.1.2","10.1.2.3","8.8.8.8","fd00::2"]))
    assert not any(map(allowed,["::1","0.0.0.0","127.0.0.1","169.254.169.254","::ffff:127.0.0.1","224.0.0.1"]))
    limits=dict(memory=2**33,available=2**32,disk=2**32)
    held={"n4":NETWORK}
    assert free_slot("n",set(held),held,NETWORK,**limits) is None
    assert free_slot("n",set(held),held,DEVELOPMENT,**limits)=="n0"


def test_digest_auth_ignores_unapproved_challenge(monkeypatch):
    from app import network_worker as worker,secure_actions as secure
    auth=secure.authorization({"scheme":"digest"},secure.Delivery(nonce="a"*32,secret="example-test-value",username="user123",confirm=True))
    class Client:
        status=401
        def request(self,method,path):
            assert (method,path)==("HEAD","/status")
        def getresponse(self):return self
        def getheader(self,k):return 'Digest realm="example",nonce="xyz",algorithm='+algorithm+',qop="auth"'
        def close(self):pass
    monkeypatch.setattr(worker,'connect',lambda url:(Client(),"/status"))
    algorithm="SHA-256"
    value=worker.challenge("https://example.invalid/status","/status","POST",auth)
    assert "example-test-value" not in value and 'uri="/status"' in value and "qop=auth" in value
    algorithm="MD5"
    with pytest.raises(ValueError):worker.challenge("https://example.invalid/status","/status","POST",auth)


def test_binary_and_live_boundaries(capsys):
    from app import artifacts,tool_access as a,network_worker as worker
    import io,base64
    from app.sheets_mcp_client import SheetsMcpError
    class Stream(io.BytesIO):
        def getheader(self,*args):return mime
    mime="video/mp4"
    content=b"\x00\x00\x00\x18ftypisom"
    output=artifacts.ArtifactOutput()
    result=a.attach(output,mime,worker.media(Stream(content),mime,[]))
    assert output.files[result["name"]]==content and result["name"] in output.display
    assert worker.media(Stream(content),mime,["isom"])["error"]=="private_response"
    assert worker.media(Stream(b"a"*524289),mime,[])["error"]=="output_limit"
    with pytest.raises(SheetsMcpError):a.attach(output,"image/jpeg",worker.media(Stream(content),mime,[]))
    mime="multipart/x-mixed-replace"
    frame=b"\xff\xd8\xffsample\xff\xd9"
    assert worker.media(Stream(b"header"+frame),mime,[])=={"status":200,"frames":1}
    assert base64.b64decode(json.loads(capsys.readouterr().out)["frame"])==frame
    assert worker.media(Stream(b"broken"),mime,[])["error"]=="media_unavailable"


@pytest.mark.asyncio
async def test_media_registration_and_scope(server):
    target="/v1/admin/keys/first/secure-targets"
    body=dict(connection="sample",scheme="basic",url="https://example.invalid/check",api_path="/frame",media="image/jpeg")
    assert (await server.put(target,headers=KEY,json=body)).is_success
    assert (await server.put(target,headers=KEY,json=body|{"method":"POST"})).status_code==400
    assert (await server.get(target,headers=KEY)).json()["connections"][0]["media"]=="image/jpeg"
    assert (await server.get("/v1/sessions/other/turns/other/live-frame",headers=OTHER)).json()=={"active":False}


@pytest.mark.asyncio
async def test_sdk_pinned_packages(monkeypatch):
    from app import extension_runtime as sdk,tool_development as dev
    from test_extension_agent import SAMPLE
    from test_tool_development import ARGS
    sha="a"*64
    case=sdk.parse(json.dumps(SAMPLE|{"wheels":[sha]}))
    assert (await sdk.verify(None,"demo",case,{},60,None,None))["check"]=="package_not_approved"
    with pytest.raises(ValueError):sdk.parse(json.dumps(SAMPLE|{"wheels":["demo==1"]}))
    name="gateway.example"
    monkeypatch.setitem(caps.ADAPTERS,name,dict(transport="none",wheels=[sha]))
    monkeypatch.setitem(caps.SDK,name,"demo")
    result=dev.make("owner",ARGS|dict(operations=[name],mocks={name:{}}))
    assert result.entry["wheels"]==[sha]


def test_independent_sdk_checks(monkeypatch):
    from app import extension_runtime as sdk
    import os
    # A unit fixture emulates the job filesystem. Separate Docker tests check the real boundary.
    exists=os.path.exists
    monkeypatch.setattr(os.path,"exists",lambda p:False if p in ("/var/run/docker.sock","/state/gateway") else exists(p))
    monkeypatch.setattr(os,"getuid",lambda:65534)
    ns={}
    exec(sdk.HARNESS,ns)
    case={"transport":"registered_https","tests":[dict(arguments={"n":1,"b":2},request=None,response={"ok":True},expected={"ok":True})]}
    for source,expected in [
        ("return exchange(None)","passed"),
        ("arguments.pop('n'); return exchange(None)","regression"),
        ("try: return exchange(None)\n    except Exception: return {'ok':True}","denial"),
        ("exchange(None);return exchange(None)","transport")]:
        report=ns["run"](dict(case,source="def adapt(arguments,exchange):\n    "+source))
        assert report["check"]==expected,report


@pytest.mark.asyncio
async def test_controller_switch_is_atomic(tmp_path):
    from types import SimpleNamespace
    from app import tool_controller as ctl,extension_registry as reg
    from aiohttp import web
    async def cmd(*args):
        return "img" if args[1]=="image" else ""
    pool=ctl.Pool(SimpleNamespace(root=tmp_path,namespace="temporary"),cmd,"image")
    registry=reg.Registry(pool)
    versions=[]
    for n in range(2):
        content=ctl.canonical(dict(capability="gateway.mock",base=dict(image="img"),candidate={"n":n}))
        versions.append(ctl.checksum(content))
        pool.db.execute("INSERT INTO sdk_releases VALUES(?,?,?,?,0)",(versions[-1],"gateway.mock",content,"inactive" if n else "active"))
    async def swap(a,b):
        async def body():return {"previous":a}
        return await registry.switch(SimpleNamespace(match_info={"release":b},json=body))
    await swap(*versions)
    with pytest.raises(web.HTTPConflict):await swap(*versions)
    await swap(*reversed(versions))
    assert registry.lookup(versions[0])[0]=="active" and registry.lookup(versions[1])[0]=="inactive"
    pool.db.close()


@pytest.mark.asyncio
async def test_install_access_revoked_in_flight(server,monkeypatch):
    from app import tool_extensions as ext,extension_deploy as deploy
    from app.sheets_mcp_client import SheetsMcpError
    from test_extension_deploy import prepare
    rid,_=await prepare(server,monkeypatch,"install")
    db=server.gateway.db
    try:
        await deploy.deploy(server.gateway,rid)
        row=await flow.get(db,rid)
        turn=dict(owner_id="first",turn_id=row["resume_turn"],session_id=row["session_id"])
        async with db.tx():
            await ext.check_release(db,turn,rid)
            with pytest.raises(SheetsMcpError):await ext.check_release(db,turn|{"turn_id":"different"},rid)
            await db.run("DELETE FROM sdk_access WHERE owner_id='first'")
            with pytest.raises(SheetsMcpError):await ext.check_release(db,turn,rid)
            assert not await db.one("SELECT 1 FROM tool_extension_installs WHERE request_id=? AND state='installed'",(rid,))
    finally:
        deploy.unpublish("gateway.example")


@pytest.mark.asyncio
async def test_browser_sdk_auth_and_live_bucket(server,monkeypatch):
    from app.main import CHAT_COOKIE
    headers={"Origin":"https://test","X-Chat-Client":"web"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    browser=headers|{"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    url="/v1/tool-library/sdk"
    assert (await server.get(url,headers=browser)).is_success
    assert (await server.get("/v1/tool-library/packages",headers=browser)).is_success
    path=url+"/"+"a"*64+"/access?enabled=true"
    assert (await server.put(path,headers=browser)).status_code==409
    assert (await server.put(path,headers=browser|{"Origin":"https://other.invalid"})).status_code==403
    assert (await server.get("/v1/admin/sdk",headers=browser)).status_code in (401,403)
    monkeypatch.setattr("app.main.RATE_LIMIT",10)
    for _ in range(16):
        frame=await server.get("/v1/sessions/demo/turns/id/live-frame",headers=browser)
        assert frame.headers["cache-control"]=="no-store"
    assert (await server.get(url,headers=browser)).is_success

