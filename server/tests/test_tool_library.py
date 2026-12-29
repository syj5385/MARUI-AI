"""Compare manifests without touching a real runner, private skills or remote connectors."""
import json
import sqlite3

import pytest

from app import keys, skill_files, tool_library as lib
from app.store import Store, digest
from test_gateway import KEY, OTHER, server, session


def sample(sid="echo", source="raise RuntimeError('must not be imported')"):
    entry = {"path": "scripts/a.py", "input_schema": {"type": "object"},
             "includes": ["scripts/util.py"], "operations": ["context"]}
    return {"id": sid, "name": "Example", "content": "private text", "files": [
        {"path": "scripts.json", "content": json.dumps({"echo":entry})},
        {"path": "scripts/a.py", "content": source},
        {"path": "scripts/util.py", "content": "value = 'not-in-index'"}]}


async def add_owner(db, owner):
    await db.run("""INSERT INTO clients(owner_id,token_hash,role,created_at)
                 VALUES (?,?,'user',0)""", (owner,digest(owner)))


def scripts(report):
    return [t for t in report["tools"] if t["kind"] == "script"]


@pytest.mark.asyncio
async def test_catalog_preserves_defaults_empty_profile_and_key_isolation(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            for key in ("default","empty","a","b"):
                await add_owner(db,key)
            await skill_files.save(db,"empty",1,[])
            for key in ("a","b"):
                await skill_files.save(db,key,7,[sample()])
            await db.run("UPDATE skill_catalogs SET ledger_profile='{}' WHERE owner_id='a'")
        before = await db.all("SELECT * FROM skill_catalogs ORDER BY owner_id")
        await lib.index_existing(db)
        await lib.index_existing(db)
        assert (await lib.inventory(db,"default"))["default_skills"]
        assert scripts(await lib.inventory(db,"default"))[0]["name"]=="terminal_run_code"
        assert not scripts(await lib.inventory(db,"empty"))
        a,b = [scripts(await lib.inventory(db,k))[0] for k in ("a","b")]
        assert a["id"] != b["id"]
        assert before == await db.all("SELECT * FROM skill_catalogs ORDER BY owner_id")
        assert await db.one("SELECT COUNT(*) n FROM tool_library_versions WHERE owner_id='a' AND tool_id=?",
                            (a["id"],)) == {"n":1}
        async with db.tx():
            assert await keys.revoke(db,"a")
        for table in ("tool_library_versions","tool_library_index"):
            assert not await db.one(f"SELECT * FROM {table} WHERE owner_id='a'")
        assert scripts(await lib.inventory(db,"b"))==[b]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_catalog_changes_and_stale_snapshot(tmp_path, monkeypatch):
    db = Store(tmp_path)
    await db.open()
    try:
        async with db.tx():
            await add_owner(db,"a")
            await skill_files.save(db,"a",1,[sample()])
        first = scripts(await lib.inventory(db,"a"))[0]
        edited=sample()
        edited["files"][-1]["content"]="value = 7"
        async with db.tx():
            await skill_files.save(db,"a",2,[edited])
        second = scripts(await lib.inventory(db,"a"))[0]
        assert first["id"] == second["id"] and first["version"] != second["version"]
        real = lib.source
        calls=0
        async def race(db,owner):
            nonlocal calls
            calls += 1
            if calls==2:
                await skill_files.save(db,owner,4,[])
            return await real(db,owner)
        monkeypatch.setattr(lib,"source",race)
        async with db.tx():
            await skill_files.save(db,"a",3,[sample()])
        result=await lib.inventory(db,"a")
        assert result["revision"]==4 and not scripts(result)
        assert (await db.one("PRAGMA user_version"))["user_version"]==57
        assert not await db.all("PRAGMA foreign_key_check")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_aliases_and_private_material(server):
    db=server.gateway.db
    async with db.tx():
        blank=dict(id="blank",name="B",content="hello",files=[])
        await skill_files.save(db,"first",3,[sample(), blank])
        await db.run("""INSERT INTO managed_services(registration_id,owner_id,service_id,model,created_at,updated_at)
                     VALUES ('r','first','sample','test',0,0)""")
        await db.run("""INSERT INTO managed_service_profiles(registration_id,skill_ids,mcp_bindings)
                     VALUES ('r','["echo","blank"]','[{"id":"example","connection_ref":"private-ref"}]')""")
    async def check():
        res=await server.get("/v1/tool-library",headers=KEY)
        assert res.status_code==200 and res.headers["cache-control"]=="no-store"
        for private in ("private-ref","not-in-index","must not be imported","private text"):
            assert private not in res.text
        return res.json()
    a=scripts(await check())[0]
    assert a["bindings"][0]["alias"]=="skill_1_echo"
    async with db.tx():
        await db.run("""UPDATE managed_service_profiles SET skill_ids='["blank","echo"]' WHERE registration_id='r'""")
    b=scripts(await check())[0]
    assert b["bindings"][0]["alias"]=="skill_2_echo" and a["id"]==b["id"]
    async with db.tx():
        await db.run("""UPDATE managed_service_profiles SET skill_ids='["gone","echo"]' WHERE registration_id='r'""")
    assert "missing_skill" in {i["code"] for i in (await check())["issues"]}
    assert a["id"] not in (await server.get("/v1/tool-library",headers=OTHER)).text
    assert (await server.get("/v1/tool-library")).status_code==401


@pytest.mark.asyncio
async def test_unified_document_tool_is_always_available(server):
    path=await session(server)
    reply=await server.post(path+"/chat",headers=KEY,json={"message":"library-probe initial"})
    names=json.loads(reply.json()["message"]["content"])["names"]
    assert "markdown_document" in names and not any("general_memory" in n for n in names)
    report=(await server.get("/v1/tool-library",headers=KEY)).json()
    assert "memory_search" not in report
    assert (await server.put("/v1/tool-library/load",headers=KEY,json={})).status_code in (404,405)
    assert not next(t for t in report["tools"] if t["name"]=="markdown_document")["configurable"]



@pytest.mark.asyncio
async def test_old_v48_backup_restore_and_reindex(tmp_path):
    """Existing schema without the three additive tables, then backup and reopen."""
    db = Store(tmp_path)
    await db.open()
    async with db.tx():
        await add_owner(db, "original")
        await skill_files.save(db, "original", 4, [sample()])
        await db.run("PRAGMA user_version=54")
        for table in ("tool_library_versions", "tool_library_index"):
            await db.run("DROP TABLE " + table)
    await db.close()
    backup = tmp_path / "snapshot"
    backup.mkdir()
    with sqlite3.connect(tmp_path / "gateway.sqlite3") as source, sqlite3.connect(backup / "gateway.sqlite3") as dest:
        source.backup(dest)
    for folder in (tmp_path, backup, tmp_path):
        db = Store(folder)
        await db.open()
        try:
            report = await lib.inventory(db, "original")
            assert report["revision"] == 4 and len(scripts(report)) == 1
            from app.skill_format import normalize
            assert (await skill_files.load(db, "original"))["skills"] == [normalize(sample())]
            assert await db.one("PRAGMA integrity_check") == {"integrity_check":"ok"}
            assert not await db.all("PRAGMA foreign_key_check")
        finally:
            await db.close()



@pytest.mark.asyncio
async def test_malformed_manifest_isolated_and_settings_cascade(tmp_path):
    db = Store(tmp_path)
    await db.open()
    try:
        broken = sample("broken")
        broken["files"][0]["content"] = "{"
        async with db.tx():
            await add_owner(db,"a")
            await skill_files.save(db, "a", 1, [broken, sample()])
        report = await lib.inventory(db,"a")
        assert report["issues"] == [{"code":"invalid_manifest","skill_id":"broken"}]
        assert len(scripts(report)) == 1
        async with db.tx():
            assert await keys.revoke(db, "a")
        assert not await db.all("SELECT * FROM markdown_versions")
    finally:
        await db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "service:demo"])
