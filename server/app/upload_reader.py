"""Resource-limited reader. No archive paths, embedded objects or external links are opened."""
import io
import json
import math
from pathlib import Path
import re
import resource
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib

if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (6, 7))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chat_uploads import (UNPACKED_LIMIT, ENTRY_LIMIT, UploadError, archive_files,
                              check_path, read_text, text_page)


def archive_page(ext, raw, preview, offset, member, query):
    import libarchive
    fmt = {"7z": "7zip", "rar": "rar5" if raw.startswith(b"Rar!\x1a\x07\x01") else "rar",
           "tar.gz": "tar"}[ext]
    if fmt == "tar" and not raw.startswith(b"\x1f\x8b"):
        raise ValueError
    files, selected, total = [], bytearray(), 0
    with libarchive.memory_reader(raw, fmt, "gzip" if fmt == "tar" else "none") as archive:
        for n, entry in enumerate(archive):
            if n >= ENTRY_LIMIT:
                raise UploadError("chat_zip_limit")
            check_path(entry.pathname)
            if entry.linkpath or not (entry.isdir or entry.isfile):
                raise UploadError("chat_zip_unsafe")
            size = entry.size
            if size is None or size < 0 or total + size > UNPACKED_LIMIT:
                raise UploadError("chat_zip_limit")
            count = 0
            for block in entry.get_blocks(65536):
                count += len(block)
                total += len(block)
                if count > size or total > UNPACKED_LIMIT:
                    raise UploadError("chat_zip_limit")
                if member == len(files) and entry.isfile:
                    selected.extend(block)
            if count != size:
                raise ValueError
            if entry.isfile:
                files.append({"index": len(files), "name": unicodedata.normalize("NFC", entry.pathname),
                              "bytes": size})
    if member is not None:
        if member >= len(files):
            return {"error": "unknown_archive_member"}
        return read_text(selected, offset, query)
    if query:
        return {"error": "select_archive_member"}
    stop = offset + (8 if preview else 16)
    return {"entries": files[offset:stop], "count": len(files),
            "next_offset": stop if stop < len(files) else None}


def audio_info(ext, raw):
    from mutagen.mp3 import MP3
    from mutagen.mp4 import MP4
    from mutagen.wave import WAVE
    info = {"mp3": MP3, "m4a": MP4, "wav": WAVE}[ext](io.BytesIO(raw)).info
    if not math.isfinite(info.length) or info.length <= 0:
        raise ValueError
    codec = getattr(info, "codec_description", None) or ext
    if ext == "wav":
        codec = {1: "PCM", 3: "IEEE float", 6: "A-law", 7: "mu-law"}.get(info.audio_format, f"WAV {info.audio_format}")
    return {"format": ext, "codec": codec,
            "seconds": round(info.length, 3), "channels": info.channels, "sample_rate_hz": info.sample_rate,
            "bitrate_bps": getattr(info, "bitrate", None)}


