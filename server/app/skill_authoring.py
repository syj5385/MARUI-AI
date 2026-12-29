"""Model-facing authoring contract and compatibility text for executable builds."""
import json

from . import tool_schema, tool_testing
from .sheets_mcp_client import SheetsMcpError


GUIDE = (
    "For every new skill, send complete SKILL.md in instructions on build/submit. "
    "Adapt action=requests skill_template, replacing every placeholder. Use YAML name (lowercase hyphenated slug) and description "
    "(purpose and when to use), then concise actionable Markdown in the user's language. "
    "Document channel, prerequisites, access and approvals, steps, real entry names, safe synthetic JSON "
    "matching input_schema, output checks, failures, recovery and relative links to existing files. "
    "Keep domain logic in the skill. Put user phrases in the YAML description and entry descriptions. "
    "Group SKILL.md by user outcome. For frequent paths show the entry, required fields and one small example. "
    "Use references/tool-usage.md for shared public runtime instructions (up to 1000 characters, no secrets). "
    "Keep long exceptions in linked references. Reuse complete schemas and verified results. "
    "Let the model choose supported output formats. For a ready-made card define the data, units, totals, "
    "empty/error states and verification fields in the skill. Test text and card variants. "
    "Reuse the same card and staged_html display_block without replaying side effects. "
    "Map each core goal to a representative success test and observable evidence. Check test_coverage and explain untested paths. "
    "Test success and rejection separately. On tool_test_failed preserve the initial diagnosis and report automatic repair status separately. "
    "Separate mock results, acceptance and confirmed effects. Never retry uncertain writes. "
    "Keep secrets, personal records and real identifiers out of examples. "
    "On edits check current instructions, source, declarations and tests. Preserve custom rules, metadata "
    "and unrelated files. Keep changed behavior and documentation in sync. Verify saved version and scope. Check advisory warnings for broken links and invalid example inputs. Mark fenced JSON input examples with json tool=entry_name to disambiguate. Fix the guide without repeating live effects."
)
CHAT = (
    "For instruction-only skill_create, use name and instructions with a concrete workflow and outcome, "
    "omit inapplicable code sections. Before editing read the current SKILL.md via skill_read. "
    "For behavior changes use one skill_apply with full SKILL.md and affected files, examples, tests and "
    "any changed declarations. Check reference paths and re-read the saved skill. "
    "Use repair alone only for a code fix that preserves documented behavior."
)
FIELD = (
    "Full SKILL.md for a new skill. Include purpose and usage conditions, prerequisites, procedure, "
    "safe examples, observable success and failure handling. See requests.skill_template."
)

# Instructions for filling the sections, never installed as a skill.
TEMPLATE = """---
name: sample-skill
description: 어떤 요청에 어떤 결과를 제공하는지 한 문장으로 쓴다.
---

# 업무 이름

## 사용 조건과 준비
적용할 대화와 대상, 필요한 연결·패키지·권한·승인, 비슷한 기능과의 선택 기준을 적는다.

## 요청별 빠른 실행
사용자가 자주 쓰는 요청 표현을 설명과 도구 설명에 넣고, 원하는 결과별로 도구 이름·필수 입력·짧은 예시를 연결한다.
공통 실행법은 필요하면 references/tool-usage.md에 공개 가능한 내용만 1,000자 이내로 쓴다. 긴 예외 절차는 해당 참조 파일에 둔다.

## 실행 절차
대상 식별부터 결과 확인까지 실제 순서와 분기를 적는다. 실행 기능은 등록 이름과 필수 입력, 단위, 기본값을 명시한다.

## 사용 예시
실행 스킬은 입력 규격에 맞는 가상의 JSON과 예상 결과를 짝지어 쓴다. 입력 코드 블록 첫 줄의 json 뒤에 tool=실행항목명을 쓰면 그 항목의 규격과 대조한다. 지침 전용은 요청과 처리 예시로 설명한다.

## 결과 확인과 오류 대응
핵심 요구별 성공 조건과 이를 확인할 합성 시험을 짝짓는다. 실제 반환 필드, 미검증 경로, 실패 원인별 비교 방법과 재시도 중단 조건을 적는다.
모의 시험, 명령 접수, 화면 표시, 외부 저장·적용을 구분한다.

## 출력과 검증
지원하는 형식 중 모델이 요청에 맞게 선택한다. 카드가 필요하면 같은 실행에서 사용할 필드·단위·합계·빈 결과·오류·검증 근거를 정의한다.
일반 응답과 카드의 결과 일치, 승인 거부와 불확실한 결과, 복원 시 중복 실행 방지를 시험한다. 제공하지 않는 형식은 문서에서 뺀다.

## 관련 자료
실제로 있는 scripts/, references/, assets/ 파일만 필요한 단계에서 상대 링크로 연결한다.
"""


