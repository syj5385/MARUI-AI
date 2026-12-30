"""Model-facing authoring contract and compatibility text for executable builds."""
import json

from . import tool_schema, tool_testing
from .sheets_mcp_client import SheetsMcpError


# Keep the choice before the large SDK and editing contracts. Scope is independent.
CHOICE = (
    "Choose by outcome before writing. Honor an explicit instruction-only or executable request. "
    "Check existing skills and tools first. Reuse a match or extend it within scope. "
    "Use instructions for writing, judgment, formatting or sequencing existing tools. "
    "Prefer an executable for repeatable calculations (even simple formulas with boundaries, units or rounding), "
    "validation, batch or file processing, persistent state and new external actions. "
    "When results must be reproducible implement and test the rule, even if you can solve one example mentally. "
    "Markdown adds context to unrelated chats. Executables cost a tool call. "
    "Choose session vs library separately. Ask only about consequential ambiguity."
)
REGISTRATION = (
    "Announce changes first. For instructions only, use skill_create with name and instructions, "
    "then skill_promote with skill_id and version for library registration. "
    "For executable skills check search and requests before coding. Use build(scope=session) for local use, "
    "promote an existing session tool, or submit a new explicitly requested library tool. "
    "Check proposals and search before installing. Check saved scope and linked_channels. "
    "Report the type, scope and what was actually tested. Structural checks do not prove execution."
)
DECISION_GUIDE = (
    "For new rule-based decisions (thresholds, exceptions, holds or refusals), require status:string, "
    "confirmed:boolean and reason:string in output_schema and return all three on every branch. "
    "Set confirmed=true for authoritative values including zero. Explain the applied rule in the user's "
    "language, particularly minimums and overrides. For holds, refusals and invalid input use false, "
    "omit decision values and provide next_action:string when useful. Test these fields and omissions. "
    "Skip this for plain lookups and instruction-only skills. Preserve existing contracts."
)
GUIDE = (
    DECISION_GUIDE + " "
    "Use requests.skill_template for SKILL.md. Adapt it to the user's language. "
    "Write YAML name (lowercase hyphenated slug) and description with request phrases. "
    "For build/submit supply full instructions. Front-load the entry's purpose and distinguishing inputs "
    "in its first 160 characters. Group by outcome with required fields and a safe JSON example "
    "marked json tool=entry_name. Document approval, expected results, failures and recovery. "
    "Add references/tool-usage.md only for shared rules missing from the schema (public, up to 1000 characters). "
    "Link long exceptions separately. For cards let the model choose output, check units, totals, missing data "
    "and parity with text. Reuse one staged_html display_block. Never replay uncertain effects. "
    "Check test_coverage and advisory warnings. Keep secrets, identifiers and private data out of examples."
)
CHAT = (
    "Omit code sections for instructions only. Read skill_read before editing. "
    "For behavior changes use one skill_apply with SKILL.md, affected files, examples, tests and declarations. "
    "Preserve personal text, unrelated files and permissions. Re-read saved changes. "
    "Use repair alone for a code fix preserving documented behavior."
)
FIELD = "Full SKILL.md matching requests.skill_template. Include only applicable sections."

# Instructions for filling the sections, never installed as a skill.
TEMPLATE = """---
name: sample-skill
description: 어떤 요청에 어떤 결과를 제공하는지 한 문장으로 쓴다.
---

# 업무 이름

## 사용 조건과 준비
적용할 대화와 대상, 필요한 연결·패키지·권한·승인, 비슷한 기능과의 선택 기준을 적는다.

## 요청별 빠른 실행
실행형은 요청별 도구 이름·필수 입력·예시를 연결한다. 도구 설명 첫 160자에 사용자가 부르는 말과 구별 기준을 넣는다.
규격만으로 알 수 없는 공통 절차는 필요하면 references/tool-usage.md에 공개 가능한 내용만 1,000자 이내로 쓴다. 긴 예외 절차는 해당 참조 파일에 둔다.

## 실행 절차
대상 식별부터 결과 확인까지 실제 순서와 분기를 적는다. 실행 기능은 등록 이름과 필수 입력, 단위, 기본값을 명시한다.

## 사용 예시
실행 스킬은 입력 규격에 맞는 가상의 JSON과 예상 결과를 짝지어 쓴다. 입력 코드 블록 첫 줄의 json 뒤에 tool=실행항목명을 쓰면 그 항목의 규격과 대조한다. 지침 전용은 요청과 처리 예시로 설명한다.

## 결과 확인과 오류 대응
핵심 요구별 성공 조건과 이를 확인할 합성 시험을 짝짓는다. 실제 반환 필드, 미검증 경로, 실패 원인별 비교 방법과 재시도 중단 조건을 적는다.
새 규칙 판정 도구는 status·confirmed·reason을 모든 결과에 포함하고 각 판정 분기에서 근거를 정한다. 확정값은 0도 그대로 전달한다.
미확정 시 대체값을 계산하지 않고 사유와 필요한 next_action을 안내한다. 단순 조회나 지침형에는 강제하지 않는다.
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
