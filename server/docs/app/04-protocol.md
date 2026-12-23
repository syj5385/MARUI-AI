# 4. 클라이언트와 Gateway의 통신

[메서드·경로 색인](reference/routes.md)과 [요청 스키마](reference/requests.json)는 로컬 FastAPI 라우트에서 뽑았다. 공개 OpenAPI에 숨겨진 로그인·업데이트 경로도 포함한다. `{name:path}`는 여러 세그먼트가 가능한 자리다. 동적 필드, 직접 읽는 헤더와 응답의 빈 스키마는 아래 동작 및 해당 핸들러로 보완한다. JSON 필드명은 대소문자까지 유지한다. 예시 ID는 가상 값이다.

## 4.1 로그인과 통신 경계

1. Android 기존 설정과 같은 HTTPS Gateway를 사용한다. 구성한 서버의 인증서 체인과 호스트를 검사한다. 주소와 인증서를 배포 환경별로 분리한다. 리디렉션을 자동 추적하지 않는다. 공개 안내와 외부 링크에 키·쿠키를 전달하지 않는다.
2. `POST /v1/browser/login`, 본문 없음, `Authorization: Bearer <기기 보관 키>`, `Origin: <scheme://host:port>`. 기존 로그인 쿠키가 있으면 함께 보낸다. 200과 `status=signed_in` 및 응답의 `__Host-llm-chat` 쿠키를 확인한다. HTTPS 쿠키는 HttpOnly·SameSite Strict, 최대 30일이다. 키 교체 또는 비활성화로 더 일찍 무효가 될 수 있다.
3. 이후 채팅용 전용 HTTP 세션에서 Cookie와 `X-Chat-Client: web`을 사용한다. 변경 요청은 동일 Origin, JSON은 Content-Type application/json, 캐시 사용 안 함. Bearer가 같이 있으면 서버가 Bearer 경로를 우선하므로 섞지 않는다. 특히 vault 변경, secure/deliver, player/review는 로그인 상태를 검사한다. 브라우저 엔진 없이도 이 프로토콜을 HTTP 클라이언트로 구현할 수 있다.
4. `POST /v1/browser/logout`에 Origin과 쿠키를 전송한다. 알림 서비스의 별도 Bearer 세션도 종료한다. 기기 잠금·키 복호화 실패는 재입력으로 전환한다. 유효하지 않은 키를 계속 재시도하지 않는다.
5. 앱 설계상 로그인 갱신은 동시 한 번으로 합친다. 401 후 인증이 복구되면 조회를 다시 열고 중단된 쓰기는 처리 결과를 확인한다. 진단에는 X-Request-ID, X-Turn-ID, 상태 코드, 소요 시간만 허용한다. 쿠키·본문·계정값·알림·원본 파일은 제외한다.

### 개선 요구사항

- 로그인한 모든 키가 `GET /v1/improvements`의 `items`를 공유한다. 한 번에 최신 30건을 표시하고 `next_before`가 있으면 `?before=<값>`으로 이어서 읽는다.
- 작성 화면에서 사용자가 등록을 누르면 `POST /v1/improvements`에 `content`(공백 제거 후 1~1,000자), `request_id`(UUID)를 보낸다. 글의 `id`, `content`, `created_at`(Unix 초)을 확인하고 목록을 다시 읽는다. 응답이 유실되면 같은 작성 화면에서 같은 내용에 같은 요청 ID를 사용한다. 자동으로 재전송하지 않는다.

## 4.2 초기화와 모델

- `GET /v1/capabilities`의 agent_backends만 순회한다. `GET /v1/models?details=true`의 data[]는 id/name/default/default_reasoning_effort/reasoning_efforts/image_input을 쓴다. `GET /v1/antigravity/models?details=true`는 data[].value/name과 최상위 default/reasoning/image_input을 사용한다. 모델명 자체를 분기 조건으로 쓰지 않는다.
- `GET /v1/settings/general`, `POST /v1/sessions/instant`, `GET /v1/sessions?limit=50&offset=0`. 직접 연결은 `/conversions?session=sess_<32자리 소문자 16진수>` 형식을 검사하고 해당 키로 GET한 결과만 화면에 연다. 실제 ID는 불투명 값이다.
- 아래에서 S = `/v1/sessions/{session_id}`, T = `S/turns/{turn_id}`, F = `T/artifacts/{position}`, A = `/v1/sessions/automation`, L = `/v1/tool-library`, R = `/v1/settings/general/runner`다. 경로 값과 쿼리 값은 각각 인코딩한다.

