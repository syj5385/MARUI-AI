# Gateway 클라이언트 연동

이 Mac의 URL은 `https://localhost:5447`입니다. 공용 Caddy CA 파일 `../../Container/_shared/certs/caddy-root-ca.crt`를 신뢰하도록 설정합니다. 예를 들어 LAN에서는 `https://192.0.2.10:5447`로 접속합니다. 외부 주소 `https://203.0.113.10:5447`의 접속은 공유기에서 TCP 5447을 해당 LAN 주소의 5447로 전달할 때 동작합니다. 브라우저 앱은 장기 키를 사용자에게 전달하지 않고 서버 측에서 Gateway를 호출합니다.

`GET /health` 외에는 `Authorization: Bearer <Gateway 키>`를 붙입니다. JSON 요청에는 `Content-Type: application/json`을 사용합니다. 모든 응답의 `X-Request-ID`와 질의 시작 응답의 `X-Turn-ID`를 기록합니다. `/openapi.json`은 Bearer 키로 조회할 수 있고 대화형 `/docs`는 비활성입니다. API 호환 범위는 `/v1/capabilities`에서 확인합니다.

## 엔드포인트

아래 표의 `S`는 `/v1/sessions/{session_id}`이고, `T`는 `S/turns/{turn_id}`입니다. ID는 응답에서 받은 불투명 문자열입니다.

| 메서드와 경로 | 입력 | 성공 응답 |
| --- | --- | --- |
| GET /health | 없음 | 200 `{"status":"ok"}` |
| GET /ready | 없음 | 200 `{"status":"ready"}` 또는 준비 전 503 |
| GET /v1/capabilities | 없음 | `version`, `codex_version`, `features`, `openai_text_roles`, `limits` |
| GET /v1/models | 없음 | `{"object":"list","data":[{"id":"<actual-model>","object":"model","created":0,"owned_by":"openai"}]}` |
| POST /v1/chat/completions | 아래 Completion | 200 JSON 또는 OpenAI SSE |
| POST /v1/sessions | 아래 SessionCreate | 201 Session |
| GET /v1/sessions | 선택 `status`, `backend`, `limit`, `offset`, `marui_only` | 200 Page of Session |
| GET S | 없음 | 200 Session과 `current_turn` |
| PATCH S | 필수 `name` 문자열 또는 null | 200 Session |
| POST S/chat | 아래 SessionChat | 200 Turn 또는 SSE, async는 202 Turn |
| GET S/history | `limit`, `offset` | 200 Page of 완료 Turn과 `input` |
| POST S/resume | 없음 | 200 Session |
| POST S/fork | 선택 JSON `{"name":"Branch"}` | 201 새 Session |
| POST S/close | 없음 | 200 Session |
| DELETE S | 없음 | 200 `{"session_id":"sess_…","status":"deleted","codex_history_deleted":false}` |
| GET S/turns | `limit`, `offset` | 200 Page of Turn |
| GET T | 없음 | 200 Turn |
| POST T/cancel | 없음 | 200 Turn. 실행 중일 때 최종 상태는 재조회 |
| GET T/events | 선택 `Last-Event-ID` 정수 헤더 | 200 세션 SSE 또는 410 |
| GET /v1/metrics | 선택 `format=json\|csv`, 기본 json | 200 최근 10,000건까지 집계 및 해당 행 |
| GET /metrics | 운영자 키 | 200 Prometheus 텍스트 |
| GET /openapi.json | Bearer 키 | 200 OpenAPI 문서 |

### 마루이 외부 실행

관리 화면에서 **외부 기기에서의 실행**을 허용한 Gateway 키로 사용합니다.

- `GET /v1/sessions?marui_only=true`는 이 키로 등록된 마루이 대화만 최근 연결 순으로 반환합니다. 이미 세션 ID를 알고 있다면 `GET S`로 해당 대화만 확인합니다.
- `marui_execution: true`는 앱이 대화를 등록했고 키에 외부 실행 권한이 있다는 뜻입니다. `marui_online: true`는 Gateway가 최근 30초 이내에 앱 연결을 확인했다는 뜻입니다. 외부 앱은 온라인인 세션을 실행 대상으로 표시할 수 있습니다.
- `status`는 LLM 대화 상태입니다. `active`와 `idle`은 전송 가능 상태이며, `closed`와 `expired`는 재개가 필요합니다. 마루이 앱은 외부 요청 처리 중 세션 재개가 필요하면 기존 세션을 자동으로 재개합니다.

