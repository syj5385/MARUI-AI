"""Drive the current job protocol with the existing local, synthetic ledger worker."""
import asyncio
import json
import sys
import time
from pathlib import Path

from app import tool_controller, tool_runtime


def ledger_controller(monkeypatch):
    # The old ssh_process fixture still serves inline cards. Registered scripts now use
    # the queued controller. Keep real runtime authorization, version and bridge checks.
    jobs={}
    original_start=tool_runtime.Runtime.start
    original_close=tool_runtime.Runtime.close

    async def start(runtime):
        assert runtime.socket is None
        runtime.socket=str(runtime.db.path/"test-controller.sock")
        await original_start(runtime)

    async def close(runtime):
        await original_close(runtime)
        for state in jobs.values():
            process=state.get("process")
            if process and process.returncode is None:
                process.kill()
                await process.wait()

    async def api(runtime,method,path,body=None):
        if path=="/jobs":
            return {"pending":[]}
        parts=path.split("/")
        jid=parts[2]
        if method=="PUT":
            # Like the controller, consume the network profile before validating the base spec.
            spec = dict(body)
            assert spec.pop("network", False) in (False, "direct")
            tool_controller.validate(spec)
            jobs.setdefault(jid,{"status":"ready","sequence":0,"spec":body})
        state=jobs[jid]
        if path.endswith("/send"):
            assert body["sequence"]==state["sequence"]
            payload=body["value"]
            if not state["sequence"]:
                assert tool_controller.checksum(tool_controller.canonical(payload))==state["spec"]["payload_hash"]
                state["process"]=await asyncio.create_subprocess_exec(
                    sys.executable,"-I","-B","-u",str(Path(tool_controller.__file__).with_name("runner_skill_worker.py")),
                    stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
                state["started"]=time.time()
            proc=state["process"]
            proc.stdin.write(tool_controller.canonical(payload)+b"\n")
            await proc.stdin.drain()
            frame=json.loads(await asyncio.wait_for(proc.stdout.readline(),10))
            if "result" in frame:
                state.update(status="completed",data=frame["result"],operation=None)
                assert await proc.wait()==0
            else:
                state.update(status="running",sequence=state["sequence"]+1,operation=frame)
        elif path.endswith("/cancel"):
            state.update(status="cancelled")
        return {k:v for k,v in state.items() if k not in ("process","spec")}

    monkeypatch.setattr(tool_runtime.Runtime,"api",api)
    monkeypatch.setattr(tool_runtime.Runtime,"start",start)
    monkeypatch.setattr(tool_runtime.Runtime,"close",close)
