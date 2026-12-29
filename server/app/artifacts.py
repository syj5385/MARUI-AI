"""Turn-scoped downloadable files from generated content."""
import asyncio
import base64
import binascii
import io
import zipfile
import json
from secrets import token_urlsafe
from urllib.parse import quote

MAX_FILES = 5


def valid_name(name, *, chat=True):
    return (isinstance(name, str) and 0 < len(name) <= (180 if chat else 160) and name == name.strip()
            and not name.startswith(".") and name.isprintable()
            and not any(char in name for char in '/\\:'))


def artifact_bytes(name, content, encoding):
    if not valid_name(name) or not isinstance(content, str):
        return None
    try:
        if encoding == "text":
            data = content.encode("utf-8")
        elif encoding == "base64":
            data = base64.b64decode("".join(content.split()), validate=True)
        else:
            return None
    except (UnicodeError, ValueError, binascii.Error):
        return None
    return data


def unique_name(name, used):
    """Match the final name on case-insensitive filesystems as well."""
    if name.casefold() not in used:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot or len(ext)>40:
        stem, dot, ext = name, "", ""
    number = 2
    while True:
        suffix = f" ({number}){dot}{ext}"
        candidate = stem[:180-len(suffix)] + suffix
        if candidate.casefold() not in used:
            return candidate
        number += 1


def package(files, previews=(), *, chat=True):
    """Keep purpose paired with its bytes throughout sorting and bundling."""
    separate, regular = [], []
    for name,data,purpose in files:
        group = separate if name.endswith(".marui.json") or (chat and name in previews) else regular
        group.append((name,data,purpose))
    if len(regular)<=MAX_FILES:
        return files
    stream = io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED,allowZip64=True) as bundle:
        used=set()
        for name,data,_ in regular:
            if not valid_name(name,chat=chat):
                raise ValueError("invalid_output_files")
            if chat:
                unique = unique_name(name,used)
            else:
                unique = name
                number = 1
                while unique.casefold() in used:
                    number += 1
                    unique = f"{number}-{name}"
            used.add(unique.casefold())
            bundle.writestr(unique,data)
    purposes = {purpose for _,_,purpose in regular}
    label = purposes.pop() if len(purposes)==1 else "unknown"
    filename = unique_name("attachments.zip",{n.casefold() for n,_,_ in separate})
    return separate+[(filename,stream.getvalue(),label)]


def collect(files, previews=(), *, chat=True):
    return [(name,data) for name,data,_ in package([(n,b,None) for n,b in files],previews,chat=chat)]


async def finalize_plan(db, tid):
    """Only consolidate the parent copy. Child references and view positions stay valid."""
    rows = await db.all("""SELECT a.position,a.name,v.mime,p.purpose FROM reply_artifacts a
        LEFT JOIN reply_views v USING(turn_id,position)
        LEFT JOIN tool_attachment_purposes p USING(turn_id,position)
        WHERE turn_id=? ORDER BY position""",(tid,))
    used = {r["name"].casefold() for r in rows if r["mime"] or r["name"].endswith(".marui.json")}
    downloads = []
    for row in rows:
        if row["mime"] or row["name"].endswith(".marui.json"):
            continue
        name = unique_name(row["name"], used)
        used.add(name.casefold())
        if name != row["name"]:
            await db.run("UPDATE reply_artifacts SET name=? WHERE turn_id=? AND position=?",(name,tid,row["position"]))
        downloads.append(row)
    if len(downloads)<=MAX_FILES:
        return
    # Fetch one file at a time. Do not expand user-provided archives.
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
        for row in downloads:
            args = (tid,row["position"])
            file = await db.one("SELECT name,data FROM reply_artifacts WHERE turn_id=? AND position=?",args)
            if not valid_name(file["name"]):
                raise ValueError("invalid_output_files")
            await asyncio.to_thread(archive.writestr,file["name"],file["data"])
            await db.run("DELETE FROM reply_artifacts WHERE turn_id=? AND position=?",args)
    pos = downloads[0]["position"]
    keep = {r["name"].casefold() for r in rows if r["mime"] or r["name"].endswith(".marui.json")}
    await db.run("INSERT INTO reply_artifacts VALUES(?,?,?,?)",(tid,pos,unique_name("attachments.zip",keep),buffer.getvalue()))
    purposes = {r["purpose"] for r in downloads}
    if any(purposes):
        await db.run("INSERT INTO tool_attachment_purposes VALUES(?,?,?)",(tid,pos,purposes.pop() if len(purposes)==1 else "unknown"))


