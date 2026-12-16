"""Review, consent and installation must converge with either registration setting."""
import json
import asyncio
from app import web_login
from app.backend import BackendError
import pytest

from app import tool_capabilities, tool_testing
from test_gateway import KEY, server
from test_tool_development import ARGS, context


@pytest.mark.asyncio
@pytest.mark.parametrize('channel',['general', 'instant', 'service'])
@pytest.mark.parametrize('automatic',[False,True])
@pytest.mark.parametrize("action",["resume","submit"])
@pytest.mark.parametrize("consent",[False,True])
async def test_install_after_capability_review(server, monkeypatch, channel, automatic, action, consent):
    flow=await context(server,channel)
    if channel=='service':
        from types import SimpleNamespace
        flow.bridge=SimpleNamespace(bind=lambda skill,ops:ops)
    async with flow.db.tx():
        await flow.db.run("INSERT OR REPLACE INTO tool_development_settings VALUES('first', 3, ?)", (int(automatic),))
    with monkeypatch.context() as m:
        m.delitem(tool_capabilities.SDK,'gateway.runtime')
        ticket=await flow.handle(dict(action='request_capability', capability='gateway.runtime',
                                      name=ARGS['name'], reason='Read sandbox limits'))
        response=await server.post('/v1/admin/tool-requests/'+ticket['id']+'/reviewed',headers=KEY)
        assert response.is_success
    candidate=dict(ARGS,action=action,request_id=ticket['id'], operations=['gateway.runtime'],
                   mocks={'gateway.runtime':{'memory_mib':256}},
                   source="def run(job,operation): return {'sum':operation('gateway.runtime')['memory_mib']}",
                   tests=[{'input':{'n':1},'expected':{'sum':256}}])
    events=[]
    async def approve(*a,**kwargs):
        events.append('approve')
        other, reply = await flow.call(candidate)
        assert not other and json.loads(reply)["error"]=="installation_in_progress"
        return consent
    async def verify(*args):
        events.append('verify')
    monkeypatch.setattr(flow.gateway.approvals,'request',approve)
    monkeypatch.setattr(tool_testing,'verify',verify)
    await flow.handle({'action':'search'})
    ok, raw=await flow.call(candidate)
    result=json.loads(raw)
    state=(await flow.handle({'action':'requests'}))['requests'][0]['status']
    receipts=(await flow.handle({'action':'proposals'}))['proposals']
    assert len(receipts)==1 and receipts[0]['id']==result['proposal_id']
    assert ok == consent, result
    if consent:
        assert events==['approve','verify'] and state=='verified'
        assert result['verified'] and result['status']==receipts[0]['status']=='installed'
        assert receipts[0]['tool_id']==result['tool_id']
        await flow.handle({'action':'search'})
        second, raw2 = await flow.call(candidate)
        assert second and json.loads(raw2)['proposal_id']==result['proposal_id'] and json.loads(raw2)['replayed']
        assert events==['approve','verify']
        proposals=(await flow.handle({'action':'proposals'}))['proposals']
        assert sum(p['status']=='installed' for p in proposals)==1
        if channel=='service':
            profile=await flow.db.one("SELECT skill_ids FROM managed_service_profiles WHERE registration_id='rid'")
            assert len(json.loads(profile['skill_ids']))==1
    else:
        assert events==['approve'] and state=='reviewed'
        assert result['status']==receipts[0]['status']=='rejected'
    again, repeated = await flow.call(candidate)
    assert again == consent and json.loads(repeated)["replayed"]
    assert json.loads(repeated)["proposal_id"] == result["proposal_id"]
    changed, error = await flow.call(dict(candidate,source=candidate["source"]+"\n"))
    assert not changed and json.loads(error)["error"]=="tool_binding_changed"
    proposals=(await flow.handle({'action':'proposals'}))['proposals']
    assert len(proposals)==1 and proposals[0]["request_id"]==ticket["id"]
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")


@pytest.mark.asyncio
async def test_verify_preserves_sessions(server):
    db=server.gateway.db
    login=web_login.WebLogin(db)
    await web_login.set_password(db,"example-fixture")
    await login.verify_password("example-fixture")
    assert not login.sessions
    existing=await login.login("example-fixture")
    before=dict(login.sessions)
    await login.verify_password("example-fixture")
    assert before == login.sessions
    await login.authorize(existing)
    with pytest.raises(BackendError):
        await login.verify_password("incorrect")
    assert before == login.sessions and len(login.attempts)==1

@pytest.mark.asyncio
async def test_change_between_check_and_commit(server):
    db=server.gateway.db
    login=web_login.WebLogin(db)
    await web_login.set_password(db,"example-fixture")
    verified=await login.verify_password("example-fixture")
    await web_login.set_password(db,"replacement-fixture")
    async with db.tx():
        assert not await db.one("SELECT 1 FROM web_admin WHERE id=1 AND salt=?", (verified,))
    assert not login.sessions

