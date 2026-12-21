"""Disposable localhost server for skill_edits.cjs. Run from server/."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import uvicorn

sys.path.insert(0, os.getcwd())
from app.main import create_app
from app.store import Store, digest
from app.backend import Codex
from app import backend, skill_files,session_skills


async def init(db):
    await db.open()
    async with db.tx():
        for size in (390,800,1280):
            owner="test"+str(size)
            await db.run("""INSERT INTO clients (owner_id,token_hash,role,enabled,created_at)
                VALUES (?,?,'operator',1,0)""",(owner,digest("gw_local_test_"+str(size))))
            entry=dict(path="scripts/one.py",description="숫자 조회",input_schema={"type":"object"},
                       output_schema={"type":"object"},tests=[{"input":{},"expected":{"n":1}}])
            tools={"read_one":entry,"read_again":entry}
            files=[dict(path="scripts/one.py",content="def run(args): return {'n':1}")]
            await db.run("""INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds)
                            VALUES(?,?,'test','active',unixepoch(),unixepoch(),unixepoch(),86400)""",(owner,owner))
            await session_skills.save(db,owner,owner,"general",dict(id="skill_"+"2"*32,
                name="한 세션용",content="설명",files=files,tools=tools),"build")
            await session_skills.save(db,owner,owner,"general",dict(id="skill_"+"3"*32,
                name="날짜 변환",content="회의 결과를 항목별로 정리한다.",files=[]),"build")
            for i in range(1,4):
                skill=dict(id="skill_"+"1"*32,name="날짜 변환",files=files,tools=tools,content="내용"+str(i))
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
