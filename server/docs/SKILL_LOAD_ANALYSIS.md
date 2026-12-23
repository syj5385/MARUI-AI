# 스킬 로딩 및 도구 실행 구조 분석

---

## 1. 사용자 요청에서 스킬 필요 여부 판단 및 스킬 도구 실행 과정

현재 코드 구조에서는 **“어떤 스킬과 도구가 필요한지 판단하는 주체는 모델”**이고, **“노출 범위·권한·승인·격리 실행을 통제하는 주체는 Gateway”**로 역할이 분리되어 있습니다. 요청 원문을 키워드나 정규식으로 매칭해 스킬을 자동 선택하는 분기는 없고, 턴 시작 시 컨텍스트와 도구 스펙을 구성해 모델에게 넘긴 뒤 모델의 도구 호출(또는 서비스 라우팅 응답)을 받아 검증·실행하는 흐름으로 동작합니다.

### 1) 턴 시작 시 스킬과 도구 준비 (노출 단계)

턴이 시작되면 [service.py](../app/service.py#L1572-L1725) (`execute_agent`, Antigravity는 [service.py](../app/service.py#L2394-L2420))에서 현재 채널에 따라 스킬 문서와 도구를 조합합니다.

1. **스킬 문서(Markdown) 컨텍스트 주입**
   - **일반 / Instant 대화**: `key_skill_context(client["skills"])` ([service.py](../app/service.py#L168-L197), [service.py](../app/service.py#L2030-L2031))가 스크립트 도구가 없는 Markdown 스킬(`SKILL.md`와 `references/`)을 컨텍스트에 넣습니다.
   - **관리 서비스 세션**: `selected_service_skills()` ([service_tools.py](../app/service_tools.py#L126-L130))로 해당 서비스 프로필(`skill_ids`)에 연결된 스킬만 고르고, `key_skill_context(..., include_scripted=True)` ([service.py](../app/service.py#L1990-L1991))로 스크립트 포함 스킬의 설명·참조 문서·파일 경로 목록을 주입합니다.
2. **실행 가능한 스킬 도구 수집**
   - **일반 / Instant 대화**: `tool_policy.linked_scripts()` ([tool_policy.py](../app/tool_policy.py#L598-L622))가 `tool_capabilities.GENERAL` 범위의 연산만 쓰고 현재 채널(`general` / `instant`)에 `links`로 연결된 스크립트만 `library_<id>` 별칭으로 수집합니다.
   - **관리 서비스 세션**: `service_tools.skill_tools()` ([service_tools.py](../app/service_tools.py#L227-L294))가 선택된 스킬의 스크립트(`script_tools`, `skill_<pos>_<name>` 또는 예약 별칭), `service_skill_read_file`, 그리고 연결된 MCP 커넥터 도구를 `ServiceTool`로 등록합니다.
   - **세션 로컬 도구**: `dispatch.load_session_tools()` ([tool_policy.py](../app/tool_policy.py#L256-L279))가 현재 세션에 `always`로 고정된 임시/세션 스크립트(`session_<id>`)를 추가합니다.
3. **직접 노출(`always`) vs 지연 탐색(`on_demand`) 분류**
   - `tool_policy.Dispatch` ([tool_policy.py](../app/tool_policy.py#L223-L255))가 각 도구의 설정(`mode(config, tid, channel)`)을 확인합니다.
     - `always`: `dispatch.direct`에 포함되어 모델에게 바로 노출
     - `on_demand`: `dispatch.discover`에만 보관하고 초기 도구 스펙에서는 제외
     - `disabled`: 제외
   - `on_demand` 도구, `tool_develop`, 또는 `skill.*` 바인딩이 하나라도 있으면 `tool_library.COMMON_SPECS` ([tool_library.py](../app/tool_library.py#L27-L41))인 **`tool_search`**, **`tool_describe`**, **`tool_call`** 3종이 `dispatch.direct`에 자동 추가됩니다.
4. **관리 서비스 라우팅 안내 (일반 대화)**
   - 일반 대화에 연결된 관리 서비스가 있으면 `service_routing_instructions()` ([managed_services.py](../app/managed_services.py#L267-L324))가 각 서비스의 설명, 보유 `skills`, `intents`, `ignore` 규칙과 턴 전용 마커를 주입합니다.

### 2) 모델의 필요 여부 판단 및 도구 탐색·호출

모델은 사용자 요청과 컨텍스트(지침, 장기기억, 스킬 설명, 도구 스펙, 서비스 라우팅 규칙)를 보고 다음 4가지 경로 중 하나를 선택합니다.

- **경로 A — Markdown 스킬만 적용**: 컨텍스트에 들어온 `SKILL.md` / `references/` 지침을 따라 직접 답하거나 일반 도구를 사용합니다.
- **경로 B — `always`로 직접 노출된 스킬 도구 호출**: 모델이 `library_*`, `session_*`, `skill_*` 도구를 바로 호출합니다. `Dispatch._call()` ([tool_policy.py](../app/tool_policy.py#L553-L568))이 실시간 정책(`live_policy`, `blocked`, `mode == "always"`)을 재검증한 뒤 실행 핸들러로 넘깁니다.
- **경로 C — `on_demand` / 세션 로컬 / 방금 발행된 스킬 도구 호출 (3단계)**:
  1. **`tool_search(query, scope)`** ([tool_policy.py](../app/tool_policy.py#L430-L485)): 모델이 필요한 기능으로 검색하면, 현재 채널에서 허용된 `bindings`·`published_scripts`·`session_scripts`를 조회해 `tool_id`, `version`, `mode` 목록을 돌려줍니다.
  2. **`tool_describe(tool_id)`** ([tool_policy.py](../app/tool_policy.py#L503-L545)): 모델이 대상 도구의 정확한 `version`, `input_schema`, `output_schema`, `operations`, 승인/네트워크/타임아웃 제약을 확인합니다.
  3. **`tool_call(tool_id, version, arguments)`** ([tool_policy.py](../app/tool_policy.py#L546-L552)): `mode == "on_demand"`와 `version` 일치 여부를 재검증한 뒤, 라이브러리 도구는 `invoke(alias, arguments)`로, 세션 로컬 도구는 `session_call()` → `authoring.call({"action": "run", ...})`로 전달합니다.
- **경로 D — 관리 서비스로 위임**: 일반 대화 모델이 특정 서비스(예: 가계부, 웹 검색, 터미널 등)의 스킬이 필요하다고 판단하면 해당 서비스의 마커(또는 복합 요청 시 `service_batch` JSON)를 응답합니다. Gateway가 `match_service_route()` / `read_service_batch()` ([managed_services.py](../app/managed_services.py#L340-L380))로 이를 감지해 해당 관리 서비스 세션으로 작업을 위임하고, 그 서비스 세션 안에서 위 1~3단계를 실행합니다.

### 3) 권한·승인 검증 및 격리 실행 (실행 단계)

`Dispatch`를 통과한 스킬 도구 호출은 채널에 따라 다음 실행 경로로 들어갑니다.

- **일반 / Instant 연결 스크립트**: `general_tool_handler` → `Gateway.linked_job()` ([service.py](../app/service.py#L931-L965))
- **관리 서비스 스크립트**: `service_tool_handler` → `execute_service_tool()` ([service.py](../app/service.py#L1885-L1936)) → `ServiceTool.call()` → `script_tools.invoke()` ([service_tools.py](../app/service_tools.py#L201-L218)) → `SkillRunner.workflow()` ([key_runner.py](../app/key_runner.py#L202-L228))

실제 실행은 공통적으로 **`tool_runtime.Runtime`** ([tool_runtime.py](../app/tool_runtime.py))을 통해 격리 컨테이너에서 수행됩니다.

1. **사전 검증 및 승인**
   - 입력 인자가 `input_schema`에 맞는지 검증(`tool_schema.matches`).
   - 필요한 패키지가 있으면 설치(`tool_packages.install`).
   - 실행 승인 및 Vault 자격증명 사용 승인 확인(`vault.approve` / `vault.resolve_for_call` + `execution_approval`).
2. **작업 큐 등록 (`enqueue`) 및 재검증 (`check`)**
   - `tool_runtime.enqueue()` ([tool_runtime.py](../app/tool_runtime.py#L177-L273))가 `tool_jobs` 테이블에 작업을 저장하고 인자를 암호화해 기록합니다.
   - 백그라운드 스케줄러(`Runtime.schedule` → `Runtime.process`, [tool_runtime.py](../app/tool_runtime.py#L479-L665))가 `check()`로 소유자·채널·버전·서비스 바인딩 스탬프·선언된 `operations` 권한을 다시 검증합니다.
   - 첫 사용 시 `tool_testing.first_use()` 검증을 거친 뒤, `tool_controller` Unix 소켓 API(`PUT /jobs/<id>`, `POST /jobs/<id>/send`)로 격리 컨테이너를 띄우고 스크립트 소스·인자·(필요 시) Vault 비밀값을 주입합니다.
3. **실행 중 브리지 연산 콜백 (`bridge=True`)**
   - 스크립트가 실행 중 선언된 연산(`mcp.*`, `state.*`, `memory.*`, `web.search`/`web.open`, `terminal.run`, `gateway.*` SDK 등)을 요청하면 `Runtime.process()` ([tool_runtime.py](../app/tool_runtime.py#L608-L654))가 이를 받아 `active_script.entry["operations"]`에 선언된 권한인지 재확인합니다.
   - 허용된 연산만 `SkillOperations` ([skill_bridge.py](../app/skill_bridge.py#L91-L142)) / `GeneralOperations` / `tool_data` / `tool_sqlite` / `tool_io` 등에 위임하고, 그 결과를 다시 컨테이너로 돌려보냅니다.
4. **결과 검증 및 모델 회신**
   - 작업이 완료되면 출력에 비밀값이 섞이지 않았는지 검사(`private_output.guard`), 첨부파일 언패킹(`unpack_attachments`), `output_schema` 일치 여부를 검증합니다.
   - `Runtime.finish()`가 결과와 실행 통계를 저장하고, 포그라운드 호출은 `Runtime.wait()`로 결과를 받아 모델의 도구 응답으로 반환합니다(일반/Instant에서 HTML 출력 계약이 있으면 `reply_preferences.stage_html()`로 카드/다운로드 블록을 스테이징하고, 비동기 백그라운드 작업이면 job ID 영수증을 반환).

### 4) 전체 흐름 요약

```text
사용자 요청
  │
  ▼
[턴 준비: service.py + tool_policy.Dispatch]
  ├─ Markdown 스킬 문서(SKILL.md, references/) 컨텍스트 주입
  ├─ 허용된 스크립트/MCP 도구 수집 → always(직접 노출) / on_demand(지연 탐색) 분류
  ├─ on_demand·스킬 도구 존재 시 tool_search / tool_describe / tool_call 자동 노출
  └─ (일반 대화) 관리 서비스 라우팅 규칙·마커 주입
  │
  ▼
[모델 판단]
  ├─ (1) Markdown 스킬 지침만으로 직접 응답
  ├─ (2) always 도구 직접 호출
  ├─ (3) on_demand/세션 도구: tool_search → tool_describe → tool_call
  └─ (4) 관리 서비스 마커/service_batch 출력 → 서비스 세션으로 위임 후 (1)~(3) 수행
  │
  ▼
[Gateway 검증 및 격리 실행: tool_policy → linked_job / SkillRunner → tool_runtime]
  ├─ 실시간 정책·버전·바인딩·input_schema 재검증 + 실행/Vault 승인
  ├─ tool_jobs 큐 등록 → tool_controller 격리 컨테이너 실행
  ├─ (필요 시) 선언된 operations만 SkillBridge/GeneralOperations로 콜백 처리
  └─ 비밀값 누출 검사 + output_schema 검증 → 모델에게 결과 반환 → 최종 응답 생성
```

---

## 2. 전체 흐름에서 모델의 결정을 받는 지점

전체 흐름 요약에서 **모델의 결정을 받는 지점**을 `[★ 모델 결정]`으로 표시하면 다음과 같습니다. (한 턴 안에서 도구 결과를 받은 뒤 다음 행동을 정하는 루프도 모델 결정에 포함됩니다.)

```text
사용자 요청
  │
  ▼
[턴 준비: Gateway (service.py + tool_policy.Dispatch)]
  ├─ Markdown 스킬 문서(SKILL.md, references/) 컨텍스트 주입
  ├─ 허용된 스크립트/MCP 도구 수집 → always(직접 노출) / on_demand(지연 탐색) 분류
  ├─ on_demand·스킬 도구 존재 시 tool_search / tool_describe / tool_call 자동 노출
  └─ (일반 대화) 관리 서비스 라우팅 규칙·마커 주입
  │
  ▼
[★ 모델 결정 1: 요청 처리 경로 선택]
  ├─ (1) Markdown 스킬 지침만으로 직접 응답 ──────────────────────────► 최종 응답
  ├─ (2) always 도구 직접 호출 (어떤 도구를 어떤 인자로 호출할지 결정) ──┐
  ├─ (3) on_demand / 세션 도구 탐색 시작: tool_search(query) 호출 ──────┤
  │       │                                                            │
  │       ▼ (Gateway가 후보 목록 반환)                                  │
  │   [★ 모델 결정 2: 후보 중 어떤 tool_id를 볼지 선택 → tool_describe]  │
  │       │                                                            │
  │       ▼ (Gateway가 스키마·권한·제약 반환)                            │
  │   [★ 모델 결정 3: 실행 여부와 arguments 결정 → tool_call] ──────────┤
  └─ (4) 관리 서비스 위임 결정 (서비스 마커 또는 service_batch JSON 출력)│
          │                                                            │
          ▼ (Gateway가 해당 관리 서비스 세션으로 작업 위임)              │
      [서비스 세션 턴 준비: 해당 서비스의 스킬·도구만 로드]               │
          │                                                            │
          ▼                                                            │
      [★ 모델 결정 4: 서비스 세션 내 모델이 (1)~(3)과 동일하게 선택] ────┤
                                                                       │
  ◄────────────────────────────────────────────────────────────────────┘
  ▼
[Gateway 검증 및 격리 실행: tool_policy → linked_job / SkillRunner → tool_runtime]
  ├─ 실시간 정책·버전·바인딩·input_schema 재검증 + 실행/Vault 승인 (Gateway·사용자)
  ├─ tool_jobs 큐 등록 → tool_controller 격리 컨테이너 실행
  ├─ (필요 시) 선언된 operations만 SkillBridge/GeneralOperations로 콜백 처리
  │     └─ ※ 스크립트가 gateway.ai.infer를 선언·호출한 경우에만 [★ 모델 추론] 개입
  └─ 비밀값 누출 검사 + output_schema 검증 → 도구 실행 결과를 모델에 반환
  │
  ▼
[★ 모델 결정 5: 도구 결과를 보고 다음 행동 선택]
  ├─ 추가 도구 호출이 필요하면 → [★ 모델 결정 1~3] 반복
  └─ 충분하거나 실패·승인/정보 부족이면 → 최종 응답 생성 (또는 사용자에게 추가 질문)
```

핵심만 정리하면, **Gateway는 목록 제공·검증·격리 실행만 수행**하고,
1. **어떤 스킬/서비스가 필요한지**,
2. **어떤 도구를 검색(`tool_search`)하고 명세를 볼지(`tool_describe`)**,
3. **어떤 인자로 실행할지(`tool_call` / 직접 호출)**,
4. **결과를 받은 뒤 추가로 호출할지 끝낼지**
이 네 지점의 판단을 모두 모델로부터 받습니다.

---

## 3. `always` 도구와 `on_demand` 도구의 차이

`always`와 `on_demand`는 **도구의 권한이나 실행 방식의 차이가 아니라, 모델에게 도구 스펙을 언제·어떻게 노출(로딩)할지의 차이**입니다. ([tool_policy.py](../app/tool_policy.py#L1))

- **`always`**: 턴이 시작될 때부터 모델의 도구 목록에 **항상 로드되어 있어** 바로 호출할 수 있는 도구
- **`on_demand`**: 처음에는 도구 목록에 올리지 않고, 모델이 **필요하다고 판단할 때 `tool_search` → `tool_describe` → `tool_call`로 찾아 쓰는** 도구

| 구분 | `always` (직접 노출) | `on_demand` (지연 탐색) |
| --- | --- | --- |
| **턴 시작 시 로딩** | 도구의 이름·설명·`inputSchema` 전체가 `dispatch.direct`에 포함되어 모델에게 **즉시 전달**됨 | `dispatch.discover`에만 보관되고 초기 도구 목록에는 **올라가지 않음** (대신 `tool_search`, `tool_describe`, `tool_call` 노출) |
| **컨텍스트 토큰** | 쓰지 않는 턴에도 매번 스펙 토큰을 소비 | 필요할 때만 검색·조회하므로 초기 토큰 절약 |
| **호출 절차** | 도구 별칭(`library_*`, `skill_*`, `session_*`)으로 **1단계 직접 호출** | `tool_search` → `tool_describe` → `tool_call(tool_id, version, arguments)` **지연 호출** |
| **잘못된 경로로 호출 시** | `tool_call`로 호출하면 `use_direct_tool` 거부 ([tool_policy.py](../app/tool_policy.py#L546-L547)) | 별칭으로 직접 호출하면 `use_tool_call` 거부 ([tool_policy.py](../app/tool_policy.py#L559-L560)) |
| **버전 확인** | 턴 시작 시 바인딩된 버전 + 실행 시 실시간 정책 재검증 | `tool_call`에 모델이 넘긴 `version`이 현재 버전과 다르면 `tool_version_changed`로 차단 ([tool_policy.py](../app/tool_policy.py#L548-L549)) |
| **권한·승인·실행** | **동일** (실시간 정책, `input_schema`, 실행/Vault 승인, `tool_runtime` 격리 실행 모두 동일하게 적용) | **동일** |

### 참고 사항
- **기본값**: 일반 정책 기본값(`DEFAULT["key"]`)은 `always`이지만([tool_policy.py](../app/tool_policy.py#L14)), 일반/Instant 대화에 새로 연결되는 스킬 도구(`chat_install_rule()`), 세션 로컬 도구(핀 고정 전), 같은 턴에 방금 발행된 도구는 `on_demand`로 시작합니다.
- **자동 승격 (`tool_auto_load`)**: 도구가 `key="on_demand"`이고 채널 설정이 `inherit`일 때, 사용 빈도 최적화([tool_optimization.py](../app/tool_optimization.py#L321-L323))가 자주 쓰는 도구를 `tool_auto_load`에 등록하면 해당 채널에서 자동으로 `always`처럼 직접 노출됩니다([tool_policy.py](../app/tool_policy.py#L71-L72)).

---

## 4. 현재 코드 기준 `always` 도구 구성과 세션 시작 시 전달 범위

현재 코드 기준([tool_policy.py](../app/tool_policy.py#L14-L15))에서 `DEFAULT["key"] = "always"`이기 때문에, 별도로 `on_demand`나 `disabled`로 지정하지 않은 도구는 기본적으로 `always`로 로드됩니다.

### 1) 기본적으로 `always`인 도구들
- **Gateway 내장(native) 도구들** (현재 채널·권한 조건을 만족해 포함된 경우)
  - `markdown_document` (변경 불가, 항상 `always`)
  - `general_fact_lookup`, `report_progress`, `send_notification`, `schedule_tools`, `calendar_*`, `tool_secure_input`, `ubuntu_runner_shell`, `marui_terminal`, `tool_develop`
- **관리 서비스 세션의 스킬 스크립트 및 MCP 도구**
  - 서비스에 연결된 스킬 스크립트(`skill_*` 등)와 MCP 도구(`mcp_*`)는 `tool_rules`에 별도 `on_demand` 설정이 없으면 기본값인 `always`로 해당 서비스 세션에 바로 로드됩니다.
- **세션 로컬 도구 중 `always`로 고정된 도구**
  - `session_tool_settings.mode = 'always'`로 설정된 세션 스크립트(`session_*`)
- **자동 승격된 도구 (`tool_auto_load`)**
  - `key="on_demand"`이더라도 자주 사용되어 [tool_optimization.py](../app/tool_optimization.py#L321)가 `tool_auto_load`에 등록한 도구는 해당 채널에서 `always`처럼 직접 로드됩니다.
- *(참고)* `tool_search`, `tool_describe`, `tool_call` 3종은 `on_demand` 도구·`tool_develop`·`skill.*` 바인딩이 하나라도 있으면 `dispatch.direct`에 항상 함께 올라갑니다.

### 2) 반대로 기본이 `on_demand`인 스킬 도구들
- **일반/Instant 대화에 새로 설치·연결되는 스킬 도구** (`chat_install_rule()` → `key="on_demand"`, [tool_policy.py](../app/tool_policy.py#L20-L21))
- **세션 로컬 도구** (기본 `on_demand`, `always`로 고정하지 않은 경우)
- **같은 턴에 방금 발행된(`published`) 라이브러리 스킬 도구**

*(참고: 실제 운영 중인 서버에서는 키별 `tool_rules`와 `tool_auto_load` 설정에 따라 개별 도구의 `always` / `on_demand` 여부가 결정됩니다.)*

### 3) 처음 대화 세션을 열 때 전달 방식
처음 대화 세션을 열어 요청을 보낼 때, Gateway가 **현재 채널에서 허용·연결된 `always` 도구들의 전체 스펙(이름, 설명, 입력 스키마)**을 `dispatch.direct`에 모아 모델에 바로 전달합니다.

- **Codex**: 스레드를 처음 시작할 때(`thread/start`) `dynamicTools`로 한 번 등록해 두고 이후 턴에서도 유지합니다(도구 구성이 바뀌면 스레드를 재생성). ([service.py](../app/service.py#L1599-L1606))
- **Antigravity / Claude**: 세션/턴을 열 때 `dispatch.direct` 목록을 모델의 사용 가능 도구로 전달합니다. ([service.py](../app/service.py#L2415-L2419))
- **채널 범위**:
  - **일반/Instant 대화 세션**을 열면 → 일반/Instant에 허용된 내장 도구 + `links`로 연결된 `always` 스킬 도구만 전달됩니다.
  - **관리 서비스 세션**을 열면 → 그 서비스 프로필에 연결된 `always` 스킬/MCP 도구만 전달됩니다.

---

## 5. `always` 도구 전달에 따른 업로드(입력) 토큰 증가량 분석

현재 코드([tool_library.py](../app/tool_library.py#L21-L41), [tool_development.py](../app/tool_development.py#L167))의 도구 스펙을 코드와 동일한 기준(`UTF-8 bytes / 4`)으로 직접 계산한 결과는 다음과 같습니다.

### 현재 코드 기준 `always` 도구 스펙 크기 (추정 입력 토큰)

| 구분 | 도구 | 크기 (bytes) | 추정 토큰 | `on_demand` 전환 가능 |
| --- | --- | ---: | ---: | --- |
| **가장 큰 단일 도구** | `tool_develop` | 26,464 B | **~6,616** | 불가 (설정 막힘, 런타임은 지원) |
| **내장 도구 (NATIVE 12종)** | `tool_secure_input` | 4,765 B | ~1,192 | 가능 |
| | `markdown_document` | 3,958 B | ~990 | 불가 (`configurable: False`, 고정) |
| | `calendar_*` (4종 합계) | 7,787 B | ~1,948 | 가능 |
| | `schedule_tools` | 2,781 B | ~696 | 가능 |
| | `general_fact_lookup` | 1,971 B | ~493 | 가능 |
| | `send_notification` | 1,610 B | ~403 | 가능 |
| | `report_progress`, `ubuntu_runner_shell`, `marui_terminal` (3종 합계) | 2,472 B | ~619 | 가능 (3종 모두) |
| **공통 메타 도구 (3종)** | `tool_search`, `tool_describe`, `tool_call` | 4,614 B | ~1,154 | 불가 (`on_demand` 탐색용 고정) |
| **합계 (모두 `always`일 때)** | **일반 대화 최대 구성 기준** | **56,421 B** | **~14,111 토큰** | 현재 설정으로 전환 가능: **~5,351 토큰** (11종) |

여기에 사용자가 추가한 스킬 도구나 MCP 도구가 `always`로 붙으면 도구당 보통 수백 토큰씩 더 늘어납니다.

### 실제 체감 영향
1. **첫 요청·새 세션·Instant 대화**: 도구 스펙 전체가 그대로 입력 토큰으로 올라갑니다. 기본 구성만으로도 **최대 약 1.4만 토큰**이 사용자 질문보다 먼저 들어갑니다.
2. **같은 일반 대화 스레드의 후속 턴**: 도구 정의는 앞부분에 고정되므로 공급자 측 **프롬프트 캐시(`cached_input_tokens`)**가 적중하면 과금·속도 부담은 줄어들지만, 컨텍스트 창 점유량(전체 입력 토큰 수)에는 매 턴 계속 포함됩니다.
3. **절감 포인트**:
   - 안 쓰는 스킬 도구를 `on_demand`로 두는 것뿐만 아니라, **`tool_develop`(~6,600 토큰)**, **`calendar_*`(~1,950 토큰)**, **`tool_secure_input`(~1,190 토큰)**처럼 스펙이 큰 내장 도구를 `on_demand`나 `disabled`로 전환할 때 입력 토큰 절감 효과가 가장 큽니다.

---

## 6. `tool_develop`, `calendar_*`, `tool_secure_input`의 `on_demand` 전환 가능 여부

**`calendar_*`와 `tool_secure_input`은 지금 구조에서 바로 가능**하고, **`tool_develop`은 실행 로직은 지원하지만 현재 설정 저장/UI에서 변경이 막혀 있습니다.**

### 1) `calendar_*`, `tool_secure_input` → 지금 바로 `on_demand` 전환 가능
- 둘 다 `tool_library.NATIVE`에 포함되어 있고 `configurable: True`라서([tool_library.py](../app/tool_library.py#L21), [tool_library.py](../app/tool_library.py#L95)), 설정에서 `on_demand`로 바꿀 수 있습니다.
- `on_demand`로 전환되면:
  - `Dispatch`가 `tool_search`, `tool_describe`, `tool_call`을 자동 노출합니다([tool_policy.py](../app/tool_policy.py#L253-L254)).
  - 모델이 필요할 때 `tool_search` → `tool_describe` → `tool_call` 순서로 찾아 호출하면, `Dispatch._call()`이 기존 내장 핸들러(`call_general_tool`)로 그대로 실행합니다([tool_policy.py](../app/tool_policy.py#L546-L564)).
  - `tool_describe`에 `tool_secure_input`의 승인 제약(`single_use`)도 이미 연결되어 있습니다([tool_policy.py](../app/tool_policy.py#L543-L544)).

### 2) `tool_develop` → 런타임은 지원하지만, 현재 설정에서 변경 불가
- **런타임(`Dispatch`)**: `gateway.tool_develop`도 `mode(config, tid, channel)`를 보고 `always` / `on_demand`로 나뉘며, `on_demand` 상태여도 `session_enabled()`와 `tool_search` → `tool_describe` → `tool_call` 경로로 호출되도록 코드가 작성되어 있습니다([tool_policy.py](../app/tool_policy.py#L242-L254), [tool_policy.py](../app/tool_policy.py#L328-L330)).
- **막혀 있는 부분**: `tool_develop`은 `tool_library.NATIVE`가 아니라 `decorate()`에서 인프라 도구로 뒤에 추가되며 **`configurable: False`**로 고정되어 있습니다([tool_policy.py](../app/tool_policy.py#L156-L164)). 그래서 `tool_policy.save()`([tool_policy.py](../app/tool_policy.py#L89-L93))가 `gateway.tool_develop`의 모드 변경을 허용하지 않습니다.
- 즉, `tool_develop`을 `on_demand`로 쓰려면 **설정 가능 대상으로 열거나 기본 모드를 `on_demand`로 두는 소폭의 코드 수정**이 필요합니다.

### 3) 전환 시 트레이드오프
- **장점**: 해당 도구를 쓰지 않는 일반 대화 턴에서 입력 토큰을 크게 절감할 수 있습니다 (`tool_develop` ~6,600 + `calendar_*` ~1,950 + `tool_secure_input` ~1,190 ≈ **약 9,700 토큰 절감**).
- **단점**: 실제로 그 도구가 필요한 턴에는 모델이 `tool_search` → `tool_describe` → `tool_call`을 거쳐야 하므로 **도구 호출 왕복이 2회 늘어나고** 응답 시간이 약간 길어집니다. (자주 쓰면 `tool_auto_load` 최적화 대상이 될 수도 있습니다.)
