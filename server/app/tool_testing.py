"""Run synthetic cases via the same bounded Docker slots as production calls."""
import asyncio
import json
import time
import uuid
from contextlib import suppress

import aiohttp

from . import tool_capabilities
from . import tool_history, tool_schema
from .store import digest
from .sheets_mcp_client import SheetsMcpError
from .tool_controller import canonical, checksum, FINISHED

# This code runs inside the disposable container only. There is no live SDK bridge.
HARNESS = """
def run(case):
    scope = {"__name__":"skill", "OperationError":OperationError}
    for file in case["files"]:
        scope["__file__"]=file["path"]
        exec(compile(file["source"],file["path"],"exec"),scope)
    def mock(name,/,**kwargs):
        if name=="gateway.secret" and kwargs.get("field") in case.get("fields",[]):
            return {"value":"synthetic-fixture"}
        if name not in case["permissions"]:
            raise PermissionError()
        if name not in case["mocks"]:
            raise OperationError("mock_unavailable")
        return case["mocks"][name]
    def invoke(arg):
        if case["permissions"]:
            return scope["run"]({"entry":case["name"],"arguments":arg}, mock)
        return scope["run"](arg)
    values = [invoke(arg) for arg in case["inputs"]]
    try:
        bad = invoke(None)
        if not isinstance(bad,dict):
            return {"error":"invalid_response"}
    except (KeyError, TypeError, ValueError, AttributeError, OperationError, IndexError):
        pass
    return {"values":values}
"""


def sample(schema, depth=0):
    if depth>10:
        raise SheetsMcpError("test_example_required")
    for field in ("const","default"):
        if field in schema:
            return schema[field]
    for field in ("enum","examples"):
        if isinstance(schema.get(field),list) and schema[field]:
            return schema[field][0]
    for field in ("anyOf","oneOf"):
        if schema.get(field):
            return sample(schema[field][0],depth+1)
    kind=schema.get("type")
    if isinstance(kind,list):
        kind=kind[0]
    if kind=="object" or "properties" in schema:
        return {k:sample(v,depth+1) for k,v in schema.get("properties",{}).items() if k in schema.get("required",[])}
    if kind=="array":
        return [sample(schema.get("items",{}),depth+1) for _ in range(min(schema.get("minItems",0),1))]
    if kind in ("integer","number"):
        return schema.get("minimum",min(1,schema.get("maximum",1)))
    if kind=="boolean":
        return False
    if kind=="null":
        return None
    return "x"*min(128,max(1,schema.get("minLength",1)))


def cases(entry):
    tests=entry.get("tests")
    if tests is None:
        tests=[{"input":sample(entry["input_schema"])}]
    if not isinstance(tests,list) or not 1<=len(tests)<=10 or len(canonical(tests))>8192:
        raise SheetsMcpError("invalid_tool_tests")
    from .secret_contract import mismatch
    for i,case in enumerate(tests):
        if isinstance(case,dict):
            for key in ("input","expected"):
                if key=="expected" and key not in case and not entry.get("secret_fields"):
                    continue
                schema=entry.get("input_schema" if key=="input" else "output_schema",{})
                if not isinstance(case.get(key),dict) or not tool_schema.matches(case[key],schema):
                    exc=SheetsMcpError("test_example_required")
                    exc.detail=mismatch(case.get(key),schema,f"tests[{i}].{key}")
                    raise exc
        if (not isinstance(case,dict) or set(case)-{"input","expected"} or not isinstance(case.get("input"),dict)
                or not tool_schema.matches(case["input"],entry["input_schema"])
                or ("expected" in case and (not isinstance(case["expected"],dict)
                    or not tool_schema.matches(case["expected"],entry.get("output_schema",{}))))):
            raise SheetsMcpError("test_example_required")
    mocks=entry.get("mocks",{})
    if not isinstance(mocks,dict) or not set(mocks)<=set(entry.get("operations",[])):
        raise SheetsMcpError("invalid_tool_tests")
    return tests


