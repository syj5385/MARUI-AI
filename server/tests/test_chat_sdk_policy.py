import asyncio
import io
import json
import zipfile
from types import SimpleNamespace
import pytest
from app import artifacts, tool_sqlite, tool_data, tool_io, tool_capabilities, job_operations, execution_approval, tool_runtime
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server,session,KEY,OTHER
from test_runner_files import setup as workspace
from test_tool_execution import setup,save

pytestmark=pytest.mark.asyncio


async def test_owner_sqlite_lifecycle(server):
    db=server.gateway.db
    sid=(await session(server)).split("/")[-1]
    sid2=(await session(server)).split("/")[-1]
    j=dict(session_id=sid,owner_id="first",tool_id="skill.1",channel="general")
    alt=j|dict(session_id=sid2,tool_id="skill.2",channel="general")
    async def query(action,job=j,**args):
        return await tool_sqlite.apply(db,job,"gateway.sqlite."+action,args)
    name="주방 기록"
    assert (await query("create",name=name))["created"]
    assert (await query("list",alt))["names"]==[name]
    await query("batch",name=name,statements=[{"sql":"CREATE TABLE t(k INTEGER PRIMARY KEY, v TEXT)"},
        {"sql":"INSERT INTO t VALUES(?,?)","params":[1,"공유"]}])
    with pytest.raises(SheetsMcpError):
        await query("batch",alt,name=name,statements=[{"sql":"DELETE FROM t"},{"sql":"INVALID"}])
    assert (await query("execute",alt,name=name,sql="SELECT * FROM t"))["rows"]==[[1,"공유"]]
    for stmt in ("ATTACH ':memory:' AS other","PRAGMA writable_schema=1","VACUUM INTO 'copy.db'","SELECT * FROM clients","SELECT load_extension('test')"):
        with pytest.raises(SheetsMcpError):
            await query("execute",name=name,sql=stmt)
    with pytest.raises(SheetsMcpError):
        await query("list",j|dict(owner_id="second"))
    for bad in ("../gateway","folder/file","",":memory:"):
        with pytest.raises(SheetsMcpError):
            await query("create",name=bad)
    sid3=(await server.post("/v1/sessions",headers=OTHER,json={})).json()["session_id"]
    second=j|dict(session_id=sid3,owner_id="second")
    assert (await query("list",second))["names"]==[]
    assert (await query("create",second,name=name))["created"]
    assert (await query("delete",name=name,confirm_name=name))["deleted"]
    assert (await query("list",second))["names"]==[name]


async def test_shared_state_over_old_budget(server):
    db=server.gateway.db
    sid=(await session(server)).split("/")[-1]
    j=dict(session_id=sid,owner_id="first",tool_id="skill.first",channel="general")
    args={"scope":"key","key":"demo"}
    await tool_data.apply(db,j,"gateway.state.put",dict(args,revision=0,value={"s":"x"*2400000}))
    result=await tool_data.apply(db,j|{"tool_id":"skill.other"},"gateway.state.get",args)
    assert len(result["value"]["s"])==2400000


async def test_file_approval_and_large_io(server,tmp_path,monkeypatch):
    root,_,listing=await workspace(server,tmp_path,monkeypatch)
    rt=server.gateway.db.tool_runtime
    j=dict(session_id="s",owner_id="first",channel="general")
    cb=job_operations.JobContext(j)
    async def call(op,**args):
        return await tool_io.operate(rt,j,cb,"gateway.file."+op,args)
    await call("write",path="hello",text="x"*1200000)
    old=(await listing())["hello"]
    with pytest.raises(SheetsMcpError):
        await call("write",path="hello",text="no")
    await call("write",**old,text="test"*4300000)
    with pytest.raises(SheetsMcpError):
        await call("read",**old)
    file=(await listing())["hello"]
    await call("copy",**file,target="copy")
    assert (root/"copy").stat().st_size==17200000
    await call("attach",**file)
    assert cb.files["hello"]==b"test"*4300000


async def test_download_boundary():
    files=[(f"{i}.txt",b"x"*550000) for i in range(6)]
    assert artifacts.collect(files[:5])==files[:5]
    card=("view.marui.json",b"{}")
    output=artifacts.collect(files+[card])
    assert output[0]==card and output[1][0]=="attachments.zip"
    with zipfile.ZipFile(io.BytesIO(output[1][1])) as z:
        assert len(z.namelist())==6 and z.read("4.txt")==files[4][1]