async def test_json_reference_loss_rejected_before_invocation(server, channel):
    from app import tool_policy
    db = server.gateway.db
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES(?,?,?)",("first",1,json.dumps({"gateway.general_fact_lookup":{"key":"on_demand"}})))
    config=await tool_policy.settings(db,"first")
    dispatch=tool_policy.Dispatch(db,"first",channel,config,[lib.GENERAL_MEMORY_TOOLS[0]])
    calls = []
    async def invoke(name, args):
        calls.append((name, args))
        return True, "{}"
    ok, raw = await dispatch.call("tool_describe", {"tool_id": "gateway.general_fact_lookup"}, invoke)
    assert ok and isinstance(raw, str)
    d = json.loads(raw)
    search = {"query": "general_fact_lookup", "detail": "execution"}
    ok, raw = await dispatch.call("tool_search", search, invoke)
    assert ok and json.loads(raw)["tools"] == [d]
    inputs = {"query": "private-input"}
    # JS omits both undefined fields when serializing a reference read from a string.
    ok, raw = await dispatch.call("tool_call", {"arguments": inputs}, invoke)
    result = json.loads(raw)
    assert not ok and result["error"] == "invalid_tool_arguments"
    detail = result["detail"]
    assert detail["missing"] == ["tool_id", "version"] and not detail["invalid"]
    assert detail["stage"] == "request_validation" and detail["executed"] is False
    assert "JSON.parse" in detail["hint"] and "private-input" not in raw
    ref = {"tool_id": d["tool_id"], "version": d["version"]}
    ok, raw = await dispatch.call("tool_call", ref | {"arguments": None, "private-input": 1}, invoke)
    detail = json.loads(raw)["detail"]
    assert not ok and detail["invalid"] == ["arguments"] and detail["unexpected_fields"]
    assert "private-input" not in raw
    ok, raw = await dispatch.call("tool_describe", {}, invoke)
    assert not ok and json.loads(raw)["detail"]["missing"] == ["tool_id"]
    ok, raw = await dispatch.call("tool_call", ref | {"arguments": inputs, "version": "old"}, invoke)
    assert not ok and json.loads(raw) == {"error": "tool_version_changed"}
    assert not calls
    assert (await dispatch.call("tool_call", ref | {"arguments": inputs}, invoke))[0]
    assert calls == [("general_fact_lookup", inputs)]