def verification_cases(entry):
    """Keep previously saved manifests visible while rejecting impossible test results before execution."""
    tests=cases(entry)
    # The controller treats any top-level error as a failed job, even if expected.
    reserved=[f"tests[{i}].expected.error" for i,test in enumerate(tests)
              if isinstance(test,dict) and isinstance(test.get("expected"),dict) and "error" in test["expected"]]
    if "error" in entry.get("output_schema",{}).get("required",[]):
        reserved.append("output_schema.required")
    if reserved:
        exc=SheetsMcpError("reserved_output_error")
        exc.detail={"paths":reserved,"hint":"Top-level error signals job failure. For expected negative cases use ok=false and a safe reason code in source, output_schema and expected. Keep the negative tests."}
        raise exc
    return tests


async def isolated(runtime, owner, payload, wheels, timeout=15):
    """No caller-supplied environment, credentials, network, or real operations."""
    if not runtime.loop or runtime.loop.done():
        raise SheetsMcpError("isolation_unavailable")
    path="/jobs/"+uuid.uuid4().hex
    spec={"scope":digest(owner),"timeout":timeout,"payload_hash":checksum(canonical(payload)),"wheels":wheels}
    sent = done = False
    try:
        async with asyncio.timeout(120):
            if hasattr(runtime,"admit"):
                await runtime.admit(path,spec)
            else:
                while (await runtime.api("PUT",path,spec))["status"]=="busy":
                    await asyncio.sleep(.5)
            while True:
                state=await runtime.api("GET",path)
                status=state["status"]
                if status=="missing":
                    raise SheetsMcpError("isolation_unavailable")
                if status=="ready" and not sent:
                    await runtime.api("POST",path+"/send",{"sequence":0,"value":payload})
                    sent=True
                if status in FINISHED:
                    done=True
                    result=state.get("data") or {}
                    if status!="completed":
                        reason=result.get("error")
                        if reason in ("package_not_approved","environment_budget","output_limit"):
                            raise SheetsMcpError(reason)
                        raise SheetsMcpError("tool_test_failed" if status=="failed" else "test_interrupted")
                    return result
                await asyncio.sleep(.15)
    except (aiohttp.ClientError,TimeoutError,OSError) as exc:
        raise SheetsMcpError("isolation_unavailable") from exc
    finally:
        with suppress(aiohttp.ClientError,TimeoutError,OSError):
            await runtime.api("POST",path+("/ack" if done else "/cancel"))


def sources(script):
    return [{"path":p,"source":script.files[p]} for p in tool_history.sources(script.entry)]


async def verify(runtime, owner, script):
    entry=script.entry
    tests=verification_cases(entry)
    synthetic={"fields":[f["id"] for f in entry.get("secret_fields",[])],"files":sources(script),"permissions":entry.get("operations",[]),"name":script.name,
               "mocks":entry.get("mocks",{}),"inputs":[test["input"] for test in tests]}
    payload={"bridge":False,"files":[{"path":"test.py","source":HARNESS}],"input":synthetic}
    result=await isolated(runtime,owner,payload,entry.get("wheels",[]))
    values=result.get("values")
    if not isinstance(values,list) or len(values)!=len(tests):
        raise SheetsMcpError("tool_test_failed")
    for i,(test,value) in enumerate(zip(tests,values)):
        if isinstance(value,dict) and "error" in value:
            reason="reserved_output_error"
        elif not isinstance(value,dict) or not tool_schema.matches(value,entry.get("output_schema",{})):
            reason="output_schema_mismatch"
        elif "expected" in test and canonical(test["expected"])!=canonical(value):
            reason="expected_mismatch"
        else:
            continue
        exc=SheetsMcpError("tool_test_failed")
        exc.detail={"path":f"tests[{i}]","reason":reason}
        raise exc


async def mark(db,owner,item,origin,status,error=None):
    await db.run("""INSERT INTO tool_checks VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(owner_id,tool_id,version) DO UPDATE SET origin=excluded.origin,
        status=excluded.status,error=excluded.error,updated=excluded.updated""",
        (owner,item.tool_id,item.version,origin,status,error,time.time()))


