"""Versioned repairs of a managed service's linked library tools."""
from . import session_tools, skill_files, tool_capabilities, tool_history, tool_management
from . import tool_packages, tool_policy, tool_testing, tool_assertions
from .store import encoded
from .sheets_mcp_client import SheetsMcpError


def target(owner, catalog, config, channel, linked, args):
    item = tool_history.target(owner, catalog, args["tool_id"])
    if (linked is None or not item or item.skill["id"] not in linked
            or tool_policy.mode(config, "gateway.tool_develop", channel) == "disabled"
            or tool_policy.mode(config, item.tool_id, channel) == "disabled"):
        raise SheetsMcpError("tool_not_allowed")
    if item.version != args["version"]:
        raise SheetsMcpError("tool_version_changed")
    return item


async def binding(db, owner, channel, affected, config):
    stamp = await tool_policy.service_stamp(db, owner, channel[8:])
    if not stamp:
        raise SheetsMcpError("tool_binding_changed")
    for script in affected:
        if (tool_policy.rule(config, script.tool_id)["protected"]
                or tool_policy.mode(config, script.tool_id, channel) == "disabled"):
            raise SheetsMcpError("tool_not_allowed")
        await session_tools.check_idle(db, owner, script.tool_id)
    return stamp


async def prepare(flow, args, catalog, config, channel, linked):
    """Under the store lock, change only declared files in a detached catalog."""
    from .tool_development import author, operation_denied, set_packages, source_check
    owner, db = flow.owner, flow.db
    item = target(owner, catalog, config, channel, linked, args)
    options = args.get("arguments", {})
    files = options.get("files", {})
    if (set(args) - {"action","tool_id","version","scope","source","tests","mocks","arguments","packages"}
            or args.get("scope","library") != "library" or set(options) - {"files","regressions","fixture_updates"}
            or not isinstance(files, dict) or not set(files) <= set(item.entry.get("includes", []))):
        raise SheetsMcpError("invalid_candidate")
    edits = dict(files)
    if "source" in args:
        edits[item.entry["path"]] = args["source"]
    edits = {p: code for p, code in edits.items() if item.files[p] != code}
    if not edits and "packages" not in args:
        raise SheetsMcpError("invalid_candidate")
    for path, code in edits.items():
        source_check(code, path)
    original = [s for s in tool_history.scripts(owner, [item.skill])
                if s.name == item.name or edits.keys() & set(tool_history.sources(s.entry))]
    before = await binding(db, owner, channel, original, config)
    origins = {}
    for s in original:
        operations = s.entry.get("operations", [])
        if operations and not flow.bridge:
            raise operation_denied("missing_bridge", "The managed service bridge is unavailable.")
        tool_capabilities.network_mode(operations, service=True)
        if set(operations).intersection(set(tool_capabilities.FILES) | set(tool_capabilities.SQLITE)):
            raise SheetsMcpError("skill_operation_denied")
        origins[s.name] = await author(db, owner, s)
    if "packages" in args:
        set_packages(item, args["packages"])
    for file in item.skill["files"]:
        if file["path"] in edits:
            file["content"] = edits[file["path"]]
    extra = options.get("regressions", {})
    if not isinstance(extra, dict) or not set(extra) <= origins.keys() - {item.name}:
        raise SheetsMcpError("invalid_candidate")
    checks = {**extra, item.name:{k:args[k] for k in ("tests","mocks") if k in args}}
    updates = options.get("fixture_updates", {})
    if not isinstance(updates, dict) or not updates.keys() <= checks.keys() or len(encoded(updates).encode()) > 16384:
        raise SheetsMcpError("invalid_tool_tests")
    # Only synthetic responses on an already affected entry can change. Preserve
    # all inputs, assertions, SDK permissions, package and credential contracts.
    for name, patch in updates.items():
        entry = item.manifest[name]
        if (not isinstance(patch, dict) or not patch or entry.get("secret_fields")
                or not patch.keys() <= entry.get("mocks", {}).keys()
                or patch.keys() & {"gateway.network","gateway.secret"}):
            raise SheetsMcpError("invalid_tool_tests")
        entry["mocks"].update(patch)
    if updates:
        item.skill["tools"] = item.manifest
        db.validate_skill_shape(item.skill)
    affected = {s.name:s for s in tool_history.scripts(owner, [item.skill]) if s.name in origins}
    if affected.keys() != origins.keys():
        raise SheetsMcpError("invalid_candidate")
    for name, spec in checks.items():
        if (not isinstance(spec, dict) or set(spec) - {"tests","mocks"}
                or not isinstance(spec.get("tests"), list) or not spec["tests"]
                or not all(tool_assertions.asserted(t) for t in spec["tests"])
                or not isinstance(spec.get("mocks", {}), dict)):
            raise SheetsMcpError("test_example_required")
        entry = affected[name].entry
        try:
            candidate = {**entry, "tests":spec["tests"],
                         "mocks":{**entry.get("mocks", {}), **spec.get("mocks", {})}}
            if spec.get("mocks", {}).get("gateway.network", {"live":False}) != {"live":False}:
                raise SheetsMcpError("invalid_tool_tests")
            tool_testing.verification_cases(candidate)
        except SheetsMcpError as exc:
            exc.detail = {**(getattr(exc,"detail",None) or {}), "tool":name,
                          "suite":"regression","executed":False}
            raise
    # An automatic correction can replace only one standalone main file.
    retries = config["retries"] if len(item.manifest) == 1 and not item.entry.get("includes") else 0
    return item.name, before, affected, checks, origins, retries, sorted(updates)


