# Historical pre-transition probe. Run tests/test_workspace.py against the current Gateway instead.
"""Run via the server venv from server/. Only disposable keys and an isolated temporary store."""
import os
import sys
import asyncio
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path.cwd()))
from app.store import Store
from app.keys import issue, rotate
from app.service import Gateway, general_base_messages
from app.general_context import SHARED_RULES, document_fits
from app.general_memory_tools import read_general_memory, MemoryWrite
from app.service_memory import MAX_TOPICS, MemoryError
from app.general_instructions import MEMORY_DISABLED, QUOTED_TEXT
from pydantic import ValidationError

template = Path(__file__).resolve().parents[1] / "workspace"

async def context_text(db, owner, instant):
    turn = dict(owner_id=owner, input=json.dumps("test"), instant=instant, plan_source_messages=[])
    values = await Gateway.general_context_for_turn(SimpleNamespace(db=db),turn,use_tools=True)
    messages = general_base_messages(values[0], values[1], use_tools=True, **turn["document_context"])
    return "".join(messages.values())

async def exercise(root):
    os.environ["GATEWAY_KEY_COPY_DIR"] = str(root / "key-copy")
    db = Store(root / "data")
    await db.open()
    baseline = {}
    try:
        for mode, initial in (("default",None),("custom","개인 문구 TEST"),("empty","")):
            async with db.tx():
                owner, _ = await issue(db,"synthetic",default_instructions=initial)
            ctx = db.general_context
            agent = ctx.instructions(owner)
            assert SHARED_RULES and all(agent.count(rule)==1 for rule in SHARED_RULES)
            if initial:
                assert initial in agent
            for instant in (False,True):
                assert json.dumps(agent,ensure_ascii=False) in await context_text(db,owner,instant)
            print(mode, "legacy shared rules once in saved + general/Instant snapshots:",len(SHARED_RULES))
            baseline[owner] = agent
            async with db.tx():
                await rotate(db,owner)
    finally:
        await db.close()
    db = Store(root / "data")
    await db.open()
    try:
        ctx = db.general_context
        for owner, agent in baseline.items():
            assert ctx.instructions(owner)==agent
            for instant in (False,True):
                assert json.dumps(agent,ensure_ascii=False) in await context_text(db,owner,instant)
        print("All 3 legacy cases unchanged after rotation + DB reopen")
        files = ['AGENTS.md','SOUL.md','IDENTITY.md','BOOTSTRAP.md']
        for name in files:
            ctx.write_markdown(owner,name,"PROBE_"+name)
        assert set(files) <= set(ctx.documents(owner))
        for instant in (False,True):
            msg = await context_text(db,owner,instant)
            assert "PROBE_" not in msg
        print("Listed but absent from both snapshots:",", ".join(files))
        assert read_general_memory(ctx,owner,dict(topic='SOUL.md'))['missing']==['soul.md']
        try:
            ctx.markdown_path(owner,'MEMORY.md')
        except ValueError as exc:
            print("Root MEMORY.md:",str(exc))
        else:
            raise AssertionError("Unexpected writable MEMORY.md")
        index=ctx.scope(owner)/'memory.md'
        index.write_text("TEST SUMMARY")
        assert ctx.index(owner)==index.read_text() and "TEST SUMMARY" not in index.read_text()
        print("memory.md rebuilt as index. MEMORY.md lookup returns index:",
              read_general_memory(ctx,owner,dict(topic="MEMORY.md"))["index"]==ctx.index(owner))
        try:
            read_general_memory(ctx,owner,dict(topic="memory/2026-12-16.md"))
        except MemoryError as e:
            print("Daily path:",e.code,"legacy topic count limit:",MAX_TOPICS)
        else:
            raise AssertionError("Unexpected daily read")
        try:
            MemoryWrite.model_validate(dict(rule="내 이름은 모아",evidence="모아"))
        except ValidationError as e:
            print("Short first name evidence:",e.errors()[0]["type"])
        else:
            raise AssertionError("Review short input handling again")
        t=(template/'AGENTS.md').read_text()
        assert not MEMORY_DISABLED.search(QUOTED_TEXT.sub(" ",t))
        print("AGENTS.md",len(t),"characters,",len(t.encode()),"bytes. Legacy document_fits:",document_fits("AGENTS.md",t))
        print("Case-insensitive temp volume:",(index.parent/'MEMORY.md').exists())
    finally:
        await db.close()

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="marui-review-") as d:
        asyncio.run(exercise(Path(d)))
