"""New keys and disposable workspaces only. No operator data or live models."""
import base64
import hashlib
import json
import uuid
from datetime import date, timedelta

import pytest

from app import instant
from app.general_context import DEFAULT_DOCUMENTS, KEY_DEFAULTS, GeneralContextStore, journal_name
from app.general_memory_tools import MemoryWrite, read_general_memory
from app.keys import rotate
from app.service_memory import MemoryError
from test_gateway import KEY, OTHER, server


async def issue(server):
    result = await server.post("/v1/admin/keys", headers=KEY, json={"purpose":"첫 만남", "access":"codex"})
    assert result.status_code == 201
    return result.json()["owner_id"], {"Authorization": "Bearer " + result.json()["token"]}


@pytest.mark.asyncio
@pytest.mark.parametrize("first_instant", [True, False])
async def test_first_meeting_across_sessions(server, monkeypatch, first_instant):
    owner, headers = await issue(server)
    db = server.gateway.db
    ctx = db.general_context
    assert all(ctx.markdown(owner, name) == (KEY_DEFAULTS / name).read_text().rstrip("\n") for name in DEFAULT_DOCUMENTS)
    async def create(is_instant):
        url = "/v1/sessions" + ("/instant" if is_instant else "")
        result = await server.post(url, headers=headers, json={})
        return "/v1/sessions/" + result.json()["session_id"] + "/chat"
    first, second = await create(first_instant), await create(not first_instant)
    calls = []
    original = instant.auxiliary
    async def auxiliary(service, turn, text, *, instructions):
        data = json.loads(text)
        if "active" not in data:
            return await original(service, turn, text, instructions=instructions)
        calls.append(data)
        request = data["request"]
        if not data["active"]:
            assert "documents" not in data
            return json.dumps({"action":"resume","evidence": request} if request == "이어서 설정" else {"action":"none"})
        assert data["documents"]["BOOTSTRAP.md"]
        field = {"모아":"name","차분한 존댓말":"personality","호칭 없이":"address"}.get(request)
        if request == "나중에":
            return json.dumps({"action":"defer","evidence":request})
        return json.dumps({"action":"ask","reply":"확인했어요.",
                           "answers":[{"field":field,"value":request,"evidence":request}] if field else []})
    monkeypatch.setattr(instant, "auxiliary", auxiliary)
    async def say(path, text):
        result = await server.post(path, headers=headers, json={"message":text})
        assert result.is_success, result.text
        return result.json()["message"]["content"]
    assert await say(first,"안녕") == "확인했어요."
    await say(first, "모아")
    assert "- 모아" in ctx.markdown(owner,"IDENTITY.md")
    await say(second, "일반 질문")
    assert not calls[-1]["active"]
    await say(first,"나중에")
    await say(second,"이어서 설정")
    await say(second,"차분한 존댓말")
    await say(second,"호칭 없이")
    assert calls[-1]["confirmed"] == ["name","personality"]
    assert "- 호칭 없이" in ctx.markdown(owner, "USER.md")
    assert "- 차분한 존댓말" in ctx.markdown(owner, "SOUL.md")
    count = len(calls)
    async with db.tx():
        token = await rotate(db,owner)
    headers["Authorization"] = "Bearer " + token
    await say(first,"계속")
    assert count == len(calls)
    assert (await db.one("SELECT state FROM workspace_setup WHERE owner_id=?", (owner,)))["state"] == "done"
    assert not list((ctx.scope(owner) / "memory").iterdir())


@pytest.mark.asyncio
async def test_upload_revision_integrity_and_unicode(server):
    root = "/v1/settings/memory/"
    target = "MEMORY.md"
    url = root + "documents/" + target
    upload = root + "uploads/" + target
    before = (await server.get(url, headers=KEY)).json()
    content = "🌳가" * 25000 + "\n마지막 항목\n"
    data = content.encode()
    payload = dict(upload=str(uuid.uuid4()), sha256=hashlib.sha256(data).hexdigest(), expected_revision=before["revision"])
    async def send(i, headers=KEY, **kw):
        chunk = data[i:i+48000]
        body = dict(payload, chunk=base64.b64encode(chunk).decode(), offset=i, final=i+len(chunk)==len(data))
        return await server.put(upload, headers=headers, json=body | kw)
    assert (await send(0)).is_success
    assert (await send(48000, OTHER)).status_code == 409
    assert (await send(96000)).status_code == 409
    assert (await send(48000, final=True)).status_code == 422
    assert (await server.get(url, headers=KEY)).json() == before
    for i in range(0,len(data),48000):
        assert (await send(i)).is_success
    assert (await server.get(url,headers=KEY)).json()["content"] == content
    assert (await send(0)).status_code == 409
    ctx = server.gateway.db.general_context
    offset = 0
    while True:
        part = read_general_memory(ctx, "first", {"topic":target,"offset":offset})["files"][0]
        if not part["truncated"]:
            assert "마지막 항목" in part["content"]
            break
        offset = part["next_offset"]


