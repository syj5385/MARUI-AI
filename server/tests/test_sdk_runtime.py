import asyncio
import json
import time
import pytest
from app import tool_capabilities as caps, tool_optimization as opt, tool_runtime
from app.store import uid
from test_gateway import KEY, OTHER, server
from test_tool_development import context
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
        cat={"issues":[],"tools":[{"kind":"script","id":"s","skill_id":"demo","version":"8"}]}
        assert await opt.prune_versions(db,"first",cat,time.time())==0
        await db.run("""INSERT INTO skill_versions VALUES('first','demo',1,'tool','stamp','{}',0,'ai_build')""")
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



def test_all_slots_are_shared():
    from app.tool_controller import NETWORK,TOOL,free_slot,CAP
    limits=dict(memory=2**33,available=2**32,disk=2**32)
    held={}
    for i in range(CAP):
        k=free_slot("n",set(held),held,NETWORK,**limits)
        assert k and k not in held
        held[k]=NETWORK
    assert free_slot("n",set(held),held,TOOL,**limits) is None
    del held["n2"]
    assert free_slot("n",set(held),held,NETWORK,**limits)=="n2"

def test_direct_preview_boundaries():
    import base64
    from types import SimpleNamespace
    from app import tool_access
    from app.sheets_mcp_client import SheetsMcpError
    rt=SimpleNamespace(live_media={})
    job=dict(turn_id="t",session_id="s",owner_id="o",channel="general",job_id="j")
    data=base64.b64encode(b"\xff\xd8\xffsample\xff\xd9").decode()
    assert tool_access.publish(rt,job,{"content":data})=={"published":True}
    assert rt.live_media["o","s","t"][2]==data
    for args in ({"content":"bad"},{"content":data,"url":"x"},{"content":data*30000}):
        with pytest.raises(SheetsMcpError):tool_access.publish(rt,job,args)
    with pytest.raises(SheetsMcpError):tool_access.publish(rt,job|{"channel":"service:1"},{"content":data})


@pytest.mark.asyncio
async def test_media_registration_and_scope(server):
    target="/v1/admin/keys/first/secure-targets"
    assert (await server.put(target,headers=KEY,json={})).status_code in (403,404,405)
    assert (await server.get("/v1/sessions/other/turns/other/live-frame",headers=OTHER)).json()=={"active":False}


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
    assert (await server.put(path,headers=browser)).status_code in (403,404,405)
    assert (await server.put(path,headers=browser|{"Origin":"https://other.invalid"})).status_code in (403,404,405)
    assert (await server.get("/v1/admin/sdk",headers=browser)).status_code in (403,404,405)
    monkeypatch.setattr("app.main.RATE_LIMIT",10)
    for _ in range(16):
        frame=await server.get("/v1/sessions/demo/turns/id/live-frame",headers=browser)
        assert frame.headers["cache-control"]=="no-store"
    assert (await server.get(url,headers=browser)).is_success



@pytest.mark.asyncio
async def test_builtin_sdk_details_and_owner_policy(server):
    from app import sdk_catalog
    url = "/v1/tool-library/sdk"

    async def catalog(headers):
        response = await server.get(url, headers=headers)
        assert response.is_success
        return {item["name"]: item for item in response.json()["items"]}

    assert (await server.get(url)).status_code in (401, 403)
    original = await catalog(KEY)
    assert set(original) == set(caps.SDK) == set(sdk_catalog.DETAILS)
    for name, item in original.items():
        assert item["kind"] == "builtin" and item["contract"] == caps.SDK[name]
        assert item["description"] and item["policy"]
        assert ("관리형 서비스" in item["channels"]) == (name in caps.SERVICE)
        assert item["first_use"] == (name.startswith("gateway.file.") or name == "gateway.network")
    assert (await server.put("/v1/tool-library/first-use", headers=KEY, json=["gateway.progress"])).is_success
    changed = await catalog(KEY)
    assert [name for name, item in changed.items() if item["first_use"]] == ["gateway.progress"]
    assert (await catalog(OTHER)) == original


def test_settings_paths_in_runtime_guidance():
    from app import secure_actions, tool_development, general_context
    vault_path = "설정 → Tool 및 Secret → Secret 및 Key"
    sdk_path = "설정 → Tool 및 Secret → Gateway SDK"
    assert vault_path in general_context._default_agent
    assert vault_path in secure_actions.SPEC["description"]
    assert sdk_path in tool_development.SPEC["description"]
    guidance = tool_development.guidance([secure_actions.SPEC, tool_development.SPEC])
    assert vault_path in guidance and sdk_path in guidance
