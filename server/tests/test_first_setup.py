import asyncio
import json
import pytest

from app import auxiliary as helpers
from app.keys import rotate
from test_gateway import KEY, OTHER, server

pytestmark = pytest.mark.asyncio
URL = "/v1/settings/first-setup"


async def issue(server):
    result = (await server.post("/v1/admin/keys", headers=KEY, json={"purpose":"카드 테스트","access":"codex"})).json()
    headers = {"Authorization":"Bearer "+result["token"]}
    paths = []
    for _ in range(2):
        data = await server.post("/v1/sessions", headers=headers, json={})
        paths.append("/v1/sessions/"+data.json()["session_id"])
    return result["owner_id"], headers, paths


@pytest.mark.parametrize("later", [True, False])
async def test_card_key_scope(server, monkeypatch, later):
    owner, headers, paths = await issue(server)
    db = server.gateway.db
    ctx = db.general_context
    async def unexpected(*args, **kwargs):
        pytest.fail("model used during setup")
    monkeypatch.setattr(helpers, "auxiliary", unexpected)
    for path in paths:
        assert "defaults" in (await server.get(path, headers=headers)).json()["first_setup"]
    assert (await server.get(URL, headers=KEY)).json() == {}
    sid = paths[int(later)].split("/")[-1]
    body = dict(session_id=sid,name="모아", address="  ",later=later)
    assert (await server.post(URL, headers=OTHER,json=body)).status_code == 404
    assert (await server.post(URL, headers=headers,json={"name":"a\n## x"})).status_code == 422
    assert ctx.markdown(owner,"BOOTSTRAP.md")
    result = await server.post(URL,headers=headers,json=body)
    assert result.json()["reply"] == ("다음에 필요할 때 언제든 말씀해주세요" if later else "첫 설정을 저장했어요.")
    assert ctx.markdown(owner,"BOOTSTRAP.md") is None
    ctx.ensure_documents(owner)
    assert ctx.markdown(owner,"BOOTSTRAP.md") is None
    async with db.tx():
        headers["Authorization"]="Bearer "+await rotate(db, owner)
    assert (await server.get(paths[int(later)],headers=headers)).json()["first_setup"] == result.json()
    assert "first_setup" not in (await server.get(paths[int(not later)],headers=headers)).json()
    await server.post(URL,headers=headers,json={"name":"덮어쓰기"})
    assert ("- 마루이" if later else "- 모아") in ctx.markdown(owner,"IDENTITY.md")
    assert "덮어쓰기" not in ctx.markdown(owner,"IDENTITY.md")
    assert "- 사용자" in ctx.markdown(owner,"USER.md")
    assert "- 친절하고 상냥하게" in ctx.markdown(owner,"SOUL.md")
    assert "## Name\n- " in ctx.markdown(owner,"IDENTITY.md")
    assert "## Preferred form of address\n- " in ctx.markdown(owner,"USER.md")
    assert "## Personality and tone\n- " in ctx.markdown(owner,"SOUL.md")


async def test_rollback_retry(server,monkeypatch):
    owner, headers, paths = await issue(server)
    ctx = server.gateway.db.general_context
    from app import document_files
    write = document_files.put
    prior = {p:ctx.markdown(owner,p) for p in ctx.documents(owner)}
    def fail(path,value):
        if path.name == "USER.md" and "선배" in value:
            raise OSError()
        write(path,value)
    monkeypatch.setattr(document_files,"put",fail)
    assert (await server.post(URL,headers=headers,json={"address":"선배"})).status_code == 503
    assert prior == {p:ctx.markdown(owner,p) for p in ctx.documents(owner)}
    await asyncio.gather(*(server.post(URL,headers=headers,json={"name":v}) for v in ("하나","둘")))
    assert sum(n in ctx.markdown(owner,"IDENTITY.md") for n in ("하나","둘")) == 1


