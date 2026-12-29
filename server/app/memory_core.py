"""Document validation and crash-safe writes shared by all chat workspaces."""
import os
import re
import tempfile
from pathlib import Path

MAX_FILE_CHARS = 16000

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


def _safe_segment(value: str, label: str) -> str:
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise MemoryError("invalid_memory_scope", f"Invalid {label}", 400)
    return value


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


CREDENTIAL = re.compile(r"(?i)\b(?:bearer\s+\S+|(?:password|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*\S+|sk-[\w-]{16,})|://[^/\s]+:[^/\s]+@")


def sensitive(text):
    return any(pattern.search(text) for pattern in FORBIDDEN_PATTERNS) or bool(CREDENTIAL.search(text))
