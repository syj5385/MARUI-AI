"""Private Unix-socket controller. Only fixed images, arguments, and mounts are permitted."""
import asyncio
from dataclasses import dataclass
import base64
import hashlib
import json
import os
import re
import shutil
import sqlite3
import time
from pathlib import Path

from aiohttp import web

CAP = 5
MEMORY = 256 * 1024**2
MAX_STREAM = 1024 * 1024
MAX_FRAME = 384 * 1024
LABEL = "local.marui.tool-job"
ID = re.compile("[0-9a-f]{32}")
SHA = re.compile("[0-9a-f]{64}")
FINISHED = {"completed", "cancelled", "failed", "timeout", "interrupted"}
WORKER = Path(__file__).with_name("runner_skill_worker.py").read_text()
INSTALL = """import base64, io, json, os, pathlib, sys, venv, zipfile
venv.EnvBuilder(symlinks=True, with_pip=False).create('/env')
root=next(pathlib.Path('/env/lib').glob('python*/site-packages'))
total=0
for src in json.load(sys.stdin):
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(src))) as archive:
        for item in archive.infolist():
            total+=item.file_size
            path=pathlib.PurePosixPath(item.filename)
            if total>33554432 or path.is_absolute() or '..' in path.parts or path.suffix in {'.pth','.so'}:
                raise ValueError('invalid wheel')
            if item.is_dir(): continue
            dest=root/path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as out: out.write(archive.read(item))
print(sum(f.lstat().st_size for f in pathlib.Path('/env').rglob('*') if f.is_file()))
"""


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def validate(spec):
    if (not isinstance(spec, dict) or set(spec) != {"scope","timeout","payload_hash","wheels"}
            or type(spec["timeout"]) is not int or not 1 <= spec["timeout"] <= 1800
            or not isinstance(spec["wheels"], list) or len(spec["wheels"]) > 12
            or not all(isinstance(s,str) and SHA.fullmatch(s)
                       for s in [spec["scope"],spec["payload_hash"],*spec["wheels"]])):
        raise web.HTTPBadRequest()


MiB = 1024**2

@dataclass(frozen=True)
class Limits:
    memory: int
    disk: int

TOOL = Limits(MEMORY, 64 * MiB)
DEVELOPMENT = Limits(1024 * MiB, 1024 * MiB)


NETWORK = Limits(MEMORY, 65 * MiB)
NETWORK_WORKER = Path(__file__).with_name("network_worker.py").read_text()
NETWORK_GUARD = Path(__file__).with_name("network_guard.py").read_text()


def free_slot(prefix, live, reserved, new, *, memory, available, disk):
    """Reserve mode from the controller only. Refuse ambiguous or untracked Docker state."""
    if new not in (TOOL, DEVELOPMENT, NETWORK) or not live.issubset(reserved):
        return None
    if len(reserved) >= CAP or (new == DEVELOPMENT and DEVELOPMENT in reserved.values()):
        return None
    profiles = [*reserved.values(), new]
    if any(p not in (TOOL, DEVELOPMENT, NETWORK) for p in profiles):
        return None
    if memory < sum(p.memory for p in profiles) + 256 * MiB:
        return None
    if available < new.memory + 128 * MiB or disk < sum(p.disk for p in profiles):
        return None
    if new==NETWORK:
        name=prefix+str(CAP-1)
        return None if name in reserved else name
    return next((prefix + str(i) for i in range(CAP-1) if prefix + str(i) not in reserved), None)


def limits(name, namespace, profile=TOOL):
    return ["--name", name, "--label", LABEL+"="+namespace, "--network", "bridge" if profile==NETWORK else "none",
            "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", str(profile.memory), "--memory-swap", str(profile.memory), "--cpus", "1",
            "--pids-limit", "48", "--ulimit", "nofile=128:128", "--ulimit", "core=0",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=32m,mode=1777",
            "--shm-size", "4m", "--log-driver", "none", "-w", "/tmp", "-i"]


