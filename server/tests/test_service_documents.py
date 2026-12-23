import asyncio
import json

import pytest
from test_gateway import KEY, server, session  # noqa: F401, F811

from app import chat_plan, document_context
from app import service_documents as docs


async def setup_docs(server, instant=False):
    managed = (
        await server.post(
            "/v1/managed-services",
            headers=KEY,
            json={
                "service_id": "notes",
                "display_name": "기록",
                "model": "test",
                "instructions": "## 기준\n- 승인을 받는다.  \n- 다른 지침",
            },
        )
    ).json()
    path = (
        "/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        if instant
        else await session(server)
    )
    return path, "/v1/sessions/" + managed["session_id"], managed


async def ask(server, path, message, **kwargs):
    res = await server.post(path + "/chat", headers=KEY, json={"message": message, **kwargs})
    assert res.is_success, res.text
    result = res.json()
    async with asyncio.timeout(10):
        while result.get("plan", {}).get("phase") in ("executing", "summarizing") or result.get(
            "service_forward", {}
        ).get("status") in ("queued", "running"):
            await asyncio.sleep(0.04)
            result = (await server.get(path + "/turns/" + result["turn_id"], headers=KEY)).json()
    return result


@pytest.mark.asyncio
@pytest.mark.parametrize("instant",[True,False])
async def test_service_documents_scoped_to_registered_service(server,instant):
    path,api,row=await setup_docs(server,instant)
    for file in ("AGENTS.md","USER.md","MEMORY.md","journal"):
        result=await ask(server,path,"test-service:notes:handoff-"+file)
        assert "리비전" in result["message"]["content"],result
        from app.general_context import journal_name
        name=journal_name() if file=="journal" else file
        content=(await server.get(api+"/service-workspace/documents/"+name,headers=KEY)).json()["content"]
        assert "검증한 서비스 원칙" in content
        assert "검증한 서비스 원칙" not in (server.gateway.db.general_context.markdown("first",name) or "")
    assert not server.gateway.approvals.pending



@pytest.mark.asyncio
async def test_connected_receiver_document_tools(server):
    async with server.gateway.db.tx():
        await server.gateway.db.run("UPDATE clients SET marui_execution=1 WHERE owner_id='first'")
    app=KEY|{"X-Service-Token":"bd"*32}
    registered=(await server.post("/v1/service-connections/marui/start",headers=app,json={"model":"test"})).json()
    api="/v1/sessions/"+registered["session_id"]
    connection="/v1/service-connections/"+registered["connection_id"]
    await server.post(connection+"/claim",headers=app)
    source=await session(server)
    await ask(server,source,"마루이 서비스에 전달해 줘. 앞으로 테스트 결과를 먼저 제시해.",marui_auto_route=True)
    task=(await server.post(connection+"/claim",headers=app)).json()["request"]
    reply=await server.post(api+"/chat",headers=app|{"X-Marui-Claim":task["claim_id"]},json={"message":"own-connected-edit"})
    assert "리비전" in reply.json()["message"]["content"],reply.text
    assert "테스트 결과" in (await server.get(api+"/service-workspace/documents/AGENTS.md",headers=KEY)).json()["content"]