async def repair(flow, catalog, stamp, plan):
    from .tool_development import access, publish, validate_candidate
    name, before, affected, checks, origins, retries, updated = plan
    db, owner = flow.db, flow.owner
    await tool_management.library_notice(db, flow.turn, ", ".join(affected))
    reports = {}
    failures = []
    recoveries = {}
    for script in affected.values():
        if failures and (len(failures) >= 8 or script.entry.get("packages")):
            break
        if flow.signal.is_set():
            raise SheetsMcpError("cancelled")
        await tool_packages.install(flow, script)
        spec = checks.get(script.name, {})
        try:
            recovery = await validate_candidate(flow.gateway, flow.turn, script, retries, spec.get("tests"), spec.get("mocks"), reports=reports)
            if recovery:
                recoveries[script.name] = recovery
        except SheetsMcpError as exc:
            exc.detail = {**(getattr(exc,"detail",None) or {}), "tool":script.name, "executed":False}
            if exc.code != "tool_test_failed" or not exc.detail.get("path"):
                raise
            failures.append(exc.detail)
    if failures:
        exc = SheetsMcpError("tool_test_failed")
        exc.detail = failures[0]
        if len(failures) > 1:
            exc.detail["other_failures"] = failures[1:]
        raise exc
    item = affected[name]
    async with db.tx():
        config, channel, linked = await access(db, flow.turn)
        current = await skill_files.load(db, owner)
        if (flow.signal.is_set() or (current["revision"],config["revision"],channel,linked) != stamp
                or tool_policy.mode(config, "gateway.tool_develop", channel) == "disabled"
                or before != await binding(db,owner,channel,affected.values(),config)):
            raise SheetsMcpError("tool_binding_changed")
        from . import skill_outcomes
        await skill_outcomes.record(db,flow.turn,reports)
        await tool_history.record(db,owner,current["revision"],current["skills"],"baseline")
        await publish(db,owner,catalog,item,"repair",origins[name])
        review = False
        for s in affected.values():
            if s.name != name:
                await tool_testing.mark(db,owner,s,origins[s.name],"verified")
            if await db.run("UPDATE vault_links SET stamp='' WHERE owner_id=? AND tool_id=?", (owner,s.tool_id)):
                review = True
        new_stamp = await tool_policy.service_stamp(db,owner,channel[8:])
    flow.handles[item.tool_id] = (item, True)
    flow.bindings[item.tool_id] = new_stamp
    flow.repair_stamp = new_stamp
    result = {"test_coverage":reports, **({"recoveries":recoveries} if recoveries else {}), "status":"saved", "verified":True, "verification":"synthetic_only", "executed":False,
            "scope":"library", "linked_channels":[channel], "tool_id":item.tool_id, "version":item.version,
            "updated_fixtures":updated, "affected_versions":{name:s.version for name,s in affected.items()},
            "vault_review_required":review, "next":"review_vault" if review else "done"}
    from . import vault
    return await vault.after_edit(flow,{s.tool_id:s.version for s in affected.values()},result)
