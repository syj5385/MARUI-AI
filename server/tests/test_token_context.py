from app import usage_meter
from test_gateway import KEY, server, session
import pytest


def test_usage_distinct_totals():
    meter = {}
    for n in [0, 5, 5, 10, 10]:
        usage_meter.sample(meter, {"tokenUsage": {"total": {"totalTokens": n}}})
    assert meter == {"last": 10, "calls": 2}
    assert usage_meter.attach({"_aux_usage":{"requests": 1}}, None) == {"auxiliary":{"requests":1}}
    assert usage_meter.request_totals([
        {"input_tokens": 1200, "output_tokens": 300, "auxiliary": {"input_tokens": 400, "output_tokens": 50}},
        {"context_used_tokens": 900, "context_window_tokens": 10000},
        {"input_tokens": 800, "output_tokens": 150},
    ]) == {"input_tokens": 2400, "output_tokens": 500}
    assert usage_meter.request_totals([{"context_used_tokens": 900, "context_window_tokens": 10000}]) is None
    assert usage_meter.request_totals([{"input_tokens": True, "output_tokens": 1}]) is None


@pytest.mark.asyncio
async def test_separate_usage(server):
    path = await session(server)
    r = await server.post(path+"/chat", headers=KEY, json={"message":"안녕","plan_mode":False})
    assert r.is_success, r.text
    body = r.json()
    usage = body["usage"]
    assert usage["total_tokens"] == 5 and usage["model_calls"] == 1
    assert usage["auxiliary"]["requests"] >= 1
    expected_in = usage["input_tokens"] + usage["auxiliary"].get("input_tokens", 0)
    expected_out = usage["output_tokens"] + usage["auxiliary"].get("output_tokens", 0)
    assert body["token_totals"] == {"input_tokens": expected_in, "output_tokens": expected_out}


@pytest.mark.asyncio
async def test_request_token_totals_include_service_and_plan_subtasks(server):
    import json, time
    path = await session(server)
    sid = path.split("/")[-1]
    db = server.gateway.db
    now = time.time()
    async with db.tx():
        await db.run(
            "INSERT INTO managed_services(registration_id,owner_id,service_id,model,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            ("reg_tok", "first", "terminal", "test", now, now),
        )
        # 1) Single turn + service_forward (with main + aux + service internal turn)
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at) VALUES(?,?,?,?,?,?,?,?)",
            ("turn_svc_root", sid, "req1", "completed", "done",
             json.dumps({"input_tokens": 1000, "output_tokens": 100, "auxiliary": {"input_tokens": 250, "output_tokens": 25}}),
             now - 3, now),
        )
        await db.run(
            """INSERT INTO service_tasks(task_id,owner_id,registration_id,service_id,source_session_id,source_turn_id,
                request_id,service_session_id,message,status,reply,created_at,completed_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("task_tok_1", "first", "reg_tok", "terminal", sid, "turn_svc_root", "req1", sid, "run", "completed", "ok", now - 3, now),
        )
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at,service_task_id) VALUES(?,?,?,?,?,?,?,?,?)",
            ("turn_svc_child", sid, "req1b", "completed", "ok",
             json.dumps({"input_tokens": 3000, "output_tokens": 400}), now - 2, now, "task_tok_1"),
        )
        # 2) Batch / plan turn with part turn + service task internal turn
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at) VALUES(?,?,?,?,?,?,?,?)",
            ("turn_batch_root", sid, "req2", "completed", "summary",
             json.dumps({"input_tokens": 500, "output_tokens": 50}), now - 4, now),
        )
        await db.run("INSERT INTO service_batches(turn_id,general_reply) VALUES(?,?)", ("turn_batch_root", "summary"))
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at) VALUES(?,?,?,?,?,?,?,?)",
            ("turn_batch_part", sid, "req2p", "completed", "part",
             json.dumps({"input_tokens": 700, "output_tokens": 70}), now - 3, now),
        )
        await db.run(
            "INSERT INTO service_batch_parts(batch_turn_id,part_turn_id,position,service_id,display_name) VALUES(?,?,?,?,?)",
            ("turn_batch_root", "turn_batch_part", 0, "terminal", "터미널"),
        )
        await db.run(
            """INSERT INTO service_tasks(task_id,owner_id,registration_id,service_id,source_session_id,source_turn_id,
                request_id,service_session_id,message,status,reply,created_at,completed_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("task_tok_2", "first", "reg_tok", "terminal", sid, "turn_batch_part", "req2s", sid, "step", "completed", "ok", now - 2, now),
        )
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at,service_task_id) VALUES(?,?,?,?,?,?,?,?,?)",
            ("turn_batch_svc", sid, "req2si", "completed", "ok",
             json.dumps({"input_tokens": 900, "output_tokens": 90}), now - 1, now, "task_tok_2"),
        )
        # 3) Antigravity-style context-only usage should omit token_totals
        await db.run(
            "INSERT INTO turns(turn_id,session_id,request_id,status,output,usage,created_at,completed_at) VALUES(?,?,?,?,?,?,?,?)",
            ("turn_ag", sid, "req3", "completed", "ok",
             json.dumps({"scope": "session", "context_used_tokens": 1200, "context_window_tokens": 100000}), now - 1, now),
        )
    svc_turn = (await server.get(path + "/turns/turn_svc_root", headers=KEY)).json()
    assert svc_turn["token_totals"] == {"input_tokens": 4250, "output_tokens": 525}
    assert svc_turn["service_forward"]["token_totals"] == {"input_tokens": 4250, "output_tokens": 525}
    task_resp = (await server.get("/v1/services/tasks/task_tok_1", headers=KEY)).json()
    assert task_resp["token_totals"] == {"input_tokens": 4250, "output_tokens": 525}
    batch_turn = (await server.get(path + "/turns/turn_batch_root", headers=KEY)).json()
    assert batch_turn["token_totals"] == {"input_tokens": 2100, "output_tokens": 210}
    ag_turn = (await server.get(path + "/turns/turn_ag", headers=KEY)).json()
    assert "token_totals" not in ag_turn