def test_journal_is_selective_and_never_replaces_memory(tmp_path):
    ctx = GeneralContextStore(tmp_path)
    ctx.ensure_documents("owner")
    memory = ctx.markdown("owner", "MEMORY.md")
    for i in range(40):
        name = f"memory/{date(2025, 1, 1) + timedelta(days=i)}.md"
        (ctx.scope("owner") / name).write_text(f"- 기록 {i}")
    entry = MemoryWrite(topic="journal", section="next", evidence="다음에 확인하자", rule="다음에 확인할 항목")
    assert entry.topic + ".md" == journal_name()
    assert ctx.remember("owner",entry.topic,entry.rule,section="다음에 이어갈 일")
    assert not ctx.remember("owner",entry.topic,entry.rule)
    assert len(ctx.topics("owner")) == 42
    assert "다음에 이어갈 일" in ctx.markdown("owner", journal_name())
    assert ctx.markdown("owner","MEMORY.md") == memory
    for bad in ("memory/2025-02-29.md","../MEMORY.md","memory.md","topics/home.md","memory/../../file.md","BOOTSTRAP.md"):
        with pytest.raises(MemoryError):
            read_general_memory(ctx, "owner", {"topic":bad})
    for protected in ("document-agent","document-soul","document-identity","SOUL.md"):
        with pytest.raises(ValueError):
            MemoryWrite(topic=protected,rule="장기 설정",evidence="이름을 바꾸자")
    with pytest.raises(ValueError):
        MemoryWrite(topic="MEMORY",rule="짧은 근거",evidence="모아")


@pytest.mark.asyncio
async def test_large_admin_instructions_are_bound_to_revision(server):
    data = ("길게💡" * 20000).encode()
    ref = dict(upload=str(uuid.uuid4()),sha256=hashlib.sha256(data).hexdigest(),
               expected_revision=hashlib.sha256(b"").hexdigest())
    for offset in range(0,len(data),48000):
        chunk = base64.b64encode(data[offset:offset+48000]).decode()
        body = dict(ref,chunk=chunk,offset=offset,final=offset+48000>=len(data))
        assert (await server.put("/v1/admin/instruction-uploads", headers=KEY, json=body)).is_success
    payload = {"purpose":"큰 문서","access":"codex","default_instructions":ref}
    response = await server.post("/v1/admin/keys", headers=KEY, json=payload)
    assert response.status_code == 201, response.text[:200]
    assert response.json()["default_instructions"].startswith(data.decode())
    assert (await server.post("/v1/admin/keys", headers=KEY, json=payload)).status_code == 409


@pytest.mark.asyncio
async def test_bootstrap_write_failure_does_not_complete_or_leave_turn_running(server, monkeypatch):
    owner, headers = await issue(server)
    ctx = server.gateway.db.general_context
    sid = (await server.post("/v1/sessions", headers=headers, json={})).json()["session_id"]
    async def classify(*args, **kwargs):
        return json.dumps({"action":"ask", "answers":[
            {"field":"name","value":"모아","evidence":"모아"},
            {"field":"address","value":"선배","evidence":"선배"}]})
    monkeypatch.setattr(instant, "auxiliary", classify)
    original = ctx.write_markdown
    def fail(owner, name, value):
        if name == "USER.md" and "선배" in value:
            raise OSError("simulated write error")
        original(owner, name, value)
    monkeypatch.setattr(ctx, "write_markdown", fail)
    response = await server.post("/v1/sessions/"+sid+"/chat",headers=headers,json={"message":"모아, 선배"})
    assert response.status_code == 503
    assert "모아" not in ctx.markdown(owner,"IDENTITY.md")
    assert (await server.gateway.db.one("SELECT state FROM workspace_setup WHERE owner_id=?", (owner,)))["state"] == "active"


@pytest.mark.asyncio
async def test_oversized_required_document_kept_and_private_turns_excluded(server,monkeypatch):
    from app import bootstrap
    owner, headers = await issue(server)
    ctx = server.gateway.db.general_context
    sid = (await server.post("/v1/sessions", headers=headers, json={})).json()["session_id"]
    for flag in ("service_task_id", "ephemeral", "automation_kind", "plan_target", "service_connection_id", "managed_service_id"):
        assert not await bootstrap.handle(server.gateway,{flag:"active", "input":json.dumps("시작")})
    ctx.write_instructions(owner, "가"*65000)
    result = await server.post("/v1/sessions/"+sid+"/chat",headers=headers,json={"message":"안녕"})
    assert result.status_code == 422 and "workspace_instructions_too_large" in result.text
    assert len(ctx.instructions(owner)) == 65000


@pytest.mark.asyncio
async def test_service_catalog_is_not_a_service_execution(server):
    owner, headers = await issue(server)
    result = await server.post("/v1/managed-services", headers=headers, json={
        "service_id":"notes", "display_name":"정리", "model":"test"})
    assert result.status_code == 201
    sid = (await server.post("/v1/sessions", headers=headers, json={"model":"test"})).json()["session_id"]
    response = await server.post("/v1/sessions/"+sid+"/chat", headers=headers,json={"message":"첫 설정은 건너뛰자"})
    assert response.json()["message"]["content"] == "설정을 건너뛰었어요."
    db = server.gateway.db
    assert (await db.one("SELECT state FROM workspace_setup WHERE owner_id=?", (owner,)))["state"]=="done"
    assert not await db.one("SELECT 1 FROM service_tasks WHERE owner_id=?", (owner,))
