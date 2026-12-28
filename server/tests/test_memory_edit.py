"""Native document operations run against disposable keys with no external model."""
import asyncio
import json

import pytest

from app import markdown_edit, service_documents, tool_schema
from app.general_context import DEFAULT_DOCUMENTS
from test_gateway import KEY, OTHER, server, session

pytestmark=pytest.mark.asyncio


async def editor(server, instant=False, message="앞으로 이 규칙들을 적용해 줘.", **flags):
    sid=((await server.post("/v1/sessions/instant",headers=KEY)).json()["session_id"] if instant
         else (await session(server)).split("/")[-1])
    gateway=server.gateway
    db=gateway.db
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at) VALUES('fixture',?,'running','test',?,1)",(sid,json.dumps(message)))
        row=await db.one("SELECT * FROM turns WHERE turn_id='fixture'")
        db.general_context.ensure_documents("first")
    turn=dict(row,owner_id="first",instant=instant,**flags)
    signal=asyncio.Event()
    async def call(action,path=None,**values):
        args=dict(scope="shared",action=action)|values
        if path:
            args["path"]=path
        ok,result=await gateway.call_general_tool(turn,signal,"markdown_document",args)
        data=json.loads(result)
        assert ok==("error" not in data)
        return data
    return call,signal,db.general_context.scope("first")


@pytest.mark.parametrize("instant",[False,True])
@pytest.mark.parametrize("phase",[{},{"read_only_plan":True,"plan_mode":True},{"plan_target":"general"},{"plan_target":"summary","read_only_plan":True}])
async def test_batch_links_history_and_plan(server,instant,phase):
    call,signal,root=await editor(server,instant,**phase)
    rev=(await call("read","AGENTS.md"))["revision"]
    name="업무 자료/정산.md"
    changes=[dict(action="create",path=name,content="가"*25000)]+[
        dict(action="create",path=f"자료/{i}.md",content=str(i)) for i in range(25)]
    link="\n[분류 기준](업무 자료/정산.md)"
    changes.append(dict(action="update",path="AGENTS.md",append=link,expected_revision=rev))
    result=await call("apply",changes=changes)
    assert result["status"]=="updated",result
    assert (await call("apply",changes=changes))["replayed"]
    assert len((await call("list"))["files"])==32
    assert any(f["path"]==name for f in (await call("search",query="정산"))["files"])
    file=await call("read",name)
    assert file["truncated"]
    overwrite=await call("update",name,expected_revision=file["revision"],content="전체 교체")
    assert overwrite["error"]=="complete_read_required"
    assert (await call("delete",name,expected_revision=file["revision"]))["error"]=="document_reference_conflict"
    current=await call("read","AGENTS.md")
    changes=[dict(action="update",path="AGENTS.md",previous=link,content="",expected_revision=current["revision"]),
             dict(action="delete",path=name,expected_revision=file["revision"])]
    assert (await call("apply",changes=changes))["status"]=="updated"
    assert not (root/name).exists()
    history=(await call("history",name))["changes"]
    assert history[0]["restorable"]
    assert (await call("restore",name,version=history[0]["version"],expected_revision="missing"))["status"]=="updated"
    assert (root/name).read_text()=="가"*25000
    assert not server.gateway.approvals.pending


@pytest.mark.parametrize("instant",[False,True])
async def test_conflicts_cancel_and_read_boundary(server,instant):
    call,signal,root=await editor(server,instant)
    file=root/"MEMORY.md"
    file.write_text("first\nfirst\n")
    latest=(await call("list"))["files"]
    rev=next(v["revision"] for v in latest if v["path"]==file.name)
    assert (await call("delete",file.name,expected_revision=rev))["error"]=="read_target_before_edit"
    await call("read",file.name)
    assert (await call("update",file.name,expected_revision=rev,previous="first",content="result"))["error"]=="ambiguous_document_segment"
    file.write_text("다른 세션")
    assert (await call("delete",file.name,expected_revision=rev))["error"]=="memory_version_conflict"
    rev=(await call("read",file.name))["revision"]
    signal.set()
    assert "error" in await call("delete",file.name,expected_revision=rev)
    assert file.read_text()=="다른 세션"


