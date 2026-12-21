"""Native document operations run against disposable keys with no external model."""
import asyncio
import json

import pytest

from app import service_documents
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
