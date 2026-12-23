"""Isolated HTTP routes for the shared board browser check."""
import asyncio, sys, os, tempfile, json
from pathlib import Path
import httpx

sys.path.insert(0, str(Path.cwd()))
from app import backend
from app.store import Store, digest
from app.main import create_app


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        backend.WORKSPACE = Path(tmp)
        os.environ['CODEX_HOME'] = tmp
        db = Store(Path(tmp)/'db')
        app = create_app(db, backend.Codex([sys.executable, str(Path('tests/fake_app_server.py').resolve())]))
        async with app.router.lifespan_context(app):
            async with db.tx():
                for key in ['desktop', 'mobile']:
                    await db.run("INSERT INTO clients (owner_id,token_hash,role,enabled,created_at) VALUES (?,?,'user',1,0)", (key, digest(key)))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                for line in sys.stdin:
                    args = json.loads(line)
                    r = await client.request(args["method"], args["path"], headers={"Authorization":"Bearer "+args["key"]}, json=args.get("body"))
                    print(json.dumps(dict(status=r.status_code, json=r.json())), flush=True)


asyncio.run(main())
