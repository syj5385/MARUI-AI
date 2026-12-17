import asyncio
import json
import pytest
from app import extension_flow as flow, extension_runtime as sdk, extension_agent as agent
from app.tool_controller import canonical, checksum
from test_gateway import server, KEY
from test_extension_workflow import create_request

SAMPLE={"contract":"Increments n and returns sum.", "source":"def adapt(arguments, exchange): return {'sum':arguments['n']+1}",
        "transport":"none","tests":[{"arguments":{"n":n},"expected":{"sum":n+1}} for n in (0,1)]}


@pytest.mark.parametrize("extra",[{"command":"forbidden"},{"transport":"socket"},{"tests":[]},
    {"contract":"password=fixture"},{"source":"https://example.test/sample"}])
def test_bad_candidate(extra):
    with pytest.raises(ValueError):
        sdk.parse(json.dumps(dict(SAMPLE,**extra)))


async def enqueue(server):
    dev,ticket=await create_request(server)
    rid=ticket["id"]
    response=await server.post("/v1/tool-library/requests",headers=KEY,json={"request_id":rid,"revision":1,"action":"develop"})
    assert response.is_success,response.text
    return dev,rid


async def base(*args):
    return {"image":"sha256:"+"1"*64,"sources":sdk.snapshot(),"suite":"mock"}


@pytest.mark.asyncio
@pytest.mark.parametrize("case",["success","repair","stop","repeat","limit","drift","revoked"])
async def test_development(server,monkeypatch,case):
    dev,rid=await enqueue(server)
    db=dev.db
    calls=[]
    async def generate(service,session,task):
        calls.append(task)
        if case=="stop":
            return '{"stop":"unsupported"}'
        return json.dumps(dict(SAMPLE,source=SAMPLE["source"]+(" "*len(calls) if case=="limit" else "")))
    async def check(runtime,owner,candidate,base,remaining,wait,start):
        await wait()
        await start()
        if case=="revoked":
            async with db.tx():
                await db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
        if case=="drift":
            base["image"]="other"
        if case in ("repeat","limit") or case=="repair" and len(calls)==1:
            return {"check":"output","index":0}
        return {"check":"passed","count":2}
    monkeypatch.setattr(agent,"generate",generate)
    monkeypatch.setattr(sdk,"baseline",base)
    monkeypatch.setattr(sdk,"verify",check)
    await agent.develop(server.gateway,rid)
    row=await flow.get(db,rid)
    assert row["state"]==("review" if case in ("success","repair") else "failed"),row
    assert len(calls)=={"repair":2,"repeat":2,"limit":6}.get(case,1)
    if case in ("success","repair"):
        saved=await db.one("SELECT manifest FROM extension_releases WHERE digest=?",(row["release"],))
        assert checksum(canonical(json.loads(saved["manifest"])))==row["release"]
        assert row["repairs"]==int(case=="repair")
    else:
        assert not await db.one("SELECT 1 FROM extension_releases")


@pytest.mark.asyncio
async def test_restart_and_cancel(server):
    dev,rid=await enqueue(server)
    async with dev.db.tx():
        row=await flow.get(dev.db,rid)
        await dev.db.run("INSERT INTO extension_drafts(request_id) VALUES(?)",(rid,))
        await agent.checkpoint(dev.db,row,"testing",running=True)
    await agent.recover(dev.db)
    row=await flow.get(dev.db,rid)
    assert row["state"]=="paused" and row["elapsed"]>0
    for action in ("extend","cancel"):
        result=await server.post("/v1/tool-library/requests",headers=KEY,json={"request_id":rid,"revision":row["revision"],"action":action})
        assert result.is_success
        row=await flow.get(dev.db,rid)
    await agent.develop(server.gateway,rid)
    assert row["budget"]==7200 and row["state"]=="cancelled"


@pytest.mark.asyncio
async def test_invalid_manifests_are_distinct_and_redacted(server,monkeypatch):
    dev,rid=await enqueue(server)
    calls=[]
    async def generate(service,session,task):
        calls.append(task)
        if len(calls)<3:
            return json.dumps(dict(SAMPLE,contract="private"+str(len(calls)),secretField="never persist"))
        return json.dumps(SAMPLE)
    async def verify(runtime,owner,candidate,base,remaining,wait,start):
        await start()
        return {"check":"passed","count":2}
    monkeypatch.setattr(agent,"generate",generate)
    monkeypatch.setattr(sdk,"baseline",base)
    monkeypatch.setattr(sdk,"verify",verify)
    await agent.develop(server.gateway,rid)
    assert (await flow.get(dev.db,rid))["state"]=="review"
    assert len(calls)==3 and calls[1]["previous"]!=calls[2]["previous"]
    assert "never persist" not in str(calls)


@pytest.mark.asyncio
async def test_failure_history_survives_retry_and_cancel(server,monkeypatch):
    dev,rid=await enqueue(server)
    db=dev.db
    stops=iter(["auth","package","private fixture text"])
    async def generate(*args):
        return json.dumps({"stop":next(stops)})
    monkeypatch.setattr(agent,"generate",generate)
    monkeypatch.setattr(sdk,"baseline",base)
    for i,code in enumerate(("auth","package","unsupported"),1):
        await agent.develop(server.gateway,rid)
        row=await flow.get(db,rid)
        assert row["state"]=="failed" and not row["release"]
        response=await server.post("/v1/tool-library/requests",headers=KEY,json={
            "request_id":rid,"revision":row["revision"],"action":"retry" if i<3 else "cancel"})
        assert response.is_success
        card=response.json()
        assert card["last_failure"]["code"]==code and card["last_failure"]["attempts"]==i
        assert agent.STOP_REASONS[code] in card["detail"]
        record=(await dev.handle({"action":"requests"}))["requests"][0]
        assert record["last_failure_code"]==code and agent.STOP_REASONS[code] in record["last_failure_detail"]
    restored=await flow.card(db,row["card_turn"])
    assert restored==card and card["actions"]==[] and card["state"]=="cancelled"
    failures=await db.all("SELECT * FROM extension_failures ORDER BY revision")
    assert [r["code"] for r in failures]==["auth","package","unsupported"]
    assert "private fixture text" not in str(failures)
    async with db.tx():
        await db.run("DELETE FROM extension_failures")
    legacy=await flow.card(db,row["card_turn"])
    assert "실패 3회" in legacy["detail"] and "기록되지 않았습니다" in legacy["detail"]
    assert legacy["last_failure"]["code"] is None and not legacy["actions"]


@pytest.mark.asyncio
async def test_model_error_has_safe_diagnostic(server,monkeypatch):
    dev,rid=await enqueue(server)
    async def broken(*args):
        raise RuntimeError("opaque provider message")
    monkeypatch.setattr(agent,"generate",broken)
    monkeypatch.setattr(sdk,"baseline",base)
    await agent.develop(server.gateway,rid)
    card=await flow.view(dev.db,await flow.get(dev.db,rid))
    assert card["last_failure"]["code"]=="model"
    assert "opaque provider message" not in str(card)
