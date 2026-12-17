# 직접 통신 도구와 비밀값 보관함 구현·검증 결과

2026-12-16 KST · Gateway 및 Runner Controller 운영 배포 완료

[설계](TOOL_DIRECT_SECRETS_DESIGN.md) · [구현 계획](TOOL_DIRECT_SECRETS_IMPLEMENTATION_PLAN.md) · [진행 기록](TOOL_LIBRARY_STAGE_PROGRESS.md) · [목차](TOOL_LIBRARY_INDEX.md)

## 2026-12-17 KST 실시간 영상 카드 검증

- [RTSP 영상 도구](../examples/rtsp-live/SKILL.md)를 사용자가 요청한 키의 일반·Instant에만 연결했다. 기존 카메라 도구와 허가는 그대로 두고 동의한 보관함 계정만 영상 도구의 단일 대상에 연결했다. 매회 카드에서 실행을 확인한다. 새 영상은 자동 재생·녹화하지 않는다.
- 운영 Gateway와 Runner Controller를 배포했다. HTTPS 상태와 채팅 자바스크립트의 배포본 일치, 기존 키 세 개의 지침 원문에 새 공통 항목 한 번씩 반영, 실제 스킬 목록과 계정 연결, 원래 Instant 답변의 카드 및 컨트롤 응답을 확인했다. 사용자가 승인한 1회 재생에서 첫 화면 수신까지 약 3.2초, 800×450 JPEG를 19.3초간 56회 수신했으며 서로 다른 화면은 52개였다. 종료 후 추가 프레임이 없었고 작업 입력·결과가 비워졌으며 해당 실행 컨테이너가 종료됐다.
- 서버 회귀 테스트 222개, 보완 후 관련 테스트 12개, 격리된 RTSP·JPEG 테스트 2개를 실행했다. 일반·Instant 도구와 계정 변경 시 차단, 다른 키 격리, 단건 승인 재사용 거절, 기본·개인·빈 지침의 원문과 실행 안내, 재시작과 키 교체 후 중복 방지를 포함한다. 360×800, 800×360, 1280×850 브라우저에서 모의 영상으로 취소·재생·닫기·다시 재생·화면 이탈을 확인했다. 실제 휴대폰 WebView, 최대 5분 전체 재생, 실제 모델의 새 카드 생성은 확인하지 않았다.
- 정상 이미지와 복구본은 Gateway 7803251e1f7a / 10133f7a039f, Runner Controller 354a6cdd34af / 855e1aa4c86e다. 아래는 이전 배포 시점의 기록이다.

## 사용 방법

1. 일반 대화 또는 Instant에서 필요한 도구를 요청한다. 마루이는 기존 도구와 `tool_develop`의 `requests`를 확인한다. 직접 통신은 `gateway.network`를 선언하고, 계정이 필요하면 `credential_contract`의 `secret_fields`와 `target_field`를 사용한다.
2. 설치 예제는 합성 입력과 예상 출력으로 작성한다. `operation("gateway.network")["live"]`가 거짓이면 기기에 접속하지 않는다. `search` 후 `build(scope=turn)`에서 `validated_only`와 통과 건수를 확인한다. 예상된 거절은 `ok=false`와 `reason`으로 검증한다. `reserved_output_error`는 최상위 `error`가 있는 예제 경로를 알려준다. 설치 요청이면 `proposals`와 `search`를 확인하고 `submit(scope=library)`으로 제출한다. 설치 승인 후 `installed`, 영수증 ID, 버전과 연결 채널을 확인한다.
3. `tool_secure_input`에 설치한 tool_id, version, target을 보내 원래 대화에서 입력 카드를 연다. 설정 → 도구 관리 → 비밀값 보관함에서도 등록한다. 입력 창의 일회성 확인은 2분간 유효하다. 계정 원본은 키별로 암호화해 계속 보관한다. 등록만으로 인증을 시도하지 않는다.
4. 실행할 때는 일반 인자에 대상 ID만 사용한다. 도구 내부에서 `operation("gateway.secret", field="password")["value"]`로 승인된 필드를 읽는다. 사용자가 허용한 동작에만 사용한다. 인증 거절 시 그 사실을 알리고 자동으로 다른 계정을 시도하지 않는다.
5. 기존 값 교체·삭제는 설정에서 한다. 같은 계정의 비밀번호만 교체하면 기존 승인 설정을 유지한다. 계정이나 도구가 바뀌면 다시 승인한다. 예약의 계정을 변경할 때 선택하지 않은 예약은 보류되며, 원래 수동 중지한 예약은 자동으로 시작하지 않는다.

## 구현 범위