- `POST S/marui/requests`에 `{"request_id":"<UUID>","message":"거실 조명 꺼줘"}`를 보내면 202와 요청 상태를 받습니다. 같은 요청을 재전송할 때는 같은 UUID를 사용합니다.
- `GET S/marui/requests/{request_id}`에서 상태를 확인합니다. `queued`와 `running`은 진행 중이며, `completed` 또는 `failed`의 `reply`에 결과가 들어갑니다.
- 마루이 앱은 같은 키로 `POST S/marui/claim`에서 요청을 인수하고, `POST S/marui/requests/{request_id}/result`로 결과를 돌려줍니다. 앱이 인수한 요청은 자동으로 다시 인수되지 않습니다.

### 연결되지 않은 대화에서 자동 전달

외부 실행 권한이 있는 키의 일반 웹 대화에서는 모델이 명시적인 스마트홈 요청을 판별합니다. 같은 키의 온라인 세션 중 다른 요청을 처리하지 않는 `active` 세션을 우선 선택합니다. 여러 활성 후보가 있으면 가장 최근에 연결된 한 곳을 사용합니다. 활성 후보가 없으면 온라인 `idle` 또는 `expired` 세션 중 가장 최근에 사용한 한 곳을 재개합니다. 재개에 성공하고 앱이 여전히 온라인일 때만 전달합니다. `closed`와 `unavailable` 세션은 후보에서 제외합니다.

Bearer API 클라이언트는 연결되지 않은 세션에 `POST S/chat`으로 `{"message":"거실 조명 켜줘","marui_auto_route":true}`를 보내 자동 전달을 사용할 수 있습니다. 웹에서도 일반 대화 요청에 `marui_auto_route: false`를 보낼 수 있는 클라이언트는 자동 전달을 건너뜁니다. 전달되면 원래 턴 응답의 `marui_forward`에 대상 `session_id`, `request_id`, 전달 상태가 포함됩니다. 비동기 실행 상태는 대상 세션의 `GET S/marui/requests/{request_id}`에서 확인하며, 원래 턴을 다시 조회하면 완료된 실행 결과도 볼 수 있습니다.

**SessionCreate**의 필드는 모두 선택입니다. `name`은 최대 120자, `model`은 실제 모델 ID 또는 기본값 `codex` 별칭, `instructions`는 최대 32,000자의 지시, `reasoning_effort`는 null 또는 모델이 지원하는 `none|minimal|low|medium|high|xhigh|max`입니다. `ttl_seconds`는 1–604800 범위이며 배포 기본값은 3600입니다.

```json
{"session_id":"sess_…","parent_session_id":null,"model":"<actual-model>","reasoning_effort":null,"name":"Research","status":"active","created_at":"2026-12-03T05:00:00Z","updated_at":"2026-12-03T05:00:00Z","last_used_at":"2026-12-03T05:00:00Z","ttl_seconds":3600}
```

세션 상태는 `active`, `idle`, `closed`, `expired`, `unavailable`입니다. `GET S`의 `current_turn`은 null 또는 `{"turn_id":"turn_…","status":"running"}`입니다. 기본 페이지 크기는 50, 최대 100이며 offset은 0부터 시작합니다. 응답은 `{"data":[…],"next_offset":null}`이고 결과가 더 있으면 `next_offset`이 정수입니다.

일반·Instant의 `attachments`는 최대 4개입니다. UTF-8 텍스트는 `{"kind":"text","name":"notes.txt","text":"..."}` 또는 원본 바이트를 Base64로 인코딩한 `data` 필드를 사용합니다. ZIP은 `{"kind":"zip","name":"files.zip","data":"..."}`입니다. 파일당 10MiB, 전체 JSON 56MiB이므로 큰 텍스트는 `data`로 보내세요.

**SessionChat**은 필수 `message` 문자열(1–32,000자), 선택 `stream`과 `async` 불리언을 받습니다. 두 옵션의 기본값은 false이며 둘 중 하나만 활성화할 수 있습니다.

