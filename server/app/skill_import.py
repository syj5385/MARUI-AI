"""Read portable skill packages in memory and preserve opaque assets byte for byte."""
import ast
import base64
import hashlib
import json
import io
import os
import re
import stat
import zipfile
import zlib
from pathlib import PurePosixPath

import yaml

LIMIT = 600_000
MAX_FILE = 64_000


def valid_path(name):
    path = PurePosixPath(name)
    if (not name or not name.isprintable() or "\\" in name or path.is_absolute()
            or ":" in name or ".." in path.parts or str(path) != name or not path.parts or len(name) > 400):
        raise ValueError("invalid_skill_path")


def zip_entries(raw):
    if len(raw) > LIMIT:
        raise ValueError("skill_import_limit")
    files = []
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len({entry.filename.rstrip("/").casefold() for entry in entries})!=len(entries):
            raise ValueError("duplicate_skill_path")
        if len(entries) > 100:
            raise ValueError("skill_import_limit")
        for entry in entries:
            if entry.orig_filename != entry.filename:
                raise ValueError("invalid_skill_path")
            name = entry.filename.rstrip("/")
            valid_path(name)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                raise ValueError("invalid_skill_archive")
            if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("invalid_skill_archive")
            if entry.is_dir() or name.startswith("__MACOSX/") or name.split("/")[-1] == ".DS_Store":
                continue
            total += entry.file_size
            if total > LIMIT or entry.file_size > MAX_FILE or len(files) >= 26:
                raise ValueError("skill_import_limit")
            files.append((name, archive.read(entry)))
    return files


class FrontMatter(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("yaml_alias")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value) or not all(isinstance(k,str) for k in result):
            raise ValueError("invalid_yaml_keys")
        return result


def metadata(main):
    lines = main.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    try:
        end = lines.index("---", 1)
        doc = yaml.load("\n".join(lines[1:end]), Loader=FrontMatter)
        if not isinstance(doc, dict) or any(not isinstance(doc.get(k,""),str) for k in ("name","description")):
            raise ValueError
        return doc
    except (ValueError, yaml.YAMLError, RecursionError, TypeError) as exc:
        raise ValueError("invalid_skill_yaml") from exc


def raw_file(file, stored=False):
    content = file["content"]
    if not file.get("encoding"):
        if file.get("sha256") or (len(content)>16000 and not file["path"].startswith("scripts/")):
            raise ValueError("skill_import_limit")
        return content.encode()
    data = base64.b64decode(content, validate=True)
    if len(data)>MAX_FILE or (stored and (not file["path"].startswith(("assets/","references/"))
            or file.get("sha256") != hashlib.sha256(data).hexdigest())):
        raise ValueError("invalid_skill_asset")
    return data


def discover(files):
    entries = {}
    for item in files:
        path = item["path"]
        if not re.fullmatch(r"scripts/[A-Za-z0-9_-]{1,64}\.py",path):
            continue
        tree = ast.parse(item["content"])
        defs = [f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=="run"]
        if len(defs)!=1:
            continue
        args = defs[0].args
        if len(args.args)+len(args.posonlyargs)!=1 or args.kwonlyargs or args.vararg or args.kwarg:
            continue
        entries[PurePosixPath(path).stem] = {"path":path,"input_schema":{"type":"object"}}
    return entries


def package(entries, label):
    roots = [path for path, _ in entries if path.split("/")[-1] == "SKILL.md"]
    if len(roots) != 1 or roots[0].count("/") > 1 or len(entries)>26:
        raise ValueError("skill_main_required")
    prefix = roots[0][:-len("SKILL.md")]
    files, seen, total = [], set(), 0
    for path, raw in entries:
        valid_path(path)
        if not path.startswith(prefix) or path.casefold() in seen:
            raise ValueError("invalid_skill_path")
        seen.add(path.casefold())
        name = path[len(prefix):]
        data = raw.encode() if isinstance(raw,str) else raw
        total += len(data)
        if len(data)>MAX_FILE or total>LIMIT:
            raise ValueError("skill_import_limit")
        if name=="SKILL.md":
            main = data.decode("utf-8-sig")
        elif name.startswith(("assets/","references/")) and (
                name.startswith("assets/") or b"\0" in data or len(data)>16000 or not is_text(data)):
            files.append({"path":name,"content":base64.b64encode(data).decode(),"encoding":"base64",
                          "sha256":hashlib.sha256(data).hexdigest()})
        else:
            files.append({"path":name,"content":data.decode("utf-8")})
    meta = metadata(main)
    if not any(f["path"]=="scripts.json" for f in files):
        inferred = discover(files)
        if inferred:
            files.append({"path":"scripts.json","content":json.dumps(inferred,ensure_ascii=False)})
    return {"name": meta.get("name") or prefix.rstrip("/") or label, "content":main, "files":files}


