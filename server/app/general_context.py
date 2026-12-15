"""Persistent instructions and selective long-term memory for a Gateway key."""
import hashlib
import json
import re
import shutil

from .service_memory import (
    MAX_FILE_CHARS, MAX_TOPICS, MemoryError, _atomic_write_text, _safe_segment, normalize_topic, validate_memory_content,
)

LEGACY_MEMORY_HEADING = "\n\n## 대화에서 기억한 지침\n"
PROFILE = "USER.md"
STYLE = "RESPONSE_STYLE.md"
INSTANT = "INSTANT.md"
INSTANT_DEFAULT = """# Instant 대화 지침

- 일상적인 질문은 결론부터 간결하게 답하고 불필요한 서론과 반복을 생략한다.
- 단순한 질문에는 제목과 표를 최소화한다. 요청하지 않은 후속 질문은 삼간다.
- 사용자가 자세한 설명을 요청하거나 복잡한 작업을 맡기면 필요한 내용을 충분히 담는다.
- 현재 질문과 관련 없는 이전 대화를 끌어오지 않는다.
- 현재 사용자가 명시적으로 새 맥락을 요청한 경우에만 이전 대화와 분리한다.
- 사용자 지침, 장기기억, 도구 권한 및 승인 정책을 준수한다.
- 답변 길이와 구성에 한해서만 RESPONSE_STYLE.md보다 이 지침을 우선한다.
"""
SCHEDULE = "SCHEDULE.md"
SCHEDULE_DEFAULT = """# 대화 예약 지침

- 현재 요청에서 나중에 메시지를 받거나 작업을 실행하려는 의도가 분명할 때 예약합니다.
- 이전 대화에서 시간과 대상을 확인합니다. 예를 들어 내일 오전 10시 진료를 이야기한 뒤 “한 시간 전에 알려줘”라고 하면 내일 오전 9시로 예약합니다.
- 사용자가 지정한 문구는 그대로 보냅니다. 실행할 때 조사가 필요하면 AI 작업으로 예약합니다.
- 시간이나 대상이 모호하면 먼저 확인합니다. 예시, 번역, 사용법 질문은 예약하지 않습니다.
"""
DOCUMENT_TOPICS = {
    "document-user": PROFILE, "document-response-style": STYLE, "document-instant": INSTANT,
    "document-schedule": SCHEDULE, "document-agent": "AGENT.md",
}
DEFAULT_DOCUMENTS = ("AGENT.md", PROFILE, STYLE, SCHEDULE, INSTANT)
EMPTY_INDEX = "# 장기기억 색인\n"
KEYWORDS = re.compile(r" <!-- keywords: (\[.*\]) -->$")
TOKEN = re.compile(r"[0-9a-z가-힣]+")
HANGUL = re.compile(r"[가-힣]{2,}")
STOPWORDS = {"기억", "앞으로", "알려줘", "사용자", "합니다", "있어", "이거", "해주세요", "the", "for", "and", "this", "that"}
MEMORY_FILENAME = re.compile(r"(?<![a-z0-9_.-])([a-z0-9][a-z0-9_-]{0,47}\.md)(?![a-z0-9_.-])", re.IGNORECASE)
TOPIC_LINK = re.compile(r"\[([^\]\n]+)\]\(([a-z0-9][a-z0-9_-]{0,47}\.md)\)", re.IGNORECASE)


def topic_links(note):
    return list(dict.fromkeys(match.group(2).lower() for match in TOPIC_LINK.finditer(note)))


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