|자료|사용 필드와 병합 규칙|
|---|---|
|Session|session_id, parent_session_id, name, title_pending, instant, channel_type, backend, model, reasoning_effort, status, pinned_at, last_message_at. service_channel/managed_service는 읽기 전용 기록. marui_execution, marui_online, service_online은 별도 값이다.|
|GET S|pending_turns가 비었으면 current_turn을 한 건으로 취급한다. marui_active_request는 별도로 복원한다. 응답 실패 시 기존 선택 유지.|
|GET S/history|include_incomplete=true. 일반은 limit=100과 offset=0부터 next_offset까지, Instant는 limit=30과 before=9007199254740991부터 응답 before가 있을 때만 이전 페이지 요청.|
|Turn|session_id, turn_id, request_id, status, created_at, started_at, completed_at, input{content,attachments}, message{role,content,images,attachments,clarification,progress}, usage, metrics, error, notices. 진행 중 message가 null일 수 있다.|
|부가 결과|context_event, reports, approvals, plan, marui_forward, service_forward, service_batch, schedules 또는 schedule, tool_schedule, schedule_result, optimization을 조건부로 읽는다. 예약 결과의 파일은 원본 세션 경로일 수 있다. 임의로 현재 세션 경로로 바꾸지 않는다.|

## 4.3 새 대화 예시와 복구

다음은 핵심 필드만 남긴 가상 통신이다. 첫 요청에는 선택한 백엔드의 실제 모델 ID를 넣는다. 두 POST마다 서로 다른 Idempotency-Key(UUID)를 만든다.

```http
POST /v1/sessions
Idempotency-Key: 10000000-0000-4000-8000-000000000001
Content-Type: application/json

{"backend":"codex","model":"demo","reasoning_effort":"medium"}
```

201에서 받은 session_id로 S를 만든다. 기존 Antigravity는 유휴일 때 GET S/options의 category·choices·current_value를 읽고 변경이 있으면 PATCH S/options에 model·reasoning 변경분을 보낸 뒤 GET S로 확정한다.

```http
POST /v1/sessions/sess_11111111111111111111111111111111/chat
Idempotency-Key: 10000000-0000-4000-8000-000000000002
Content-Type: application/json

{"message":"모임 준비물을 정리해 줘.","async":true,"plan_mode":false,"auto_title":true}
```

```json
{"session_id":"sess_11111111111111111111111111111111","turn_id":"turn_22222222222222222222222222222222","status":"queued","message":null}
```

202는 접수다. 이후 질문은 새 message와 필요한 attachments만 보낸다. auto_title은 신규 세션의 첫 전송, reply_to_clarification은 선택 답변에서만 사용한다. async와 stream을 동시에 켜지 않는다. `GET T/events`에 Accept text/event-stream과 재연결 시 Last-Event-ID를 사용한다.

```text
id: 7
event: message.delta
data: {"sequence":7,"delta":"준비물은 "}

id: 8
event: message.delta
data: {"sequence":8,"delta":"책과 필기구입니다."}

```

UTF-8의 중간 바이트와 줄이 나뉠 수 있다. 빈 줄까지 한 이벤트로 조립하고 heartbeat 주석은 건너뛴다. 계정·세션·턴별 마지막 처리 ID를 보관하고 같은 번호를 두 번 적용하지 않는다. 위에서 7을 다시 받아도 본문은 ‘준비물은 책과 필기구입니다.’다.

|이벤트|화면 상태 변경|
|---|---|
|turn.queued / turn.started|대기 등록, 시작 시 대기 제거 후 응답 행 한 번 생성|
|work.history|작업 내역 N건을 기본으로 접어 둔다. 누르면 해당 턴의 도구와 진행 보고를 순서대로 펼치고 다시 누르면 접는다. 갱신 중 펼침 상태를 유지하며 대화 재진입 시 접는다. work_history의 revision이 증가할 때만 items의 label과 status를 갱신한다. 재생 커서는 변경하지 않는다.|
|turn.progress / turn.report|stage와 backend_message, report·시각을 표시한다. 진행 문구는 ui.json의 progressStages를 쓴다.|
|instant.context / plan.preparing|초기화·압축 경계 / 계획 중 표시|
|settings.instructions_updating, settings.memory_preparing, settings.memory_updating|지침 변경·기억 검토·저장 중 표시. instructions_updated, memory_updated, memory_deleted는 settings 접두사, markdown.updated는 별도 완료 이벤트다.|
|tool.library_notice / approval.requested / approval.resolved|안내 추가, approval.id로 등록, approval_id로 제거|
|message.delta|raw에 delta 추가. 약 90ms 묶음 갱신, 65,536자 초과 진행 중에는 일반 텍스트로 처리한다.|
|turn.completed / turn.failed / turn.timed_out / turn.cancelled|스트림 읽기를 종료하고 GET T의 최종 message·usage·오류·부가 결과로 교체한다. 마지막 delta만으로 완료하지 않는다.|

