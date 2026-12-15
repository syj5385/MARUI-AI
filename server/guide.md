# Codex LLM Gateway — 구현 에이전트 작업 지시서

## 1. 역할 및 목표

당신은 Python 백엔드 및 비동기 시스템 전문 개발자다. 이 문서를 요구사항 명세로 삼아 현재 작업 디렉터리에 실제 실행 가능한 프로젝트를 구현하라. 설계 제안이나 예제 코드만 작성하고 종료하지 말고, 소스 코드, 설정, 테스트, 실행 스크립트, 사용자 문서 및 클라이언트 개발 가이드까지 완성하라.

로컬 PC에 이미 설치되고 로그인된 Codex CLI를 백엔드로 사용하여, 외부 클라이언트가 HTTP REST API 및 SSE를 통해 LLM에 질의할 수 있는 개인용 Gateway를 구축한다. 모델 추론은 Codex가 연결하는 원격 서비스에서 이루어지며 로컬 PC는 중계 서버 역할을 한다. 일반 OpenAI API Key를 필수로 요구하지 않는다. 기존 Codex 인증을 공식적으로 지원되는 방식으로 사용하며 인증 토큰 추출, 비공개 API 호출, 사용량 제한 우회, 계정 공유 또는 재판매는 구현하지 않는다. 계정 및 서비스 약관에 부합하는 소유자 본인의 클라이언트 접근을 기본 범위로 한다.

## 2. 기술 스택과 사전 검증

- Python 3.11+, FastAPI, Uvicorn, Pydantic v2, asyncio, SQLite(aiosqlite), pytest/pytest-asyncio, httpx.
- 기본 백엔드: 장시간 실행되는 `codex app-server` 자식 프로세스와 newline-delimited JSON-RPC over stdio.
- 선택적 보조 백엔드: `codex exec` (지원 범위를 명시하고 명시적 설정으로만 선택; 기능이 다르면 501 반환). 자동 폴백으로 세션을 잃거나 요청을 중복 실행하지 않는다.
- Windows/macOS/Linux에서 동작하도록 경로, 프로세스 생성 및 종료를 이식성 있게 구현한다. 현재 호스트 OS를 우선 검증하고 나머지는 미검증 여부를 문서화한다.
- 구현 전에 `codex --version`, `codex app-server --help`, 공식 문서 및 설치 버전의 RPC 스키마를 확인하라. 지원 시 `codex app-server generate-json-schema`로 스키마를 생성하고 정확한 옵션은 help로 확인한다. RPC 이름, 필드, 이벤트, sandbox, 인증, 모델 목록, 토큰 사용량 및 thread 보존 동작을 검증하라.
- 참고: https://github.com/openai/codex ; https://developers.openai.com/blog/codex-as-a-platform ; https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server . 마지막 링크는 별도 공식 OAuth 통합의 참고이며 이 프로젝트에서 기존 CLI 로그인을 대체하라는 뜻이 아니다.
- 지원되지 않는 기능은 명시적인 capability 및 오류로 노출하고 구현된 것처럼 가장하지 않는다. 실제 검증 결과와 Codex 버전을 README에 기록한다.

## 3. 아키텍처

```text
Android / iOS / Python / Web / OpenAI SDK / AI Agent
                    | HTTPS REST / SSE
                    v
FastAPI Gateway: Auth / Validation / API Compatibility
                    |
Session & Turn Manager: Queue / Locks / Recovery / Metrics
          |                         |
          v                         v
 SQLite persistence          Codex RPC adapter
                                    | JSON-RPC stdio
                                    v
                             Codex app-server
                                    | Official service
                                    v
                               LLM inference
```

단일 Uvicorn worker를 기본으로 하며 하나의 RPC reader와 serialized writer를 사용한다. 다중 worker를 지원한다고 주장하려면 별도의 공유 조정 계층을 구현하고 검증해야 한다. HTTP 연결의 수명과 Codex thread의 수명을 분리한다.

