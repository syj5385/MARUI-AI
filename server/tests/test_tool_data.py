import asyncio
from types import SimpleNamespace
import pytest
from app import tool_data,tool_io,tool_capabilities,tool_files,tool_policy,interactive_view
from app.sheets_mcp_client import SheetsMcpError
from app.artifacts import ArtifactOutput
from test_gateway import KEY,OTHER,server,session
from test_tool_execution import setup,save

pytestmark=pytest.mark.asyncio


async def test_versioned_store_and_session_scope(server):
    path,tool,cfg=await setup(server)
    db=server.gateway.db
    j=dict(owner_id="first",tool_id=tool["id"],session_id=path.split("/")[-1])
    alt=j|{"session_id":(await session(server)).split("/")[-1]}
    async def call(action,job=j,**args):
        return await tool_data.apply(db,job,"gateway.state."+action,args)
    a=dict(key="sample",revision=0,value={"message":"synthetic-plaintext"})
    results=await asyncio.gather(call("put",**a),call("put",**a),return_exceptions=True)
    assert sum(isinstance(r,SheetsMcpError) for r in results)==1
    assert (await call("get",key="sample"))["value"]==a["value"]
    assert (await call("get",alt,key="sample"))["value"] is None
    assert (await call("search",query="sam"))["items"][0]["revision"]==1
    assert "synthetic-plaintext" not in str(await db.all("SELECT * FROM tool_records"))
    await call("put",scope="tool",**a)
    assert (await call("get",alt,key="sample",scope="tool"))["value"]==a["value"]
    with pytest.raises(SheetsMcpError):await call("list",j|{"owner_id":"second"})
    for i in range(1,8):await call("put",key="sample",revision=i,value={"a":i})
    assert (await call("delete",key="sample",revision=8))["deleted"]
    assert (await call("get",key="sample"))["value"] is None
    assert len((await call("history",key="sample"))["versions"])==6
    assert (await call("get",key="sample",revision=8))["value"]=={"a":7}
    assert not (await call("list"))["items"]


async def test_file_and_card_contract(server,monkeypatch):
    path,tool,cfg=await setup(server)
    tid=tool["id"]
    assert (await save(server,cfg,{tid:tool_policy.DEFAULT|{"links":["general"]}})).is_success
    rt=server.gateway.db.tool_runtime
    j=dict(owner_id="first",tool_id=tid,session_id=path.split("/")[-1],channel="general")
    turn={"artifact_output":ArtifactOutput(),"input":'{"attachments":[{"name":"note.txt","kind":"text","text":"hello"}]}'}
    assert tool_io.OPS|{tool_io.CARD}==tool_capabilities.FILES.keys()
    calls=[]
    async def approve(*a):
        calls.append(a[-1])
        return turn
    monkeypatch.setattr(tool_io,"approve",approve)
    result=await tool_io.operate(rt,j,None,"gateway.file.input",{"name":"note.txt"})
    assert result["text"]=="hello"
    with pytest.raises(SheetsMcpError):
        await tool_io.operate(rt,j,None,"gateway.file.input",{"name":"other"})
    async def run(db,owner,ch,args):
        assert args["action"]=="read"
        return {"content":"aGVsbG8="}
    monkeypatch.setattr(tool_files,"action",run)
    item={"path":"note.txt","token":"a"*64}
    assert (await tool_io.operate(rt,j,None,"gateway.file.attach",item))["attached"]
    out=turn["artifact_output"]
    assert out.files["note.txt"]==b"hello"
    with pytest.raises(SheetsMcpError):
        await tool_io.operate(rt,j,None,"gateway.file.delete",{"path":"x"})
    action={"id":"run","label":"Run","tool_id":tid,"version":tool["version"],"inputs":[{"id":"n","label":"N","kind":"integer"}]}
    assert (await tool_io.publish(rt,j,None,dict(name="example",actions=[action])))["attached"]
    assert interactive_view.parse(out.files["example.marui.json"])
    with pytest.raises(SheetsMcpError):
        await tool_io.publish(rt,j,None,dict(name="other",actions=[action|{"version":"0"*64}]))