```json
{"session_id":"sess_…","turn_id":"turn_…","request_id":"req_…","status":"completed","message":{"role":"assistant","content":"안녕하세요."},"usage":null,"metrics":{"queue_ms":4,"ttft_ms":220,"backend_ttft_ms":210,"e2e_ms":410,"generation_ms":150,"output_tokens_per_second":null},"error":null,"created_at":"2026-12-03T05:00:00Z","started_at":"2026-12-03T05:00:00Z","completed_at":"2026-12-03T05:00:01Z"}
```

Turn 상태는 `queued`, `running`, `completed`, `failed`, `cancelled`, `timed_out`, `unknown`입니다. 사용량이 있으면 `input_tokens`, `output_tokens`, `total_tokens`, `cached_input_tokens`, `reasoning_output_tokens`를 제공합니다. `error`는 오류 코드 또는 null입니다. 세션에서 다음 질문은 새 메시지만 보냅니다. 종료와 만료 후 `resume`으로 같은 thread를 복구합니다. 분기는 완료된 이력을 복사하고 새 세션 ID를 생성합니다. 실행 중 닫기·분기·삭제는 409입니다. 다른 소유자의 세션 ID는 404입니다. Gateway에서 삭제해도 Codex 자체 이력의 삭제는 별도로 판단합니다.

**Completion**은 필수 `model`과 `messages`, 선택 `stream`(기본 false)과 `stream_options.include_usage`(기본 false)를 받습니다. `user` 한 개 앞에 `system` 또는 `developer` 한 개를 붙일 수 있습니다. 선행 지시는 Codex의 `developerInstructions`에 전달됩니다. 전체 과거 역할 이력이 있는 클라이언트는 세션 API를 사용하세요. 이미지, tool/tool_calls, temperature, top_p, max_tokens, response_format과 기타 확장 옵션은 501입니다.

```json
{"id":"chatcmpl-…","object":"chat.completion","created":1796256000,"model":"codex","choices":[{"index":0,"message":{"role":"assistant","content":"안녕하세요."},"finish_reason":"stop"}],"usage":null}
```

## 스트리밍과 오류

- 세션 스트림의 프레임은 `id: <sequence>`, `event: <kind>`, `data: <JSON>`, 빈 줄로 끝납니다. 모든 payload에 `session_id`, `turn_id`, `sequence`, UTC `timestamp`가 있습니다. `turn.queued` → `turn.started` → `message.delta` → `message.completed` → `usage` → `turn.completed` 순서로 진행할 수 있습니다. 실패와 중단은 `turn.failed`, `turn.cancelled`, `turn.timed_out`으로 종료합니다. `turn.failed`의 `status=unknown`은 동작 결과가 확인되지 않았음을 뜻합니다.
- `turn.progress`는 진행 알림입니다. `stage`는 `model_wait`, `web`, `retry`, `error` 중 하나입니다. 재시도 중에도 정상 완료될 수 있으므로 종료 이벤트를 기다립니다. 선택 필드 `backend_message`는 일반 텍스트로 표시하세요. 최종 실패 시 상태 조회와 `history?include_incomplete=true`에서도 제공됩니다.
- 연결을 다시 열려면 `GET T/events`에 마지막으로 처리한 정수 ID를 보냅니다. 기본 이벤트 보존 기간은 7일입니다. 보존 기간이 지났거나 복제된 turn의 이벤트가 없으면 410이며 `GET T`로 결과를 조회할 수 있습니다.
- OpenAI SSE는 최초 role chunk, content delta, 성공 `finish_reason=stop`, 선택 usage chunk, `data: [DONE]` 순서입니다. 실패 시 오류 JSON 프레임으로 끝납니다. 완료 프레임이나 종료 표지를 확인하세요. 세션 스트림은 기본 15초 대기 후 heartbeat 주석을 보냅니다. 네트워크 chunk가 UTF-8 문자나 SSE 프레임 경계에서 분할될 수 있으므로 증분 UTF-8 디코더나 SSE 라이브러리를 사용합니다.
- 한 세션에서 FIFO, 세션 간 기본 2개 병렬 실행, 공용 대기열 기본 32개를 적용합니다. 기본 queue timeout은 60초, turn timeout은 300초입니다. 연결이 끊겨도 이미 대기열에 넣은 turn은 계속 처리합니다. 클라이언트 타임아웃 이후에는 turn을 먼저 조회합니다.
- `Idempotency-Key`는 세션 생성, fork, 세션 chat 및 일반 completion에 적용됩니다. 동일 키와 동일 본문의 재시도는 기존 결과를 참조합니다. 같은 경로에서 다른 본문을 보내면 409입니다. 429와 503은 `Retry-After`를 따르세요. `unknown`을 받은 turn을 새 키로 자동 재전송하면 중복 실행될 수 있습니다.
- 오류 응답은 `{"error":{"message":"…","type":"invalid_request_error","code":"…","param":null}}` 형식입니다. 400 입력 조합·커서 오류, 401 키 오류, 403 운영자 권한·Origin 오류, 404 대상 없음, 409 세션 상태·멱등 충돌, 410 이벤트 만료, 413 본문 제한, 422 유효성, 429 사용량·대기열 제한, 501 미지원, 502 백엔드 오류, 503 준비 전 및 재시작 대기, 504 타임아웃을 나타냅니다. 내부 오류는 500입니다.