## 4. 필수 REST API 계약

모든 엔드포인트는 별도 명시가 없는 한 Gateway Bearer Token 인증이 필요하다. ID는 추측 불가능한 UUID 기반 문자열을 사용한다. 아래 계약을 일관되게 구현하고 OpenAPI에 명시하라.

| Method | Path | 동작 |
|---|---|---|
| GET | /health | 최소 정보의 liveness (인증 없이 가능) |
| GET | /ready | DB, Codex 초기화 및 인증 준비 상태 |
| GET | /v1/capabilities | 버전, 기능 지원 여부 및 제한 |
| GET | /v1/models | 실제 사용 가능 모델 목록 |
| POST | /v1/chat/completions | OpenAI 호환 일회성 채팅, JSON/SSE |
| POST | /v1/sessions | 새 세션 생성 |
| GET | /v1/sessions | 소유자 세션 목록, 상태 필터 및 페이지네이션 |
| GET | /v1/sessions/{session_id} | 세션 상세 및 현재 turn 상태 |
| PATCH | /v1/sessions/{session_id} | 이름 등 허용된 메타데이터 변경 |
| POST | /v1/sessions/{session_id}/chat | 세션에 질문, JSON/SSE |
| GET | /v1/sessions/{session_id}/history | 대화 이력 페이지네이션 |
| POST | /v1/sessions/{session_id}/resume | 비활성 또는 종료 세션 재개 |
| POST | /v1/sessions/{session_id}/fork | 기존 대화에서 독립 세션 분기 |
| POST | /v1/sessions/{session_id}/close | 실행 자원 해제, 이력 보존 |
| DELETE | /v1/sessions/{session_id} | Gateway 세션 삭제 및 접근 차단 |
| GET | /v1/sessions/{session_id}/turns | 요청 이력 |
| GET | /v1/sessions/{session_id}/turns/{turn_id} | 개별 요청 상태 및 결과 |
| POST | /v1/sessions/{session_id}/turns/{turn_id}/cancel | 대기 또는 실행 요청 취소 |
| GET | /v1/sessions/{session_id}/turns/{turn_id}/events | SSE 재연결 및 이벤트 재생 |
| GET | /v1/metrics | 인증된 사용자의 KPI 집계 |
| GET | /metrics | 운영자 전용 Prometheus 형식 지표 |

### 4.1 세션 생성

`POST /v1/sessions` (201)

```json
{"name":"QUIC Research","model":"codex","instructions":"Answer in Korean.","reasoning_effort":null,"ttl_seconds":3600}
```

```json
{"session_id":"sess_...","name":"QUIC Research","model":"codex","status":"active","created_at":"2026-12-03T00:00:00Z","last_used_at":"2026-12-03T00:00:00Z","ttl_seconds":3600}
```

`codex`는 실제 모델 ID가 아니라 서버 설정으로 해석되는 별칭이다. 모델과 reasoning effort는 설치 버전 및 계정 권한에 따라 검증한다. instructions는 지원되는 공식 지시 필드에 매핑하고 보안 정책을 덮어쓸 수 없게 한다. 원시 RPC 파라미터는 클라이언트에게 노출하지 않는다.

### 4.2 세션 질의

`POST /v1/sessions/{session_id}/chat`

```json
{"message":"QUIC의 ECN 협상 절차를 설명해줘.","stream":false}
```

```json
{"session_id":"sess_...","turn_id":"turn_...","status":"completed","message":{"role":"assistant","content":"..."},"usage":{"input_tokens":null,"output_tokens":null,"total_tokens":null},"metrics":{"ttft_ms":null,"e2e_ms":null}}
```

