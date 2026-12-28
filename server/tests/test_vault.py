import asyncio, copy, json, pytest
from app import secret_contract as spec, tool_development as dev, tool_testing
from app.sheets_mcp_client import SheetsMcpError

def candidate():
    raw=copy.deepcopy(spec.CONTRACT)
    raw.pop('kinds')
    return dict(raw, name="device_check",description="Check device",source="""def run(job,operation):
    if not operation('gateway.network')['live']:
        return {'ok':operation('gateway.secret',field='password')['value']=='synthetic-fixture'}
    return {'ok':bool(operation('gateway.secret',field='password')['value'])}""")

def test_contract():
    script=dev.make("demo",candidate())
    env={"OperationError":RuntimeError}
    exec(tool_testing.HARNESS,env)
    assert env['run'](dict(fields=['password'],files=tool_testing.sources(script),permissions=['gateway.network'],
        mocks=candidate()['mocks'],name=script.name,inputs=[{'device':'fixture'}]))['values']==[{'ok':True}]
    for change in [dict(target_field="other"), dict(secret_fields=[]),dict(secret_fields=[dict(spec.CONTRACT["secret_fields"][0],value="no")])]:
        with pytest.raises(SheetsMcpError,match="invalid_secret_contract"):
            dev.make("demo",candidate()|change)

def test_path():
    raw=candidate()
    raw["tests"][0]["expected"]["ok"]="wrong"
    with pytest.raises(SheetsMcpError,match="test_example_required") as exc:
        dev.make("demo",raw)
    assert exc.value.detail=={"path":"tests[0].expected.ok","expected":"boolean"}

from app import vault, keys, skill_files, tool_history
from app.store import Store

async def install(db):
    async with db.tx():
        owner,_=await keys.issue(db,"vault",general_tools=True)
        script=dev.make(owner,candidate())
        await skill_files.save(db,owner,1,[script.skill],notify=False)
        await tool_history.record(db,owner,1,[script.skill],"test")
    return owner,script

async def modify(db,o,action,**kw):
    async with db.tx():
        snapshot=await vault.catalog(db,o)
        return await vault.change(db,o,dict(action=action,revision=snapshot['revision'],**kw))

def binding(s,target="cam"):
    return dict(scope="chat",tool_id=s.tool_id,version=s.version,target=target,mode="auto")

@pytest.mark.asyncio
async def test_vault_persistence(tmp_path,monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    try:
        o,s=await install(db)
        other,_=await install(db)
        raw=dict(username="fixture-user",password="fixture-secret")
        item=(await modify(db,o,"bind",**binding(s),values=raw,label="device"))["item"]
        await modify(db,o,"bind",**binding(s,"cam2"),item=item)
        args={"device":"cam"}
        first=await vault.resolve(db,o,s,args,"general")
        assert not first["ask"] and (await vault.resolve(db,o,s,args,"general"))["item"]==item
        assert not (await vault.catalog(db,other))["items"]
        assert "fixture-secret" not in json.dumps(await vault.catalog(db,o))
        assert b"fixture-secret" not in (await db.one("select cipher from vault_items"))["cipher"]
        with pytest.raises(SheetsMcpError):
            await vault.resolve(db,o,s,args,"service:other")
        async with db.tx():await keys.rotate(db,o)
        await db.db.close()
        db=Store(tmp_path/"db")
        await db.open()
        assert (await vault.resolve(db,o,s,args,"general"))==first
        await modify(db,o,"replace",item=item,values={"password":"second-fake"},confirm=True)
        new=await vault.resolve(db,o,s,args,"general")
        assert not new["ask"] and new["proof"]!=first["proof"]
        await modify(db,o,"replace",item=item,values={"username":"another"},confirm=True)
        with pytest.raises(SheetsMcpError,match="vault_review_required"):
            await vault.resolve(db,o,s,args,"general")
        with pytest.raises(SheetsMcpError):await modify(db,o,"delete",item=item)
        await modify(db,o,"delete",item=item,confirm=True)
        assert not (await vault.catalog(db,o))["links"]
    finally:
        await db.db.close()

@pytest.mark.asyncio
async def test_service_isolation_change_and_revocation(tmp_path,monkeypatch):
    from cryptography.fernet import InvalidToken
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    try:
        o,s=await install(db)
        async with db.tx():
            for rid in ["living","office"]:
                await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds)
                    VALUES(?,?,'test','idle',0,0,0,3600)""",(rid,o))
                await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at,ubuntu_runner)
                    VALUES(?,?,?,?,'test',0,0,1)""",(rid,o,rid,rid))
                await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES(?,?)",
                             (rid,json.dumps([s.skill["id"]])))
        raw={"username":"fake","password":"fake-only"}
        item=(await modify(db,o,"bind",**binding(s),values=raw,label="shared"))["item"]
        with pytest.raises(InvalidToken):
            vault.cipher(db,"different").decrypt((await db.one("SELECT cipher FROM vault_items"))["cipher"])
        args={"device":"cam"}
        stale=await vault.catalog(db,o)
        for rid in ["living","office"]:
            opts=binding(s)|dict(scope="service:"+rid,mode="conditional",conditions={"field":"device","equals":"cam"})
            await modify(db,o,"bind",**opts,item=item)
            assert not (await vault.resolve(db,o,s,args,"service:"+rid))["ask"]
            with pytest.raises(SheetsMcpError):await vault.resolve(db,o,s,args,"service:"+rid,schedule=True)
        with pytest.raises(SheetsMcpError,match="vault_changed"):
            await vault.change(db,o,dict(revision=stale["revision"],action="delete",confirm=True,item=item))
        async with db.tx():await db.run("DELETE FROM managed_services WHERE registration_id='living'")
        with pytest.raises(SheetsMcpError):await vault.resolve(db,o,s,args,"service:living")
        assert (await vault.resolve(db,o,s,args,"service:office"))["item"]==item
        async with db.tx():await skill_files.save(db,o,2,[],notify=False)
        data=await vault.catalog(db,o)
        assert not data["links"] and data["items"][0]["id"]==item
        async with db.tx():assert await keys.revoke(db,o)
        assert not await db.one("SELECT 1 FROM vault_items")
    finally:
        await db.db.close()