## 호출 예제와 지표

```sh
export GATEWAY_KEY='<gateway-bearer-key>'
export GATEWAY_CA='../../Container/_shared/certs/caddy-root-ca.crt'
curl --cacert "$GATEWAY_CA" https://localhost:5447/health
curl --cacert "$GATEWAY_CA" -H "Authorization: Bearer $GATEWAY_KEY" https://localhost:5447/v1/models
curl --cacert "$GATEWAY_CA" -N -H "Authorization: Bearer $GATEWAY_KEY" \
  -H 'Content-Type: application/json' -d '{"model":"codex","messages":[{"role":"user","content":"안녕하세요"}],"stream":true}' \
  https://localhost:5447/v1/chat/completions
```

[Python sync/async 및 SDK](examples/python_client.py) · [Node fetch 및 JS SDK](examples/node_client.mjs) · [Android OkHttp](examples/GatewayClient.kt) · [Android 채팅 앱](../MaruiAndroid/README.md)

`queue_ms`는 HTTP 수신부터 실행 시작까지, `ttft_ms`는 첫 표시 텍스트까지, `backend_ttft_ms`는 turn 제출부터 첫 표시 텍스트까지입니다. `e2e_ms`는 Gateway 수신부터 결과 확정까지이며 네트워크 지연을 포함하려면 클라이언트에서 별도로 측정합니다. `generation_ms`는 첫 delta와 마지막 delta 사이입니다. 토큰이 없거나 delta가 하나뿐이면 TPS를 null로 반환합니다. 출력 토큰에는 백엔드 정의에 따라 reasoning이 포함될 수 있습니다. 사용량 제한은 계정에서 부과되며 수치가 제공되지 않으면 사용량은 null입니다.

503이면 `/health`와 `/ready`를 비교하고, 운영자에게 Codex 로그인 및 `LIVE_INFERENCE` 상태를 확인하세요. TLS 오류가 나면 URL 호스트와 CA 설정을 확인하세요. 계정 없이 API 흐름을 확인하려면 프로젝트의 fake app-server 통합 테스트를 실행할 수 있습니다. 실계정 예제 실행은 원격 추론 호출입니다.

## Antigravity 에이전트 채팅

`GET /v1/capabilities`의 `agent_backends`에 `antigravity`가 표시되는 키에서 사용할 수 있습니다. `GET /v1/antigravity/models`는 로그인된 계정에서 사용 가능한 모델의 `name`, `value`와 기본값 `default`를 반환합니다. 새 대화를 만들 때 선택한 모델의 `value`를 `model` 필드에 넣습니다. 이 필드를 생략하면 계정의 기본 모델을 사용합니다.

```sh
curl --cacert "$GATEWAY_CA" -H "Authorization: Bearer $GATEWAY_KEY" \
  -H 'Content-Type: application/json' -d '{"backend":"antigravity","name":"테스트"}' \
  https://localhost:5447/v1/sessions
```

