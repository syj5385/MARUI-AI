import pytest
from app import tool_testing
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY, OTHER, server
from test_tool_development import ARGS, context

PATH = "/v1/tool-library"


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "instant", "service"])
async def test_review_session_registration(server, monkeypatch, channel):
    flow = await context(server, channel)
    fail = False
    async def verify(*args):
        if fail:
            raise SheetsMcpError("tool_test_failed")
    monkeypatch.setattr(tool_testing, "verify", verify)
    await flow.handle({"action":"search"})
    saved = await flow.handle(ARGS | {"scope":"session"})
    ref = dict(session_id=flow.turn["session_id"], tool_id=saved["tool_id"], version=saved["version"])
    sessions = PATH+"/sessions"
    source = PATH+"/source"
    assert not (await server.get(sessions, headers=OTHER)).json()["items"]
    assert (await server.get(source, headers=OTHER, params=ref)).status_code == 409
    assert (await server.get(sessions, headers=KEY)).json()["items"][0]["tool_id"] == ref["tool_id"]
    preview = (await server.get(source, headers=KEY, params=ref)).json()
    assert ARGS["source"] in [f["content"] for f in preview["files"]]
    body = dict(ref, state=preview["state"], confirm=True)
    assert (await server.post(sessions, headers=OTHER, json=body)).status_code == 409
    for edit, code in [({"confirm":False},422), ({"state":"0"*64},409), ({"version":"0"*64},409), ({"source":"x"},422)]:
        assert (await server.post(sessions, headers=KEY, json=body | edit)).status_code == code
    fail = True
    assert (await server.post(sessions, headers=KEY, json=body)).status_code == 409
    assert (await server.get(sessions,headers=KEY)).json()["items"]
    fail = False
    res = await server.post(sessions, headers=KEY, json=body)
    assert res.is_success, res.text
    assert res.json()["linked_channels"] == (["service:rid"] if channel == "service" else ["general","instant"])
    assert not res.json()["executed"]
    repeated=await server.post(sessions, headers=KEY, json=body)
    if channel=="service":
        assert repeated.status_code==409
    else:
        assert repeated.is_success and repeated.json()["already_saved"]
        assert repeated.json()["proposal_id"]==res.json()["proposal_id"]
    assert not (await server.get(sessions,headers=KEY)).json()["items"]
    assert not await flow.db.one("SELECT 1 FROM tool_jobs")
    del ref["session_id"]
    assert (await server.get(source, headers=KEY, params=ref)).json()["files"] == preview["files"]
    assert (await server.get(source, headers=OTHER, params=ref)).status_code == 409
    tools = (await server.get(PATH, headers=KEY)).json()["tools"]
    assert any(t["id"]==ref["tool_id"] and t["installed"] for t in tools)
    assert (await server.post(PATH+"/diagnostics", headers=KEY, json={"targets":[ref,dict(ref,version="0"*64)]})).status_code == 409


@pytest.mark.asyncio
async def test_conflict_and_service_access_revocation(server,monkeypatch):
    from app import tool_development as dev, skill_files
    flow = await context(server, "service")
    async def verify(*args):
        pass
    monkeypatch.setattr(tool_testing, "verify", verify)
    await flow.handle({"action":"search"})
    saved = await flow.handle(ARGS | {"scope":"session"})
    ref = dict(session_id=flow.turn["session_id"], tool_id=saved["tool_id"], version=saved["version"])
    old = dev.make("first", ARGS).skill
    async with flow.db.tx():
        await skill_files.save(flow.db,"first",1,[old])
    preview = (await server.get(PATH+"/source", headers=KEY, params=ref)).json()
    assert preview["collision"]
    body = dict(ref, confirm=True, state=preview["state"])
    async def register():
        return await server.post(PATH+"/sessions", headers=KEY, json=body)
    assert (await register()).status_code==409
    body["name"]="another_tool"
    async def revoke(*args):
        async with flow.db.tx():
            await flow.db.run("UPDATE managed_services SET enabled=0 WHERE registration_id='rid'")
    monkeypatch.setattr(tool_testing,"verify",revoke)
    assert (await register()).status_code==409
    assert not (await server.get(PATH+"/sessions",headers=KEY)).json()["items"]
    assert await flow.db.one("SELECT 1 FROM session_tools")
    async with flow.db.tx():
        await flow.db.run("UPDATE managed_services SET enabled=1 WHERE registration_id='rid'")
    monkeypatch.setattr(tool_testing,"verify",verify)
    assert (await register()).is_success
    skills=(await skill_files.load(flow.db,"first"))["skills"]
    assert len(skills)==2 and skills[0]["id"]==old["id"] and skills[1]["name"]=="another_tool"


def test_settings_guidance_for_existing_sessions():
    from app import tool_development as dev
    for spec in [dev.SPEC, dev.SERVICE_SPEC]:
        for text in [spec["description"],dev.guidance([spec])]:
            assert "설정 → Tool 및 Secret → 스킬 라이브러리 → 세션 스킬" in text and "proposals and search" in text