def reference(session_id, turn_id, row):
    result = {
        "kind": "file", "name": row["name"], "size": row["size"],
        "url": f"/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{row['position']}",
    }
    if "purpose" in row.keys() and row["purpose"]:
        result["purpose"]=row["purpose"]
    if "mime" in row.keys() and row["mime"]:
        result["preview"] = {"text/html": "ui", "application/vnd.marui.interactive+json": "interactive"}.get(row["mime"], row["mime"].split("/")[0])
        result["preview_width"] = row["width"]
        if result["preview"] == "interactive":
            spec = json.loads(row["view_data"])
            result["preview_has_html"] = bool(spec.get("html", "").strip())
            if isinstance(spec.get("stream"),dict) and spec["stream"].get("tool_id"):
                result["tool_stream"] = True
            if spec.get("stream") and spec.get("inline"):
                result["has_stream"] = True
            if spec.get("template") or any(action.get("service_id") for action in spec.get("actions", [])):
                result.pop("preview", None)
                result["preview_unavailable"] = True
                return result
            if spec.get("inline"):
                result["inline"] = True
    elif row["name"].endswith(".marui.json"):
        result["preview_unavailable"] = True
    return result


def disposition(name):
    return "attachment; filename*=UTF-8''" + quote(name, safe="")


async def references(db, session_id, turn_id):
    rows = await db.all("SELECT MIN(a.position) AS position, a.name, length(a.data) AS size, v.mime, v.width, p.purpose, "
                        "CASE WHEN v.mime='application/vnd.marui.interactive+json' OR a.name GLOB '*.marui.json' THEN a.data END AS view_data "
                        "FROM reply_artifacts a LEFT JOIN reply_views v USING(turn_id,position) LEFT JOIN tool_attachment_purposes p USING(turn_id,position) WHERE a.turn_id=? GROUP BY a.name,a.data,v.mime,v.width,p.purpose ORDER BY MIN(a.position)",
                        (turn_id,))
    return [reference(session_id, turn_id, row) for row in rows]


async def copy_artifacts(db, source, destination, *, append=False, general_plan_step=False):
    offset = 0
    if append:
        row = await db.one("SELECT COALESCE(MAX(position)+1, 0) AS offset FROM reply_artifacts WHERE turn_id=?",
                           (destination,))
        offset = row["offset"]
    await db.run("""
        INSERT INTO reply_artifacts (turn_id, position, name, data)
        SELECT ?, position+?, name, data FROM reply_artifacts WHERE turn_id=?
        ON CONFLICT(turn_id, position) DO NOTHING
    """, (destination, offset, source))

    await db.run("""
        INSERT INTO reply_views (turn_id, position, mime, width)
        SELECT ?, position+?, mime, width FROM reply_views WHERE turn_id=? AND (mime!='application/vnd.marui.interactive+json' OR ?)
        ON CONFLICT(turn_id, position) DO NOTHING
    """, (destination, offset, source, general_plan_step))


    await db.run("""INSERT INTO tool_attachment_purposes(turn_id,position,purpose)
        SELECT ?,position+?,purpose FROM tool_attachment_purposes WHERE turn_id=?
        ON CONFLICT(turn_id,position) DO NOTHING""",(destination,offset,source))


class OutputTail:
    def __init__(self, start):
        self.start = start
        self.pending = ""
        self.started = False
        self.header = ""

    def visible(self, delta):
        if self.started:
            if "\n" not in self.header and len(self.header) <= 1024:
                self.header += delta[:1025 - len(self.header)]
            return ""
        value = self.pending + delta
        if self.start in value:
            self.started = True
            self.pending = ""
            text, _, rest = value.partition(self.start)
            self.header = rest[:1025]
            return text
        for size in range(min(len(value), len(self.start) - 1), 0, -1):
            if value.endswith(self.start[:size]):
                self.pending = value[-size:]
                return value[:-size]
        self.pending = ""
        return value