def xml_document(ext, raw):
    from defusedxml.ElementTree import fromstring
    if raw.count(b"PK\x01\x02") > ENTRY_LIMIT:
        raise UploadError("chat_zip_limit")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = [f.filename for f in archive_files(z, (ENTRY_LIMIT,UNPACKED_LIMIT))]
        def xml(name):
            return fromstring(z.read(name), forbid_dtd=True)

        if ext == "xlsx":
            workbook = xml("xl/workbook.xml")
            sheets = {e.get("Id"): e.get("Target", "").split("/")[-1]
                      for e in xml("xl/_rels/workbook.xml.rels") if e.get("TargetMode") != "External"}
            shared = []
            if "xl/sharedStrings.xml" in names:
                shared = ["".join(si.itertext()) for si in xml("xl/sharedStrings.xml")]
            for sheet in workbook.findall(".//{*}sheet"):
                rid = next(v for k, v in sheet.items() if k.endswith("}id"))
                path = "xl/worksheets/" + sheets[rid]
                if path not in names:
                    continue
                yield "[" + sheet.get("name", path) + "]"
                for row in xml(path).iterfind(".//{*}row"):
                    values = []
                    for cell in row.findall("{*}c"):
                        value = cell.findtext("{*}v") or ""
                        if cell.get("t") == "s" and value:
                            value = shared[int(value)]
                        elif cell.get("t") == "inlineStr":
                            value = "".join(t.text or "" for t in cell.findall(".//{*}t"))
                        formula = cell.findtext("{*}f")
                        if formula:
                            value = f"={formula} {value}".strip()
                        if value:
                            values.append(cell.get("r", "") + " " + value)
                    if values:
                        yield "\t".join(values)
            return

        pattern = {"docx": r"word/document\.xml", "pptx": r"ppt/slides/slide\d+\.xml",
                   "hwpx": r"Contents/section\d+\.xml"}[ext]
        parts = [name for name in names if re.fullmatch(pattern, name)]
        if not parts:
            raise ValueError
        for name in sorted(parts, key=lambda p: (len(p), p)):
            # Traverse in XML order, including paragraphs nested in tables and text boxes.
            line = []
            def walk(node):
                tag = node.tag.split("}")[-1]
                if tag == "t":
                    line.append(node.text or "")
                elif tag in ("br", "lineBreak", "tab"):
                    line.append("\t" if tag == "tab" else "\n")
                for child in node:
                    yield from walk(child)
                    if tag == "t":
                        line.append(child.tail or "")
                if tag == "p" and line:
                    yield "".join(line)
                    line.clear()
            yield from walk(xml(name))


def hwp_text(ole):
    header = ole.openstream("FileHeader").read()
    if not header.startswith(b"HWP Document File") or header[35] != 5 or header[36] & 6:
        raise ValueError
    sections = [p for p in ole.listdir() if p[0] == "BodyText" and re.fullmatch(r"Section\d+", p[-1])]
    if not sections:
        raise ValueError
    remaining = UNPACKED_LIMIT
    for path in sorted(sections, key=lambda p: int(p[-1][7:])):
        buf = ole.openstream(path).read()
        if header[36] & 1:
            decoder = zlib.decompressobj(-15)
            buf = decoder.decompress(buf, remaining + 1)
            if len(buf) > remaining or not decoder.eof:
                raise UploadError("chat_zip_limit")
        remaining -= len(buf)
        pos = 0
        while pos < len(buf):
            record, = struct.unpack_from("<I", buf, pos)
            size = record >> 20
            pos += 4
            if size == 4095:
                size, = struct.unpack_from("<I", buf, pos)
                pos += 4
            end = pos + size
            if end > len(buf):
                raise ValueError
            if record & 1023 == 67:  # HWPTAG_PARA_TEXT, inline controls take eight UTF-16 units.
                text = buf[pos:end].decode("utf-16le", "replace")
                yield re.sub(r"[\x01-\x09\x0b\x0c\x0e-\x17].{7}|[\x00-\x1f]", " ", text, flags=re.S)
            pos = end


def ppt_text(buf, start, end):
    while start + 8 <= end:
        flags, tag, length = struct.unpack_from("<HHI", buf, start)
        start += 8
        stop = start + length
        if stop > end:
            raise ValueError
        if flags & 15 == 15:
            yield from ppt_text(buf, start, stop)
        elif tag in (4000, 4008):  # TextCharsAtom / TextBytesAtom
            yield buf[start:stop].decode("utf-16le" if tag == 4000 else "latin1", "replace")
        start = stop


class ProtectedWorkbook(Exception):
    """The file can be stored, but no cell preview is available."""


