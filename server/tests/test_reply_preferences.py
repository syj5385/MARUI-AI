import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import instant, reply_preferences as prefs, vault
from app.artifacts import ArtifactOutput
from test_gateway import FAKE, KEY, OTHER, server, session


def test_default_reply_format_is_shared():
    from app.general_context import SHARED_RULES

    rule, = [line for line in SHARED_RULES if "첫 줄에 핵심 답" in line]
    assert "짧은 한 문장" in rule and "번호를 붙여 구체적으로" in rule
    assert "항목 사이에 빈 줄을 한 줄" in rule


def with_backend(server, tmp_path):
    fake = tmp_path / "presentation.py"
    src = FAKE.read_text()
    src = src.replace('elif instruction.startswith(("Execute this approved"', '''elif instruction.startswith("Write the final answer"):
                assert "This is final synthesis" in instruction
                assert "Only individual previews can expand" in instruction
                assert "one short sentence" in instruction and "numbered Markdown list" in instruction
                assert "one blank line" in instruction
                assert "USER.md" in instruction and "registered_previews" in instruction
                assert document_snapshots[thread]["USER.md"] == "개인 선호 확인"
            elif instruction.startswith(("Execute this approved"''')
    target = '            elif text == "test-approved-plan":'
    fake.write_text(src.replace(target, r'''            elif text.startswith("plan-card-"):
                answer = json.dumps({"execution_plan":plan_turns.pop(thread),"deliverables":["자료"],
                    "preview":"{{step:1}}","tasks":[{"service_id":"general","intent":"answer","source":text,
                    "approach":"자료 확인","request":"test-card-order-first" if text.endswith("step") else "write a short greeting","after":[]}]})
            elif text.startswith('{"original"') and 'plan-card-' in text:
                kind = json.loads(text)["original"].removeprefix("plan-card-")
                meta = {"name":"report.html","encoding":"text"}
                if kind != "implicit":
                    meta["preview"] = kind == "on"
                answer = ("<<<MARUI_FILE " + artifact_token + " "+json.dumps(meta)+"\n<p>자료</p>\n<<<END_MARUI_FILE "
                          + artifact_token + ">>>\n결과입니다.")
                if kind == "step":
                    assert "registered_previews" in text and "text/html" in text
                    answer = "결과입니다."
''' + target))
    server.gateway.codex.command[-1] = str(fake)


@pytest.mark.asyncio
@pytest.mark.parametrize("is_instant", [False, True])
async def test_personal_final_cards(server, tmp_path, monkeypatch, is_instant):
    with_backend(server, tmp_path)
    db = server.gateway.db
    path = ("/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
            if is_instant else await session(server))
    db.general_context.write_markdown("first", "USER.md", "개인 선호 확인")
    db.general_context.write_markdown("second", "USER.md", "OTHER_KEY_MARKER_9911")
    calls = []
    original = instant.auxiliary

    async def decide(service, turn, text, *, instructions=instant.SUMMARIZE):
        if instructions != prefs.DECISION:
            return await original(service, turn, text, instructions=instructions)
        data = json.loads(text)
        assert data["request"] == "plan-card-implicit"
        assert data["channel"] == ("instant" if is_instant else "general")
        assert data["USER.md"] == "개인 선호 확인"
        assert "<p>" not in text and "OTHER_KEY_MARKER_9911" not in text
        calls.append(data)
        return '{"show":[0]}'

    monkeypatch.setattr(instant, "auxiliary", decide)
    for kind in ("on", "off", "implicit", "step"):
        res = await server.post(path+"/chat", headers=KEY, json={"message":"plan-card-"+kind,"plan_mode":False})
        assert res.status_code == 200, res.text
        url = path+"/turns/"+res.json()["turn_id"]
        async with asyncio.timeout(12):
            while (row := (await server.get(url,headers=KEY)).json())["plan"]["phase"] != "done":
                assert row["plan"]["phase"] != "summary_failed", row
                await asyncio.sleep(.04)
        assert row["message"]["content"] == "결과입니다."
        file, = row["message"]["attachments"]
        assert file.get("preview") == (None if kind == "off" else "ui")
        frame = file["url"]+"?preview=true"
        assert (await server.get(frame, headers={**KEY,"sec-fetch-dest":"iframe"})).status_code == (404 if kind=="off" else 200)
        assert (await server.get(frame, headers=OTHER)).status_code == 404
        history = (await server.get(path+"/history",headers=KEY)).json()["data"]
        assert next(t for t in history if t["turn_id"] == row["turn_id"])["message"]["attachments"] == [file]
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_linked_html_result_once(server, monkeypatch):
    gw = server.gateway
    out = ArtifactOutput()
    out.catalog = {}
    turn = dict(owner_id="first",session_id="s",turn_id="t",artifact_output=out,backend="codex",model="test",
                input=json.dumps("뉴스"),instant=True,document_snapshots={"USER.md":"뉴스는 카드로"})
    script = dict(name="custom_renderer",version="v",id="tool",spec={"inputSchema":{"type":"object"}},
                  html_result=prefs.html_contract({"properties":{"html":{"type":"string"}}}))
    monkeypatch.setattr(vault,"approve",AsyncMock(return_value=None))
    runtime = gw.db.tool_runtime
    monkeypatch.setattr(runtime,"enqueue",AsyncMock(return_value={"job_id":"j","status":"queued"}))
    monkeypatch.setattr(runtime,"wait",AsyncMock(return_value={"count":3,"html":"<p>내용</p>"}))
    ok, raw = await gw.linked_job(turn,asyncio.Event(),script,{},"codex")
    assert ok and runtime.enqueue.await_args.kwargs["background"] is False
    name = json.loads(raw)["staged_html"]
    out.finish(out.start+json.dumps({"display":name})+"\n"+out.end)
    await prefs.resolve(gw,turn,out)
    assert out.files == {name:"<p>내용</p>".encode()} and out.display == {name:"medium"}
    runtime.wait.assert_awaited_once()
    runtime.enqueue.assert_awaited_once()
    script["html_result"]=False
    ok, raw=await gw.linked_job(turn,asyncio.Event(),script,{},"codex")
    assert ok and json.loads(raw)["background"] and runtime.enqueue.await_args.kwargs["background"]
    runtime.wait.assert_awaited_once()