async def test_manual_approval_roundtrip(server,monkeypatch):
    path,tool,cfg=await setup(server)
    tid=tool["id"]
    await save(server,cfg,{tid:{"links":["general"]}})
    rt=server.gateway.db.tool_runtime
    async def fake(*args,**kw):
        return {"job_id":"demo"}
    monkeypatch.setattr(rt,"enqueue",fake)
    api="/v1/tool-library/first-use"
    assert (await server.put(api,headers=KEY,json=["gateway.invalid"])).status_code==422
    assert (await server.put(api,headers=KEY,json=["gateway.progress"])).is_success
    assert (await server.get("/v1/tool-library",headers=KEY)).json()["first_use"]==["gateway.progress"]
    async with rt.db.tx():
        await rt.db.run("INSERT INTO execution_preferences VALUES('first',?,'set',0,'ask','r')",(tid,))
    body=dict(tool_id=tid,version=tool["version"],request_id="card_12345678",arguments={"n":1})
    async def use(headers=KEY):
        return await server.post(path+"/tool-jobs",headers=headers,json=body)
    res=await use()
    assert res.status_code==409,res.text
    nonce=json.loads(res.json()["error"]["message"])["nonce"]
    headers=KEY|{"X-Tool-Consent":nonce,"X-Tool-Decision":"once"}
    assert (await use(headers)).status_code==202
    assert (await use(headers)).status_code==409
    again=await use()
    nonce=json.loads(again.json()["error"]["message"])["nonce"]
    assert (await use(KEY|{"X-Tool-Consent":nonce,"X-Tool-Decision":"auto"})).status_code==202
    assert (await use()).status_code==202


async def test_limits_and_choice(server,monkeypatch):
    rt=server.gateway.db.tool_runtime
    job={"owner_id":"first","session_id":(await session(server)).split("/")[-1],"job_id":"example"}
    async def infer(g,t,text,instructions):return text
    monkeypatch.setattr(job_operations.auxiliary,"auxiliary",infer)
    for _ in range(5):
        assert (await job_operations.infer(rt,job,{"text":"x"*6000}))["text"]=="x"*6000
    with pytest.raises(SheetsMcpError):
        await job_operations.infer(rt,job,{"text":"sixth"})
    assert job_operations.validate_prompt({"question":"x"*1000,"choices":["봄","가을"]})["choices"]==["봄","가을"]
    with pytest.raises(SheetsMcpError):
        job_operations.validate_prompt({"question":"x"*1001})


async def test_service_card_target_and_script_controls():
    from app.interactive_view import View
    with pytest.raises(ValueError):
        View.model_validate({"actions":[{"id":"ask","label":"서비스 요청","service_id":"assistant","message":"요약"}]})
    view=View.model_validate({"actions":[
      {"id":"code","label":"결과 조회","python":"def run(args): return {}"}],
      "stream":{"label":"라이브","tool_id":"skill."+"b"*64,"version":"c"*64,"arguments":{"stream":"video"}}})
    assert "python" not in view.controls()["actions"][0]
    with pytest.raises(ValueError):
        View.model_validate({"actions":[{"id":"a","label":"test","service_id":"service","message":"text","python":"code"}]})


async def test_sdk_consent_changes_and_credential_version(server):
    from app import tool_capabilities as caps
    assert caps.network_mode(list(caps.GENERAL))=="direct"
    assert caps.missing(list(caps.GENERAL))==[]
    s=execution_approval.descriptor("skill.t","1","demo",["gateway.network","gateway.file.read"])
    d=execution_approval.describe(s,"auto",None,0)
    assert d["mode"]=="ask"
    assert execution_approval.describe(s,"ask",None,0,[])["mode"]=="auto"
    saved=dict(d,mode="auto")
    changed=s|{"version":"2"}
    assert execution_approval.describe(changed,"ask",saved,2)["mode"]=="auto"
    assert execution_approval.signature(s)!=execution_approval.signature(changed)
    assert execution_approval.approval_id(s|{"library":False})==execution_approval.approval_id(s|{"library":False,"id":"skill.new"})