async def test_general_one_pass(server,monkeypatch):
    owner, headers, paths = await issue(server)
    ctx = server.gateway.db.general_context
    ctx.write_markdown(owner,"knowledge/test.md","---\ndescription: 여행 정보\n---\n# 자유 제목\n선택된 자료")
    ctx.write_markdown(owner,"preferences/work.md","# 업무\n무관한 자료")
    ctx.write_markdown(owner,"USER.md","## 사용자\n개인 본문")
    seen, reads = [], []
    lookup = ctx.lookup
    def track(key, names, **kw):
        reads.append(list(names))
        return lookup(key,names,**kw)
    monkeypatch.setattr(ctx,"lookup",track)
    async def classify(service,turn,text,**kwargs):
        seen.append(json.loads(text))
        return json.dumps({"action":"read_memory","topics":["knowledge/test.md","../other.md"]})
    monkeypatch.setattr(helpers,"auxiliary",classify)
    r = await server.post(paths[0]+"/chat",headers=headers,json={"message":"ping"})
    assert r.is_success, r.text
    assert len(seen)==1
    assert {"file":"knowledge/test.md","metadata":{"description":"여행 정보"}} in seen[0]["topic_catalog"]
    assert not any(t in str(seen) for t in ("선택된 자료","무관한 자료","개인 본문"))
    assert reads == []
    assert not await server.gateway.db.one("SELECT 1 FROM schedules")


async def test_cookie_and_new_blank_session(server):
    from app.main import CHAT_COOKIE
    owner, headers, paths = await issue(server)
    origin = {"Origin":"https://test","X-Chat-Client":"web"}
    login = await server.post("/v1/browser/login",headers=headers | origin)
    browser = origin | {"Cookie":f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"}
    setup = (await server.get(URL,headers=browser)).json()
    assert setup["defaults"]["name"] == "마루이"
    assert (await server.get("/v1/settings/general",headers=browser)).json()["first_setup"] == setup
    assert (await server.post(URL,headers=browser,json={"later":True})).json()["reply"]
    assert "first_setup" not in (await server.get("/v1/settings/general",headers=browser)).json()
    assert "first_setup" not in (await server.get(paths[0],headers=browser)).json()


async def test_card_restart_and_instructions(tmp_path):
    from app import keys, first_setup, context_guides, markdown_edit
    from app.general_context import (
        SYSTEM_POLICY, MEMORY_SEARCH_REVISION, MEMORY_SEARCH_RULE, MEMORY_TOOL_ORDER_REVISION, MEMORY_TOOL_ORDER_RULE,
        MEMORY_SECTION_REVISION, MEMORY_SECTION_RULE, MEMORY_GUIDE, THREAD_REVISION, THREAD_RULE, EXECUTION_SEARCH_RULE, COMBINED_SEARCH_RULE,
    )
    from app.store import Store
    db = Store(tmp_path)
    await db.open()
    saved = {}
    try:
        for custom in (None, "", "나만의 지침"):
            async with db.tx():
                owner,_ = await keys.issue(db, "test",default_instructions=custom)
                saved[owner] = db.general_context.instructions(owner)
                assert saved[owner].splitlines().count(MEMORY_SEARCH_RULE) == 0
                assert saved[owner].splitlines().count(MEMORY_TOOL_ORDER_RULE) == 0
                assert saved[owner].splitlines().count(MEMORY_SECTION_RULE) == 0
                spec = markdown_edit.personal_spec(db.general_context, owner)
                turn = dict(owner_id=owner, input='"test"')
                core = context_guides.prepare(turn, SYSTEM_POLICY, [spec])
                assert MEMORY_SEARCH_RULE in core
                assert core.splitlines().count(THREAD_RULE) == 1
                assert core.splitlines().count(EXECUTION_SEARCH_RULE) == 1
                assert core.splitlines().count(COMBINED_SEARCH_RULE) == 1
                assert markdown_edit.MEMORY_LOOKUP in spec["description"]
                assert "defaults" in await first_setup.view(db,owner)
                await first_setup.save(db,owner,first_setup.Submission(name="나비"))
                await keys.rotate(db,owner)
        async with db.tx():
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision='personal-agents-v1'", (owner,))
            legacy = '- For remembered facts and preferences, search first with markdown_document(action=search, scope=shared, query=…, path=… if known). Use sufficient excerpts directly. Open the body only if excerpts are insufficient, the user asks for it, or the task needs original text for a procedure or edit. Apply this order before the general document-reading guidance.'
            old_guide = '- Search remembered facts and preferences with markdown_document(action=search, scope=shared, query=…, path=… if known). Use an excerpt directly when it establishes the answer or the needed value. Read the body when excerpts are insufficient, the user asks for it, or the task needs original text for a procedure or edit. A failed or incomplete search cannot establish absence.'
            custom_line = legacy + " 개인 추가 문구"
            db.general_context.write_instructions(owner, "기존 키의 개인 지침\r\n" + legacy + "\r\n" + custom_line)
            db.general_context.write_markdown(owner, MEMORY_GUIDE, old_guide + "\r\n개인 설명")
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, MEMORY_SEARCH_REVISION))
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, MEMORY_TOOL_ORDER_REVISION))
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, MEMORY_SECTION_REVISION))
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, THREAD_REVISION))
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, "execution-search-v1"))
            await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                         (owner, "combined-search-v1"))
        await db.close()
        await db.open()
        upgraded = db.general_context.instructions(owner)
        assert upgraded.startswith("기존 키의 개인 지침\r\n" + custom_line)
        assert db.general_context.markdown(owner, MEMORY_GUIDE) == MEMORY_SEARCH_RULE + "\r\n개인 설명"
        assert upgraded.splitlines().count(MEMORY_SEARCH_RULE) == 0
        assert upgraded.splitlines().count(MEMORY_TOOL_ORDER_RULE) == 0
        assert upgraded.splitlines().count(MEMORY_SECTION_RULE) == 0
        assert upgraded.splitlines().count(THREAD_RULE) == 0
        assert upgraded.splitlines().count(EXECUTION_SEARCH_RULE) == 0
        assert upgraded.splitlines().count(COMBINED_SEARCH_RULE) == 0
        saved[owner] = upgraded
        await db.close()
        await db.open()
        for owner, text in saved.items():
            assert db.general_context.instructions(owner)==text
            assert db.general_context.markdown(owner,"BOOTSTRAP.md") is None
            assert db.general_context.markdown(owner,"IDENTITY.md").count("- 나비")==1
            assert "defaults" not in await first_setup.view(db,owner)
    finally:
        await db.close()


