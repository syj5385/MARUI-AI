"""Bounded, value-free diagnostics and explicit assertions for offline runs."""
import re

from . import tool_schema
from .sheets_mcp_client import SheetsMcpError
from .tool_controller import canonical

FIELD = re.compile(r"[A-Za-z_][A-Za-z_0-9-]{0,47}")
INDEX = re.compile(r"0|[1-9][0-9]{0,4}")
LIMIT = 8


def asserted(test):
    return isinstance(test, dict) and ("expected" in test or "assertions" in test)


def validate(test, entry, index):
    def require(ok, reason):
        if not ok:
            exc = SheetsMcpError("invalid_tool_tests")
            exc.detail = {"path": f"tests[{index}]", "reason": reason}
            raise exc

    if "assertions" in test:
        checks = test["assertions"]
        require("expected" not in test and not entry.get("secret_fields")
                and isinstance(checks, dict) and 1 <= len(checks) <= 32, "invalid_assertions")
        for path, rule in checks.items():
            parts = path.split(".")
            require(len(parts) <= 12 and FIELD.fullmatch(parts[0]) and parts[0] != "error"
                    and all(FIELD.fullmatch(p) or INDEX.fullmatch(p) for p in parts)
                    and isinstance(rule, dict) and ("const" in rule or isinstance(rule.get("type"), str))
                    and not set(rule) - (tool_schema.LIMITS | {"type","const","minimum","maximum"}),
                    "invalid_assertion")
            tool_schema.validate(rule)
            kind = rule.get("type")
            limits = {"string":{"minLength","maxLength"}, "array":{"minItems","maxItems"},
                      "object":{"minProperties","maxProperties"}, "integer":{"minimum","maximum"},
                      "number":{"minimum","maximum"}}
            require(set(rule) - {"type","const"} <= limits.get(kind, set()), "invalid_assertion_type")
    if "steps" in test:
        steps = test["steps"]
        require(asserted(test) and not entry.get("secret_fields") and entry["path"].endswith(".py")
                and isinstance(steps, list) and 1 <= len(steps) <= 32, "invalid_mock_steps")
        for step in steps:
            require(isinstance(step, dict) and "result" in step
                    and not set(step) - {"operation","arguments","result"}
                    and step.get("operation") in entry.get("operations", [])
                    and step["operation"] not in ("gateway.network","gateway.secret")
                    and isinstance(step.get("arguments", {}), dict), "invalid_mock_step")


def safe_key(key):
    return key if FIELD.fullmatch(key) else "*"


def differences(test, actual):
    found = []

    def add(path, issue):
        if len(found) < LIMIT:
            found.append({"field": path[:180], "issue": issue})

    def compare(left, right, path, depth=0):
        if len(found) >= LIMIT:
            return
        if type(left) is not type(right):
            add(path, "type")
        elif depth > 12:
            if canonical(left) != canonical(right):
                add(path, "value")
        elif isinstance(left, dict):
            for key in left:
                child = path + "." + safe_key(key)
                if key not in right:
                    add(child, "missing")
                else:
                    compare(left[key], right[key], child, depth + 1)
            for key in right:
                if key not in left:
                    add(path + "." + safe_key(key), "unexpected")
        elif isinstance(left, list):
            if len(left) != len(right):
                add(path, "length")
            for i, (a, b) in enumerate(zip(left, right)):
                compare(a, b, f"{path}[{i}]", depth + 1)
        elif canonical(left) != canonical(right):
            add(path, "value")

    if "expected" in test:
        compare(test["expected"], actual, "$")
    for path, rule in test.get("assertions", {}).items():
        value = actual
        for part in path.split("."):
            if isinstance(value, dict) and part in value:
                value = value[part]
            elif isinstance(value, list) and INDEX.fullmatch(part) and int(part) < len(value):
                value = value[int(part)]
            else:
                add("$." + path, "missing")
                break
        else:
            if "const" in rule:
                compare(rule["const"], value, "$." + path)
            if not tool_schema.matches(value, {k:v for k,v in rule.items() if k != "const"}):
                add("$." + path, "constraint")
    return found