class ArtifactOutput:
    def __init__(self, *, chat=True):
        self.chat = chat
        self.errors = []
        self.purposes = {}
        self.token = token_urlsafe(18)
        self.start = f"<<<MARUI_FILE {self.token} "
        self.end = f"<<<END_MARUI_FILE {self.token}>>>"
        self.tail = OutputTail(self.start)
        self.files = {}
        self.display = {}
        self.preview_errors = {}
        self.reuse = {}
        self.catalog = None
        self.summary = False
        self.step_pages = {}
        self.show_steps = {}
        self.staged = {}
        self.staged_tools = {}
        self.download_only = set()
        self.preference_error = False
        self.invalid_preview = False
        self.intro = ""
        self.streaming = False
        self.preparing = False

    def staged_block(self, name, action):
        # Generate both delimiters here so the model need not reconstruct them.
        return self.start + json.dumps({action: name}, ensure_ascii=False) + "\n" + self.end

    def file_header(self, header):
        if len(header) > 1024:
            return None
        try:
            return json.loads(header)
        except ValueError:
            # Some replies mirror the closing delimiter on the opening line.
            # Accept that variant only for an exact reference to this turn's staged HTML.
            clean = header.rstrip()
            if self.staged and clean.endswith(">>>"):
                try:
                    ref = json.loads(clean[:-3])
                except ValueError:
                    return None
                if isinstance(ref, dict) and len(ref) == 1:
                    action, name = next(iter(ref.items()))
                    if action in {"display", "download"} and valid_name(name) and name in self.staged:
                        return ref
            return None

    def preview_stage(self):
        # Inspect only the bounded, machine-readable header. Never send file data.
        if self.display or any(n.endswith(".marui.json") for n in self.files):
            return "preview"
        header, newline, _ = self.tail.header.partition("\n")
        if not newline and len(header) <= 1024:
            return None
        metadata = self.file_header(header)
        if isinstance(metadata, dict) and (metadata.get("preview") or "display" in metadata or
                "reuse" in metadata or str(metadata.get("name")).endswith(".marui.json")):
            return "preview"
        return "attachment"

    def prompt(self, *, compact=False, runner=False):
        if compact and self.chat:
            return (
                "Gateway downloadable files for this turn only. Attach exact files, never guess bytes or links. "
                "Previews first, downloads after reply. Use one unfenced block per file with delimiters on own lines:\n"
                + self.start + '{"name":"example.txt","encoding":"text"}\nfile contents\n' + self.end +
                "\nBinary uses base64. Printable filename 1-180 chars, no outer spaces, leading dot, slash, "
                "backslash or colon. Limit 2M characters including base64. More than five downloads zip. "
                "Check attachment_errors. Retry missing files only, never repeat writes or claim display."
                + (" Use ubuntu_runner_shell output_files without printing bytes." if runner else "")
            )
        return (
            "Gateway downloadable files for this turn only. When the user wants a file, attach its exact generated "
            "contents using one block per file. For inline previews, display or reuse start directly with the "
            "MARUI_FILE block before any reply text. Put all blocks first, then a brief caption on a new line "
            "after the last end delimiter. Never claim the browser has displayed a card. For ordinary downloads "
            "put blocks after the visible reply. Attach up to five files individually, more files are combined into a ZIP. "
            "Use a single filename without directories. For text, use encoding text and raw file contents. "
            "For binary, use encoding base64 and valid base64 of the actual file; do not guess bytes. "
            "Do not use Markdown fences around the blocks. Use this exact format (the final delimiter needs its own line):\n"
            + self.start + '{"name":"example.txt","encoding":"text"}\n'
            + "file contents\n" + self.end
            + "\nDo not invent a download URL or claim unverified file creation. If this turn routes to a service, "
            "send only the routing marker and let the service return the requested files. "
            "For files on the Ubuntu runner use ubuntu_runner_shell with output_files, including for a previously created file. Omit script to attach an existing file directly. Never print runner file bytes into the conversation. For terminal_run_code, request the filenames in output_files; "
            "the Gateway attaches those files automatically."
            + (" In general the full response is limited to 2,000,000 characters including base64. "
               "Prefer a connected runner or tool for large outputs. Use printable names of 1-180 characters, "
               "no leading dot, outer spaces, slash, backslash or colon. Duplicate downloads get numbered. "
               "Cards and displayed previews stay separate from the final ZIP. Check attachment_errors, "
               "retry only missing files without repeating writes." if self.chat else "")
        )

    def visible(self, delta):
        text = self.tail.visible(delta)
        if self.catalog is None:
            return text
        # Tools may already have staged a preview before the first model token.
        if self.display or any(n.endswith(".marui.json") for n in self.files) or self.tail.started:
            self.intro = ""
            return ""
        # Older agents put a short caption before the file marker. Bound the
        # lookahead so long ordinary answers still stream, including Markdown.
        if not self.streaming:
            self.intro += text
            if len(self.intro) <= 48:
                return ""
            text, self.intro, self.streaming = self.intro, "", True
        return text

    def available_name(self, name):
        if not self.chat or not valid_name(name) or name.endswith(".marui.json"):
            return name
        return unique_name(name,{n.casefold() for n in self.files})

    def add(self, name, content, encoding):
        if not valid_name(name,chat=self.chat) or name in self.files:
            return False
        data = artifact_bytes(name, content, encoding)
        if data is None:
            return False
        self.files[name] = data
        return True

    def add_runner_file(self, name, content):
        if self.catalog is None or not name.endswith(".marui.json"):
            return self.add(name, content, "base64")
        from .interactive_view import parse
        data = artifact_bytes(name, content, "base64")
        if data is None:
            return False
        if name not in self.preview_errors and (name in self.files):
            return False
        self.files[name] = data
        if parse(data):
            self.preview_errors.pop(name, None)
            self.display.setdefault(name, "medium")
        else:
            self.preview_errors[name] = ("Invalid card. Use html, inline, actions and stream. "
                                         "Provide at least one valid action or stream. Correct and reattach this file.")
        return True

    def finish(self, output):
        visible, marker, remainder = (output or "").partition(self.start)
        if not marker:
            return output
        caption = ""
        for index, block in enumerate(remainder.split(self.start), 1):
            header, newline, rest = block.partition("\n")
            contents, end, after = rest.partition("\n" + self.end)
            if rest.startswith(self.end):
                contents, end, after = "", self.end, rest[len(self.end):]
            metadata = self.file_header(header) if newline else None
            if not isinstance(metadata, dict) or not end or (after and not after.startswith(("\n", "\r\n"))):
                self.invalid_preview = True
                caption = ""
                continue
            # The caption follows the final complete block, never a partial one.
            caption = after.strip()
            if self.catalog is not None:
                if self.summary:
                    target = metadata.get("display", metadata.get("name"))
                    if (not valid_name(target) or target.endswith(".marui.json")
                            or ((metadata.get("preview") or "display" in metadata)
                                and not target.lower().endswith(".html"))):
                        self.invalid_preview = True
                        continue
                width = metadata.pop("width", None)
                if width not in ("small", "medium", "wide"):
                    width = None
                # A reference is not a new zero-byte file. Keep the validated tool bytes.
                name = metadata.get("name")
                if (not contents.strip() and valid_name(name) and name in self.staged
                        and set(metadata) <= {"name", "encoding", "preview"}
                        and type(metadata.get("preview")) is bool):
                    metadata = {"display" if metadata["preview"] else "download": name}
                if set(metadata) == {"download"} and valid_name(metadata["download"]):
                    if metadata["download"] in self.staged or metadata["download"] in self.files:
                        self.download_only.add(metadata["download"])
                    else:
                        self.invalid_preview = True
                    continue
                if set(metadata) == {"display"} and valid_name(metadata["display"]):
                    self.display[metadata["display"]] = width or "medium"
                    continue
                if set(metadata) == {"reuse"} and isinstance(metadata["reuse"], str) and metadata["reuse"] in self.catalog:
                    self.reuse[metadata["reuse"]] = width
                    continue
                if metadata.get("preview") is True and set(metadata) == {"name", "encoding", "preview"}:
                    if (self.add(metadata["name"], contents, metadata["encoding"])
                            or (valid_name(metadata["name"]) and metadata["name"] in self.files
                                and self.files[metadata["name"]] == artifact_bytes(metadata["name"], contents, metadata["encoding"]))):
                        self.display[metadata["name"]] = width or "medium"
                    else:
                        self.invalid_preview = True
                    continue
                if metadata.get("preview") is False:
                    if valid_name(metadata.get("name")):
                        self.download_only.add(metadata["name"])
                    metadata.pop("preview")
                if {"display", "reuse", "preview"} & metadata.keys():
                    self.invalid_preview = True
                    continue
            if set(metadata) == {"name", "encoding"}:
                name = self.available_name(metadata["name"])
                if not self.add(name, contents, metadata["encoding"]) and self.chat:
                    reason = "파일명" if not valid_name(name) else "카드 이름 중복" if name in self.files else "인코딩"
                    self.errors.append(f"{index}번째 파일 · {reason} 확인")
            elif self.catalog is not None:
                self.invalid_preview = True
        return "\n\n".join(part for part in (visible.rstrip(), caption) if part)