@pytest.mark.parametrize("bad",["../evil.md","/tmp/evil.md","folder/../other.md","a.txt",".uploads/aaa.md","workspace/temp.md","tool_databases/x.md","link/x.md","evil\\x.md"])
async def test_bad_path_never_partially_writes(server,bad):
    call,signal,root=await editor(server)
    (root/"link").symlink_to(root.parent)
    assert "error" in await call("apply",changes=[dict(action="create",path=n,content="test") for n in ("safe.md",bad)])
    assert not (root/"safe.md").exists()


@pytest.mark.parametrize("msg",["이번만 이렇게 해 줘","저장하지 마","do not save it"])
async def test_no_store(server,msg):
    call,signal,root=await editor(server,message=msg)
    assert (await call("create","test.md",content="no"))["error"]=="storage_declined"
    assert not (root/"test.md").exists()


async def test_defaults_deleted_only_once(server):
    call,signal,root=await editor(server)
    for name in DEFAULT_DOCUMENTS:
        rev=(await call("read",name))["revision"]
        assert (await call("delete",name,expected_revision=rev))["status"]=="updated"
    server.gateway.db.general_context.ensure_documents("first")
    assert not list(root.glob("*.md"))
    assert (await call("create","AGENTS.md",content="다시 시작"))["status"]=="updated"


async def test_move_and_search_other_owner(server):
    call,signal,root=await editor(server)
    assert (await call("create","a.md",content="중요한 기록"))["status"]=="updated"
    rev=(await call("read","a.md"))["revision"]
    assert (await call("move","a.md",destination="하위/b.md",expected_revision=rev))["status"]=="updated"
    assert not (root/"a.md").exists()
    assert (root/"하위/b.md").read_text()=="중요한 기록"
    assert (await server.get("/v1/settings/memory/documents/하위/b.md",headers=OTHER)).status_code==404


async def test_recovery_after_interrupted_publish(server,monkeypatch):
    from app import document_files as md
    call,_,root=await editor(server)
    previous=md.put
    def write(path,text):
        if path.name=="second.md" and text=="fail":
            raise OSError("disk full")
        return previous(path,text)
    monkeypatch.setattr(md,"put",write)
    result=await call("apply",changes=[dict(action="create",path="first.md",content="one"),
                                       dict(action="create",path="second.md",content="fail")])
    assert result["saved"] is False and not (root/"first.md").exists()
    assert not (await call("history","first.md"))["changes"]
    db=server.gateway.db
    async with db.tx():
        journal=db.path/".markdown-crash.json"
        journal.write_text(json.dumps([str(root.relative_to(db.path)),{"first.md":None}]))
        (root/"first.md").write_text("incomplete")
        await md.recover(db)
        assert not journal.exists() and not (root/"first.md").exists()


async def test_schedule_append_only(server):
    call,_,root=await editor(server)
    db=server.gateway.db
    async with db.tx():
        await db.run("INSERT INTO schedules(schedule_id,session_id,content,status) SELECT 'schedule',session_id,'기록','completed' FROM turns WHERE turn_id='fixture'")
        await db.run("INSERT INTO automation_messages(turn_id,kind,schedule_id) VALUES('fixture','ai','schedule')")
    assert (await call("create","작업/실행.md",content="완료"))["status"]=="updated"
    rev=(await call("read","AGENTS.md"))["revision"]
    assert (await call("update","AGENTS.md",expected_revision=rev,append="권한 변경"))["error"]=="schedule_record_only"
    async with db.tx():
        await db.run("UPDATE automation_messages SET schedule_id=NULL WHERE turn_id='fixture'")
    assert "error" in await call("create","실행.md",content="자율 발화")


