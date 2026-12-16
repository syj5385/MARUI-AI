# 직접 통신과 비밀값 보관함 구현 계획

2026-12-16 KST · [단계별 구현 및 배포 상태](TOOL_LIBRARY_STAGE_PROGRESS.md) · 아래 비교표는 변경 전 기준

[목차](TOOL_LIBRARY_INDEX.md) · [기능별 확정 사항](TOOL_DIRECT_SECRETS_DESIGN.md) · [전용 Runner와 현재 운영 기록](TOOL_RUNNER_NETWORK_DESIGN.md) · [기존 실행 승인](TOOL_EXECUTION_APPROVAL.md)

## 1. 결론과 범위

기존 직접 통신 실행기를 유지하고 보관함, 권한 확인, 전용 Runner 전달을 추가한다. 새 경로에서 합성 계정으로 전체 흐름을 통과한 이후에 등록 HTTPS 중계를 폐지한다. 현재 보안 카드의 대상 조회와 인증 시험을 먼저 지우면 새 경로가 준비되기 전까지 자격증명을 입력할 수 없다.

- 마루이는 필요한 필드와 기기별 통신·인증 코드를 정의한다. Gateway는 실제 값을 모델에 노출하지 않고 저장·승인·실행을 관리한다. 외부 서버가 인증을 판정한다. 사용자가 확정한 값은 영구 저장한다. 등록·변경 시 외부 접속과 인증 시험은 없다. 변경·삭제는 해당 키 사용자의 설정 화면에서만 가능하다.
- 일반·Instant는 같은 허가를 쓰고 예약은 그 허가를 참조한다. 관리형 서비스는 서비스 등록 ID별로 독립 승인한다. 개별 도구의 로드 설정, 실행 승인, 공통 SDK의 관리자 배포 승인은 유지한다.
- 네트워크 1자리와 오프라인 4자리, 일회성 컨테이너를 유지한다. 직접 HTTP·HTTPS·RTSP 등 프로토콜 선택은 도구가 담당한다. 새 관리자 네트워크 승인, IP·도메인 사전 등록, Gateway 본체 자율 개발, 폐지된 카메라 서비스 복구는 범위 밖이다. 채팅 웹과 Gateway API의 HTTPS 보호는 유지한다.
- 직접 통신 과정에서 실제 값을 받은 코드와 패키지는 다른 목적지로 전송할 수 있다. 승인 화면에 이 위험과 사용 필드를 알린다. 출력 검사와 전용 컨테이너만으로 의도적인 외부 전송까지 막을 수 없다.

## 2. 대조 근거

2026-12-16 15시대 KST. 로컬 Git 기준점은 `b9c8694`이며 미커밋 변경이 포함된 작업 트리를 읽었다. 커밋 단독으로 아래 결과를 재현할 수 없다.

| 확인 항목 | 관찰 결과 |
|---|---|
| 배포본 대조 | 운영 Gateway 정상 상태, Runner Controller 실행 중. 아래 Gateway 파일 16개와 운영 Controller의 tool_controller.py, runner_skill_worker.py 두 파일이 로컬과 SHA-256 일치. 전체 이미지 동일성을 검사한 것은 아니다. |
| 운영 SQLite 읽기 전용 확인 | 스키마 48. secure_targets, tool_endpoints, tool_media, tool_grants, secure_challenges 각 0건. 원문과 계정은 수집하지 않았다. |
| 중계 전환 영향 | tool_snapshots.entry, skill_catalogs.skills, extension_releases.manifest, extension_drafts.candidate, schedules.spec에서 gateway.http, gateway.media, registered_https 문자열 참조 후보 각 0건. 예약의 도구·버전 참조와 중계 스냅샷을 함께 대조한 후보도 0건. 문자열 집계에는 동적 참조와 이후 변경이 빠질 수 있으므로 전환 직전 재검사한다. |
| 개발 전 자동 시험 | 로컬 15개 모듈을 두 번으로 나눠 100건과 77건, 총 177건 통과. 기존 중계가 작동해야 통과하는 테스트도 포함한다. 신규 기능, 실제 외부 인증, Android 실기기, C211 동작은 검증 전이다. |