def test_registered_only_deduplicates_exposed_sections():
    from app import tool_development as dev
    for spec in (dev.SPEC,dev.SERVICE_SPEC):
        summary=dev.guidance([spec],registered=True)
        assert dev.SDK_BOUNDARY not in summary
        assert dev.SDK_BOUNDARY in spec["description"]
        assert "search before build" in summary
    assert dev.SDK_BOUNDARY in dev.guidance([{"name":"tool_develop"}],registered=True)


@pytest.mark.asyncio
async def test_static_guidance_after_compaction(server,monkeypatch):
    from app.backend import Connection
    calls=[]
    original=Connection.call
    async def collect(self,method,params=None):
        if method=="thread/inject_items":
            calls.extend(x["content"][0]["text"] for x in params["items"] if x["role"]=="developer")
        return await original(self,method,params)
    monkeypatch.setattr(Connection,"call",collect)
    path=await session(server)
    for text,expected in [("안녕",1),("test-context:compact",1),("다시",2)]:
        res=await server.post(path+"/chat",headers=KEY,json={"message":text})
        assert res.json()["status"]=="completed"
        assert sum(s.startswith("Use a suitable visible tool") for s in calls)==expected


def test_only_exact_defaults_deferred():
    from app import context_guides as g, general_context as c, markdown_edit
    raw=c._legacy_agent
    original=raw+"\n- 개인 지침은 항상 유지한다.\n"
    t={}
    core=g.prepare(t,original,[markdown_edit.SPEC])
    assert len(core)<len(raw)//2 and "개인 지침" in core
    assert set(t["_guides"])==set(g.TOPICS)
    for name,source in t["_guides"].items():
        assert all(line in original and line not in core for line in source.splitlines())
        assert g.read(t,dict(scope="shared",action="guide",paths=[name]))["guides"][name]==source
    assert g.prepare({},original,[])==original
    rule=t["_guides"]["development"].splitlines()[0]
    custom=rule+" 단, 비활성화"
    assert custom in g.split(custom)[0]
    assert g.split("```\n"+rule+"\n```")[1]=={}
    assert "error" in g.read(t,dict(scope="shared",action="guide",paths=["../other"]))


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [True,False])
async def test_selective_guide(server,instant):
    from test_memory_edit import editor
    from app import context_guides as g, markdown_edit, service_documents as docs
    import json,asyncio
    call,signal,_=await editor(server,instant)
    db=server.gateway.db
    async with db.lock:
        turn=dict(await db.one("SELECT * FROM turns WHERE turn_id='fixture'"),owner_id="first",instant=instant)
    turn.update(_plan_protocol="plan detail",plan_mode=0,_card_protocol="view detail",
                phase_guidance="plan detail Follow user. view detail")
    g.prepare(turn,db.general_context.instructions("first"),[markdown_edit.SPEC])
    summary=g.phase(turn)
    assert "plan detail" not in summary and "view detail" not in summary and "Follow user." in summary
    ok,data=await docs.tool(server.gateway,turn,signal,dict(action="guide",scope="shared",paths=["cards","plan"]))
    assert ok and set(json.loads(data)["guides"])=={"cards","plan"} and "view detail" in data
    assert "error" in await call("guide",paths=["../foreign"])
    signal.set()
    assert not (await docs.tool(server.gateway,turn,signal,dict(action="guide",scope="shared",paths=["cards"])))[0]