async def test_earlier_sources_and_reset(server):
    path=await session(server)
    for i in range(7):
        assert (await server.post(path+"/chat",headers=KEY,json={"message":"일반 질문 "+str(i)})).is_success
    async def via_model(**args):
        req="fixture-document "+json.dumps(dict(scope="shared",**args))
        answer=await server.post(path+"/chat",headers=KEY,json={"message":req})
        assert answer.is_success,answer.text
        return json.loads(answer.json()["message"]["content"])
    old=(await via_model(action="sources"))["sources"]
    ref=next(k for k,v in old.items() if v.get("preview")=="일반 질문 0")
    assert "일반 질문 0" in (await via_model(action="source",ref=ref))["content"]
    assert (await via_model(action="create",path="후속.md",content="기록",ref=ref))["status"]=="updated"
    db=server.gateway.db
    async with db.tx():
        await db.run("INSERT INTO document_resets SELECT turn_id FROM turns WHERE session_id=? ORDER BY ordinal DESC LIMIT 1",(path.split("/")[-1],))
    assert "error" in await via_model(action="source",ref=ref)


async def test_search_requires_non_blank_query_and_keeps_other_actions_available(server):
    call, _, _ = await editor(server)
    path = "knowledge/household.md"
    server.gateway.db.general_context.write_markdown("first", path, "# 생활비\n저장된 보고 기준")
    schema = markdown_edit.SPEC["inputSchema"]
    tool_schema.validate(schema)
    search = dict(action="search", scope="shared", path=path)
    for invalid in ({}, {"query": ""}, {"query": " \t\n\u3000"}):
        assert not tool_schema.matches(search | invalid, schema)
        assert (await call("search", path, **invalid))["error"] == "document_search_query_required"

    assert tool_schema.matches(search | {"query": "생활비"}, schema)
    match, = (await call("search", path, query="생활비"))["files"]
    assert match["path"] == path and "생활비" in match["excerpt"]
    for action, args in (("list", {}), ("read", {"path": path}), ("read_many", {"paths": [path]})):
        assert tool_schema.matches(dict(action=action, scope="shared", **args), schema)
        assert "error" not in await call(action, **args)


@pytest.mark.parametrize("instant", [False, True])
async def test_shared_memory_sections_create_read_edit_and_conflict(server, instant):
    call, _, root = await editor(server, instant)
    path = "knowledge/lighting.md"
    contents = ('---\r\ndescription: "Room lights"\r\n---\r\n'
                '# 조명\r\n## 상태\r\n현재 밝기는 20입니다.\r\n'
                '```md\r\n## 예제 제목\r\n```\r\n'
                '### 세부 설정\r\n따뜻한 색\r\n## 상태\r\n다른 방 정보\r\n')
    assert (await call("create", path, content=contents))["status"] == "updated"
    result = await call("outline", path)
    headings = result["sections"]
    assert [(s["title"], s["parent_id"]) for s in headings] == [
        ("조명", None), ("상태", 1), ("세부 설정", 2), ("상태", 1),
    ]
    schema = markdown_edit.personal_spec(server.gateway.db.general_context, "first")["inputSchema"]
    base = dict(scope="shared", path=path)
    tool_schema.validate(schema)
    assert tool_schema.matches(base | {"action": "outline"}, schema)
    assert not tool_schema.matches(base | {"action": "read_section", "section_id": 2}, schema)
    assert not tool_schema.matches(base | {"action": "outline"}, markdown_edit.SPEC["inputSchema"])
    revision = result["revision"]
    args = dict(section_id=2, expected_revision=revision)
    assert tool_schema.matches(base | dict(action="read_section", **args), schema)
    assert (await call("read_section", path, **args, scope="service"))["error"] == "document_scope_conflict"
    assert (await call("update", path, expected_revision=revision, previous="20입니다.", content="40입니다."))["error"] == "read_target_before_edit"
    selected = await call("read_section", path, **args)
    assert selected["content"] == contents[headings[1]["start"]:headings[1]["end"]]
    assert selected["content"].endswith("따뜻한 색\r\n")
    assert "다른 방 정보" not in selected["content"]
    assert (await call("update", path, expected_revision=revision, previous="다른 방 정보", content="고친 내용"))["error"] == "read_target_before_edit"
    assert (await call("update", path, expected_revision=revision, content="전체 교체"))["error"] == "read_target_before_edit"
    changes = [dict(action="update", path=path, expected_revision=revision,
                    previous="20입니다.", content="40입니다.")]
    assert (await call("apply", changes=changes))["status"] == "updated"
    assert (await call("read_section", path, **args))["error"] == "memory_version_conflict"
    updated = await call("outline", path)
    assert updated["revision"] != revision
    assert "40입니다." in (await call("read_section", path, section_id=2,
                                     expected_revision=updated["revision"]))["content"]
    assert (root / path).read_bytes().decode() == contents.replace("20입니다.", "40입니다.")


