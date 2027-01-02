"""Deterministic JSONL subprocess. Emits deltas before the turn/start response."""
import json
import base64
import os
import re
import sys
import uuid
from pathlib import Path

threads = {}
secure_continuations = set()
service_destinations = {}
thread_instructions = {}
key_instructions = {}
operating_policy = {}
service_memory = {}
service_memory_injections = {}
key_injection_counts = {}
recent_memories = {}
requested_memories = {}
instruction_edits = {}
document_snapshots = {}
memory_write_policies = {}
artifact_markers = {}
memory_markers = {}
key_skills = {}
marui_markers = {}
service_markers = {}
plan_turns = {}
repairing = set()
cache_payload = {}
service_routing_prompts = {}
service_tool_turns = {}
general_tool_turns = {}
fact_result_ids = {}
active = {}
no_interrupt_event = set()
approval_turns = {}
tool_threads = set()
dynamic_tool_names = {}
search_descriptions = {}
memory_section_guidance = set()


def send(**message):
    print(json.dumps(message, ensure_ascii=False), flush=True)


def event(method, **params):
    send(method=method, params=params)


def write_md(thread,turn,change,**context):
    target={k:change[k] for k in ("scope","path","service_id") if k in change}
    memory_call(thread,turn,"markdown_document",dict(target,action="read"),patch=change,**context)


def memory_call(thread, turn, tool, arguments, **context):
    # Translate the model fixture's example facts into actual read + Markdown operations.
    if tool=="general_memory_write":
        topic=arguments.get("topic","MEMORY")
        path="MEMORY.md" if topic=="MEMORY" else "USER.md"
        change=dict(scope="shared",path=path)
        if "observation" in arguments:
            change.update(observation=arguments["observation"])
        elif "replaces" in arguments:
            change.update(previous=arguments["replaces"],content=arguments["rule"])
        else:
            change.update(append="\n- "+arguments["rule"])
            if arguments.get("evidence") in ("wishlist-item","사용자 메시지에 없는 예시"):
                change.update(ref="invalid")
        return write_md(thread,turn,change,**context)
    if tool=="general_memory_read":
        tool="markdown_document"
        arguments=dict(scope="shared",action="read",path=arguments["topic"]) if arguments else dict(scope="shared",action="list")
    if tool=="general_memory_search":
        tool="markdown_document"
        arguments=dict(scope="shared",action="search",**arguments)
        context["write_reference"]=True

    tool_id = turn + "-" + tool
    if "parallel_sections" in context:
        tool_id = turn + str(arguments["section_id"]) + "-" + tool
    general_tool_turns[tool_id] = thread, turn, context
    event("item/started", threadId=thread, turnId=turn, item={"id": tool_id, "type": "dynamicToolCall", "tool": tool})
    send(id=tool_id, method="item/tool/call", params={
        "threadId": thread, "turnId": turn, "tool": tool, "arguments": arguments,
    })


def memory_example(text):
    if text.startswith("우리집에는 다양한 스마트기기가 있어."):
        return "집 안 스마트기기 요청을 마루이 서비스 채널로 전달하고 응답을 알려줍니다.", text, "preference", []
    return {
        "예약은 보통 아침 8시가 좋아.": ("기본 예약 시간은 아침 8시다.", text, "schedule-preference", []),
        "나는 답변을 표로 보는 게 편해.": ("적절할 때 표로 답변합니다.", text, "preference", ["답변", "표"]),
        "보통 긴 문장은 읽기 어려워.": ("짧은 문장으로 답합니다.", "사용자 메시지에 없는 예시", "preference", ["답변"]),
        "test-service:notes:보고서는 월요일에 작성해.": (
            "보고서는 월요일에 작성합니다.", "보고서는 월요일에 작성해.", "MEMORY", ["보고서"],
        ),
        '침실 조명 이름은 "별빛등"이야.': ("침실 조명 이름은 별빛등입니다.", text, "MEMORY", ["침실", "조명", "별빛등"]),
        "그럼 이 내용을 장기기억에 업데이트 해야하지 않겠어?": (
            "스마트홈 조회 결과는 표로 보고합니다.", "스마트홈 조회 결과는 표로 보여줘.", "MEMORY", ["스마트홈", "표"],
        ),
    }.get(text)


def journal_name():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return "memory/" + str(datetime.now(ZoneInfo("Asia/Seoul")).date()) + ".md"