동일 세션에서 다음 질문은 신규 message만 전달한다. 과거 전체 대화 이력을 재전송하지 않는다. 정상 결과는 200, 비동기 처리 요청(`async: true`, stream과 동시 사용 불가)은 202 및 turn ID를 반환한다. 클라이언트가 연결을 끊어도 기본적으로 turn을 계속 처리하고 상태 API로 결과를 조회할 수 있도록 한다. 명시적 취소만 실행을 중단한다. 응답 헤더 또는 초기 SSE 이벤트에 turn ID와 request ID를 제공한다.

### 4.3 OpenAI 호환 API

`POST /v1/chat/completions`

```json
{"model":"codex","messages":[{"role":"system","content":"Answer concisely."},{"role":"user","content":"What is QUIC?"}],"stream":false}
```

```json
{"id":"chatcmpl-...","object":"chat.completion","created":1796256000,"model":"codex","choices":[{"index":0,"message":{"role":"assistant","content":"..."},"finish_reason":"stop"}],"usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}}
```

위 usage 숫자는 형식 예시일 뿐이다. 실제 측정값이 없으면 usage를 생략하거나 null로 표현하고 0으로 조작하지 않는다. Stateless 호출마다 독립 thread를 생성하고 가능한 경우 ephemeral thread를 사용한다. 이력 비보존 보장의 범위는 Gateway와 Codex 자체 저장소를 구분해 설명한다. 전체 messages 순서와 역할을 유지하며 정확한 role 매핑이 불가능한 경우 제한을 명시한다. 임의 문자열 결합만으로 system 권한이 보장된다고 주장하지 않는다.

OpenAI Python SDK 및 JS SDK의 base_url/baseURL 변경만으로 기본 text chat, models.list, stream이 동작하도록 한다. `stream_options.include_usage`는 지원할 경우 실제 usage를 마지막 chunk에 전달한다. temperature, top_p, max_tokens, tools, response_format, 이미지 등 지원 여부를 capability에 명시하고 미지원 입력은 명확히 거절한다(무시 금지). 공식 API 전체와 동일하다고 주장하지 않는다. 자체 세션 API는 별도 확장 규격이며 SDK 표준 메서드에 자동 통합된다고 가정하지 않는다.

### 4.4 SSE 계약

OpenAI 호환 경로: `Content-Type: text/event-stream`, `data: {chat.completion.chunk JSON}\n\n`, 최초 role chunk, content delta, 종료 finish_reason chunk, `data: [DONE]\n\n`. 실제 실패를 성공 stop으로 표시하지 않는다.

세션 전용 경로: SSE `id`, `event`, `data` 필드 사용. 이벤트 타입은 `turn.queued`, `turn.started`, `message.delta`, `message.completed`, `usage`, `turn.completed`, `turn.failed`, `turn.cancelled`, `turn.timed_out`으로 정의한다. 모든 이벤트에 session_id, turn_id, sequence, UTC timestamp를 포함한다. 원시 내부 reasoning, 명령 출력, 로컬 파일 경로, 인증 정보는 기본 노출 금지. 이벤트 순번을 영구 저장하고 Last-Event-ID 재접속을 지원한다. 보존기간이 지난 이벤트에는 명확한 오류와 상태 조회 방법을 제공한다. heartbeat, backpressure, 프록시 buffering 비활성화 및 스트림 도중 오류 처리 규칙을 구현한다.

### 4.5 오류 및 멱등성

OpenAI 호환 오류 형식: `{"error":{"message":"...","type":"...","code":"...","param":null}}`. 400/401/403/404/409/422/429/500/502/503/504 및 501(미지원)을 상황에 맞게 매핑한다. 다른 소유자의 ID는 404로 숨긴다. 429/503에는 가능한 경우 Retry-After를 포함한다. 요청 ID를 응답과 로그에 연결한다. POST 생성/질의/fork에 Idempotency-Key를 지원하고 소유자·경로·본문 hash로 범위를 제한한다. 동일 키/다른 본문은 409. 전송 실패 시 이미 실행된 turn을 무조건 재시도하지 않는다.

## 5. Codex RPC adapter

