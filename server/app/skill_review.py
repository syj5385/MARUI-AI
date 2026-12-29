"""Advisory, local checks. Never execute examples, resolve URLs or open host paths."""
import json
import posixpath
import re
from urllib.parse import unquote

from . import skill_format, tool_schema

LINK = re.compile(r'\]\(\s*(?:<([^>]+)>|([^)\s]+))(?:\s+"[^"]*")?\s*\)')
FENCE = re.compile(r'^\s*([\x60]{3,}|~{3,})\s*(.*)$')


def warnings(skill):
    paths = {"SKILL.md", *(f["path"] for f in skill.get("files", []))}
    tools = skill.get("tools") or {}
    result = []

    def warn(code, line, message):
        if len(result) < 12:
            result.append(dict(code=code, line=line, message=message))

    if tools:
        for file in skill.get("files", []):
            if file["path"] == skill_format.USAGE_PATH:
                if file.get("encoding") or not file.get("content", "").strip():
                    warn("usage_unavailable", 1, "references/tool-usage.md는 공개 가능한 일반 텍스트로 작성하세요.")
                elif len(file["content"].strip()) > skill_format.USAGE_LIMIT:
                    warn("usage_too_long", 1, "references/tool-usage.md가 1,000자를 넘으면 실행 규격에는 경로만 제공됩니다.")

    def check_example(body, label, context, line):
        parts = label.split()
        if not parts or parts[0].lower() != "json" or not isinstance(tools,dict) or not tools:
            return
        if len(parts) == 2 and parts[1].startswith("tool="):
            name = parts[1][5:]
            if name not in tools:
                warn("unknown_example_tool", line, "예시에 지정한 실행 항목이 없습니다.")
                return
        elif len(parts) == 1:
            names = {word for word in re.findall(r"[\x60]([a-zA-Z0-9_-]+)[\x60]", context) if word in tools}
            if len(names) == 1:
                name = names.pop()
            elif len(tools) == 1 and not names:
                name = next(iter(tools))
                # Other tools and output examples can appear in the same guide.
                if re.search(r"[\x60][a-zA-Z0-9]+_[a-zA-Z0-9_]+[\x60]", context):
                    return
            else:
                return
        else:
            return
        entry = tools[name]
        if not isinstance(entry,dict):
            return
        try:
            value = json.loads(body)
        except (ValueError, RecursionError):
            warn("invalid_json_example", line, "JSON 예시의 문법을 확인하세요.")
            return
        schema = entry.get("input_schema")
        if not isinstance(schema,dict) or not isinstance(value, dict):
            if len(parts) == 2:
                warn("example_schema", line, "실행 입력은 JSON 객체여야 합니다.")
            return
        if len(parts) == 1 and not set(value).intersection(schema.get("properties", {})):
            output = entry.get("output_schema", {})
            if set(value).intersection(output.get("properties", {})):
                return
        try:
            matches=tool_schema.matches(value, schema)
        except (KeyError,TypeError,ValueError,RecursionError):
            return
        if not matches:
            warn("example_schema", line, f"{name}의 예시가 입력 규격과 다릅니다.")

    lines = skill.get("content", "").splitlines()
    start = 0
    if lines and lines[0].strip()=="---" and "---" in lines[1:]:
        start = lines.index("---",1) + 1
    fence = context = ""
    for i in range(start,len(lines)):
        text = lines[i]
        if fence:
            if text.strip().startswith(fence) and not text.strip().strip(fence[0]):
                check_example("\n".join(lines[opening+1:i]), label, context, opening+1)
                fence = context = ""
            continue
        match = FENCE.match(text)
        if match:
            fence,label = match.groups()
            opening = i
            continue
        if text.strip():
            context = text
        for link in LINK.finditer(re.sub(r"[\x60][^\x60]*[\x60]", "", text)):
            target = link.group(1) or link.group(2)
            if target.startswith(("/", "#", "?")) or re.match(r"^[A-Za-z][\w+.-]*:",target):
                continue
            local = posixpath.normpath(unquote(re.split(r"[?#]",target,1)[0]))
            if local not in paths and not any(p.startswith(local+"/") for p in paths):
                warn("missing_relative_link", i+1, "상대 링크의 대상이 스킬에 없습니다.")
        if len(result)>=12:
            break
    return result
