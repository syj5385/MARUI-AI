"""Private read-only projections for key-local skills; never execute user code on message bodies."""
import json
import re

from .mobile_contract import Query


def presets(skill, available):
    """A skill may narrow a native query without receiving the data in a persistent runner."""
    custom = {}
    for file in skill.get("files", []):
        if file["path"] != "references/mobile-tools.json":
            continue
        items = json.loads(file["content"])
        if not isinstance(items, list) or len(items) > 12:
            raise ValueError
        for item in items:
            name = item["name"]
            if not re.fullmatch(r"mobile_[a-z][a-z0-9_]{0,47}", name) or name in custom or name in available:
                raise ValueError
            op = item["operation"]
            if op not in ("notification_list", "sms_list"):
                raise ValueError
            if op not in available:
                continue
            fixed = Query.model_validate(item["arguments"]).model_dump(
                by_alias=True, exclude_unset=True, exclude_none=True)
            custom[name] = (op, fixed, str(item["description"])[:300])
    return custom


def expand(calls, custom):
    for call in calls:
        if call["name"] not in custom:
            continue
        op, fixed, _ = custom[call["name"]]
        call["name"] = op
        args = call["arguments"]
        args.update(fixed)
        Query.model_validate(args)
        if args.get("from", 0) >= args.get("to", 2**63-1):
            raise ValueError
    return calls