- 프로세스 시작 후 `initialize` 요청과 `initialized` 알림을 설치 버전 명세에 맞게 수행한다. 요청 ID와 Future 매핑, stdout JSON line parser, 별도 stderr drain, timeout, 종료 및 재시작 처리를 구현한다. stdout에 로그가 섞이거나 JSON이 손상된 경우 안전하게 처리한다.
- `thread/start`, `thread/resume`, `thread/fork`, `thread/list`, `turn/start`, `turn/interrupt`를 우선 검증하고 매핑한다. thread/read, archive/unarchive, model/list, account 및 rate limit 조회 등은 지원 여부 확인 후 사용한다.
- `item/agentMessage/delta`를 스트리밍으로 전달하고 최종 agent message item과 조합하여 중복 텍스트를 방지한다. `turn/completed`의 실제 상태를 검사하여 성공/실패/중단을 구별한다. token usage 관련 이벤트는 스키마 확인 후 처리한다. notification routing은 threadId/turnId 기준이며 turn/start 응답과 notification 간 race condition을 처리한다.
- JSON-RPC server-initiated request(approval 등)는 명세에 따라 응답하고 기본 거부 정책을 적용한다. 알 수 없는 요청을 방치하여 교착되지 않도록 한다. 임의 명령 실행을 승인하지 않는다.
- 프로세스 재시작은 exponential backoff 및 최대 횟수로 제한한다. 진행 중 turn은 상태 불명/실패로 표시하고 자동 재실행하지 않는다. 기존 thread를 resume하고 실제 이력과 DB를 재조정한다.

## 6. 세션 및 동시성 관리

- Session 상태: active, idle, closed, expired, unavailable, deleted. Turn 상태: queued, running, completed, failed, cancelled, timed_out, unknown. 세션 상태와 요청 상태를 분리한다.
- 동일 세션은 FIFO queue 및 lock으로 한 번에 한 turn만 실행한다. 서로 다른 세션은 설정된 최대 동시 turn 수 내에서 병렬 처리한다. queue 크기 제한 및 queue timeout을 둔다. 지원 버전의 실제 병렬성을 확인한다.
- close는 대화 이력을 보존하고 활성 실행 자원을 해제한다. 실행 중 close/fork/delete는 기본 409(명시적인 cancel 후 재시도). resume은 같은 thread를 복구하고 새 세션으로 바꾸지 않는다. fork는 기존 history를 복제하고 독립 thread 및 session ID를 부여한다. 원본과 분기 이후 이력은 독립적이다.
- TTL은 마지막 활동 기준 유휴 세션을 expired로 전환하며 실행 중 세션은 만료하지 않는다. 만료는 삭제가 아니므로 resume 가능하게 한다. 별도의 보존기간/정리 정책을 설정한다.
- 삭제는 Gateway 데이터와 연결 권한을 제거한다. Codex 원본 이력 삭제가 공식적으로 가능하면 해당 소유권을 확인하고 수행한다. archive를 물리 삭제로 표현하지 말고 원본 이력 잔존 여부를 응답과 문서에 명시한다. 다른 로컬 Codex 세션을 검색하거나 노출하지 않는다.
- 서버 재시작 시 SQLite에서 세션 매핑과 이력을 복원하고 필요 시 lazy resume한다. 백엔드 thread가 없으면 unavailable 및 명확한 오류를 반환한다.

## 7. SQLite 영구 저장

마이그레이션, WAL, foreign key, transaction, busy timeout을 적용한다. DB 디렉터리 접근 권한을 제한한다. UTC ISO 8601 시간을 API에 사용한다.

| 테이블 | 필수 데이터 |
|---|---|
| clients | owner_id, token_hash, role, enabled, created_at |
| sessions | session_id, owner_id, codex_thread_id, parent_session_id, model, name, instructions, status, created_at, updated_at, last_used_at, ttl_seconds |
| turns | turn_id, session_id, codex_turn_id, status, request_id, input, output, usage, error, created_at, started_at, completed_at |
| events | turn_id, sequence, event_type, payload, timestamp |
| idempotency | owner_id, route, key, body_hash, result_reference, expiry |
| metrics | request_id, session_id, turn_id, timings, usage, status |

