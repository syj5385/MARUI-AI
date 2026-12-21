"""Disposable localhost server for skill_edits.cjs. Run from server/."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import uvicorn

sys.path.insert(0, os.getcwd())
from app.main import create_app
from app.store import Store, digest
from app.backend import Codex
from app import backend, skill_files


async def init(db):
    await db.open()
    async with db.tx():
        for size in (390,800,1280):
            owner="test"+str(size)
            await db.run("""INSERT INTO clients (owner_id,token_hash,role,enabled,created_at)
                VALUES (?,?,'operator',1,0)""",(owner,digest("gw_local_test_"+str(size))))
            for i in range(1,4):
                skill=dict(id="skill_"+"1"*32,name="날짜 변환",files=[],content="내용"+str(i))
                await skill_files.save(db,owner,i,[skill],origins={skill["id"]:"import"})
    await db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        os.environ.update(CODEX_HOME=str(root/"codex"),GATEWAY_DIRECT_HTTP="1")
        backend.WORKSPACE=root
        store=Store(root/"db")
        asyncio.run(init(store))
        app=create_app(store,Codex([sys.executable,str(Path("tests/fake_app_server.py").resolve())]))
        uvicorn.run(app,host="127.0.0.1",port=36897,log_level="warning")