@pytest.mark.asyncio
async def test_execution_search_budgets_and_live_access(server, monkeypatch):
    from app import tool_policy

    db = server.gateway.db
    specs = [dict(name=f"demo{i}", description="demo", inputSchema={"type": "object"})
             for i in range(4)]
    dispatch = tool_policy.Dispatch(db, "first", "general", await tool_policy.settings(db, "first"), specs)

    async def search(**options):
        ok, raw = await dispatch.call("tool_search", options, None)
        assert ok
        return json.loads(raw)["tools"]

    summaries = await search()
    assert summaries == await search(detail="summary")
    assert len(summaries) == 4 and all("input_schema" not in s for s in summaries)
    assert not (await dispatch.call("tool_search", {"detail": "invalid"}, None))[0]
    assert await search(query="absent", detail="execution") == []
    results = await search(detail="execution")
    assert all(r["input_schema"] == {"type":"object"} for r in results[:3])
    assert results[3] == summaries[3] | {"detail_omitted":"limit"}
    monkeypatch.setattr(tool_policy, "EXECUTION_BYTES", 1)
    repeat = await search(query="demo0", detail="execution")
    assert repeat == [summaries[0] | {"detail_omitted":"already_returned"}]
    small = await search(query="demo3", detail="execution")
    assert small == [summaries[3] | {"detail_omitted":"size"}]
    tid = summaries[0]["tool_id"]
    ok, raw = await dispatch.call("tool_describe", {"tool_id": tid}, None)
    assert ok and "input_schema" in json.loads(raw)
    async with db.tx():
        await db.run("INSERT INTO tool_rules VALUES(?,?,?)",
                     ("first", 1, json.dumps({tid: {"general": "disabled"}})))
    assert await search(query="demo0", detail="execution") == []
    ok, raw = await dispatch.execution_results(summaries[:1])
    assert not ok and json.loads(raw)["error"] == "tool_disabled"


