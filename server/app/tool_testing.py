"""Run synthetic cases via the same bounded Docker slots as production calls."""
import asyncio
import json
import time
import uuid
from contextlib import suppress

import aiohttp

from . import tool_capabilities, tool_assertions
from . import tool_history, tool_schema
from .store import digest
from .sheets_mcp_client import SheetsMcpError
from .tool_controller import canonical, checksum, FINISHED

EXCEPTION_KINDS = ("KeyError","TypeError","ValueError","IndexError","AttributeError","ImportError",
                   "PermissionError","OperationError","AssertionError","Exception")

# This code runs inside the disposable container only. There is no live SDK bridge.
HARNESS = """
def run(case):
    import json
    scope = {"__name__":"skill", "OperationError":OperationError}
    for file in case["files"]:
        scope["__file__"]=file["path"]
        exec(compile(file["source"],file["path"],"exec"),scope)
    steps, tracked, cursor, failure = [], set(), 0, None
    trace, ops, fields = [], set(), set()
    def mock(name,/,**kwargs):
        nonlocal cursor, failure
        if name=="gateway.secret" and kwargs.get("field") in case.get("fields",[]):
            fields.add(kwargs["field"])
            return {"value":"synthetic-fixture"}
        if name not in case["permissions"]:
            raise PermissionError()
        if name in tracked:
            step = steps[cursor] if cursor < len(steps) else None
            if not step or step["operation"] != name:
                failure = "order"
            elif any(k not in kwargs or json.dumps(kwargs[k],sort_keys=True)!=json.dumps(v,sort_keys=True)
                     for k,v in step.get("arguments",{}).items()):
                failure = "arguments"
            if failure:
                raise OperationError("mock_step_mismatch")
            cursor += 1
            ops.add(name)
            return step["result"]
        if name not in case["mocks"]:
            raise OperationError("mock_unavailable")
        ops.add(name)
        return case["mocks"][name]
    def invoke(arg):
        if case["permissions"]:
            return scope["run"]({"entry":case["name"],"arguments":arg}, mock)
        return scope["run"](arg)
    values = []
    for i,arg in enumerate(case["inputs"]):
        steps = case["steps"][i] if "steps" in case else []
        tracked, cursor, failure = {s["operation"] for s in steps}, 0, None
        try:
            value = invoke(arg)
        except Exception as error:
            if not failure:
                # Never serialize the exception message, traceback or its arguments.
                kinds = (KeyError, TypeError, ValueError, IndexError, AttributeError,
                         ImportError, PermissionError, OperationError, AssertionError)
                kind = next((k.__name__ for k in kinds if isinstance(error,k)), "Exception")
                return {"case_failure":i,"issue":"exception","kind":kind}
        if failure or cursor != len(steps):
            return {"case_failure":i,"issue":failure or "unused","step":cursor}
        values.append(value)
        trace.append({"operations":sorted(ops),"fields":sorted(fields)})
        ops.clear()
        fields.clear()
    tracked = set()
    try:
        bad = invoke(None)
        if not isinstance(bad,dict):
            return {"error":"invalid_response"}
    except (KeyError, TypeError, ValueError, AttributeError, OperationError, IndexError):
        pass
    return {"values":values,"trace":trace}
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


MAX_TESTS = 10
MAX_TEST_BYTES = 8192
TEST_LIMIT_GUIDE = (
    f"Use 1-{MAX_TESTS} tests per tool. The entire tests array must fit {MAX_TEST_BYTES} bytes "
    "of compact JSON with non-ASCII escaped. Plan representative success, boundary and rejection "
    "cases within both limits. Remove redundancy without weakening coverage."
)


def check_test_limits(tests):
    """Reject oversized suites without sending their contents to a repair model."""
    if not isinstance(tests, list):
        return
    count, size = len(tests), len(canonical(tests))
    if count <= MAX_TESTS and size <= MAX_TEST_BYTES:
        return
    too_many = count > MAX_TESTS
    exc = SheetsMcpError("invalid_tool_tests")
    exc.detail = {
        "stage": "test_limits", "path": "tests", "executed": False, "auto_repair": False,
        "reason": "too_many_tests" if too_many else "tests_too_large",
        "actual": count if too_many else size, "maximum": MAX_TESTS if too_many else MAX_TEST_BYTES,
        "unit": "cases" if too_many else "bytes",
        "count": count, "bytes": size, "max_count": MAX_TESTS, "max_bytes": MAX_TEST_BYTES,
    }
    raise exc


def cases(entry):
    tests=entry.get("tests")
    if tests is None:
        tests=[{"input":sample(entry["input_schema"])}]
    check_test_limits(tests)
    if not isinstance(tests,list) or not tests:
        raise SheetsMcpError("invalid_tool_tests")
    from .secret_contract import mismatch
    for i,case in enumerate(tests):
        if isinstance(case,dict):
            tool_assertions.validate(case,entry,i)
            for key in ("input","expected"):
                if key=="expected" and key not in case and not entry.get("secret_fields"):
                    continue
                schema=entry.get("input_schema" if key=="input" else "output_schema",{})
                if not isinstance(case.get(key),dict) or not tool_schema.matches(case[key],schema):
                    exc=SheetsMcpError("test_example_required")
                    exc.detail=mismatch(case.get(key),schema,f"tests[{i}].{key}")
                    raise exc
        if (not isinstance(case,dict) or set(case)-{"input","expected","assertions","steps"} or not isinstance(case.get("input"),dict)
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


def options(script):
    return {**({"javascript":True} if script.entry["path"].endswith(".js") else {}),
            **({"packages":script.entry["packages"]} if script.entry.get("packages") else {})}


async def isolated(runtime, owner, payload, wheels, timeout=15, probe=None,guard=None, **opts):
    """No caller-supplied environment, credentials, network, or real operations."""
    if not runtime.loop or runtime.loop.done():
        raise SheetsMcpError("isolation_unavailable")
    path="/jobs/"+uuid.uuid4().hex
    spec={"scope":digest(owner),"timeout":timeout,"payload_hash":checksum(canonical(payload)),"wheels":wheels,**opts}
    if probe:
        spec["network"]="direct"
    sequence=0
    sent = done = False
    try:
        async with asyncio.timeout(120):
            if hasattr(runtime,"admit"):
                await runtime.admit(path,spec,**({"guard":guard} if guard else {}))
            else:
                while (await runtime.api("PUT",path,spec))["status"]=="busy":
                    await asyncio.sleep(.5)
            while True:
                state=await runtime.api("GET",path)
                status=state["status"]
                if status=="missing":
                    raise SheetsMcpError("isolation_unavailable")
                if probe:
                    await guard()
                    if state.get("operation") and state["sequence"]==sequence+1:
                        operation=state["operation"]
                        sequence+=1
                        value=await probe(operation["operation"],operation["arguments"])
                        if operation["operation"] == "gateway.runtime" and isinstance(value,dict) and "memory_mib" in value:
                            value["memory_mib"] = state.get("memory_mib", 256)
                        await runtime.api("POST",path+"/send",{"sequence":sequence,"value":{"ok":True,"value":value}})
                if status=="ready" and not sent:
                    await runtime.api("POST",path+"/send",{"sequence":0,"value":payload})
                    sent=True
                if status in FINISHED:
                    done=True
                    result=state.get("data") or {}
                    if status!="completed":
                        reason=result.get("error")
                        if reason in ("package_not_approved","package_environment_missing","environment_budget","output_limit"):
                            raise SheetsMcpError(reason)
                        exc=SheetsMcpError("tool_test_failed" if status=="failed" else "test_interrupted")
                        exc.detail={"reason":"isolated_job_failed" if status=="failed" else "test_interrupted"}
                        raise exc
                    return result
                await asyncio.sleep(.15)
    except (aiohttp.ClientError,TimeoutError,OSError) as exc:
        raise SheetsMcpError("isolation_unavailable") from exc
    finally:
        with suppress(aiohttp.ClientError,TimeoutError,OSError):
            await runtime.api("POST",path+("/ack" if done else "/cancel"))


def sources(script):
    return [{"path":p,"source":script.files[p]} for p in tool_history.sources(script.entry)]


async def verify(runtime, owner, script, *, probe=None):
    entry=script.entry
    tests=verification_cases(entry)
    # A generated SDK probe supplements the entire declared suite and is never stored.
    if probe is not None:
        if not isinstance(probe,dict) or not tool_schema.matches(probe,entry["input_schema"]):
            raise SheetsMcpError("test_example_required")
        tests=[*tests,{"input":probe}]
    synthetic={"fields":[f["id"] for f in entry.get("secret_fields",[])],"files":sources(script),"permissions":entry.get("operations",[]),"name":script.name,
               "mocks":entry.get("mocks",{}),"inputs":[test["input"] for test in tests]}
    if any("steps" in t for t in tests):
        synthetic["steps"]=[t.get("steps",[]) for t in tests]
    payload={"bridge":False,"files":[{"path":"test.py","source":HARNESS}],"input":synthetic}
    if entry["path"].endswith(".js"):
        payload={"synthetic":synthetic}
    result=await isolated(runtime,owner,payload,entry.get("wheels",[]),**options(script))
    case=result.get("case_failure")
    if type(case) is int and 0 <= case < len(tests):
        issue=result.get("issue")
        exc=SheetsMcpError("tool_test_failed")
        exc.detail={"path":f"tests[{case}]","reason":"case_exception"}
        kind=result.get("kind")
        if kind in EXCEPTION_KINDS:
            exc.detail["exception"]=kind
        step=result.get("step")
        if issue in ("order","arguments","unused") and type(step) is int and 0 <= step <= 32:
            exc.detail.update(reason="mock_step_"+issue,step=step)
        raise exc
    values=result.get("values")
    if not isinstance(values,list) or len(values)!=len(tests):
        exc=SheetsMcpError("tool_test_failed")
        exc.detail={"reason":"invalid_test_result"}
        raise exc
    failures=[]
    for i,(test,value) in enumerate(zip(tests,values)):
        diff=[]
        if isinstance(value,dict) and "error" in value:
            reason="reserved_output_error"
        elif not isinstance(value,dict) or not tool_schema.matches(value,entry.get("output_schema",{})):
            reason="output_schema_mismatch"
        else:
            diff=tool_assertions.differences(test,value)
            if not diff:
                continue
            reason="assertion_mismatch" if "assertions" in test else "expected_mismatch"
        detail={"path":f"tests[{i}]","reason":reason}
        if diff and not entry.get("secret_fields"):
            detail["differences"]=diff
        failures.append(detail)
    if failures:
        exc=SheetsMcpError("tool_test_failed")
        exc.detail=failures[0]
        if len(failures)>1:
            exc.detail["also_failed"]=[{"path":f["path"],"reason":f["reason"]} for f in failures[1:]]
        raise exc
    from .skill_outcomes import coverage
    return coverage(entry, tests, values, result.get("trace"))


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
