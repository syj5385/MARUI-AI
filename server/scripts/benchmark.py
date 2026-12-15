"""Opt-in real request timing against the local Gateway."""
import argparse
import json
import os
import ssl
import time
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--live", action="store_true", required=True)
args = parser.parse_args()
body = json.dumps({"model": "codex", "messages": [{"role": "user", "content": "Reply with a greeting."}],
                   "stream": True}).encode()
request = urllib.request.Request(
    "https://localhost:5447/v1/chat/completions", data=body,
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["GATEWAY_KEY"]},
)
tls = ssl.create_default_context(cafile=os.getenv("GATEWAY_CA", "../../Container/_shared/certs/caddy-root-ca.crt"))
start = time.monotonic()
with urllib.request.urlopen(request, context=tls, timeout=330) as response:
    first = None
    done = False
    for line in response:
        if not line.startswith(b"data: "):
            continue
        payload = line[6:].strip()
        if payload == b"[DONE]":
            done = True
            break
        event = json.loads(payload)
        if "error" in event:
            raise SystemExit(event["error"]["code"])
        if first is None and any(choice["delta"].get("content") for choice in event["choices"]):
            first = time.monotonic()
    if not done:
        raise SystemExit("Response ended before [DONE]")
print(json.dumps({"client_ttft_ms": round((first - start) * 1000, 2) if first else None,
                  "client_e2e_ms": round((time.monotonic() - start) * 1000, 2)}))
