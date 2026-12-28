"""Dynamic memory candidates, independent of live credentials or external model services."""
import asyncio
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest

from app import document_metadata as meta, keys, service_documents, topic_search as search, schedules
from app.general_context import MEMORY_GUIDE, journal_name
from app.service_memory import MemoryError
from app.store import digest, encoded
from test_gateway import server


def note(description, body="private-body"):
    return f'---\ndescription: "{description}"\n---\n# Unrelated title\n{body}'


@pytest.mark.parametrize("header", ["description: ''", "description: [bad]", "description: null",
    "description: " + "가"*151, "description: a\ndescription: b", "description: gw_"+"A"*35,
    "description: &x abc\nbad: *x", "description: !foo bar", "description: 123"])
def test_invalid_front_matter(header):
    with pytest.raises(MemoryError):
        meta.prepare("knowledge/a.md", "---\n"+header+"\n---\n# body",require=True)


def test_metadata_only_and_preservation():
    s = '\ufeff---\r\ndescription: >-\r\n  차량 관리\r\n  소모품\r\nprivate: other\r\n---\r\n# 제목'
    assert meta.description(s) == "차량 관리 소모품"
    assert meta.body(s) == "# 제목"
    assert meta.description(note("가"*150)) == "가"*150
    assert meta.prepare("memory/2026-12-23.md","# 일지",require=True)=="# 일지"
    assert meta.prepare("instructions/a.md", "# 변경", previous=s).endswith("---\n# 변경")
    with pytest.raises(MemoryError): meta.prepare("preferences/a.md","# title",require=True)


async def create_owner(server):
    db=server.gateway.db
    async with db.tx():
        owner,token=await keys.issue(db,"fixture")
    return db,owner,{"Authorization":"Bearer "+token}


@pytest.mark.asyncio
async def test_dynamic_metadata_and_journal_exclusion(server):
    db,owner,auth=await create_owner(server)
    ctx=db.general_context
    path="knowledge/k.md"
    async def save(*changes):
        async with db.tx():
            return await service_documents.apply(db,owner,None,list(changes),"general","test")
    with pytest.raises(MemoryError):
        await save(dict(action="create",path=path,content="no header"))
    assert ctx.markdown(owner,path) is None
    journal=journal_name()
    await save(dict(action="create",path=path,content=note("차량 정보")),
               dict(action="create",path=journal,content="# journal\n- secret_journal"))
    assert ctx.markdown(owner,journal).startswith("# journal")
    assert ctx.topic_catalog(owner,include_previews=True)==[]
    assert ctx.relevant(owner,"secret_journal")==[]
    for mode in (False,True):
        turn=dict(owner_id=owner,input=json.dumps("자동차"),instant=mode,selected_topics=[journal,path])
        _,index,_,picked,_=await server.gateway.general_context_for_turn(turn, use_tools=True)
        assert picked["paths"] == [path] and list(picked["outlines"]) == [path]
        assert picked["outlines"][path]["sections"][0]["title"] == "Unrelated title"
        assert "private-body" not in str(picked)
        info=turn["document_context"]["catalog"]
        assert {"file":path,"metadata":{"description":"차량 정보"}} in info
        assert not any(s in str(info)+index for s in (journal,"secret_journal","private-body","Unrelated title","purpose"))
        assert all(d["file"]!=journal for d in ctx.selection_catalog(owner))
    url="/v1/settings/memory/documents/"+path
    current=(await server.get(url,headers=auth)).json()
    r=await server.put(url,headers=auth,json=dict(expected_revision=current["revision"],content="# 다른 제목\n- 새 정보"))
    assert r.status_code==200 and meta.description(r.json()["content"])=="차량 정보"
    r=await server.put(url,headers=auth,json=dict(expected_revision=r.json()["revision"],content=note("정비 이력")))
    assert r.status_code==200
    assert {"file":path,"metadata":{"description":"정비 이력"}} in ctx.subject_index(owner)
    assert (await server.get("/v1/settings/memory/documents/"+journal,headers=auth)).status_code==200
    assert not any("description" in str(n["entries"]) for n in ctx.read_topics(owner))
    assert meta.description(ctx.markdown(owner,MEMORY_GUIDE))


