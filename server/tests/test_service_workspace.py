"""Service workspaces use disposable owners; no live services or model credentials."""
import base64
import hashlib
import shutil
import uuid

import pytest

from app import service_workspace as ws
from app.general_context import DEFAULT_DOCUMENTS, journal_name
from test_gateway import server, KEY, OTHER
from test_service_documents import ask, setup_docs


@pytest.mark.asyncio
async def test_create_edit_upload_restart_delete(server):
    initial = (await server.get("/v1/managed-services/workspace-template", headers=KEY)).json()["documents"]
    assert list(initial) == list(DEFAULT_DOCUMENTS)
    body = {"service_id":"notes","display_name":"기록","workspace":{"SOUL.md":"간략히","AGENTS.md":"지침"},"model":"test"}
    result = await server.post("/v1/managed-services",headers=KEY,json=body)
    assert result.status_code == 201, result.text
    row = result.json()
    api = "/v1/sessions/" + row["session_id"]
    url = api + "/service-workspace/documents"
    assert (await server.get(url,headers=KEY)).json()["paths"] == [*DEFAULT_DOCUMENTS, "memory/"]
    assert (await server.get(url,headers=OTHER)).status_code == 404
    assert (await server.get(url+"/memory%2F..%2FAGENTS.md",headers=KEY)).status_code in (404,422)
    assert (await server.get(url+"/SOUL.md",headers=KEY)).json()["content"] == "간략히"
    db = server.gateway.db
    root = ws.directory(db,"first",row["registration_id"])
    assert (root/"memory").is_dir() and "기록" in (root/"IDENTITY.md").read_text()
    for name in DEFAULT_DOCUMENTS:
        doc = (await server.get(url+"/"+name,headers=KEY)).json()
        put = {"expected_revision":doc["revision"],"content":"전체 수정 "+name+"\n"}
        response = await server.put(url+"/"+name,headers=KEY,json=put)
        assert response.status_code==200, response.text
        assert response.json()["content"] == put["content"] == (root/name).read_text()
        assert (await server.put(url+"/"+name,headers=KEY,json=put)).status_code==409
        assert (await server.put(url+"/"+name,headers=OTHER,json=put)).status_code==404
    old = (await server.get(url+"/MEMORY.md",headers=KEY)).json()
    data=("가나다라😀"*11000).encode()
    upload=dict(upload=str(uuid.uuid4()),expected_revision=old["revision"],sha256=hashlib.sha256(data).hexdigest())
    for i in range(0,len(data),46000):
        part=upload|dict(offset=i,chunk=base64.b64encode(data[i:i+46000]).decode(),final=i+46000>=len(data))
        saved=await server.put(api+"/service-workspace/uploads/MEMORY.md",headers=KEY,json=part)
        assert saved.status_code==200,saved.text
    assert saved.json()["content"]==data.decode()
    restarted=(await server.post(api+"/service-restart",headers=KEY)).json()
    new_api="/v1/sessions/"+restarted["session_id"]
    assert (await server.get(url,headers=KEY)).status_code==409
    assert (await server.get(new_api+"/service-workspace/documents/MEMORY.md",headers=KEY)).json()=={
        "name":"MEMORY.md","content":data.decode(),"revision":upload["sha256"]}
    assert (await server.delete(new_api+"/service",headers=KEY)).is_success
    assert not root.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("instant",[True,False])
async def test_verified_handoff_and_permissions(server,instant):
    source,api,row=await setup_docs(server,instant)
    root=api+"/service-workspace/documents/"
    for name in ["SOUL.md","USER.md","MEMORY.md","journal"]:
        result=await ask(server,source,"test-service:notes:handoff-"+name)
        assert "리비전" in result["message"]["content"],result
        path=journal_name() if name=="journal" else name
        assert "검증한 서비스 원칙" in (await server.get(root+path,headers=KEY)).json()["content"]
    assert journal_name() in (await server.get(root[:-1],headers=KEY)).json()["paths"]
    assert (await server.patch(api+"/service-settings",headers=KEY,json={"chat_instructions":False,"chat_memory":False})).is_success
    for name in ["IDENTITY.md","USER.md"]:
        before=(await server.get(root+name,headers=KEY)).json()
        result=await ask(server,source,"test-service:notes:handoff-"+name)
        assert "service_document_unavailable" in result["message"]["content"],result
        assert (await server.get(root+name,headers=KEY)).json()==before
    personal=server.gateway.db.general_context
    assert all("검증한 서비스 원칙" not in (personal.markdown("first",n) or "") for n in DEFAULT_DOCUMENTS)


