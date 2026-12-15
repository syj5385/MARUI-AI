"""Validation for tool fields eligible for general conversation memory."""
import json
import math
import re

POLICY_BLOCK = re.compile(r"^\s*```marui-memory[ \t]*\n([^\x60]+)^```[ \t]*$", re.MULTILINE)
FIELD = re.compile(r"(?:[A-Za-z0-9_-]+|\*)(?:\.(?:[A-Za-z0-9_-]+|\*)){0,7}")
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,64}")


def valid_fields(fields):
    return (isinstance(fields, list) and 0 < len(fields) <= 24
            and all(isinstance(field, str) and len(field) <= 160 and FIELD.fullmatch(field) for field in fields))


def fact_policy(instructions):
    matches = POLICY_BLOCK.findall(instructions or "")
    if len(matches) != 1:
        return {}
    try:
        rules = json.loads(matches[0])
    except ValueError:
        return {}
    if not isinstance(rules, dict) or not 0 < len(rules) <= 16:
        return {}
    policy = {}
    for source, fields in rules.items():
        parts = source.split("/")
        if len(parts) != 3 or not all(IDENTIFIER.fullmatch(part) for part in parts) or not valid_fields(fields):
            return {}
        policy[tuple(parts)] = fields
    return policy


def permitted_values(result, configured_fields, policy_fields):
    def matches(parts, pattern):
        return len(parts) == len(pattern) and all(
            expected == part or expected == "*" and part.isdecimal() for part, expected in zip(parts, pattern)
        )

    def fields_from(value, parts, path=()):
        if not parts:
            yield path, value
        elif isinstance(value, dict) and parts[0] != "*" and parts[0] in value:
            yield from fields_from(value[parts[0]], parts[1:], (*path, parts[0]))
        elif isinstance(value, list):
            if parts[0] == "*":
                for i, item in enumerate(value[:100]):
                    yield from fields_from(item, parts[1:], (*path, str(i)))
            elif parts[0].isdecimal() and int(parts[0]) < min(len(value), 100):
                i = int(parts[0])
                yield from fields_from(value[i], parts[1:], (*path, str(i)))

    allowed = [field.split(".") for field in policy_fields]
    values = {}
    for field in configured_fields:
        for path, value in fields_from(result, field.split(".")):
            if type(value) not in {str, int, bool, float} or not any(matches(path, pattern) for pattern in allowed):
                continue
            if isinstance(value, float) and not math.isfinite(value):
                continue
            rendered = json.dumps(value, ensure_ascii=False)
            if len(rendered) <= 200 and rendered.isprintable():
                # Literal markup in a provider's value cannot become a memory link or HTML.
                values[".".join(path)] = rendered.translate(str.maketrans({
                    "[": r"\u005b", "]": r"\u005d", "<": r"\u003c", ">": r"\u003e",
                }))
            if len(values) >= 100:
                return values
    return values
