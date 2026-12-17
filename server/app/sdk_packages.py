"""Controller-local wheel inbox. No URL supplied by a tool is ever fetched."""
import asyncio
import hashlib
import io
import json
import re
import zipfile
from email.parser import BytesParser
from urllib.parse import urlsplit

from aiohttp import web


def read(root, digest, pending=False):
    if not re.fullmatch("[a-f0-9]{64}",digest):
        raise ValueError("package_not_approved")
    path=root/("pending-wheels" if pending else "approved-wheels")/(digest+".whl")
    if path.is_symlink() or not path.is_file() or path.stat().st_size>4194304:
        raise ValueError("package_not_approved")
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError("package_not_approved")
    return path,data


def inspect(root,digest,pending=False):
    path,data=read(root,digest,pending)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        items=z.infolist()
        if len(items)>4096 or sum(i.file_size for i in items)>33554432:
            raise ValueError
        modules=set()
        for item in items:
            name=item.filename
            if (name.startswith("/") or "\\" in name or ".." in name.split("/")
                    or name.endswith((".pth",".so",".pyc",".dll",".pyd"))
                    or name in ("sitecustomize.py","usercustomize.py") or item.flag_bits&1):
                raise ValueError
            module=name.split("/")[0].removesuffix(".py")
            if module.isidentifier() and not module.startswith("_"):
                modules.add(module)
        meta,=[i.filename for i in items if re.fullmatch(r"[^/]+\.dist-info/METADATA",i.filename)]
        info=BytesParser().parsebytes(z.read(meta))
        wheel=BytesParser().parsebytes(z.read(meta[:-8]+"WHEEL"))
        if (wheel.get("Root-Is-Purelib")!="true" or "py3-none-any" not in wheel.get_all("Tag",[])
                or not all(re.fullmatch(r"[\w.+!-]{1,96}",info.get(k,"")) for k in ("Name","Version"))
                or z.testzip() is not None):
            raise ValueError
    side=path.with_suffix(".json")
    if side.is_symlink() or side.stat().st_size>4096:
        raise ValueError
    metadata=json.loads(side.read_text())
    source=metadata["source"]
    url=urlsplit(source)
    if (url.scheme!="https" or not url.hostname or url.username is not None or url.query or url.fragment
            or not all(isinstance(metadata[k],str) and metadata[k].isprintable() and
                       1<=len(metadata[k])<=512 for k in ("reason","source","tests"))):
        raise ValueError
    return dict(digest=digest,modules=sorted(modules),name=info["Name"],version=info["Version"],
                bytes=len(data),source=source,reason=metadata["reason"],tests=metadata["tests"])


def listing(root,pending=False):
    result=[]
    for path in sorted((root/("pending-wheels" if pending else "approved-wheels")).glob("*.whl")):
        try:
            if not pending or not (root/"approved-wheels"/path.name).is_file():
                result.append(inspect(root,path.stem,pending))
        except (ValueError,OSError,TypeError,AttributeError,KeyError,RuntimeError,zipfile.BadZipFile):
            continue
    return result


def approve(root,review):
    digest=review["digest"]
    item=inspect(root,digest,True)
    if item!=review:
        raise ValueError
    _,data=read(root,digest,True)
    dest=root/"approved-wheels"
    dest.mkdir(mode=0o700,exist_ok=True)
    for ext,content in ((".json",json.dumps(item).encode()),(".whl",data)):
        tmp=dest/(digest+ext+".tmp")
        tmp.write_bytes(content)
        tmp.replace(dest/(digest+ext))
    return item


def register(pool,app):
    root=pool.ctl.root

    async def catalog(request):
        result={"items":await asyncio.to_thread(listing,root,request.query.get("pending")=="1")}
        if request.query.get("tool")=="1":
            marker=await pool.docker("image","inspect",pool.image,"--format",
                                     '{{with .Config.Labels}}{{index . "local.marui.media"}}{{end}}')
            result["tool_modules"]=["av","PIL"] if marker=="pyav-pillow-v1" else []
        return web.json_response(result)

    async def promote(request):
        item=await request.json()
        async with pool.lock:
            try:
                return web.json_response(await asyncio.to_thread(approve,root,item))
            except (ValueError,OSError,TypeError,AttributeError,KeyError,RuntimeError,zipfile.BadZipFile):
                return web.json_response({"status":"changed"})

    app.router.add_get("/packages",catalog)
    app.router.add_post("/packages",promote)


async def tool_inventory(runtime):
    if not getattr(runtime,"http",None):
        return {"packages":[],"tool_modules":[]}
    result=await runtime.api("GET","/packages?tool=1")
    return {"packages":public_packages(result),"tool_modules":result.get("tool_modules",[])}


def public_packages(result):
    return [{k:item[k] for k in ("digest","name","version","modules","bytes")} for item in result.get("items",[])]


async def available(runtime):
    if not getattr(runtime,"http",None):
        return []
    return public_packages(await runtime.api("GET","/packages"))
