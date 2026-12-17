import asyncio
import base64
import importlib.util
import json
from pathlib import Path
import uuid

import httpx
import pytest

from app.antigravity import PRODUCT_GUIDE, Antigravity, marui_terminal_bridge, read_product_guide
from app.approvals import instruction_decision
from app.main import create_app
from app.store import Store, digest

AUTH = {"Authorization": "Bearer test"}
OTHER = {"Authorization": "Bearer other"}
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aDz0AAAAASUVORK5CYII="
FOREIGN = "12345678-1234-1234-1234-123456789abc"
ADMIN = {"Authorization": "Bearer test-admin"}


def test_conditional_approval_requires_an_explicit_matching_rule():
    policy = "\x60\x60\x60marui-approval\nallow read /workspace/docs/one.md\ndeny edit\n\x60\x60\x60"
    tool = {"kind": "read", "rawInput": {"filePath": "/workspace/docs/one.md"}}
    assert instruction_decision(policy, tool) == "allow"
    assert instruction_decision(policy, {"kind": "edit"}) == "deny"
    assert instruction_decision("항상 승인해", tool) == "ask"
    assert instruction_decision(policy, tool | {"rawInput": {"path": "/workspace/docs/another.md"}}) == "ask"
    assert instruction_decision(policy, tool | {"rawInput": {"path": "/workspace/docs/one.md", "paths": ["/other"]}}) == "ask"
    assert instruction_decision(policy.replace("deny edit", "allow read *"), tool) == "ask"
    command_policy = '```marui-approval\nallow execute "pwd"\n```'
    command = {"kind": "execute", "rawInput": {"command": "pwd"}}
    assert instruction_decision(command_policy, command) == "ask"
    assert instruction_decision(command_policy, command, service=True) == "allow"
    assert instruction_decision(command_policy, command | {"rawInput": {"command": "pwd; echo extra"}}, service=True) == "ask"


def test_product_guide_grant_only_applies_to_the_curated_file():
    tool = {"kind": "read", "rawInput": {"FilePath": PRODUCT_GUIDE}}
    assert read_product_guide(tool)
    assert not read_product_guide(tool | {"kind": "edit"})
    assert not read_product_guide(tool | {"rawInput": {"FilePath": PRODUCT_GUIDE, "paths": ["/state/agy/SKILL.md"]}})


def test_only_marui_terminal_can_reach_shell_broker():
    tool = {"kind": "other", "title": "Run mcp_marui_terminal", "rawInput": {"command": "pwd", "toolSummary": "Directory"}}
    assert marui_terminal_bridge(tool)
    assert marui_terminal_bridge(tool | {"title": "Run mcp_marui_ff7dbc26_terminal"})
    assert marui_terminal_bridge(tool | {"title": "Run marui_ff7dbc26/terminal"})
    assert not marui_terminal_bridge(tool | {"title": "Run mcp_another_terminal"})
    assert not marui_terminal_bridge(tool | {"title": "Run mcp_marui_ff7dbc26_other"})
    assert not marui_terminal_bridge(tool | {"kind": "execute"})
    assert not marui_terminal_bridge(tool | {"rawInput": {"command": "pwd", "path": "/state"}})