@pytest.mark.asyncio
async def test_deferred_sdk_details(server):
    import json
    from app import tool_development as dev, tool_library as lib, tool_policy
    for spec in (dev.SPEC,dev.SERVICE_SPEC):
        wire=dev.advertised([spec,*lib.COMMON_SPECS])[0]
        assert len(wire["description"])<800 and wire["inputSchema"]==spec["inputSchema"]
        assert dev.advertised([spec])==[spec]
    db=server.gateway.db
    async with db.lock:
        policy=await tool_policy.settings(db,"first")
    dispatch=tool_policy.Dispatch(db,"first","general",policy,[dev.SPEC])
    ok,raw=await dispatch.call("tool_describe",{"tool_id":"gateway.tool_develop"},None)
    assert ok and json.loads(raw)["description"]==dev.SPEC["description"]
    assert dev.SDK_BOUNDARY in json.loads(raw)["description"]


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [True,False])
async def test_topic_document_is_not_global(server,instant):
    from test_memory_edit import editor
    from app import general_context as c, context_guides as g
    call,_,root=await editor(server,instant)
    before=(root/"AGENTS.md").read_text()
    filename="preferences/web-search.md"
    created=await call("create",filename,content="# 공개 자료 조사\n- 표본용 선호 A931")
    assert created["files"][0]["revision"]
    assert "표본용 선호 A931" in (await call("read",filename))["content"]
    assert before==(root/"AGENTS.md").read_text()
    assert "표본용 선호 A931" not in (root/"USER.md").read_text()
    rule,=[line for line in c.SHARED_RULES if "preferences/주제.md" in line]
    assert g.split(before)[0].count(rule)==1


@pytest.mark.asyncio
async def test_topic_index_is_scoped_bounded_and_selective(server):
    from app import general_context as c
    ctx=server.gateway.db.general_context
    ctx.ensure_documents("first")
    ctx.ensure_documents("second")
    name="preferences/search.md"
    ctx.write_markdown("first",name,"# Research\n- personal_marker")
    ctx.write_markdown("second",name,"# Private\n- other_marker")
    t=dict(input='"question"',owner_id="first")
    assert (await server.gateway.general_context_for_turn(t))[3] is None
    catalog=str(t["document_context"])
    assert "Research" in catalog and "marker" not in catalog and "Private" not in catalog
    assert ctx.topic_catalog("first")[0]=={"file":name,"purpose":"Research"}
    t["selected_topics"]=[name,"AGENTS.md","../secret"]
    selected=(await server.gateway.general_context_for_turn(t, use_tools=True))[3]
    assert selected["paths"] == [name] and list(selected["outlines"]) == [name]
    assert selected["outlines"][name]["sections"][0]["title"] == "Research"
    assert "marker" not in str(selected) and "Private" not in str(selected)
    for i in range(50):
        ctx.write_markdown("first",f"knowledge/{i}.md","body only")
    assert len(ctx.subject_index("first"))==32
    assert "body only" not in str(ctx.subject_index("first"))


@pytest.mark.asyncio
async def test_preflight_preserves_personal_policy(server):
    from datetime import datetime
    from app import schedules, general_context as c, context_guides as g
    path=await session(server)
    db=server.gateway.db
    async with db.lock:
        db.general_context.write_instructions("first",c._legacy_agent+"\n개인 승인 조건")
        row=await db.one("SELECT * FROM sessions WHERE session_id=?",(path.split("/")[-1],))
        data=await schedules.scheduling_context(db,row,datetime.now(schedules.KST))
    body=data["documents"]["AGENTS.md"]
    _,parts=g.split(c._legacy_agent)
    assert "개인 승인 조건" in body and parts["schedule"].splitlines()[0] in body
    assert parts["development"].splitlines()[0] not in body


