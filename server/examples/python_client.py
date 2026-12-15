"""Run from LLMServer with GATEWAY_KEY set. Requires httpx and openai."""
import asyncio
import os
import ssl

import httpx
from openai import AsyncOpenAI

URL = "https://localhost:5447"
KEY = os.environ["GATEWAY_KEY"]
CA = ssl.create_default_context(cafile=os.getenv("GATEWAY_CA", "../../Container/_shared/certs/caddy-root-ca.crt"))
HEADERS = {"Authorization": f"Bearer {KEY}"}


def sync_session():
    with httpx.Client(base_url=URL, headers=HEADERS, verify=CA, timeout=330) as client:
        client.get("/ready").raise_for_status()
        created = client.post("/v1/sessions", json={"name": "Example"}).raise_for_status().json()
        path = "/v1/sessions/" + created["session_id"]
        result = client.post(path + "/chat", json={"message": "QUIC을 한 문장으로 설명해줘."})
        print(result.raise_for_status().json()["message"]["content"])
        with client.stream("POST", path + "/chat", json={"message": "예시를 들어줘.", "stream": True}) as response:
            for line in response.raise_for_status().iter_lines():
                print(line)
        client.post(path + "/close").raise_for_status()


async def async_sdk():
    transport = httpx.AsyncClient(verify=CA, timeout=330)
    async with AsyncOpenAI(base_url=URL + "/v1", api_key=KEY, http_client=transport) as client:
        print([item.id for item in (await client.models.list()).data])
        stream = await client.chat.completions.create(
            model="codex", messages=[{"role": "user", "content": "Say hello."}], stream=True,
        )
        async for chunk in stream:
            if chunk.choices:
                print(chunk.choices[0].delta.content or "", end="", flush=True)
        print()


if __name__ == "__main__":
    sync_session()
    asyncio.run(async_sdk())
