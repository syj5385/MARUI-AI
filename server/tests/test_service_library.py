import json
from types import SimpleNamespace

import pytest

from app import skill_files, tool_development as dev, tool_policy, tool_testing
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server
from test_tool_development import context, ARGS
from test_session_edit import checked

MAIN = "scripts/work.py"
HELPER = "scripts/help.py"
CODE = "def run(job, operation): return {'sum': helper(job['arguments']['n'])}"


async def shared_flow(server, monkeypatch):
    flow = await context(server,"service")
    flow.bridge = SimpleNamespace(bind=lambda skill,ops:ops)
    skill = dev.make(flow.owner,ARGS).skill
    spec = dict(json.loads(skill["files"][0]["content"])[ARGS["name"]], path=MAIN, includes=[HELPER],
                operations=["context","state.get"], mocks={"context":{}, "state.get":{"value":None}})
    skill["files"] = [{"path":"scripts.json","content":json.dumps({"first":spec,"second":spec})},
                      {"path":MAIN,"content":CODE}, {"path":HELPER,"content":"def helper(n): return n+2"},
                      {"path":"scripts/private.py","content":"not declared"}]
    async with flow.db.tx():
        await skill_files.save(flow.db,flow.owner,1,[skill])
        await flow.db.run("UPDATE managed_service_profiles SET skill_ids=?", (json.dumps([skill["id"]]),))
    async def no_prompt(*args, **kwargs):
        pytest.fail("unexpected source approval")
    monkeypatch.setattr(flow.gateway.approvals,"request",no_prompt)
    flow.builds = 4
    first, second = (await flow.handle({"action":"search"}))["tools"]
    return flow,first,second


@pytest.mark.asyncio
async def test_shared_repair_and_correct_entry(server,monkeypatch):
    flow,first,second = await shared_flow(server,monkeypatch)
    ch = "service:rid"
    db = flow.db
    dispatch = tool_policy.Dispatch(db,flow.owner,ch,await tool_policy.settings(db,flow.owner),
        [dev.SPEC, {"name":"old_alias"}],service_stamp=await tool_policy.service_stamp(db,flow.owner,"rid"),authoring=flow)
    assert (await checked(flow,"source",second))["source"] == CODE
    assert (await checked(flow,"source",second,arguments={"path":HELPER}))["scope"]=="library"
    entry = json.loads((await checked(flow,"source",second,arguments={"path":"scripts.json"}))["source"])
    assert list(entry)==["second"]
    await checked(flow,"source",second,"skill_file_not_found",arguments={"path":"scripts/private.py"})
    seen=[]
    async def verify(rt,owner,script):
        assert script.files[MAIN]==CODE+"\n# changed" and script.files[HELPER].endswith("# changed")
        seen.append((script.name,script.entry["mocks"]["context"]))
    monkeypatch.setattr(tool_testing,"verify",verify)
    args={"files":{HELPER:"def helper(n): return n+2 # changed"},
          "regressions":{"first":{"tests":ARGS["tests"],"mocks":{"context":{"mock":1}}}}}
    result=await checked(flow,"repair",second,source=CODE+"\n# changed",tests=ARGS["tests"],arguments=args)
    assert result["verified"] and result["status"]=="saved" and not result["executed"]
    assert seen==[("first",{}),("first",{"mock":1}),("second",{}),("second",{})]
    assert await db.one("SELECT 1 FROM turn_notices WHERE code LIKE 'library_edit:%first%second%'")
    assert not await db.one("SELECT 1 FROM tool_jobs")
    assert len(await db.all("SELECT * FROM tool_checks WHERE status='verified' AND origin='user'"))==2
    assert len(await db.all("SELECT * FROM tool_activations WHERE tool_id IN (?,?)",(first["tool_id"],second["tool_id"])))==4
    async def invoke(name,args):
        assert name=="tool_develop"
        return await flow.call(args)
    assert not (await dispatch.call("old_alias",{},invoke))[0]
    ok,raw=await dispatch.call("tool_develop",{"action":"search"},invoke)
    assert ok
    updated=json.loads(raw)["tools"]
    assert result["affected_versions"]=={i["name"]:i["version"] for i in updated}
    for old,new in zip([first,second],updated):
        assert old["tool_id"]==new["tool_id"] and old["version"]!=new["version"]
        await checked(flow,"source",old,"tool_version_changed")
        manifest=await checked(flow,"source",new,arguments={"path":"scripts.json"})
        assert json.loads(manifest["source"])[new["name"]]["mocks"]["context"]=={}
    async def workflow(self,files,job,operations):
        assert job["entry"]=="second" and self.binding==(result["tool_id"],result["version"])
        return {"sum":4}
    monkeypatch.setattr(dev.key_runner.SkillRunner,"workflow",workflow)
    assert await checked(flow,"run",result,arguments={"n":2})=={"sum":4}


