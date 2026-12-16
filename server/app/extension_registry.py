"""Controller-side, content-addressed SDK releases. No host command or filesystem path from a client."""
import json
import re
import time

from aiohttp import web

from .tool_controller import canonical, checksum, SHA


class Registry:
    def __init__(self,pool):
        self.pool=pool
        self.db=pool.db
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS sdk_releases(
            digest TEXT PRIMARY KEY, capability TEXT NOT NULL, package BLOB NOT NULL,
            status TEXT NOT NULL, updated REAL NOT NULL);
          CREATE UNIQUE INDEX IF NOT EXISTS sdk_current ON sdk_releases(capability) WHERE status='active';
        """)

    def register(self,app):
        app.router.add_get("/sdk",self.catalog)
        app.router.add_post("/sdk/{release}/switch",self.switch)
        app.router.add_get("/sdk/{release}",self.status)
        app.router.add_put("/sdk/{release}",self.stage)
        app.router.add_post("/sdk/{release}/{decision:activate|restore|disable|enable}",self.decide)

    def lookup(self,release):
        if not SHA.fullmatch(release):
            raise web.HTTPBadRequest()
        return self.db.execute("SELECT status,package FROM sdk_releases WHERE digest=?",(release,)).fetchone()

    async def catalog(self,request):
        rows=self.db.execute("SELECT digest,package FROM sdk_releases WHERE status='active' ORDER BY digest")
        return web.json_response({"active":{key:json.loads(package) for key,package in rows}})

    async def status(self,request):
        row=self.lookup(request.match_info["release"])
        return web.json_response({"status":row[0] if row else "absent"})

    async def switch(self,request):
        """Compare-and-swap between previously approved versions, in one SQLite transaction."""
        release=request.match_info["release"]
        previous=(await request.json())["previous"]
        async with self.pool.lock:
            old,new=self.lookup(previous),self.lookup(release)
            if not old or not new or old[0]!="active" or new[0]!="inactive":
                raise web.HTTPConflict()
            if self.pool.active or self.pool.probing or await self.pool.containers():
                raise web.HTTPTooManyRequests()
            manifest=json.loads(new[1])
            if (checksum(new[1])!=release or json.loads(old[1])["capability"]!=manifest["capability"]
                    or manifest["base"]["image"]!=await self.pool.docker("image","inspect",self.pool.image,"--format","{{.Id}}")):
                raise web.HTTPConflict()
            self.dependencies(manifest)
            self.db.execute("BEGIN IMMEDIATE")
            try:
                for key,status in ((previous,"inactive"),(release,"active")):
                    self.db.execute("UPDATE sdk_releases SET status=?,updated=? WHERE digest=?",(status,time.time(),key))
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise
            return web.json_response({"status":"active"})

    def dependencies(self,body):
        from .sdk_packages import inspect
        wheels=body.get("candidate",{}).get("wheels",[])
        try:
            expected=[inspect(self.pool.ctl.root,sha) for sha in wheels]
            if expected!=body.get("dependencies",[]):
                raise web.HTTPConflict()
        except Exception:
            raise web.HTTPConflict() from None

    async def stage(self,request):
        release=request.match_info["release"]
        body=await request.json()
        package=canonical(body)
        if not isinstance(body,dict) or len(package)>128*1024 or checksum(package)!=release:
            raise web.HTTPBadRequest()
        name=body.get("capability")
        if (not isinstance(name,str) or not re.fullmatch(r"gateway\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,3}",name)
                or body.get("format")!=1 or not isinstance(body.get("base"),dict)
                or not isinstance(body.get("report"),dict) or body["report"].get("check")!="passed"):
            raise web.HTTPBadRequest()
        async with self.pool.lock:
            row=self.lookup(release)
            if row:
                return web.json_response({"status":row[0]})
            if body["base"].get("image")!=await self.pool.docker("image","inspect",self.pool.image,"--format","{{.Id}}"):
                raise web.HTTPConflict()
            self.dependencies(body)
            self.db.execute("INSERT INTO sdk_releases VALUES(?,?,?,'staged',?)",(release,name,package,time.time()))
        return web.json_response({"status":"staged"})

    async def decide(self,request):
        release=request.match_info["release"]
        action=request.match_info["decision"]
        activate=action in ("activate","enable")
        target="active" if activate else "inactive" if action=="disable" else "restored"
        async with self.pool.lock:
            row=self.lookup(release)
            if not row:
                raise web.HTTPNotFound()
            if row[0]==target:
                return web.json_response({"status":target})
            if action=="disable" and row[0]!="active":
                raise web.HTTPConflict()
            if activate:
                if row[0]!=("inactive" if action=="enable" else "staged"):
                    raise web.HTTPConflict()
                if self.pool.active or self.pool.probing or await self.pool.containers():
                    raise web.HTTPTooManyRequests()
                manifest=json.loads(row[1])
                self.dependencies(manifest)
                image=await self.pool.docker("image","inspect",self.pool.image,"--format","{{.Id}}")
                if checksum(row[1])!=release or manifest["base"]["image"]!=image or self.db.execute(
                    "SELECT 1 FROM sdk_releases WHERE capability=? AND status='active'",(manifest["capability"],)).fetchone():
                    raise web.HTTPConflict()
            self.db.execute("UPDATE sdk_releases SET status=?,updated=? WHERE digest=?",(target,time.time(),release))
        return web.json_response({"status":target})