@pytest.mark.asyncio
async def test_no_implicit_display_on_invalid_choice(server,monkeypatch):
    turn=dict(owner_id="first",session_id="s",backend="codex",model="test",input=json.dumps("확인"))
    out=ArtifactOutput()
    out.catalog={}
    out.files["a.html"]=b"data"
    monkeypatch.setattr(instant,"auxiliary",AsyncMock(return_value='{"show":[true]}'))
    await prefs.resolve(server.gateway,turn,out)
    assert not out.display and out.preference_error and out.files=={"a.html":b"data"}


def test_no_summary_action_or_reuse():
    for meta in ({"name":"act.marui.json","encoding":"text","preview":True},{"reuse":"prior/0"}):
        out = ArtifactOutput()
        out.summary = True
        out.catalog = {}
        out.finish(out.start+json.dumps(meta)+"\n{}\n"+out.end)
        assert out.invalid_preview and not out.files and not out.reuse


@pytest.mark.asyncio
@pytest.mark.parametrize("choice", ["download", "display", "omit", "copy", "none"])
async def test_tool_html_choices(server, monkeypatch, choice):
    out = ArtifactOutput()
    out.catalog = {}
    turn = dict(artifact_output=out, owner_id="first", session_id="s", backend="codex", model="test", input=json.dumps("뉴스"))
    name = prefs.stage_html(turn, "renderer", {"html":"<main>news</main>"})["staged_html"]
    assert not out.files
    if choice in ("download", "display"):
        out.finish(out.start+json.dumps({choice:name})+"\n"+out.end)
    if choice == "copy":
        out.finish(out.start+'{"name":"reply.html","encoding":"text","preview":true}\n<main>news</main>\n'+out.end)
    model = AsyncMock(return_value='{"show":[]}' if choice == "none" else '{"show":[0]}')
    monkeypatch.setattr(instant, "auxiliary", model)
    await prefs.resolve(server.gateway, turn, out)
    assert len(out.files) == (0 if choice == "none" else 1)
    assert bool(out.display) == (choice in ("display","omit","copy"))
    assert model.await_count == int(choice in ("omit","none"))


@pytest.mark.asyncio
async def test_step_card_reuses_exact_file(server):
    db = server.gateway.db
    sid = (await session(server)).split("/")[-1]
    async with db.tx():
        for tid in ("batch", "part", "summary"):
            await db.run("INSERT INTO turns(turn_id,session_id,status,request_id,created_at) VALUES(?,?,'completed',?,1)",(tid,sid,tid))
        await db.run("INSERT INTO service_batches VALUES('batch','')")
        await db.run("INSERT INTO service_batch_parts VALUES('batch','part',0,'ledger','ledger')")
        await db.run("INSERT INTO service_batch_parts VALUES('batch','summary',1,'summary','summary')")
        await db.run("INSERT INTO reply_artifacts VALUES('part',0,'info.html',?)",(b"<p>data</p>",))
        turn = dict(turn_id="summary",session_id=sid)
        assert not await prefs.step_pages(db,dict(turn,session_id="elsewhere"))
        out = ArtifactOutput()
        out.catalog, out.summary = {}, True
        out.step_pages = await prefs.step_pages(db, turn)
        out.finish(out.start+'{"display":"info.html"}\n'+out.end)
        await prefs.resolve(server.gateway,turn,out)
        assert not out.display and not out.files
        await prefs.register_steps(db,out)
        from app.artifacts import copy_artifacts, references
        await copy_artifacts(db,"part","batch",append=True)
        file, = await references(db,sid,"batch")
        assert file["name"]=="info.html" and file["preview"]=="ui"