@pytest.mark.asyncio
@pytest.mark.parametrize("case",["stale","unlinked","protected","disabled","fail","race","file","permission","mocks"])
async def test_repair_never_partially_publishes(server,monkeypatch,case):
    flow,first,second = await shared_flow(server,monkeypatch)
    db=flow.db
    before=await skill_files.load(db,flow.owner)
    change={"source":CODE+"\n# update","tests":ARGS["tests"]}
    error="tool_not_allowed"
    if case=="unlinked":
        await db.run("UPDATE managed_service_profiles SET skill_ids='[]'")
        await checked(flow,"source",second,error)
    if case=="stale":
        second=dict(second,version="stale")
        error="tool_version_changed"
        await checked(flow,"source",second,error)
    if case in ("protected","disabled"):
        rule={"protected":True} if case=="protected" else {"services":{"rid":"disabled"}}
        await db.run("INSERT INTO tool_rules VALUES('first',1,?)",(json.dumps({first["tool_id"]:rule}),))
        if case=="disabled":
            await checked(flow,"source",first,error)
    if case=="file":
        change["arguments"]={"files":{"scripts/private.py":"x=2"}}
        error="invalid_candidate"
    if case=="permission":
        change["operations"]=["gateway.network"]
        error="invalid_candidate"
    if case=="mocks":
        change["mocks"]={"undeclared":{}}
        error="invalid_tool_tests"
    if case in ("race","fail"):
        error="tool_binding_changed" if case=="race" else "tool_test_failed"
    async def verify(rt,owner,script):
        if case=="fail" and script.name=="first":
            raise SheetsMcpError("tool_test_failed")
        assert case=="race"
        await db.run("UPDATE managed_service_profiles SET revision=revision+1")
    monkeypatch.setattr(tool_testing,"verify",verify)
    await flow.handle({"action":"search"})
    await checked(flow,"repair",second,error,**change)
    assert before==await skill_files.load(db,flow.owner)
    assert not await db.one("SELECT 1 FROM tool_activations WHERE tool_id IN (?,?)",(first["tool_id"],second["tool_id"]))
    assert not await db.one("SELECT 1 FROM tool_checks")


@pytest.mark.asyncio
@pytest.mark.parametrize("scope",["session","library"])
async def test_service_js_and_dependencies(server,monkeypatch,scope):
    flow=await context(server,"service")
    assert "javascript" in (await flow.handle({"action":"requests"}))["languages"]
    assert "arguments.files" in dev.guidance([dev.SPEC])
    await flow.handle({"action":"search"})
    seen=[]
    async def isolated(rt,owner,payload,wheels,**opts):
        assert opts["javascript"] and payload["synthetic"]["name"]=="add_two"
        return {"values":[{"sum":4}]}
    async def api(method,path,body):
        assert path=="/dependencies"
        seen.append(body["packages"])
        return {"ready":True}
    monkeypatch.setattr(tool_testing,"isolated",isolated)
    monkeypatch.setattr(flow.db.tool_runtime,"api",api)
    js="export function run(args){return {sum:args.n+2}}"
    item=await flow.handle(dict(ARGS,scope=scope,language="javascript",source=js))
    await flow.handle({"action":"search"})
    packages={"npm":["example@1.0.0"]}
    new=await checked(flow,"repair",item,source=js+"\n// updated",tests=ARGS["tests"],packages=packages)
    assert seen==[packages] and new["version"]!=item["version"]
    manifest=await checked(flow,"source",new,arguments={"path":"scripts.json"})
    assert json.loads(manifest["source"])["add_two"]["packages"]==packages
