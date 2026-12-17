"""One ACP session's stdio MCP client for Gateway tools."""
import json
import os
import socket
import sys

TOOL = {
    "name": "terminal",
    "description": "Run Bash as root in the connected Ubuntu Runner at /workspace. General and Instant chat, including Plan, need no shell or file approval.",
    "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}},
                    "required": ["command"], "additionalProperties": False},
}


MEMORY_TOOLS = {tool["name"]: tool for tool in json.loads(os.environ.get("MARUI_MEMORY_TOOLS", "[]"))}


def call_gateway(request, unavailable):
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(125)
            connection.connect("/run/marui-tools/terminal.sock")
            connection.sendall(json.dumps(request).encode() + b"\n")
            with connection.makefile("rb") as stream:
                result = json.loads(stream.readline(400_000))
    except (OSError, ValueError):
        result = {"success": False, "output": unavailable}
    return {"isError": not result["success"], "content": [{"type": "text", "text": result["output"]}]}


def handle(method, params):
    if method == "initialize":
        return {"protocolVersion": params["protocolVersion"], "capabilities": {"tools": {}},
                "serverInfo": {"name": "marui", "version": "1.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": ([TOOL] if "MARUI_TERMINAL_TOKEN" in os.environ else []) + list(MEMORY_TOOLS.values())}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name == "terminal" and "MARUI_TERMINAL_TOKEN" in os.environ and isinstance(arguments, dict):
            return call_gateway({"token": os.environ["MARUI_TERMINAL_TOKEN"], "command": arguments.get("command", "")},
                                "Marui's terminal is unavailable.")
        if isinstance(name, str) and name in MEMORY_TOOLS:
            return call_gateway({"token": os.environ["MARUI_MEMORY_TOKEN"], "tool": name, "arguments": arguments},
                                "Marui's general memory is unavailable.")
    return None


for raw in sys.stdin:
    message = json.loads(raw)
    if "id" not in message:
        continue
    result = handle(message.get("method"), message.get("params") or {})
    body = {"result": result} if result is not None else {"error": {"code": -32601, "message": "Unknown method"}}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], **body}), flush=True)
