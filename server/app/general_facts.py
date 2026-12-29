"""Read-only observations. Only the host can resolve an owner-scoped connection."""
from .general_fact_policy import fact_policy, permitted_values
from .general_memory_tools import FactLookup
from .skill_runtime import matches_input
from .store import encoded, uid


async def lookup_general_fact(db, connectors, reference, turn, signal, arguments):
    request = FactLookup.model_validate(arguments)
    memory = turn["instructions_memory"]
    owner = turn["owner_id"]
    source = (request.service, request.connector, request.tool)
    policy_fields = memory.fact_policy.get(source) if memory else None
    connector = connectors.get(request.connector)
    configured_fields = connector.memory_fields.get(request.tool) if connector else None
    if not policy_fields or not configured_fields or request.tool not in connector.allowed_tools:
        return False, encoded({"error": "general_fact_source_not_allowed"})

    async def current_reference():
        if (not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled", (owner,))
                or connectors.get(request.connector) is not connector
                or db.general_context.instructions(owner) != memory.current
                or fact_policy(await db.workspace_permissions(owner)) != memory.fact_policy):
            return None
        return await reference(db, owner, request.service, request.connector)

    async with db.lock:
        if len(memory.observations) >= 5 or signal.is_set():
            return False, encoded({"error": "general_fact_lookup_unavailable"})
        ref = await current_reference()
    if not ref:
        return False, encoded({"error": "general_fact_source_not_allowed"})
    tools = await connector.client.list_tools(owner, ref)
    spec = next((item for item in tools if isinstance(item, dict) and item.get("name") == request.tool), {})
    annotations, schema = spec.get("annotations"), spec.get("inputSchema")
    if (not isinstance(annotations, dict) or annotations.get("readOnlyHint") is not True
            or not isinstance(schema, dict) or schema.get("type") != "object"
            or not matches_input(request.arguments, schema)):
        return False, encoded({"error": "general_fact_source_not_read_only"})
    if signal.is_set():
        return False, encoded({"error": "general_fact_lookup_unavailable"})
    async with db.lock:
        if ref != await current_reference():
            return False, encoded({"error": "general_fact_source_not_allowed"})
    result = await connector.client.call_tool(owner, ref, request.tool, request.arguments)
    if not isinstance(result, dict) or "error" in result or len(encoded(result)) > 20_000:
        return False, encoded({"error": "general_fact_result_unavailable"})
    fields = permitted_values(result, configured_fields, policy_fields)
    async with db.lock:
        if signal.is_set() or len(memory.observations) >= 5:
            return False, encoded({"error": "general_fact_lookup_unavailable"})
        if ref != await current_reference():
            return False, encoded({"error": "general_fact_source_not_allowed"})
        result_id = uid("fact")
        memory.observations[result_id] = source, fields
    return True, encoded({"result_id": result_id, "eligible_fields": list(fields), "result": result})
