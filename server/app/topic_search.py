"""Key-local, lazy retrieval for large Markdown catalogs. No network clients."""
from collections import Counter
from contextlib import closing
from functools import lru_cache
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading
import unicodedata

from . import document_files as md, document_metadata as meta

log = logging.getLogger(__name__)
MODEL = "multilingual-e5-small/761b726d/q8/mean-v1"
INDEX = ".topic-search-v1.sqlite3"
_LOCK = threading.Lock()
BUDGET = 3000


def cost(entry):
    return len(json.dumps(entry, ensure_ascii=False, separators=(",", ":")))


def tokens(text):
    # Korean particles often attach to the noun. Index overlapping syllable pairs too.
    for word in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()):
        yield word
        for korean in re.findall("[가-힣]{3,}", word):
            for i in range(len(korean)-1):
                yield korean[i:i+2]


@lru_cache(maxsize=1)
def encoder():
    folder = Path("/opt/topic-model")
    if not (folder / "model_quantized.onnx").is_file():
        raise FileNotFoundError("local embedding model unavailable")
    packages = "/opt/topic-packages"
    if packages not in sys.path:
        sys.path.append(packages)
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(folder/"tokenizer.json"))
    tok.enable_truncation(max_length=512)
    tok.enable_padding(pad_id=tok.token_to_id("<pad>"), pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    model = ort.InferenceSession(str(folder/"model_quantized.onnx"), options, providers=["CPUExecutionProvider"])
    return np, tok, model


def embed(texts):
    with _LOCK:
        np, tok, model = encoder()
        result = []
        for i in range(0, len(texts), 8):
            batch = tok.encode_batch(texts[i:i+8])
            feeds = {"input_ids": [r.ids for r in batch], "attention_mask": [r.attention_mask for r in batch],
                     "token_type_ids": [r.type_ids for r in batch]}
            inputs = {spec.name: np.asarray(feeds[spec.name], dtype=np.int64) for spec in model.get_inputs()}
            hidden = model.run(None, inputs)[0]
            mask = inputs["attention_mask"][:, :, None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
            pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            result.extend(v.tobytes() for v in pooled)
        return result


def _cache(root):
    file = root / INDEX
    if file.is_symlink() or (file.exists() and (not file.is_file() or file.stat().st_nlink != 1)):
        raise OSError("invalid topic cache")
    con = sqlite3.connect(file, timeout=1)
    try:
        os.chmod(file, 0o600)
        con.execute("PRAGMA secure_delete=ON")
        con.execute("CREATE TABLE IF NOT EXISTS docs(path TEXT PRIMARY KEY, stamp TEXT, label TEXT, vector BLOB)")
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(labels,body)")
        return con
    except Exception:
        con.close()
        raise


def invalidate(root, paths, keep_vectors=()):
    if not (root / INDEX).is_file():
        return
    try:
        with closing(_cache(root)) as db, db:
            for name in paths:
                db.execute("DELETE FROM terms WHERE rowid=(SELECT rowid FROM docs WHERE path=?)", (name,))
                if name in keep_vectors:
                    db.execute("UPDATE docs SET stamp='' WHERE path=?", (name,))
                else:
                    db.execute("DELETE FROM docs WHERE path=?", (name,))
    except (sqlite3.Error, OSError):
        log.warning("Topic cache unavailable; reconcile on next search")


def _stamp(file):
    st = file.stat()
    return f"{st.st_ino}:{st.st_mtime_ns}:{st.st_size}"


def _search(root, labels, query, previous):
    with closing(_cache(root)) as db, db:
        existing = {path:(key,stamp,label,vector) for key,path,stamp,label,vector in db.execute(
            "SELECT rowid,path,stamp,label,vector FROM docs")}
        for path in existing.keys()-labels.keys():
            db.execute("DELETE FROM terms WHERE rowid=?", (existing[path][0],))
            db.execute("DELETE FROM docs WHERE path=?", (path,))
        vectors, missing = {}, {}
        for name, label in labels.items():
            file = md.path(root, name)
            stamp = _stamp(file)
            fingerprint = hashlib.sha256((MODEL+"\n"+label).encode()).hexdigest()
            key,old,prior,vector = existing.get(name, (None,)*4)
            if old != stamp or prior != fingerprint:
                text = meta.body(file.read_text(encoding="utf-8"))
                if _stamp(file) != stamp:
                    raise OSError("document changed")
                if key is not None:
                    db.execute("DELETE FROM terms WHERE rowid=?", (key,))
                if prior != fingerprint:
                    vector = None
                key = db.execute("INSERT OR REPLACE INTO docs VALUES(?,?,?,?)",
                                 (name, stamp, fingerprint, vector)).lastrowid
                db.execute("INSERT INTO terms(rowid,labels,body) VALUES(?,?,?)",
                           (key, " ".join(tokens(label)), " ".join(tokens(text))))
            if vector is None:
                missing[name] = fingerprint
            else:
                vectors[name] = vector

        def lexical(text):
            words = list(dict.fromkeys(tokens(text)))[:64]
            if not words:
                return []
            expression = " OR ".join('"' + w + '"' for w in words)
            return [r[0] for r in db.execute(
                """SELECT path FROM terms JOIN docs ON terms.rowid=docs.rowid WHERE terms MATCH ?
                   ORDER BY bm25(terms,4.0,1.0),path LIMIT 20""", (expression,))]

        ranked = [(lexical(query), 1.0)]
        if previous:
            ranked.append((lexical(previous), .25))
        # Do not hold a SQLite write lock during inference.
        db.commit()
        try:
            encoded = embed(["query: "+query+("\n"+previous if previous else "")] +
                            ["passage: "+labels[n] for n in missing])
            q = memoryview(encoded[0]).cast("f")
            for name, vector in zip(missing,encoded[1:],strict=True):
                vectors[name] = vector
                db.execute("UPDATE docs SET vector=? WHERE path=? AND label=?", (vector,name,missing[name]))
            def similarity(name):
                return sum(a*b for a,b in zip(q,memoryview(vectors[name]).cast("f"),strict=True))
            ranked.append((sorted(labels,key=similarity,reverse=True)[:20],1.0))
        except Exception as exc:
            log.warning("Local embedding unavailable (%s); using lexical results",type(exc).__name__)
        return ranked


def select(root, entries, query, previous=""):
    if len(entries)<=32 and 1+sum(cost(e)+1 for e in entries)<=BUDGET:
        return entries
    labels={e["file"]:e["file"]+" "+e["metadata"].get("description","") for e in entries}
    scores=Counter()
    if query.strip():
        try:
            rankings=_search(root,labels,query[:1500],previous[-350:])
        except (sqlite3.Error, OSError, UnicodeError) as exc:
            log.warning("Local search unavailable (%s); using direct token matches",type(exc).__name__)
            words=set(tokens(query[:1500]))
            def hits(name):
                try:
                    return len(words.intersection(tokens(labels[name]+" "+(md.read(root,name) or ""))))
                except (OSError, UnicodeError):
                    return 0
            rankings=[(sorted(labels,key=hits,reverse=True)[:20],1.0)]
        for ordered,weight in rankings:
            for position,name in enumerate(ordered,1):
                scores[name]+=weight/(60+position)
    result=[]
    size=1
    for entry in sorted(entries,key=lambda e:-scores[e["file"]]):
        step=cost(entry)+1
        if size+step<=BUDGET:
            result.append(entry)
            size+=step
            if len(result)==16:
                break
    return result
