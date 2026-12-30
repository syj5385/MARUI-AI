"""Concise failure explanations. Do not include raw tool input or exception messages."""
from .store import encoded

REASONS={
    "tool_sdk_repair_ready": ("SDK 도구 수정본을 모의 시험으로 검증하고 저장했습니다.","실제 작업은 재실행하지 않았습니다. 이전 실행 결과를 확인하고 새 요청에서 버전과 승인을 확인하세요."),
    "invalid_secret_contract": ("보안 입력 규격이 맞지 않습니다.","detail.path와 hint를 확인하세요. 로컬 첨부 암호는 requests.attachment_contract를 사용하세요."),
    "temporary_secret_required": ("이 대화와 대상에 맞는 임시 입력이 없습니다.","필드와 대상을 확인하고 tool_secure_input으로 임시 입력을 요청하세요."),
    "temporary_secret_expired": ("임시 입력이 교체됐거나 원래 요청이 만료됐습니다.","원래 첨부와 대화 맥락을 확인하세요. 실행을 자동 반복하지 마세요."),
    "temporary_secret_unavailable": ("현재 채널에서 임시 입력을 사용할 수 없습니다.","원래 일반 대화에서 요청하세요."),
    "session_tool_conflict": ("같은 대화에 같은 이름의 도구가 있습니다.","search와 source로 기존 도구를 확인하고 수정은 repair로 진행하세요."),
    "vault_review_required": ("변경된 도구의 계정 연결 확인이 필요합니다.","채팅 재승인이 완료되지 않아 실행을 중지합니다. 거절·만료된 승인을 반복 요청하지 마세요. 만료가 확인되면 답변 아래 새 재승인 카드에서 연결만 갱신하고 실행은 별도 요청하도록 안내하세요. 연결 변경은 도구 연결 관리에서 합니다."),
    "session_tool_not_found": ("이 세션에서 전환할 도구를 찾을 수 없습니다.","원래 대화의 search와 proposals에서 이미 설치됐는지 확인하세요."),
    "search_required_or_limit": ("현재 설정으로 도구 검색이 필요하거나 새 도구 생성 한도에 도달했습니다.","search로 현재 버전을 확인하고 기존 도구는 repair로 수정하세요."),
    "tool_version_changed": ("도구 버전이 변경되었습니다.","search로 현재 ID와 버전을 다시 확인하세요."),
    "tool_in_use": ("사용 중인 도구입니다.","진행 중인 작업이나 연결을 확인하세요."),
    "tool_not_linked": ("현재 채널에 연결되지 않은 도구입니다.","연결 상태를 확인하세요. 다시 설치하지 마세요."),
    "tool_disabled": ("사용이 중지된 도구입니다.","현재 채널의 도구 설정을 확인하세요."),
    "tool_catalog_stale": ("현재 요청의 도구 목록이 이전 상태입니다.","실행 여부를 확인하고 다음 요청에서 최신 목록을 조회하세요."),
    "tool_approval_denied": ("실행 승인을 받지 못했습니다.","거절이나 만료를 우회하지 마세요. 승인 기록을 확인하세요."),
    "tool_action_unsupported": ("이 채널에서 지원하지 않는 관리 작업입니다.","검색 결과의 management_actions를 확인하세요."),
    "tool_not_allowed": ("현재 권한이나 승인 조건으로 이 작업을 진행할 수 없습니다.","연결과 권한을 확인하고 거절된 작업은 반복하지 마세요."),
    "duplicate_skill_tool": ("같은 이름이나 ID의 도구가 이미 있습니다.","기존 도구와 세션 도구를 비교하고 중복 등록하지 마세요."),
    "gateway_capability_pending": ("필요한 기능이 현재 Gateway SDK에 없습니다.","requests에서 모듈과 대체 SDK를 확인하고 해결할 수 없으면 필요한 서버 기능을 설명하세요."),
    "skill_operation_denied": ("이 채널에 제공되지 않은 작업을 요청했습니다.","requests의 SDK 목록과 도구의 선언을 대조하세요."),
    "package_install_declined": ("패키지 설치 승인을 받지 못했습니다. 거절되거나 대기 시간이 만료됐을 수 있습니다.","같은 설치를 반복하지 말고 기존 모듈로 해결할 수 있는지 확인하세요."),
    "package_environment_missing": ("도구에 필요한 패키지 환경이 없습니다.","도구를 다시 실행하기 전에 현재 버전과 패키지 설치 승인 여부를 확인하세요. 승인 화면을 제공할 수 있는 원래 대화에서 진행하세요."),
    "package_install_failed": ("독립 실행 환경에 의존성을 설치하지 못했습니다.","패키지 이름·버전, 저장소 연결과 디스크 상태를 확인하세요."),
    "invalid_tool_dependencies": ("설치할 패키지 규격이 잘못되었습니다.","pip, npm, apt별 이름과 버전을 배열로 보내세요."),
    "tool_test_failed": ("격리 실행 결과가 테스트 조건과 맞지 않습니다.","suite·path·differences·other_failures와 원본 규격을 확인하세요. expected는 전체 일치입니다. 동적 응답은 핵심 값과 생성 필드를 assertions로 검증하고 기존 시험을 약화하지 마세요."),
    "invalid_tool_tests": ("모의 시험 규격이 맞지 않습니다.","expected와 assertions 중 하나만 지정하고 steps의 선언된 작업·순서와 mocks 범위를 확인하세요."),
    "test_example_required": ("테스트 입력 또는 기대 결과가 규격에 맞지 않습니다.","테스트를 규격에 맞게 수정하고 요구사항이 모호한 경우만 질문하세요."),
    "invalid_candidate": ("도구 정의에 누락되거나 잘못된 항목이 있습니다.","도구 이름, 소스, 입출력 규격, 기대 결과와 SDK 모의 응답을 확인하세요."),
    "isolation_unavailable": ("Tool Runner가 응답하지 않습니다.","설정 → 실행환경 관리 → Tool Runner의 실행 현황을 새로고침해 공용 슬롯과 내 대기 작업을 확인하세요. 실제 작업을 중복 실행하지 마세요."),
    "runner_disconnected": ("작업공간에 연결되지 않았습니다.","일반 대화는 설정 → 실행환경 관리 → Task Runner → 상태 보기에서 연결 설정을 확인하세요."),
    "tool_binding_changed": ("검증 중 도구 또는 연결 설정이 변경되었습니다.","search로 현재 버전을 다시 확인하세요."),
}
REASONS.update({
    "skill_edit_denied": ("스킬 수정이 거절되었거나 만료되었습니다.","같은 요청에서 다시 묻거나 교체로 우회하지 마세요."),
})
def explain(code,detail=None):
    reason,fix=REASONS.get(code,("요청한 작업을 완료하지 못했습니다.","오류 코드와 현재 버전·실행 조건을 확인하세요."))
    if code=="invalid_tool_tests" and isinstance(detail,dict) and detail.get("stage")=="test_limits":
        reason=(f"합성 시험 한도를 초과했습니다. {detail['count']}/{detail['max_count']}개, "
                f"{detail['bytes']}/{detail['max_bytes']}바이트입니다.")
        fix=("성공·경계·거절 검증을 유지하며 중복 사례와 긴 예시를 줄이세요. "
             "tests 전체 배열은 비ASCII 문자를 이스케이프한 공백 없는 JSON 기준입니다. "
             "두 한도를 확인한 뒤 수정한 요청을 제출하세요.")
    if code=="tool_test_failed" and detail and detail.get("repair"):
        status=detail["repair"]["status"]
        reason="합성 검증에 실패했습니다. "+{
            "timeout":"자동 수정 요청이 제한 시간을 넘겼습니다.",
            "recheck_timeout":"수정본 재검증이 제한 시간을 넘겼습니다.",
            "budget_exhausted":"남은 시간이 부족해 자동 수정을 중단했습니다.",
            "backend_unavailable":"자동 수정 모델을 사용할 수 없습니다.",
            "context_unavailable":"자동 수정에 필요한 실행 정보를 확인하지 못했습니다.",
            "empty_response":"자동 수정 모델이 코드를 반환하지 않았습니다.",
            "exhausted":"수정본도 검증을 통과하지 못했습니다.",
        }.get(status,"자동 수정을 마치지 못했습니다.")
        fix="detail의 최초 실패와 latest_failure, repair를 구분하세요. 합성 입력과 모의 응답을 점검하고 실제 요청은 다시 실행하지 마세요."
    if isinstance(detail,dict) and detail.get("stage")=="definition" and detail.get("hint"):
        fix=detail["hint"]
    return dict(error=code,detail=detail,reason=reason,next=fix)
