"""Normalize versioned IDs from Claude Code initialization and the Anthropic Models API."""
import asyncio
import json
import os
import re
from urllib.parse import urlencode
from http.client import HTTPSConnection

LEGACY = {"sonnet": ["low", "medium", "high"], "opus": ["low", "medium", "high", "max"], "haiku": []}
VERSION = re.compile(r"claude-([a-z]+)-(\d{1,3})(?:-(\d{1,3}))?(?:-\d{8})?(\[1m\])?")
LEVELS = ("low", "medium", "high", "xhigh", "max")


def valid(model):
    return isinstance(model, str) and (model in LEGACY or bool(VERSION.fullmatch(model)))


def normalize(rows):
    catalog = {}
    for row in rows:
        model = row.get("resolvedModel") or row.get("id") or row.get("value")
        match = VERSION.fullmatch(model) if isinstance(model, str) else None
        if not match:
            continue
        family, major, minor, context = match.groups()
        name = f"{family.title()} {major}" + (f".{minor}" if minor else "") + (" (1M)" if context else "")
        supported = row.get("supportedEffortLevels") or []
        entry = catalog.setdefault(model, dict(id=model, name=name, default=False, reasoning_efforts=[], image_input=True))
        entry["default"] |= row.get("value") == "default"
        if supported:
            entry["reasoning_efforts"] = [level for level in LEVELS if level in supported]
    if catalog and not any(item["default"] for item in catalog.values()):
        next(iter(catalog.values()))["default"] = True
    return list(catalog.values())


async def cli_models(env):
    # Request metadata only. No user message, tool execution or persistent conversation.
    proc = await asyncio.create_subprocess_exec(
        "claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json",
        "--verbose", "--no-session-persistence", "--setting-sources", "", "--tools", "",
        "--strict-mcp-config", env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    request = dict(type="control_request", request_id="catalog", request={"subtype": "initialize"})
    try:
        raw, _ = await asyncio.wait_for(proc.communicate(json.dumps(request).encode() + b"\n"), 12)
        for line in raw.splitlines():
            item = json.loads(line)
            if item.get("type") == "control_response":
                reply = item["response"]
                if reply.get("request_id") == "catalog" and reply.get("subtype") == "success":
                    return normalize(reply["response"]["models"])
        return []
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()


def api_models():
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    query = {"limit": 100}
    rows = []
    connection = HTTPSConnection("api.anthropic.com", timeout=5)
    try:
        for _ in range(10):
            connection.request("GET", "/v1/models?" + urlencode(query), headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                return []
            page = json.loads(response.read())
            for row in page["data"]:
                effort = (row.get("capabilities") or {}).get("effort") or {}
                row["supportedEffortLevels"] = [k for k in LEVELS if (effort.get(k) or {}).get("supported")]
                rows.append(row)
            if not page.get("has_more"):
                return normalize(rows)
            query["after_id"] = page["last_id"]
        return []
    finally:
        connection.close()
