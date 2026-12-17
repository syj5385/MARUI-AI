# 전환 전 검토 기록

아래는 전환 전 검토본이다. 구형 양식 병행 제안은 채택하지 않았다. [현재 구현](../IMPLEMENTATION.md)에서는 모든 키가 새 구조를 사용하고 기존 파일은 원위치에 보존한다.

**판정**　v1.0은 새 키용 문서와 동작 명세로 사용할 수 있다. 현행 서버에 바로 복사할 수는 없다. 먼저 키 발급, 문서 로딩, 권한과 기억 저장 경로를 함께 전환해야 한다. 이 검토에서 서버 소스·운영 키·설정은 변경하지 않았다.

**검토 기준**　2026-12-16 로컬 LLMServer/server 작업본. Git 기준점은 492ba0f이며 커밋되지 않은 변경도 포함한다. 이전 개인 키의 문서와 대화는 사용하지 않았다. 기존 서버의 기본 문서는 기능과 계약을 비교하는 용도로만 확인했다.

## 1. 임시 키로 확인한 전환 장애

| 재현 결과 | 기존 코드의 근거 | 필요한 변경 |
| --- | --- | --- |
| 기본·개인 문구·빈 문자열 모두 공통 항목 20개가 병합됨 | app/keys.py의 issue, app/store.py의 apply_shared_instructions, app/general_context.py의 SHARED_REVISIONS | 소유자별 양식 버전을 저장한다. 구형 초기화·병합 함수를 새 양식에 그대로 실행하지 않는다. |
| AGENTS·SOUL·IDENTITY·BOOTSTRAP은 설정 목록에 보이지만 두 채널의 기본 모델 입력에는 없음 | app/general_context.py의 documents와 app/service.py의 general_context_for_turn, general_base_messages | 목록과 실행 문서 선택을 같은 정의에서 파생한다. 파일의 존재만으로 활성화하지 않는다. |
| “모아”를 단독 근거로 한 일반 기억 쓰기가 길이 검사에서 거절됨 | app/general_memory_tools.py의 MemoryWrite, app/general_instructions.py의 ProposedMemory | 첫 설정의 질문과 사용자의 짧은 답을 같은 설정 단계로 검증한다. 일반 기억의 검증을 일괄 해제하지 않는다. |
| MEMORY.md의 루트 편집은 거부됨. 소문자 파일의 임의 본문은 색인 생성 때 덮어써짐 | app/general_context.py의 markdown_path, index, lookup | 새 문서는 버전별 별도 경로에 저장한다. 원문과 재생성 가능한 검색 색인의 경로를 분리한다. 대소문자 구분에 의존하지 않는다. |
| 날짜별 경로는 기존 주제명 검사를 통과하지 못하며 기존 주제 수 한도는 20개 | app/service_memory.py의 normalize_topic, MAX_TOPICS 및 app/general_context.py의 remember | 날짜 전용 저장·조회 경로를 둔다. 키와 실제 날짜를 검증하고 임의 경로는 받지 않는다. 일지에 서비스 주제 개수 제한을 상속하지 않는다. |
| 새 AGENTS.md는 현행 일반 문서 글자 수 검사에서 거절됨 | app/general_context.py의 document_fits, app/main.py의 GeneralMemoryPutBody, app/chat_web/app.js의 편집기 | 신규 문서에만 고정 글자 수 상한을 없앤다. 저장, 모델 편집, 전송, 모델 문맥 한도를 분리한다. |

임시 저장소에서 세 종류의 키를 발급해 저장된 지침과 두 채널의 기본 메시지를 검사했다. 토큰 교체와 DB 재개방 이후 동일한 문구가 각각 한 번 유지됐다. 이 결과는 현행 양식의 기준이다. 새 양식으로 세션이 동작했다는 증거로 사용할 수 없다.

## 2. 초안에서 해결한 모순과 누락