async def pending(db,owner,before,after):
    old={s.tool_id:s.version for s in tool_history.scripts(owner,before)}
    for item in tool_history.scripts(owner,after):
        if old.get(item.tool_id)!=item.version:
            await mark(db,owner,item,"user","pending")


async def first_use(runtime,owner,item):
    if tool_capabilities.missing(item.entry.get("operations",[])):
        raise SheetsMcpError("gateway_capability_pending")
    key=(owner,item.tool_id,item.version)
    async with runtime.test_locks.setdefault(key,asyncio.Lock()):
        db=runtime.db
        token=uuid.uuid4().hex
        while True:
            async with db.tx():
                row=await db.one("SELECT * FROM tool_checks WHERE owner_id=? AND tool_id=? AND version=?",key)
                if not row or row["status"]=="verified":
                    return
                if row["status"]=="failed":
                    raise SheetsMcpError(row["error"])
                now=time.time()
                await db.run("DELETE FROM tool_check_leases WHERE expires<=?",(now,))
                await db.run("INSERT OR IGNORE INTO tool_check_leases VALUES(?,?,?,?,?)",(*key,token,now+150))
                if await db.one("SELECT 1 FROM tool_check_leases WHERE token=?",(token,)):
                    break
            await asyncio.sleep(.2)
        status,error=None,None
        try:
            await verify(runtime,owner,item)
            status="verified"
        except SheetsMcpError as exc:
            if exc.code in {"invalid_tool_tests","tool_test_failed","test_example_required","reserved_output_error"}:
                status,error="failed",exc.code
            raise
        finally:
            async with db.tx():
                if not await db.one("SELECT 1 FROM tool_check_leases WHERE token=? AND expires>?",(token,time.time())):
                    raise SheetsMcpError("test_interrupted")
                await db.run("DELETE FROM tool_check_leases WHERE token=?",(token,))
                if status:
                    await db.run("""UPDATE tool_checks SET status=?, error=?, updated=?
                        WHERE owner_id=? AND tool_id=? AND version=? AND status='pending'""",
                        (status,error,time.time(),*key))


async def adapter_examples(runtime,owner,item,op,adapter):
    """Exercise the installed entry point with every SDK fixture before offering installation."""
    from .tool_runtime import job_payload
    for index,example in enumerate(adapter["tests"]):
        args=example["arguments"]
        if not tool_schema.matches(args,item.entry["input_schema"]):
            return index,"input_schema"
        payload=job_payload({"bridge":True},item,args)
        # Reject hard-coded results, dropped arguments, direct HTTP and repeated SDK calls.
        payload["files"].append({"path":"_check.py","source":"""
_checked_run=run
def run(job,operation):
    import json
    calls=[]
    only=job.pop("only")
    expected=json.dumps(job["arguments"],sort_keys=True)
    def checked(name,/,**kwargs):
        if name!=only or json.dumps(kwargs,sort_keys=True)!=expected or calls:
            raise ValueError()
        calls.append(True)
        return operation(name,**kwargs)
    value=_checked_run(job,checked)
    if not calls:
        raise ValueError()
    return value
"""})
        payload["input"]["only"]=op
        # Inject synthetic responses into a private copy only. No real transport or token.
        if adapter["transport"]=="direct":
            original=payload["sdk"][op]
            local=original["source"]+"\n_implementation=adapt\n"
            local+="def adapt(arguments,exchange):\n    def fixture(request):\n"
            local+="        if request!="+repr(example["request"])+": raise ValueError()\n"
            local+="        return "+repr(example["response"])+"\n    return _implementation(arguments,fixture)\n"
            payload["sdk"][op]=dict(original,source=local,transport="none")
        try:
            observed=await isolated(runtime,owner,payload,item.entry.get("wheels",[]))
        except SheetsMcpError as exc:
            if exc.code!="tool_test_failed":
                raise
            return index,"execution"
        if not tool_schema.matches(observed,item.entry["output_schema"]):
            return index,"output_schema"
        if canonical(observed)!=canonical(example["expected"]):
            return index,"output"
    return None
