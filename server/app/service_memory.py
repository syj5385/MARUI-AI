"""Per-user, per-service persistent Markdown long-term memory with atomic writes and audit history."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

TOPIC_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}\.md$")
SERVICE_TOPIC_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}\.md$")
STYLE_TOPIC = "RESPONSE_STYLE.md"
DEFAULT_TOPIC = "memory.md"
SERVICE_DEFAULTS = Path(__file__).resolve().parents[1] / "docs/guideline/service"
INITIAL_MEMORY = (SERVICE_DEFAULTS / "MEMORY.md").read_bytes()
MAX_FILE_CHARS = 16000
MAX_TOPICS = 20
MAX_CACHED_FILES = 256

# Guardrails preventing secrets, credentials, or sheet-injected directives from being auto-saved by models.
FORBIDDEN_PATTERNS = (
    re.compile(r"BEGIN\s+[A-Z ]*PRIVATE\s+KEY", re.IGNORECASE),
    re.compile(r'"private_key"\s*:', re.IGNORECASE),
    re.compile(r'"type"\s*:\s*"service_account"', re.IGNORECASE),
    re.compile(r"\bgw_[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bmcptok_[A-Za-z0-9_.-]{20,}\b"),
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
)

ONE_OFF_MARKERS = (
    re.compile(r"^\s*[-*]?\s*\d{4}-\d{2}-\d{2}\s+.+\d[\d,]*\s*원\s*$"),
)


class MemoryError(Exception):
    def __init__(self, code: str, message: str = "", status: int = 400):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_segment(value: str, label: str) -> str:
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise MemoryError("invalid_memory_scope", f"Invalid {label}", 400)
    return value


def normalize_topic(topic: str | None) -> str:
    name = (topic or DEFAULT_TOPIC).strip().lower()
    if not name.endswith(".md"):
        name += ".md"
    if not TOPIC_PATTERN.fullmatch(name):
        raise MemoryError("invalid_memory_topic", "Memory topic must match [a-z0-9_-].md", 422)
    return name


def service_topic(topic: str | None) -> str:
    if topic and topic.startswith("memory/"):
        from .general_context import normalize_topic as journal
        if re.fullmatch(r"memory/[0-9]{4}-[0-9]{2}-[0-9]{2}\.md", topic):
            return journal(topic)[7:]
        if not SERVICE_TOPIC_PATTERN.fullmatch(topic[7:]) or topic[7:].lower() in ("memory.md", "user.md"):
            raise MemoryError("invalid_memory_topic", status=422)
        return service_topic(topic[7:])
    normalized = normalize_topic(topic)
    if normalized == "user.md":
        return "USER.md"
    if normalized == DEFAULT_TOPIC:
        return DEFAULT_TOPIC
    if normalized == STYLE_TOPIC.lower():
        return STYLE_TOPIC
    stem = topic.strip()
    if stem.lower().endswith(".md"):
        stem = stem[:-3]
    name = stem + ".md"
    if not SERVICE_TOPIC_PATTERN.fullmatch(name):
        raise MemoryError("invalid_memory_topic", "Invalid service memory filename", 422)
    return name


def topic_path(scope: Path, name: str) -> Path:
    root = scope / "v1"
    if root.is_symlink() or (root / "memory").is_symlink():
        raise MemoryError("invalid_memory_path")
    if root.is_dir():
        if name in (DEFAULT_TOPIC, "USER.md"):
            path = root / ("USER.md" if name == "USER.md" else "MEMORY.md")
        else:
            path = root / "memory" / name
    else:
        path = scope / name
    if path.is_symlink():
        raise MemoryError("invalid_memory_path")
    return path


def topic_names(scope: Path):
    root = scope / "v1"
    main = topic_path(scope, DEFAULT_TOPIC)
    if root.is_dir():
        if main.is_file() and main.stat().st_size and main.read_bytes() != INITIAL_MEMORY:
            yield DEFAULT_TOPIC
        scope = root / "memory"
    for file in scope.glob("*.md"):
        if SERVICE_TOPIC_PATTERN.fullmatch(file.name) and not file.is_symlink():
            yield file.name


def resolve_topic(scope: Path, requested: str) -> str:
    # Preserve the actual spelling of existing files on both case-sensitive and insensitive volumes.
    return next((n for n in topic_names(scope) if n.lower() == requested.lower()), requested)


def validate_memory_content(content: str, *, source: str, limit: int = MAX_FILE_CHARS) -> str:
    if not isinstance(content, str):
        raise MemoryError("invalid_memory_content", "Content must be a string", 422)
    cleaned = content.strip()
    if len(cleaned) > limit:
        raise MemoryError("memory_content_too_large", f"Content exceeds {limit} characters", 422)
    for pattern in FORBIDDEN_PATTERNS:
        if pattern.search(cleaned):
            raise MemoryError("memory_forbidden_content", "Credentials or injected directives cannot be stored in memory", 422)
    if source == "model":
        lines = [line.strip() for line in cleaned.splitlines() if line.strip() and not line.strip().startswith("#")]
        if lines and all(any(p.match(line) for p in ONE_OFF_MARKERS) for line in lines):
            raise MemoryError("memory_one_off_rejected", "One-off transaction entries are not stored in long-term memory", 422)
    return cleaned


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class ServiceMemoryStore:
    """Manages per-(owner_id, registration_id) Markdown memory files under Gateway's data directory."""

    def __init__(self, root: Path | str):
        self.root = Path(root) / "service_memory"
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._contents: OrderedDict[Path, tuple[tuple[int, ...], str]] = OrderedDict()

    def _lock(self, owner_id: str, registration_id: str) -> asyncio.Lock:
        key = (owner_id, registration_id)
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _scope_dir(self, owner_id: str, registration_id: str) -> Path:
        o = _safe_segment(owner_id, "owner_id")
        r = _safe_segment(registration_id, "registration_id")
        if any(p.is_symlink() for p in (self.root, self.root / o, self.root / o / r)):
            raise MemoryError("invalid_memory_scope", status=403)
        scope = (self.root / o / r).resolve()
        if not str(scope).startswith(str(self.root.resolve())):
            raise MemoryError("invalid_memory_scope", "Path traversal blocked", 403)
        return scope

    def _meta_path(self, scope: Path) -> Path:
        return scope / "_meta.json"

    def _history_path(self, scope: Path) -> Path:
        return scope / "_history.jsonl"

    def _read_file(self, path: Path, info: os.stat_result | None = None) -> str | None:
        try:
            if info is None:
                info = path.stat()
            # Track both atomic replacements and edits to the existing inode.
            stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            cached = self._contents.get(path)
            if cached is not None and cached[0] == stamp:
                self._contents.move_to_end(path)
                return cached[1]
            content = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self._contents.pop(path, None)
            return None
        self._contents[path] = (stamp, content)
        self._contents.move_to_end(path)
        if len(self._contents) > MAX_CACHED_FILES:
            self._contents.popitem(last=False)
        return content

    def _read_meta(self, scope: Path) -> dict:
        try:
            data = json.loads(self._read_file(self._meta_path(scope)) or "{}")
            data.setdefault("revision", 0)
            data.setdefault("deleted_topics", {})
            data.setdefault("deleted_keys", {})
            return data
        except (OSError, ValueError):
            return {"revision": 0, "deleted_topics": {}, "deleted_keys": {}}

    def _write_meta(self, scope: Path, meta: dict) -> None:
        _atomic_write_text(self._meta_path(scope), json.dumps(meta, ensure_ascii=False, indent=2) + "\n")

    def _append_history(self, scope: Path, entry: dict) -> None:
        scope.mkdir(parents=True, exist_ok=True, mode=0o700)
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with open(self._history_path(scope), "a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())

    async def list_files(self, owner_id: str, registration_id: str) -> dict:
        scope = self._scope_dir(owner_id, registration_id)
        async with self._lock(owner_id, registration_id):
            meta = self._read_meta(scope)
            files = []
            for name in sorted(topic_names(scope)):
                path = topic_path(scope, name)
                try:
                    info = path.stat()
                except FileNotFoundError:
                    self._contents.pop(path, None)
                    continue
                content = self._read_file(path, info)
                if content is not None:
                    files.append({
                        "topic": name,
                        "content": content,
                        "updated_at": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat().replace("+00:00", "Z"),
                    })
            return {
                "revision": meta["revision"],
                "files": files,
                "deleted_topics": list(meta["deleted_topics"].keys()),
                "deleted_keys": list(meta["deleted_keys"].keys()),
            }

    async def read_topic(self, owner_id: str, registration_id: str, topic: str | None = None) -> dict:
        scope = self._scope_dir(owner_id, registration_id)
        requested = service_topic(topic)
        async with self._lock(owner_id, registration_id):
            name = resolve_topic(scope, requested)
            meta = self._read_meta(scope)
            available = sorted(topic_names(scope))
            content = self._read_file(topic_path(scope, name))
            return {
                "topic": name,
                "exists": content is not None,
                "content": content or "",
                "revision": meta["revision"],
                "available_topics": available,
                "deleted_topics": list(meta["deleted_topics"].keys()),
            }

    async def put_topic(
        self,
        owner_id: str,
        registration_id: str,
        topic: str,
        content: str,
        *,
        source: str = "admin",
        expected_revision: int | None = None,
        summary: str = "",
        raw: bool = False,
        expected_hash: str | None = None,
    ) -> dict:
        scope = self._scope_dir(owner_id, registration_id)
        requested = service_topic(topic)
        cleaned = validate_memory_content(content, source=source, limit=len(content) if raw else MAX_FILE_CHARS)
        async with self._lock(owner_id, registration_id):
            name = resolve_topic(scope, requested)
            meta = self._read_meta(scope)
            if expected_revision is not None and expected_revision != meta["revision"]:
                raise MemoryError("memory_version_conflict", "Memory revision mismatch", 409)
            if source == "model" and name.lower() in meta["deleted_topics"]:
                raise MemoryError("memory_deleted_by_user", status=409)
            existing_files = list(topic_names(scope))
            if not (scope / "v1").is_dir() and name not in existing_files and len(existing_files) >= MAX_TOPICS:
                raise MemoryError("memory_topic_limit", f"Maximum {MAX_TOPICS} memory topics allowed", 422)
            scope.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = topic_path(scope, name)
            if expected_hash and (not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash):
                raise MemoryError("memory_version_conflict", status=409)
            _atomic_write_text(path, content if raw else cleaned + ("\n" if cleaned else ""))
            meta["revision"] += 1
            if source in ("admin", "user"):
                meta["deleted_topics"].pop(name.lower(), None)
            self._write_meta(scope, meta)
            self._append_history(scope, {
                "timestamp": _utc_now(),
                "revision": meta["revision"],
                "action": "put_topic",
                "source": source,
                "topic": name,
                "summary": summary or f"Updated {name}",
            })
            return {"topic": name, "content": cleaned, "revision": meta["revision"]}

    async def upsert_entry(
        self,
        owner_id: str,
        registration_id: str,
        *,
        key: str,
        value: str,
        topic: str = DEFAULT_TOPIC,
        source: str = "model",
        reason: str = "",
        explicit_user_request: bool = False,
        expected_revision: int | None = None,
    ) -> dict:
        """Upsert a single bullet item `- <key>: <value>` inside a topic file with serialization & tombstone guard."""
        scope = self._scope_dir(owner_id, registration_id)
        requested = service_topic(topic)
        clean_key = re.sub(r"\s+", " ", (key or "").strip())
        clean_value = re.sub(r"\s+", " ", (value or "").strip())
        if not clean_key or not clean_value:
            raise MemoryError("invalid_memory_entry", "key and value are required", 422)
        validate_memory_content(f"- {clean_key}: {clean_value}", source=source)
        async with self._lock(owner_id, registration_id):
            name = resolve_topic(scope, requested)
            meta = self._read_meta(scope)
            if expected_revision is not None and meta["revision"] != expected_revision:
                raise MemoryError("memory_version_conflict", "Memory revision mismatch", 409)
            norm_key = clean_key.casefold()
            if source == "model" and not explicit_user_request:
                if name.lower() in meta["deleted_topics"] or norm_key in meta["deleted_keys"]:
                    raise MemoryError(
                        "memory_deleted_by_user",
                        "This memory item was deleted by the user and will not be restored automatically.",
                        409,
                    )
            path = topic_path(scope, name)
            current = self._read_file(path)
            lines = current.splitlines() if current is not None else [f"# {name}"]
            prefix = f"- {clean_key}:"
            replaced = False
            updated_lines = []
            for line in lines:
                if line.strip().casefold().startswith(prefix.casefold()):
                    updated_lines.append(f"- {clean_key}: {clean_value}")
                    replaced = True
                else:
                    updated_lines.append(line)
            if not replaced:
                updated_lines.append(f"- {clean_key}: {clean_value}")
            new_text = "\n".join(updated_lines).strip()
            if expected_revision is not None and current is not None and new_text == current.strip():
                return {"status": "unchanged", "revision": meta["revision"]}
            if not (scope / "v1").is_dir() and not path.exists() and len(list(topic_names(scope))) >= MAX_TOPICS:
                raise MemoryError("memory_topic_limit", "Memory topic limit reached", 422)
            validate_memory_content(new_text, source=source, limit=len(new_text) if (scope / "v1").is_dir() else MAX_FILE_CHARS)
            scope.mkdir(parents=True, exist_ok=True, mode=0o700)
            _atomic_write_text(path, new_text + "\n")
            meta["revision"] += 1
            if explicit_user_request or source == "admin":
                meta["deleted_topics"].pop(name.lower(), None)
                meta["deleted_keys"].pop(norm_key, None)
            self._write_meta(scope, meta)
            self._append_history(scope, {
                "timestamp": _utc_now(),
                "revision": meta["revision"],
                "action": "upsert_entry",
                "source": source,
                "topic": name,
                "key": clean_key,
                "value": clean_value,
                "reason": reason,
            })
            return {
                "status": "updated" if replaced else "added",
                "topic": name,
                "key": clean_key,
                "value": clean_value,
                "revision": meta["revision"],
            }

    async def delete_topic(
        self,
        owner_id: str,
        registration_id: str,
        topic: str,
        *,
        source: str = "admin",
    ) -> dict:
        scope = self._scope_dir(owner_id, registration_id)
        requested = service_topic(topic)
        async with self._lock(owner_id, registration_id):
            name = resolve_topic(scope, requested)
            meta = self._read_meta(scope)
            path = topic_path(scope, name)
            content = self._read_file(path)
            existed = content is not None
            if existed:
                for line in content.splitlines():
                    stripped = line.strip()
                    if stripped.startswith("- ") and ":" in stripped:
                        entry_key = stripped[2:].split(":", 1)[0].strip().casefold()
                        if entry_key:
                            meta["deleted_keys"][entry_key] = _utc_now()
                if name in (DEFAULT_TOPIC, "USER.md") and (scope / "v1").is_dir():
                    _atomic_write_text(path, "")
                else:
                    path.unlink()
                self._contents.pop(path, None)
            meta["deleted_topics"][name.lower()] = _utc_now()
            meta["revision"] += 1
            scope.mkdir(parents=True, exist_ok=True, mode=0o700)
            self._write_meta(scope, meta)
            self._append_history(scope, {
                "timestamp": _utc_now(),
                "revision": meta["revision"],
                "action": "delete_topic",
                "source": source,
                "topic": name,
            })
            return {"topic": name, "deleted": existed, "revision": meta["revision"]}

    def record_profile(self, owner_id, registration_id, topic, revision, source):
        self._append_history(self._scope_dir(owner_id, registration_id), {
            "timestamp": _utc_now(), "topic": topic, "revision": revision,
            "action": "edit_profile", "source": source,
        })

    async def read_history(self, owner_id: str, registration_id: str, limit: int = 50) -> list[dict]:
        scope = self._scope_dir(owner_id, registration_id)
        async with self._lock(owner_id, registration_id):
            path = self._history_path(scope)
            if not path.exists():
                return []
            lines = path.read_text(encoding="utf-8").splitlines()
            items = []
            for line in lines[-limit:]:
                try:
                    items.append(json.loads(line))
                except ValueError:
                    continue
            return items

    def purge_owner(self, owner_id: str) -> None:
        o = _safe_segment(owner_id, "owner_id")
        target = (self.root / o).resolve()
        if str(target).startswith(str(self.root.resolve())) and target.exists():
            shutil.rmtree(target, ignore_errors=True)
        self._drop_cached_files(target)

    def purge_service(self, owner_id: str, registration_id: str) -> None:
        scope = self._scope_dir(owner_id, registration_id)
        if scope.exists():
            shutil.rmtree(scope, ignore_errors=True)
        self._drop_cached_files(scope)

    def _drop_cached_files(self, scope: Path) -> None:
        for path in tuple(self._contents):
            if path.is_relative_to(scope):
                del self._contents[path]