async def test_selected_outline_pagination_and_revision(server):
    call, _, root = await editor(server)
    path = "knowledge/tasks.md"
    source = "# 작업\n" + "".join(f"## 항목 {i}\n본문 {i}\n" for i in range(40))
    context = server.gateway.db.general_context
    context.write_markdown("first", path, source)
    context.write_markdown("first", "knowledge/other.md", "# 선택하지 않은 제목")
    turn = dict(input='"작업"', owner_id="first", selected_topics=[path])
    hints = (await server.gateway.general_context_for_turn(turn, use_tools=True))[3]
    assert list(hints["outlines"]) == [path] and "본문" not in str(hints)
    outline = hints["outlines"][path]
    assert len(outline["sections"]) == outline["next_offset"] == 40
    assert outline["sections"][1]["parent_id"] == 1
    more = await call("outline", path, offset=outline["next_offset"], expected_revision=outline["revision"])
    last, = more["sections"]
    assert last["title"] == "항목 39"
    (root / path).write_text("# 바뀐 제목\n")
    stale = await call("read_section", path, section_id=1, expected_revision=outline["revision"])
    assert stale["error"] == "memory_version_conflict"
    fresh = (await server.gateway.general_context_for_turn(turn, use_tools=True))[3]
    assert fresh["outlines"][path]["sections"][0]["title"] == "바뀐 제목"
    turn["automation_kind"] = "ai"
    assert (await server.gateway.general_context_for_turn(turn, use_tools=True))[3] == {"paths": [path]}


async def test_shared_memory_section_continuation_and_legacy_fallback(server):
    call, _, root = await editor(server)
    path = "MEMORY.md"
    (root / path).write_text("기존의 제목 없는 기억\n")
    assert (await call("outline", path))["sections"] == []
    assert "기존의 제목 없는 기억" in (await call("read", path))["content"]
    long_section = "## 긴 섹션\n" + "가" * 17000 + "\n"
    (root / path).write_text(long_section + "## 다음 섹션\n다음 내용")
    outline = await call("outline", path)
    args = dict(section_id=1, expected_revision=outline["revision"])
    first = await call("read_section", path, **args)
    assert first["truncated"]
    page = first
    chunks = [first["content"]]
    while page["truncated"]:
        page = await call("read_section", path, offset=page["next_offset"], **args)
        chunks.append(page["content"])
    assert "".join(chunks) == long_section
    denied = await call("read_section", path, offset=outline["sections"][1]["start"], **args)
    assert denied["error"] == "document_section_offset_out_of_range"


@pytest.mark.parametrize("instant", [False, True])
async def test_chat_can_update_memory_through_a_section(server, instant, monkeypatch):
    from app import schedules

    async def choose_memory(*args, **kwargs):
        return json.dumps({"action": "none", "topics": ["MEMORY.md"]})

    calls = []
    run = service_documents.run

    async def observe(service, turn, signal, args):
        calls.append(args["action"])
        return await run(service, turn, signal, args)

    monkeypatch.setattr(schedules.instant, "auxiliary", choose_memory)
    monkeypatch.setattr(service_documents, "run", observe)
    context = server.gateway.db.general_context
    context.write_markdown("first", "MEMORY.md", "## 조명\n기존 밝기 20\n## 다른 방\n유지할 내용\n")
    path = ("/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
            if instant else await session(server, model="test"))
    response = await server.post(path + "/chat", headers=KEY, json={"message": "조명 섹션의 밝기를 40으로 기억해줘."})
    assert response.is_success, response.text
    assert calls == ["read_section", "update"]
    assert context.markdown("first", "MEMORY.md") == "## 조명\n기존 밝기 40\n## 다른 방\n유지할 내용\n"