대조한 Gateway 파일은 모두 `app/` 아래에 있다.

- secure_actions.py, service_tools.py, tool_access.py, tool_runtime.py, tool_development.py, tool_controller.py, runner_skill_worker.py, scheduled_tools.py
- main.py, chat_web/app.js, key_web/app.js, store.py, general_defaults/AGENT.md, extension_runtime.py, tool_capabilities.py, tool_testing.py

## 3. 구현과 설계의 차이

| 경로 | 현재 코드와 충돌 | 필요한 변경 |
|---|---|---|
| [보안 카드](../app/secure_actions.py) · [API](../app/main.py) | active는 등록된 secure_targets와 일반·Instant 세션에 의존한다. deliver는 고정 GET을 거쳐 accepted일 때만 저장한다. 기존 입력은 once·session·permanent를 받는다. | HTTPS·소유권·일회성 nonce 검사를 유지한다. 보관함 신규 등록·기존 항목 연결·설정 전용 편집을 분리한다. 대화 카드에서 교체·삭제를 요청하면 서버도 거절한다. |
| [기존 허가](../app/tool_access.py) · [DB](../app/store.py) | tool_grants는 등록 연결에 종속되며 일부 값은 HTTP 인증 헤더 형태다. 같은 도구·여러 기기·서비스별 허가를 표현하기 어렵다. | 기존 허가를 원문 접근 허가로 전환하지 않는다. 새 항목, 연결, 허가, 실행 참조를 분리하고 키 삭제·토큰 교체·백업 복구를 검증한다. |
| [도구 개발](../app/tool_development.py) · [스킬 설치](../app/service_tools.py) · [시험](../app/tool_testing.py) | make와 script_tools, cases가 각기 규격을 검사한다. input 또는 expected가 스키마와 달라도 test_example_required 하나로 보일 수 있다. | search·requests에서 실제 규격과 예제를 제공한다. submit·import·repair·자동 설치가 같은 검증기를 사용한다. 실패 인덱스·필드 경로·기대 형식만 반환한다. |
| [버전](../app/tool_history.py) · [실행](../app/tool_runtime.py) | 버전은 entry와 소스 기반이다. 현재 작업 승인 지문만으로는 계정 바꿔치기나 같은 이름의 SDK 재배포를 구별하기 어렵다. | 필드 선언은 entry에 포함한다. 연결과 승인에 계정 ID, 도구 버전, 사용 범위와 실제 SDK 릴리스·패키지 지문을 결합한다. 비밀값의 리비전은 별도로 확인한다. |
| [Controller](../app/tool_controller.py) · [worker](../app/runner_skill_worker.py) | Controller가 실행 중 payload와 연산 이력을 메모리에 보관한다. 직접 통신은 재전송을 제한하지만 일반 입력·연산으로 원문을 보내면 상태에 잔류할 수 있다. | 승인 후 전용 작업에만 일회성 별도 입력을 전달한다. 일반 payload, history, 결과, 예외, 진행 메시지와 첨부에 값이 남지 않게 한다. |
| [예약](../app/scheduled_tools.py) | SCHEDULED에 gateway.network가 없다. 목록·고정 버전·실행 시점 검사와 ScheduledOperations가 함께 작동한다. | 단순 목록 추가로 끝내지 않는다. 대상별 연결과 회차별 승인, 전용 자리, 버전 변경, 서비스 허가 미상속, 재시작 후 중복 방지를 모두 연결한다. |
| [SDK](../app/extension_runtime.py) · [배포·재개](../app/extension_deploy.py) | registered_https가 후보 규격과 검증 코드에 남고, 재개 시 gateway.http를 추가한다. | none·direct는 유지한다. 모델 안내, 합성 시험, 과거 릴리스 로드, 되돌리기, 복원 경로에서 폐지한 중계가 재활성화되지 않게 한다. |
| [미디어](../app/tool_access.py) · [표시](../app/reply_views.py) | 기존 frame과 실시간 미리보기는 중계 작업에 의존한다. 일반 첨부 반환만으로 실시간 표시를 대체할 수 없다. | 직접 도구의 첨부 및 제한된 프레임 전달 경로를 별도로 검증한다. 웹·WebView에서 재생 종료, 재접속 시 자동 재생 금지, 모델에 미디어 원문 미전달을 확인한다. |
| [키별 지침](../app/general_context.py) · [기본 문서](../app/general_defaults/AGENT.md) | 기존 키에는 새 공통 줄을 추가하는 방식이다. 기본 파일만 바꾸면 폐기 문구가 남고 기존 줄이 개인 분량을 차지할 수 있다. | 배포 이력과 정확히 일치하는 관리 문구만 교체한다. 사용자 편집은 보존하고 충돌은 별도 보고한다. 개인 문구·세션 문서·길이 한도 및 모델별 실제 안내를 비교한다. |