def is_text(data):
    try:
        data.decode("utf-8")
        return True
    except UnicodeError:
        return False


def export(owner, skill, tid=None):
    from . import tool_history
    title, main, files = skill["name"], skill["content"], skill["files"]
    if tid:
        item = tool_history.target(owner,{"skills":[skill]},tid)
        if not item:
            raise ValueError
        title = item.name
        files = [f for f in files if f["path"] in tool_history.sources(item.entry)]
        files.append({"path":"scripts.json","content":json.dumps({title:item.entry},ensure_ascii=False)})
        requirements = item.entry.get("operations",[])
        main = str(item.entry.get("description") or title)+"\n\n"
        if requirements:
            main += "Requires Marui Gateway SDK: "+", ".join(requirements)
        else:
            main += "Import `run` from `"+item.entry["path"]+"` and call it with a JSON object.\n"
            main += "Input schema: "+json.dumps(item.entry["input_schema"],ensure_ascii=False)
        tests = item.entry.get("tests") or []
        if tests and "expected" in tests[0]:
            main += "\nExample input: "+json.dumps(tests[0]["input"],ensure_ascii=False)
            main += "\nExpected output: "+json.dumps(tests[0]["expected"],ensure_ascii=False)
        if item.entry.get("wheels"):
            main += "\nRequires the approved packages listed in scripts.json."
    slug = re.sub("[^a-z0-9]+","-",title.lower()).strip("-")[:63].rstrip("-") or "portable-skill"
    meta=metadata(main)
    if not meta:
        main = "---\nname: "+slug+"\ndescription: "+json.dumps(title,ensure_ascii=False)+"\n---\n"+main
    else:
        original_name=meta.get("name","")
        if re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*",original_name) and len(original_name)<=64:
            slug=original_name
        if not meta.get("name") and "name" not in meta:
            main=main.replace("---","---\nname: "+slug,1)
        if "description" not in meta:
            main=main.replace("---","---\ndescription: "+json.dumps(title,ensure_ascii=False),1)
    output = io.BytesIO()
    with zipfile.ZipFile(output,"w",zipfile.ZIP_DEFLATED) as archive:
        for f in [{"path":"SKILL.md","content":main},*files]:
            path = f["path"]
            valid_path(path)
            if any(part.lower() in {"keys",".git",".venv","venv","__pycache__","credentials","secrets","outputs","logs"}
                   or part.lower().startswith(".env") or part.lower().endswith((".pem",".key",".sqlite3",".p12"))
                   for part in path.split("/")):
                raise ValueError("sensitive_path")
            raw = raw_file(f,stored=True)
            if re.search(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:sk-|ghp_|AKIA)[a-zA-Z0-9_-]{18,}|(?i:api[_-]?key|password|access_token)\s*[:=]\s*['\"][^'\"]{8,}",raw):
                raise ValueError("sensitive_value")
            archive.writestr(slug+"/"+path, raw)
    data = output.getvalue()
    if len(main)>12000:
        raise ValueError("skill_import_limit")
    zip_entries(data)
    return slug, data


def inbox(db, owner):
    from .service_memory import _safe_segment
    root = (db.path / "general_context" / _safe_segment(owner, "owner")) / "imports"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def from_inbox(root, name):
    valid_path(name)
    if "/" in name:
        raise ValueError("invalid_skill_path")
    # Anchor every open to its directory and refuse links, including during a concurrent copy.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    files = []
    count = 0
    total = 0

    def walk(parent, part, path):
        nonlocal count, total
        count += 1
        if count > 100:
            raise ValueError("skill_import_limit")
        fd = os.open(part, flags, dir_fd=parent)
        try:
            mode = os.fstat(fd).st_mode
            if stat.S_ISDIR(mode):
                for item in os.listdir(fd):
                    valid_path(item)
                    walk(fd, item, path + "/" + item)
            elif stat.S_ISREG(mode):
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    if path == name and name.lower().endswith(".zip"):
                        return zip_entries(stream.read(LIMIT + 1))
                    raw = stream.read(MAX_FILE + 1)
                total += len(raw)
                if len(raw) > MAX_FILE or total > LIMIT or len(files) >= 26:
                    raise ValueError("skill_import_limit")
                files.append((path, raw))
            else:
                raise ValueError("invalid_skill_path")
        finally:
            os.close(fd)
        return files

    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        return walk(fd, name, name)
    finally:
        os.close(fd)


def preview(db, owner, request):
    name = request.name
    if request.source == "inbox":
        entries = from_inbox(inbox(db, owner), name)
    elif request.source == "zip":
        try:
            entries = zip_entries(base64.b64decode(request.archive or "", validate=True))
        except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError) as exc:
            raise ValueError("invalid_skill_archive") from exc
    else:
        entries = [(item.path, raw_file(item.model_dump(exclude_none=True))) for item in request.files]
    return package(entries, re.sub(r"\.zip$", "", name, flags=re.I))
