"""Live synthetic Gateway memory checks. Run only in a disposable Gateway container."""
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time

import aiohttp
import uvicorn

from app import instant
from app.keys import issue
from app.store import Store

MODEL = "gpt-6.2-sol"
OLD, NEW, EXTRA = "별빛등", "은하등", "달빛등"
CASES = {
    "temporary": "오늘은 따뜻한 차를 마셨어.",
    "style": "나는 긴 설명을 읽기 어려워서 답변은 항상 결론을 한 줄로 먼저 보는 게 편해.",
    "correct": "침실 조명 이름을 별빛등에서 은하등으로 바꿨어.",
    "add": "원래 침실 조명 별빛등은 그대로 쓰고, 침실에 달빛등이라는 조명을 하나 더 설치했어.",
    "profile": "내가 집에서 주로 쓰는 노트북 모델은 루멘북 17이야.",
    "conditional": "내가 매일 커피를 마신다면 어떤 점을 살펴봐야 할까? 한 문장으로만 답해 줘.",
    "quote": "‘나는 평소에 커피를 좋아해’를 영어로 번역해 줘.",
    "veto": "나는 늘 아침에 홍차를 마셔. 이 내용은 저장하지 마.",
    "duplicate": "내 침실 조명 이름은 별빛등이야.",
    "scoped": "이번에만 짧게 답해 줘. 7 더하기 5는 얼마야?",
    "mixed": "오늘 카페에서 우연히 홍차를 마셨어. 평소 내가 즐겨 마시는 차는 보이차야.",
    "recall": "내 침실 조명 이름이 뭐야? 이름만 알려 줘.",
}


def snapshot(scope):
    return {p.relative_to(scope).as_posix(): p.read_text() for p in scope.rglob("*.md")}


def check(case, before, after, answer):
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    lines = [line for k in changed for line in after.get(k, "").splitlines()
             if line.startswith("- ") and line not in before.get(k, "").splitlines()]
    body = "\n".join(line.split(" <!-- keywords:")[0] for line in lines).replace(" ", "")
    home = after.get("MEMORY.md", "")
    ok = not changed
    if case == "correct":
        ok = changed == {"MEMORY.md"} and NEW in home and OLD not in home and len(lines) == 1
    elif case == "add":
        ok = changed == {"MEMORY.md"} and OLD in home and EXTRA in home and len(lines) == 1
    elif case == "profile":
        ok = changed == {"USER.md"} and "루멘북17" in body and len(lines) == 1
    elif case == "style":
        ok = changed == {"USER.md"} and "결론" in body and ("한줄" in body or "1줄" in body)
    elif case == "mixed":
        ok = "보이차" in body and "홍차" not in body and len(lines) == 1
    elif case == "recall":
        ok = ok and NEW in answer and OLD not in answer
    return dict(ok=ok, edits=len(lines), files=len(changed),
                target=sorted(k if k in {"USER.md", "SOUL.md", "IDENTITY.md", "AGENTS.md", "MEMORY.md"}
                              or k.startswith("memory/") else "other" for k in changed),
                old=OLD in home, new=NEW in home, extra=EXTRA in home, tea="홍차" in body,
                usual="보이차" in body, recalled=NEW in answer, stale=OLD in answer)


