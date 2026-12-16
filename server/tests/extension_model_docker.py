"""Explicit opt-in. Real Marui/Codex authoring, synthetic data and isolated test-only approvals.
No production database, camera, device account or real operation. Never activated by pytest discovery.
"""
import asyncio
import json
import tempfile
import uuid
from pathlib import Path

import pytest
from aiohttp import web
from app import extension_agent as agent, extension_deploy as deploy, extension_flow as flow
from app import instant, tool_testing, tool_runtime, tool_history, skill_files, web_login
from app.runner_controller import Controller,command,IMAGE
from app.store import digest
from app.tool_controller import Pool
from test_gateway import KEY,server
from test_tool_development import context
from test_extension_deploy import approve_install

# Use the installed model client in its normal non-root sandbox. Only synthetic JSON enters stdin.
CLIENT="""
import asyncio,json,sys
from types import SimpleNamespace
from app.backend import Codex
from app.instant import auxiliary
async def main():
    prompt=json.load(sys.stdin)
    model=Codex()
    try:
        name=await model.model("codex")
    finally:
        await model.stop()
    answer=await auxiliary(SimpleNamespace(codex=model),{"model":name,"backend":"codex","reasoning_effort":"medium"},
                           prompt["text"],instructions=prompt["instructions"])
    print(json.dumps(answer))
asyncio.run(main())
"""

async def marui(service,turn,text,*,instructions):
    proc=await asyncio.create_subprocess_exec("docker","exec","-i","llm-gateway-gateway-1","python","-B","-c",CLIENT,
        stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
    try:
        async with asyncio.timeout(220):
            out,err=await proc.communicate(json.dumps({"text":text,"instructions":instructions}).encode())
        if proc.returncode:
            print("Model invocation failed",err.decode(errors="replace").splitlines()[-1].split(":")[0][:80])
            raise RuntimeError("model_unavailable")
        answer=json.loads(out)
        print("Marui generated",len(answer),"characters",flush=True)
        if instructions.startswith("Develop one SDK"):
            from app.extension_runtime import parse
            try:
                parse(answer)
            except ValueError as exc:
                print("Validation",type(exc).__name__,str(exc).splitlines()[0][:72],flush=True)
        return answer
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


@pytest.mark.asyncio
async def test_marui_synthetic_request(server,monkeypatch,tmp_path):
    ask="Tapo C211 도구를 합성 데이터로 개발해줘. 상태 조회, 방향 제어, 사진 캡처, 실시간 영상의 모의 결과를 구분해. 실제 기기·영상·네트워크 연결 없이 모의 시험임을 표시해."
    await exercise(server,monkeypatch,tmp_path,ask)


@pytest.mark.asyncio
async def test_sdk_numeric_roundtrip(server,monkeypatch,tmp_path):
    ask=("합성 시계열을 무손실 교환할 때 쓸 범용 정수 델타 변환 SDK와 도구를 만들어줘. "
         "정수 배열의 차분 인코딩, 역변환, 누적합, 인접 차이를 한 가지 공통 규격으로 처리해. "
         "각 연산에 합성 예제 하나씩 포함하고 외부 연결과 패키지는 사용하지 마.")
    await exercise(server,monkeypatch,tmp_path,ask)


async def exercise(server,monkeypatch,tmp_path,ask):
    db=server.gateway.db
    root=tmp_path/"pool"
    root.mkdir()
    ctl=Controller(root,"demo"+uuid.uuid4().hex[:8])
    ctl.allowed={digest("first")}
    pool=Pool(ctl,command,IMAGE)
    app=web.Application()
    pool.register(app)
    controller=web.AppRunner(app)
    await controller.setup()
    op=None
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        sock=folder+"/demo.sock"
        await web.UnixSite(controller,sock).start()
        runtime=tool_runtime.Runtime(db,sock)
        runtime.gateway=server.gateway
        monkeypatch.setattr(db,"tool_runtime",runtime)
        await runtime.start()
        try:
            monkeypatch.setattr(instant,"auxiliary",marui)
            dev=await context(server,"general")
            proposal=json.loads(await marui(server.gateway,{},ask,instructions=(
                "Marui, propose a missing vendor-neutral SDK for this synthetic tool. Return JSON only with name "
                "(lowercase Python identifier), capability (gateway.lowercase_name), reason (5-350 printable chars). "
                "State the four operations in the reason and require one example per operation. Require simulation only, no actual device, transport or credentials. "
                "Use public mock inputs only. Do not write implementation yet.")))
            op=proposal["capability"]
            assert op not in deploy.caps.SDK
            ticket=await dev.handle(dict(proposal,action="request_capability"))
            rid=ticket["id"]
            async with db.tx():
                await db.run("UPDATE turns SET status='completed' WHERE turn_id='turn_demo'")
            action=await server.post(deploy.caps.PATH,headers=KEY,json=dict(request_id=rid,revision=1,action="develop"))
            assert action.is_success
            await agent.develop(server.gateway,rid)
            row=await flow.get(db,rid)
            print("Synthetic SDK result",row["state"],row["detail"],row["repairs"],flush=True)
            if row["state"]!="review":
                print((await db.one("SELECT failure FROM extension_drafts WHERE request_id=?",(rid,)))["failure"])
            assert row["state"]=="review"
            await web_login.set_password(db,"synthetic-only")
            result=await server.post(deploy.caps.PATH,headers=dict(KEY,origin="https://test"),json=dict(
                action="deploy",request_id=rid,release=row["release"],revision=row["revision"],password="synthetic-only"))
            assert result.is_success
            await deploy.deploy(server.gateway,rid)
            assert (await flow.get(db,rid))["state"]=="resuming"
            await approve_install(server,rid,"install",timeout=260)
            async with db.lock:
                receipt=await db.one("SELECT * FROM tool_extension_installs WHERE request_id=?",(rid,))
                script=tool_history.target("first",await skill_files.load(db,"first"),receipt["tool_id"])
            assert deploy.caps.ADAPTERS[op]["transport"]=="none"
            manifest=json.loads((await db.one("SELECT manifest FROM extension_releases WHERE digest=?",(row["release"],)))["manifest"])
            assert len(manifest["candidate"]["tests"])>=4
            for test in [{"input":case["arguments"],"expected":case["expected"]} for case in manifest["candidate"]["tests"]]:
                payload=tool_runtime.job_payload({"bridge":True},script,test["input"])
                print("checking",list(test["input"]),flush=True)
                actual=await tool_testing.isolated(runtime,"first",payload,script.entry.get("wheels",[]))
                assert actual==test["expected"],"Installed SDK output differs from tool expectations"
                print("simulated",json.dumps(test["input"],ensure_ascii=False)[:150],"result fields",sorted(actual),flush=True)
            print("Marui SDK and tool tested",op,"test-only release",row["release"],flush=True)
        finally:
            if op and op in deploy.caps.ADAPTERS:
                deploy.unpublish(op)
            await runtime.close()
            await controller.cleanup()