- 반환된 Gateway `session_id`로 기존 세션 채팅, 비동기 turn, 취소, SSE 재생, 기록, 이름 변경, 만료, 닫기·재개·분기·삭제 API를 사용합니다. 세션 목록은 `GET /v1/sessions?backend=antigravity`로 필터링할 수 있습니다.
- 열린 세션의 `GET /v1/sessions/{id}/options`는 모델·추론 옵션의 `id`, `category`, `current_value`, `choices`를 반환합니다. 같은 주소에 PATCH로 `{"model":"<모델 value>"}` 또는 `{"reasoning":"<추론 value>"}`를 보냅니다. 활성 turn이 있으면 409를 반환합니다.
- Antigravity 세션의 `usage`는 공식 ACP가 보내는 경우에 세션 범위의 `context_used_tokens`, `context_window_tokens`, 선택적 누적 `cost`를 반환합니다. 이벤트가 없으면 사용량은 null입니다. 컨텍스트 크기는 개별 turn의 청구 토큰 수가 아닙니다. 기존 Gateway 지연 지표는 Antigravity에도 적용됩니다.
- 삭제는 Gateway 기록을 제거합니다. Antigravity 컨테이너의 로컬 기록도 삭제했는지는 `antigravity_history_deleted`로 반환합니다. 이 값은 Google 측 보관 상태와 별개입니다.
- OpenAI 호환 `/v1/models`와 `/v1/chat/completions`는 Codex를 제공하며, Antigravity의 런타임 제어와 대화는 세션 API를 사용합니다. 다른 소유자의 인증 키로 Antigravity 대화를 새로 만들 수 없습니다. 사용자 지정 시스템 지시와 런타임 도구 실행은 Antigravity 채팅에서 제공하지 않습니다.

## Instant

- `POST /v1/sessions/instant`는 키에 속한 단일 Instant 세션을 생성하거나 반환합니다. 일반 세션과 같은 chat, turns, history API를 사용합니다.
- `PUT /v1/sessions/instant` 본문 예시는 `{"backend":"codex","model":"gpt-6.2-sol","reasoning_effort":"medium","context_minutes":30,"context_limit":32768}`입니다. 시간 0은 제한 없음, 크기 0은 자동 관리입니다. 시간은 5/10/15/30/60/180/360/720/1440분, 크기는 8/16/32/64/128 × 1024 토큰입니다.
- 최신 기록은 `GET S/history?before=9007199254740991&limit=30`으로 가져옵니다. 응답의 before 값이 있으면 이전 페이지를 조회합니다. 초기화·압축 안내는 턴의 context_event와 스트림의 instant.context 이벤트에 있습니다.
- `DELETE /v1/sessions/instant/history`는 해당 키의 Instant 기록과 현재 요약을 지웁니다. 사용자에게 확인 후 호출합니다. 기존 세션 ID와 장기기억은 유지됩니다.

### 대화 중 문서 변경 알림

일반 대화와 Instant는 같은 키의 기본 문서와 주제별 장기기억을 공유합니다. 별도 저장 요청 없이도 모델이 저장을 제안할 수 있습니다. 자동 저장 결과는 완료된 턴의 `notices`에서 확인합니다. `general_agent_updated`, `general_profile_updated`, `general_style_updated`, `general_instant_updated`, `general_schedule_updated`는 각각 AGENT, USER, RESPONSE_STYLE, INSTANT, SCHEDULE 문서 변경을 뜻합니다. 주제별 저장은 `general_instruction_remembered`로 표시됩니다. 직접 지정한 문서의 전체 편집은 `settings.instructions_updated` 또는 `markdown.updated` 이벤트로 확인합니다. 도구의 `queued` 응답은 저장 완료를 의미하지 않습니다.

## MaruiAndroid 알림 수신

Gateway 키로 `GET /v1/sessions/automation/notifications`를 호출하면 과거 알림을 제외한 시작 위치 `cursor`가 반환됩니다. 이후 `?after={cursor}`로 요청하고 표시가 끝난 뒤 응답의 cursor를 기기별로 저장합니다. data에는 최대 50개의 id(중복 방지용 turn ID), session, body, sound가 들어 있습니다. 알림 참조는 1시간만 유지하며 읽음 처리와 별개입니다. 로그아웃 시 수신을 중단하고 위치를 삭제하세요. Android가 `PUT /v1/sessions/automation/settings?keep_web_push=true`를 사용하면 기존 웹 푸시 사용 여부가 유지됩니다.