async def test_intent_scope_and_main_context(server, monkeypatch):
    from app.backend import Connection
    owner, headers, paths = await issue(server)
    db = server.gateway.db
    ctx = db.general_context
    ctx.write_instructions(owner,"개인 지침 보존")
    ctx.write_markdown(owner,"USER.md","## 사용자\n개인 본문\n## 예약 관련 선호\n오전 8시")
    calls=[]
    original=Connection.call
    async def capture(self,method,params=None):
        calls.append((method,params))
        return await original(self,method,params)
    monkeypatch.setattr(Connection,"call",capture)
    result = await server.post(paths[0]+"/chat",headers=headers,json={"message":"안녕"})
    assert result.is_success
    starts = [p for m,p in calls if m=="thread/start"]
    classifier, = [p for p in starts if "baseInstructions" in p]
    assert classifier["ephemeral"] and classifier["environments"] == [] and not classifier.get("dynamicTools")
    assert classifier["config"]=={"agents.enabled":False,"features.sleep_tool":False}
    main, = [p for p in starts if p.get("dynamicTools")]
    assert not {"config","environments","baseInstructions"}.intersection(main)
    payload=json.loads(next(p["input"][0]["text"] for m,p in calls if m=="turn/start"))
    assert payload["documents"]=={"USER.md":"오전 8시"}
    assert not set(payload).intersection({"schedules","services","direct_tools"})
    assert len(payload["topic_catalog"])==8
    first=payload["topic_catalog"][0]
    body=str([p for m,p in calls if m=="thread/inject_items"])
    assert "개인 지침 보존" in body and "개인 본문" in body
    assert first["file"] in body and first["metadata"]["description"] not in body


async def test_intent_cannot_commit_schedule(server,monkeypatch):
    owner,headers,paths=await issue(server)
    async def forged(*args,**kwargs):
        return '{"action":"create","spec":{"title":"x","content":"x","delay_seconds":120}}'
    monkeypatch.setattr(helpers,"auxiliary",forged)
    r=await server.post(paths[0]+"/chat",headers=headers,json={"message":"hello"})
    assert r.is_success and not await server.gateway.db.one("SELECT 1 FROM schedules")