@pytest.mark.asyncio
async def test_preflight_and_model_same_metadata(server,monkeypatch):
    from app import instant
    db,owner,auth=await create_owner(server)
    ctx=db.general_context
    ctx.write_markdown(owner,"preferences/report.md",note("보고서 형식"))
    ctx.write_markdown(owner,journal_name(),"# 날짜별 일지\n- journal-sentinel")
    calls=[]
    async def classify(service,turn,text,**kw):
        data=json.loads(text)
        calls.append(data["topic_catalog"])
        return '{"action":"none","topics":["memory/2026-12-23.md","preferences/report.md"]}'
    monkeypatch.setattr(instant,"auxiliary",classify)
    sid=(await server.post("/v1/sessions",headers=auth,json={})).json()["session_id"]
    r=await server.post("/v1/sessions/"+sid+"/chat",headers=auth,json={"message":"ping"})
    assert r.is_success and len(calls)==1
    assert {"file":"preferences/report.md","metadata":{"description":"보고서 형식"}} in calls[0]
    assert not any(s in str(calls) for s in ["memory/2026","journal-sentinel","private-body","purpose"])


def test_limits_and_hybrid(tmp_path,monkeypatch):
    from app.general_context import GeneralContextStore
    from contextlib import ExitStack
    from array import array
    ctx=GeneralContextStore(tmp_path)
    owner="one"
    with ExitStack() as stack:
        ctx.initialize_key(owner,None,rollback=stack)
        stack.pop_all()
    names=[f"knowledge/{i:02}.md" for i in range(33)]
    for name in names:ctx.write_markdown(owner,name,note("자료"))
    assert len(ctx.subject_index(owner,names[:32],query="query"))==32
    root=ctx.scope(owner)
    assert not (root/search.INDEX).exists()
    calls=[]
    def model(texts):
        calls.append(texts)
        return [array("f",[1,0] if (s.startswith("query:") or "보험료" in s) else [0,1]).tobytes() for s in texts]
    monkeypatch.setattr(search,"embed",model)
    ctx.write_markdown(owner,names[-1],note("보험료"))
    ctx.write_markdown(owner,names[-2],note("기기 정보","ZX99B1234"))
    ctx.write_markdown(owner,journal_name(),"# journal\n- private-journal")
    found=ctx.subject_index(owner,query="ZX99B1234")
    assert len(found)==16 and len(encoded(found))<=3000
    assert {names[-1],names[-2]}=={d["file"] for d in found[:2]}
    assert not any(s in str(calls[0][1:]) for s in ["ZX99B1234","private-body","private-journal"])
    ctx.write_markdown(owner,names[-2],note("기기 정보","other"))
    ctx.subject_index(owner,query="x")
    assert len(calls[-1])==1
    ctx.write_markdown(owner,names[2],note("새 주제"))
    ctx.subject_index(owner,query="x")
    assert len(calls[-1])==2
    def broken(texts):
        raise RuntimeError
    monkeypatch.setattr(search,"embed",broken)
    assert ctx.subject_index(owner,query="other")[0]["file"]==names[-2]
    for n in names[:20]:ctx.write_markdown(owner,n,note("가"*150))
    found=ctx.subject_index(owner,names[:20],query="x")
    assert len(found)<=16 and len(encoded(found))<=3000
    search.invalidate(root,[names[0]])
    with sqlite3.connect(root/search.INDEX) as conn:
        assert not conn.execute("SELECT 1 FROM docs WHERE path=?",(names[0],)).fetchone()
    ctx.purge(owner)
    assert not root.exists()


@pytest.mark.asyncio
async def test_scoped_index_reconciles_on_commit(server,monkeypatch):
    db,owner,_=await create_owner(server)
    ctx=db.general_context
    _,other,_=await create_owner(server)
    def unavailable(texts):
        raise OSError()
    monkeypatch.setattr(search,"embed",unavailable)
    for who in (owner,other):
        for n in range(33):
            ctx.write_markdown(who,f"preferences/{n:02}.md",note("상황별 선호"))
    name="preferences/32.md"
    async def change(**kw):
        async with db.tx():
            await service_documents.apply(db,owner,None,[dict(path=name,expected_revision=digest(ctx.markdown(owner,name)),**kw)],"settings","test")
    await change(action="update",content=note("수정","unique01234"))
    assert ctx.subject_index(owner,query="unique01234")[0]["file"]==name
    assert name not in [e['file'] for e in ctx.subject_index(other,query="unique01234")]
    await change(action="move",destination="knowledge/z.md")
    assert ctx.subject_index(owner,query="unique01234")[0]["file"]=="knowledge/z.md"
    name="knowledge/z.md"
    await change(action="delete")
    with sqlite3.connect(ctx.scope(owner)/search.INDEX) as conn:
        assert not conn.execute("SELECT 1 FROM terms WHERE terms MATCH 'unique01234'").fetchone()
    assert not any(d["file"]==name for d in ctx.subject_index(owner,query="unique01234"))