| 구분 | 구현과 확인 사항 |
|---|---|
| 규격과 설치 | [선언 검사](../app/secret_contract.py), [합성 시험](../app/tool_testing.py), [개발 도구](../app/tool_development.py). 입력과 예상 결과의 오류 경로를 보고한다. 기존 중계 선언은 등록·실행·SDK 배포에서 차단한다. |
| 계정과 허가 | [보관함](../app/vault.py), [카드](../app/secure_actions.py), [웹](../app/chat_web/app.js). 계정·대상·도구 버전과 허가를 분리하고, 수정 전에 연결 및 예약 목록을 다시 대조한다. 일반·Instant는 한 허가를 공유한다. 관리형 서비스는 등록 ID별로 허가한다. |
| 예약 | [회차 검사](../app/scheduled_tools.py). 일반·Instant의 기존 허가와 예약별 승인을 함께 확인한다. 서비스 전용 계정을 쓰는 도구는 직접 예약 목록에서 제외한다. 허가가 바뀌면 이전 대기 승인을 취소한다. 실행 시 최신 상태와 회차 참조를 재검사한다. |
| 전달과 표시 | [Gateway](../app/tool_runtime.py), [Controller](../app/tool_controller.py), [worker](../app/runner_skill_worker.py). 오프라인 4자리와 직접 통신 1자리를 사용한다. 준비된 전용 컨테이너의 별도 표준입력으로 전달한다. 일반·Instant에서 `gateway.preview`는 현재 턴에 최대 15초간 JPEG를 표시한다. |
| 저장과 복구 | 기존 스키마 48에 보관함 관련 테이블 6개를 추가했다. 서버 키 자료에서 소유자별 암호화 키를 파생한다. 기존 중계 테이블은 복구 호환용으로 남기고 새 사용 허가로 옮기지 않았다. 기존 카드와 중계 등록 API는 다시 사용할 수 없다. |
| 지침 | 개인 작성 문구를 보존하고 폐기된 서버 기본 문장만 일치 검사로 제거한다. 신규 기본·빈·사용자 지정 지침과 기존 키의 공통 규칙, 실행 시 안내, 도구 설명 및 /guides를 갱신했다. |

## 검증

시험 횟수는 중복되므로 합산하지 않는다. 시험용 키와 계정은 운영 키에 저장하지 않았다.

| 시험 | 결과 |
|---|---|
| 전체 pytest | 첫 실행 468건 통과, 3건 실패. SDK 교체 시 제거된 검사 상태 참조와 구형 중계 시험 기대값을 고쳤다. 서비스 격리와 출력 검사 추가 후 473건 통과. 기존 경고 68,994건은 남아 있다. |
| 최종 관련 회귀 | 모의 C211 설치를 submit 경로로 바꾸고 가져오기 차단과 예약 설명을 보완한 뒤 83건 통과. 일반 대화의 설치 영수증과 ID·버전 일치, 일반·Instant 동시 연결, 모의 HTTP 인증 성공·거절·비밀번호 변경 후 성공, 원문 반사 차단을 확인했다. |
| 일회성 Docker | SDK 설치·복구, 구형 경로 거절, 직접 HTTP·UDP, 계정과 실행 승인 6건 통과. 별도 tool_runtime_docker 검사에서 4+1 제한·중복 방지·시간 제한·취소·재시작·서비스 실행과 정리를 확인했다. |
| 웹 | [보관함](checks/vault.cjs)과 [SDK·미리보기](checks/sdk_runtime.cjs)를 Chromium 모바일 세로·가로, 데스크톱 크기에서 검증했다. 합성 API를 사용했다. |
| Android | 연결된 마루이 앱 2.10, WebView 152.0.7977.64에서 분리된 메모리 문서에 동일한 카드 구현을 로드했다. 가짜 계정 제출 1회, 원문 초기화, 대상 ID 고정과 드롭다운 3개 생성을 확인했다. 실제 계정·화면의 로그인부터 기기 실행까지는 시험하지 않았다. |
| 복원 | 운영 DB·일반 지침과 별도 키 자료를 각각 보호 볼륨에 백업했다. 새 이미지의 네트워크를 끄고 백업을 임시 메모리에 복원해 두 번 열었다. 키 3개 복호화, 개인 문구 보존, 공통 규칙 17개씩 단일 적용, 무결성과 외래키를 확인했다. |
| 운영 | 전환 전 진행 작업과 기존 중계 의존 후보 0건. Controller 호환성과 빈 자리 확인 후 Gateway를 교체했다. Gateway healthy, Controller 실행 중. Gateway 11개와 Controller 4개 파일 해시 일치. HTTPS /guides와 채팅·키 관리 정적 파일 200, 비인증 보관함 요청 401. 키 3개의 AGENT.md와 실행 안내를 대조했다. |

### 재현 명령

서버 루트에서 실행한다. Docker 시험은 로컬 Docker와 기존 bounded 이미지, 브라우저 시험은 Playwright와 Chromium이 필요하다.

```sh
.venv/bin/python -m pytest -q -p no:cacheprovider --disable-warnings --tb=short
.venv/bin/python -m pytest -q tests/vault_docker.py tests/direct_network_docker.py tests/sdk_network_docker.py tests/extension_release_docker.py tests/execution_approval_docker.py
PYTHONPATH=. .venv/bin/python tests/tool_runtime_docker.py
node docs/checks/vault.cjs
node docs/checks/sdk_runtime.cjs
```

## 운영 경계

- Gateway 이미지 a99eab4a5915와 복구본 39d9a0d13342, Controller 이미지 38b6627b9938과 복구본 f01ff7ea30ac를 보관했다. 전환 직전 백업 식별자는 pre-vault-20261216-065344다. 복구할 때 신규 전달과 해당 예약을 먼저 중단하고 전환 이후 데이터와 구형 경로 재활성화 위험을 확인한다. 전달 여부가 불명확한 작업은 자동 반복하지 않는다.
- 직접 통신은 목적지와 프로토콜을 제한하지 않는다. 신뢰한 도구와 의존성에만 계정을 허용한다. 원문·일부 인코딩의 출력 검사는 실수로 내용을 되돌려 주는 경우를 줄인다. 악의적인 코드의 외부 전송이나 임의 변환을 완전히 차단하지 못한다.
- C211 시험은 격리 환경에서 개발 도구 호출을 재현한 합성 사례다. 운영 대화에서 모델이 카메라 코드를 작성하거나 실기기에 연결하지 않았다. 촬영·방향 제어·실시간 영상·실제 기기 인증 결과는 미검증이다.

