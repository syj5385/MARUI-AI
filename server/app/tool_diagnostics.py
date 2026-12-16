"""Owner-scoped diagnostic runs. No live service callbacks, repairs or activation changes."""
import asyncio
import time
from pydantic import BaseModel, ConfigDict, Field, model_validator
from . import key_runner, skill_files, tool_capabilities, tool_history, tool_library, tool_policy, tool_testing
from .sheets_mcp_client import SheetsMcpError
from .store import uid

PATH = "/v1/tool-library/diagnostics"


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tool_id: str | None = Field(None, min_length=1, max_length=180)
    version: str | None = Field(None, pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def pair(self):
        if (self.tool_id is None) != (self.version is None):
            raise ValueError("both ID and version required")
        return self


async def status(db, owner):
    rows = await db.all("""SELECT tool_id,version,run_id,status,reason,checked FROM tool_diagnostics
        WHERE owner_id=? ORDER BY tool_id""", (owner,))
    return {"running":owner in db.diagnostic_tasks, "items":rows}


async def inspect_tool(db, owner, tool):
    tid, name = tool["id"], tool["name"]
    async with db.lock:
        c = await db.one("""SELECT runner_enabled,role,general_tool_access,shell_access FROM clients
            WHERE owner_id=? AND enabled""", (owner,))
        if not c:
            return "disabled","key_disabled"
        config = await tool_policy.settings(db,owner)
        channels = ["general","instant"]+["service:"+b["registration_id"] for b in tool["bindings"]]
        if all(tool_policy.mode(config,tid,ch)=="disabled" for ch in channels):
            return "disabled","tool_disabled"
        if tool["kind"]=="mcp":
            return "unchecked","external_not_called"
        if tool["kind"]=="script" or name in {"ubuntu_runner_shell","tool_develop"}:
            if not c["runner_enabled"] or not key_runner.available(db,owner):
                return "blocked","runner_disconnected"
        if tool["kind"]=="native":
            from . import tool_development
            specs = [*tool_library.NATIVE,*tool_library.COMMON_SPECS,tool_development.SPEC]
            spec = next((s for s in specs if s["name"]==name),None)
            if not spec or not spec.get("inputSchema") or tool_history.fingerprint(spec)!=tool["version"]:
                return "failed","invalid_native_spec"
            if name in {"tool_secure_input","tool_develop","general_memory_edit","general_memory_delete"} and not (
                    c["role"]=="operator" or c["general_tool_access"]):
                return "blocked","permission_required"
            if name in {"tool_secure_input","tool_develop"} and not config["enabled"]:
                return "disabled","tool_disabled"
            if name=="tool_secure_input" and not await db.one(
                    "SELECT 1 FROM secure_targets WHERE owner_id=?",(owner,)):
                return "blocked","secure_target_unavailable"
            if name=="tool_develop" and not db.tool_runtime.loop:
                return "blocked","isolation_unavailable"
            return "declared","native_contract_only"
        catalog = await skill_files.load(db,owner)
        item = tool_history.target(owner,catalog,tid)
        if not item or item.version!=tool["version"]:
            return "unchecked","tool_version_changed"
        ops = item.entry.get("operations",[])
        if tool_capabilities.missing(ops):
            return "blocked","gateway_capability_pending"
        links = set(tool_policy.rule(config,tid)["links"])
        general = False
        if set(ops)<=tool_capabilities.GENERAL:
            for ch in ("general","instant"):
                if ch in links and tool_policy.mode(config,tid,ch)!="disabled" and await db.one(
                        "SELECT 1 FROM runner_channels WHERE owner_id=? AND channel=? AND connected",(owner,ch)):
                    general = True
        service = any(b["enabled"] and b["runner_configured"] and b["matched"] and
                      tool_policy.mode(config,tid,"service:"+b["registration_id"])!="disabled"
                      for b in tool["bindings"])
        if not general and not service:
            return "blocked","tool_not_linked"
    # Legacy code without a trustworthy test fixture is never exercised against a live account.
    if not item.entry.get("tests") or not set(ops)<=set(item.entry.get("mocks",{})):
        payload={"files":[{"path":"check.py","source":SYNTAX}],"bridge":False,
                 "input":{"files":tool_testing.sources(item)}}
        result=await tool_testing.isolated(db.tool_runtime,owner,payload,item.entry.get("wheels",[]))
        if not result.get("valid"):
            return "failed","invalid_tool_source"
        return "unchecked","test_example_required"
    await tool_testing.verify(db.tool_runtime,owner,item)
    return "passed","synthetic_only"


SYNTAX = """
def run(case):
    for f in case['files']:
        compile(f['source'],f['path'],'exec')
    return {'valid':True}
"""


async def run(db,owner,rid,tools):
    try:
        for tool in tools:
            try:
                state,reason=await inspect_tool(db,owner,tool)
            except SheetsMcpError as exc:
                reason=exc.code
                state="blocked" if reason in {"package_not_approved","environment_budget","isolation_unavailable"} else "failed"
            except Exception:
                state,reason="failed","diagnostic_error"
            async with db.tx():
                await db.run("""UPDATE tool_diagnostics SET status=?,reason=?,checked=?
                    WHERE owner_id=? AND tool_id=? AND version=? AND run_id=?""",
                    (state,reason,time.time(),owner,tool["id"],tool["version"],rid))
    finally:
        try:
            async with db.tx():
                await db.run("""UPDATE tool_diagnostics SET status='unchecked',reason='interrupted'
                    WHERE owner_id=? AND run_id=? AND status='running'""",(owner,rid))
        finally:
            db.diagnostic_tasks.pop(owner,None)


async def start(db,owner,body,*,maintenance=False):
    report=await tool_library.inventory(db,owner)
    if not report:
        raise SheetsMcpError("tool_not_allowed")
    async with db.tx():
        await tool_policy.decorate(db,owner,report)
        tools=[t for t in report["tools"] if body.tool_id is None or
               (body.tool_id,body.version)==(t["id"],t["version"])]
        if maintenance:
            from .tool_optimization import references, settings
            config=report["configuration"]
            refs=await references(db,owner)
            policy,_=await settings(db,owner)
            tools=[t for t in tools if policy.diagnostics and t["id"] not in refs
                   and not tool_policy.rule(config,t["id"])["protected"]]
            if not tools:
                return {"total":0}
        if not tools:
            raise SheetsMcpError("tool_version_changed")
        if owner in db.diagnostic_tasks:
            raise SheetsMcpError("diagnostic_busy")
        rid=uid("diag")
        for t in tools:
            await db.run("INSERT OR REPLACE INTO tool_diagnostics VALUES(?,?,?,?,'running',NULL,NULL)",
                         (owner,t["id"],t["version"],rid))
        # One gateway worker. Reserve this key before yielding the transaction.
        db.diagnostic_tasks[owner]=asyncio.create_task(run(db,owner,rid,tools))
    return {"run_id":rid,"total":len(tools)}

