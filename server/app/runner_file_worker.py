"""Standalone guest program. Only the fixed source crosses the shell, all inputs arrive on stdin."""
import base64
import ctypes
import errno
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import uuid
import zipfile
from contextlib import contextmanager, suppress

LIMIT = 16 * 1024**2
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
TRASH = ".marui-trash"
PROTECT = "user.marui.protect"
SDK=False
root = os.open("/workspace", DIR)


class Failure(Exception):
    pass


def check(condition, reason="invalid_runner_path"):
    if not condition:
        raise Failure(reason)


def parts(path):
    check(isinstance(path,str) and 0<len(path)<=1200 and path.isprintable() and "\\" not in path)
    result=path.split("/")
    check(len(result)<=48 and all(p not in ("",".","..") and len(p.encode())<=255
                                  and not p.startswith(".marui-") for p in result))
    return result


def child(path,name):
    return path+"/"+name if path else name


@contextmanager
def directory(names, start=root, create=False):
    fd=os.dup(start)
    try:
        for name in names:
            if create:
                with suppress(FileExistsError):
                    os.mkdir(name,0o700,dir_fd=fd)
            nxt=os.open(name,DIR,dir_fd=fd)
            os.close(fd)
            fd=nxt
        yield fd
    finally:
        os.close(fd)


def stat_at(fd,name):
    st=os.stat(name,dir_fd=fd,follow_symlinks=False)
    check(stat.S_ISDIR(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_nlink==1),"runner_link_blocked")
    return st


def stamp(st):
    return hashlib.sha256(repr((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)).encode()).hexdigest()


def checked(fd,name,token):
    st=stat_at(fd,name)
    check(stamp(st)==token,"runner_changed")
    return st


@contextmanager
def opened(fd,name,token):
    target=os.open(name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=fd)
    try:
        check(stamp(os.fstat(target))==token,"runner_changed")
        yield target
    finally:
        os.close(target)


def protected(fd,name,token):
    with opened(fd,name,token) as handle:
        with suppress(OSError,AttributeError):
            return os.getxattr(handle,PROTECT)==b"1"
    return False


def read(fd,name,token,maximum=LIMIT):
    st=checked(fd,name,token)
    check(stat.S_ISREG(st.st_mode) and (SDK or st.st_size<=maximum),"runner_size_limit")
    with opened(fd,name,token) as handle, os.fdopen(handle,"rb",closefd=False) as stream:
        data=stream.read() if SDK else stream.read(maximum+1)
        check(len(data)==st.st_size and stamp(os.fstat(handle))==token,"runner_changed")
        return data


def write(fd,name,data,mode=0o600):
    handle=os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,mode,dir_fd=fd)
    with os.fdopen(handle,"wb") as stream:
        stream.write(data)


def rename(src,name,dest,target,exchange=False):
    # Fail closed when exclusive rename is unavailable. Linux guest and macOS test host.
    lib=ctypes.CDLL(None,use_errno=True)
    if sys.platform=="darwin":
        result=lib.renameatx_np(src,os.fsencode(name),dest,os.fsencode(target),2 if exchange else 4)
    else:
        result=lib.renameat2(src,os.fsencode(name),dest,os.fsencode(target),2 if exchange else 1)
    if result:
        raise OSError(ctypes.get_errno(),"rename")


def free():
    v=os.fstatvfs(root)
    return v.f_bavail*v.f_frsize


def reserve(size):
    check(size<=LIMIT or SDK,"runner_size_limit")
    check(free()>=size+1024**2,"runner_no_space")


@contextmanager
def staging(fd,target):
    temp=".marui-stage-"+uuid.uuid4().hex
    os.mkdir(temp,0o700,dir_fd=fd)
    try:
        with directory([temp],fd) as work:
            yield work
            if target:
                rename(work,"data",fd,target)
    finally:
        # shutil.rmtree uses fd-relative traversal on supported Linux guests.
        if shutil.rmtree.avoids_symlink_attacks:
            shutil.rmtree(temp,dir_fd=fd)