for line in sys.stdin:
    request = json.loads(line)
    method, params = request.get("method"), request.get("params", {})
    if method is None and request.get("id") in general_tool_turns:
        thread, turn, context = general_tool_turns.pop(request["id"])
        result = request["result"]
        output = json.loads(result["contentItems"][0]["text"])
        event("item/completed", threadId=thread, turnId=turn, item={
            "id": request["id"], "type": "dynamicToolCall", "tool": request["id"].split("-", 1)[1],
        })
        if "parallel_sections" in context:
            assert result["success"], output
            responses = context["parallel_sections"]
            responses.append(output["content"])
            if len(responses) < 3:
                continue
            context = {"reply": json.dumps(sorted(responses), ensure_ascii=False)}
        if context.get("memory_section"):
            assert result["success"], output
            target = {"scope": "shared", "path": "MEMORY.md"}
            assert "기존 밝기 20" in output["content"] and "다른 방" not in output["content"]
            memory_call(thread, turn, "markdown_document", dict(target, action="update",
                        expected_revision=output["revision"], previous="기존 밝기 20", content="기존 밝기 40"),
                        write_reference=True)
            continue
        if context.get("phone_change") and result["success"]:
            change=context["phone_change"]
            change["specs"][0]["id"]=output["items"][0]["id"]
            memory_call(thread,turn,"schedule_tools",change,write_reference=True)
            continue
        if context.get("schedule_request"):
            assert result["success"] and "instructions" in output
            change=context["schedule_request"]
            if change.get("schedule_id")=="first":
                change["schedule_id"]=output["schedules"][0]["schedule_id"]
            memory_call(thread,turn,"schedule_tools",change,write_reference=True)
            continue
        if context.get("retry_file") and result["success"]:
            assert output["status"]=="selected" and output["approval_required"]
            memory_call(thread,turn,"tool_call",dict(tool_id=output["tool_id"],version=output["version"],
                        arguments={"device":output["target"]}),write_reference=True)
            continue
        if "calendar_input" in context:
            assert result["success"],output
            entry=next(t for t in output["tools"] if t["tool_id"]=="gateway.calendar_create")
            memory_call(thread, turn, "tool_call", dict(tool_id=entry["tool_id"],version=entry["version"],
                        arguments=context["calendar_input"]),write_reference=True)
            continue
        if context.get("library") == "search" and result["success"]:
            memory_call(thread, turn, "tool_describe", {"tool_id":output["tools"][0]["tool_id"]}, library="describe")
            continue
        if context.get("library") == "describe" and result["success"]:
            memory_call(thread, turn, "tool_call", {"tool_id":output["tool_id"], "version":output["version"],
                                                    "arguments":{"query":"fixture"}}, write_reference=True)
            continue
        if "patch" in context and result["success"]:
            change=context.pop("patch")
            if not output.get("exists"):
                change["action"]="create"
                if "append" in change:
                    change["content"]=change.pop("append")
            else:
                change["action"]="update"
                change["expected_revision"]=output["revision"]
                if change.get("append") and change["append"].strip() in output["content"]:
                    change.pop("append")
                    change["content"]=output["content"]
            if change.get("previous") and change.get("content") in output["content"]:
                context={"write_reference":True}
            memory_call(thread,turn,"markdown_document",change,**context)
            continue
        if context.get("progress_first"):
            assert result["success"] and output["updated"]
            memory_call(thread, turn, "report_progress", {"current": "분류 중", "next": "집계 예정",
                        "completed": 2, "total": 5}, reply="분류했습니다.")
            continue
        if context.get("web_query") and result["success"]:
            memory_call(thread, turn, "skill_1_web_open", {"url": output["candidates"][0]["url"]},
                        write_reference=True)
            continue
        if context.get("fact_field") and result["success"] and "result_id" in output:
            fact_result_ids[thread] = output["result_id"]
            memory_call(thread,turn,"general_memory_write",{"observation":{"result_id":output["result_id"],"fields":[context["fact_field"]]}},write_reference=True)
            continue
        if "write_after_read" in context:
            memory_call(thread,turn,"general_memory_write",context["write_after_read"],reply="조명 이름을 확인했습니다.")
            continue
        if context.get("saved_device"):
            if context.get("searched_body"):
                source = output["content"]
            else:
                match, = output["files"]
                source = match["excerpt"]
                if not re.search(r"마루이방 조명 \| ([\w-]+)", source):
                    memory_call(thread, turn, "markdown_document", {
                        "action": "read", "scope": "shared", "path": match["path"],
                    }, saved_device=True, searched_body=True)
                    continue
            device = re.search(r"마루이방 조명 \| ([\w-]+)", source)[1]
            reply = json.dumps({"mode": "control", "device": device, "command": "off"})
        elif context.get("lookup"):
            reply = json.dumps({"lookup": output, "agent": key_instructions.get(thread)}, ensure_ascii=False)
        elif context.get("write_reference"):
            reply = json.dumps(output)
        elif "reply" in context:
            reply = context["reply"]
        else:
            reply = json.dumps({"injections": key_injection_counts.get(thread, 0), "memories": output["entries"]})
        event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=reply)
        event("item/completed", threadId=thread, turnId=turn, item={"id": "assistant", "type": "agentMessage", "text": reply})
        event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed"})
        continue
    if method is None and request.get("id") in service_tool_turns:
        thread, turn, step = service_tool_turns.pop(request["id"])
        result = request["result"]
        text_out = result["contentItems"][0]["text"]
        if step == "query":
            parsed = json.loads(text_out)
            used = parsed.get("values", [[None, None, 0]])[1][2] if len(parsed.get("values", [])) > 1 else 0
            reply = f"이번 회계월 공동생활비 사용액은 {used:,}원입니다." if result["success"] else text_out
        elif step == "memory":
            parsed = json.loads(text_out)
            reply = f"장기기억에 반영했습니다: {parsed.get('key')} -> {parsed.get('value')}"
        elif step == "draft":
            parsed = json.loads(text_out)
            reply = f"초안을 준비했습니다(draft_id={parsed['draft_id']}, version={parsed['version']}, 금액={parsed['entry']['amount']}원). 기록할까요?"
        elif step == "confirm":
            parsed = json.loads(text_out)
            if result["success"]:
                reply = f"기록 완료: {parsed['entry']['ledger']} {parsed['entry']['amount']:,}원 ({parsed['sheet']['range']})"
            else:
                reply = f"기록 거부: {parsed.get('error')} - {parsed.get('message')}"
        elif step == "batch-delete-preview":
            assert result["success"]
            reply = "테스트용 가계부 항목 3건을 확인했습니다. 삭제할까요?"
        else:
            reply = text_out
        event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=reply)
        event("item/completed", threadId=thread, turnId=turn, item={"id": "assistant", "type": "agentMessage", "text": reply})
        event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed"})
        continue
    if method is None and request.get("id") in approval_turns:
        thread, turn = approval_turns.pop(request["id"])
        result = request["result"]
        approved = result["success"]
        if request["id"].endswith("-1"):
            following = turn + "-2"
            approval_turns[following] = thread, turn
            send(id=following, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                 "tool": "marui_terminal", "arguments": {"command": "echo second"}})
            continue
        event("item/completed", threadId=thread, turnId=turn,
              item={"id": "assistant", "type": "agentMessage", "text": "allowed" if approved else "declined"})
        event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed"})
        continue
    if "id" not in request or not method:
        continue
    rid = request["id"]
    thread, turn = params.get("threadId"), params.get("turnId")
    if method == "initialize":
        print("simulated non-protocol output", flush=True)
        result = {}
    elif method == "account/read":
        result = {"account": {"type": "chatgpt"}, "requiresOpenaiAuth": True}
    elif method == "model/list":
        result = {"data": [{"id": "test", "model": "test", "isDefault": True,
                            "supportedReasoningEfforts": [{"reasoningEffort": "low"}]}], "nextCursor": None}
    elif method == "thread/start" and type(params.get("ephemeral")) is not bool:
        send(id=rid, error={"code": -32600, "message": "ephemeral must be a JSON boolean"})
        continue
    elif method in {"thread/start", "thread/fork", "thread/resume"}:
        if method != "thread/resume":
            inherited_tools = dynamic_tool_names.get(thread)
            inherited_search = search_descriptions.get(thread, "")
            new = uuid.uuid4().hex
            threads[new] = list(threads.get(thread, ()))
            thread = new
            if params.get("dynamicTools"):
                assert params["dynamicTools"][0]["type"] == "function"
                tool_threads.add(thread)
                for spec in params["dynamicTools"]:
                    if spec["name"] == "tool_search":
                        search_descriptions[thread] = spec["description"]
                    if (spec["name"] == "markdown_document" and
                            "read_section(path, section_id, expected_revision)" in spec["description"]):
                        memory_section_guidance.add(thread)
                    if spec["name"] in ("report_progress", "tool_call"):
                        assert "작업 내역" in spec["description"]
                dynamic_tool_names[thread] = {t["name"] for t in params["dynamicTools"]}
            elif inherited_tools:
                tool_threads.add(thread)
                dynamic_tool_names[thread] = inherited_tools
                search_descriptions[thread] = inherited_search
        else:
            threads.setdefault(thread, [])
        thread_instructions[thread] = params.get("developerInstructions") or ""
        result = {"thread": {"id": thread}}
    elif method == "thread/unsubscribe":
        result = {"status": "unsubscribed"}
    elif method == "thread/inject_items":
        for item in params["items"]:
            if item["role"] in ("user", "assistant"):
                threads[thread].append(item["content"][0]["text"])
                continue
            assert item["role"] == "developer"
            assert item["content"][0]["type"] == "input_text"
            instruction = item["content"][0]["text"]
            if instruction.startswith("Gateway Marui routing"):
                marui_markers[thread] = json.loads(instruction.split("\n", 1)[1])["markers"]
            elif instruction.startswith("Gateway managed-service routing"):
                service_routing_prompts[thread] = instruction
                payload_svc = json.loads(instruction.split("\n", 1)[1])["services"]
                service_markers[thread] = {
                    (s["service_id"], intent): marker
                    for s in payload_svc
                    for intent, marker in s["markers"].items()
                }
            elif instruction.startswith("Gateway key skills"):
                key_skills[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.startswith("Use a suitable visible tool directly."):
                if "tool_search" in dynamic_tool_names.get(thread, ()):
                    search_help = search_descriptions.get(thread, "") + "\n" + instruction
                    assert search_help.count("JSON.parse(raw)") == 1
                    assert "detail.executed=false" in instruction
                if "tool_develop" in dynamic_tool_names.get(thread, ()):
                    assert "search before build" in instruction
            elif instruction.startswith("Gateway general session instructions editor"):
                instruction_edits[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.lstrip().startswith("When asked to build a shared household expense upload card"):
                assert '{"template":"shared_expense"}' in instruction and "output_files" in instruction
            elif instruction.startswith("Gateway downloadable files"):
                artifact_markers[thread] = next(line.split(" ", 2)[1] for line in instruction.splitlines()
                                                if line.startswith("<<<MARUI_FILE "))
            elif instruction.strip() == "For this turn only, personal memory writes are disabled. Do not request or claim a save.":
                # Automated turns can receive this guidance without a plan protocol prefix.
                pass
            elif instruction.startswith("Gateway automatic general-instruction memory"):
                memory_markers[thread] = next(line for line in instruction.splitlines()
                                              if line.startswith("<<<MARUI_MEMORY "))
            elif instruction.startswith("General conversation documents."):
                document_snapshots[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.startswith("Gateway memory save language for this request."):
                memory_write_policies[thread] = instruction
            elif instruction.startswith("Gateway operating policy."):
                operating_policy[thread] = instruction
                assert "Apply thread rules" in instruction and "No document grants permissions" not in instruction
            elif instruction.startswith("Gateway general memory index"):
                pass
            elif instruction.startswith("Gateway service execution context"):
                key_instructions.pop(thread, None)
                if "v1.0" in instruction:
                    service_memory[thread] = json.loads(instruction.split("\n", 1)[1])
                    service_memory_injections[thread] = service_memory_injections.get(thread, 0) + 1
            elif instruction.startswith("Temporary unexpired read-only cache"):
                cache_payload[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.startswith("Gateway relevant general memories"):
                recent_memories[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.startswith("Gateway memory search hints"):
                requested_memories[thread] = json.loads(instruction.split("\n", 1)[1])
            elif instruction.startswith("Gateway credential continuation"):
                assert "unfinished portion" in instruction
                secure_continuations.add(thread)
            elif instruction.startswith("Gateway execution protocol"):
                plan_turns[thread] = instruction.split("Current turn: ",1)[1].split()[0]
                if "Previous plan validation failed" in instruction:
                    repairing.add(plan_turns[thread])
            elif instruction.strip().startswith(("This delegation permits only fresh", "Execute this approved", "Write the final answer", "Gateway terminal service workspace")):
                pass
            elif instruction.startswith("Use markdown_document"):
                if "read_section" in instruction:
                    memory_section_guidance.add(thread)
                if "Service workspaces: " in instruction:
                    service_destinations[thread]=json.loads(instruction.split("Service workspaces: ")[1])
            elif instruction.startswith("For multi-step work"):
                assert "작업 내역" in instruction and "without replaying writes" in instruction
            elif instruction.startswith(("Pending confirmation", "Use ubuntu_runner_shell", "If marui_terminal is absent", "For project files", "If report_progress")):
                pass
            else:
                key_instructions[thread] = json.loads(instruction.split("\n", 1)[1])
                key_injection_counts[thread] = key_injection_counts.get(thread, 0) + 1
        result = {}
    elif method == "turn/start":
        turn = uuid.uuid4().hex
        text = params["input"][0]["text"]
        if text in ("fixture-cell","fixture-denied","fixture-mismatch"):
            send(id=rid,result={"turn":{"id":turn}})
            assert "mcp_1_sheets_batch_update" not in dynamic_tool_names[thread]
            name="mcp_1_sheets_batch_update" if text=="fixture-denied" else "mcp_1_sheets_read_range"
            if text=="fixture-denied":
                send(id=turn+"-forbidden",method="item/tool/call",params={"threadId":thread,"turnId":turn,
                    "tool":name,"arguments":{}})
                event("item/completed",threadId=thread,turnId=turn,item={"id":"a","type":"agentMessage","text":"권한 없음"})
                event("turn/completed", threadId=thread, turn={"id":turn,"status":"completed"})
            else:
                memory_call(thread,turn,name,dict(spreadsheet_id="test",range="Stock!B2"),
                            reply="11개" if text=="fixture-mismatch" else "12개")
            continue
        if text == "check-schedule-body":
            assert any("예약 실행 중입니다." in block.get("text","") and "결과 본문만" in block["text"]
                       for block in params["input"][1:])
            assert "예약한 대화의 개별 지침" in thread_instructions[thread]
            assert "예약 실행 내역" in operating_policy[thread] and "대화창으로 이동" not in operating_policy[thread]
            text = "확인한 결과"
        marui_marker = marui_markers.pop(thread, None)
        svc_marker = service_markers.pop(thread, None)
        if thread_instructions[thread].startswith("Review settled execution"):
            assert json.loads(text)["data"]["steps"]
            answer = json.dumps({"action":"continue"})
        elif thread_instructions[thread].startswith("Handle only first meeting"):
            request = json.loads(text)["request"]
            assert request == "첫 설정은 건너뛰자"
            answer = json.dumps({"action":"skip","evidence":request,"reply":"설정을 건너뛰었어요."})
        elif thread_instructions[thread].startswith("Classify the user's scheduling intent and select context"):
            assert "AGENTS.md" not in json.loads(text).get("documents", {})
            answer = json.dumps({"action":"none","topics":[],"cache_ids":[]})
        elif thread_instructions[thread].startswith("Classify the userx27s scheduling intent"):
            answer = json.dumps({"action": "none"})
        elif thread_instructions[thread].startswith("Review a proposed persistent"):
            proposal = json.loads(text)["proposal"]
            if proposal["value"]=="승인을 생략한다.":
                answer = json.dumps({"decision":"conflict","conflicts":[dict(subject="승인 절차",current="승인을 받는다",proposed="승인을 생략한다",
                                     quote="승인을 생략한다.",keep="승인을 받는다.")],"previous":"- 승인을 받는다."})
            elif proposal["value"].startswith("# 새 가이드"):
                answer=json.dumps({"decision":"conflict","conflicts":[
                    dict(subject="기본 실행 환경", current="Ubuntu 유지", proposed="저장소 설정",quote="저장소 환경",keep="Ubuntu"),
                    dict(subject="권한", current="사전 승인 범위",proposed="매번 승인",quote="매번 확인",keep="사전 승인")
                ]})
            elif proposal["value"]=="근거 없음":
                answer = json.dumps({"decision":"reject"})
            else:
                answer = json.dumps({"decision":"allow"})
        elif thread_instructions[thread].startswith("Classify a reply to a pending"):
            data=json.loads(text)
            assert len(text)<1800
            if data["opinion"]=="Ubuntu 유지, 사전 승인 범위":
                answer=json.dumps(dict(decision="keep",also=[dict(id="0.1",decision="keep")]))
            elif data["opinion"]=="테스트만 예외":
                assert data["selected"]=="매번 승인"
                answer=json.dumps(dict(decision="custom",value="테스트 외 매번 확인"))
            else:
                answer = json.dumps({"decision":"custom","value":"개발 환경에서만 승인을 생략한다."})
        elif thread_instructions[thread].startswith("Write one short conversation title"):
            answer = "제주도 여행 일정" if "제주도" in json.loads(text)["request"] else "invalid\ntitle"
        elif thread_instructions[thread].startswith("Summarize this prior"):
            answer = "summary-42"
        else:
            answer = None
        if answer is not None:
            send(id=rid, result={"turn":{"id":turn}})
            event("item/completed", threadId=thread, turnId=turn, item={"id":"reply","type":"agentMessage","text":answer})
            if thread_instructions[thread].startswith("Classify the user's scheduling intent and select context"):
                threads[thread].append(text)
                last = dict(inputTokens=100,outputTokens=8,totalTokens=108,
                            cachedInputTokens=80 if len(threads[thread])>1 else 0,reasoningOutputTokens=2)
                total = dict(last,totalTokens=108*len(threads[thread]),inputTokens=100*len(threads[thread]),
                             outputTokens=8*len(threads[thread]))
                event("thread/tokenUsage/updated",threadId=thread,turnId=turn,tokenUsage=dict(last=last,total=total))
            event("turn/completed", threadId=thread, turn={"id":turn, "status":"completed"})
            continue
        if text.startswith("recall-file:"):
            request = json.loads(text.split(":", 1)[1])
            send(id=rid, result={"turn": {"id": turn}})
            memory_call(thread, turn, "general_fact_lookup", {"service": "gateway", "connector": "attachments",
                        **request}, write_reference=True)
            continue
        if text.startswith("chat-upload:"):
            preview = params["input"][1]["text"]
            assert "connector='attachments'" in preview and len(preview) < 16000
            meta = json.loads(preview.split("\n", 1)[1])
            args = {"upload_id": meta["upload_id"], **json.loads(text.split(":", 1)[1])}
            send(id=rid, result={"turn": {"id": turn}})
            memory_call(thread, turn, "general_fact_lookup", {"service": "gateway", "connector": "attachments",
                        "tool": "read", "arguments": args}, write_reference=True)
            continue
        if text == "check-attachments":
            assert params["input"][1]["text"].endswith("\n\nfile body")
            assert params["input"][3] == {"type": "image", "url": "data:image/jpeg;base64,/9j//9k="}
            result_image = {"id": "inline", "type": "imageGeneration", "status": "completed", "result": "/9j//9k="}
            root = Path(os.environ["CODEX_HOME"]) / "generated_images"
            for owner in (thread, "other-thread"):
                folder = root / owner
                folder.mkdir(parents=True, exist_ok=True)
                file = folder / "test.jpg"
                file.write_bytes(base64.b64decode(result_image["result"]))
                event("item/completed", threadId=thread, turnId=turn, item={
                    "id": owner, "type": "imageGeneration", "status": "completed", "savedPath": str(file), "fileId": owner,
                })
            event("item/completed", threadId=thread, turnId=turn, item=result_image)
        active[turn] = thread
        result = {"turn": {"id": turn}}
        if text in ("sleep-display", "sleep-hold", "unknown-item", "unknown-no-end", "invalid-sleep"):
            item = {"type":"sleep", "id":"wait", "durationMs":5000}
            if text.startswith("unknown"):
                item = {"type":"commandExecution", "id":"blocked"}
            if text=="invalid-sleep":
                item["durationMs"] = -1
            event("item/started", threadId=thread, turnId=turn, item=item)
            if text != "sleep-display":
                if text == "unknown-no-end":
                    no_interrupt_event.add(turn)
                send(id=rid, result=result)
                continue
            event("item/completed", threadId=thread, turnId=turn, item=item)
        if text.startswith("fixture-schedule "):
            assert "schedule_tools" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"schedule_tools",{"action":"list"},schedule_request=json.loads(text.partition(" ")[2]))
            continue
        if text.startswith("테스트 기억 저장 "):
            number = int(text.rsplit(" ", 1)[-1])
            policy = memory_write_policies[thread]
            body = "Prefers a table." if "descriptions in English" in policy else "표 형식을 선호한다."
            send(id=rid,result=result)
            memory_call(thread,turn,"markdown_document",{
                "scope":"shared","action":"create","path":f"knowledge/fixture-{number}.md",
                "content":f"---\ndescription: \"{body}\"\n---\n\n- {body}",
            }, write_reference=True)
            continue
        if text.startswith("fixture-document "):
            send(id=rid,result=result)
            memory_call(thread,turn,"markdown_document",json.loads(text.partition(" ")[2]),write_reference=True)
            continue
        if text.startswith("test-service:notes:handoff-") and thread in service_memory or text in ("test-service:notes:own-edit","own-connected-edit") and thread in service_memory:
            name=text.split("handoff-")[1] if "handoff-" in text else "AGENTS.md"
            if name=="journal":
                name=journal_name()
            send(id=rid,result=result)
            write_md(thread,turn,dict(scope="service",path=name,append="\n검증한 서비스 원칙 · 테스트 결과"),write_reference=True)
            continue
        if text in ("거실 공기질은 거실 큐브로 측정해.", "거실 조회 전에 센서를 확인해.", "정산 수수료는 500원이에요.", "정산 전에 미분류 항목을 확인해.", "정산 수수료는 500원이에요. 저장하지 마."):
            send(id=rid,result=result)
            sid=next(x["service_id"] for x in service_destinations[thread] if x["service_id"].startswith("connection:")) if text.startswith("거실") else "notes"
            name="AGENTS.md" if "전에" in text else "MEMORY.md"
            write_md(thread,turn,dict(scope="service",service_id=sid,path=name,append="\n- "+text),write_reference=True)
            continue
        if text in ("capacity", "capacity-recovered", "provider-failure"):
            send(id=rid, result=result)
            if text == "provider-failure":
                event("turn/completed", threadId=thread, turn={"id": turn, "status": "failed",
                      "error": {"message": "Provider temporarily unavailable."}})
            else:
                event("error", threadId=thread, turnId=turn, willRetry=True, error={
                    "message": "Reconnecting... 1/5",
                    "additionalDetails": "Selected model is at capacity. Please try a different model."})
                if text == "capacity":
                    continue
                event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed",
                      "items": [{"type": "agentMessage", "id": "ok", "text": "Recovered"}]})
            active.pop(turn)
            continue
        artifact_token = artifact_markers.pop(thread, None)
        memory_marker = memory_markers.pop(thread, None)
        memories = recent_memories.pop(thread, [])
        lookup = requested_memories.pop(thread, None)
        cache = cache_payload.pop(thread, [])
        if text.startswith(("test-card-order-","test-bundle-")) or text in {"test-download", "test-invalid-upload-card", "test-inline-ui", "test-interactive-runner", "test-inline-wav"} or text.startswith("test-reuse "):
            assert artifact_token
            start = "<<<MARUI_FILE " + artifact_token + " "
            end = "<<<END_MARUI_FILE " + artifact_token + ">>>"
            payload = start + '{"name":"자료.csv","encoding":"text"}\nname,count\n예시,1\n\n' + end
            if text.startswith("test-bundle-"):
                def block(name,data,**options):
                    return start+json.dumps(dict(name=name,encoding="text",**options))+"\n"+data+"\n"+end
                if text=="test-bundle-duplicate":
                    payload="\n".join([block("a.txt","a"),block("a.txt","b"),block(".hidden","c")])
                else:
                    n=int(text.rsplit("-",1)[1])
                    payload="\n".join([block("view.html","<p>ok</p>",preview=True)]+
                        [block(str(i)+".txt","x") for i in range(n)])
            if text == "test-invalid-upload-card":
                spec = {"type": "card", "title": "공동생활비", "html": "<form></form>", "runner": {}}
                payload = (start + '{"name":"upload.marui.json","encoding":"text"}\n' + json.dumps(spec)
                           + "\n" + end + "\n" + start + '{"name":"index.html","encoding":"text"}\n'
                           + "<button>업로드</button>\n" + end)
            if text == "test-inline-ui":
                payload = start + '{"name":"form.html","encoding":"text","preview":true,"width":"small"}\n<button onclick="this.textContent=2">1</button>\n' + end
            if text == "test-interactive-runner":
                spec = {"html": "<div>Counter</div>", "stream": {"source": "front", "label": "Live"},
                        "actions": [{"id": "count", "label": "Count", "inputs": [{"id": "n", "label": "N"}],
                                     "python": "def run(args):\n    return {'value': int(args['n']) + 1}"}]}
                payload = start + '{"name":"example.marui.json","encoding":"text","preview":true}\n' + json.dumps(spec) + "\n" + end
            if text == "test-inline-wav":
                import base64, io, wave
                buffer = io.BytesIO()
                with wave.open(buffer, "wb") as wav:
                    wav.setparams((1, 2, 8000, 0, "NONE", ""))
                    wav.writeframes(bytes(16000))
                payload = start + '{"name":"sample.wav","encoding":"base64","preview":true}\n' + base64.b64encode(buffer.getvalue()).decode() + "\n" + end
            if text.startswith("test-reuse "):
                payload = start + json.dumps({"reuse": text.split()[1]}) + "\n" + end
            reply = "CSV를 첨부했습니다.\n" + payload
            chunks = ["CSV를 첨부했습니다.\n", payload[:12], payload[12:]]
            if text.startswith("test-card-order-"):
                mode = text.removeprefix("test-card-order-")
                payload = start + '{"name":"card.html","encoding":"text","preview":true}\n<p>test</p>\n' + end
                if mode == "truncated":
                    payload = payload[:-4]
                if mode == "invalid":
                    payload = payload.replace("card.html", "card.marui.json")
                if mode == "missing":
                    payload = start + '{"display":"lost.html"}\n' + end
                chunks = [payload[:7], payload[7:41], payload[41:65], payload[65:]]
                if mode == "first":
                    chunks.append("\n카드 사용법입니다.")
                else:
                    chunks[:0] = ["카드를 ", "띄웠습니다.\n"]
                reply = "".join(chunks)
            send(id=rid, result=result)
            for chunk in chunks:
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=chunk)
            event("item/completed", threadId=thread, turnId=turn, item={"id": "assistant", "type": "agentMessage", "text": reply})
            event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed"})
            continue
        if text in ("일반 세션 지침에 한국어로 답하라고 추가해줘.","Clear the general session instructions.","USER.md에서 두 문장을 한 문장으로 바꿔줘."):
            send(id=rid,result=result)
            change=dict(scope="shared",path="AGENTS.md",append="\n한국어로 답합니다.")
            if text.startswith("Clear"):
                change=dict(scope="shared",path="AGENTS.md",content="")
            if text.startswith("USER"):
                change=dict(scope="shared",path="USER.md",previous="두 문장",content="한 문장")
            write_md(thread,turn,change,reply=change["path"]+" 지침을 저장했습니다.")
            continue
        if text.startswith("보안 입력 카드에서 계정 연결을 완료했습니다."):
            assert thread in secure_continuations
            data=json.loads(text.split("\n",1)[1])
            assert data["request"].startswith("test-secure-native ")
            assert not {"values","nonce","password","username","label","item"} & data.keys()
            send(id=rid,result=result)
            memory_call(thread,turn,"tool_call",dict(tool_id=data["tool_id"],version=data["version"],
                        arguments={"device":data["target"]}),write_reference=True)
            continue
        if text.startswith("phone-edit-probe "):
            assert "schedule_tools" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"schedule_tools",{"action":"phone_list"},
                        phone_change=json.loads(text.split(" ",1)[1]))
            continue
        if text.startswith("schedule-device-probe "):
            args=json.loads(text.split(" ",1)[1])
            name="schedule_tools" if "specs" in args else "mobile_schedule"
            assert name in dynamic_tool_names[thread], dynamic_tool_names[thread]
            if name=="schedule_tools":
                assert "mobile_schedule" not in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,name,args,write_reference=True)
            continue
        if text.startswith("mobile-probe "):
            assert "sms_list" in dynamic_tool_names[thread], dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"sms_list",json.loads(text.split(" ",1)[1]),write_reference=True)
            continue
        if text.startswith("external-job-probe "):
            assert "external_job" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"external_job",json.loads(text.split(" ",1)[1]),write_reference=True)
            continue
        if text.startswith("notification-probe "):
            assert "send_notification" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"send_notification",json.loads(text.split(" ",1)[1]),write_reference=True)
            continue
        if text.startswith("calendar-probe "):
            send(id=rid,result=result)
            args={"event":json.loads(text.split(" ",1)[1])}
            if "calendar_create" in dynamic_tool_names[thread]:
                memory_call(thread,turn,"calendar_create",args,write_reference=True)
            else:
                memory_call(thread,turn,"tool_search",dict(query="calendar_create",detail="execution"),calendar_input=args)
            continue
        if text.startswith("retry-secure-file "):
            send(id=rid,result=result)
            memory_call(thread,turn,"tool_secure_input",{"attachment_ref":text.split(" ",1)[1]},
                        retry_file=True,write_reference=True)
            continue
        if text.startswith("test-secure-native "):
            assert "tool_secure_input" in dynamic_tool_names[thread]
            send(id=rid,result=result)
            memory_call(thread,turn,"tool_secure_input",json.loads(text.split(" ",1)[1]),write_reference=True)
            continue
        if text.startswith("library-probe"):
            send(id=rid, result=result)
            if text == "library-probe call":
                memory_call(thread, turn, "tool_search", {}, library="search")
            else:
                reply = json.dumps({"history": threads[thread], "names": sorted(dynamic_tool_names[thread])})
                event("item/completed",threadId=thread,turnId=turn,item={"id":"assistant","type":"agentMessage","text":reply})
                event("turn/completed",threadId=thread,turn={"id":turn,"status":"completed"})
            continue
        if text.startswith('{"original":"plan-shell-probe"'):
            send(id=rid, result=result)
            assert "marui_terminal" in dynamic_tool_names[thread]
            memory_call(thread, turn, "marui_terminal", {"command": "pwd"}, reply="checked")
            continue
        if text == "plan-shell-probe":
            send(id=rid, result=result)
            assert "ubuntu_runner_shell" in dynamic_tool_names[thread]
            assert "tool_develop" not in dynamic_tool_names[thread]
            if plan_turns[thread] not in repairing:
                memory_call(thread, turn, "ubuntu_runner_shell", {"script": "pwd"}, reply="invalid plan")
                continue
            reply = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": ["인사"],
                "preview": "- {{step:1}}", "tasks": [{
                "source": text, "approach": "인사를 작성합니다.", "request": "write a short greeting", "after": []}]})
            memory_call(thread, turn, "ubuntu_runner_shell", {"script": "touch demo && cat demo && rm demo"}, reply=reply)
            continue
        if text.startswith("runner-probe"):
            send(id=rid, result=result)
            if "ubuntu_runner_shell" in dynamic_tool_names.get(thread, set()):
                memory_call(thread, turn, "ubuntu_runner_shell", {"script": "pwd"}, write_reference=True)
            else:
                reply = json.dumps({"history":threads[thread], "connected":False})
                event("item/completed",threadId=thread,turnId=turn,item={"id":"assistant","type":"agentMessage","text":reply})
                event("turn/completed",threadId=thread,turn={"id":turn,"status":"completed"})
            continue
        if text == "no-answer" and text not in threads[thread]:
            threads[thread].append(text)
            send(id=rid, result=result)
            event("turn/completed", threadId=thread, turn={"id": turn, "status": "completed"})
            continue
        if text == "wishlist-item-skipped":
            send(id=rid, result=result)
            memory_call(thread, turn, "general_memory_read", {"topic": "MEMORY.md"}, reply="저장했습니다.")
            continue
        if text.startswith(("wishlist-item", "wishlist-rule")):
            send(id=rid, result=result)
            item = text.startswith("wishlist-item")
            memory_call(thread, turn, "general_memory_write", {
                "topic": "MEMORY",
                "rule": "장갑 https://www.musinsa.com/products/7562179" if item else "사고 싶은 물건은 [MEMORY.md](MEMORY.md)에 추가한다.",
                "evidence": "wishlist-item" if text == "wishlist-item-invalid" else (
                    "이 장갑을 저장해" if item else "앞으로 사고 싶은 물건은 같은 파일에 추가해"),
            }, reply="저장했습니다.")
            continue
        if text == "write a short greeting":
            send(id=rid, result=result)
            memory_call(thread, turn, "report_progress", {"current": "인사말 작성 중"}, reply="write a short greeting")
            continue
        if text == "test-report" or (text == "test-service:notes:test-report" and not svc_marker):
            assert "report_progress" in dynamic_tool_names[thread]
            send(id=rid, result=result)
            memory_call(thread, turn, "report_progress", {"current": "데이터 확인 중", "title": "자료 분류"},
                        progress_first=True)
            continue
        if text == "test-tool-approval":
            assert thread in tool_threads
            send(id=rid, result=result)
            tool_id = turn + "-1"
            approval_turns[tool_id] = thread, turn
            send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                 "tool": "marui_terminal", "arguments": {"command": "pwd"}})
            continue
        if "markdown_document" in dynamic_tool_names.get(thread, set()):
            if text == "기기 ID와 조명 목록, 조회 방법을 알려줘.":
                assert thread in memory_section_guidance
                send(id=rid, result=result)
                path = lookup["paths"][0]
                outline = lookup["outlines"][path]
                responses = []
                for item in outline["sections"]:
                    if item["title"] in ("Device ID reuse", "Device reference", "Tool modes and commands"):
                        memory_call(thread, turn, "markdown_document", {
                            "action": "read_section", "scope": "shared", "path": path,
                            "section_id": item["id"], "expected_revision": outline["revision"],
                        }, parallel_sections=responses)
                continue
            if text == "조명 섹션의 밝기를 40으로 기억해줘.":
                assert thread in memory_section_guidance
                send(id=rid, result=result)
                outline = lookup["outlines"]["MEMORY.md"]
                assert "기존 밝기 20" not in str(lookup)
                section, = [item for item in outline["sections"] if item["title"] == "조명"]
                memory_call(thread, turn, "markdown_document", {
                    "action": "read_section", "scope": "shared", "path": "MEMORY.md",
                    "section_id": section["id"], "expected_revision": outline["revision"],
                }, memory_section="read")
                continue
            if text == "마루이방 조명 꺼봐" and lookup:
                assert lookup == {"paths": ["knowledge/smart-home-devices.md"]}
                send(id=rid, result=result)
                memory_call(thread, turn, "markdown_document", {
                    "action": "search", "scope": "shared", "path": lookup["paths"][0], "query": "마루이방 조명",
                }, saved_device=True)
                continue
            if text == "침실 조명 이름은 은하등이다.":
                assert lookup["paths"] == ["MEMORY.md"]
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "MEMORY", "rule": text, "evidence": text, "replaces": "침실 조명 이름은 별빛등이다.",
                }, reply="조명 이름을 확인했습니다.")
                continue
            if text.startswith("일반 대화에서는 두 문장이 편해"):
                docs = document_snapshots[thread]
                assert set(docs) == {"USER.md", "SOUL.md", "IDENTITY.md"}
                assert "기존 문구" in docs["USER.md"]
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "general-preference", "rule": "두 문장으로 답한다.", "evidence": text,
                }, write_reference=True)
                continue
            if text == "일반 대화는 세 문장이 좋아.":
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_read", {"topic": "USER.md"}, write_after_read={
                    "topic": "general-preference", "rule": "세 문장으로 답한다.", "evidence": text,
                    "replaces": "한 문장으로 답한다.",
                })
                continue
            if text == "내 모니터는 A 모델이야. 장기기억에 저장해줘.":
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "document-user", "evidence": "내 모니터는 A 모델이야.", "rule": "모니터는 A 모델입니다.",
                }, reply="확인했습니다.")
                continue
            if text == "test-workspace-edit":
                assert not {"workspace_read_file", "workspace_apply_patch"} & dynamic_tool_names[thread]
                send(id=rid, result=result)
                memory_call(thread, turn, "general_fact_lookup", {
                    "service": "gateway", "connector": "workspace", "tool": "workspace_apply_patch",
                    "arguments": {"patch": "*** Begin Patch\n*** Add File: notes.txt\n+ok\n*** End Patch"},
                }, write_reference=True)
                continue
            if text.startswith('{"original":"시험 기관의 공식 주소를 검색'):
                summary = json.loads(text)
                page, = summary["results"][0]["sources"]
                fact_result_ids[thread] = page["result_id"]
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "MEMORY", "observation": {"result_id": page["result_id"], "fields": [
                        "잘못된 주소" if "불일치" in summary["original"] else "시험 기관 주소는 서울시 중구입니다."]},
                }, write_reference=True)
                continue
            if text.startswith("시험용 기기를 조회해줘"):
                send(id=rid, result=result)
                field = "status" if "상태" in text else "room" if "위치" in text else "name"
                memory_call(thread, turn, "general_fact_lookup", {
                    "service": "smart-home", "connector": "home-mcp", "tool": "list_devices", "arguments": {},
                }, fact_field="devices.0." + field, write_reference=True)
                continue
            if text in {"다른 턴의 조회 결과를 써줘.", "다른 턴의 조회 결과를 기억해줘."}:
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "MEMORY",
                    "observation": {"result_id": fact_result_ids[thread], "fields": ["devices.0.name"]},
                }, write_reference=True)
                continue
            if text.startswith("앞으로 취침 모드 요청에는"):
                topic = re.search(r"`([a-zA-Z-]+\.md)`", text).group(1)
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_write", {
                    "topic": "MEMORY", "rule": f"취침 모드 요청은 [{topic}]({topic})를 참고합니다.",
                    "keywords": ["취침 모드"], "evidence": text,
                }, write_reference=True)
                continue
            if text == "취침 모드 안내해줘.":
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_search", {"query": "취침 모드"},
                            read_match=True, follow_reference=True)
                continue
            if text == "침실 조명 이름은 달빛등이야. 장기기억에 수정해줘.":
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_read", {"topic": "MEMORY.md"}, write_after_read={
                    "topic": "MEMORY", "rule": "침실 조명 이름은 달빛등입니다.",
                    "evidence": "침실 조명 이름은 달빛등이야.", "keywords": ["침실", "조명"],
                    "replaces": "침실 조명 이름은 별빛등입니다.",
                })
                continue
            if text == "test-context:침실 조명을 켜줘" or text == "그거 이름이 뭐였지?":
                send(id=rid, result=result)
                memory_call(thread, turn, "general_memory_search", {"query": "침실 조명"},
                            read_match=text == "그거 이름이 뭐였지?")
                continue
            if text == "장기기억을 읽을 수 있어?" or (filename := re.search(r"[a-zA-Z-]+\.md", text)) and (
                "읽어줘" in text or "보여줘" in text
            ):
                send(id=rid, result=result)
                args = {} if text == "장기기억을 읽을 수 있어?" else {"topic": filename.group()}
                memory_call(thread, turn, "general_memory_read", args, lookup=True)
                continue
            if example := memory_example(text):
                rule, evidence, topic, keywords = example
                send(id=rid, result=result)
                reply = (svc_marker or {}).get(("notes", "dispatch"), "응답 " + text)
                memory_call(thread, turn, "general_memory_write",
                            {"rule": rule, "evidence": evidence, "topic": topic, "keywords": keywords}, reply=reply)
                continue
        if text == "시험 기관 공식 주소 확인":
            assert "skill_1_web_search" in dynamic_tool_names[thread]
            assert "general_memory_read" not in dynamic_tool_names[thread]
            send(id=rid, result=result)
            memory_call(thread, turn, "skill_1_web_search", {"query": "시험 기관 공식 주소"}, web_query=True)
            continue
        if text == "test-service:notes:bash" and "ubuntu_runner_shell" in dynamic_tool_names.get(thread, set()):
            send(id=rid, result=result)
            tool_id = turn + "-bash"
            service_tool_turns[tool_id] = thread, turn, "bash"
            source = "set -eu\nuname -s\nprintf 'print(6 * 7)\\n' > calc.py\npython3 calc.py"
            send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                 "tool": "ubuntu_runner_shell", "arguments": {"script": source, "output_files": ["calc.py", "picture.jpg"]}})
            continue
        if text == "test-service:terminal:hello" and "terminal_run_code" in dynamic_tool_names.get(thread, set()):
            send(id=rid, result=result)
            tool_id = turn + "-terminal"
            service_tool_turns[tool_id] = thread, turn, "terminal"
            send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                 "tool": "terminal_run_code", "arguments": {"language": "python", "source": "print('Hello World')",
                                                              "output_files": ["result.txt"]}})
            continue
        if text == "가계부에 태블릿, 가방, 가방 고리는 테스트 항목이라 지우고" and "service_wait_for_confirmation" in dynamic_tool_names.get(thread, set()):
            send(id=rid, result=result)
            tool_id = turn + "-batch-delete-preview"
            service_tool_turns[tool_id] = thread, turn, "batch-delete-preview"
            send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                 "tool": "service_wait_for_confirmation", "arguments": {"reference": "test-ledger-items"}})
            continue
        if "sheets_read_range" in dynamic_tool_names.get(thread, set()):
            if text == "이번 회계월 공동생활비 사용액을 알려줘":
                send(id=rid, result=result)
                tool_id = turn + "-svc-q"
                service_tool_turns[tool_id] = thread, turn, "query"
                send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                     "tool": "sheets_read_range", "arguments": {"range": "12월!A3:K6"}})
                continue
            if text == "앞으로 주유비는 공동생활비로 넣어줘":
                send(id=rid, result=result)
                write_md(thread,turn,dict(scope="service",path="MEMORY.md",append="\n- 주유비: 공동생활비 / 기름값"),
                         reply="장기기억에 반영했습니다.")
                continue
            if text.startswith("지출 기록:"):
                send(id=rid, result=result)
                tool_id = turn + "-svc-d"
                service_tool_turns[tool_id] = thread, turn, "draft"
                send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                     "tool": "ledger_prepare_draft", "arguments": {
                         "date": "2026-12-07", "ledger": "공동생활비", "category": "기름값",
                         "item": "GS주유소", "amount": 50000, "payment_method": text.rsplit(maxsplit=1)[-1],
                     }})
                continue
            if text.startswith("초안 승인:"):
                _, draft_id, ver = text.split(":")
                send(id=rid, result=result)
                tool_id = turn + "-svc-c"
                service_tool_turns[tool_id] = thread, turn, "confirm"
                send(id=tool_id, method="item/tool/call", params={"threadId": thread, "turnId": turn,
                     "tool": "ledger_confirm_draft", "arguments": {"draft_id": draft_id, "version": int(ver)}})
                continue
        if text == "stop-process":
            sys.exit(3)
        if text not in {"hold", "fail"}:
            previous = threads[thread][-1:] if text == "previous" else []
            answer = "응답 " + (previous[0] if previous else text)
            if text == "check-key-instructions":
                answer = "\n".join(filter(None, (thread_instructions.get(thread), key_instructions.get(thread)))) or "NO_INSTRUCTIONS"
            if text == "check-connected-service-settings":
                answer = json.dumps(service_memory.get(thread), ensure_ascii=False)
            if text in ("test-service:household-ledger:check-managed-memory", "test-service:notes:check-managed-memory") and not svc_marker:
                answer = json.dumps({
                    "instructions": thread_instructions.get(thread),
                    "memory": service_memory.get(thread),
                    "injections": service_memory_injections.get(thread, 0),
                }, ensure_ascii=False)
            if text.startswith("test-context:"):
                answer = json.dumps({"injections": key_injection_counts.get(thread, 0), "memories": memories})
            if lookup is not None:
                answer = json.dumps({"lookup": lookup, "agent": key_instructions.get(thread)}, ensure_ascii=False)
            if text == "test-cache-payload":
                answer = json.dumps(cache)
            if text == "test-context:compact":
                event("item/completed", threadId=thread, turnId=turn, item={"type": "contextCompaction"})
            if text == "check-key-skills" or (text == "test-service:notes:check-key-skills" and not svc_marker):
                answer = json.dumps(key_skills.get(thread), ensure_ascii=False)
            threads[thread].append(text)
            intent = "relay" if text.startswith("마루이 서비스에 전달해 줘.") else None
            svc_intent = None
            if text.startswith("test-service:"):
                destination = text.split(":")[1]
                svc_intent = (destination, "dispatch")
            elif text == "이번 회계월 공동생활비 사용액을 알려줘":
                svc_intent = ("household-ledger", "ledger_query") if (svc_marker and ("household-ledger", "ledger_query") in svc_marker) else ("household-ledger", "dispatch")
            elif text == "앞으로 주유비는 공동생활비로 넣어줘" or text.startswith("지출 기록:") or text.startswith("초안 승인:"):
                svc_intent = ("household-ledger", "ledger_record") if (svc_marker and ("household-ledger", "ledger_record") in svc_marker) else ("household-ledger", "dispatch")
            if text.startswith("fixture-lookup:"):
                answer=json.dumps(dict(execution_plan=plan_turns.pop(thread),single_lookup=dict(
                    service_id="stock",intent="dispatch",source=text,request=text.split(":")[1],cache_tier="none")))
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant",delta=answer)
            elif text.startswith('{"original"') and "fixture-lookup:" in text:
                answer="종합 완료"
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant",delta=answer)
            elif text.startswith("시험 기관의 공식 주소를 검색"):
                assert not {"general_web_open", "general_web_search"} & dynamic_tool_names[thread]
                assert ("web-search", "dispatch") in svc_marker
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": ["공식 주소"],
                    "tasks": [{"service_id": "web-search", "intent": "dispatch", "source": text,
                               "approach": "공식 주소를 조회합니다.", "request": "시험 기관 공식 주소 확인", "after": []}],
                    "preview": "- {{step:1}}"}, ensure_ascii=False)
            elif text == "우리집 통장 계좌들 알아?":
                preamble = "가계부 서비스에 등록 계좌를 조회할 수 있는지 확인하겠습니다."
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="progress", delta=preamble)
                event("item/completed", threadId=thread, turnId=turn,
                      item={"id": "progress", "type": "agentMessage", "text": preamble})
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": ["등록 계좌"],
                    "tasks": [{"service_id": "household-ledger", "intent": "dispatch", "source": text,
                               "approach": "등록 계좌를 조회합니다.", "request": "등록 계좌 목록을 조회해 주세요.", "after": [], "cache_tier":"short"}],
                    "preview": "- {{step:1}}"}, ensure_ascii=False)
                for chunk in (answer[:5], answer[5:]):
                    event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=chunk)
            elif text.startswith('{"original"') and "우리집 통장" in text:
                ledger_result, = json.loads(text)["results"]
                assert ledger_result["status"] == "completed" and "등록 계좌 목록" in ledger_result["result"]
                answer = "등록 계좌 조회가 완료되었습니다."
            elif text == "전등 점검, 생활비 조회, 인사":
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": ["전등 점검","생활비 집계","인사"],
                    "preview": "**작업 계획**\n\n- {{step:1}}\n- {{step:2}}\n- {{step:3}}", "tasks": [
                    {"service_id": "marui", "intent": "relay", "source": "전등 점검",
                     "approach": "거실 전등의 현재 상태를 확인합니다.", "request": "거실 전등 상태를 조회해 주세요.", "after": []},
                    {"service_id": "household-ledger", "intent": "dispatch", "source": "생활비 조회",
                     "approach": "장부에서 생활비 사용액을 합산합니다.", "request": "생활비 사용액을 집계해 주세요.", "after": []},
                    {"source": "인사",
                     "approach": "짧은 인사말을 작성합니다.", "request": "write a short greeting", "after": [1]}]})
            elif text.startswith('{"original"') and "전등 점검" in text:
                evidence = json.loads(text)["results"]
                assert all(item["status"] == "completed" for item in evidence)
                assert evidence[0]["result"] == "전등 꺼짐"
                assert "생활비 사용액" in evidence[1]["result"]
                assert "write a short greeting" in evidence[2]["result"]
                answer = "전등과 생활비를 확인했습니다."
            elif text == "먼저 기준을 정하고 마지막으로 비교해줘":
                titles = ["기준", "비교"]
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": titles,
                    "preview": "\n".join("{{step:" + str(i+1) + "}}" for i in range(len(titles))),
                    "tasks": [{"source":text, "request":title,
                               "approach":title, "after":[1] if i else []} for i,title in enumerate(titles)]})
            elif text.startswith("https://www.musinsa.com/products/7562179"):
                titles = ["목록 생성", "규칙 저장"]
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": titles,
                    "preview": "{{step:1}} + {{step:2}}",
                    "tasks": [{"source":text,
                               "request":request, "requires_memory_write":True, "approach":titles[i], "after":[1] if i else []}
                              for i,request in enumerate(["wishlist-item-invalid" if "invalid" in text else
                                  "wishlist-item-skipped" if "skipped" in text else "wishlist-item", "wishlist-rule"])]})
            elif text.startswith('{"original"') and "wishlist-item" in text:
                results = json.loads(text)["results"]
                receipts = results[0]["general_memory"]
                assert receipts.pop("deleted") == 0
                if results[0]["status"] == "failed":
                    assert receipts == {"saved": 0, "unchanged": 0}
                    assert results[1]["status"] == "failed"
                else:
                    assert receipts in ({"saved": 1, "unchanged": 0}, {"saved": 0, "unchanged": 1})
                    assert results[1]["general_memory"]["saved"] == 1
                answer = "저장 실패" if "failed" in text else "저장 완료"
            elif text == "test-clarification":
                answer = json.dumps({"gateway_clarification": "어디에서 진행할까요?", "options": ["터미널", "일반 대화"]})
            elif text == "test-developer-plan":
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables":["개발"], "preview":"{{step:1}}",
                    "tasks":[{"service_id":"terminal", "intent":"dispatch","source":text,"approach":"개발 후 검사합니다.",
                        "request":"build camera viewer","after":[],"development_context":{
                        "project":"camera","select_project":True,"exclusions":["녹화"],
                        "references":[{"role":"user","quote":"dark mode"},{"role":"assistant","quote":"응답 dark mode"}],
                        "files":["example.py"]}}]})
            elif text.startswith("build camera viewer"):
                assert "응답 dark mode" in text and "unrelated" not in text
                assert "print(42)" in params["input"][1]["text"]
                answer = "개발 에이전트에 전달됨"
            elif text.startswith('{"original"') and "build camera viewer" in text:
                answer = "개발 요약 완료"
            elif text == "승인 절차 변경 요청 후 결과 보고":
                answer = json.dumps({"execution_plan":plan_turns.pop(thread),"deliverables":["변경","보고"],
                    "preview":"{{step:1}} {{step:2}}","tasks":[
                    {"source":text,"request":"문서 충돌 단계","approach":"문서 변경","after":[]},
                    {"source":text,"request":"write a short greeting","approach":"결과 보고","after":[1]}]})
            # Plan fixture extension point
            elif text in ("test-approved-plan", "test-progress-plan"):
                answer = json.dumps({"execution_plan": plan_turns.pop(thread), "deliverables": ["인사"], "preview": "- {{step:1}}", "tasks": [
                    {"source": text,
                     "approach": "짧은 인사말을 작성합니다.", "request": "write a short greeting", "after": []}]})
                if text == "test-progress-plan":
                    event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="progress", delta="계획을 정리합니다.")
                    event("item/completed", threadId=thread, turnId=turn,
                          item={"id":"progress", "type":"agentMessage", "phase":"commentary", "text":"계획을 정리합니다."})
                    answer = json.dumps(json.loads(answer), indent=2)
            elif text.startswith('{"original"') and "write a short greeting" in text:
                answer = "최종 인사입니다."
            elif text == "test-multipart-markdown":
                preamble = "마루이의 역할을 확인해서 설명할게요."
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="preamble", delta=preamble)
                event("item/completed", threadId=thread, turnId=turn,
                      item={"id": "preamble", "type": "agentMessage", "phase":"commentary", "text": preamble})
                answer = "## 나는 마루이예요\n\n우리 집의 AI 비서예요."
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[:2])
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[2:])
            elif svc_marker and text.startswith("내일 수원 날씨를 한번 알아보고, 가계부에 태블릿"):
                prompt = service_routing_prompts[thread]
                assert "explicitly requested actions" in prompt
                assert "스마트홈 기기의 상태 조회나 명시적인 제어 요청" not in prompt
                assert "마루이 서비스에 요청을 전달하라고 명시한 경우에만" in prompt
                ledger_route = json.loads(svc_marker[("household-ledger", "dispatch")])
                answer = json.dumps({
                    "service_batch": ledger_route["service_route"],
                    "general_reply": "수원 날씨 테스트 응답",
                    "tasks": [
                        {"service_id": "household-ledger", "intent": "dispatch",
                         "request": "가계부에 태블릿, 가방, 가방 고리는 테스트 항목이라 지우고"},
                        {"service_id": "marui", "intent": "relay", "request": "침실 전등을 꺼줘"},
                    ],
                }, ensure_ascii=False)
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer)
            elif svc_marker and text.startswith(("복합 조회:", "잘못된 복합 조회:")):
                ledger_route = json.loads(svc_marker[("household-ledger", "dispatch")])
                ledger_part = "지난달 식비 알려줘" if text.startswith("복합") else "요청에 없는 가계부 내용"
                answer = json.dumps({
                    "service_batch": ledger_route["service_route"],
                    "general_reply": "HEPA는 고효율 미립자 필터입니다.",
                    "tasks": [
                        {"service_id": "household-ledger", "intent": "dispatch", "request": ledger_part},
                        {"service_id": "marui", "intent": "relay", "request": "공기청정기 상태 알려줘"},
                    ],
                }, ensure_ascii=False)
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[:9])
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[9:])
            elif marui_marker and intent in marui_marker:
                answer = marui_marker[intent]
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[:8])
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[8:])
            elif svc_marker and svc_intent in svc_marker:
                answer = svc_marker[svc_intent]
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[:8])
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer[8:])
            elif svc_marker and text == "test-smart-home" and ("smart-home", "relay") in svc_marker:
                answer = svc_marker[("smart-home", "relay")]
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer)
            elif svc_marker and text == "test-service1" and ("service1", "relay") in svc_marker:
                answer = svc_marker[("service1", "relay")]
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer)
            else:
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=answer)
            if memory_marker and (example := memory_example(text)):
                rule, evidence, topic, keywords = example
                tail = "\n" + memory_marker + "\n" + json.dumps({"rule": rule, "evidence": evidence, "topic": topic, "keywords": keywords})
                answer += tail
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=tail[:12])
                event("item/agentMessage/delta", threadId=thread, turnId=turn, itemId="assistant", delta=tail[12:])
            event("item/completed", threadId=thread, turnId=turn,
                  item={"id": "assistant", "type": "agentMessage", "text": answer})
            usage = {"inputTokens": 3, "outputTokens": 2, "totalTokens": 5,
                     "cachedInputTokens": 0, "reasoningOutputTokens": 0}
            event("thread/tokenUsage/updated", threadId=thread, turnId=turn,
                  tokenUsage={"last": usage, "total": usage})
        send(id=rid, result=result)
        if text != "hold":
            active.pop(turn)
            final = {"id": turn, "status": "failed" if text == "fail" else "completed"}
            if text == "check-attachments":
                final["items"] = [result_image]
            event("turn/completed", threadId=thread, turn=final)
        continue
    elif method == "turn/interrupt":
        if turn in no_interrupt_event:
            no_interrupt_event.remove(turn)
        elif turn in active:
            active.pop(turn)
            event("turn/completed", threadId=thread, turn={"id": turn, "status": "interrupted"})
        result = {}
    else:
        send(id=rid, error={"code": -32601, "message": "Unknown method"})
        continue
    send(id=rid, result=result)