class GeneralContextStore:
    def __init__(self, root):
        self.root = root / "general_context"

    def scope(self, owner_id):
        return self.root / _safe_segment(owner_id, "owner")

    def instructions(self, owner_id):
        path = self.markdown_path(owner_id, "AGENT.md")
        return path.read_text(encoding="utf-8").rstrip("\n") if path.exists() else None

    def write_instructions(self, owner_id, text):
        _atomic_write_text(self.scope(owner_id) / "AGENT.md", text + "\n" if text else "")

    def markdown_path(self, owner_id, name):
        from .markdown_edit import BASENAME
        if not BASENAME.fullmatch(name) or name.lower() == "memory.md":
            raise ValueError("invalid_markdown_filename")
        path = self.scope(owner_id) / name
        if path.is_symlink() or (name.lower() == "agent.md" and name != "AGENT.md"):
            raise ValueError("invalid_markdown_filename")
        return path

    def markdown(self, owner_id, name):
        path = self.markdown_path(owner_id, name)
        return path.read_text(encoding="utf-8").rstrip("\n") if path.exists() else None

    def write_markdown(self, owner_id, name, content):
        _atomic_write_text(self.markdown_path(owner_id, name), content + "\n" if content else "")

    def ensure_instant(self, owner_id):
        if not self.markdown_path(owner_id, INSTANT).exists():
            self.write_markdown(owner_id, INSTANT, INSTANT_DEFAULT)

    def ensure_documents(self, owner_id):
        self.ensure_instant(owner_id)
        if not self.markdown_path(owner_id, SCHEDULE).exists():
            self.write_markdown(owner_id, SCHEDULE, SCHEDULE_DEFAULT)
        for name, heading in ((PROFILE, "사용자 프로필"), (STYLE, "답변 형식")):
            if not self.markdown_path(owner_id, name).exists():
                self.write_markdown(owner_id, name, "# " + heading)

    def documents(self, owner_id):
        from .markdown_edit import BASENAME
        self.ensure_documents(owner_id)
        existing = sorted(path.name for path in self.scope(owner_id).glob("*.md")
                          if path.is_file() and not path.is_symlink() and BASENAME.fullmatch(path.name)
                          and path.name.lower() != "memory.md")
        return list(dict.fromkeys((*DEFAULT_DOCUMENTS, *existing)))

    def document_view(self, owner_id, name):
        if name not in self.documents(owner_id):
            raise MemoryError("document_not_found", "Document not found", 404)
        content = self.markdown(owner_id, name) or ""
        return {"name": name, "content": content, "revision": hashlib.sha256(content.encode()).hexdigest()}

    def save_document(self, owner_id, name, content, revision):
        if self.document_view(owner_id, name)["revision"] != revision:
            raise MemoryError("memory_version_conflict", "Document changed", 409)
        if len(content) > 6000 or "\x00" in content:
            raise MemoryError("invalid_document_content", "Invalid Markdown or exceeds 6000 characters", 422)
        self.write_markdown(owner_id, name, content)
        return self.document_view(owner_id, name)

    @staticmethod
    def validate_model_document(name, current, updated):
        from .approvals import approval_policy_blocks
        from .general_fact_policy import POLICY_BLOCK, fact_policy

        if len(updated) > 6000 or "\x00" in updated:
            raise MemoryError("invalid_document_content", "Invalid Markdown or exceeds 6000 characters", 422)
        if name == "AGENT.md" and (
            approval_policy_blocks(updated) != approval_policy_blocks(current)
            or POLICY_BLOCK.findall(updated) != POLICY_BLOCK.findall(current or "")
            or fact_policy(updated) != fact_policy(current)
        ):
            raise MemoryError("protected_document_policy", "Edit permissions in Settings", 403)
        validate_memory_content(updated, source="model")

    def remember_document(self, owner_id, name, rule, replaces):
        validate_memory_content(rule, source="model")
        current = self.markdown(owner_id, name) or ""
        lines = current.splitlines()
        if any(value == rule for value, _ in _entries(current)):
            return False
        if replaces:
            matches = [i for i, line in enumerate(lines) if line.strip() in (replaces, "- " + replaces, "* " + replaces, "+ " + replaces)]
            if len(matches) != 1:
                raise MemoryError("general_memory_target_unverified", "Entry changed or ambiguous", 409)
            i = matches[0]
            lines[i] = lines[i][:lines[i].rindex(replaces)] + rule
        else:
            lines.append("- " + rule)
        updated = "\n".join(lines)
        self.validate_model_document(name, current, updated)
        self.write_markdown(owner_id, name, updated)
        return True

    def topics(self, owner_id):
        return sorted((self.scope(owner_id) / "topics").glob("*.md"))

    def index(self, owner_id):
        scope = self.scope(owner_id)
        topics = self.topics(owner_id)
        expected = EMPTY_INDEX + "".join(f"- {path.stem}\n" for path in topics)
        path = scope / "memory.md"
        if path.exists():
            if path.read_text(encoding="utf-8") != expected:
                _atomic_write_text(path, expected)
        else:
            _atomic_write_text(path, expected)
        return expected

    def remember(self, owner_id, topic, note, keywords=(), replaces=None):
        topic = normalize_topic(topic)
        validate_memory_content("\n".join((note, *keywords)), source="model")
        files = self.topics(owner_id)
        self.validate_topic_links(owner_id, note, files=files)
        normalized = note.rstrip(".。").casefold()
        for path in files:
            if any(existing.rstrip(".。").casefold() == normalized for existing, _ in _entries(path.read_text(encoding="utf-8"))):
                return False
        path = self.scope(owner_id) / "topics" / topic
        if path not in files and len(files) >= MAX_TOPICS:
            raise MemoryError("memory_topic_limit", "General memory topic limit reached", 422)
        body = path.read_text(encoding="utf-8") if path.exists() else f"# {path.stem}\n"
        line = "- " + note
        if keywords:
            line += " <!-- keywords: " + json.dumps(keywords, ensure_ascii=False) + " -->"
        if replaces is None:
            updated = body.rstrip() + "\n" + line + "\n"
        else:
            lines = body.splitlines()
            position = next((i for i, existing in enumerate(lines)
                             if any(value == replaces for value, _ in _entries(existing))), None)
            if position is None:
                raise MemoryError("memory_entry_changed", "The memory being replaced has changed", 409)
            lines[position] = line
            updated = "\n".join(lines) + "\n"
        if len(updated) > MAX_FILE_CHARS:
            raise MemoryError("memory_content_too_large", "General memory topic is full", 422)
        _atomic_write_text(path, updated)
        self.index(owner_id)
        return True

    def validate_topic_links(self, owner_id, note, *, files=None):
        targets = topic_links(note)
        if targets:
            available = self.topics(owner_id) if files is None else files
            if set(targets) - {path.name for path in available}:
                raise MemoryError("general_memory_reference_not_found", "Referenced general memory topic not found", 404)

    def topic_catalog(self, owner_id, *, include_previews=False):
        """List topics for model selection. Only proactive check-ins use note previews."""
        catalog = []
        for path in self.topics(owner_id):
            if path.is_symlink() or not path.is_file():
                continue
            entries = list(_entries(path.read_text(encoding="utf-8")))
            samples = entries if len(entries) <= 2 else [entries[0], entries[-1]]
            catalog.append({"file": path.name, "entries": len(entries),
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
        available = {path.name for path in files}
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
                    entry = {"topic": path.stem, "text": note}
                    targets = [name for name in topic_links(note) if name in available]
                    if targets:
                        entry["reference_topics"] = targets
                    matches.append((score, entry))
        matches.sort(key=lambda item: item[0], reverse=True)
        return [entry for _, entry in matches[:5]]

    def lookup(self, owner_id, filenames=(), *, index=None):
        available = {path.name: path for path in self.topics(owner_id)}
        if index is None:
            index = self.index(owner_id)
        # A read of memory.md returns the index itself. A general overview also
        # supplies a bounded sample of recent entries across the available topics.
        requested = [name for name in filenames if name != "memory.md"]
        selected = requested if filenames else list(available)
        result = {"index": index, "files": [], "missing": [name for name in requested if name not in available]}
        budget = MAX_FILE_CHARS if requested else 3500
        for name in selected:
            if name not in available:
                continue
            raw = available[name].read_text(encoding="utf-8")
            if requested:
                content = _editable_content(raw)
                result["files"].append({"name": name, "content": content[:budget], "truncated": len(content) > budget})
                budget -= min(len(content), budget)
                continue
            entries = [note for note, _ in _entries(raw)]
            included = []
            for entry in entries[-2:]:
                if len(entry) > budget:
                    break
                budget -= len(entry)
                included.append(entry)
            result["files"].append({"name": name, "entries": included, "truncated": len(included) < len(entries)})
        return result

    def read_topics(self, owner_id):
        return [
            {"name": path.name, "entries": [note for note, _ in _entries(path.read_text(encoding="utf-8"))]}
            for path in self.topics(owner_id)
        ]

    def topic_for_edit(self, owner_id, topic):
        path = self.scope(owner_id) / "topics" / normalize_topic(topic)
        if not path.is_file():
            raise MemoryError("memory_topic_not_found", "General memory file not found", 404)
        raw = path.read_text(encoding="utf-8")
        return path, raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def read_topic_file(self, owner_id, topic):
        path, raw, revision = self.topic_for_edit(owner_id, topic)
        return {"name": path.name, "content": _editable_content(raw), "revision": revision}

    def update_topic_file(self, owner_id, topic, content, expected_revision):
        path, previous, revision = self.topic_for_edit(owner_id, topic)
        if revision != expected_revision:
            raise MemoryError("memory_version_conflict", "General memory file changed", 409)
        if "\x00" in content:
            raise MemoryError("invalid_memory_content", "Invalid Markdown text", 422)
        validate_memory_content(content, source="admin")
        # Keep retrieval hints only for entries whose text is unchanged.
        internal_lines = {KEYWORDS.sub("", line): line for line in previous.splitlines() if KEYWORDS.search(line)}
        lines = [internal_lines.get(line, line) for line in _editable_content(content).splitlines()]
        updated = "\n".join(lines)
        if len(updated) > MAX_FILE_CHARS:
            raise MemoryError("memory_content_too_large", "General memory topic is full", 422)
        _atomic_write_text(path, updated + ("\n" if updated else ""))
        return self.read_topic_file(owner_id, topic)

    def migrate(self, owner_id, value):
        if self.instructions(owner_id) is not None:
            return
        base, _, memory = value.partition(LEGACY_MEMORY_HEADING)
        if memory.strip():
            _atomic_write_text(self.scope(owner_id) / "topics" / "general.md", "# general\n" + memory.strip() + "\n")
        self.index(owner_id)
        self.write_instructions(owner_id, base)

    def purge(self, owner_id):
        scope = self.scope(owner_id)
        if scope.exists():
            shutil.rmtree(scope)