@pytest.mark.asyncio
async def test_rollover_replays_only_settled_exchange(server,monkeypatch):
    from app.backend import Connection
    import json
    db=server.gateway.db
    path=await session(server)
    sid=path.split("/")[-1]
    async def send(msg):
        result=await server.post(path+"/chat",headers=KEY,json={"message":msg})
        assert result.json()["status"]=="completed"
        async with db.lock:
            return (await db.one("SELECT codex_thread_id FROM sessions WHERE session_id=?",(sid,)))["codex_thread_id"]
    before=await send("원문 표본")
    async with db.tx():
        await db.run("UPDATE turns SET context_tokens=98000 WHERE session_id=?",(sid,))
    messages=[]
    original=Connection.call
    async def capture(self,method,params=None):
        if method=="thread/inject_items":
            messages.extend(x for x in params["items"] if x["role"]!="developer")
        return await original(self,method,params)
    monkeypatch.setattr(Connection,"call",capture)
    after=await send("같은 대화")
    assert before!=after and [x["role"] for x in messages]==["user","assistant"]
    assert messages[0]["content"][0]["text"]=="원문 표본"
    assert await send("유지")==after


@pytest.mark.asyncio
async def test_existing_key_upgrade_preserves_personal_and_session(tmp_path):
    from app import general_context as c, context_guides as guides, markdown_edit,keys
    from app.store import Store
    db=Store(tmp_path)
    await db.open()
    rule,=[r for r in c.SHARED_RULES if "preferences/주제.md" in r]
    revision=next(k for k,v in c.SHARED_REVISIONS.items() if v==rule)
    before={}
    try:
        async with db.tx():
            for n,text in enumerate([None,"내 문구는 유지\n",""]):
                seed = c._legacy_agent if text is None else text
                owner,_=await keys.issue(db,"fixture",default_instructions=seed)
                ctx=db.general_context
                ctx.write_instructions(owner, c.merge_shared_rules(seed))
                body=ctx.instructions(owner)
                assert body.count(rule)==1
                ctx.write_instructions(owner,body.replace(rule+"\n","").replace(rule,""))
                ctx.write_markdown(owner,"preferences/test.md","개인 원문")
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",(owner,revision))
                await db.run("""INSERT INTO sessions(session_id,owner_id,model,instructions,status,created_at,updated_at,last_used_at,ttl_seconds)
                    VALUES(?,?,'test','session-only','active',0,0,0,1000)""",(str(n),owner))
                before[owner]=text
    finally:
        await db.close()
    for cycle in range(2):
        await db.open()
        try:
            for owner,text in before.items():
                body=db.general_context.instructions(owner)
                assert body.count(rule)==1 and (not text or body.startswith(text))
                assert db.general_context.markdown(owner,"preferences/test.md")=="개인 원문"
                assert (await db.one("SELECT instructions FROM sessions WHERE owner_id=?",(owner,)))["instructions"]=="session-only"
                for instant in (True,False):
                    t=dict(instant=instant)
                    core=guides.prepare(t,body,[markdown_edit.SPEC])
                    assert core.count(rule)==1 and "session-only" not in core
                    assert all(s in core or any(s in part for part in t["_guides"].values()) for s in c.SHARED_RULES)
                if cycle==0:
                    async with db.tx():
                        await keys.rotate(db,owner)
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_split_template_only_on_issue(tmp_path):
    from app import general_context as c, keys
    from app.store import Store

    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            first, _ = await keys.issue(db, "first")
        scope = db.general_context.scope(first)
        (scope / c.AGENTS).write_text("개인 지침")
        (scope / c.MEMORY_GUIDE).unlink()
        (scope / "instructions/security.md").write_text("개인 보안 기준")
        async with db.tx():
            await keys.rotate(db, first)
            second, _ = await keys.issue(db, "second")
    finally:
        await db.close()
    await db.open()
    try:
        assert (scope / c.AGENTS).read_text() == "개인 지침"
        assert not (scope / c.MEMORY_GUIDE).exists()
        assert (scope / "instructions/security.md").read_text() == "개인 보안 기준"
        for name in (c.AGENTS, *c.INSTRUCTION_DOCUMENTS):
            assert (db.general_context.scope(second) / name).read_bytes() == (c.KEY_DEFAULTS / name).read_bytes()
    finally:
        await db.close()