## 4. 개발 순서와 단계별 통과 조건

아래 번호는 이번 전환 전용이다. 기존 SDK 1~11단계 및 C211 실기기 검증과 별도로 기록한다. 단계별로 코드·도구 설명·관련 지침·시험을 함께 갱신한다. 통합 전까지 새 기능을 운영 모델에 노출하지 않는다.

| 단계 | 개발 내용 | 다음 단계로 넘어가는 조건 |
|---|---|---|
| 0. 기준 고정 | 기존 파일과 DB 대조, 회귀 시험, 임시 환경에 중계 의존 도구·SDK·예약 및 빈 DB 구성 | 이번에 대조·기준 시험 완료. 구현 시작 시 격리된 구버전 자료와 복구 표본을 만들고 재현해야 한다. |
| 1. 도구 규격 | field ID·표시명·형식·필수 여부·용도만 선언한다. 기본 형식과 복합 필드, 가짜 값 제공 방식, 직접 통신 분기를 하나의 규격으로 만든다. | requests 예제로 설치 전 검사 통과. 잘못된 tests의 input과 expected를 각각 지목한다. 스킬 가져오기와 자동 재개도 동일하게 거부한다. 비밀값 없는 기존 도구는 버전이 바뀌지 않는다. |
| 2. 보관함과 권한 | DB를 추가 방식으로 변경한다. 키별 암호화, 권한·연결과 값의 분리, 사용 시 재검증, 변경 영향 조회와 일괄 처리 API를 만든다. | 같은 별칭의 다른 키 접근 거부, 재시작·토큰 교체 후 보존, 키 폐기 시 정리, 설정 외 교체·삭제 거부. 중복·동시 등록과 변경·철회 경합에서 구버전 전달이 없어야 한다. |
| 3. 전용 Runner 전달 | Controller의 /capabilities에 전달 지원 여부를 추가한다. 새 Gateway와 Controller가 모두 지원할 때만 별도 일회성 입력을 허용한다. | 가상 서버와 합성 계정으로 직접 접속한다. 일반 Runner·개발·진단·다른 작업에는 전달되지 않는다. 승인 대기 중 자리 점유 0, 전체 최대 5개·직접 통신 최대 1개. 취소·시간 초과·재시작·응답 유실 후 중복 송신 0건. |
| 4. 보안 카드·설정 | [채팅 웹](../app/chat_web/app.js)에 신규 등록·기존 선택과 설정 이동을 붙이고, 키별 보관함과 도구 상세 화면을 같은 데이터로 연결한다. | 일반↔Instant 양방향 허가 공유. 저장만으로 외부 접속 0건. 실패 시 같은 카드에 대상과 정제된 사유 표시. 웹·Android WebView에서 복원, 키보드, 줄바꿈, 작은 화면, 원문 미표시, 변경·삭제 취소와 재확인 검증. |
| 5. 서비스·기기·예약 | 서비스 등록별 허가, 도구별 복수 계정과 대상 ID 연결, 일반·Instant 허가를 참조하는 예약을 구현한다. | 아래 시나리오를 모두 통과한다. 서비스 재시작·삭제·동명 재등록, 예약 만료·최신 회차·단발 처리, 파일 입력과 계정 변경을 함께 검증한다. |
| 6. 중계 의존 제거 | 직접 첨부·프레임 경로를 먼저 시험한다. 이후 구형 중계 실행, 관리자 설정, 도구·SDK 계약과 복원 경로를 정리한다. | 중계가 없는 빈 환경에서도 신규 설치·실행 성공. 과거 등록·카드·예약·SDK 복원으로 우회 실행 불가. 기존 독립 도구, 오프라인 SDK, 웹 HTTPS, 일반 첨부 표시와 키별 지침 유지. |
| 7. 통합 및 배포 | 전체 pytest, 격리 Docker, 웹·Android, 복구 연습을 거쳐 아래 순서로 전환한다. 마루이에게 대화로 C211 도구 개발을 요청한다. | 설치 영수증·현재 버전·일반/Instant 연결·모의 인증·실제 기기 결과를 별도 기록한다. 실제 촬영과 방향 변경 등은 사용자 요청과 해당 권한이 있을 때만 검증한다. |