대화 이력과 이벤트 저장은 설정 가능하게 하고 최소 보존 기간 및 삭제 정책을 제공한다. 로그에는 본문을 기본 저장하지 않는다. Gateway DB와 Codex 자체 이력은 별도임을 명시한다.

## 8. KPI 및 운영 관측성

monotonic clock으로 시간을 측정하고 UTC wall clock과 분리한다. API 지연과 실제 모델 추론 지연을 혼동하지 않는다.

- Queue latency: 실행 시작 - HTTP 요청 수신.
- Gateway TTFT: 첫 사용자 표시용 content delta - HTTP 요청 수신. non-stream도 내부 delta 수신 시 측정한다.
- Backend TTFT: 첫 content delta - turn 제출 시점. 순수 모델 TTFT라고 부르지 않는다.
- E2E latency: 최종 turn 결과 - HTTP 요청 수신. 클라이언트가 관측한 네트워크 포함 지연은 별도 측정 대상이다.
- Generation duration: 마지막 content delta - 첫 content delta. output tokens/sec = 실제 해당 turn output tokens / generation duration (근사치, 분모 0 또는 usage 부재 시 null).
- input/output/cached/reasoning/total tokens: 공급되는 필드에 한해 저장하고 누적값과 turn별 delta를 구분한다. 실제 텍스트 토큰과 reasoning 토큰이 구분 불가능하면 TPS의 의미를 명시한다.
- 요청 성공률, 실패율, 취소율, queue depth, 활성 세션, 동시 요청, restart 횟수, p50/p95/p99, 모델별/세션별 집계.
- 구조화 로그에 request_id/session_id/turn_id 및 상태를 기록하고 비밀정보는 마스킹한다. 운영 지표의 label cardinality를 제한한다. CSV/JSON KPI 내보내기를 지원하고 예제 benchmark 스크립트를 제공한다.

## 9. 보안 및 외부 접속

가장 중요한 요구사항이다. Codex는 일반 text-only LLM이 아니라 로컬 도구를 사용할 수 있는 에이전트다. 프롬프트만으로 보안을 강제하지 않는다.

- 기본 bind는 127.0.0.1:8000. 외부 공개 시 명시적 bind 변경, HTTPS reverse proxy 또는 Tailscale/WireGuard 같은 사설망 권장. 무인증 인터넷 공개 금지. CORS 기본 차단, 허용 origin 명시 설정.
- Gateway API key와 Codex 인증을 분리한다. key를 해시 저장하고 constant-time 비교, 폐기/회전 및 역할(사용자/운영자) 관리 기능을 제공한다. 세션 소유권은 인증된 principal로 결정하고 클라이언트 입력 owner_id를 신뢰하지 않는다.
- Codex는 전용 제한 OS 계정/격리 환경과 비어 있는 전용 workspace에서 실행한다. 기존 인증을 안전하게 공식 로그인 방식으로 사용할 수 있어야 한다. 사용자 홈, 개인 문서, 다른 repo, SSH key, 브라우저, DB, 환경변수 등 민감 데이터 접근을 OS 수준으로 차단한다. 인증 저장소는 백엔드 동작에 필요한 최소 범위만 제공하고 모델이 실행하는 도구에는 노출하지 않도록 격리한다.
- 공식 설정으로 최소 권한 sandbox, 외부 명령/파일 수정/네트워크 제한, MCP 및 불필요한 도구 비활성화, approval 기본 거부를 적용한다. read-only sandbox만으로 민감 파일 읽기까지 차단된다고 가정하지 않는다. 실제 제한을 검증할 수 없으면 외부 요청 처리를 fail closed하고 문서화한다. 인증된 소유자에게도 위험한 sandbox override를 제공하지 않는다.
- shell=True, 임의 command/cwd/config/model provider 전달, 위험 권한 우회 플래그, 임의 JSON-RPC relay 금지. 프로세스 인자는 배열로 구성한다. 인증 파일/토큰을 HTTP로 반환하지 않는다.
- rate limit, body 크기, prompt 길이, 동시성, queue 한도, timeout, 이벤트 크기, DB 보존기간, 로그 마스킹을 적용한다. 테스트는 무해한 임시 파일로 격리 경계를 검증한다.
- 계정 사용량 제한을 그대로 준수하고 429 등을 전달한다. 여러 계정 순환 등 제한 회피를 구현하지 않는다.

