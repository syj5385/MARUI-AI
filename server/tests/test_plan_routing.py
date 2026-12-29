"""Plan decisions stay with the model. Shortcuts must fail closed."""
import json

import pytest

from app import chat_plan, context_guides, markdown_edit, plan_review
from test_gateway import server, session
from test_plan_review import start, wait_plan, intercept


def test_auto_explicit_and_repair_guidance():
    for forced, repair in [(False, None), (True, None), (False, "tasks")]:
        turn = dict(turn_id="abc", plan_mode=forced, repair_reason=repair)
        text = chat_plan.guidance(turn)
        turn["phase_guidance"] = turn["_plan_protocol"] = text
        context_guides.prepare(turn, "", [markdown_edit.PERSONAL_SPEC])
        actual = context_guides.phase(turn)
        assert "Current turn: abc" in actual
        if forced or repair:
            assert actual == text
            assert ("Repair the requested plan" if repair else "Always return a plan") in actual
        else:
            assert chat_plan.AUTO_PLAN in actual and chat_plan.AUTO_PLAN in text
            assert "Schema example" not in actual
            assert turn["_guides"]["plan"] == text


def plan(tasks):
    return chat_plan.parse({"turn_id":"p", "input":json.dumps("test")}, json.dumps(dict(
        execution_plan="p", tasks=tasks, deliverables=["part"]*len(tasks),
        preview=" ".join("{{step:%s}}" % (i+1) for i in range(len(tasks))))))


@pytest.mark.parametrize("extra", [dict(after=[]), dict(after=[1,1]), dict(analysis_only=1),
                                   dict(requires_memory_write=True), dict(document_refs=["doc"])])
def test_analysis_never_takes_tool_work(extra):
    a = dict(source="test",approach="prepare",request="part",after=[])
    b = dict(a,after=[1],analysis_only=True)
    assert plan([a,b])[0][1]["analysis_only"]
    with pytest.raises(ValueError):
        plan([a,{**b,**extra}])
    with pytest.raises(ValueError):
        plan([a,b,a])


def text_task(monkeypatch, *, analysis=False):
    parse = chat_plan.parse
    def replace(turn, raw):
        tasks, preview = parse(turn, raw)
        tasks[0]["request"] = "plain text step"
        if analysis:
            tasks.append(dict(tasks[0], request="compare", after=[1], analysis_only=True,
                              requires_memory_write=False))
        return tasks, preview
    monkeypatch.setattr(chat_plan, "parse", replace)


@pytest.mark.asyncio
@pytest.mark.parametrize("blocked", [False, True])
async def test_review_deferred_only_for_plain_analysis(server,monkeypatch,blocked):
    text_task(monkeypatch,analysis=True)
    gw = server.gateway
    finish = gw.finish
    async def record(turn,*args,**kwargs):
        await finish(turn,*args,**kwargs)
        if blocked and turn.get("plan_position")==0:
            await gw.db.run("INSERT INTO turn_notices VALUES(?,?)",(turn["turn_id"],"unconfirmed"))
    monkeypatch.setattr(gw, "finish", record)
    seen = intercept(monkeypatch, [])
    result = await wait_plan(server, await start(server,await session(server)), "done")
    assert result["plan"]["step_statuses"] == ["completed","completed"]
    assert len(seen) == (2 if blocked else 1)
    assert seen[-1]["data"]["steps"][1]["result"] == "추가 분석 결과"


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["clean","stale","notice","profile","forged","wrong","long","job","source","approval",
                                  "guide", "unproven", "extra"])
async def test_review_reuse_only_original_text(server,monkeypatch,case):
    text_task(monkeypatch)
    gw = server.gateway
    real = plan_review.auxiliary.auxiliary
    finish = gw.finish
    async def record(turn,*args,**kwargs):
        if turn.get("plan_position")==0:
            kwargs["output"] = "x"*3501 if case=="long" else "plain result"
        await finish(turn,*args,**kwargs)
    monkeypatch.setattr(gw, "finish", record)
    generate = gw.finish_generated
    async def with_guide(turn, *args, **kwargs):
        if case in {"guide","unproven","extra"} and turn.get("plan_mode")==0:
            from app import work_history
            async def read():
                if case != "unproven":
                    work_history.mark_plan_guide(turn)
                return True, "guide"
            await work_history.track(gw.db,turn,("document","markdown_document"),read)
            if case=="extra":
                await work_history.track(gw.db,turn,("another","markdown_document"),read)
        return await generate(turn,*args,**kwargs)
    monkeypatch.setattr(gw, "finish_generated", with_guide)
    seen=[]
    async def model(service,turn,text,**kw):
        if kw.get("instructions")!=plan_review.REVIEW:
            return await real(service,turn,text,**kw)
        seen.append(json.loads(text)["data"])
        async with gw.db.tx():
            if case=="stale":
                await gw.db.run("UPDATE turns SET output='changed' WHERE turn_id IN (SELECT turn_id FROM plan_steps WHERE position=0)")
            if case=="notice":
                await gw.db.run("INSERT INTO turn_notices SELECT turn_id,'unconfirmed' FROM plan_steps WHERE position=0")
            if case=="job":
                await gw.db.run("""INSERT INTO work_history(root_id,turn_id,source,action,tool,status)
                                    SELECT plan_id,turn_id,'test','run','demo','returned'
                                    FROM plan_steps WHERE position=0""")
            if case=="source":
                await gw.db.run("""INSERT INTO web_sources SELECT turn_id,'https://example.org','demo',
                                    NULL,'now','excerpt' FROM plan_steps WHERE position=0""")
            if case=="approval":
                await gw.db.run("""INSERT INTO events SELECT turn_id,10000,'approval.requested','{}',0
                                    FROM plan_steps WHERE position=0""")
            if case=="profile":
                gw.db.general_context.write_markdown("first","USER.md","변경된 양식")
        choice = dict(action="return_verified_result",step=True if case=="wrong" else 1)
        if case=="forged":
            choice["answer"]="untrusted"
        return json.dumps(choice)
    monkeypatch.setattr(plan_review.auxiliary,"auxiliary",model)
    url = await start(server,await session(server))
    result = await wait_plan(server,url,"done")
    assert ("direct_result" in seen[0]) == (case not in {"long","unproven","extra"})
    async with gw.db.lock:
        direct = await gw.db.one("SELECT 1 FROM plan_direct_answers WHERE turn_id=?",(result["turn_id"],))
        summary = await gw.db.one("SELECT 1 FROM plan_steps WHERE plan_id=? AND target='summary'",(result["turn_id"],))
    assert bool(direct) == (case in {"clean","guide"})
    assert bool(summary) == (case not in {"clean","guide"})
    if direct:
        assert result["message"]["content"]=="plain result"