@pytest.mark.asyncio
async def test_legacy_files_migrate_once_and_keep_skill_access(server):
    source,api,row=await setup_docs(server)
    db=server.gateway.db
    root=ws.directory(db,"first",row["registration_id"])
    shutil.rmtree(root)
    for name,body in {"memory.md":"기존 항목","RESPONSE_STYLE.md":"이전 말투","guide.md":"기존 안내"}.items():
        (root.parent/name).write_text(body)
    url=api+"/service-workspace/documents"
    for _ in range(2):
        assert (await server.get(url,headers=KEY)).json()["paths"]==[*DEFAULT_DOCUMENTS,"memory/","memory/guide.md"]
        assert (root/"AGENTS.md").read_text()==row["instructions"]
        assert (root/"MEMORY.md").read_text()=="기존 항목"
        assert (root/"SOUL.md").read_text().count("이전 말투")==1
    doc=(await server.get(url+"/memory/guide.md",headers=KEY)).json()
    assert (await server.put(url+"/memory/guide.md",headers=KEY,json=dict(content="새 안내",expected_revision=doc["revision"]))).is_success
    assert (await server.gateway.memory.read_topic("first",row["registration_id"],"guide.md"))["content"]=="새 안내"
    assert (root.parent/"guide.md").read_text()=="기존 안내"
    assert (await server.get(url+"/memory/guide.md",headers=KEY)).json()["content"]=="새 안내"



@pytest.mark.asyncio
async def test_paraphrased_handoff_has_verified_source_and_commit_checks(server, monkeypatch):
    import asyncio
    import json
    from app import document_context, service_documents
    source, api, row = await setup_docs(server, True)
    db = server.gateway.db
    sid = row["session_id"]
    reg = row["registration_id"]
    origin = source.rsplit("/", 1)[1]
    original = "정산할 때 다음 달부터 원 단위로 맞춰 줘."
    forwarded = "정산 기준은 원 단위로 통일한다."
    async with db.tx():
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at)
            VALUES('human',?,'completed','h',?,1)""", (origin,json.dumps(original)))
        await db.run("""INSERT INTO service_tasks(task_id,owner_id,registration_id,service_id,source_session_id,
            source_turn_id,request_id,service_session_id,message,status,created_at)
            VALUES('task','first',?,'notes',?,'human','h',?,?,'running',1)""",(reg,origin,sid,forwarded))
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at,service_task_id)
            VALUES('internal',?,'running','i',?,2,'task')""",(sid,json.dumps(forwarded)))
    turn = await db.one("SELECT t.*,s.owner_id,s.managed_service_id FROM turns t JOIN sessions s USING(session_id) WHERE turn_id='internal'")
    tools = service_documents.own_tools(server.gateway,turn,"notes",asyncio.Event())
    target = dict(document="memory",topic="MEMORY.md")
    assert (await tools["service_document_read"].call(target))[0]
    proposal = dict(target,key="정산 단위",value="원",evidence="없는 위임문")
    ok, result = await tools["service_document_propose"].call(proposal)
    assert not ok and "service_document_unverified" in result
    async def decide(service, actor, data):
        assert data["request"] == original and data["handoff"] == forwarded
        return {"decision":"allow"}
    monkeypatch.setattr(document_context,"decide",decide)
    proposal["evidence"]=forwarded
    assert (await tools["service_document_propose"].call(proposal))[0]
    async with db.tx():
        await db.run("UPDATE managed_services SET chat_memory=0 WHERE registration_id=?",(reg,))
        assert "service_document_unavailable" in str(await service_documents.finalize(server.gateway,turn))
    doc = (await server.get(api+"/service-workspace/documents/MEMORY.md",headers=KEY)).json()
    assert "정산 단위" not in doc["content"]