## 10. 설정 및 프로젝트 구조

아래는 권장 구조이며 합리적으로 개선 가능하다. 설정은 환경변수 및 config 파일로 관리하고 비밀값은 commit하지 않는다.

```text
codex-llm-server/
├── guide.md
├── README.md
├── client-dev.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── config.example.yaml
├── app/
│   ├── main.py
│   ├── config.py
│   ├── api/             # chat, sessions, turns, health, models, metrics
│   ├── backend/         # protocol, app_server, optional exec
│   ├── services/        # session manager, turn queue, recovery, events
│   ├── storage/         # SQLite repositories and migrations
│   ├── security/        # authentication, ownership, limits
│   └── observability/   # logging, KPI, metrics
├── examples/            # curl, Python, OpenAI SDK, JS, Android
├── scripts/             # start, stop, smoke test, benchmark, key admin
├── tests/               # unit, integration, mock RPC, live opt-in
└── data/                # runtime DB; gitignored
```

설정 항목: HOST, PORT, CODEX_PATH, BACKEND, DEFAULT_MODEL, DATA_DIR, WORKSPACE_DIR, API_KEY/관리 키 초기화 방식, ALLOWED_ORIGINS, MAX_CONCURRENT_TURNS, MAX_QUEUE_SIZE, QUEUE_TIMEOUT_SECONDS, TURN_TIMEOUT_SECONDS, RPC_TIMEOUT_SECONDS, SESSION_TTL_SECONDS, RETENTION_SECONDS, MAX_BODY_BYTES, RATE_LIMIT, LOG_LEVEL, SSE_HEARTBEAT_SECONDS, DISCONNECT_POLICY, sandbox 관련 서버 전용 설정. 예시 기본값: port 8000, 동시 turn 2, queue 32, turn timeout 300초, TTL 3600초. 실측 후 조정 가능해야 한다.

## 11. 필수 산출물: client-dev.md

루트에 `client-dev.md`를 반드시 새로 작성하라. 이 문서는 다른 클라이언트 개발자가 서버 코드를 읽지 않고도 연동할 수 있는 독립적인 API 계약 문서여야 한다. 구현 완료 후 실제 코드 및 OpenAPI 스키마와 대조하여 작성한다.

필수 내용:

1. 서버 URL, 포트, 인증, HTTPS, 사설망 접속, health/ready/capabilities 확인, 모델 조회.
2. 모든 endpoint의 HTTP method, path, header, request/response schema, 필수/선택 필드, 기본값, enum, 오류 코드 및 실제 JSON 예시.
3. Stateless와 Stateful 사용 방식의 차이, 전체 세션 lifecycle(create → chat → close → resume → fork → delete), TTL, 소유권, 이력 페이지네이션.
4. JSON 및 SSE 스트리밍 규격, chunk/event 순서, UTF-8 경계/분할 처리, heartbeat, 완료/실패/취소 판단, Last-Event-ID 재연결, 이벤트 보존 한계.
5. 동시 요청 및 queue, timeout, client disconnect, 비동기 turn 조회, cancel, Idempotency-Key, retry/backoff 규칙(중복 실행 방지).
6. 실행 가능한 curl, Python httpx 동기/비동기, OpenAI Python SDK, JavaScript fetch/OpenAI JS SDK, Android Kotlin OkHttp 예제. 각 예제에 인증, 일반 요청, 스트리밍 및 세션 연동을 가능한 범위에서 포함한다. 브라우저에 장기 비밀 key를 넣지 않는 방법을 설명한다.
7. KPI 필드 의미, null 처리, 서버와 클라이언트 latency 측정 차이, 사용량 한도 및 미지원 OpenAI 파라미터.
8. 트러블슈팅, 테스트 서버 사용 방법, API 버전 정책, 보안 주의사항, OpenAPI URL(`/docs`, `/openapi.json`의 노출 정책 포함).

