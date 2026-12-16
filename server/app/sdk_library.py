"""Public contracts, private per-key activation, and operator-controlled release lifecycle."""
import json
from . import tool_capabilities as caps, skill_files, tool_history
from .backend import BackendError
from .sheets_mcp_client import SheetsMcpError
from .tool_controller import SHA

PATH="/v1/tool-library/sdk"


async def dependencies(db,owner):
    result={}
    for script in tool_history.scripts(owner,(await skill_files.load(db,owner))["skills"]):
        for op in script.entry.get("operations",[]):
            result.setdefault(op,[]).append(script.name)
    for row in await db.all("SELECT skill FROM session_tools t JOIN sessions s USING(session_id) WHERE s.owner_id=?",(owner,)):
        for script in tool_history.scripts(owner,[json.loads(row["skill"])]):
            for op in script.entry.get("operations",[]):
                result.setdefault(op,[]).append(script.name)
    return result


async def grants(db,owner):
    return {r["digest"] for r in await db.all("SELECT digest FROM sdk_access WHERE owner_id=?",(owner,))}


async def check(db,owner,operations):
    shared=set(operations).intersection(caps.ADAPTERS)
    if shared:
        allowed=await grants(db,owner)
        if any(caps.ADAPTERS[op]["release"] not in allowed for op in shared):
            raise SheetsMcpError("sdk_access_required")


async def catalog(db,owner):
    linked=await dependencies(db,owner)
    allowed=await grants(db,owner)
    items=[dict(name=k,contract=v,kind="builtin",references=linked.get(k,[]))
           for k,v in sorted(caps.SDK.items()) if k not in caps.ADAPTERS]
    for row in await db.all("""SELECT d.digest,d.state,d.updated,r.manifest FROM extension_deployments d
            JOIN extension_releases r ON r.digest=d.digest WHERE d.state IN ('deployed','inactive')
            ORDER BY d.updated DESC"""):
        data=json.loads(row.pop("manifest"))
        name=data["capability"]
        items.append(dict(row,name=name,contract=data["candidate"]["contract"],kind="extension",
                          transport=data["candidate"]["transport"],references=linked.get(name,[]),
                          enabled=row["digest"] in allowed,packages=data["candidate"].get("wheels",[])))
    return items


async def access(db,owner,release,enabled):
    if not SHA.fullmatch(release) or not await db.one(
            "SELECT 1 FROM extension_deployments WHERE digest=? AND state='deployed'",(release,)):
        raise BackendError("sdk_version_changed",409)
    if enabled:
        await db.run("INSERT OR IGNORE INTO sdk_access VALUES(?,?)",(owner,release))
    else:
        await db.run("DELETE FROM sdk_access WHERE owner_id=? AND digest=?",(owner,release))


async def toggle(db,release,enable):
    """Called in a write transaction by console admin. Never delete a referenced release."""
    from . import extension_deploy as deploy, extension_runtime
    row=await db.one("""SELECT manifest,state FROM extension_releases r JOIN extension_deployments d USING(digest)
                        WHERE digest=?""",(release,))
    if not row or row["state"]!=("inactive" if enable else "deployed") or await deploy.busy(db):
        raise BackendError("sdk_busy_or_changed",409)
    manifest=json.loads(row["manifest"])
    name=manifest["capability"]
    previous=caps.ADAPTERS.get(name,{}).get("release")
    if enable:
        if (name in caps.SDK and not previous) or manifest["base"]["sources"]!=extension_runtime.snapshot():
            raise BackendError("sdk_revalidation_required",409)
    else:
        if caps.ADAPTERS.get(name,{}).get("release")!=release:
            raise BackendError("sdk_version_changed",409)
    if previous:
        for client in await db.all("SELECT owner_id FROM clients"):
            if name in await dependencies(db,client["owner_id"]):
                raise BackendError("sdk_in_use",409)
        if await db.one("""SELECT 1 FROM extension_workflows WHERE release=? AND state='resuming'""",(previous,)):
            raise BackendError("sdk_in_use",409)
    if enable and previous:
        old=await db.one("SELECT request_id FROM extension_deployments WHERE digest=? AND state='deployed'",(previous,))
        if not old:
            raise BackendError("sdk_version_changed",409)
        reply=await db.tool_runtime.api("POST","/sdk/"+release+"/switch",{"previous":previous})
    else:
        reply=await db.tool_runtime.api("POST","/sdk/"+release+("/enable" if enable else "/disable"))
    if reply.get("status")!=("active" if enable else "inactive"):
        raise BackendError("sdk_switch_failed",409)
    if enable:
        if previous:
            await deploy.journal(db,old["request_id"],previous,"inactive")
            deploy.unpublish(name)
        deploy.publish(release,manifest)
    else:
        deploy.unpublish(name)
    await deploy.journal(db,manifest["request"],release,"deployed" if enable else "inactive")