def inspect(fd,name,token,visit=None,*,automatic=False):
    h=hashlib.sha256()
    files=folders=size=0

    def walk(parent,key,relative,depth):
        nonlocal files,folders,size
        check(depth<=48 and files+folders<20000,"runner_size_limit")
        st=stat_at(parent,key)
        if automatic:
            with opened(parent,key,stamp(st)) as handle:
                try:
                    check(os.getxattr(handle,PROTECT)!=b"1","runner_protected")
                except OSError as exc:
                    check(exc.errno is not None and exc.errno in (getattr(errno,"ENODATA",None),getattr(errno,"ENOATTR",None)),
                          "runner_protected")
        h.update(json.dumps([relative,stamp(st)]).encode())
        if stat.S_ISDIR(st.st_mode):
            folders+=1
            if visit:
                visit(parent,key,relative,st)
            with directory([key],parent) as sub:
                check(stamp(os.fstat(sub))==stamp(st),"runner_changed")
                for subname in sorted(os.listdir(sub)):
                    parts(subname)
                    walk(sub,subname,relative+"/"+subname,depth+1)
        else:
            files+=1
            size+=st.st_size
            if visit:
                check(size<=LIMIT or SDK,"runner_size_limit")
                visit(parent,key,relative,st)
        checked(parent,key,stamp(st))

    checked(fd,name,token)
    walk(fd,name,name,0)
    return dict(files=files,folders=folders,bytes=size,tree=h.hexdigest())


def unpack(data,dest):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        check(0<len(entries)<=2000,"runner_size_limit")
        reserve(sum(e.file_size for e in entries))
        actual=0
        seen=set()
        for e in entries:
            path=e.filename[:-1] if e.is_dir() else e.filename
            names=parts(path)
            kind=stat.S_IFMT(e.external_attr>>16)
            check(e.orig_filename==e.filename and path.casefold() not in seen and not e.flag_bits&1
                  and kind in (0,stat.S_IFDIR if e.is_dir() else stat.S_IFREG),"invalid_runner_zip")
            seen.add(path.casefold())
            with directory(names if e.is_dir() else names[:-1],dest,True) as sub:
                if not e.is_dir():
                    with archive.open(e) as stream:
                        raw=stream.read(LIMIT-actual+1)
                    actual+=len(raw)
                    check(actual<=LIMIT and len(raw)==e.file_size,"runner_size_limit")
                    write(sub,names[-1],raw)


def trash_info(fd):
    info=json.loads(read(fd,"meta",stamp(stat_at(fd,"meta")),8192))
    parts(info["path"])
    return info["path"]


@contextmanager
def source(item):
    if "trash" in item:
        key=item["trash"]
        check(re.fullmatch("[0-9a-f]{32}",key))
        with directory([TRASH,key]) as sub:
            original=trash_info(sub)
            check(original==item["path"],"runner_changed")
            yield sub,"data",original
    else:
        names=parts(item["path"])
        with directory(names[:-1]) as fd:
            yield fd,names[-1],item["path"]


def describe(fd,key,path,trash=None):
    st=stat_at(fd,key)
    token=stamp(st)
    value=dict(name=path.split("/")[-1],path=path,directory=stat.S_ISDIR(st.st_mode),
               size=st.st_size,modified=st.st_mtime,token=token,protected=protected(fd,key,token))
    if trash:
        value["trash"]=trash
    return value


def capacity():
    v=os.fstatvfs(root)
    return dict(total=v.f_blocks*v.f_frsize, used=(v.f_blocks-v.f_bfree)*v.f_frsize,
                free=v.f_bavail*v.f_frsize)


