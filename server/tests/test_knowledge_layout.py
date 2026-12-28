import asyncio
import json

import pytest
from app import keys, markdown_edit, service_documents
from app.store import Store, digest
from app.service_memory import MemoryError
from app.general_context import MEMORY, MEMORY_GUIDE, KEY_DEFAULTS, journal_name
from test_gateway import KEY, server

pytestmark = pytest.mark.asyncio
PATH = "/v1/settings/memory"


@pytest.mark.parametrize("instructions",[None,"","개인 문구"])
async def test_key_memory_version_and_tool_writes(server,instructions):
    db = server.gateway.db
    ctx = db.general_context
    ctx.ensure_documents("first")
    ctx.remember("first","MEMORY","기존 키의 기억")
    legacy = {k:ctx.markdown("first",k) for k in ctx.documents("first")}
    assert markdown_edit.personal_spec(ctx,"first")==markdown_edit.PERSONAL_SPEC
    async with db.tx():
        owner, token = await keys.issue(db,"knowledge test",default_instructions=instructions)
    auth = {"Authorization":"Bearer "+token}
    assert ctx.uses_knowledge(owner)
    assert MEMORY not in ctx.documents(owner)
    assert MEMORY not in ctx.index(owner)
    assert "knowledge/" in markdown_edit.personal_spec(ctx,owner)["description"]
    assert "knowledge/" in ctx.markdown(owner,MEMORY_GUIDE)
    assert all("Instant" not in ctx.markdown(owner,k) for k in ctx.documents(owner))
    assert "reserve root MEMORY.md for legacy workspaces" in ctx.markdown(owner,MEMORY_GUIDE)
    assert not (ctx.scope(owner)/MEMORY).exists()
    assert (await server.get(PATH+"/documents/"+MEMORY,headers=auth)).status_code==404
    assert (await server.get(PATH+"/documents/"+MEMORY,headers=KEY)).json()["content"]==legacy[MEMORY]
    assert "memory_layout" not in (await server.get(PATH+"/documents",headers=KEY)).json()
    turn=dict(input=json.dumps("확인"),owner_id=owner)
    core, index, *_ = await server.gateway.general_context_for_turn(turn)
    assert "knowledge/" in index and MEMORY not in index and "Instant" not in str(turn["document_context"])+core
    with pytest.raises(MemoryError,match="knowledge"):
        ctx.remember(owner,"MEMORY","오류")
    sid=(await server.post("/v1/sessions",headers=auth,json={})).json()["session_id"]
    async with db.tx():
        await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,created_at)
                        VALUES('memory-check',?,'running','test',?,1)""",(sid,json.dumps("앞으로 기억해 줘")))
        row=await db.one("SELECT * FROM turns WHERE turn_id='memory-check'")
    turn=dict(row,owner_id=owner)
    async def call(action,path,**kw):
        ok,v=await server.gateway.call_general_tool(turn,asyncio.Event(),"markdown_document",
                dict(scope="shared",action=action,path=path,**kw))
        return json.loads(v)
    for n in ("MEMORY.md","memory.md","Memory.md"):
        result=await call("create",n,content="저장")
        assert result["error"]=="use_knowledge_document",result
    name="knowledge/travel.md"
    assert (await call("create",name,content="---\ndescription: 여행 좌석\n---\n# 여행\n- 7호차"))["status"]=="updated"
    saved=await call("read",name)
    assert (await call("move",name,destination=MEMORY,expected_revision=saved["revision"]))["error"]=="use_knowledge_document"
    assert ctx.markdown(owner,name)==saved["content"]
    assert name in (await server.get(PATH+"/documents",headers=auth)).json()["paths"]
    assert (await server.get(PATH,headers=auth)).json()["topics"]==[{"name":name,"entries":["7호차"]}]
    assert (await server.get(PATH+"?names_only=true",headers=auth)).json()["topics"]==[{"name":name}]
    assert any(x["file"]==name for x in ctx.selection_catalog(owner))
    assert "7호차" not in str(ctx.selection_catalog(owner))
    assert "7호차" in ctx.lookup(owner,[name])["files"][0]["content"]
    assert ctx.remember(owner,journal_name(),"오늘의 일지")
    assert {k:ctx.markdown("first",k) for k in ctx.documents("first")}==legacy


async def test_restart_preserves_old_key_and_blocks_restore(tmp_path):
    db=Store(tmp_path)
    await db.open()
    try:
        ctx=db.general_context
        async with db.tx():
            await db.run("insert into clients(owner_id,token_hash,role,created_at) values('legacy',?,'user',0)",(digest("old"),))
            await db.apply_shared_instructions("legacy")
            ctx.remember("legacy","MEMORY","개인 기록")
            original=ctx.markdown("legacy",MEMORY)
            owner,_=await keys.issue(db,"modern")
            await keys.rotate(db,owner)
            await db.run("""INSERT INTO markdown_versions(owner_id,scope,path,original,revision,actor,reason,changed)
                         VALUES(?,'shared','MEMORY.md','old',NULL,'settings','fixture',1)""",(owner,))
            v=await db.one("SELECT id FROM markdown_versions WHERE owner_id=?",(owner,))
        with pytest.raises(MemoryError,match="knowledge"):
            async with db.tx():
                await service_documents.apply(db,owner,None,[dict(action="restore",path=MEMORY,version=v['id'],expected_revision="missing")],"settings","fixture")
        await db.close()
        db=Store(tmp_path)
        await db.open()
        ctx=db.general_context
        assert ctx.uses_knowledge(owner) and not ctx.uses_knowledge("legacy")
        assert ctx.markdown("legacy",MEMORY)==original
        assert ctx.markdown(owner,MEMORY) is None
        assert ctx.markdown(owner,MEMORY_GUIDE)==(KEY_DEFAULTS/MEMORY_GUIDE).read_text()
    finally:
        await db.close()