**끊김 복구**. 스트림이 먼저 끝나거나 410이면 GET T부터 읽는다. queued/running이면 기존 ID에서 다시 이어 붙인다. 커서 없이 새로 읽을 때 누적 문자열을 초기화하고 상태를 대조한다. 같은 대화를 열었다가 닫아도 네트워크 관찰과 서버 실행 취소를 분리한다. 서비스 작업은 `GET /v1/services/tasks/{task_id}`와 `/activity?after={id}`의 terminal.activity, 보고는 `GET T/progress`의 work.reports와 상태 스냅샷으로 대조한다.

상태 조회 제한은 15초다. 네트워크·시간 초과·408·429·5xx는 ‘연결을 다시 시도하는 중…’과 함께 3→6→12→15초 상한으로 재시도한다. rate_limit에서 유효한 Retry-After 1~60초가 더 길면 따른다. 온라인·화면 복귀 시 깨운다. 403은 권한, 404는 대상 접근 불가, 409는 변경·만료·중복·작업 중, 413은 크기, 422는 필드·조합을 확인한다. `error.code`를 [오류 사전](reference/ui.json)에 매핑하고 제공자 상세는 안전한 텍스트로만 출력한다.

## 4.4 실행별 요청과 재시도

|동작|요청과 불변 조건|
|---|---|
|전송·세션 생성·명시적 재전송|동일 시도의 전송 결과가 유실되면 같은 멱등 키와 본문을 유지한다. 새 사용자 의도에만 새 키를 발급한다. `POST T/retry`는 실패한 원 턴에서 입력을 불러온다. 결과 미확인 작업은 선행 실행을 검토한다.|
|대기 즉시 보내기·중지|POST T/send-now → {turn,input,superseded_turn_ids}. POST T/cancel → 기존 턴 종료 재확인. 응답 유실 시 S와 T를 다시 읽는다.|
|Plan·승인|POST T/plan {action,revision,note}, revise 의견 1~4,000자. POST T/approvals/{approval_id} {decision,skills?,name?}. 중복·만료 시 버튼 재사용 금지.|
|최초 도구 확인|tool_first_use의 error.message JSON에서 name·operations·account·nonce를 읽는다. 5분 안에 자동 승인 auto 또는 이번만 허용 once를 선택한 경우만 X-Tool-Consent=nonce와 X-Tool-Decision을 붙여 동일 요청을 한 번 다시 보낸다. 닫기·거절·만료는 중단한다.|
|기기 요청|POST S/marui/requests {request_id,message} → GET S/marui/requests/{request_id}. 진행 중 queued/running, 종료 후 reply·실패를 표시한다. 응답이 불확실한 명령을 새 UUID로 반복하지 않는다.|
|도구 직접 실행|POST S/tool-jobs {tool_id,version,arguments,runner_input,request_id}. 질문은 POST S/tool-jobs/{job_id}/answer {id,choice,inputs}, 취소는 같은 작업의 /cancel. 결과 조회는 GET S/tool-jobs의 jobs다.|
|카드|[K03](03-cards.md)의 URL·action·입력별 request_id를 보존한다. revision 불일치·응답 유실과 명확한 실패를 나눈다. 조회 복원에 실행 POST를 포함하지 않는다.|

## 4.5 설정 저장 계약