@pytest.mark.asyncio
async def test_cancelled_authentication(server):
    db=server.gateway.db
    login=web_login.WebLogin(db)
    await web_login.set_password(db,"example-fixture")
    async with login.password_check:
        task=asyncio.create_task(login.verify_password("example-fixture"))
        async with asyncio.timeout(2):
            while not login.attempts:
                await asyncio.sleep(.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not login.sessions

@pytest.mark.asyncio
async def test_limits_shared(server):
    db=server.gateway.db
    login=web_login.WebLogin(db)
    await web_login.set_password(db,"example-fixture")
    for _ in range(web_login.LOGIN_LIMIT):
        login.attempts.append(web_login.time.monotonic())
    for fn in [login.login, login.verify_password]:
        with pytest.raises(BackendError) as err:
            await fn("example-fixture")
        assert err.value.code=="web_login_rate_limit"
    assert not login.sessions


from test_gateway import OTHER
from app import extension_flow

async def create_request(server,channel="general"):
    flow=await context(server,channel)
    args=dict(action="request_capability",capability="gateway.example",name="example",reason="Read a mock sample")
    ticket=await flow.handle(args)
    assert ticket==await flow.handle(args)
    return flow,ticket

@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant","service"])
async def test_original_card_and_notice(server,channel):
    flow,ticket=await create_request(server,channel)
    db=flow.db
    sid=flow.turn["session_id"]
    rid=ticket["id"]
    path=f"/v1/sessions/{sid}/turns/"+ticket["card_turn"]
    assert (await server.get(path,headers=OTHER)).status_code==404
    before=await server.get(path,headers=KEY)
    card=before.json()["extension"]
    assert card["revision"]==1 and card["actions"]==["develop","reject"]
    if channel!="instant":
        instant=await server.post("/v1/sessions/instant",headers=KEY)
        iid=instant.json()["session_id"]
        notice=(await extension_flow.get(db,rid))["notice_turn"]
        link=(await server.get(f"/v1/sessions/{iid}/turns/{notice}",headers=KEY)).json()["extension"]
        assert link==dict(link=True,session_id=sid,turn_id=ticket["card_turn"],revision=1,label=card["label"])
    else:
        assert not (await extension_flow.get(db,rid))["notice_turn"]
    assert (await db.one("SELECT COUNT(*) AS n FROM automation_messages WHERE kind='tool_extension'"))["n"]==1
    body=dict(action="develop",request_id=rid,revision=1)
    url=tool_capabilities.PATH
    assert (await server.post(url,headers=OTHER,json=body)).status_code==404
    answers=await asyncio.gather(*(server.post(url,headers=KEY,json=body) for _ in range(2)))
    assert sorted(r.status_code for r in answers)==[200,409]
    assert (await server.post("/v1/admin/tool-requests/"+rid+"/reviewed",headers=KEY)).status_code==409
    for _ in range(2):
        item=(await server.get(path,headers=KEY)).json()["extension"]
        assert item["state"]=="queued" and item["revision"]==2
    assert len(await db.all("SELECT * FROM extension_events"))==2
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
    assert not (await server.get(path,headers=KEY)).json()["extension"]["actions"]
    assert (await server.post(url,headers=KEY,json=dict(body,action="cancel",revision=2))).status_code==403

@pytest.mark.asyncio
@pytest.mark.parametrize("action",["deploy","decline"])
async def test_bound_admin_decision(server,action):
    flow,ticket=await create_request(server)
    db=flow.db
    secret="fixture-never-persist"
    await web_login.set_password(db,secret)
    rid=ticket["id"]
    url=tool_capabilities.PATH
    headers=dict(KEY,origin="https://test")
    body=dict(action=action,revision=2,request_id=rid,release="b"*64,password=secret)
    async with db.tx():
        row=await extension_flow.get(db,rid)
        await extension_flow.change(db,row,"review","test",release="b"*64,review={"tests":"passed"})
    for updates,code in [({"release":"f"*64},409),({"password":"bad"},401),({"action":"develop"},422)]:
        response=await server.post(url,headers=headers,json=dict(body,**updates))
        assert response.status_code==code,response.text
        assert secret not in response.text
    assert (await server.post(url,headers=KEY,json=body)).status_code==403
    response=await server.post(url,headers=headers,json=body)
    assert response.is_success,response.text
    assert response.json()["state"]==("approved" if action=="deploy" else "rejected")
    assert "set-cookie" not in response.headers and secret not in response.text
    assert (await server.post(url,headers=headers,json=body)).status_code==409
    for table in ("extension_events","extension_workflows","turns","events","idempotency"):
        assert secret not in str(await db.all("SELECT * FROM "+table))

@pytest.mark.asyncio
async def test_legacy_request_upgrade_and_explicit_retry(server):
    dev,ticket=await create_request(server)
    rid=ticket["id"]
    await server.post("/v1/admin/tool-requests/"+rid+"/reviewed",headers=KEY)
    row=await extension_flow.get(dev.db,rid)
    assert row["state"]=="legacy"
    card=await extension_flow.view(dev.db,row)
    assert "retry" in card["actions"]
    body=dict(action="retry",revision=row["revision"],request_id=rid)
    decisions=await asyncio.gather(*(server.post(tool_capabilities.PATH,headers=KEY,json=body) for _ in range(2)))
    assert sorted(r.status_code for r in decisions)==[200,409]
    fresh=await extension_flow.get(dev.db,rid)
    assert fresh["state"]=="queued" and not fresh["authority"] and not fresh["release"]
    assert fresh["status"]=="pending" and row["card_turn"]==fresh["card_turn"]


@pytest.mark.asyncio
async def test_disable_or_delete_source_before_commit(server):
    dev,ticket=await create_request(server)
    db=dev.db
    body=dict(request_id=ticket["id"],action="develop",revision=1)
    async with db.tx():
        await db.run("INSERT OR REPLACE INTO tool_rules VALUES('first',1,?)",
                     (json.dumps({"gateway.tool_develop":{"key":"disabled"}}),))
    assert (await server.post(tool_capabilities.PATH,headers=KEY,json=body)).status_code==403
    async with db.tx():
        await db.run("DELETE FROM tool_rules WHERE owner_id='first'")
        await db.run("DELETE FROM turns WHERE turn_id='turn_demo'")
    assert (await server.post(tool_capabilities.PATH,headers=KEY,json=body)).status_code==403