def listing(args):
    path=args.get("path","")
    trash=args.get("trash",False)
    rows=[]
    try:
        with directory([TRASH] if trash else parts(path) if path else []) as fd,os.scandir(fd) as items:
            for i,entry in enumerate(items):
                check(i<20000,"runner_size_limit")
                key=entry.name
                try:
                    if trash:
                        check(re.fullmatch("[0-9a-f]{32}",key))
                        with directory([key],fd) as box:
                            row=describe(box,"data",trash_info(box),key)
                    else:
                        parts(key)
                        row=describe(fd,key,child(path,key))
                    if args.get("q","").casefold() in row["name"].casefold():
                        rows.append(row)
                except (Failure,OSError,ValueError,KeyError,TypeError):
                    continue
    except FileNotFoundError:
        if not trash:
            raise
    sort=args.get("sort","name")
    rows.sort(key=lambda f:(not f["directory"],f["name"].casefold() if sort=="name" else -f[sort],f["name"]))
    offset=args.get("offset",0)
    return dict(files=rows[offset:offset+100],count=len(rows),**capacity())


def operate(args):
    action=args["action"]
    item=args.get("item",{})
    if action=="capacity":
        return capacity()
    if action=="workspace":
        # A snapshot of root entries, including content stamps for nested trees.
        rows=[]
        skipped=0
        for key in sorted(os.listdir(root)):
            if key==TRASH:
                continue
            if len(rows)>=20000:
                raise Failure("runner_size_limit")
            try:
                parts(key)
                entry=describe(root,key,key)
                info=inspect(root,key,entry["token"],automatic=True)
                rows.append(dict(path=key,token=entry["token"],tree=info["tree"],size=info["bytes"]))
            except (Failure,OSError,AttributeError):
                skipped+=1
        return dict(files=rows, skipped=skipped)
    if action=="usage":
        groups={}
        skipped=0
        other=0
        for name in os.listdir(root):
            if name.startswith(".marui-stage-"):
                continue
            try:
                if name!=TRASH:
                    parts(name)
                st=stat_at(root,name)
                if stat.S_ISDIR(st.st_mode):
                    info=inspect(root,name,stamp(st))
                    groups[name]=info["bytes"]
                else:
                    other+=st.st_size
            except (Failure,OSError):
                skipped+=1
            if len(groups)>=200:
                skipped+=1
                break
        return dict(groups=groups,skipped=skipped,other=other)
    if action=="list":
        return listing(args)
    if action in ("mkdir","upload","zip"):
        target=parts(args["target"])
        with directory(target[:-1]) as dest:
            if action=="mkdir":
                os.mkdir(target[-1],0o700,dir_fd=dest)
                return {}
            if action=="upload":
                data=base64.b64decode(args["content"],validate=True)
            else:
                output=io.BytesIO()
                remaining=LIMIT
                count=0
                names=set()
                with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
                    def pack(fd,key,rel,st):
                        nonlocal remaining,count
                        count+=1
                        check(count<=2000 and rel.casefold() not in names,"runner_size_limit")
                        names.add(rel.casefold())
                        if stat.S_ISDIR(st.st_mode):
                            archive.writestr(rel+"/",b"")
                        else:
                            remaining-=st.st_size
                            check(remaining>=0,"runner_size_limit")
                            archive.writestr(rel,read(fd,key,stamp(st)))
                    for selected in args["items"]:
                        check("trash" not in selected)
                        with source(selected) as (fd,key,path):
                            inspect(fd,key,selected["token"],pack)
                data=output.getvalue()
            reserve(len(data))
            with staging(dest,target[-1]) as work:
                write(work,"data",data)
        return {}

    with source(item) as (fd,key,path):
        token=item["token"]
        st=checked(fd,key,token)
        check(("trash" in item)==(action in ("restore","purge")) or action=="inspect")
        if action=="read":
            return {"content":base64.b64encode(read(fd,key,token,args.get("_chat_limit",LIMIT))).decode()}
        if action=="inspect":
            return inspect(fd,key,token)
        if action=="protect":
            with opened(fd,key,token) as handle:
                os.setxattr(handle,PROTECT,b"1" if args["protected"] else b"0")
            return {}
        if action=="edit":
            check(stat.S_ISREG(st.st_mode) and (SDK or st.st_size<=1024**2),"runner_size_limit")
            data=args["content"].encode()
            check(SDK or len(data)<=1024**2,"runner_size_limit")
            reserve(len(data))
            with staging(fd,None) as work:
                write(work,"data",data,st.st_mode&0o777)
                if protected(fd,key,token):
                    with opened(work,"data",stamp(stat_at(work,"data"))) as handle:
                        os.setxattr(handle,PROTECT,b"1")
                checked(fd,key,token)
                rename(work,"data",fd,key,True)
                old=os.stat("data",dir_fd=work,follow_symlinks=False)
                if (old.st_dev,old.st_ino,old.st_mtime_ns)!=(st.st_dev,st.st_ino,st.st_mtime_ns):
                    rename(work,"data",fd,key,True)
                    raise Failure("runner_changed")
            return {}
        if action in ("trash","purge","move","restore"):
            check(args.get("tree")==inspect(fd,key,token,automatic=bool(args.get("automatic")))["tree"],"runner_changed")
        if action=="trash":
            with directory([TRASH],create=True) as bin_fd:
                uid=uuid.uuid4().hex
                os.mkdir(uid,0o700,dir_fd=bin_fd)
                with directory([uid],bin_fd) as box:
                    write(box,"meta",json.dumps({"path":path}).encode())
                    checked(fd,key,token)
                    rename(fd,key,box,"data")
                    result={"trash":uid}
                    if args.get("track"):
                        try:
                            current=stamp(stat_at(box,"data"))
                            summary=inspect(box,"data",current,automatic=True)
                            result.update(token=current,tree=summary["tree"])
                        except (OSError,Failure,AttributeError):
                            pass  # Retain unclassified or protected trees for manual handling.
                return result
        if action=="purge":
            check(args.get("confirm")=="permanent","runner_confirm_required")
            checked(fd,key,token)
            if stat.S_ISDIR(st.st_mode):
                check(shutil.rmtree.avoids_symlink_attacks)
                shutil.rmtree(key,dir_fd=fd)
            else:
                os.unlink(key,dir_fd=fd)
        else:
            target=parts(args["target"])
            check(not args["target"].startswith(path+"/") or action=="restore")
            with directory(target[:-1]) as dest:
                if action in ("move","restore"):
                    checked(fd,key,token)
                    rename(fd,key,dest,target[-1])
                elif action in ("copy","unzip"):
                    size=inspect(fd,key,token)["bytes"]
                    reserve(size)
                    with staging(dest,target[-1]) as work:
                        if action=="unzip":
                            with directory(["data"],work,True) as extracted:
                                unpack(read(fd,key,token),extracted)
                        else:
                            def copy(parent,name,rel,info):
                                names=["data",*rel.split("/")[1:]]
                                with directory(names[:-1],work) as sub:
                                    if stat.S_ISDIR(info.st_mode):
                                        os.mkdir(names[-1],0o700,dir_fd=sub)
                                    else:
                                        with opened(parent,name,stamp(info)) as src:
                                            dst=os.open(names[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,info.st_mode&0o777,dir_fd=sub)
                                            with os.fdopen(src,'rb',closefd=False) as source_file, os.fdopen(dst,'wb') as dest_file:
                                                shutil.copyfileobj(source_file,dest_file,1024*1024)
                            inspect(fd,key,token,copy)
                else:
                    raise Failure("invalid_runner_action")
        if "trash" in item:
            os.unlink("meta",dir_fd=fd)
            with directory([TRASH]) as trash_fd:
                os.rmdir(item["trash"],dir_fd=trash_fd)
    return {}


if __name__=="__main__":
    try:
        request=json.load(sys.stdin)
        SDK=request.pop("_sdk",False) is True
        fcntl.flock(root,fcntl.LOCK_EX)
        before=free()
        response=operate(request)
        response["freed"]=max(0,free()-before)
    except Failure as error:
        response={"error":str(error)}
    except OSError as error:
        response={"error":{errno.EEXIST:"runner_conflict",errno.ENOTEMPTY:"runner_conflict",
                           errno.ENOENT:"runner_changed",errno.ENOSPC:"runner_no_space"}.get(error.errno,"runner_path_unavailable")}
    except (zipfile.BadZipFile,NotImplementedError,RuntimeError,EOFError,ValueError,TypeError,KeyError):
        response={"error":"invalid_runner_request"}
    json.dump(response,sys.stdout,ensure_ascii=False)