### 데이터와 전달 경계

구체적인 명칭은 구현 제안이다. 키별 보관함 항목은 소유 키·항목 ID·암호문·값 리비전, 기기 연결은 소유 키·도구·범위·대상 ID·항목 참조, 사용 허가는 도구 버전·의존성·필드·승인 조건을 구분한다. 계정 변경과 같은 계정의 비밀번호 교체를 구분한다. 예약에는 참조만 넣는다. 영구 저장과 회차별 실행 승인은 별개다. DB와 암호화 키의 백업·복구를 함께 시험하고 키 파일 유실 시 빈 보관함으로 초기화하지 않는다.

1. 모델은 작업 인자와 기기 식별자만 제출한다. Gateway가 입력 계약·현재 연결·허가를 확인한다. 원문 없이 필요한 승인을 한 카드에서 처리하고 승인 대기 중에는 컨테이너를 잡지 않는다.
2. 전용 자리 확보 후 소유 키, 작업 ID, 계정·연결 리비전, 도구 버전과 의존성, 대상, 활성 허가를 다시 확인한다. 하나라도 바뀌었으면 전달을 중단한다. 암호문을 일반 작업 인자에 넣지 않는다.
3. 인증된 내부 통신으로 해당 작업의 일회성 전달 권한만 소비한다. 별도 표준입력 프레임을 worker가 사용자 코드 로드 전에 받는다. controller의 payload·history·상태 응답·재개 큐·Docker 인자·환경 변수·파일에 값을 보존하지 않는다. 전달 후 응답을 잃으면 자동 재전송하지 않는다.
4. Controller가 작업 응답을 보관하기 전에 결과·연산 프레임을 검사하고 Gateway도 저장·모델 전달 전에 다시 확인한다. 합성 표식을 일반 출력·오류·진행·첨부·프레임·체크포인트로 보내는 시험에서 노출을 차단한다. 외부 전송에 대한 한계는 1절과 같다.

### 필수 기능 시나리오