def test_guard_rejects_nested_echoes():
    import base64
    from app.private_output import guard
    value="synthetic&password"
    check=guard({"password":value})
    check({"ok":True,"info":"authentication failed"})
    for obj in [{"error":value},{"operation":"gateway.progress","arguments":{"current":value}},
                {"_attachments":[{"content":base64.b64encode(("prefix"+value).encode()).decode()}]},
                {"frame":"synthetic%26password"}]:
        with pytest.raises(ValueError,match="private_output"):check(obj)


from test_gateway import server, KEY, OTHER


@pytest.mark.asyncio
async def test_settings_only_standalone_create(server):
    from app.main import CHAT_COOKIE
    origin = {"Origin":"https://test", "X-Chat-Client":"web", "X-Forwarded-Proto":"https"}
    login = await server.post("/v1/browser/login", headers=origin | KEY)
    headers = origin | {"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    path = vault.PATH
    original = (await server.get(path, headers=headers)).json()
    fields = [{"id":kind, "kind":kind} for kind in spec.KINDS]
    body = dict(action="create", label="보관함", revision=original["revision"], fields=fields,
                values={kind:"private-fixture-"+kind for kind in spec.KINDS})
    async def post(**kw):
        response = await server.post(path, headers=headers, json=body | kw)
        assert "private-fixture" not in response.text
        return response
    assert not (await server.post(path, headers=origin | KEY, json=body)).is_success
    for invalid in [[], fields*2, [fields[0]]*2, [dict(id="a",kind="other")],
                    [dict(fields[0], value="private-fixture")], [dict(fields[0],id="a b")]]:
        assert not (await post(fields=invalid)).is_success
    assert not (await post(values={})).is_success
    assert (await post()).is_success
    assert (await post()).status_code == 409
    snapshot = await server.get(path, headers=headers)
    assert "no-store" in snapshot.headers.get_list("cache-control") and "private-fixture" not in snapshot.text
    data = snapshot.json()
    assert data["links"] == original["links"] and len(data["items"]) == 1
    assert data["items"][0]["last_use"] is None
    assert not (await server.get(path,headers=origin | OTHER)).json()["items"]
    assert not await server.gateway.db.one("SELECT 1 FROM tool_jobs")


@pytest.mark.asyncio
async def test_map_existing_fields_per_link(tmp_path, monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    try:
        owner,script=await install(db)
        fields=[dict(id="login",kind="username"),dict(id="pin",kind="password"),dict(id="extra",kind="api_key")]
        values={"login":"test-user","pin":"synthetic-credential","extra":"unrelated"}
        item=(await modify(db,owner,"create",label="기기",fields=fields,values=values))["item"]
        link=binding(script)|dict(item=item)
        mapping={"username":"login","password":"pin"}
        for invalid in [{}, dict(mapping,password="extra"),dict(mapping,other="extra"),dict(mapping,password="bad")]:
            with pytest.raises(SheetsMcpError):
                await modify(db,owner,"bind",**link,mapping=invalid)
        await modify(db,owner,"bind",**link,mapping=mapping)
        snapshot=await vault.catalog(db,owner)
        assert snapshot["links"][0]["mapping"]==mapping
        await modify(db,owner,"policy",links=[snapshot["links"][0]["revision"]],mode="ask")
        await db.db.close()
        db=Store(tmp_path/"db")
        await db.open()
        args={"device":"cam"}
        auth=await vault.resolve(db,owner,script,args,"general")
        assert auth["ask"]
        async with db.tx():
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds)
                VALUES('s',?,'test','idle',0,0,0,3600)""",(owner,))
            await db.run("""INSERT INTO tool_jobs(job_id,owner_id,session_id,request_id,tool_id,version,name,channel,
                backend,priority,created,expires,timeout,status,approval,background,bridge)
                VALUES('job',?,'s','r',?,?,'test','general','codex',0,0,100,60,'running','ok',0,0)""",
                (owner,script.tool_id,script.version))
            await db.run("INSERT INTO vault_jobs VALUES('job',?)",(auth["proof"],))
            job=await db.one("SELECT * FROM tool_jobs WHERE job_id='job'")
            assert await vault.supply(db,job,script,args)=={"username":"test-user","password":"synthetic-credential"}
        assert (await vault.catalog(db,owner))["items"][0]["last_use"]
        await modify(db,owner,"bind",**binding(script),label="두번째",values=dict(username="other",password="secret"))
        assert not await db.one("SELECT 1 FROM vault_field_maps")
        with pytest.raises(SheetsMcpError,match="vault_changed"):
            await vault.supply(db,job,script,args)
        await modify(db,owner,"bind",**link,mapping=mapping)
        await modify(db,owner,"delete",item=item,confirm=True)
        assert not await db.one("SELECT 1 FROM vault_field_maps")
    finally:
        await db.db.close()


@pytest.mark.asyncio
async def test_move_vault_link_requires_fresh_revision_and_free_destination(tmp_path,monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    try:
        owner,script=await install(db)
        item=(await modify(db,owner,"bind",**binding(script),label="계정",values={"username":"a","password":"b"}))["item"]
        await modify(db,owner,"bind",**binding(script,"other"),item=item)
        original=await vault.catalog(db,owner)
        link=next(l for l in original["links"] if l["target"]=="cam")
        for target,revision,error in [("other",link["revision"],"vault_link_exists"),
                                       ("other",None,"vault_link_exists"),("new","stale","vault_changed")]:
            with pytest.raises(SheetsMcpError,match=error):
                await modify(db,owner,"bind",**binding(script,target),item=item,edit_link=revision,confirm=True)
            assert await vault.catalog(db,owner)==original
        async with db.tx():
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds)
                VALUES('svc',?,'test','idle',0,0,0,3600)""",(owner,))
            await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,session_id,model,created_at,updated_at,ubuntu_runner)
                VALUES('svc',?,'svc','svc','test',0,0,1)""",(owner,))
            await db.run("INSERT INTO managed_service_profiles(registration_id,skill_ids) VALUES('svc',?)",
                         (json.dumps([script.skill["id"]]),))
        change=binding(script,"new")|dict(scope="service:svc",mode="ask",edit_link=link["revision"],confirm=True)
        await modify(db,owner,"bind",**change,item=item)
        data=await vault.catalog(db,owner)
        assert {(l["target"],l["scope"]) for l in data["links"]}=={("other","chat"),("new","service:svc")}
        assert (await vault.resolve(db,owner,script,{"device":"new"},"service:svc"))["ask"]
        with pytest.raises(SheetsMcpError,match="credential_required"):
            await vault.resolve(db,owner,script,{"device":"cam"},"general")
    finally:
        await db.db.close()


@pytest.mark.asyncio
async def test_interactive_copy_cannot_run_unattended(tmp_path,monkeypatch):
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    try:
        owner,script=await install(db)
        item=(await modify(db,owner,"bind",**(binding(script)|{"mode":"ask"}),
            values=dict(username="fixture-user",password="fixture-secret"),label="device"))["item"]
        async with db.tx():
            await db.run("INSERT INTO vault_interactive_items VALUES(?,?)",(owner,item))
        args={"device":"cam"}
        auth=await vault.resolve(db,owner,script,args,"general")
        assert auth["interactive"] and auth["ask"]
        with pytest.raises(SheetsMcpError,match="vault_interactive_required"):
            await vault.resolve(db,owner,script,args,"general",schedule=True)
    finally:
        await db.close()