@pytest.mark.asyncio
@pytest.mark.parametrize("is_instant", [False, True])
async def test_recover_completed_tool_after_bad_marker(server, monkeypatch, is_instant):
    """Exercise actual completion, persisted card, original bytes and cross-key protection."""
    gw = server.gateway
    db = gw.db
    path = ("/v1/sessions/" + (await server.post("/v1/sessions/instant", headers=KEY)).json()["session_id"]
            if is_instant else await session(server))
    db.general_context.write_markdown("first", "USER.md", "HTML은 항상 카드")
    original = gw.finish_generated
    review = instant.auxiliary
    seen = []

    async def decide(service, turn, text, *, instructions=instant.SUMMARIZE):
        if instructions != prefs.DECISION:
            return await review(service, turn, text, instructions=instructions)
        info = json.loads(text)
        assert info["USER.md"] == "HTML은 항상 카드" and "article body" not in text
        assert info["channel"] == ("instant" if is_instant else "general")
        assert info["files"] == [{"name":"result-1.html","tool":"renderer"}]
        seen.append("review")
        return '{"show":[0]}'

    async def broken_marker(turn, state, **fields):
        out = turn["artifact_output"]
        seen.append("render")
        prefs.stage_html(turn, "renderer", {"html":"<main>article body</main>"})
        fields["output"] = out.start+'{"display":"result-1.html"\n'+out.end
        await original(turn, state, **fields)

    monkeypatch.setattr(gw, "finish_generated", broken_marker)
    monkeypatch.setattr(instant, "auxiliary", decide)
    response = await server.post(path+"/chat", headers=KEY, json={"message":"show article"})
    assert response.status_code == 200, response.text
    item, = response.json()["message"]["attachments"]
    assert item["preview"] == "ui" and seen == ["render", "review"]
    assert (await server.get(item["url"],headers=KEY)).content == b"<main>article body</main>"
    assert (await server.get(item["url"],headers=OTHER)).status_code == 404
    frame = await server.get(item["url"]+"?preview=true",headers={**KEY,"sec-fetch-dest":"iframe"})
    assert frame.status_code == 200 and frame.content.startswith(b"<main>article body</main>")
    history = (await server.get(path+"/history",headers=KEY)).json()["data"]
    assert [f for t in history for f in t["message"].get("attachments", [])] == [item]
    assert seen == ["render","review"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["display", "download", "suffix", "empty", "missing", "file_only",
                                  "truncated", "conflict", "timeout", "reject"])
async def test_staged_html_recovery_modes(server, monkeypatch, mode):
    out = ArtifactOutput()
    out.catalog = {}
    turn = dict(artifact_output=out,owner_id="first",session_id="s",backend="codex",model="test",input=json.dumps("article"))
    result = prefs.stage_html(turn,"renderer",{"html":"<p>complete</p>"})
    name = result["staged_html"]
    if mode in ("display", "download"):
        block = result[mode+"_block"]
    elif mode == "suffix":
        block = out.start+json.dumps({"display": name})+">>>\n"+out.end
    elif mode == "empty":
        block = out.start+json.dumps({"name":name, "encoding":"text","preview":True})+"\n"+out.end
    elif mode == "missing":
        block = out.start+'{"display":"wrong.html"}\n'+out.end
    else:
        block = result["display_block"][:-3]
    out.finish(block)
    decision = {"file_only":'{"show":[], "download":[0]}', "conflict":'{"show":[0],"download":[0]}',
                "reject":'{"show":[]}'}.get(mode,'{"show":[0]}')
    check = AsyncMock(return_value=decision,side_effect=TimeoutError if mode=="timeout" else None)
    monkeypatch.setattr(instant,"auxiliary",check)
    await prefs.resolve(server.gateway,turn,out)
    assert check.await_count == int(mode not in ("display","download","suffix","empty"))
    if mode in ("conflict","reject","timeout"):
        assert out.invalid_preview and not out.files
    else:
        assert not out.invalid_preview and out.files=={name:b"<p>complete</p>"}
        assert out.display == ({} if mode in ("download","file_only") else {name:"medium"})


@pytest.mark.asyncio
async def test_bad_block_without_staged_result_is_not_repaired(server,monkeypatch):
    out=ArtifactOutput()
    out.catalog={}
    out.finish(out.start+'{"display":"result-1.html"}>>>\n'+out.end)
    check=AsyncMock()
    monkeypatch.setattr(instant,"auxiliary",check)
    await prefs.resolve(server.gateway,{},out)
    assert out.invalid_preview and not out.files
    check.assert_not_awaited()
