"""Persistent instructions and selective long-term memory for a Gateway key."""
from bisect import bisect_right
import hashlib
import json
from pathlib import Path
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
KEY_DEFAULTS = Path(__file__).with_name("general_defaults")


# Only this curated section is distributed to existing keys. Other defaults remain seed-only.
SHARED_HEADING = "## 도구 개발과 SDK 확장"
_default_agent = (KEY_DEFAULTS / "AGENT.md").read_text(encoding="utf-8")
_shared_section = _default_agent.split(SHARED_HEADING + "\n", 1)[1].split("\n## ", 1)[0]
SHARED_RULES = tuple(line for line in _shared_section.splitlines() if line.startswith("- "))
SHARED_REVISIONS = {hashlib.sha256(rule.encode()).hexdigest(): rule for rule in SHARED_RULES}
PERSONAL_AGENT_LIMIT = 10_000
OTHER_DOCUMENT_LIMIT = 6_000
AGENT_LIMIT = PERSONAL_AGENT_LIMIT + len(SHARED_HEADING) + 4 + len("\n".join(SHARED_RULES))


# Only exact retired server defaults are removed. Personal edits must survive.
_RETIRED_DEFAULTS = frozenset({
    "2109637bec662d86cced553e54549d553d3539411ad5371dab0252a3acb01374",
    "fe818813d0379253d8e42b2d5d2b2d7e3e7e967a4d40cb4130e511fea0bab4f9",
    "20ae469387d41f8290a96f18090fcdbf4e59d1611ffbd2722d522c81aea36bad",
    "b436b77ae2ccbbecf090a6105a41913ac8053336b53f02a4c93f194032b8b7c9",
    "3ffa541841d496dbf3a70e0675b6262981460ad739c1964086eb59d3e3abe52e",
    "52e245fd6cc9dd1245711131cdeaf78cdce8a623920dbad2087e0521434a6c6b",
    "21d4416754102f83ec975b1bdaa2a2f8ceb3e666dc5bbe39b98c87a1adc00eb4",
    "aedf87021213c44a32b406f1124b2a086a53b94508d51bb2751b65e966bb0291",
    "1ede5fc96711d4641558b3c1ffa72d69a4906104fc1b6a22d71d69b144398357",
})

def merge_shared_rules(text, rules=SHARED_RULES):
    """Merge exact server defaults while preserving personal wording and section layout."""
    text = "".join(line for line in text.splitlines(keepends=True)
                   if hashlib.sha256(line.rstrip("\r\n").encode()).hexdigest() not in _RETIRED_DEFAULTS)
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
    if name != "AGENT.md":
        return len(text) <= OTHER_DOCUMENT_LIMIT
    if len(text) <= PERSONAL_AGENT_LIMIT:
        return True
    if len(text) > AGENT_LIMIT:
        return False
    # Reserve headroom only for the actual common lines, never for arbitrary extra input.
    lines = set(text.splitlines())
    allowance = sum(len(rule) + 1 for rule in SHARED_RULES if rule in lines)
    if allowance and SHARED_HEADING in lines:
        allowance += len(SHARED_HEADING) + 3
    return len(text) <= PERSONAL_AGENT_LIMIT + allowance


def validate_document(name, text):
    if not document_fits(name, text) or "\x00" in text:
        limit = (f"{PERSONAL_AGENT_LIMIT} characters plus shared tool guidance" if name == "AGENT.md"
                 else f"{OTHER_DOCUMENT_LIMIT} characters")
        raise MemoryError("invalid_document_content", f"Invalid Markdown or exceeds {limit}", 422)


STARTER_TOPICS = ("workflows.md", "visualization-card.md")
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