- G01은 PUT /v1/settings/general에 service_cache_enabled, service_session_cache_enabled, disabled_service_ids, default_backend, default_model, default_reasoning_effort를 모두 보낸다. 캐시만 DELETE /v1/settings/general/cache. G02는 PUT /v1/sessions/instant에 backend, model, reasoning_effort, context_minutes, context_limit를 보낸다.
- 문서 기준 경로는 `/v1/settings/memory` 또는 `S/service-workspace`다. GET /documents → paths, GET /documents/{name} → name·content·revision, PUT 같은 위치에 {content,expected_revision}. UTF-8 JSON 120,000바이트 이상은 /uploads/{name}에 upload UUID, expected_revision, sha256, 바이트 offset, 최대 48,000바이트 단위 Base64 chunk, final을 순서대로 PUT한다. 마지막 revision을 확인한다. `/v1/settings/workspace-permissions`는 독립 GET·PUT이다.
- G03은 GET A/overview의 sessions·services·settings·data를 사용한다. GET/POST S/schedules는 목록/추가, PUT S/schedules는 {enabled,push}, PUT S/schedules/{key}는 수정이다. POST S/schedules/command {text}, POST S/schedules/{key}/{verb} (pause, resume, run, delete). 직접 도구 run은 Idempotency-Key를 유지한다. 도구 목록 GET A/tools/{sid}. 옵션 PUT A/settings?keep_web_push=true, 지침 PUT A/settings/guidance. GET A/runs?category=all&before=… 또는 DELETE A/runs. 결과만 다시 전달할 때 POST A/occurrences/{rid}/deliver.
- G04는 GET /v1/managed-services의 data·connected_services·skills 및 MCP 카탈로그를 사용한다. 생성 POST는 service_id, display_name, workspace, model, ubuntu_runner, skill_ids, mcp_bindings, ledger_ref다. 기존 PATCH S/service-settings는 생성용 세 필드를 제외하고 expected_revision을 더한다. 서비스 pause/resume/restart와 DELETE S/service는 별도다.
- L01은 GET /v1/skills → revision·skills·skill_info, 가져오기 POST → 검토 → PUT {revision,skills,install_request,imported_index}. 일반 저장은 revision·skills, 복원은 skills 빈 배열과 restore_skill·restore_revision. L의 configuration·tools·services·issues·optimization으로 목록을 만든다. PUT L/rules {revision,edits,retries?}, L/approval {tool_id,stamp,revision,activation,default,mode}, L/first-use는 배열. history에서 받은 state를 restore에, source의 state를 sessions 등록에 사용한다. GET L/source는 version과 tool_id 또는 skill_id 중 하나만 받는다. 지침 전용은 session_id 필수다. POST L/sessions는 session_id·version·state·confirm=true, 해당 ID와 선택적 name을 보낸다. installed와 지침의 source_version·skill_id 또는 도구의 version·tool_id 일치까지 확인한다. shares의 action은 import/review/approve/remove다.
- V01 GET L/vault → revision·items·tools·links·schedules. POST는 revision 및 action=create/replace/delete/bind/policy/detach다. bind에는 tool_id·version·target·scope·mapping·mode·conditions·schedules·confirm, 기존 item 또는 신규 label·category·values를 보낸다. 연결 일괄 변경은 links에 해당 revision들을 넣는다. V02 GET L/sdk → items.
- R01 GET R/channels → enabled·channels, GET R/storage → capacity, PUT R/{general|instant} {connected}. GET R/files?channel=…&path=…&q=…&sort=…&offset=…&trash=… → manage·files·count·used·free. 업로드는 POST R/upload, 그 외 POST R/files의 RunnerChange(선택 항목마다 path·token·trash를 유지하고 inspect의 tree로 변경 여부 확인), 다운로드는 받은 번호로 같은 로그인에서 GET R/download/{number}. R02 GET R/execution → slots·occupied·waiting·oldest_seconds.

## 4.6 자동 메시지 동기화

로그인하고 화면이 보일 때 5초마다 GET A/messages?sid=…&after=…를 한 번씩 호출한다. after는 세션별 마지막 ready(초), 최초는 현재 초다. unread로 목록과 고양이의 Instant 점을 갱신한다. 기존 턴의 예약 결과·직접 실행·최적화 등은 ID와 상태·버전으로 교체한다. 일반 턴 실행 중에는 웹의 extension 갱신 예외를 제외하고 새 행 처리를 보류한다. 실제 반영한 turn_id 배열만 POST A/seen에 보낸다. Android 알림 GET A/notifications의 정수 cursor와 화면 ready를 섞지 않는다.

## 예약 결과와 저장공간

- GET A/inbox?category=all|unread|failed와 before 페이지 커서로 목록을 읽는다. GET A/inbox/{turn_id}는 본문, 이미지 및 첨부를 반환한다. POST A/inbox는 action=read 또는 delete와 ids 또는 through 중 하나를 받는다. 삭제는 confirm=true를 확인한다. 알림의 result가 있으면 해당 결과만 연다.
- GET /v1/settings/general/storage로 현재 키의 항목을 집계한다. POST는 cache 또는 attachments 정리에만 사용한다. 삭제는 재전송하지 않는다.
- POST /v1/settings/general/runner/maintenance는 연결된 channel과 mode=empty|reset으로 미리 보기를 받는다. 동일한 요청에 단기 ticket과 확인 문구를 추가하면 파일 상태, 예약, 권한 및 실행 여부를 재검증한다. 결과를 모르면 자동 재시도하지 않는다.