| 쟁점 | v1.0 기준 |
| --- | --- |
| “네가 정해”와 임의의 성격 생성 | 첫 설정에서 명시적으로 맡긴 항목에만 적용한다. 사용자 신상이나 이후 변경 권한을 추정하지 않는다. |
| 한 단어의 답, 호칭 없음, 보류, 저장 거부 | 설정한 값과 미결정 상태를 구분한다. 보류는 다음 대화에서 반복 질문하지 않는다. 저장 거부는 개인화 문서와 일지에도 적용한다. |
| 사용자 기억과 세션 지침 | 현재 세션 지침을 다른 세션으로 옮기지 않는다. 키 전체 규칙은 명시적인 변경 요청으로만 수정한다. 특정 문체의 작성물은 성격 변경으로 해석하지 않는다. |
| 기억과 승인 | 기억은 참고 자료다. 현행 승인 규칙과 허용된 도구 결과 필드를 모델이 수정하는 Markdown에서 독립시킨다. |
| 사용자 발언과 도구 결과 | 원래 사용자 발화, 검증된 출처, 도구·모델이 생성한 문구를 구분한다. 정정·삭제는 원문, 대상 범위, 승인, 충돌을 확인한다. |
| 서비스 위임과 공개 검색 | 개인 대화는 업무에 필요한 조건만 전달한다. 공개 검색에는 비공개 데이터를 전달하지 않는다. 서비스 문서와 개인 문서의 쓰기 경로를 구별한다. |
| 사용자 요청과 능동 행동 | 현재 결과를 만드는 데 필요한 작업은 수행한다. 추가 개발은 먼저 제안한다. 자율 발화만으로 조사·실행·기억 저장을 시작하지 않는다. |
| 도구 수명과 인증 | 발견, 설치, 자동 등록, 합성 진단, 계정 등록과 외부 실행 성공을 구분한다. 실시간 권한·지원 규격은 해당 요청의 도구 안내를 따른다. |
| 기기 예약과 사용자 알림 | 기기 예약·루틴은 앱이 담당한다. 사용자 알림, 서비스 예약, 직접 도구 실행을 구별한다. 두 곳에 같은 예약을 만들지 않는다. |
| 카드와 긴 작업 | 작업 중 진행 보고와 카드 내부 상태를 분리한다. 카드의 초안 복원은 외부 저장 허가가 아니다. |

## 3. 서버 전환 순서

### ① 저장과 권한

- 기존 키는 현행 양식에 둔다. 새 양식은 별도의 버전과 소유자 경로로 발급한다. 운영 전환 전에는 격리된 시험 키로 두 양식을 함께 검증한다. 파일명 치환이나 디렉터리 덮어쓰기는 하지 않는다.
- 새 키의 기본 문서는 여섯 개와 빈 memory 폴더다. 사용자 지정·빈 지침을 발급할 때는 개인 입력값을 구분해 보존하고 필수 공통 규칙은 한 번만 적용한다. 공통 항목의 버전과 반영 이력을 키별로 유지한다. 개인 편집·삭제와 세션별 원문을 재시작이나 토큰 교체로 되돌리지 않는다.
- 기존 키의 marui-approval, marui-memory 동작은 유지한다. 새 양식에서는 설정 기반의 별도 권한으로 관리한다. app/approvals.py의 instruction_decision과 app/general_fact_policy.py의 fact_policy, app/service.py의 lookup_general_fact가 같은 권한을 보도록 연결한다. 누락된 규칙으로 자동 허용하거나 기존 거부를 해제하지 않는다.
- app/main.py, app/general_context.py, app/general_instructions.py, app/markdown_edit.py와 채팅·키 관리 편집기를 함께 수정한다. 요청 단위 크기와 무결성 검사를 유지하고, 불완전한 업로드나 동시 편집으로 기존 원문을 잃지 않게 한다.

### ② 첫 만남, 보통 대화와 기존 세션