- **권한** — 실행 승인과 비밀값 사용 허가가 모두 필요하면 중복 카드를 만들지 않는다. 둘 중 하나라도 거부하면 실행하지 않는다. 일반/Instant의 채널 해제와 허가 철회를 구분한다. 자동·조건부·수동 모두 키·버전·필드 제한을 지킨다.
- **기기와 계정** — 공용 계정을 쓰는 두 카메라와 다른 계정의 한 카메라로 시험한다. 이름 변경, 동명 대상, 인증 실패, 연결 실패를 구분한다. 다른 계정으로 재시도하지 않는다. 비밀번호만 바꾸면 원래 허가는 유지하고 이전 전달 건은 폐기한다. 계정 자체나 코드·의존성·허용 필드가 바뀌면 해당 범위를 다시 승인한다.
- **예약** — 실행 시 예약 자체의 always·fixed·scope와 현재 도구의 비밀값 허가를 함께 대조한다. 고정 버전이라도 오래된 허가를 재사용하지 않는다. 사용자 확인이 필요할 때만 기본 24시간을 적용하고 다음 회차가 오면 이전 대기를 만료한다. 계정 변경 시 영향받는 예약을 전체 선택해 보여 주고 제외한 항목은 보류한다.
- **삭제** — 확인 후 연결이 바뀌면 다시 안내한다. 확정 시 항목·허가·대기 승인을 함께 무효화하고 관련 예약만 보류한다. 도구·서비스와 타 계정은 보존한다. 다른 계정을 연결한 뒤 선택한 예약만 다음 회차부터 재개한다. 서비스나 도구 삭제는 보관함 원본을 지우지 않는다.
- **지침** — 공통 변경은 기존 모든 키와 신규 기본·사용자 지정·빈 지침 키에 한 번만 반영한다. [기본 문서](../app/general_defaults/AGENT.md)의 공통 섹션 밖에 있는 기존 중계 문구까지 검사한다. 설정 원문, 기존 스레드·새 스레드, Instant, 서비스, 개발 에이전트, Codex와 Antigravity의 실제 구성 입력을 대조한다. 특정 키의 개인 문구를 다른 키로 옮기지 않는다. 실모델 사용 불가 시 모의 시험과 구분한다.

## 5. 중계 제거와 운영 전환

### 제거 대조표

| 대상 | 확인할 코드와 완료 조건 |
|---|---|
| 등록과 카드 | [main.py](../app/main.py)의 secure-targets 등록·조회·삭제, 구형 grants, challenge·deliver의 connection 의존, [키 관리](../app/key_web/app.js)의 등록 화면, 구형 카드·오류 안내를 함께 정리한다. 예전 카드는 실행하지 않고 전환 필요 상태를 보여 준다. |
| 도구와 SDK | [capabilities](../app/tool_capabilities.py)의 SDK·GENERAL·runtime 응답, [개발 안내](../app/development.py), [SDK 심사](../app/extension_agent.py), [진단](../app/tool_diagnostics.py), [도구 정책](../app/tool_policy.py), [대화 실행](../app/service.py)과 테스트 픽스처를 대조한다. 구형 연산은 설치·호출·재개·복원 모두에서 차단하고 이전 중계 허가를 새 권한으로 복사하지 않는다. |
| 전송과 표시 | [network_worker.py](../app/network_worker.py), Controller의 probe·exchange·frame·중계 전용 재개 처리, worker의 exchange 함수, Gateway의 live_media와 브라우저 뷰어를 구분한다. 중계 전용 코드만 제거하고 직접 통신에 필요한 네트워크·슬롯 관리와 프레임 표시 기능은 보존한다. |
| 데이터 | 스키마 48의 secure_targets, tool_endpoints, tool_media, tool_grants, secure_challenges, secure_outcomes를 점검한다. 운영 전환 뒤 더 이상 접근되지 않는지 검증하고 복구 기간이 끝나면 별도 마이그레이션으로 정리한다. 과거 기록은 비밀값을 포함하지 않는 범위에서 보존한다. |

### 배포와 복구 순서