@pytest.mark.asyncio
@pytest.mark.parametrize("channel", ["general", "service:demo"])
async def test_search_rank_reuse_and_multi_query(server, channel):
    from app import tool_policy
    import asyncio

    db = server.gateway.db
    cfg = await tool_policy.settings(db, "first")
    specs = []
    scripts = {}
    for index, (name, description) in enumerate([
        ("report_card", "Display a report"),
        ("records", "Read Google Sheets"),
        ("records_archive", "Historical records"),
    ]):
        alias = f"alias_{index}"
        specs.append(dict(name=alias, description=description + " · Google Sheets",
                          inputSchema={"type": "object"}))
        scripts[alias] = dict(id=f"service.{index}", version="v1", name=name,
                              search=dict(name=name, skill_name="my-ledger", description=description,
                                          context="Google Sheets"))

    def start_turn():
        return tool_policy.Dispatch(db, "first", channel, cfg, specs, scripts)

    dispatch = start_turn()

    async def search(dispatch, **options):
        ok, raw = await dispatch.call("tool_search", dict(detail="execution", **options), None)
        assert ok
        return json.loads(raw)["tools"]

    result = await search(dispatch, query="RECORDS")
    assert [r["name"] for r in result] == ["alias_1", "alias_2"]
    assert "input_schema" in result[0] and result[1]["detail_omitted"] == "related"
    result = await search(dispatch, query="Google Sheets", also=["report_card", "records"])
    assert len(result) == 3
    assert result[0]["detail_omitted"] == "already_returned"
    assert "input_schema" in result[1] and result[2]["detail_omitted"] == "related"
    assert (await dispatch.call("tool_describe", {"tool_id": result[0]["tool_id"]}, None))[0]
    fresh = start_turn()
    lookups = await asyncio.gather(search(fresh, query="records"), search(fresh, query="records"))
    assert sum("input_schema" in result[0] for result in lookups) == 1
    assert len(await search(start_turn(), query="my-ledger")) == 3
    for invalid in [{"also":["x"]}, {"query":"x", "also":[" "]},
                    {"query":"x", "also":["a","b","c"]}, {"query":"x", "also":"y"}]:
        assert not (await dispatch.call("tool_search", invalid, None))[0]


def test_combined_search_ranks_original_names_and_falls_back_on_compound_terms():
    from app.tool_policy import ranked_matches

    def search(*terms):
        candidates = []
        for name, description in [("store_sheets", "가계부 Google Sheets"),
                                  ("store_report_card", "정산 결과를 카드로 표시"),
                                  ("store_backup", "워크시트 백업")]:
            meta = dict(name=name, skill_name="store-sheets", description=description,
                        context="가계부 Google Sheets")
            candidates.append((dict(name="alias_"+name, tool_id=name, mode="on_demand", description=description), meta))
        best, rest = ranked_matches(candidates, terms)
        return [s["tool_id"] for s in best], [s["tool_id"] for s in rest]

    assert search("store_sheets") == (["store_sheets"], [])
    assert search("store-sheets")[0] == ["store_sheets","store_report_card","store_backup"]
    assert search("google sheets")[0] == ["store_sheets"]
    assert search("google_sheets")[0] == ["store_sheets"]
    assert search("google-sheets")[0] == ["store_sheets"]
    assert search("report card")[0] == ["store_report_card"]
    assert search("_-_") == ([], [])
    assert search("google sheets","가계부 보고서 카드")[0] == ["store_sheets","store_report_card"]
    assert search("google sheets read","가계부 보고서 카드")[0] == ["store_sheets","store_report_card"]
    assert search("store","report card")[0] == ["store_sheets","store_report_card","store_backup"]
    assert search("missing sheets") == ([], [])
    assert search("store_report_card","카드") == (["store_report_card"], [])


def test_mixed_search_preserves_explicit_direct_lookup():
    from app.tool_policy import ranked_matches

    direct = dict(name="secure_input", mode="always", tool_id="gateway.secure_input", description="보안 카드")
    deferred = dict(name="report", mode="on_demand", tool_id="skill.report", description="정산 카드")
    candidates = [(direct, {}), (deferred, {})]
    assert ranked_matches(candidates, ["카드"]) == ([deferred], [direct])
    assert ranked_matches(candidates, ["secure_input"]) == ([direct], [])
    assert ranked_matches(candidates, ["카드","secure_input"]) == ([deferred, direct], [])
    assert ranked_matches([(direct, {})], ["카드"]) == ([direct], [])