예제는 실제 구현과 일치해야 하며 placeholder URL/key는 명확히 표시한다. 문서에 존재하지 않는 endpoint나 미구현 기능을 작성하지 않는다.

## 12. 테스트 및 완료 기준

실제 Codex가 없는 CI에서도 재현 가능한 fake app-server subprocess를 제공하여 JSON-RPC 응답, notification, server request, race condition, 실패를 시뮬레이션한다. 실제 계정을 사용하는 live test는 명시적인 opt-in으로만 실행한다.

- [ ] 설치 및 실행 명령이 README만으로 재현 가능하며 인증 누락 시 안전하게 실패한다.
- [ ] 일반 질문과 SSE가 정상 동작하고 OpenAI SDK의 기본 chat 및 models 호출이 통과한다.
- [ ] 세션 A에 임의 표식을 기억시키고 다음 turn에서 재현한다. 세션 B에는 A의 이력이 전달되지 않는다.
- [ ] close/resume, 서버 프로세스 재시작 후 resume, fork 후 독립 대화, TTL 및 삭제 정책을 검증한다.
- [ ] 동일 세션 FIFO, 서로 다른 세션 병렬성, queue 포화, timeout, cancel(queued/running)을 검증한다.
- [ ] SSE 중복/누락, Unicode, 연결 중단 후 상태 조회 및 재접속, 실패 이벤트를 검증한다.
- [ ] RPC 오류, 비정상 종료, malformed message, approval 요청, 이벤트 순서 경합, backend restart를 검증한다.
- [ ] 타 소유자 접근 차단, 잘못된 key, rate limit, CORS, 임의 권한 변경 거부, OS 격리 경계를 검증한다.
- [ ] Idempotency-Key 동일/상이한 본문, 재시작 후 중복 방지, KPI 산식 및 usage 미제공 처리를 검증한다.
- [ ] OpenAPI와 client-dev.md 계약 및 클라이언트 예제 일치 여부를 검증한다.

## 13. 구현 순서와 최종 보고

1. 기존 repo 및 설치 환경 조사, 공식 RPC 계약 확인. 기존 파일을 무단 삭제하지 않는다.
2. 프로젝트 뼈대, 설정, DB, 인증 및 격리 기반 구현.
3. RPC adapter와 fake backend 테스트 작성.
4. 세션/turn lifecycle, queue, 복구, 취소, 이벤트 저장 구현.
5. REST 및 OpenAI 호환 SSE, 모델 조회, KPI 구현.
6. 통합/보안/장애 테스트 및 실행 예제 작성.
7. README와 client-dev.md 완성, 실제 환경에서 가능한 smoke test 수행.
8. 최종 보고에는 변경 파일, 실행 방법, 테스트 명령 및 실제 결과, 검증한 Codex 버전, 미지원 항목, 보안 격리 조건, 남은 작업을 명시한다.

추가 질문 없이 합리적인 기본값으로 진행하되 실제 환경이나 인증 정보가 없어서 수행하지 못한 검증은 정직하게 보고한다. 사용자가 승인하지 않은 방화벽 변경, 공개 포트 개방, 인증 재설정 또는 외부 배포는 수행하지 않는다. 구현된 기능과 계획뿐인 기능을 구별하고, 테스트하지 않은 동작을 성공했다고 주장하지 않는다.
