"""Persistent instructions and selective long-term memory for a Gateway key."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil

from .service_memory import (
    MemoryError, _atomic_write_text, _safe_segment, validate_memory_content,
)

AGENTS = "AGENTS.md"
PROFILE = "USER.md"
IDENTITY = "IDENTITY.md"
SOUL = "SOUL.md"
BOOTSTRAP = "BOOTSTRAP.md"
MEMORY = "MEMORY.md"
DEFAULT_DOCUMENTS = (AGENTS, BOOTSTRAP, IDENTITY, SOUL, PROFILE, MEMORY)
PERSONA = (IDENTITY, SOUL, PROFILE)
DOCUMENT_TOPICS = dict.fromkeys(("document-user", "preference", "general-preference", "instant-preference", "schedule-preference"), PROFILE)
SECTIONS = {"document-user": "앞으로도 참고할 사용자 정보", "general-preference": "일반 대화에만 적용할 선호",
            "instant-preference": "Instant에만 적용할 선호", "schedule-preference": "예약 관련 선호",
            "preference": "공통 선호", "MEMORY": "여러 대화에서 다시 쓸 사실", "decision": "계속 유효한 결정",
            "progress": "오늘 있었던 일", "decided": "결정한 일", "next": "다음에 이어갈 일"}
KEY_DEFAULTS = Path(__file__).resolve().parents[1] / "docs" / "guideline" / "workspace"
SHARED_HEADING = "## 필요한 도구가 없을 때"
_default_agent = (KEY_DEFAULTS / AGENTS).read_text(encoding="utf-8")
_shared_section = _default_agent.split(SHARED_HEADING + "\n", 1)[1].split("\n## ", 1)[0]
RETIRED_SDK_RULES = ('07aac78b4f307ed45a1993eea11715160bfde9aaa76475466a1b2fe7678239b5', '3413f71f45761c8c09d4318b8db31c5b6f704382010af0376263d788f853b983', '36f249efb323e24fd98c9ad51ec2eb27a33115f064e3c884fa1a7e99c2611bee', '4988487e264ca16a9b7d555d788b3fe5ec78b07d8faa8de8ea3ad63887ed6127', '6cfae24962fe382bd968e48b100dfa33c55fdff105c74b4d7cc29473dc6d0bb1', '95cdec51f5b50bcd6e6ad4bc8a420383034b480b6473e3384f4b66f209783767', 'd14c365af83bee050c441c4c646c84ec2e19079c61a7887d85af350e5282060d')
SHARED_RULES = tuple(line for line in _shared_section.splitlines() if line.startswith("- "))
SHARED_REVISIONS = {hashlib.sha256(("workspace-v1:" + rule).encode()).hexdigest(): rule for rule in SHARED_RULES}
READ_WINDOW = 16_000
KST = ZoneInfo("Asia/Seoul")


def journal_name():
    return f"memory/{datetime.now(KST).date()}.md"


def normalize_topic(value):
    name = value.removesuffix(".md") + ".md"
    if name == MEMORY:
        return name
    if re.fullmatch(r"memory/[0-9]{4}-[0-9]{2}-[0-9]{2}\.md", name):
        try:
            date.fromisoformat(name[7:-3])
            return name
        except ValueError:
            pass
    raise MemoryError("invalid_memory_topic", "Expected MEMORY.md or memory/YYYY-MM-DD.md", 422)


def insert_entry(lines, section, line):
    heading = "## " + section
    if heading not in lines:
        lines.extend(["", heading])
    i = lines.index(heading) + 1
    while i < len(lines) and not lines[i].startswith(("# ", "## ")):
        i += 1
    while lines[i - 1] == "":
        i -= 1
    lines.insert(i, line)


def merge_shared_rules(text, rules=SHARED_RULES):
    """Merge exact server defaults while preserving personal wording and section layout."""
    lines = {line.strip() for line in text.splitlines()}
    missing = [rule for rule in rules if rule not in lines]
    if not missing:
        return text
    if SHARED_HEADING in lines:
        # Keep later personal sections (including fenced policy blocks) in their own section.
        header = re.search(r"(?m)^[ \t]*" + re.escape(SHARED_HEADING) + r"[ \t]*\r?$", text)
        if header:
            tail = text[header.end():]
            following = re.search(r"(?m)^#{1,2} ", tail)
            if following:
                offset = header.end() + following.start()
                return text[:offset] + "\n".join(missing) + "\n\n" + text[offset:]
    heading = "" if SHARED_HEADING in lines else SHARED_HEADING + "\n\n"
    separator = "" if not text or text.endswith("\n\n") else "\n" if text.endswith("\n") else "\n\n"
    return text + separator + heading + "\n".join(missing)


def document_fits(name, text):
    return name in DEFAULT_DOCUMENTS and isinstance(text, str) and "\x00" not in text


def validate_document(name, text):
    if not document_fits(name, text):
        raise MemoryError("invalid_document_content", "Invalid Markdown", 422)
    validate_memory_content(text, source="admin", limit=len(text))


KEYWORDS = re.compile(r" <!-- keywords: (\[.*\]) -->$")
TOKEN = re.compile(r"[0-9a-z가-힣]+")
HANGUL = re.compile(r"[가-힣]{2,}")
STOPWORDS = {"기억", "앞으로", "알려줘", "사용자", "합니다", "있어", "이거", "해주세요", "the", "for", "and", "this", "that"}
MEMORY_FILENAME = re.compile(r"(?<![a-z0-9_.-])([a-z0-9][a-z0-9_-]{0,47}\.md)(?![a-z0-9_.-])", re.IGNORECASE)
TOPIC_LINK = re.compile(r"\[([^\]\n]+)\]\(((?:memory/)?[a-z0-9][a-z0-9_-]{0,47}\.md)\)", re.IGNORECASE)


def topic_links(note):
    return list(dict.fromkeys(match.group(2) for match in TOPIC_LINK.finditer(note)))


def _terms(text):
    words = TOKEN.findall(text.casefold())
    return {word for word in words if len(word) > 1 and word not in STOPWORDS}


def _korean_pairs(terms):
    return {word[index:index + 2] for word in terms if HANGUL.fullmatch(word)
            for index in range(len(word) - 1)} - STOPWORDS


def _entries(text):
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        note = re.sub(r"^(?:[-*+] |\d+\. )", "", line)
        if match := KEYWORDS.search(note):
            try:
                keywords = json.loads(match.group(1))
            except ValueError:
                keywords = []
            if all(isinstance(keyword, str) for keyword in keywords):
                yield note[:match.start()], keywords
                continue
        yield note, []


def _editable_content(raw):
    return "\n".join(KEYWORDS.sub("", line) for line in raw.splitlines())


def _target(lines, replaces):
    positions = [i for i, line in enumerate(lines) if any(note == replaces for note, _ in _entries(line))]
    if len(positions) != 1:
        raise MemoryError("general_memory_target_unverified", "Entry changed or ambiguous", 409)
    return positions[0]


def _replace_line(line, old, new, keywords=()):
    # Keep indentation, list markers, trailing whitespace and existing retrieval hints.
    prefix = re.match(r"^\s*(?:[-*+] |\d+\. )?", line)[0]
    suffix = line[len(prefix) + len(old):]
    if keywords:
        suffix = " <!-- keywords: " + json.dumps(keywords, ensure_ascii=False) + " -->"
    return prefix + new + suffix


def _duplicate(replaces):
    if replaces is not None:
        raise MemoryError("general_memory_conflict", "New value already exists. Old value retained", 409)
    return False


def page(name, content, offset=0, budget=READ_WINDOW):
    stop = min(len(content), offset + budget)
    if stop < len(content):
        end = content.rfind("\n", offset, stop)
        if end > offset:
            stop = end + 1
    result = {"name": name, "content": content[offset:stop], "truncated": stop < len(content), "offset": offset}
    if result["truncated"]:
        result.update(next_offset=stop, reason="budget")
    return result


class GeneralContextStore:
    def __init__(self, root):
        self.root = root / "agent_workspaces"

    def scope(self, owner_id):
        path = self.root / _safe_segment(owner_id, "owner")
        if self.root.is_symlink() or path.is_symlink() or (path / "memory").is_symlink():
            raise MemoryError("invalid_memory_path")
        return path

    def initialize_key(self, owner_id, instructions, *, rollback):
        self.scope(owner_id).mkdir(parents=True, mode=0o700, exist_ok=False)
        rollback.callback(self.purge, owner_id)
        if instructions is not None:
            self.write_instructions(owner_id, instructions)
        self.ensure_documents(owner_id)

    def ensure_documents(self, owner_id):
        (self.scope(owner_id) / "memory").mkdir(parents=True, mode=0o700, exist_ok=True)
        for name in DEFAULT_DOCUMENTS:
            if not self.markdown_path(owner_id, name).exists():
                self.write_markdown(owner_id, name, (KEY_DEFAULTS / name).read_text(encoding="utf-8").rstrip("\n"))

    def add_instruction_rules(self, owner_id, rules):
        current = self.instructions(owner_id) or ""
        # Retire only byte-identical server rules. User edits and all session instructions survive.
        current_clean="".join(line for line in current.splitlines(keepends=True)
            if hashlib.sha256(line.rstrip("\r\n").encode()).hexdigest() not in RETIRED_SDK_RULES)
        merged = merge_shared_rules(current_clean, rules)
        if merged != current:
            self.write_instructions(owner_id, merged)

    def instructions(self, owner_id):
        return self.markdown(owner_id, AGENTS)

    def write_instructions(self, owner_id, text):
        self.write_markdown(owner_id, AGENTS, text)

    def markdown_path(self, owner_id, name):
        if name not in DEFAULT_DOCUMENTS:
            normalize_topic(name)
            if not name.endswith(".md"):
                raise MemoryError("invalid_markdown_filename")
        path = self.scope(owner_id) / name
        if path.is_symlink():
            raise MemoryError("invalid_markdown_filename")
        return path

    def markdown(self, owner_id, name):
        path = self.markdown_path(owner_id, name)
        return path.read_bytes().decode() if path.exists() else None

    def write_markdown(self, owner_id, name, content):
        if name not in DEFAULT_DOCUMENTS or "\x00" in content:
            raise MemoryError("invalid_document_content")
        _atomic_write_text(self.markdown_path(owner_id, name), content)

    def documents(self, owner_id):
        self.ensure_documents(owner_id)
        return [*DEFAULT_DOCUMENTS, *(self.relative(path) for path in self.topics(owner_id) if path.name != MEMORY)]

    def document_view(self, owner_id, name):
        if name not in self.documents(owner_id):
            raise MemoryError("document_not_found", "Document not found", 404)
        content = self.markdown(owner_id, name) or ""
        view = {"name": name, "content": content, "revision": hashlib.sha256(content.encode()).hexdigest()}
        return view

    def save_document(self, owner_id, name, content, revision):
        if self.document_view(owner_id, name)["revision"] != revision:
            raise MemoryError("memory_version_conflict", "Document changed", 409)
        if name in DEFAULT_DOCUMENTS:
            validate_document(name, content)
            self.write_markdown(owner_id, name, content)
        else:
            validate_document(MEMORY, content)
            _atomic_write_text(self.markdown_path(owner_id, name), content)
        return self.document_view(owner_id, name)

    def upload(self, owner_id, name, part):
        """One partial upload per document. A new first part supersedes an abandoned upload."""
        view = self.document_view(owner_id, name)
        if view["revision"] != part.expected_revision:
            raise MemoryError("memory_version_conflict", "Document changed", 409)
        result = self.receive_upload(self.scope(owner_id), name, part)
        if isinstance(result, dict):
            return result
        return self.save_document(owner_id, name, result, part.expected_revision)

    @classmethod
    def receive_upload(cls, scope, name, part):
        directory = scope / ".uploads"
        if directory.is_symlink():
            raise MemoryError("invalid_memory_path")
        directory.mkdir(mode=0o700, exist_ok=True)
        key = hashlib.sha256(name.encode()).hexdigest()
        identity = hashlib.sha256((part.upload + part.expected_revision + part.sha256).encode()).hexdigest()
        path = directory / (key + "." + identity)
        if not part.offset:
            for old in directory.glob(key + ".*"):
                old.unlink()
        result = cls.write_part(path, part)
        if not part.final:
            return result
        return cls.finish_upload(path, part.sha256)

    @staticmethod
    def write_part(path, part):
        try:
            chunk = base64.b64decode(part.chunk, validate=True)
        except ValueError as exc:
            raise MemoryError("invalid_chunk") from exc
        if path.is_symlink() or (path.stat().st_size if path.is_file() else 0) != part.offset:
            raise MemoryError("upload_out_of_order", "Restart upload", 409)
        with path.open("ab") as handle:
            handle.write(chunk)
        return {"offset": part.offset + len(chunk)}

    @staticmethod
    def finish_upload(path, expected_hash):
        try:
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected_hash:
                raise MemoryError("upload_checksum_mismatch", "Invalid file digest", 422)
            return data.decode()
        except UnicodeDecodeError as exc:
            raise MemoryError("invalid_markdown_encoding") from exc
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def validate_model_document(name, current, updated):
        from .approvals import approval_policy_blocks
        from .general_fact_policy import POLICY_BLOCK, fact_policy

        validate_document(name, updated)
        if name == AGENTS and (
            approval_policy_blocks(updated) != approval_policy_blocks(current)
            or POLICY_BLOCK.findall(updated) != POLICY_BLOCK.findall(current or "")
            or fact_policy(updated) != fact_policy(current)
        ):
            raise MemoryError("protected_document_policy", "Edit permissions in Settings", 403)
        validate_memory_content(updated, source="model", limit=len(updated))

    def remember_document(self, owner_id, name, rule, replaces, *, section="앞으로도 참고할 사용자 정보", check_only=False):
        validate_memory_content(rule, source="model")
        current = self.markdown(owner_id, name) or ""
        lines = current.splitlines()
        position = _target(lines, replaces) if replaces is not None else None
        if rule == replaces:
            return False
        if any(value == rule for value, _ in _entries(current)):
            return _duplicate(replaces)
        if position is not None:
            lines[position] = _replace_line(lines[position], replaces, rule)
        else:
            insert_entry(lines, section, "- " + rule)
        updated = "\n".join(lines)
        self.validate_model_document(name, current, updated)
        if not check_only:
            self.write_markdown(owner_id, name, updated)
        return True

    @staticmethod
    def relative(path):
        return MEMORY if path.name == MEMORY else "memory/" + path.name

    def topics(self, owner_id):
        scope = self.scope(owner_id)
        paths = []
        if self.markdown_path(owner_id, MEMORY).is_file():
            paths.append(scope / MEMORY)
        for path in sorted((scope / "memory").glob("*.md"), reverse=True):
            if path.is_file() and not path.is_symlink():
                try:
                    normalize_topic("memory/" + path.name)
                except MemoryError:
                    continue
                paths.append(path)
        return paths

    def index(self, owner_id):
        return ("MEMORY.md and memory/YYYY-MM-DD.md (KST). The catalog covers up to 31 recent journals. "
                "Search older notes or request an exact date. Today: " + journal_name())

    def remember(self, owner_id, topic, note, keywords=(), replaces=None, *, expected_revision=None,
                 section=None, check_only=False):
        topic = normalize_topic(topic)
        validate_memory_content("\n".join((note, *keywords)), source="model")
        path = self.markdown_path(owner_id, topic)
        if not path.exists() and topic not in (MEMORY, journal_name()):
            raise MemoryError("memory_topic_not_found", "New journal entries use today's KST date", 422)
        body = self.markdown(owner_id, topic)
        if body is None:
            body = (KEY_DEFAULTS / MEMORY).read_text() if topic == MEMORY else f"# {path.stem}\n"
        if expected_revision is not None and hashlib.sha256(body.encode()).hexdigest() != expected_revision:
            raise MemoryError("memory_version_conflict", "Memory changed since read", 409)
        lines = body.splitlines()
        position = _target(lines, replaces) if replaces is not None else None
        if note == replaces:
            return False
        self.validate_topic_links(owner_id, note)
        normalized = note.rstrip(".。").casefold()
        if any(value.rstrip(".。").casefold() == normalized for i, line in enumerate(lines) if i != position
               for value, _ in _entries(line)):
            return _duplicate(replaces)
        if position is None:
            insert_entry(lines, section or SECTIONS["MEMORY" if topic == MEMORY else "progress"],
                         _replace_line("- ", "", note, keywords))
        else:
            lines[position] = _replace_line(lines[position], replaces, note, keywords)
        if not check_only:
            _atomic_write_text(path, "\n".join(lines) + "\n")
        return True

    def validate_topic_links(self, owner_id, note):
        for name in topic_links(note):
            if not self.markdown_path(owner_id, normalize_topic(name)).is_file():
                raise MemoryError("general_memory_reference_not_found", "Missing memory reference", 404)

    def topic_catalog(self, owner_id, *, include_previews=False):
        """List topics for model selection. Only proactive check-ins use note previews."""
        catalog = []
        for path in self.topics(owner_id)[:32]:
            if path.is_symlink() or not path.is_file():
                continue
            entries = list(_entries(path.read_text(encoding="utf-8")))
            samples = entries if len(entries) <= 2 else [entries[0], entries[-1]]
            if not entries and not include_previews:
                continue
            catalog.append({"file": self.relative(path), "entries": len(entries),
                            **({"preview": [text[:100] for text, _ in samples]} if include_previews else {}),
                            "keywords": list(dict.fromkeys(k[:64] for _, keys in entries for k in keys))[:6]})
        return catalog

    def relevant(self, owner_id, text):
        words = _terms(text)
        short_words = {word for word in TOKEN.findall(text.casefold()) if len(word) == 1}
        pairs = _korean_pairs(words)
        if not (words or short_words):
            return []
        matches = []
        files = self.topics(owner_id)
        available = {self.relative(path) for path in files}
        for path in files:
            for note, keywords in _entries(path.read_text(encoding="utf-8")):
                entry_words = _terms(TOPIC_LINK.sub(r"\1", note))
                entry_keywords = _terms(" ".join(keywords))
                score = (3 * len(words & entry_words) + 5 * len(words & entry_keywords)
                         + len(pairs & _korean_pairs(entry_words | entry_keywords))
                         + 3 * len(short_words.intersection(TOKEN.findall(" ".join(keywords).casefold()))))
                if score < 2 and any(HANGUL.fullmatch(key) and
                                     any(word.startswith(key) for word in words) for key in entry_keywords):
                    score = 2
                if score >= 2:
                    entry = {"topic": self.relative(path)[:-3], "text": note}
                    targets = [name for name in topic_links(note) if name in available]
                    if targets:
                        entry["reference_topics"] = targets
                    matches.append((score, entry))
        matches.sort(key=lambda item: item[0], reverse=True)
        return [entry for _, entry in matches[:5]]

    def lookup(self, owner_id, filenames=(), *, index=None, observed=None, offset=0):
        requested = list(dict.fromkeys(filenames))
        result = {"index": index or self.index(owner_id), "files": [], "missing": []}
        if not requested:
            result["catalog"] = self.topic_catalog(owner_id)
            return result
        for name in requested:
            name = normalize_topic(name)
            raw = self.markdown(owner_id, name)
            if raw is None:
                result["missing"].append(name)
                continue
            text = _editable_content(raw)
            item = page(name, text, offset, max(1, READ_WINDOW // len(requested)))
            result["files"].append(item)
            if observed is not None:
                chunk = item["content"]
                if offset and text[offset-1:offset] != "\n":
                    chunk = chunk.partition("\n")[2]
                if item["truncated"] and not chunk.endswith("\n"):
                    chunk = chunk.rpartition("\n")[0]
                observed.extend(self.observed_entries(name, raw, (v for v, _ in _entries(chunk))))
        return result

    @staticmethod
    def observed_entries(name, raw, notes):
        topic = name.removesuffix(".md")
        if topic not in DOCUMENT_TOPICS:
            revision = hashlib.sha256(raw.encode()).hexdigest()
            for note in notes:
                yield {"topic": topic, "text": note, "revision": revision}

    def read_topics(self, owner_id):
        return [
            {"name": self.relative(path), "entries": [note for note, _ in _entries(path.read_text(encoding="utf-8"))]}
            for path in self.topics(owner_id) if any(_entries(path.read_text(encoding="utf-8")))
        ]

    def topic_for_edit(self, owner_id, topic):
        path = self.markdown_path(owner_id, normalize_topic(topic))
        if not path.is_file():
            raise MemoryError("memory_topic_not_found", "General memory file not found", 404)
        raw = path.read_bytes().decode()
        return path, raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def read_topic_file(self, owner_id, topic):
        path, raw, revision = self.topic_for_edit(owner_id, topic)
        return {"name": self.relative(path), "content": _editable_content(raw), "revision": revision}

    def edit_topic_entry(self, owner_id, topic, entry, replacement, expected_revision, *, check_only=False):
        """Apply exactly the approved line change, preserving other lines and the topic itself."""
        name = normalize_topic(topic)
        path, raw, revision = self.topic_for_edit(owner_id, name)
        if revision != expected_revision:
            raise MemoryError("memory_version_conflict", "Topic changed since read", 409)
        lines = raw.splitlines(keepends=True)
        position = _target(lines, entry)
        if replacement is None:
            del lines[position]
        else:
            if list(_entries(replacement)) != [(replacement, [])] or not replacement.isprintable() or "<!--" in replacement:
                raise MemoryError("invalid_memory_content")
            # Apply the existing validation for secrets, links, duplicate facts and size.
            self.remember(owner_id, name, replacement, replaces=entry, expected_revision=revision, check_only=True)
            line = lines[position]
            lines[position] = _replace_line(line, entry, replacement)
        if not check_only:
            _atomic_write_text(path, "".join(lines))
        return {"name": name, "action": "delete" if replacement is None else "replace",
                "edited": not check_only, "file_deleted": False}

    def delete_topic_file(self, owner_id, topic, expected_revision):
        name = normalize_topic(topic)
        if name == MEMORY:
            raise MemoryError("reserved_memory_file")
        path, _, revision = self.topic_for_edit(owner_id, topic)
        if revision != expected_revision:
            raise MemoryError("memory_version_conflict")
        files = self.topics(owner_id)
        if any(name in topic_links(p.read_text(encoding="utf-8")) for p in files if p != path):
            raise MemoryError("general_memory_topic_referenced")
        path.unlink()
        return {"deleted": True, "name": name}

    def purge(self, owner_id):
        scope = self.scope(owner_id)
        if scope.exists():
            shutil.rmtree(scope)