def _bounded_prefixes(contents, budget):
    """Share space, then spend spare characters on whole lines in selection order."""
    if sum(map(len, contents)) <= budget:
        return list(map(len, contents))
    ends = []
    for text in contents:
        offsets = [0]
        offset = 0
        for line in text.splitlines(keepends=True):
            offset += len(line)
            if offset == len(text) or any(_entries(line)):
                offsets.append(offset)
        ends.append(offsets)
    sizes = [0] * len(contents)
    # Water-fill the shares before rounding to avoid favoring the last large file.
    order = sorted(range(len(contents)), key=lambda i: len(contents[i]))
    remaining = budget
    for position, i in enumerate(order):
        share = min(len(contents[i]), remaining // (len(order) - position))
        remaining -= share
        sizes[i] = ends[i][bisect_right(ends[i], share) - 1]
        budget -= sizes[i]
    # An oversized first line must not starve complete entries in other files.
    for i, offsets in enumerate(ends):
        size = offsets[bisect_right(offsets, sizes[i] + budget) - 1]
        budget -= size - sizes[i]
        sizes[i] = size
    return sizes


class GeneralContextStore:
    def __init__(self, root):
        self.root = root / "general_context"

    def scope(self, owner_id):
        return self.root / _safe_segment(owner_id, "owner")

    def initialize_key(self, owner_id, instructions, *, rollback):
        """Seed a new owner. Shared instruction updates are applied separately."""
        scope = self.scope(owner_id)
        scope.mkdir(parents=True, mode=0o700, exist_ok=False)
        rollback.callback(self.purge, owner_id)
        for name in DEFAULT_DOCUMENTS:
            if name == "AGENT.md" and instructions is not None:
                self.write_instructions(owner_id, instructions)
            else:
                self.write_markdown(owner_id, name, (KEY_DEFAULTS / name).read_text(encoding="utf-8").rstrip("\n"))
        for name in STARTER_TOPICS:
            text = (KEY_DEFAULTS / "topics" / name).read_text(encoding="utf-8")
            validate_memory_content(text, source="admin")
            _atomic_write_text(scope / "topics" / name, text)
        self.index(owner_id)

    def add_instruction_rules(self, owner_id, rules):
        path = self.markdown_path(owner_id, "AGENT.md")
        current = path.read_bytes().decode("utf-8") if path.exists() else ""
        merged = merge_shared_rules(current, rules)
        if merged != current:
            _atomic_write_text(path, merged + "\n")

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
        view = {"name": name, "content": content, "revision": hashlib.sha256(content.encode()).hexdigest()}
        if name == "AGENT.md":
            view["max_length"] = AGENT_LIMIT
        return view

    def save_document(self, owner_id, name, content, revision):
        if self.document_view(owner_id, name)["revision"] != revision:
            raise MemoryError("memory_version_conflict", "Document changed", 409)
        validate_document(name, content)
        self.write_markdown(owner_id, name, content)
        return self.document_view(owner_id, name)

    @staticmethod
    def validate_model_document(name, current, updated):
        from .approvals import approval_policy_blocks
        from .general_fact_policy import POLICY_BLOCK, fact_policy

        validate_document(name, updated)
        if name == "AGENT.md" and (
            approval_policy_blocks(updated) != approval_policy_blocks(current)
            or POLICY_BLOCK.findall(updated) != POLICY_BLOCK.findall(current or "")
            or fact_policy(updated) != fact_policy(current)
        ):
            raise MemoryError("protected_document_policy", "Edit permissions in Settings", 403)
        validate_memory_content(updated, source="model")

    def remember_document(self, owner_id, name, rule, replaces, *, check_only=False):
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
            lines.append("- " + rule)
        updated = "\n".join(lines)
        self.validate_model_document(name, current, updated)
        if not check_only:
            self.write_markdown(owner_id, name, updated)
        return True

    def topics(self, owner_id):
        return sorted(p for p in (self.scope(owner_id) / "topics").glob("*.md") if p.is_file() and not p.is_symlink())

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

    def remember(self, owner_id, topic, note, keywords=(), replaces=None, *, expected_revision=None, check_only=False):
        topic = normalize_topic(topic)
        validate_memory_content("\n".join((note, *keywords)), source="model")
        files = self.topics(owner_id)
        path = self.scope(owner_id) / "topics" / topic
        if path.is_symlink():
            raise MemoryError("invalid_memory_topic", "Invalid memory path", 400)
        body = path.read_text(encoding="utf-8") if path.exists() else f"# {path.stem}\n"
        if expected_revision is not None and (path not in files or hashlib.sha256(body.encode()).hexdigest() != expected_revision):
            raise MemoryError("memory_version_conflict", "Topic changed since read", 409)
        lines = body.splitlines()
        position = _target(lines, replaces) if replaces is not None else None
        if note == replaces:
            return False
        self.validate_topic_links(owner_id, note, files=files)
        normalized = note.rstrip(".。").casefold()
        for other in files:
            raw = body if other == path else other.read_text(encoding="utf-8")
            if any(value.rstrip(".。").casefold() == normalized
                   for i, line in enumerate(raw.splitlines()) if other != path or i != position
                   for value, _ in _entries(line)):
                return _duplicate(replaces)
        if path not in files and len(files) >= MAX_TOPICS:
            raise MemoryError("memory_topic_limit", "General memory topic limit reached", 422)
        if position is None:
            lines.append(_replace_line("- ", "", note, keywords))
        else:
            lines[position] = _replace_line(lines[position], replaces, note, keywords)
        updated = "\n".join(lines) + "\n"
        if len(updated) > MAX_FILE_CHARS:
            raise MemoryError("memory_content_too_large", "General memory topic is full", 422)
        if not check_only:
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

    def lookup(self, owner_id, filenames=(), *, index=None, observed=None):
        available = {path.name: path for path in self.topics(owner_id)}
        if index is None:
            index = self.index(owner_id)
        # A read of memory.md returns the index itself. A general overview also
        # supplies a bounded sample of recent entries across the available topics.
        requested = list(dict.fromkeys(name for name in filenames if name != "memory.md"))
        result = {"index": index, "files": [], "missing": [name for name in requested if name not in available]}
        if filenames:
            sources = {name: available[name].read_text(encoding="utf-8") for name in requested if name in available}
            contents = [_editable_content(raw) for raw in sources.values()]
            sizes = _bounded_prefixes(contents, MAX_FILE_CHARS)
            for (name, raw), text, size in zip(sources.items(), contents, sizes):
                prefix = text[:size].removesuffix("\n")
                file = {"name": name, "content": prefix, "truncated": size < len(text)}
                if file["truncated"]:
                    file.update(omitted_entries=sum(1 for _ in _entries(text[size:])),
                                reason="budget", read_separately=name)
                result["files"].append(file)
                if observed is not None:
                    observed.extend(self.observed_entries(name, raw, (v for v, _ in _entries(prefix))))
            return result
        budget = 3500
        for name, path in available.items():
            raw = path.read_text(encoding="utf-8")
            entries = [note for note, _ in _entries(raw)]
            included = []
            for entry in entries[-2:]:
                if len(entry) > budget:
                    break
                budget -= len(entry)
                included.append(entry)
            if observed is not None:
                observed.extend(self.observed_entries(name, raw, included))
            result["files"].append({"name": name, "entries": included, "truncated": len(included) < len(entries)})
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

    def edit_topic_entry(self, owner_id, topic, entry, replacement, expected_revision, *, check_only=False):
        """Apply exactly the approved line change, preserving other lines and the topic itself."""
        name = normalize_topic(topic)
        path = self.scope(owner_id) / "topics" / name
        if (name == "memory.md" or name[:-3] in DOCUMENT_TOPICS or name.upper() in DEFAULT_DOCUMENTS
                or path.parent.is_symlink() or path.is_symlink()):
            raise MemoryError("invalid_memory_topic")
        _, raw, revision = self.topic_for_edit(owner_id, name)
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
        path = self.scope(owner_id) / "topics" / name
        if (name == "memory.md" or name[:-3] in DOCUMENT_TOPICS or name.upper() in DEFAULT_DOCUMENTS
                or path.parent.is_symlink() or path.is_symlink()):
            raise MemoryError("invalid_memory_topic")
        _, previous, revision = self.topic_for_edit(owner_id, topic)
        if revision != expected_revision:
            raise MemoryError("memory_version_conflict")
        files = self.topics(owner_id)
        if any(name in topic_links(p.read_text(encoding="utf-8")) for p in files if p != path):
            raise MemoryError("general_memory_topic_referenced")
        path.unlink()
        try:
            self.index(owner_id)
        except Exception:
            _atomic_write_text(path, previous)
            raise
        return {"deleted": True, "name": name}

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
