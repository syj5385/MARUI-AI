import asyncio
import base64
import json
import time
from pathlib import Path

import pytest
from app import artifacts, interactive_view, tool_access, tool_history, tool_runtime, vault, skill_files
from app.main import CHAT_COOKIE
from test_gateway import KEY, OTHER, server
from test_tool_development import context
from test_tool_execution import save


def player_skill():
    root = Path(__file__).resolve().parents[1]/"examples/rtsp-live"
    return dict(name="rtsp-live",content=(root/"SKILL.md").read_text(),
                files=[dict(path=p,content=(root/p).read_text()) for p in ("scripts.json","scripts/rtsp_live.py")])


def test_stream_schema():
    stream=dict(label="Camera",tool_id="skill."+"a"*64,version="b"*64,arguments={"device":"10.0.0.1","stream":"stream1"})
    parse=lambda **kw:interactive_view.parse(json.dumps(kw).encode())
    assert parse(stream=stream)
    assert parse(stream=stream,html="untrusted")
    assert not parse(stream=stream|dict(source="conflict"))
    assert not parse(stream=stream|dict(arguments={"device":"rtsp://private@host"}))
    assert not parse(stream=stream|dict(version="old"))
    assert parse(stream=dict(label="Legacy",source="front"))


@pytest.mark.asyncio
@pytest.mark.parametrize("channel",["general","instant"])
async def test_tool_player(server,monkeypatch,channel):
    flow=await context(server,channel)
    db=flow.db
    sid=flow.turn["session_id"]
    response=await server.put("/v1/skills",headers=KEY,json={"revision":0,"skills":[player_skill()]})
    assert response.is_success,response.text
    script=next(tool_history.scripts("first",response.json()["skills"]))
    cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
    assert (await save(server,cfg,{script.tool_id:{"links":[channel],"key":"on_demand"}})).is_success
    async with db.tx():
        await db.run("UPDATE clients SET runner_enabled=0 WHERE owner_id='first'")
        await db.run("DELETE FROM runner_channels WHERE owner_id='first'")
    args={"device":"10.0.0.1","stream":"stream1"}
    view=dict(stream=dict(label="Camera",tool_id=script.tool_id,version=script.version,arguments=args))
    async with db.tx():
        await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
        await db.run("INSERT INTO reply_artifacts VALUES('turn_demo',0,'camera.marui.json',?)",(json.dumps(view).encode(),))
        await db.run("INSERT INTO reply_views(turn_id,position,mime,width) VALUES('turn_demo',0,?,'medium')",(interactive_view.MIME,))
        file,=await artifacts.references(db,sid,'turn_demo')
    url=file["url"]
    assert file["tool_stream"]
    root=url.split("/artifacts/")[0]
    headers={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
    login=await server.post("/v1/browser/login",headers=headers|KEY)
    browser=headers|{"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    assert (await server.get(url+"/controls",headers=OTHER)).status_code==404
    assert (await server.post(url+"/player/review",headers=KEY|headers)).status_code==403
    async def review():
        return await server.post(url+"/player/review",headers=browser)
    assert (await review()).json()["error"]["code"]=="credential_required"
    async with db.tx():
        await vault.change(db,"first",dict(revision=(await vault.catalog(db,"first"))["revision"],action="bind",
            tool_id=script.tool_id,version=script.version,target=args["device"],scope="chat",mode="ask",
            label="cam",values={"username":"fixture","password":"demo-only"}))
    async def start(nonce):
        return await server.post(url+"/player/start",headers=browser,json={"nonce":nonce,"approve":True})
    info=await review()
    assert info.is_success,info.text
    assert info.json()["account"]=="cam" and "demo-only" not in info.text and "proof" not in info.text
    assert (await start("invalid")).status_code==409
    rt=db.tool_runtime
    # Give enqueue a live scheduler marker without starting any real controller.
    async def fake_api(*args): return {"status":"cancelled"}
    monkeypatch.setattr(rt,"api",fake_api)
    assert not await db.one("SELECT 1 FROM tool_jobs")
    with monkeypatch.context() as patch:
        patch.setattr(rt,"loop",asyncio.current_task())
        nonce=info.json()["nonce"]
        async with db.tx():
            await db.run("UPDATE vault_links SET revision='changed'")
        assert (await start(nonce)).json()["error"]["code"]=="approval_changed"
        nonce=(await review()).json()["nonce"]
        result=await start(nonce)
        assert result.status_code==202,result.text
        assert (await start(nonce)).status_code==409
        jid=result.json()["job_id"]
        job=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(jid,))
        assert tool_runtime.job_payload(job,script,args)["input"]["preview_card"]
        assert (await start((await review()).json()["nonce"])).json()["error"]["code"]=="preview_busy"
        assert (await server.get("/v1/sessions/"+sid+"/tool-jobs",headers=KEY)).json()["jobs"]==[]
        assert (await server.post(url+"/live",headers=browser)).status_code==403
        for n in (1,2):
            frame=base64.b64encode(b"\xff\xd8\xff"+bytes([n])+b"\xff\xd9").decode()
            tool_access.publish(rt,job,{"content":frame})
            assert rt.live_media["first",sid,"turn_demo"][1]>time.monotonic()+15
            path=root+"/live-frame?job_id="+jid
            assert "frame" not in (await server.get(path,headers=OTHER)).json()
            assert "frame" not in (await server.get(root+"/live-frame",headers=browser)).json()
            assert (await server.get(path,headers=browser)).json()["frame"]==frame
        async with db.tx():
            await db.run("DELETE FROM vault_links")
        assert (await server.get(path,headers=browser)).json()["error"]=="credential_required"
        assert rt.viewers[jid]==0
        await rt.finish(job,"completed",{"ok":False,"reason":"authentication_failed","frame":frame})
        assert (await server.get(path,headers=browser)).json()["error"]=="authentication_failed"
        assert (await db.one("SELECT result,payload FROM tool_jobs WHERE job_id=?",(jid,)))==dict(result=None,payload=None)