@pytest.mark.parametrize("instant", [False, True])
async def test_selected_sections_in_one_parallel_batch(server, instant, monkeypatch):
    from app import schedules

    name = "knowledge/devices.md"
    parts = ["## Device ID reuse\nuse saved ID\n", "## Device reference\nlamp 42\n",
             "## Tool modes and commands\nstatus\n"]
    ctx = server.gateway.db.general_context
    ctx.write_markdown("first", name, "# Devices\n" + "".join(parts) + "## Other\nnot requested\n")

    async def choose_memory(*args, **kwargs):
        return json.dumps({"action": "none", "topics": [name]})

    calls = []
    run = service_documents.run
    ready = asyncio.Event()

    async def observe(service, turn, signal, args):
        calls.append((args["action"], args.get("section_id")))
        if len(calls) == 3:
            ready.set()
        await asyncio.wait_for(ready.wait(), 3)
        return await run(service, turn, signal, args)

    monkeypatch.setattr(schedules.instant, "auxiliary", choose_memory)
    monkeypatch.setattr(service_documents, "run", observe)
    if instant:
        sid = (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
        path = "/v1/sessions/" + sid
    else:
        path = await session(server, model="test")
    response = await server.post(path + "/chat", headers=KEY, json={"message": "기기 ID와 조명 목록, 조회 방법을 알려줘."})
    assert response.is_success, response.text
    assert sorted(calls) == [("read_section", i) for i in (2, 3, 4)]
    assert json.loads(response.json()["message"]["content"]) == sorted(parts)


async def test_read_many_budget_errors_and_edit_gate(server):
    call,_,root=await editor(server)
    large, small = "knowledge/long.md","preferences/nested/report.md"
    ctx=server.gateway.db.general_context
    raw="가"*17000
    ctx.write_markdown("first",large,raw)
    ctx.write_markdown("first",small,"짧은 문서")
    ctx.write_markdown("second",small,"타인 문서")
    result=await call("read_many",paths=[large,small,small,"instructions/absent.md","memory/2026-01-01.md","knowledge/../USER.md"])
    assert [item["path"] for item in result["files"]]==[large,small]
    assert result["missing"]==["instructions/absent.md"] and len(result["errors"])==2
    a,b=result["files"]
    assert b["content"]=="짧은 문서" and not b["truncated"]
    assert a["truncated"] and len(b["content"])+len(a["content"])==16000
    assert (await call("update",large,expected_revision=a["revision"],content="교체"))["error"]=="complete_read_required"
    more=await call("read",large,offset=a["next_offset"])
    assert a["content"]+more["content"]==raw
    assert (await call("update",large,expected_revision=a["revision"],content="교체"))["status"]=="updated"
    ctx.write_markdown("first",small,"외부 수정")
    assert "error" in await call("update",small,expected_revision=b["revision"],content="다른 내용")
    assert ctx.markdown("first",small)=="외부 수정"
    for data in [{"paths":[]},{"paths":[large,2]}, {"paths":[large],"offset":2},
                 {"paths":[large],"scope":"service"},{"paths":["knowledge/%s.md"%i for i in range(6)]}]:
        assert "error" in await call("read_many",**data)


async def test_read_many_partial_failure_and_scope(server):
    call,_,root=await editor(server,True)
    folder=root/"knowledge"
    folder.mkdir(exist_ok=True)
    (folder/"x.md").write_text("visible")
    (folder/"foreign.md").symlink_to(root/"AGENTS.md")
    (folder/"bad.md").write_bytes(b"\xff")
    paths=["knowledge/x.md","knowledge/foreign.md","knowledge/bad.md","USER.md"]
    result=await call("read_many",paths=paths)
    assert len(result["errors"])==3 and [v["content"] for v in result["files"]]==["visible"]
    denied=service_documents.read_many(root,{},dict(scope="shared",action="read_many",paths=paths[:2]),{"knowledge/other.md"})
    assert not denied["files"] and len(denied["errors"])==2