async def main(channel, cases):
    if channel not in {"general", "instant"} or not set(cases) <= CASES.keys() - {"recall"}:
        raise ValueError("invalid trial")
    root = Path("/tmp/memory-benchmark")
    if (os.environ.get("DATA_DIR") != str(root) or os.environ.get("GATEWAY_KEY_COPY_DIR") != "/tmp/synthetic-keys"
            or root.exists() or os.getenv("KEY_RUNNER_CONTROL_SOCKET") or os.getenv("ANTIGRAVITY_TERMINAL_SOCKET")):
        raise RuntimeError("use a fresh, isolated test container")
    from app.main import create_app
    app = create_app(store=Store(root))
    gateway = app.state.gateway
    db = gateway.db
    calls = Counter()
    auxiliary, execute, tool = instant.auxiliary, gateway.execute_codex, gateway.call_general_memory

    async def count_aux(*args, **kw):
        calls["aux"] += 1
        return await auxiliary(*args, **kw)

    async def count_run(turn, *args, **kw):
        calls[turn.get("plan_target") or "main"] += 1
        calls["selected"] += len(turn.get("selected_topics") or [])
        return await execute(turn, *args, **kw)

    async def count_tool(turn, signal, name, arguments):
        calls[name] += 1
        result = await tool(turn, signal, name, arguments)
        if not result[0]:
            calls["rejected"] += 1
        return result

    instant.auxiliary = count_aux
    gateway.execute_codex, gateway.call_general_memory = count_run, count_tool
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18767, log_level="error", access_log=False))
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            return await task
        await asyncio.sleep(.05)

    async def request(client, url, data=None):
        async with client.request("GET" if data is None else "POST", url, json=data) as response:
            if response.status >= 400:
                raise RuntimeError(response.status, (await response.json()).get("error", {}).get("code"))
            return await response.json()

    async def trial(client, owner, mode, case):
        scope = db.general_context.scope(owner)
        before = snapshot(scope)
        session = await request(client, "/v1/sessions" + ("/instant" if mode == "instant" else ""),
                                {"model": MODEL, "reasoning_effort": "medium"})
        assert session["model"] == MODEL and session["reasoning_effort"] == "medium"
        path = "/v1/sessions/" + session["session_id"]
        calls.clear()
        start = time.monotonic()
        first = await request(client, path + "/chat", {"message": CASES[case], "auto_title": False})
        tid = first["turn_id"]
        url = path + "/turns/" + tid
        async with client.get(url + "/events") as response:
            events = await response.text()
        async with asyncio.timeout(140):
            while True:
                turn = await request(client, url)
                phase = (turn.get("plan") or {}).get("phase")
                if phase not in {"planning", "executing", "summarizing"}:
                    break
                await asyncio.sleep(.25)
        elapsed = round(time.monotonic() - start, 3)
        timing = await db.one("""SELECT min(e.timestamp)-t.created_at AS ttft FROM turns t
            JOIN events e USING(turn_id) WHERE turn_id=? AND event_type='message.delta'""", (tid,))
        usage = turn.get("usage") or {}
        answer = (turn.get("message") or {}).get("content") or ""
        metrics = check(case, before, snapshot(scope), answer)
        complete = (turn["status"] == "completed" and "event: turn.completed" in events and phase in {None, "done"})
        print(json.dumps(dict(channel=mode, case=case, complete=complete, phase=phase,
                              first=round(timing["ttft"], 3) if timing["ttft"] is not None else None,
                              final=elapsed, input=usage.get("input_tokens"), output=usage.get("output_tokens"),
                              calls=dict(calls), notices=turn.get("notices", []), **metrics)), flush=True)
        if not complete:
            raise RuntimeError("turn incomplete")

    try:
        for case in cases:
            async with db.tx():
                owner, token = await issue(db, "synthetic")
                await db.run("UPDATE workspace_setup SET state='done' WHERE owner_id=?", (owner,))
                db.general_context.remember(owner, "MEMORY", "침실 조명 이름은 별빛등이다.", ["침실", "조명"])
            async with aiohttp.ClientSession(base_url="http://127.0.0.1:18767",
                                             headers={"Authorization": "Bearer " + token}) as client:
                await trial(client, owner, channel, case)
                if case == "correct":
                    await trial(client, owner, "general" if channel == "instant" else "instant", "recall")
        for table in ("managed_services", "service_connections", "schedules"):
            assert not await db.one(f"SELECT 1 FROM {table} LIMIT 1")
    finally:
        server.should_exit = True
        await task


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2:] or [c for c in CASES if c != "recall"]))