1. **전환 전** — 배포 직전 운영 DB에서 대상·허가·SDK·카탈로그·예약·대기 작업을 다시 집계한다. 단순 문자열 검색과 실제 선언·릴리스·참조 해석을 함께 사용한다. 새 의존 항목이 있으면 해당 항목의 전환 상태와 영향을 먼저 기록한다. 현재 정상 이미지와 DB, 키 자료, 문서를 보호하고 격리 환경에서 복원한다.
2. **호환성 준비** — [store.py](../app/store.py)는 지원 버전보다 높은 DB를 거부한다. 기존 48 이미지 단독 복귀를 전제로 잡지 않는다. 추가된 스키마를 읽을 수 있고 신규 전달을 끌 수 있는 호환 복구본을 먼저 검증한다. 구형 작업과 신규 프로토콜을 구분하는 Controller를 먼저 적용한다. Gateway는 지원 확인 실패 시 원문을 전달하지 않는다.
3. **전환** — 진행 중인 작업은 최대 5분 기다리고 남으면 강제 종료 없이 연기한다. 새 경로와 안내를 함께 활성화하고 구형 중계 진입점을 닫는다. 승인 대기 중인 과거 카드는 새 허가로 전환하지 않는다. 운영 검증에는 합성 값과 통제된 대상만 사용한다. 웹 HTTPS, 설정·카드 로딩, 일반·Instant·서비스 격리, 예약, Controller 용량과 오류를 확인한다.
4. **중단 기준** — 원문 노출, 키 간 접근, 중복 외부 실행, 권한 철회 무시, 데이터 손상 또는 표시 기능 회귀가 하나라도 있으면 새 전달과 관련 예약을 중지한다. 이미 전송된 작업은 결과 불명으로 기록한다. 새 DB를 유지한 채 호환 복구본을 적용한다. DB 복원은 이후 변경분 보존·대조 후 진행하고 폐지 경로를 자동으로 재활성화하지 않는다.
5. **마무리** — 검증 성공 뒤 구형 전용 코드와 호환용 잔여 데이터를 정리한다. [서버 지침](../AGENTS.md)에 따라 서비스별 최신·복구 이미지 두 개를 관리한다. 단계마다 지침, 개발 기록과 시험 결과를 남긴다. 기능 배포 시 README, update.md, /guides를 맞춘다.

## 6. 기준 시험 재현과 진행 기록

server 디렉터리에서 다음 명령으로 실행했다. 1차는 100건 통과(46.63초, 경고 18,508건), 2차는 77건 통과(27.78초, 경고 11,941건)였다. 1차는 경고 상세 출력을 생략했다. 2차에서는 FastAPI의 asyncio.iscoroutinefunction 사용 중단 예정 경고와 Pydantic의 async 별칭 관련 경고가 출력됐다.

```sh
./.venv/bin/python -m pytest -q --disable-warnings --tb=short -p no:cacheprovider tests/test_direct_network.py tests/test_execution_approval.py tests/test_tool_access.py tests/test_tool_development.py tests/test_tool_execution.py tests/test_tool_extensions.py tests/test_extension_deploy.py tests/test_scheduled_tools.py tests/test_tool_diagnostics.py tests/test_tool_management.py
./.venv/bin/python -m pytest -q --tb=short -p no:cacheprovider tests/test_sdk_runtime.py tests/test_extension_agent.py tests/test_extension_workflow.py tests/test_tool_history.py tests/test_tool_library.py
```

구현 시 중계 성공을 기대하던 시험은 폐기 경로 차단과 새 경로 성공 시험으로 교체한다. 전체 회귀에 더해 [직접 통신 Docker](../tests/direct_network_docker.py), [실행 승인 Docker](../tests/execution_approval_docker.py), [SDK 배포 Docker](../tests/extension_release_docker.py), [웹 설정](checks/sdk_runtime.cjs)을 갱신해 실행한다. 매 단계의 채팅 보고와 [진행 기록](TOOL_LIBRARY_STAGE_PROGRESS.md)에 변경 파일, 시험 명령·결과, 미검증 항목, 배포 여부와 복구 기준을 남긴다.
