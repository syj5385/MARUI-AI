"""Private stdio MCP adapter for a single Claude process. Never executes tools."""
import json
import socket
import sys


def serve(path):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect(path)
        with sock.makefile("rb") as source:
            specs = json.loads(source.readline())
            for raw in sys.stdin.buffer:
                request = json.loads(raw)
                if "id" not in request:
                    continue
                reply = {"jsonrpc": "2.0", "id": request["id"]}
                method = request.get("method")
                if method == "initialize":
                    reply["result"] = {
                        "protocolVersion": request["params"]["protocolVersion"],
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "marui", "version": "1.0.0"},
                    }
                elif method == "ping":
                    reply["result"] = {}
                elif method == "tools/list":
                    reply["result"] = {"tools": specs}
                elif method == "tools/call":
                    sock.sendall(raw)
                    response = json.loads(source.readline())
                    reply["result"] = {"isError": not response["ok"],
                                       "content": [{"type": "text", "text": response["text"]}]}
                else:
                    reply["error"] = {"code": -32601, "message": "Unsupported method"}
                print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    serve(sys.argv[1])
