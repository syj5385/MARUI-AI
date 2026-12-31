import asyncio
import json
import uuid
import pytest
from app import secure_actions, skill_files, tool_history, tool_development, vault, tool_io
from app.main import CHAT_COOKIE
from app.sheets_mcp_client import SheetsMcpError
from app.store import encoded
from test_gateway import KEY, OTHER, server, session, wait_status
from test_tool_execution import save
from test_tool_extensions import file_candidate
from test_upload_formats import file, locked_book
from test_vault import candidate, modify, binding


def make(mode,change=False):
    spec=candidate() if mode=="session" else file_candidate()
    if mode!="mixed":
        spec["secret_fields"]=spec["secret_fields"][1:]
    if mode=="previous":
        spec["input_schema"]["properties"]["device"]["enum"]=["device"]
        spec["tests"][0]["input"]["device"]="device"
    if mode!="legacy":
        spec["secret_fields"][-1]["binding"]="session" if mode=="session" else "attachment"
    if change:
        spec["source"]+="\n# revised"
    return tool_development.make("first",spec)


def test_bad_binding():
    for kind in ["attachment","unknown",None]:
        spec=candidate()
        spec["secret_fields"][-1]["binding"]=kind
        with pytest.raises(SheetsMcpError,match="invalid_secret_contract"):
            tool_development.make("first",spec)


async def approve(server,path,decision):
    for _ in range(150):
        approvals=server.gateway.approvals.pending_for(path.split("/")[-1],scopes=["general_other"])
        if approvals:break
        await asyncio.sleep(.025)
    assert approvals,(await server.get(path,headers=KEY)).text
    a,=approvals
    assert a["vault_confirmation"] and a["single_use"] and "임시 비밀값" in a["title"]
    assert not await server.gateway.approvals.decide_specific("first",path.split("/")[-1],a["id"],"tool_auto")
    assert (await server.post(path+"/approvals/"+a["id"],headers=KEY,json={"decision":decision})).is_success
    return await wait_status(server,path,"completed")


