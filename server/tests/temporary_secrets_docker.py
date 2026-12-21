import asyncio, json, tempfile, uuid
import pytest
from aiohttp import web
from app.runner_controller import Controller, command
from app.tool_controller import Pool
from app.tool_runtime import Runtime
from app import skill_files,tool_history,tool_development
from app.main import CHAT_COOKIE
from app.store import digest,encoded
from test_gateway import server,KEY,session
from test_temporary_secrets import approve
from test_tool_extensions import file_candidate
from test_upload_formats import file,locked_book
from test_tool_execution import save

@pytest.mark.asyncio
@pytest.mark.parametrize("mode",["network","local","javascript"])
async def test_runner(server,tmp_path,monkeypatch,mode):
    db=server.gateway.db
    async def wait_slow(client,path,status):
        for _ in range(100):
            await asyncio.sleep(.4)
            response=await client.get(path,headers=KEY)
            if response.json().get("status")==status:return response.json()
        raise AssertionError("Timeout")
    monkeypatch.setattr("test_temporary_secrets.wait_status",wait_slow)
    ctl=Controller(tmp_path,"tempcheck"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,"llm-gateway-tool-runtime:dev51")
    app=web.Application()
    pool.register(app)
    controller=web.AppRunner(app)
    await controller.setup()
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        socket=folder+"/controller.sock"
        await web.UnixSite(controller,socket).start()
        runtime=Runtime(db,socket)
        runtime.gateway=server.gateway
        monkeypatch.setattr(db,"tool_runtime",runtime)
        await runtime.start()
        try:
            path=await session(server)
            spec=file_candidate()
            spec["secret_fields"]=[dict(spec["secret_fields"][-1],binding="attachment")]
            spec["source"]="""def run(job,operation):
    if not operation("gateway.network")["live"]:
        return {"ok":True}
    credential=operation("gateway.secret",field="password")["value"]
    info=operation("gateway.file.input",name="synthetic.xlsx")
    return {"ok":bool(info.get("encrypted") and len(credential)==37)}
"""
            if mode!="network":
                spec["operations"].remove("gateway.network")
                del spec["mocks"]["gateway.network"]
                spec["source"]="""def run(job,operation):
    import socket
    credential=operation("gateway.secret",field="password")["value"]
    info=operation("gateway.file.input",name="synthetic.xlsx")
    if credential=="synthetic-fixture":
        return {"ok":bool(info.get("encrypted"))}
    part=operation("gateway.file.input",name="synthetic.xlsx",offset=0)
    if not part.get("content") or part["offset"]!=0:
        return {"ok":False}
    try:
        socket.socket()
    except PermissionError:
        return {"ok":bool(not operation("gateway.network")["live"] and info.get("encrypted") and len(credential)==37)}
    return {"ok":False}
"""
                if mode=="javascript":
                    spec.update(language="javascript",source="""async function run(job,op){
 const {value}=await op("gateway.secret",{field:"password"});
 const info=await op("gateway.file.input",{name:"synthetic.xlsx"});
 return {ok:!!info.encrypted && (value==="synthetic-fixture" ||
  (value.length===37 && !(await op("gateway.network")).live))};
}""")
            script=tool_development.make("first",spec)
            from app import tool_testing, skill_outcomes
            trace=await tool_testing.verify(runtime,"first",script)
            audit=skill_outcomes.summary(script,trace)
            assert trace["observed"] and "synthetic-fixture" not in str(audit)
            if mode=="network":
                assert set(audit["review"])=={"operations.gateway.file.input","fields.password"}
            else:
                assert trace["fields"]=={"password":[0]} and not audit["review"]
            async with db.tx():
                await skill_files.save(db,"first",1,[script.skill],notify=False)
                await tool_history.record(db,"first",1,[script.skill],"test")
                await db.run("UPDATE clients SET runner_enabled=1 WHERE owner_id='first'")
                await db.run("INSERT INTO runner_channels VALUES('first','general',1)")
            cfg=(await server.get("/v1/tool-library",headers=KEY)).json()["configuration"]
            assert (await save(server,cfg,{script.tool_id:{"links":["general","instant"],"key":"on_demand"}})).is_success
            args=dict(tool_id=script.tool_id,version=script.version,target="device")
            response=await server.post(path+"/chat",headers=KEY,json={"message":"test-secure-native "+encoded(args),
                "attachments":[file("document","synthetic.xlsx",locked_book())]})
            url=response.json()["message"]["attachments"][0]["url"]
            headers={"Origin":"https://test","X-Chat-Client":"web","X-Forwarded-Proto":"https"}
            login=await server.post("/v1/browser/login",headers=headers|KEY)
            headers["Cookie"]=f"{CHAT_COOKIE}={login.cookies[CHAT_COOKIE]}"
            info=(await server.post(url+"/secure/challenge",headers=headers)).json()
            assert info["tool"]["local_file"]==(mode!="network")
            marker="mock-"+uuid.uuid4().hex
            body=dict(args,nonce=info["nonce"],revision=info["revision"],action="temporary",values={"password":marker},confirm=True)
            receipt=await server.post(url+"/secure/deliver",headers=headers,json=body)
            tid=receipt.json()["resume_turn"]
            result=await approve(server,path+"/turns/"+tid,"allow")
            assert json.loads(result["message"]["content"])=={"ok":True},result
            assert not await db.one("select 1 from vault_items")
            assert not await pool.containers()
        finally:
            await runtime.close()
            await controller.cleanup()
            net=ctl.namespace+"-tool-egress"
            if (await command("docker","network","ls","--filter","name="+net,"--format","{{.Name}}")).strip()==net:
                await command("docker","network","rm",net)