- 첫 사용자 대화만 소유자별 설정 진행권을 얻는다. 일반과 Instant 동시 진입, 보류, 건너뛰기, 설정 중 세션 삭제, 짧은 답과 저장 실패를 시험한다. BOOTSTRAP 완료 여부는 별도 상태에서 읽는다.
- Codex는 app/backend.py의 thread_params에 세션 지침을 전달하고 app/service.py에서 문서 변경분을 주입한다. Antigravity는 별도 블록과 연결 캐시를 쓰며, 현재 신규 세션의 개별 instructions 입력은 app/main.py에서 제한한다. 두 모델의 기존 지원 범위를 보존하고 지원되지 않는 사용자 지정 세션 기능을 약속하지 않는다.
- 문서 삭제와 비우기도 변경으로 전달한다. 캐시에서 빠졌다는 사실만으로 이전 모델 문맥이 지워지지 않는다. 최신 스냅샷이 이전 값을 무효화하고 설정 완료 후 이전 부트스트랩 지시가 재실행되지 않는지 확인한다. 도구 규격 변경 시 기존 대화 ID와 세션 지침을 보존하고 필요한 실행 스레드만 갱신한다.
- app/instant.py의 초기화 판단, app/chat_plan.py의 계획, app/service.py의 최종 요약, app/schedules.py의 예약과 자율 발화에도 같은 버전 판단을 적용한다. 자동화·서비스·내부 계획·일회성 API 요청은 최초 설정을 시작할 수 없다.

### ③ 기억과 편집

- app/general_memory_tools.py의 읽기 대상, app/general_context.py의 DOCUMENT_TOPICS, app/general_instructions.py의 근거 검증, app/service.py의 저장 제안·완료 처리와 채팅 UI 알림을 하나의 문서 정의에 맞춘다. 기존 서비스 내부의 memory.md 등은 이름과 동작을 유지한다.
- 동일한 이름과 사용자 호칭을 분리한다. 자동 기억은 IDENTITY·SOUL·AGENTS 변경을 허용하지 않는다. 개인화 문서와 일지는 마크다운 편집, 키 설정, 서비스 문서, 도구 상태 저장 경로로 우회하지 않는다.
- 날짜별 기록은 원래 요청과 날짜를 연결해 중복을 막는다. 사용자 동의 범위를 지키며 최근 대화 요약을 사용자 근거로 바꾸지 않는다. 변경·삭제 후 검색 색인과 이후 대화 재노출을 확인한다. 구형 대화 원문의 보관과 기억 삭제 안내를 구분한다.

### ④ 응답과 연동

- 관리형 서비스 단건과 계획 외 묶음은 현재 서비스 원문 전달·단순 결합 경로가 있다. 도구와 서비스 실행을 다시 시키지 않고 원래 대화에서 결과를 종합한다. 승인 카드·첨부·서비스 실패 정보와 원본 출처를 유지한다.
- 실시간 도구 규격, 네트워크와 인증, SDK·패키지 허용 범위, 진단·버전 관리, 시각화 카드와 미디어 규격은 아래 표의 실행 안내에서 공급한다. 고정 템플릿으로 해당 기능을 활성화하지 않는다.
- 설정의 원문, 실제 모델 입력, 노출 도구 목록과 사용자가 본 결과를 같은 시험 요청으로 비교한다. 데스크톱과 모바일 웹, MaruiAndroid WebView 확인은 실행 코드 반영 후 수행한다.

## 4. 공통 지침과 실행 안내의 분담