@pytest.mark.asyncio
@pytest.mark.parametrize("mode",["previous","attachment","legacy","session","mixed"])
async def test_private_card(server,monkeypatch,mode,request):
    path=(await session(server))
    sid=path.split("/")[-1]
    db=server.gateway.db
    runtime=db.tool_runtime
    script=make(mode)
    if mode=="previous":
        async with db.tx():
            await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",(sid,"general",script.name,encoded(script.skill)))
            await db.run("INSERT INTO temporary_scripts VALUES(?,?,?,?)",(sid,script.tool_id,script.version,encoded(script.skill)))
    else:
        async with db.tx():
            await skill_files.save(db,"first",1,[script.skill],notify=False)
            await tool_history.record(db,"first",1,[script.skill],"test")
        cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
        assert (await save(server,cfg,{script.tool_id:{"links":["general"],"key":"on_demand"}})).is_success
    if mode in ("mixed","legacy"):
        persistent={"username":"demo"} if mode=="mixed" else {"password":"permanent"}
        await modify(db,"first","bind",**binding(script,"device"),values=persistent,label="test")
    snapshot=await vault.catalog(db,"first")
    if mode not in ("mixed","legacy"):
        assert not snapshot["tools"]
    calls=[]
    monkeypatch.setattr(runtime,"loop",asyncio.get_running_loop().create_future())
    request.addfinalizer(lambda:setattr(runtime,"loop",None))
    async def wait(jid,owner,*a,**kw):
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(jid,))
        cb=runtime.callbacks[jid]
        async with db.tx():
            values=await vault.supply(db,job,script,{"device":"device"})
            for change in ({"device":"another"},):
                with pytest.raises(SheetsMcpError):
                    await vault.supply(db,job,script,change)
        if mode!="session":
            async def read(name):
                return await tool_io.operate(runtime,job,cb,"gateway.file.input",{"name":name})
            assert (await read("same.xlsx"))["encrypted"]
            with pytest.raises(SheetsMcpError):
                await read("other.txt")
        calls.append(values)
        async with db.tx():
            await db.run("UPDATE tool_jobs SET finished=1,status='completed' WHERE job_id=?",(jid,))
        return {"ok":True}
    monkeypatch.setattr(runtime,"wait",wait)
    headers={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    headers["Cookie"]=f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"
    async def enroll():
        args=dict(tool_id=script.tool_id,version=script.version,target="device")
        payload={}
        if mode!="session":
            payload["attachments"]=[file("document","same.xlsx",locked_book()),dict(kind="text",name="other.txt",text="abc")]
        message="test-secure-native "+encoded(dict(args,binding="attachment") if mode=="legacy" else args)
        if mode=="previous":
            # First turn holds the encrypted upload. A later user request supplies only its exact ref.
            original=await server.post(path+"/chat",headers=KEY,json=dict(payload,message="chat-upload:{}"))
            ref=original.json()["turn_id"]+"/upload/0"
            message="test-secure-native "+encoded({"attachment_ref":ref})
            payload={"show_intent":True, "intent_parent":original.json()["turn_id"]}
        result=await server.post(path+"/chat",headers=KEY,json=dict(payload,message=message))
        data=result.json()
        assert data.get("message",{}).get("attachments"),data
        url=data["message"]["attachments"][0]["url"]
        assert (await server.get(url+"/controls",headers=OTHER)).status_code==404
        info=(await server.post(url+"/secure/challenge",headers=headers)).json()
        assert info.get("temporary") and "items" not in info,info
        if mode=="previous":
            assert info["temporary"]["ref"]==ref and info["temporary"]["name"]=="same.xlsx"
            assert not calls and not await db.one("SELECT 1 FROM temporary_secrets WHERE cipher IS NOT NULL")
            assert not await db.one("SELECT 1 FROM tool_jobs")
        marker=uuid.uuid4().hex
        body=dict(args,nonce=info["nonce"],revision=info["revision"],action="temporary",
                  values={"password":marker},confirm=True)
        for change in (dict(action="bind"),dict(target="other"),dict(item="test"),dict(mode="auto")):
            res=await server.post(url+"/secure/deliver",headers=headers,json=body|change)
            assert not res.is_success and marker not in res.text
        results=await asyncio.gather(*(server.post(url+"/secure/deliver",headers=headers,json=body) for _ in range(2)))
        assert sorted(r.status_code for r in results)==[200,409],results[0].text
        receipt=next(r.json() for r in results if r.is_success)
        assert receipt["temporary"]==info["temporary"]
        run=path+"/turns/"+receipt["resume_turn"]
        done=await approve(server,run,"allow")
        resumed=(await server.get(path+"/history",headers=KEY)).json()["data"][-1]
        assert resumed["input"] is None
        root = payload.get("intent_parent", data["turn_id"])
        assert resumed["intent_parent"] == done["intent_parent"] == receipt["intent_parent"] == root
        assert json.loads(done["message"]["content"])=={"ok":True},done
        expected={"password":marker}
        if mode=="mixed":expected["username"]="demo"
        assert calls[-1]==expected
        assert marker not in (await server.get(url+"/controls",headers=headers)).text
        for table in ("temporary_secrets","vault_cards","vault_items","events","turns","tool_jobs","reply_artifacts"):
            assert marker not in str(await db.all("SELECT * FROM "+table))
        return data["turn_id"]+"/upload/0"
    ref=await enroll()
    assert (await vault.catalog(db,"first"))["revision"]==snapshot["revision"]
    if mode=="attachment":
        await enroll()
        assert calls[0]!=calls[1]
        fork=await server.post(path+"/fork",headers=KEY,json={})
        assert fork.is_success,fork.text
        other=fork.json()["session_id"]
        assert not await db.one("SELECT 1 FROM vault_cards WHERE sid=?",(other,))
        assert await db.one("SELECT 1 FROM chat_uploads JOIN turns USING(turn_id) WHERE session_id=?",(other,))
        payload={"message":"retry-secure-file "+ref}
        r=await server.post("/v1/sessions/"+other+"/chat",headers=KEY,json=payload)
        assert json.loads(r.json()["message"]["content"])["error"]=="attachment_unavailable"
        old=script
        script=make(mode,True)
        script.skill["id"]=old.skill["id"]
        script=next(tool_history.scripts("first",[script.skill]))
        assert old.tool_id==script.tool_id and old.version!=script.version
        async with db.tx():
            await skill_files.save(db,"first",2,[script.skill],notify=False)
            await tool_history.record(db,"first",2,[script.skill],"new")
        for decision in ("deny","allow"):
            r=await server.post(path+"/chat",headers=KEY,json=payload|{"async":True})
            done=await approve(server,path+"/turns/"+r.json()["turn_id"],decision)
            assert len(calls)==2+int(decision=="allow"),done
        assert calls[2]==calls[0]
        async with db.tx():
            await db.run("DELETE FROM chat_uploads WHERE turn_id=?",(ref.split("/")[0],))
            assert (await db.one("SELECT count(*) n FROM temporary_secrets"))["n"]==1
    if mode=="session":
        await enroll()
        assert (await db.one("SELECT count(*) n FROM temporary_secrets WHERE cipher IS NOT NULL"))["n"]==1
    assert (await server.delete(path,headers=KEY)).is_success
    assert not await db.one("SELECT 1 FROM temporary_secrets")
    assert not await db.one("SELECT 1 FROM temporary_secret_jobs")
    assert len((await vault.catalog(db,"first"))["items"])==len(snapshot["items"])


@pytest.mark.asyncio
async def test_session_restart_and_binding_boundaries(tmp_path,monkeypatch):
    from app import keys, temporary_secrets as temporary
    from app.store import Store
    monkeypatch.setenv("GATEWAY_KEY_COPY_DIR",str(tmp_path/"keys"))
    db=Store(tmp_path/"db")
    await db.open()
    marker=uuid.uuid4().hex
    try:
        async with db.tx():
            owner,_=await keys.issue(db,"temporary",default_instructions="개인 지침")
            script=make("session")
            script=next(tool_history.scripts(owner,[script.skill]))
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds,instructions)
                VALUES('original',?,'test','idle',0,0,0,300,'세션 지침')""",(owner,))
            await db.run("""INSERT INTO turns(turn_id,session_id,request_id,status,input,created_at)
                VALUES('source','original','source','completed','"request"',0)""")
            await db.run("INSERT INTO session_tools VALUES(?,?,?,?)",("original","general",script.name,encoded(script.skill)))
            await db.run("INSERT INTO temporary_scripts VALUES(?,?,?,?)",("original",script.tool_id,script.version,encoded(script.skill)))
            await db.run("INSERT INTO vault_cards VALUES(?,?,?,?,?,?,?,?,1)",
                         ("card",owner,"original","source",script.tool_id,script.version,"device","rev"))
            card=await db.one("SELECT * FROM vault_cards")
            tool=next(t for t in (await secure_actions.available(db,owner,"original"))["tools"] if t["id"]==script.tool_id)
            await temporary.create(db,"card",dict(binding="session",source="source",upload_id=None,ref=None,
                                   name=None,shape=temporary.shape(tool["fields"]),revision="temp"))
            await temporary.store(db,card,tool,await temporary.metadata(db,"card"),
                 dict(action="temporary",target="device",tool_id=script.tool_id,version=script.version,
                      nonce="submitted",revision="rev",confirm=True,values={"password":marker}))
            await keys.rotate(db,owner)
        await db.db.close()
        db=Store(tmp_path/"db")
        await db.open()
        async with db.tx():
            assert (await db.one("SELECT instructions FROM sessions"))["instructions"]=="세션 지침"
            guidance=db.general_context.instructions(owner)
            assert guidance == "개인 지침"
            guide = db.general_context.markdown(owner, "instructions/attachments.md")
            assert guide.count("For opening passwords") == 1
            assert guide.count("For a previously attached file") == 1
            await db.run("""INSERT INTO turns(turn_id,session_id,request_id,status,input,created_at)
                VALUES('retry','original','retry','running','"retry"',1)""")
            turn=dict(owner_id=owner,session_id="original",turn_id="retry")
            assert await temporary.for_turn(db,turn,script,"device")=="card"
            assert not await temporary.for_turn(db,turn,script,"another")
            assert not await temporary.for_turn(db,turn|{"session_id":"fork"},script,"device")
            async def get(channel="general",**changes):
                opts=dict(session="original",turn_id="retry",cid="card")|changes
                return await vault.resolve(db,owner,script,{"device":"device"},channel,**opts)
            auth=await get()
            assert auth["ask"] and (await temporary.supply(db,owner,auth))=={"password":marker}
            # Move the same session tool into the library. Only the credential survives.
            await db.run("DELETE FROM session_tools WHERE session_id='original'")
            await db.run("DELETE FROM temporary_scripts WHERE session_id='original'")
            await skill_files.save(db,owner,1,[script.skill],notify=False)
            await tool_history.record(db,owner,1,[script.skill],"promote")
            await db.run("INSERT INTO tool_rules(owner_id,revision,rules) VALUES(?,1,?)",
                         (owner,encoded({script.tool_id:{"links":["general"]}})))
            new=await get()
            assert new["ask"] and new["proof"]!=auth["proof"]
            assert (await temporary.supply(db,owner,new))=={"password":marker}
            for kw in [dict(channel="service:test"),dict(channel="service:foreign"),dict(schedule=True),
                       dict(session="fork"),dict(turn_id="source"),dict(cid=None)]:
                with pytest.raises(SheetsMcpError):
                    await get(**kw)
            await db.run("INSERT INTO document_resets VALUES('retry')")
            with pytest.raises(SheetsMcpError,match="temporary_secret_expired"):
                await get()
            await db.run("UPDATE turns SET status='completed'")
            assert await keys.revoke(db,owner)
            assert not await db.one("SELECT 1 FROM temporary_secrets")
    finally:
        await db.db.close()


def test_initial_attachment_target_is_never_guessed():
    tool=dict(id="test",name="test",file_input=True,version="v",binding="attachment",
              fields=[dict(binding="attachment",kind="password")],target="account",
              target_schema={"type":"string","const":"fixed"})
    choose=secure_actions.first_attachment_card
    ref="turn_previous/upload/0"
    assert choose([tool],ref)==dict(tool_id="test",version="v",attachment_ref=ref,
                                    target="fixed",binding="attachment")
    for schema in ({"type":"string"},{"type":"string","enum":["a","b"]}):
        result=choose([dict(tool,target_schema=schema)],ref)
        assert result["error"]=="attachment_binding_required" and result["attachment_ref"]==ref
    assert choose([tool,dict(tool,id="second")],ref)["error"]=="attachment_binding_required"
    assert choose([dict(tool,file_input=False)],ref)["error"]=="attachment_tool_required"
    assert choose([dict(tool,fields=[{"kind":"api_key"}])],ref)["error"]=="attachment_tool_required"