async def test_topic_reuse_and_invalidation(server,monkeypatch):
    from app.backend import Connection
    owner,headers,(path,_) = await issue(server)
    ctx=server.gateway.db.general_context
    a,b="knowledge/one.md","preferences/two.md"
    def write(name,body):
        ctx.write_markdown(owner,name,"---\ndescription: topic\n---\n"+body)
    write(a,"alpha")
    write(b,"beta")
    selected=[a,b]
    async def classify(*args,**kw):
        return json.dumps(dict(action="none",topics=selected))
    monkeypatch.setattr(helpers,"auxiliary",classify)
    original=Connection.call
    seen=[]
    async def capture(conn,method,params=None):
        if method=="thread/inject_items":
            for item in params["items"]:
                text=item["content"][0]["text"]
                if text.startswith("Gateway memory search hints"):
                    seen.append(json.loads(text.split("\n",1)[1]))
        return await original(conn,method,params)
    monkeypatch.setattr(Connection,"call",capture)
    async def ask(msg="ping",session=path):
        seen.clear()
        r=await server.post(session+"/chat",headers=headers,json={"message":msg})
        assert r.is_success, r.text
        return seen[0] if seen else {}
    assert await ask() == {"paths": [a, b]}
    await ask("fixture-document "+json.dumps(dict(scope="shared",action="search",path=b,query="beta")))
    assert await ask() == {"paths": [a, b]}
    write(b,"new beta")
    assert await ask() == {"paths": [a, b], "invalidated": [b]}
    await ask("fixture-document "+json.dumps(dict(scope="shared",action="read",path=b)))
    ctx.markdown_path(owner,b).unlink()
    assert await ask() == {"paths": [a], "invalidated": [b]}
    write(b,"beta")
    other="/v1/sessions/"+(await server.post("/v1/sessions",headers=headers,json={})).json()["session_id"]
    assert await ask(session=other) == {"paths": [a, b]}
    await ask("test-context:compact")
    assert await ask() == {"paths": [a, b]}
    write(a,"x"*17000)
    assert await ask() == {"paths": [a, b]}
    selected.clear()
    write(a,"short")
    args=dict(scope="shared",action="read_many",paths=[a,b])
    await ask("fixture-document "+json.dumps(args))
    selected.extend([a,b])
    result=await ask()
    assert result == {"paths": [a, b]}


async def test_auxiliary_guide_only_updates_unchanged_defaults(tmp_path):
    from app import keys, general_context as gc
    from app.store import Store
    db = Store(tmp_path)
    await db.open()
    try:
        for custom in (None, "", "개인 지침"):
            async with db.tx():
                owner, _ = await keys.issue(db, "test", default_instructions=custom)
                guide = db.general_context.markdown(owner, gc.SCHEDULE_DOCUMENT)
                line = next(line for line in guide.splitlines() if "configured auxiliary model" in line)
                legacy = line.replace("the configured auxiliary model (by default the session model)",
                                      "the original session's model")
                personalized = legacy + " 개인 문구"
                db.general_context.write_markdown(owner, gc.SCHEDULE_DOCUMENT, legacy + "\r\n" + personalized)
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                             (owner, gc.AUXILIARY_GUIDE_REVISION))
                await db.apply_shared_instructions(owner)
                await keys.rotate(db, owner)
                assert db.general_context.markdown(owner, gc.SCHEDULE_DOCUMENT) == line + "\r\n" + personalized
        await db.close()
        await db.open()
        assert db.general_context.markdown(owner, gc.SCHEDULE_DOCUMENT) == line + "\r\n" + personalized
    finally:
        await db.close()


async def test_card_layout_upgrades_only_unchanged_guide_lines(tmp_path):
    from app import keys, general_context as gc
    from app.store import Store
    db = Store(tmp_path)
    await db.open()
    name = "instructions/visualization.md"
    try:
        for custom in (None, "", "개인 지침"):
            async with db.tx():
                owner, _ = await keys.issue(db, "test", default_instructions=custom)
                guide = db.general_context.markdown(owner, name)
                scale = next(s for s in guide.splitlines() if "at 50% inline" in s)
                previous = "- Chat supplies the card frame and Expand above it. Omit filenames," + scale.split("Omit filenames,",1)[1]
                assert previous != scale
                line = next(s for s in guide.splitlines() if "HTML uses the selected width" in s)
                old = line.replace("HTML uses the selected width and grows with its content. Expand opens the same document without rerunning the action.",
                                   "Chat limits both dimensions of the inline preview to the shorter screen edge and handles scrolling. Expand removes that limit without rerunning the action.")
                db.general_context.write_markdown(owner, name, old+"\r\n"+old+" 개인 문구"+"\n"+previous+"\n"+previous+" custom")
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                             (owner, gc.CARD_LAYOUT_REVISION))
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                             (owner, gc.CARD_SCALE_REVISION))
                assert "outer canvas transparent" in scale
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",
                             (owner, gc.CARD_TRANSPARENCY_REVISION))
                expected = line+"\r\n"+old+" 개인 문구"+"\n"+scale+"\n"+previous+" custom"
                await db.apply_shared_instructions(owner)
                await keys.rotate(db, owner)
                assert db.general_context.markdown(owner, name) == expected
        await db.close()
        await db.open()
        assert db.general_context.markdown(owner, name) == expected
    finally:
        await db.close()