| 영역 | 코드를 기준으로 유지할 세부 동작 |
| --- | --- |
| app/tool_development.py, app/tool_testing.py | SDK 사용 전 모의 시험, 예상된 거절은 ok=false와 안전한 이유로 검증, 실제 오류와 구분. 승인된 패키지 해시만 사용. 대기·배포·설치·실행 상태별 후속 처리 |
| app/secure_actions.py, app/vault.py, app/tool_capabilities.py | 설치된 도구와 고정 대상을 확인한 보안 입력, 계정 사용 승인과 도구 승인 분리, 채널별 계정 범위, 네트워크 대상과 전송 정보 안내, 비밀값 노출 금지 |
| app/tool_management.py, app/tool_data.py, app/tool_optimization.py | 연결 채널별 변경, 버전 이력과 복원, 가져오기·내보내기 승인, 상태와 파일의 범위·리비전, 최적화와 진단의 독립된 결과 |
| app/service_documents.py, app/service_cache.py, app/chat_plan.py | 서비스 문서 변경 허용 설정, 충돌 확인, 조회 결과의 유효 기간과 무효화, 의존 단계와 원본 요청의 관계 |
| app/scheduled_tools.py, app/schedules.py | 직접 도구 예약의 대상·버전·회차 승인과 수신처 제한, 스마트홈 앱과 예약 실행 주체 분리, 자율 발화 직전 재검사 |
| app/reply_views.py, app/interactive_view.py, app/chat_web | 지원되는 미리보기와 첨부 형식, 보안 카드, 기존 도구 버전, 상태 저장 한도, 실행 오류와 복원, 영상 소스 및 표시 조건 |
| app/task_progress.py, app/instant.py | 실제 진행 정보 전달, 현재 대화의 초기화 경계와 요약, 다른 세션의 원문 비노출 |

세부 안내를 동적으로 제공하는 경우 새 세션과 기존 세션에서 모두 확인해야 한다. 연결되지 않은 도구의 설명이 남아 있거나 필요한 안내가 실제 호출에 누락되면 전환을 보류한다.

## 5. 검증 범위와 재현

현행 서버에서 선택한 24개 테스트 파일의 **403건이 통과**했다. 첫 묶음 313건 중 312건은 기본 환경에서 통과했다. 임시 Unix 소켓을 열지 못한 Antigravity 모의 세션 1건은 소켓 생성이 허용된 환경에서 개별 재실행해 통과했다. 추가 묶음 90건도 통과했다. 경고는 별도로 집계되었으며 전체 서버 테스트를 모두 실행한 것은 아니다.

- [임시 키 검사 결과](baseline.txt)와 [재현 코드](probe.py)는 현행 구현의 제약을 확인하는 자료다. 개인 키, 원문, 운영 토큰을 입력하거나 출력하지 않는다. 임시 데이터베이스와 임시 암호화 키는 종료 시 정리한다.
- server 디렉터리에서 서버 가상환경 Python으로 probe.py를 실행해 전환 전 기준을 확인했다. 전환 후 검증은 tests/test_workspace.py와 tests/test_gateway.py를 사용한다.
- 이번 검증에는 실제 외부 기기 제어, 운영 서버 배포, 실제 모델을 사용한 대화 품질 평가, 새 문서 로더, 웹과 Android 화면 검증이 포함되지 않는다. 아래 명령은 현행 테스트를 재현하는 용도다.

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest -q -p no:cacheprovider --disable-warnings --tb=short tests/test_gateway.py tests/test_memory_edit.py tests/test_memory_edit_resume.py tests/test_service_documents.py tests/test_service_cache.py tests/test_tool_development.py tests/test_execution_approval.py tests/test_tool_extensions.py tests/test_tool_data.py tests/test_scheduled_tools.py tests/test_tool_library.py tests/test_tool_management.py tests/test_vault.py tests/test_tool_diagnostics.py tests/test_web_research.py tests/test_antigravity.py
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest -q -p no:cacheprovider --disable-warnings --tb=short tests/test_direct_network.py tests/test_tool_optimization.py tests/test_extension_workflow.py tests/test_tool_history.py tests/test_tool_access.py tests/test_sdk_runtime.py tests/test_development.py tests/test_runner_files.py
```
