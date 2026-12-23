"""Per-request provider reports, without retaining prompts or charging cached tokens twice."""

def sample(meter, event):
    total = (event.get("tokenUsage") or {}).get("total") or {}
    value = total.get("totalTokens")
    if type(value) is not int or value <= meter.get("last", 0):
        return False
    meter.update(last=value, calls=meter.get("calls", 0) + 1)
    return True


def attach(turn, usage):
    aux = turn.get("_aux_usage")
    if not aux:
        return usage
    return {**(usage or {}), "auxiliary": dict(aux)}


def request_totals(usages):
    """Aggregate provider-reported input/output tokens across a request and its subtasks."""
    input_tokens = 0
    output_tokens = 0
    found = False
    for item in usages:
        if not isinstance(item, dict):
            continue
        for part in (item, item.get("auxiliary")):
            if not isinstance(part, dict):
                continue
            inp = part.get("input_tokens")
            out = part.get("output_tokens")
            if type(inp) is int and type(out) is int and inp >= 0 and out >= 0:
                input_tokens += inp
                output_tokens += out
                found = True
    if not found:
        return None
    return {"input_tokens": input_tokens, "output_tokens": output_tokens}


def request_details(usages, models=()):
    """Unknown fields stay unknown. A partially reported cache is not a cache miss."""
    def aggregate(parts):
        if not parts:
            return {}
        result = {}
        for key in ("input_tokens", "output_tokens", "model_calls", "cached_input_tokens",
                    "reasoning_output_tokens"):
            values = [p.get(key) for p in parts]
            if all(type(v) is int and v >= 0 for v in values):
                if key == "cached_input_tokens" and any(
                    type(p.get("input_tokens")) is not int or v > p["input_tokens"]
                    for p,v in zip(parts, values)):
                    continue
                result[key] = sum(values)
        return result

    primary, auxiliary = [], []
    for usage in usages:
        if not isinstance(usage, dict):
            continue
        if any(k in usage for k in ("input_tokens", "total_tokens", "output_tokens", "model_calls")):
            primary.append(usage)
        if isinstance(usage.get("auxiliary"), dict) and usage["auxiliary"]:
            auxiliary.append(usage["auxiliary"])
    return {"main":aggregate(primary), "auxiliary":aggregate(auxiliary),
            "total":aggregate(primary+auxiliary), "models":sorted(set(m for m in models if m)),
            "has_auxiliary":bool(auxiliary)}
