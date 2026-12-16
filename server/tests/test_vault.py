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
        assert not first["ask"] and (await vault.resolve(db,o,s,args,"instant"))["item"]==item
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