def _sample_schema(schema):
    # Defaults, constants, enumerations and examples can carry real account IDs.
    shape = {"type": schema.get("type", "object" if "properties" in schema else "string")}
    if "properties" in schema:
        shape["properties"] = {key: _sample_schema(value) for key, value in schema["properties"].items()}
        shape["required"] = schema.get("required", [])
    return shape


def _fields(schema):
    names = [key for key in schema.get("properties", {}) if key.isidentifier() and len(key) <= 64]
    return ", ".join(f"`{key}`" for key in names[:12])


def executable(name, entry):
    """Older clients may omit instructions. Never publish their test inputs or mock responses."""
    schema = entry["input_schema"]
    lines = [f"# {name}", "", "## 사용 조건", entry["description"],
             "현재 채널에서 연결과 실행 권한을 확인한다."]
    if entry.get("secret_fields"):
        from .secret_contract import binding, local_file
        if local_file(entry):
            lines.append("로컬 첨부 전용으로 외부·LAN 통신이 차단된다. 암호나 원본을 결과로 반환하지 않는다.")
        if scope:=binding(entry):
            lines.append(f"일반 대화에서 tool_secure_input의 binding={scope} 보안 입력을 사용한다. 첨부는 정확한 사용자 파일 ref를 확인하고 실행마다 승인을 받는다. 예약에서는 실행하지 않는다.")
        if any(f.get("binding","tool")=="tool" for f in entry["secret_fields"]):
            lines.append("대상에 연결된 계정을 확인하고 인증 정보는 Gateway의 계정 연결로만 전달한다. 비밀값 재승인 후에는 승인된 남은 작업만 이어간다. vault_review_required가 남으면 중단한다. 만료 시 답변 아래 새 재승인 카드는 연결만 갱신하며 실행에는 별도 요청이 필요하다. 재승인 카드의 기술 정보에서 도구 버전과 필드 연결을 확인할 수 있다.")
    if entry.get("operations"):
        lines.append("tool_sdk_repair_ready는 모의 검증을 마친 상태다. 원래 작업을 반복하지 않고 실제 처리 여부를 먼저 확인한다.")
        lines.append("필요한 Gateway 작업은 " + ", ".join(entry["operations"]) + "이다.")
    lines.extend(["", "## 실행 절차", f"현재 버전의 `{name}` 입력 규격에서 필수 값과 형식을 확인한다."])
    if schema.get("required"):
        required = [k for k in schema["required"] if isinstance(k,str) and k in schema.get("properties", {}) and k.isidentifier() and len(k) <= 64]
        if required:
            lines.append("필수 입력 항목 중 " + ", ".join(f"`{k}`" for k in required[:12]) + " 값을 확인한다.")
    if keys := _fields(schema):
        lines.append("입력 규격에서 " + keys + " 항목을 확인한다.")
    lines.append("요청한 범위에 맞게 값을 구성해 한 번 호출한다.")
    if not entry.get("secret_fields"):
        try:
            sample = tool_testing.sample(_sample_schema(schema))
        except SheetsMcpError:
            sample = None
        if sample is not None and tool_schema.matches(sample, schema):
            raw = json.dumps(sample, ensure_ascii=False, allow_nan=False)
            if len(raw) <= 800:
                lines.extend(["", "## 입력 형식 예시", "구조를 보여 주는 합성 입력이다. 실제 호출에는 확인된 값을 쓴다.",
                              "```json", raw, "```"])
    lines.extend(["", "## 결과 확인과 오류 대응"])
    if keys := _fields(entry["output_schema"]):
        lines.append("반환된 " + keys + " 항목을 출력 규격과 대조한다.")
    lines.extend(["모의 검증과 실제 실행을 구분하고 요청한 결과가 확인된 범위만 보고한다.",
                  "입력 오류는 누락된 필드와 형식을 확인한다. 권한이 없거나 승인이 거절되면 중단한다.",
                  "외부 반영 여부가 불분명하면 반복 실행하지 말고 상태를 먼저 확인한다.",
                  "", f"[실행 코드]({entry['path']})"])
    return "\n".join(lines)
