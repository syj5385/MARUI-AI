import asyncio
from unittest.mock import AsyncMock

import pytest

from app.backend import BackendError
from app.backend_manager import Claude
from app.main import CHAT_COOKIE
from test_gateway import KEY, OTHER, server


@pytest.mark.asyncio
async def test_claude_chat(server):
    gateway = server.gateway
    mock = AsyncMock()
    mock.status.return_value = {"ready": True}
    mock.request.return_value = {"windows": {}}
    calls = []

    async def reply(**kwargs):
        if kwargs.get("auxiliary"):
            return {"text": '{"action":"none"}'}
        calls.append(kwargs)
        if kwargs["on_delta"]:
            await kwargs["on_delta"]("Claude 응답")
        return {"text": "Claude 응답"}

    mock.prompt.side_effect = reply
    gateway.backends.register("claude", "default", mock)
    assert (await server.get("/v1/claude/models", headers=OTHER)).status_code == 403
    path = "/v1/admin/keys"
    spec = {"purpose": "Claude", "access": ["claude"]}
    created = await server.post(path, headers=KEY, json=spec)
    assert created.status_code == 201, created.text
    key = created.json()
    assert key["backends"] == ["claude"]
    token = {"Authorization": "Bearer " + key["token"]}
    origin = {"Origin": "https://test", "X-Chat-Client": "web"}
    login = await server.post("/v1/browser/login", headers=origin | token)
    browser = origin | {"Cookie": f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    assert (await server.get("/v1/capabilities", headers=browser)).json()["agent_backends"] == ["claude"]
    quota, = (await server.get("/v1/backend-usage", headers=browser)).json()["data"]
    assert quota["provider"] == "claude" and not quota["rows"]
    assert (await server.get("/v1/claude/models", headers=browser)).json()["ready"]
    mock.status.assert_awaited_once_with(key["owner_id"])
    assert (await server.post("/v1/sessions", headers=token, json={})).status_code == 403
    invalid = await server.post("/v1/sessions", headers=token, json={"backend":"claude","model":"--help"})
    assert invalid.status_code == 404
    separate = await server.post("/v1/sessions",json={"backend":"claude","model":"opus"},headers=browser)
    assert separate.json()["backend"] == "claude", separate.text
    session = await server.post("/v1/sessions", headers=browser, json={
        "backend":"claude","model":"opus","instructions":"session rule"})
    assert session.status_code == 201, session.text
    chat = "/v1/sessions/" + session.json()["session_id"] + "/chat"
    async with gateway.db.tx():
        await gateway.db.run("UPDATE workspace_setup SET state='done' WHERE owner_id=?", (key["owner_id"],))
    for message in ("first request", "follow up"):
        res = await server.post(chat, headers=browser, json={"message":message, "auto_title":True})
        assert res.status_code == 200 and res.json()["message"]["content"] == "Claude 응답", res.text
    assert calls[0]["model"] == "opus" and "session rule" in calls[0]["instructions"]
    assert "first request" in calls[1]["text"] and "Claude 응답" in calls[1]["text"]
    other = "/v1/sessions/" + separate.json()["session_id"] + "/chat"
    result = await server.post(other, headers=token, json={"message":"separate", "stream":True})
    assert "message.delta" in result.text and "turn.completed" in result.text, result.text
    assert calls[-1]["kind"] == "general" and "session rule" not in calls[-1]["instructions"]
    assert "first request" not in calls[-1]["text"]
    for access in (["codex","antigravity","claude"], ["codex"]):
        edit = await server.patch(path+"/"+key["owner_id"],headers=KEY,json={**spec,"access":access})
        assert edit.json()["backends"] == access, edit.text
    assert (await server.post(chat,headers=browser,json={"message":"forbidden"})).status_code == 403


@pytest.mark.asyncio
async def test_claude_missing_key_and_cancel(server):
    gateway = server.gateway
    mock = AsyncMock()
    mock.prompt.side_effect = BackendError("claude_login_required")
    gateway.backends.register("claude", "default", mock)
    async with gateway.db.tx():
        await gateway.db.run("UPDATE workspace_setup SET state='done' WHERE owner_id='first'")
        await gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id='first'")
    result = await server.post("/v1/sessions",headers=KEY,json={"backend":"claude"})
    path = "/v1/sessions/"+result.json()["session_id"]
    reply = await server.post(path+"/chat", headers=KEY, json={"message":"hello"})
    assert "claude_login_required" in reply.text
    started, cancelled = asyncio.Event(), asyncio.Event()
    async def wait(**kwargs):
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            cancelled.set()
    mock.prompt.side_effect = wait
    turn = await server.post(path+"/chat",headers=KEY,json={"message":"waiting","async":True})
    await asyncio.wait_for(started.wait(),3)
    await server.post(path+"/turns/"+turn.json()["turn_id"]+"/cancel",headers=KEY)
    await asyncio.wait_for(cancelled.wait(),3)


@pytest.mark.asyncio
async def test_claude_only_agent_flow(server):
    import json
    import re
    from test_gateway import wait_status
    gateway = server.gateway
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET codex_access=0,claude_access=1 WHERE owner_id='first'")
        await gateway.db.run("UPDATE workspace_setup SET state='done' WHERE owner_id='first'")
    calls, tools = [], []
    client = AsyncMock()

    async def model(**kw):
        if kw.get("auxiliary"):
            return {"text": '{"action":"none"}'}
        calls.append(kw)
        guidance = kw["instructions"]
        if kw["kind"] == "service":
            return {"text":"service complete"}
        if kw["text"].endswith("call tools"):
            assert "send_notification" in {spec["name"] for spec in kw["tools"]}
            tools.append(await kw["on_tool"]("unregistered", {}))
            tools.append(await kw["on_tool"]("report_progress", {"current":"진행 상황을 확인하고 있습니다."}))
        if kw["text"].endswith("delegate"):
            marker = re.search(r'\{"service_route":"[^"]+","service_id":"notes","intent":"dispatch"\}', guidance.replace(chr(92), ""))
            return {"text": marker[0] if marker else "no route"}
        if kw["text"].endswith("greet"):
            tid = guidance.split("Current turn: ", 1)[1].split()[0]
            return {"text":json.dumps({"execution_plan":tid,"deliverables":["인사"],"preview":"- {{step:1}}",
                "tasks":[{"service_id":"general","intent":"answer","source":"greet","approach":"인사합니다.",
                          "request":"write a greeting","after":[]}]})}
        return {"text": "Claude OK", "usage":{"input_tokens":5,"output_tokens":2,"total_tokens":7}}

    client.prompt.side_effect = model
    gateway.backends.register("claude", "default", client)
    spec = {"backend":"claude", "model":"sonnet", "reasoning_effort":"medium"}
    create = await server.post("/v1/sessions", headers=KEY, json=spec)
    path = "/v1/sessions/"+create.json()["session_id"]
    chat = path+"/chat"
    sent = await server.post(chat, headers=KEY, json={"message":"call tools"})
    assert sent.status_code == 200, sent.text
    assert not tools[0][0] and tools[1][0], (tools, [spec["name"] for spec in calls[-1]["tools"]])
    assert calls[-1]["effort"] == "medium"
    files = [{"kind":"image", "name":"photo.jpg", "frames":["/9j//9k="]},
             {"kind":"text","name":"test.txt","text":"test upload"}]
    upload = await server.post(chat, headers=KEY, json={"message":"analyze","attachments":files})
    assert upload.is_success and calls[-1]["images"] == ["/9j//9k="], upload.text
    assert "test upload" in calls[-1]["text"]
    fork = await server.post(path+"/fork",headers=KEY,json={"name":"branch"})
    assert fork.is_success, fork.text
    forked = await server.post("/v1/sessions/"+fork.json()["session_id"]+"/chat",headers=KEY,json={"message":"after fork"})
    assert forked.is_success and "call tools" in calls[-1]["text"]
    response = await server.post(chat,headers=KEY,json={"message":"greet","plan_mode":True})
    assert response.json()["plan"]["phase"] == "approval", response.text
    decision = await server.post(path+"/turns/"+response.json()["turn_id"]+"/plan",headers=KEY,
                                 json={"action":"approve","revision":1})
    assert decision.is_success, decision.text
    async with asyncio.timeout(10):
        while True:
            record = await server.get(path+"/turns/"+response.json()["turn_id"],headers=KEY)
            if record.json()["plan"]["phase"]=="done":
                break
            await asyncio.sleep(.05)
    managed = await server.post("/v1/managed-services",headers=KEY,json={
        "service_id":"notes","display_name":"Notes","backend":"claude","model":"opus",
        "instructions":"private service instructions"})
    assert managed.status_code == 201 and managed.json()["backend"]=="claude", managed.text
    request = await server.post(chat,headers=KEY,json={"message":"delegate"})
    assert "service_forward" in request.json(), request.text
    task = await wait_status(server, "/v1/services/tasks/"+request.json()["service_forward"]["task_id"], "completed")
    assert task["reply"]=="service complete"
    assert calls[-1]["model"]=="opus" and "private service instructions" in calls[-1]["instructions"]
    assert "after fork" not in calls[-1]["text"]
    assert not gateway.codex.connection
    result = await server.post("/v1/chat/completions",headers=KEY,json={
        "model":"claude-haiku","messages":[{"role":"user","content":"hello"}]})
    assert result.status_code==200 and result.json()["choices"][0]["message"]["content"]=="Claude OK", result.text
    assert not calls[-1]["tools"] and calls[-1]["model"]=="haiku"
    from app import schedules
    scheduled = await server.post(path+"/schedules", headers=KEY, json={
        "kind":"ai","model":"haiku","content":"scheduled","title":"demo","at":"2099-01-01T09:00"})
    assert scheduled.is_success, scheduled.text
    launch = await server.post(path+"/schedules/"+scheduled.json()["schedule_id"]+"/run",headers=KEY)
    assert launch.is_success, launch.text
    async with asyncio.timeout(8):
        while not any("scheduled" in c["text"] and c["model"]=="haiku" for c in calls):
            await schedules.tick(gateway)
            await asyncio.sleep(.05)
    assert not gateway.codex.connection


@pytest.mark.asyncio
async def test_claude_history_summary_and_delete(server):
    from app.claude_chat import prior_messages
    from app.store import encoded
    gateway = server.gateway
    client = AsyncMock()
    client.prompt.return_value = {"text": "context summary"}
    gateway.backends.register("claude","default",client)
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id='first'")
    result = await server.post("/v1/sessions",headers=KEY,json={"backend":"claude"})
    sid = result.json()["session_id"]
    async with gateway.db.tx():
        for n in range(5):
            await gateway.db.run("""INSERT INTO turns(session_id,turn_id,request_id,status,input,output,created_at)
                VALUES(?,?,?,'completed',?,?,0)""", (sid, f"turn_{n}", f"request_{n}", encoded(f"request {n}"),"a"*40000))
    turn = dict(owner_id="first",session_id=sid,turn_id="turn_4",ordinal=5,model="sonnet",context_start=0)
    history = await prior_messages(gateway,turn)
    assert "context summary" in history and "request 3" in history and "request 0" not in history
    count = client.prompt.await_count
    assert count and history == await prior_messages(gateway,turn) and client.prompt.await_count == count
    assert (await server.delete("/v1/sessions/"+sid,headers=KEY)).is_success
    assert not await gateway.db.one("SELECT 1 FROM claude_summaries WHERE session_id=?", (sid,))


@pytest.mark.asyncio
async def test_switch_managed_backend_and_revoke(server):
    gateway = server.gateway
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET claude_access=1 WHERE owner_id='first'")
    created = await server.post("/v1/managed-services",headers=KEY,json={
        "service_id":"notes","display_name":"Notes","model":"test"})
    sid = created.json()["session_id"]
    path = "/v1/sessions/"+sid+"/service-settings"
    for backend, model in [("claude","haiku"),("codex","test"),("claude","sonnet")]:
        edited = await server.patch(path,headers=KEY,json={"backend":backend,"model":model})
        assert edited.is_success, edited.text
        assert edited.json()["backend"] == backend
        row = await gateway.db.one("SELECT backend,model FROM sessions WHERE session_id=?", (sid,))
        assert row == {"backend":backend,"model":model}
    async with gateway.db.tx():
        await gateway.db.run("UPDATE clients SET claude_access=0 WHERE owner_id='first'")
    denied = await server.patch(path,headers=KEY,json={"backend":"claude","model":"opus"})
    assert denied.status_code == 403
    listing = (await server.get("/v1/managed-services",headers=KEY)).json()["data"]
    assert not listing[0]["ready"]
