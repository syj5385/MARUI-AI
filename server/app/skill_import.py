"""Read portable UTF-8 skill packages without extracting archives to disk."""
import base64
import io
import os
import re
import stat
import zipfile
import zlib
from pathlib import PurePosixPath

LIMIT = 600_000
MAX_FILE = 64_000


def valid_path(name):
    path = PurePosixPath(name)
    if (not name or not name.isprintable() or "\\" in name or path.is_absolute()
            or ".." in path.parts or str(path) != name or not path.parts or len(name) > 400):
        raise ValueError("invalid_skill_path")


def zip_entries(raw):
    if len(raw) > LIMIT:
        raise ValueError("skill_import_limit")
    files = []
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        if len(entries) > 100:
            raise ValueError("skill_import_limit")
        for entry in entries:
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
            files.append((name, archive.read(entry).decode("utf-8-sig")))
    return files


def package(entries, label):
    roots = [path for path, _ in entries if path.split("/")[-1] == "SKILL.md"]
    if len(roots) != 1 or roots[0].count("/") > 1:
        raise ValueError("skill_main_required")
    prefix = roots[0][:-len("SKILL.md")]
    files = []
    seen = set()
    for path, content in entries:
        valid_path(path)
        if not path.startswith(prefix) or path.casefold() in seen:
            raise ValueError("invalid_skill_path")
        seen.add(path.casefold())
        name = path[len(prefix):]
        if name == "SKILL.md":
            main = content
        else:
            files.append({"path": name, "content": content})
    name = prefix.rstrip("/") or label
    lines = main.splitlines()
    if lines and lines[0] == "---" and "---" in lines[1:]:
        for line in lines[1:lines.index("---", 1)]:
            if line.startswith("name:") and line[5:].strip():
                name = line[5:].strip().strip("\"'")
                break
    return {"name": name, "content": main, "files": files}


def inbox(db, owner):
    root = db.general_context.scope(owner) / "imports"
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
                files.append((path, raw.decode("utf-8-sig")))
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
        entries = [(item.path, item.content) for item in request.files]
    return package(entries, re.sub(r"\.zip$", "", name, flags=re.I))