def test_saved_image_cannot_follow_links(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "antigravity" / "relay.py"
    spec = importlib.util.spec_from_file_location("gateway_antigravity_relay", path)
    relay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(relay)
    monkeypatch.setattr(relay, "CONFIG", tmp_path / "settings.json")
    conversation = tmp_path / "brain" / FOREIGN
    conversation.mkdir(parents=True)
    photo = conversation / "preview.png"
    photo.write_bytes(base64.b64decode(PNG))
    assert relay.saved_image(FOREIGN, "preview.png") == PNG
    assert relay.saved_image(FOREIGN, "../preview.png") is None
    (conversation / "link.png").symlink_to(photo)
    with pytest.raises(OSError):
        relay.saved_image(FOREIGN, "link.png")


@pytest.mark.asyncio
async def test_antigravity_acp_session_lifecycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("app.main.RATE_LIMIT", 120)
    socket = "agy.sock"
    sessions = {}
    examined = []
    model_option = {
        "id": "model", "type": "select", "category": "model", "currentValue": "gemini-fake",
        "options": [{"name": "Gemini fake", "value": "gemini-fake"}, {"name": "Gemini other", "value": "gemini-other"}],
    }
    authors = set()
    prompts = {}
    permissions = {}
    terminal_requests = {}
    terminal_tokens = {}
    memory_tokens = {}
    examined_policy_sessions = {}
    cleaned = []
    classifiers = set()
    image_requests = []
    applied_instructions = {}
    instruction_injections = {}

    async def cleanup(reader, writer):
        request = json.loads(await reader.readline())
        if "image" in request:
            image_requests.append(request["image"])
            reply = {"data": PNG}
        else:
            sid = request["delete"]
            cleaned.append(sid)
            reply = {"deleted": sessions.pop(sid, None) is not None}
        writer.write(json.dumps(reply).encode() + b"\n")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async def acp(reader, writer):
        async def send(frame):
            writer.write(json.dumps({"jsonrpc": "2.0", **frame}).encode() + b"\n")
            await writer.drain()

        try:
            while raw := await reader.readline():
                request = json.loads(raw)
                method, params = request.get("method"), request.get("params") or {}
                if method is None:
                    if request.get("id") in terminal_requests:
                        prompt, sid = terminal_requests.pop(request["id"])
                        assert request["result"]["outcome"] == {"outcome": "selected", "optionId": "once"}
                        terminal_reader, terminal_writer = await asyncio.open_unix_connection("test-terminal.sock")
                        terminal_writer.write(json.dumps({"token": terminal_tokens[sid], "command": "pwd"}).encode() + b"\n")
                        await terminal_writer.drain()
                        terminal_result = json.loads(await terminal_reader.readline())
                        terminal_writer.close()
                        await terminal_writer.wait_closed()
                        await send({"method": "session/update", "params": {"sessionId": sid, "update": {
                            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": terminal_result["output"]},
                        }}})
                        await send({"id": prompt, "result": {"stopReason": "end_turn"}})
                        continue
                    if request.get("id") in permissions:
                        prompt, expected = permissions.pop(request["id"])
                        assert request["result"]["outcome"] == {"outcome": "selected", "optionId": expected}
                        if request["id"] in {"test-policy-allow", "test-policy-ask"}:
                            await send({"method": "session/update", "params": {
                                "sessionId": examined_policy_sessions.pop(request["id"]), "update": {
                                    "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "승인 후 답변"},
                                },
                            }})
                        await send({"id": prompt, "result": {"stopReason": "end_turn"}})
                        continue
                    authors.add(request["result"]["outcome"]["optionId"])
                    continue
                examined.append(method)
                sid = params.get("sessionId")
                if method == "initialize":
                    result = {"protocolVersion": 1, "agentCapabilities": {
                        "sessionCapabilities": {"resume": {}, "fork": {}}, "promptCapabilities": {"image": True},
                    }}
                elif method in {"session/new", "session/fork"}:
                    assert params["mcpServers"] == []
                    new = str(uuid.uuid4())
                    sessions[new] = list(sessions.get(sid, ()))
                    result = {"sessionId": new, "configOptions": [model_option]}
                elif method == "session/set_config_option":
                    result = {"configOptions": [model_option | {"currentValue": params["value"]}]}
                elif method in {"session/close", "session/resume"}:
                    assert sid in sessions
                    if params.get("mcpServers"):
                        server, = params["mcpServers"]
                        assert server["name"] == "marui"
                        env = {var["name"]: var["value"] for var in server["env"]}
                        if "MARUI_TERMINAL_TOKEN" in env:
                            terminal_tokens[sid] = env["MARUI_TERMINAL_TOKEN"]
                        if "MARUI_MEMORY_TOKEN" in env:
                            names = {tool["name"] for tool in json.loads(env["MARUI_MEMORY_TOOLS"])}
                            assert names - {"tool_secure_input"} == {
                                "general_memory_search", "general_memory_read", "general_memory_write", "general_memory_edit", "general_memory_delete", "general_fact_lookup",
                                "general_markdown_edit", "report_progress",
                            }
                            memory_tokens[sid] = env["MARUI_MEMORY_TOKEN"]
                    result = {"configOptions": [model_option]}
                elif method == "session/cancel":
                    await send({"id": prompts.pop(sid), "result": {"stopReason": "cancelled"}})
                    continue
                elif method == "session/prompt":
                    text = params["prompt"][0]["text"]
                    if text in {"test-memory-bridge", "test-progress-bridge"}:
                        report = text == "test-progress-bridge"
                        memory_reader, memory_writer = await asyncio.open_unix_connection("test-terminal.sock")
                        memory_writer.write(json.dumps({
                            "token": memory_tokens[sid], "tool": "report_progress" if report else "general_memory_read",
                            "arguments": {"current": "파일 분석 중"} if report else {"topic": "MEMORY.md"},
                        }).encode() + b"\n")
                        await memory_writer.drain()
                        found = json.loads(await memory_reader.readline())
                        memory_writer.close()
                        await memory_writer.wait_closed()
                        assert found["success"]
                        await send({"method": "session/update", "params": {"sessionId": sid, "update": {
                            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": found["output"]},
                        }}})
                        await send({"id": request["id"], "result": {"stopReason": "end_turn"}})
                        continue
                    for block in params["prompt"][1:]:
                        if block.get("text", "").startswith("Gateway key instructions"):
                            applied_instructions[sid] = json.loads(block["text"].split("\n", 1)[1])
                            instruction_injections[sid] = instruction_injections.get(sid, 0) + 1
                    if text == "test-shared-shell":
                        terminal_requests["terminal-request"] = request["id"], sid
                        await send({"id": "terminal-request", "method": "session/request_permission", "params": {
                            "sessionId": sid,
                            "toolCall": {"kind": "other", "title": "Run mcp_marui_terminal", "rawInput": {"command": "pwd"}},
                            "options": [{"kind": "allow_once", "optionId": "once"}, {"kind": "reject_once", "optionId": "no"}],
                        }})
                        continue
                    if text.startswith("test-policy-"):
                        examined_policy_sessions[text] = sid
                        permissions[text] = request["id"], "no" if text == "test-policy-deny" else "once"
                        await send({"id": text, "method": "session/request_permission", "params": {
                            "sessionId": sid,
                            "toolCall": {"kind": "read", "title": "Read test document", "rawInput": {"path": "/workspace/docs/one.md"}},
                            "options": [{"kind": "allow_once", "optionId": "once"}, {"kind": "reject_once", "optionId": "no"}],
                        }})
                        continue
                    if text in {"test-permission", "test-guide", "test-general", "test-denied"}:
                        guide = text == "test-guide"
                        tool = {"kind": "read", "title": "Read guide", "rawInput": {"FilePath": PRODUCT_GUIDE}} if guide else {
                            "kind": "read", "title": "Read document", "rawInput": {"path": "/docs/readme"}}
                        permissions[text] = request["id"], "no" if text in {"test-general", "test-denied"} else "once"
                        await send({"id": text, "method": "session/request_permission", "params": {
                            "sessionId": sid, "toolCall": tool,
                            "options": [{"kind": "allow_once", "optionId": "once"}, {"kind": "reject_once", "optionId": "no"}],
                        }})
                        continue
                    if text == "첨부 확인":
                        assert params["prompt"][2] == {"type": "image", "mimeType": "image/jpeg", "data": "/9j//9k="}
                    if text == "hold":
                        prompts[sid] = request["id"]
                        continue
                    sessions[sid].append(text)
                    await send({"id": "permission", "method": "session/request_permission", "params": {"options": [
                        {"kind": "allow_always", "optionId": "never"}, {"kind": "reject_once", "optionId": "no"},
                    ]}})
                    if text == "첨부 확인":
                        await send({"method": "session/update", "params": {"sessionId": sid, "update": {
                            "sessionUpdate": "agent_message_chunk", "content": {"type": "image", "mimeType": "image/png", "data": PNG},
                        }}})
                    updates = [{"sessionUpdate": "usage_update", "used": 80, "size": 200,
                                "cost": {"amount": 0.02, "currency": "USD"}}]
                    if text != "첨부 확인":
                        response = "응답: " + text
                        if text.startswith("Classify the user's scheduling intent"):
                            classifiers.add(sid)
                            payload = json.loads(text.splitlines()[-1])
                            topics = ["MEMORY.md"] if payload["request"] == "장기기억을 읽을 수 있어?" else []
                            response = json.dumps({"action":"none", "topics":topics})
                        if text == "일반 세션 지침에 한국어로 답하라고 추가해줘.":
                            edit = next(json.loads(block["text"].split("\n", 1)[1]) for block in params["prompt"][1:]
                                        if block["text"].startswith("Gateway general session instructions editor"))
                            response = json.dumps({
                                "token": edit["token"], "instructions": edit["current"] + "\n한국어로 답합니다.",
                            }, ensure_ascii=False)
                            if edit["transport"] == "native":
                                reader_md, writer_md = await asyncio.open_unix_connection("test-terminal.sock")
                                writer_md.write(json.dumps({"token": memory_tokens[sid], "tool": "general_markdown_edit",
                                    "arguments": {"token": edit["token"], "filename": "AGENTS.md",
                                                  "content": edit["current"] + "\n한국어로 답합니다."}}).encode() + b"\n")
                                await writer_md.drain()
                                assert json.loads(await reader_md.readline())["success"]
                                writer_md.close()
                                await writer_md.wait_closed()
                                response = "편집 요청 처리"
                        if text == "test-download":
                            instructions = next(block["text"] for block in params["prompt"][1:]
                                                if block["text"].startswith("Gateway downloadable files"))
                            token = next(line.split(" ", 2)[1] for line in instructions.splitlines()
                                         if line.startswith("<<<MARUI_FILE "))
                            response = f'<<<MARUI_FILE {token} {{"name":"data.bin","encoding":"base64"}}\nAAEC\n<<<END_MARUI_FILE {token}>>>'
                        if text == "나는 답변을 표로 보는 게 편해.":
                            memory = next(block["text"] for block in params["prompt"][1:]
                                          if block["text"].startswith("Gateway automatic general-instruction memory"))
                            marker = next(line for line in memory.splitlines() if line.startswith("<<<MARUI_MEMORY "))
                            response += "\n" + marker + "\n" + json.dumps({"rule": "적절할 때 표로 답변합니다.", "evidence": text})
                        if text == "장기기억을 읽을 수 있어?":
                            lookup = next(block["text"] for block in params["prompt"][1:]
                                          if block["text"].startswith("Gateway requested general memory"))
                            response = lookup.split("\n", 1)[1]
                        if text == "check-key-instructions":
                            response = applied_instructions.get(sid) or "NO_INSTRUCTIONS"
                        if text in {"test-context-count", "test-context-compaction"}:
                            response = str(instruction_injections.get(sid, 0))
                            if text == "test-context-compaction":
                                updates.append({"sessionUpdate": "context_compacted"})
                        if text == "check-key-skills":
                            response = next((block["text"].split("\n", 1)[1] for block in params["prompt"][1:]
                                             if block["type"] == "text" and block["text"].startswith("Gateway key skills")),
                                            "null")
                        if text == "경로 응답":
                            root = "/state/agy/.gemini/antigravity-cli/brain/"
                            own = f"{root}{sid}/app_icon_123.png"
                            response += f"\n\n![미리보기]({own})\n[저장](file://{own})\n![다른 이미지]({root}{FOREIGN}/other.png)"
                        updates.insert(0, {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": response}})
                    for update in updates:
                        await send({"method": "session/update", "params": {"sessionId": sid, "update": update}})
                    result = {"stopReason": "end_turn"}
                else:
                    pytest.fail(f"Unexpected ACP method {method}")
                await send({"id": request["id"], "result": result})
        finally:
            writer.close()
            await writer.wait_closed()

    async with await asyncio.start_unix_server(acp, path=socket), await asyncio.start_unix_server(
        cleanup, path="control.sock",
    ):
        store = Store(tmp_path / "db")
        antigravity = Antigravity(socket=str(socket), owner="human")
        app = create_app(store=store, antigravity=antigravity)
        async with app.router.lifespan_context(app):
            async with store.tx():
                await store.run("INSERT INTO clients (owner_id, token_hash, role, created_at) VALUES (?,?,?,?)",
                                ("human", digest("test"), "user", 0))
                await store.run("INSERT INTO clients (owner_id, token_hash, role, created_at) VALUES (?,?,?,?)",
                                ("other", digest("other"), "user", 0))
                await store.run("INSERT INTO clients (owner_id, token_hash, role, created_at) VALUES (?,?,?,?)",
                                ("admin", digest("test-admin"), "operator", 0))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                data = {"backend": "antigravity"}
                assert (await client.post("/v1/sessions", headers=OTHER, json=data)).status_code == 403
                create_headers = AUTH | {"Idempotency-Key": "once"}
                created = await client.post("/v1/sessions", headers=create_headers, json=data)
                assert created.status_code == 201, created.text
                sid = created.json()["session_id"]
                assert (await client.post("/v1/sessions", headers=create_headers, json=data)).json()["session_id"] == sid
                assert examined.count("session/new") == 1
                path = "/v1/sessions/" + sid
                assert (await client.get(path, headers=OTHER)).status_code == 404
                options = await client.patch(path + "/options", headers=AUTH, json={"model": "gemini-other"})
                assert options.json()["data"][0]["current_value"] == "gemini-other"
                chat = await client.post(path + "/chat", headers=AUTH, json={"message": "테스트"})
                assert chat.status_code == 200, chat.text
                body = chat.json()
                assert body["message"]["content"] == "응답: 테스트"
                assert body["usage"]["context_used_tokens"] == 80 and body["usage"]["cost"]["currency"] == "USD"
                assert authors == {"no"}
                replay = await client.get(f"{path}/turns/{body['turn_id']}/events", headers=AUTH | {"Last-Event-ID": "2"})
                assert "event: message.delta" in replay.text and "event: turn.queued" not in replay.text
                assert (await client.post(path + "/close", headers=AUTH)).json()["status"] == "closed"
                await antigravity.stop()
                assert (await client.post(path + "/resume", headers=AUTH)).json()["status"] == "active"
                fork = await client.post(path + "/fork", headers=AUTH, json={"name": "Branch"})
                assert fork.status_code == 201, fork.text
                branch = "/v1/sessions/" + fork.json()["session_id"]
                assert (await client.get(branch + "/history", headers=AUTH)).json()["data"][0]["message"]["content"] == "응답: 테스트"
                run = await client.post(branch + "/chat", headers=AUTH, json={"message": "hold", "async": True})
                turn = branch + "/turns/" + run.json()["turn_id"]
                async with asyncio.timeout(3):
                    while not prompts:
                        await asyncio.sleep(0.01)
                    await client.post(turn + "/cancel", headers=AUTH)
                    while (await client.get(turn, headers=AUTH)).json()["status"] != "cancelled":
                        await asyncio.sleep(0.02)
                removed = await client.delete(branch, headers=AUTH)
                assert removed.json()["antigravity_history_deleted"] is True
                assert len(classifiers) == 2 and classifiers.issubset(cleaned)
                assert len(cleaned) == len(classifiers) + 1
                assert (await client.get(branch, headers=AUTH)).status_code == 404

                async with store.tx():
                    await store.run("UPDATE clients SET antigravity_access=1, codex_access=0 WHERE owner_id='other'")
                capabilities = await client.get("/v1/capabilities", headers=OTHER)
                assert capabilities.json()["agent_backends"] == ["antigravity"]
                assert (await client.get("/ready", headers=OTHER)).status_code == 200
                listed = await client.get("/v1/antigravity/models", headers=OTHER)
                assert listed.json() == {"data": model_option["options"], "default": "gemini-fake"}
                assert examined[-2:] == ["session/new", "session/close"]
                details = await client.get("/v1/antigravity/models?details=true", headers=OTHER)
                assert details.json()["reasoning"] is None and details.json()["image_input"] is True
                assert (await client.get("/v1/sessions", headers=OTHER)).json()["data"] == []
                assert (await client.get(path, headers=OTHER)).status_code == 404
                second = await client.post("/v1/sessions", headers=OTHER, json=data | {"model": "gemini-other"})
                assert second.status_code == 201, second.text
                assert second.json()["model"] == "gemini-other"
                second_path = "/v1/sessions/" + second.json()["session_id"]
                async with store.tx():
                    store.general_context.write_instructions("other", "Antigravity 지침")
                check = {"message": "check-key-instructions"}
                assert (await client.post(second_path + "/chat", headers=OTHER, json=check)).json()["message"]["content"] == "Antigravity 지침"
                count = {"message": "test-context-count"}
                assert (await client.post(second_path + "/chat", headers=OTHER, json=count)).json()["message"]["content"] == "1"
                await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-context-compaction"})
                assert (await client.post(second_path + "/chat", headers=OTHER, json=count)).json()["message"]["content"] == "2"
                updated = await client.post(second_path + "/chat", headers=OTHER, json={"message": "일반 세션 지침에 한국어로 답하라고 추가해줘."})
                assert "지침을 저장했습니다" in updated.json()["message"]["content"]
                assert (await client.get("/v1/settings", headers=OTHER)).json()["default_instructions"] == "Antigravity 지침\n한국어로 답합니다."
                exported = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-download"})
                file, = exported.json()["message"]["attachments"]
                assert file["name"] == "data.bin" and (await client.get(file["url"], headers=OTHER)).content == b"\x00\x01\x02"
                policy = "기억할 필요가 있다고 판단되면 일반 대화 지침에 자동으로 저장해."
                assert (await client.put("/v1/settings", headers=OTHER, json={"default_instructions": policy})).status_code == 200
                remembered = (await client.post(second_path + "/chat", headers=OTHER, json={
                    "message": "나는 답변을 표로 보는 게 편해.",
                })).json()
                assert remembered["notices"] == ["general_instruction_remembered"]
                assert "MARUI_MEMORY" not in remembered["message"]["content"]
                current = (await client.get("/v1/settings", headers=OTHER)).json()["default_instructions"]
                assert current == policy
                assert (await client.get("/v1/settings/memory", headers=OTHER)).json()["topics"] == [
                    {"name": "MEMORY.md", "entries": ["적절할 때 표로 답변합니다."]},
                ]
                result = (await client.post(second_path + "/chat", headers=OTHER, json={
                    "message": "장기기억을 읽을 수 있어?",
                })).json()
                assert json.loads(result["message"]["content"])["files"] == [
                    {"name": "MEMORY.md", "content": "# 장기기억\n\n## 여러 대화에서 다시 쓸 사실\n- 적절할 때 표로 답변합니다.\n\n## 계속 유효한 결정", "offset": 0, "truncated": False},
                ]
                async with store.tx():
                    store.general_context.write_instructions("other", "")
                assert (await client.post(second_path + "/chat", headers=OTHER, json=check)).json()["message"]["content"] == "NO_INSTRUCTIONS"
                assert (await client.post(second_path + "/chat", headers=OTHER, json={"message": "앱 테스트"})).status_code == 200
                skill = {"name": "요약", "content": "세 문장으로 요약합니다."}
                saved = await client.put("/v1/skills", headers=OTHER, json={"revision": 0, "skills": [skill]})
                assert saved.status_code == 200, saved.text
                check_skills = await client.post(second_path + "/chat", headers=OTHER, json={"message": "check-key-skills"})
                assert json.loads(check_skills.json()["message"]["content"]) == [skill]
                attached = {"message": "첨부 확인", "attachments": [{"kind": "image", "name": "test.jpg", "frames": ["/9j//9k="]}]}
                with_photo = await client.post(second_path + "/chat", headers=OTHER, json=attached)
                assert with_photo.status_code == 200
                assert with_photo.json()["message"]["content"] == ""
                reply = with_photo.json()["message"]["images"][0]["url"]
                history = (await client.get(second_path + "/history", headers=OTHER)).json()["data"][-1]
                upload = history["input"]["attachments"][0]["url"]
                assert history["message"]["images"][0]["url"] == reply
                assert (await client.get(reply, headers=AUTH)).status_code == 404
                assert (await client.get(reply)).status_code == 401
                image = await client.get(reply, headers=OTHER)
                assert image.content == base64.b64decode(PNG) and image.headers["content-type"] == "image/png"
                signed_in = await client.post("/v1/browser/login", headers=OTHER | {"Origin": "https://test"})
                assert signed_in.status_code == 200
                cookie = signed_in.cookies["__Host-llm-chat"]
                browser_image = await client.get(reply, headers={"Cookie": "__Host-llm-chat=" + cookie, "X-Chat-Client": "web"})
                assert browser_image.content == image.content
                assert (await client.get(upload, headers=OTHER)).content == base64.b64decode("/9j//9k=")
                duplicate = (await client.post(second_path + "/fork", headers=OTHER)).json()["session_id"]
                duplicate_history = (await client.get(f"/v1/sessions/{duplicate}/history", headers=OTHER)).json()["data"][-1]
                assert (await client.get(duplicate_history["message"]["images"][0]["url"], headers=OTHER)).content == image.content
                path_reply = await client.post(second_path + "/chat", headers=OTHER, json={"message": "경로 응답"})
                assert path_reply.status_code == 200
                preview, = path_reply.json()["message"]["images"]
                assert len(image_requests) == 1 and image_requests[0]["name"] == "app_icon_123.png"
                assert image_requests[0]["session"] != FOREIGN
                assert (await client.get(preview["url"], headers=OTHER)).content == image.content
                assert (await client.get(preview["url"], headers=AUTH)).status_code == 404

                # Only the public guide can be read with a normal key; other tools leave an explanation.
                guide = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-guide", "async": True})
                general = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-general", "async": True})
                for turn_request, expected in ((guide, []), (general, ["approval_operator_required"])):
                    address = second_path + "/turns/" + turn_request.json()["turn_id"]
                    await client.get(address + "/events", headers=OTHER)
                    turn_result = (await client.get(address, headers=OTHER)).json()
                    assert turn_result["error"] == "empty_response" and turn_result.get("notices", []) == expected

                approval_settings = "/v1/settings/general/tool-approval"
                grant_path = "/v1/admin/keys/other"
                key_update = {"purpose": "General chat", "access": "antigravity"}
                assert (await client.put(approval_settings, headers=OTHER, json={"mode": "auto"})).status_code == 403
                grant = await client.patch(grant_path, headers=ADMIN, json=key_update | {"general_tool_access": True})
                assert grant.status_code == 200, grant.text
                assert grant.json()["role"] == "user" and grant.json()["general_tool_access"] and not grant.json()["shell_access"]
                assert (await client.get(approval_settings, headers=OTHER)).json() == {"enabled": True, "mode": "ask"}

                async def request_policy_turn(message):
                    response = await client.post(second_path + "/chat", headers=OTHER, json={"message": message, "async": True})
                    assert response.status_code == 202, response.text
                    return second_path + "/turns/" + response.json()["turn_id"]

                manual_path = await request_policy_turn("test-policy-ask")
                async with asyncio.timeout(4):
                    while not app.state.gateway.approvals.pending:
                        await asyncio.sleep(.01)
                _, approval_id = next(iter(app.state.gateway.approvals.pending))
                decision_path = manual_path + "/approvals/" + approval_id
                assert (await client.post(decision_path, headers=AUTH, json={"decision": "allow"})).status_code == 404
                assert (await client.post(decision_path, headers=OTHER, json={"decision": "allow_turn"})).status_code == 409
                assert (await client.post(decision_path, headers=OTHER, json={"decision": "allow"})).status_code == 200
                assert "approval.requested" in (await client.get(manual_path + "/events", headers=OTHER)).text

                assert (await client.put(approval_settings, headers=OTHER, json={"mode": "auto"})).status_code == 200
                # Unrelated native file reads still ask, even when workspace edits are automatic.
                read_path = await request_policy_turn("test-policy-ask")
                async with asyncio.timeout(4):
                    while not app.state.gateway.approvals.pending:
                        await asyncio.sleep(.01)
                (_, aid), (_, scope, _) = next(iter(app.state.gateway.approvals.pending.items()))
                assert scope == "general_other"
                assert (await client.post(read_path + "/approvals/" + aid, headers=OTHER, json={"decision":"allow"})).status_code == 200
                assert "approval.requested" in (await client.get(read_path + "/events", headers=OTHER)).text
                assert (await client.patch(grant_path, headers=ADMIN, json=key_update | {"general_tool_access": False})).status_code == 200
                assert (await client.get(approval_settings, headers=OTHER)).json() == {"enabled": False, "mode": "ask"}

                for suffix in ("?scope=shell", "?backend=codex"):
                    assert (await client.get(approval_settings + suffix, headers=OTHER)).status_code == 422
                    assert (await client.put(approval_settings + suffix, headers=OTHER, json={"mode":"auto"})).status_code == 422
                assert (await client.get(approval_settings, headers=OTHER)).json()["mode"] == "ask"

                async def execute(db, owner, channel, args, signal):
                    assert (owner, channel, args) == ("other", "general", {"script":"pwd"})
                    return {"exit_code":0, "stdout":"/workspace", "stderr":""}
                monkeypatch.setattr("app.key_runner.execute", execute)
                async with store.tx():
                    await store.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='other'")
                assert (await client.put("/v1/settings/general/runner/general", headers=OTHER,
                                         json={"connected":True})).status_code == 200
                gateway = app.state.gateway
                gateway.terminal_isolated = antigravity.terminal_enabled = True
                async with await asyncio.start_unix_server(gateway.handle_terminal, path="test-terminal.sock") as broker:
                    monkeypatch.setattr(gateway, "terminal_server", broker)
                    async with store.tx():
                        store.general_context.remember("other", "MEMORY", "침실 조명 이름은 별빛등입니다.")
                    opened = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-memory-bridge"})
                    lookup = json.loads(opened.json()["message"]["content"])
                    reported = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-progress-bridge"})
                    assert reported.json()["reports"][0]["current"] == "파일 분석 중"
                    assert "별빛등" in lookup["files"][0]["content"]
                    for role in ("user", "operator"):
                        async with store.tx():
                            await store.run("UPDATE clients SET role=? WHERE owner_id='other'", (role,))
                        shell_turn = await request_policy_turn("test-shared-shell")
                        events = (await client.get(shell_turn + "/events", headers=OTHER)).text
                        assert "approval.requested" not in events
                        message = (await client.get(shell_turn, headers=OTHER)).json()["message"]
                        assert json.loads(message["content"])["stdout"] == "/workspace"
                monkeypatch.setattr(gateway, "terminal_server", None)
                gateway.terminal_isolated = antigravity.terminal_enabled = False

                request = await client.post(second_path + "/chat", headers=OTHER,
                                            json={"message": "test-permission", "async": True})
                turn_id = request.json()["turn_id"]
                turn_path = second_path + "/turns/" + turn_id
                async with asyncio.timeout(4):
                    while not app.state.gateway.approvals.pending:
                        await asyncio.sleep(.01)
                    _, approval = next(iter(app.state.gateway.approvals.pending))
                approved = await client.post(turn_path + "/approvals/" + approval, headers=OTHER, json={"decision": "allow"})
                assert approved.status_code == 200
                replay = (await client.get(turn_path + "/events", headers=OTHER)).text
                assert "approval.requested" in replay and "approval.resolved" in replay and "Read document" in replay

                denial = await client.post(second_path + "/chat", headers=OTHER, json={"message": "test-denied", "async": True})
                denied_path = second_path + "/turns/" + denial.json()["turn_id"]
                async with asyncio.timeout(4):
                    while not app.state.gateway.approvals.pending:
                        await asyncio.sleep(.01)
                    _, approval = next(iter(app.state.gateway.approvals.pending))
                assert (await client.post(denied_path + "/approvals/" + approval, headers=OTHER,
                                          json={"decision": "deny"})).status_code == 200
                await client.get(denied_path + "/events", headers=OTHER)
                assert (await client.get(denied_path, headers=OTHER)).json()["notices"] == ["approval_user_denied"]

                async with store.tx():
                    await store.run("UPDATE clients SET antigravity_access=0, codex_access=1 WHERE owner_id='other'")
                capabilities = await client.get("/v1/capabilities", headers=OTHER)
                assert capabilities.json()["agent_backends"] == ["codex"]
                assert (await client.get("/v1/antigravity/models", headers=OTHER)).status_code == 403
                assert (await client.get(second_path + "/options", headers=OTHER)).status_code == 403
                assert (await client.post(second_path + "/chat", headers=OTHER, json={"message": "권한 해제"})).status_code == 403