def encrypted_package(raw):
    # Office wraps a password-protected OOXML package in an OLE container.
    # The inner document type cannot be confirmed until the package is opened.
    import olefile
    if not raw.startswith(olefile.MAGIC):
        return False
    with olefile.OleFileIO(io.BytesIO(raw), raise_defects=olefile.DEFECT_INCORRECT) as ole:
        if not all(ole.exists(name) and ole.get_type(name) == olefile.STGTY_STREAM
                   for name in ("EncryptionInfo", "EncryptedPackage")):
            return False
        with ole.openstream("EncryptionInfo") as info, ole.openstream("EncryptedPackage") as package:
            version = struct.unpack("<HH", info.read(4))
            size, = struct.unpack("<Q", package.read(8))
            return (version in {(2, 2), (3, 2), (4, 2), (4, 3), (4, 4)}
                    and len(info.read(5)) == 5 and 0 < size <= len(package.read()))


def document_lines(ext, raw):
    if ext in ("docx", "xlsx", "hwpx", "pptx"):
        yield from xml_document(ext, raw)
    elif ext == "pdf":
        from pypdf import PdfReader
        if not raw.startswith(b"%PDF-"):
            raise ValueError
        pdf = PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted:
            raise ValueError
        for page in pdf.pages:
            yield page.extract_text()
    elif ext == "xls":
        import xlrd
        try:
            workbook = xlrd.open_workbook(file_contents=raw, on_demand=True, ragged_rows=True)
        except xlrd.XLRDError as exc:
            if str(exc) == "Workbook is encrypted":
                raise ProtectedWorkbook from exc
            raise
        with workbook as book:
            for sheet in book.sheets():
                yield "[" + sheet.name + "]"
                for row in range(sheet.nrows):
                    yield "\t".join(str(v) for v in sheet.row_values(row))
    elif ext == "doc":
        # Use an unnamed temp file on the Gateway's memory-backed /tmp.
        with tempfile.TemporaryFile() as doc:
            doc.write(raw)
            doc.seek(0)
            path = "/proc/self/fd/0" if sys.platform == "linux" else "/dev/fd/0"
            result = subprocess.run(["antiword", "-m", "UTF-8.txt", "-w", "0", path],
                                    stdin=doc, stdout=subprocess.PIPE, check=True, timeout=4)
        yield result.stdout.decode("utf-8", "replace")
    else:
        import olefile
        with olefile.OleFileIO(io.BytesIO(raw)) as ole:
            if ext == "hwp":
                yield from hwp_text(ole)
            elif ext == "ppt":
                buf = ole.openstream("PowerPoint Document").read()
                yield from ppt_text(buf, 0, len(buf))
            else:
                raise ValueError


def inspect(raw, kind, ext, preview=False, offset=0, member=None, query=None, service=False):
    # A fresh reader subprocess handles exactly one request.
    global ENTRY_LIMIT, UNPACKED_LIMIT
    if service:
        from app.chat_uploads import SERVICE_ARCHIVE
        ENTRY_LIMIT, UNPACKED_LIMIT = SERVICE_ARCHIVE
    if kind == "archive":
        return archive_page(ext, raw, preview, offset, member, query)
    if member is not None:
        return {"error": "not_an_archive"}
    if kind == "audio":
        return {"audio": audio_info(ext, raw), "transcribed": False}
    try:
        if ext == "xlsx" and encrypted_package(raw):
            raise ProtectedWorkbook
        text = "\n".join(document_lines(ext, raw)).replace("\x00", "").strip()
    except ProtectedWorkbook:
        return {"encrypted": True, "notice": "password_required"}
    if not text:
        return {"characters": 0, "notice": "no_extractable_text"} if preview else {"error": "no_extractable_text"}
    if preview:
        return {"characters": len(text), "start": text[:2048], "next_offset": 2048 if len(text)>2048 else None}
    return text_page(text, offset, query)


if __name__ == "__main__":
    request = json.loads(sys.stdin.buffer.readline())
    try:
        response = inspect(sys.stdin.buffer.read(), **request)
    except UploadError as exc:
        response = {"error": str(exc)}
    except (MemoryError, subprocess.TimeoutExpired):
        response = {"error": "chat_reader_limit"}
    except Exception:
        response = {"error": "chat_" + request["kind"] + "_invalid"}
    print(json.dumps(response, allow_nan=False))