def test_usage_breakdown():
    parts = [{"model_calls":2,"input_tokens":500,"output_tokens":30,"cached_input_tokens":420,
              "reasoning_output_tokens":5,"auxiliary":{"model_calls":1,"input_tokens":100,"output_tokens":10,
              "cached_input_tokens":80,"reasoning_output_tokens":2}}]
    data=usage_meter.request_details(parts,["Luna","Luna"])
    assert data["total"]==dict(model_calls=3,input_tokens=600,output_tokens=40,cached_input_tokens=500,reasoning_output_tokens=7)
    assert data["models"]==["Luna"]
    assert "cached_input_tokens" not in usage_meter.request_details(parts+[{"input_tokens":1,"output_tokens":1}])["total"]


@pytest.mark.asyncio
async def test_latest_general_by_user_message(server):
    from test_gateway import OTHER
    url="/v1/sessions/latest-general"
    async def latest(key=KEY):
        return (await server.get(url,headers=key)).json()["session_id"]
    assert await latest() is None
    a,b=await session(server),await session(server)
    for path in (b,a):
        assert (await server.post(path+"/chat",headers=KEY,json={"message":"ping"})).is_success
    await session(server)
    sid=(await server.post("/v1/sessions/instant",headers=KEY,json={})).json()["session_id"]
    await server.post("/v1/sessions/"+sid+"/chat",headers=KEY,json={"message":"ping"})
    assert await latest()==a.split("/")[-1] and await latest(OTHER) is None
    assert (await server.post(a+"/close",headers=KEY)).is_success
    assert await latest()==b.split("/")[-1]


@pytest.mark.asyncio
async def test_batch_rule_once_preserves_existing_workspace(tmp_path):
    from app import general_context as c, keys, context_guides, markdown_edit
    from app.store import Store
    db=Store(tmp_path)
    await db.open()
    revision=next(k for k,v in c.SHARED_REVISIONS.items() if v==c.BATCH_RULE)
    fixtures={}
    try:
        async with db.tx():
            for i,personal in enumerate([None,"","별도 지침"]):
                owner,_=await keys.issue(db,"test",default_instructions=personal)
                ctx=db.general_context
                assert ctx.instructions(owner).count(c.ENGLISH_BATCH_RULE)==1
                assert "## Choosing documents" in ctx.markdown(owner,c.MEMORY_GUIDE)
                original = ("개인 문구  \n## 상세 지침을 읽는 기준\n\n나의 절차" if not i else personal)
                ctx.write_instructions(owner,original)
                if i==1:
                    ctx.markdown_path(owner,c.MEMORY_GUIDE).unlink()
                else:
                    ctx.write_markdown(owner,c.MEMORY_GUIDE,"# 개인 문서\n\n내 규칙")
                await db.run("DELETE FROM key_instruction_updates WHERE owner_id=? AND revision=?",(owner,revision))
                await db.run("""INSERT INTO sessions(session_id,owner_id,model,instructions,status,created_at,updated_at,last_used_at,ttl_seconds)
                    VALUES(?,?,'test','세션 지침','active',0,0,0,100)""",(str(i),owner))
                fixtures[owner]=(original,i)
    finally:
        await db.close()
    for cycle in range(2):
        await db.open()
        try:
            for owner,(original,i) in fixtures.items():
                ctx=db.general_context
                raw=ctx.instructions(owner)
                assert raw==c.insert_batch_rule(original,"## 상세 지침을 읽는 기준",c.BATCH_RULE)
                assert context_guides.prepare({},raw,[markdown_edit.SPEC]).count(c.BATCH_RULE)==1
                guide=ctx.markdown(owner,c.MEMORY_GUIDE)
                if i==1:
                    assert guide is None
                else:
                    assert guide.startswith("# 개인 문서\n\n내 규칙") and guide.count(c.BATCH_GUIDE)==1
                assert (await db.one("SELECT instructions FROM sessions WHERE owner_id=?",(owner,)))["instructions"]=="세션 지침"
                if cycle==0:
                    async with db.tx():await keys.rotate(db,owner)
        finally:
            await db.close()