class Pool:
    def __init__(self, ctl, command, image):
        self.ctl, self.cmd, self.image = ctl, command, image
        self.lock = asyncio.Lock()
        self.active = {}
        self.probing = False
        self.namespace = ctl.namespace
        self.prefix = "marui-job-" + self.namespace + "-"
        self.db = sqlite3.connect(ctl.root / "jobs.sqlite3", isolation_level=None)
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, hash TEXT, scope TEXT, status TEXT, data TEXT, updated REAL);
          CREATE TABLE IF NOT EXISTS environments(id TEXT PRIMARY KEY,scope TEXT,bytes INTEGER,ready INTEGER);
          CREATE TABLE IF NOT EXISTS environment_sources(id TEXT PRIMARY KEY,image TEXT,wheels TEXT,last_used REAL);
        """)
        self.env_locks = {}

    async def docker(self, *args, **kwargs):
        return await asyncio.wait_for(self.cmd("docker", *args, **kwargs), 35)

    async def containers(self):
        lines = await self.docker("ps","-a","--filter",f"label={LABEL}={self.namespace}","--format","{{.Names}}")
        return {n for n in lines.splitlines() if n.startswith(self.prefix)}

    async def remove(self, name):
        # A failed cleanup keeps the slot occupied. Never guess that docker rm succeeded.
        while True:
            try:
                if name in await self.containers():
                    await self.docker("rm","-f",name)
                if name not in await self.containers():
                    return
            except (RuntimeError,OSError,TimeoutError):
                pass
            await asyncio.sleep(1)

    async def open(self, app):
        for name in await self.containers():
            await self.remove(name)
        self.db.execute("UPDATE jobs SET status='interrupted',data=NULL WHERE status IN ('preparing','ready','running')")
        for (eid,) in self.db.execute("SELECT id FROM environments WHERE ready=0").fetchall():
            await self.drop_environment(eid)

    async def close(self, app):
        for state in self.active.values():
            state["cancel"].set()
        await asyncio.gather(*(s["task"] for s in self.active.values()),return_exceptions=True)
        self.db.close()

    async def drop_environment(self, eid):
        name = self.prefix+"env-"+eid
        names = await self.docker("volume","ls","--filter",f"label={LABEL}={self.namespace}","--format","{{.Name}}")
        if name in names.splitlines():
            await self.docker("volume","rm",name)
        self.db.execute("DELETE FROM environments WHERE id=?", (eid,))
        self.db.execute("DELETE FROM environment_sources WHERE id=?",(eid,))

    async def reconcile(self, desired):
        self.ctl.allowed = set(desired)
        for state in list(self.active.values()):
            if state["spec"]["scope"] not in desired:
                state["cancel"].set()
        # Disabled keys must not leave private result payloads in the controller.
        for (scope,) in self.db.execute("SELECT DISTINCT scope FROM jobs WHERE data IS NOT NULL").fetchall():
            if scope not in desired:
                self.db.execute("UPDATE jobs SET data=NULL WHERE scope=?", (scope,))
        for eid, scope in self.db.execute("SELECT id,scope FROM environments").fetchall():
            if scope not in desired and not any(s["spec"]["scope"] == scope for s in self.active.values()):
                await self.drop_environment(eid)
        self.db.execute("DELETE FROM jobs WHERE data IS NULL AND updated<?", (time.time()-14*86400,))

    async def remove_environment(self,request):
        eid=request.match_info["eid"]
        body=await request.json()
        scope=body.get("scope","")
        if not SHA.fullmatch(eid) or scope not in self.ctl.allowed:
            raise web.HTTPForbidden()
        async with self.lock, self.env_locks.setdefault(scope,asyncio.Lock()):
            if any(s["spec"]["scope"]==scope for s in self.active.values()):
                raise web.HTTPConflict()
            if not self.db.execute("SELECT 1 FROM environments WHERE scope=? AND id=? AND ready=1",(scope,eid)).fetchone():
                raise web.HTTPNotFound()
            if "unused_since" in body:
                # Scope, image and package hashes must still match after acquiring both locks.
                meta=self.db.execute("SELECT image,wheels,last_used FROM environment_sources WHERE id=?",(eid,)).fetchone()
                if not meta or meta[2]!=body["unused_since"] or meta[2]>time.time()-7*86400:
                    raise web.HTTPConflict()
                image=await self.docker("image","inspect",self.image,"--format","{{.Id}}")
                wheels=json.loads(meta[1])
                if image!=meta[0] or checksum(canonical([scope,image,wheels,"pure-python-v1"]))!=eid:
                    raise web.HTTPConflict()
                for sha in wheels:
                    path=self.ctl.root/"approved-wheels"/(sha+".whl")
                    if (not SHA.fullmatch(sha) or path.is_symlink() or not path.is_file()
                            or path.stat().st_size>4*1024**2 or checksum(path.read_bytes())!=sha):
                        raise web.HTTPConflict()
            before=shutil.disk_usage(self.ctl.root).free
            await self.drop_environment(eid)
        return web.json_response({"removed":True,"freed":max(0,shutil.disk_usage(self.ctl.root).free-before)})

    async def capabilities(self, request):
        scope = request.query.get("scope","")
        envs = [{"id":eid,"bytes":size,"ready":bool(ready),"last_used":last} for eid,size,ready,last in self.db.execute(
            """SELECT id,bytes,ready,last_used FROM environments LEFT JOIN environment_sources USING(id)
               WHERE scope=?""", (scope,))]
        return web.json_response({"protocol":1,"development":1,"offline":CAP-1,"network":1,
            "occupied":{"network":int(self.probing)+sum(s["profile"]==NETWORK and not s.get("parked") for s in self.active.values()),
            "offline":sum(s["profile"]!=NETWORK for s in self.active.values())},"max_jobs":CAP,"memory":MEMORY,"temporary":32*1024**2,
            "free":shutil.disk_usage(self.ctl.root).free,"environments":envs,"budget":self.budget,
            "image":await self.docker("image","inspect",self.image,"--format","{{.Id}}")})

    @property
    def budget(self):
        return max(0, int(os.environ.get("TOOL_ENV_BUDGET_MIB","64")))*1024**2

    async def environment(self, state, name, image):
        scope, wheels = state["spec"]["scope"], state["spec"]["wheels"]
        if not wheels:
            return None
        from .sdk_packages import read
        verified=[read(self.ctl.root,sha)[1] for sha in wheels]
        eid = checksum(canonical([scope,image,wheels,"pure-python-v1"]))
        volume = self.prefix+"env-"+eid
        async with self.env_locks.setdefault(scope, asyncio.Lock()):
            if self.db.execute("SELECT 1 FROM environments WHERE id=? AND ready=1",(eid,)).fetchone():
                await self.docker("volume","inspect",volume,"--format","{{.Name}}")
                self.db.execute("INSERT OR REPLACE INTO environment_sources VALUES(?,?,?,?)",
                                (eid,image,json.dumps(wheels),time.time()))
                return volume
            used = self.db.execute("SELECT COALESCE(sum(bytes),0) FROM environments WHERE scope=?",(scope,)).fetchone()[0]
            if used+36*1024**2 > self.budget:
                raise ValueError("environment_budget")
            packages = [base64.b64encode(data).decode() for data in verified]
            self.db.execute("INSERT INTO environments VALUES(?,?,?,0)",(eid,scope,36*1024**2))
            try:
                await self.docker("volume","create","--label",LABEL+"="+self.namespace,volume)
                size = int(await self.docker("run",*limits(name,self.namespace),
                    "-v",volume+":/env","--entrypoint","/usr/bin/python3",image,"-IB","-c",INSTALL,
                    stdin=canonical(packages)))
                if not 0<size<=36*1024**2:
                    raise ValueError("environment_budget")
                self.db.execute("UPDATE environments SET bytes=?,ready=1 WHERE id=?", (size,eid))
                self.db.execute("INSERT OR REPLACE INTO environment_sources VALUES(?,?,?,?)",
                                (eid,image,json.dumps(wheels),time.time()))
            finally:
                await self.remove(name)
                if self.db.execute("SELECT 1 FROM environments WHERE id=? AND ready=0",(eid,)).fetchone():
                    await self.drop_environment(eid)
        return volume

    def get(self, request):
        jid = request.match_info["jid"]
        row = self.db.execute("SELECT status,data,hash FROM jobs WHERE id=?",(jid,)).fetchone()
        if not row:
            raise web.HTTPNotFound()
        return jid, row

    def update(self, jid, status, data=None):
        self.db.execute("UPDATE jobs SET status=?,data=?,updated=? WHERE id=?",
                        (status,canonical(data).decode() if data is not None else None,time.time(),jid))

    async def submit(self, request):
        return await self.reserve(request, TOOL)

    async def probe(self,request):
        """Single-use secure card. Same capacity bound and relay as a running tool."""
        spec=await request.json()
        async with self.lock:
            if self.probing:
                raise web.HTTPTooManyRequests()
            reserved={s["name"]:s["profile"] for s in self.active.values() if not s.get("parked")}
            memory=int(await self.docker("info","--format","{{.MemTotal}}"))
            name=free_slot(self.prefix,await self.containers(),reserved,NETWORK,memory=memory,
                           available=memory,disk=shutil.disk_usage(self.ctl.root).free)
            if not name:
                raise web.HTTPTooManyRequests()
            self.probing=True
        try:
            target={"url":spec["url"],"method":"GET","fields":"[]"}
            result=await self.docker("run","--rm",*limits(name,self.namespace,NETWORK),"--user","65533:65533",
                "--entrypoint","/usr/bin/python3",self.image,"-ISB","-c",NETWORK_WORKER,
                stdin=canonical({"target":target,"authorization":spec["authorization"]}))
            return web.json_response(json.loads(result))
        except (OSError,TimeoutError,RuntimeError,ValueError):
            return web.json_response({"error":"http_result_unknown"})
        finally:
            await self.remove(name)
            self.probing=False

    async def frame(self,request):
        state=self.active.get(request.match_info["jid"],{})
        return web.json_response({"frame":state.get("frame")})

    async def stream(self,state,spec):
        proc=await asyncio.create_subprocess_exec("docker","exec","-i","--user","65533:65533",
            state["container_id"],"/usr/bin/python3","-ISB","-c",NETWORK_WORKER,
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=MAX_FRAME)
        try:
            proc.stdin.write(canonical(spec))
            await proc.stdin.drain()
            proc.stdin.close()
            async with asyncio.timeout(17):
                while line:=await proc.stdout.readline():
                    data=json.loads(line)
                    if not data.get("frame"):
                        return web.json_response(data)
                    state["frame"]=data["frame"]
            raise ValueError
        finally:
            state.pop("frame",None)
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()

    async def exchange(self,request):
        jid=request.match_info["jid"]
        state=self.active.get(jid)
        spec=await request.json()
        if (not state or state["profile"]!=NETWORK or state["cancel"].is_set() or not state.get("matched") or not state["matched"].is_set()
                or state["spec"]["scope"] not in self.ctl.allowed
                or state.get("operation",{}).get("operation") not in {"gateway.http","gateway.media"}
                or spec.pop("sequence",None)!=state["sequence"] or state.get("relayed")==state["sequence"]):
            raise web.HTTPConflict()
        # Never retry an uncertain send. Bind to the container ID, never its reusable slot name.
        state["relayed"]=state["sequence"]
        try:
            if spec.get("media")=="multipart/x-mixed-replace":
                return await self.stream(state,spec)
            raw=await self.docker("exec","-i","--user","65533:65533",state["container_id"],
                "/usr/bin/python3","-ISB","-c",NETWORK_WORKER,stdin=canonical(spec))
            return web.json_response(json.loads(raw))
        except (OSError,TimeoutError,ValueError,RuntimeError):
            return web.json_response({"error":"http_result_unknown"})

    async def develop(self, request):
        # Private controller route. Browser jobs cannot select their resource profile.
        return await self.reserve(request, DEVELOPMENT)

    async def reserve(self, request, profile):
        jid = request.match_info["jid"]
        spec = await request.json()
        if profile==TOOL and isinstance(spec,dict) and spec.pop("network",False) is True:
            profile=NETWORK
        if profile == DEVELOPMENT:
            if not isinstance(spec,dict) or not re.fullmatch(r"sha256:[a-f0-9]{64}",str(spec.get("image",""))):
                raise web.HTTPBadRequest()
            validate({k:v for k,v in spec.items() if k!="image"})
        else:
            validate(spec)
        if not ID.fullmatch(jid) or spec["scope"] not in self.ctl.allowed:
            raise web.HTTPForbidden()
        if profile == DEVELOPMENT and spec["timeout"] > 900:
            raise web.HTTPBadRequest()
        stamp = checksum(canonical(spec if profile == TOOL else ["network" if profile==NETWORK else "development",spec]))
        async with self.lock:
            existing = self.db.execute("SELECT hash,status FROM jobs WHERE id=?",(jid,)).fetchone()
            if existing:
                if stamp != existing[0]:
                    raise web.HTTPConflict()
                return web.json_response({"status":existing[1]})
            if profile==NETWORK and len(self.active)>=CAP+12:
                raise web.HTTPTooManyRequests()
            live = await self.containers()
            # Fixed slot names also bound capacity if a delayed daemon request outlives its client.
            reserved = {s["name"]:s["profile"] for s in self.active.values() if not s.get("parked")}
            if self.probing:
                reserved[self.prefix+str(CAP-1)]=NETWORK
            memory = int(await self.docker("info","--format","{{.MemTotal}}"))
            meminfo = Path("/proc/meminfo")
            free = memory
            if meminfo.exists():
                free = next((int(line.split()[1])*1024 for line in meminfo.read_text().splitlines()
                             if line.startswith("MemAvailable:")), memory)
            name = free_slot(self.prefix, live, reserved, profile, memory=memory, available=free,
                             disk=shutil.disk_usage(self.ctl.root).free)
            if name is None or self.db.execute("SELECT count(*) FROM jobs WHERE data IS NOT NULL").fetchone()[0]>=128:
                raise web.HTTPTooManyRequests()
            self.db.execute("INSERT INTO jobs VALUES(?,?,?,'preparing',NULL,?)",(jid,stamp,spec["scope"],time.time()))
            state = {"name":name,"profile":profile,"spec":spec,"cancel":asyncio.Event(),"inbox":asyncio.Queue(1),"sequence":0}
            self.active[jid] = state
            state["task"] = asyncio.create_task(self.supervise(jid,state))
        return web.json_response({"status":"preparing"})

    async def supervise(self, jid, state):
        status, data = "failed", {"error":"isolation_failed"}
        cancel = asyncio.create_task(state["cancel"].wait())
        task = asyncio.create_task(self.run_steps(jid,state))
        try:
            done,_ = await asyncio.wait([task,cancel], return_when=asyncio.FIRST_COMPLETED)
            if task in done and not state["cancel"].is_set():
                data = task.result()
                status = "failed" if "error" in data else "completed"
            else:
                status, data = "cancelled", None
        except TimeoutError:
            status, data = "timeout", None
        except (ValueError, RuntimeError, OSError, EOFError, KeyError, TypeError) as exc:
            if str(exc) in {"operation_changed","package_not_approved","environment_budget","output_limit","invalid_result"}:
                data = {"error":str(exc)}
        finally:
            cancel.cancel()
            if not state.get("provisioning"):
                task.cancel()
            await asyncio.gather(task,cancel,return_exceptions=True)
            if not state.get("parked"):
                await self.remove(state["name"])
            if state["spec"]["scope"] not in self.ctl.allowed:
                status, data = "cancelled", None
            self.update(jid,status,data)
            self.active.pop(jid,None)

    async def run_steps(self,jid,state):
        # Release the slot before asking for consent. Keep only an in-memory transcript of
        # bridge calls, never secrets or a running process. A changed prefix fails closed.
        state.update(history=[],resume=asyncio.Event(),matched=asyncio.Event())
        while True:
            result=await self.execute(jid,state)
            if result is not None or state["cancel"].is_set():
                return result
            await self.remove(state["name"])
            state["parked"]=True
            state["resume"].clear()
            state["matched"].clear()
            state["operation"]=state.pop("pause_at")
            async with asyncio.timeout(max(0,state["deadline"]-time.monotonic())):
                await state["resume"].wait()

    async def resume(self,request):
        state=self.active.get(request.match_info["jid"])
        body=await request.json()
        async with self.lock:
            if (not state or not state.get("parked") or state["cancel"].is_set()
                    or state["spec"]["scope"] not in self.ctl.allowed or state["sequence"]!=body.get("sequence")):
                raise web.HTTPConflict()
            if self.probing:
                raise web.HTTPTooManyRequests()
            reserved={s["name"]:s["profile"] for s in self.active.values() if not s.get("parked")}
            memory=int(await self.docker("info","--format","{{.MemTotal}}"))
            if not free_slot(self.prefix,await self.containers(),reserved,NETWORK,memory=memory,
                             available=memory,disk=shutil.disk_usage(self.ctl.root).free):
                raise web.HTTPTooManyRequests()
            state["parked"]=False
            state["resume"].set()
        async with asyncio.timeout(30):
            while not state["matched"].is_set():
                if state["task"].done() or state["cancel"].is_set():
                    raise web.HTTPConflict()
                await asyncio.sleep(.05)
        return web.json_response({"status":"matched"})

    async def execute(self, jid, state):
        name, spec = state["name"],state["spec"]
        # Finish bounded Docker creation before releasing the name on cancellation.
        state["provisioning"] = True
        image = await self.docker("image","inspect",self.image,"--format","{{.Id}}")
        if state["profile"] == DEVELOPMENT and image != spec["image"]:
            raise ValueError("image_changed")
        if state.setdefault("image",image)!=image:
            raise ValueError("image_changed")
        volume = await self.environment(state,name,image)
        if state["cancel"].is_set():
            return
        mount = ["-v",volume+":/env:ro"] if volume else []
        python = "/env/bin/python3" if volume else "/usr/bin/python3"
        worker=["-ISB","-u","-c",NETWORK_GUARD+"\n"+WORKER] if state["profile"]==NETWORK else ["-I","-B","-u","-c",WORKER]
        state["container_id"]=await self.docker("create",*limits(name,self.namespace,state["profile"]),"--user","65534:65534",*mount,
                          "--entrypoint",python,image,*worker)
        state["provisioning"] = False
        if state["cancel"].is_set():
            return
        if "payload" not in state:
            self.update(jid,"ready")
            state["payload"]=await asyncio.wait_for(state["inbox"].get(),30)
        payload=state["payload"]
        if state["profile"] == DEVELOPMENT and payload.get("bridge") is not False:
            raise ValueError("invalid_development_payload")
        if checksum(canonical(payload)) != spec["payload_hash"] or spec["scope"] not in self.ctl.allowed:
            raise ValueError("input_changed")
        proc = await asyncio.create_subprocess_exec("docker","start","-ai",name,stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=MAX_FRAME)
        try:
            state.setdefault("started",time.time())
            state.setdefault("deadline",time.monotonic()+spec["timeout"])
            self.update(jid,"running")
            replay=iter(state["history"].copy())
            pending=state.get("operation")
            async with asyncio.timeout(max(0,state["deadline"]-time.monotonic())):
                total, result, reply = 0, None, payload
                while True:
                    proc.stdin.write(canonical(reply)+b"\n")
                    await proc.stdin.drain()
                    line = await proc.stdout.readline()
                    total += len(line)
                    if total>MAX_STREAM or len(line)>MAX_FRAME:
                        raise ValueError("output_limit")
                    frame = json.loads(line)
                    prior=next(replay,None)
                    if prior:
                        if canonical(frame)!=prior[0]:
                            raise ValueError("operation_changed")
                        reply=prior[1]
                        continue
                    if pending:
                        if canonical(frame)!=canonical(pending):
                            raise ValueError("operation_changed")
                        state["matched"].set()
                        pending=None
                        reply=await state["inbox"].get()
                        state["history"].append((canonical(frame),reply))
                        continue
                    if not isinstance(frame,dict):
                        raise ValueError("invalid_result")
                    if set(frame)=={"result"} and isinstance(frame["result"],dict):
                        result = frame["result"]
                        canonical(result)
                        proc.stdin.close()
                        if await proc.stdout.read(1) or await proc.wait():
                            raise ValueError("invalid_result")
                        return result
                    if (not payload["bridge"] or set(frame)!={"operation","arguments"}
                            or not isinstance(frame["operation"],str) or not isinstance(frame["arguments"],dict)
                            or state["sequence"]>=128):
                        raise ValueError("invalid_result")
                    state["sequence"] += 1
                    if state["profile"]==NETWORK and frame["operation"] in ("gateway.http","gateway.media"):
                        if sum(len(r[0])+len(canonical(r[1])) for r in state["history"])>MAX_STREAM:
                            raise ValueError("output_limit")
                        state["pause_at"]=frame
                        return None
                    state["operation"] = frame
                    reply = await state["inbox"].get()
                    if state["profile"]==NETWORK:
                        state["history"].append((canonical(frame),reply))
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()

    async def status(self,request):
        jid,(status,data,_) = self.get(request)
        state = self.active.get(jid,{})
        return web.json_response({"status":status,"data":json.loads(data) if data else None,
            "operation":state.get("operation"),"sequence":state.get("sequence"),"started":state.get("started")})

    async def send(self,request):
        jid,(status,_,_) = self.get(request)
        state = self.active.get(jid)
        body = await request.json()
        if (not state or state.get("parked") or status not in ("ready","running") or state["inbox"].full()
                or body.get("sequence")!=state["sequence"] or state.get("sent")==state["sequence"]
                or (status=="running" and not state.get("operation"))):
            raise web.HTTPConflict()
        state["sent"] = state["sequence"]
        state.pop("operation",None)
        state["inbox"].put_nowait(body["value"])
        return web.json_response({"ok":True})

    async def cancel(self,request):
        jid,(status,_,_) = self.get(request)
        if jid in self.active:
            self.active[jid]["cancel"].set()
        return web.json_response({"status":status})

    async def outstanding(self,request):
        # Only identifiers cross the socket during recovery, never stale output.
        return web.json_response({"pending":[row[0] for row in self.db.execute(
            "SELECT id FROM jobs WHERE data IS NOT NULL LIMIT 128")]})

    async def ack(self,request):
        jid,(status,_,_) = self.get(request)
        if status not in FINISHED:
            raise web.HTTPConflict()
        self.update(jid,status)
        return web.json_response({"status":status})

    def register(self, app):
        from .extension_registry import Registry
        Registry(self).register(app)
        from . import sdk_packages
        sdk_packages.register(self,app)
        app.on_startup.append(self.open)
        app.on_shutdown.append(self.close)
        app.router.add_get("/capabilities",self.capabilities)
        app.router.add_post("/environments/{eid}/delete",self.remove_environment)
        app.router.add_get("/jobs",self.outstanding)
        app.router.add_get("/jobs/{jid}/frame",self.frame)
        app.router.add_post("/jobs/{jid}/resume",self.resume)
        app.router.add_post("/jobs/{jid}/exchange",self.exchange)
        app.router.add_post("/network/probe",self.probe)
        app.router.add_put("/jobs/{jid}",self.submit)
        app.router.add_put("/development/{jid}",self.develop)
        app.router.add_get("/jobs/{jid}",self.status)
        for action in ("send","cancel","ack"):
            app.router.add_post("/jobs/{jid}/"+action,getattr(self,action))
