## 1. Gateway SDK 전체 목록

| 번호 | SDK | 기능 | 작업 수 |
|---|---|---|---:|
| 1 | `gateway.file.*` | Runner 파일 관리 | 9 |
| 2 | `gateway.state.*` | 도구 전용 데이터 저장 및 관리 | 6 |
| 3 | `gateway.network` | LAN 및 인터넷 직접 통신 | 1 |
| 4 | `gateway.preview` | 실시간 이미지 및 영상 미리보기 | 1 |
| 5 | `gateway.ai.infer` | 추가 AI 추론 요청 | 1 |
| 6 | `gateway.runtime` | 도구 실행 환경 및 제한 조회 | 1 |
| 7 | `gateway.progress` | 작업 진행 상황 표시 | 1 |
| 8 | `gateway.confirm` | 사용자에게 승인 요청 | 1 |
| 9 | `gateway.attachment` | 응답 첨부파일 생성 및 검증 | 1 |
| 10 | `gateway.card` | 인터랙티브 시각화 카드 게시 | 1 |
| 11 | `gateway.memory.*` | Private knowledge documents | 7 |
| | **합계** | | **30** |

## 2. SDK별 상세 기능

### ① 파일 관리 — `gateway.file.*`

| SDK | 기능 |
|---|---|
| `gateway.file.list` | 폴더 목록 조회 |
| `gateway.file.info` | 파일 정보 조회 |
| `gateway.file.read` | 파일 내용 읽기 |
| `gateway.file.input` | 현재 요청의 첨부파일 읽기 |
| `gateway.file.write` | 파일 생성 및 수정 |
| `gateway.file.copy` | 파일 복사 |
| `gateway.file.move` | 파일 이동 및 이름 변경 |
| `gateway.file.delete` | 휴지통 이동 |
| `gateway.file.attach` | Runner 파일을 대화에 첨부 |

- 일반 대화에서 사용 가능
- 모든 작업에 개별 승인 필요
- 백그라운드 실행 불가

### ② 데이터 저장 및 관리 — `gateway.state.*`

앞서 질문했던 **Gateway DB에 데이터를 저장할 수 있는 SDK**가 여기에 해당해.

| SDK | 기능 |
|---|---|
| `gateway.state.get` | 데이터 조회 |
| `gateway.state.put` | 데이터 생성 및 수정 |
| `gateway.state.delete` | 데이터 삭제 |
| `gateway.state.list` | 저장 항목 목록 조회 |
| `gateway.state.search` | 저장 항목 검색 |
| `gateway.state.history` | 변경 이력 조회 |

Gateway DB의 `tool_records` 테이블을 사용하며 다음과 같은 제한이 있어.

| 항목 | 제한 |
|---|---|
| 저장 방식 | 암호화된 JSON 객체 |
| 기본 저장 범위 | 현재 세션 |
| 공유 저장 범위 | 동일 키의 동일 도구 |
| 항목당 용량 | 32 KiB |
| 도구당 용량 | 2 MiB |
| 도구당 최대 행 수 | 6,000개 |
| 변경 이력 | 최근 6개 리비전 |
| 임의 SQL 실행 | 불가능 |

예를 들어 카메라 관리 도구가 마지막으로 설정한 위치나 사용자 지정 프리셋을 저장할 때 사용할 수 있어.

### ③ 네트워크 — `gateway.network`

- 내부 네트워크(LAN) 및 인터넷 접속
- HTTP, HTTPS, TCP, UDP, RTSP 등 직접 통신
- 외부 API 및 IoT 기기 연결
- Python 라이브러리를 활용한 프로토콜 처리

단, 동일 도구에서 파일 SDK, 상태 저장 SDK 등과 함께 사용하는 것이 제한돼.

### ④ 실시간 미리보기 — `gateway.preview`

- JPEG 이미지 연속 전송
- 카메라 실시간 영상 표시
- 일반 대화에서 사용
- `gateway.network`와 함께 사용

| 항목 | 제한 |
|---|---|
| 일반 미리보기 | 15초 |
| 스트리밍 카드 | 최대 300초 |
| 스트리밍 프레임 | 최대 3 FPS |
| 스트리밍 프레임당 크기 | 100 KiB |

### ⑤ AI 추론 — `gateway.ai.infer`

도구 실행 중 추가로 AI에게 판단이나 분석을 요청하는 기능이야.

- 실행당 1회
- 별도 사용자 승인 필요
- 입력 최대 4,096바이트
- 출력 최대 500토큰
- 제한 시간 30초

### ⑥ 실행 환경 — `gateway.runtime`

도구가 자신의 실행 환경을 조회하는 기능이야.

- 네트워크 사용 가능 여부
- 메모리 제한
- 임시 저장공간 제한
- 선언된 SDK 작업 목록

### ⑦ 진행 상황 — `gateway.progress`

도구 실행 중 대화창에 작업 진행 상황을 표시해.

- 현재 작업
- 다음 작업
- 완료 수량
- 전체 수량

### ⑧ 사용자 승인 — `gateway.confirm`

도구가 실행 도중 사용자에게 직접 확인을 요청할 수 있어.

예를 들어 **“기존에 등록된 15개 항목을 모두 삭제하시겠습니까?”**와 같은 승인 요청을 표시하고 결과를 받아 후속 작업을 결정해.

### ⑨ 첨부파일 — `gateway.attachment`

도구가 자체 생성한 데이터를 대화 첨부파일로 반환할 수 있도록 검증하고 구성해.

| SDK | 차이점 |
|---|---|
| `gateway.attachment` | 도구가 생성한 데이터를 첨부파일로 구성 |
| `gateway.file.attach` | Runner에 저장되어 있는 파일을 대화에 첨부 |

### ⑩ 시각화 카드 — `gateway.card`

- 대화창에 인터랙티브 시각화 카드 게시
- 사용자 입력 필드 구성
- 실행 버튼 구성
- 등록된 도구와 버튼 연결
- 사용자 승인 필요

현재는 연결된 독립 실행 스크립트만 카드 동작으로 연결할 수 있어.

## 3. 별도로 존재하는 내부 기능

공식 SDK 목록 23개에는 포함되지 않지만 다음 기능도 구현되어 있어.

| 기능 | 상태 | 설명 |
|---|---|---|
| `gateway.secret` | 사용 가능 | 네트워크 도구 내부에서 승인된 인증정보 참조 |
| `gateway.http` | 폐기 | `gateway.network`로 통합 |
| `gateway.media` | 폐기 | 직접 네트워크 통신 및 미디어 처리 방식으로 전환 |

`gateway.secret`은 독립적으로 선언하는 SDK가 아니며, 인증정보 사용을 선언한 네트워크 도구 내부에서만 호출할 수 있어.

## 4. 현재 SDK로 제공되지 않는 기능

| 기능 | SDK 제공 여부 |
|---|---|
| Gateway DB 임의 SQL 실행 | ❌ |
| Gateway 서버 파일 직접 접근 | ❌ |
| Runner 셸 명령 직접 실행 | ❌ |
| 다른 도구 직접 호출용 범용 SDK | ❌ |
| 에이전트 지침 직접 수정 | ❌ |
| 장기기억 직접 관리 | gateway.memory.* |
| 예약 작업 직접 등록 및 관리 | ❌ |
| 다른 세션의 대화 내역 직접 조회 | ❌ |

이 중 일부는 에이전트가 별도의 전용 도구를 통해 수행할 수 있어.

### ⑪ Private knowledge — `gateway.memory.*`

Use installed library tools in private general chats only. Declare each operation in scripts.json, test with synthetic mocks and configure access in /keys → 도구 연결 관리. Trust a reviewed skill for list, read, mkdir, create and append across all general data folders, or grant only an exact file or recursive folder such as `meetings/`. Update and delete each require separate chat consent. Never retry pending operations. Editing the skill invalidates permissions, including saved consent. Do not grant read, update or delete to a create-only tool. Use custom data folders or knowledge/. Root documents, instructions/, preferences/, memory/ and internal storage are excluded. Neither session scripts nor scheduled jobs are supported. Keep passwords and tokens out of documents.

| Operation | Arguments and result |
|---|---|
| `gateway.memory.list` | Optional folder path ending in / and offset. Returns up to 100 entries with path and revision or kind=folder. Follow next_offset when present. |
| `gateway.memory.mkdir` | Pass path to create an empty folder and parents. Existing folders return unchanged. |
| `gateway.memory.delete` | Pass one file path and expected_revision from list or read on explicit request. Linked files and stale revisions fail. History retains the previous text. No recursive deletion. |
| `gateway.memory.read` | Pass path and optional character offset. Follow next_offset until null, passing the initial revision as expected_revision. Each page has up to 4096 characters. |
| `gateway.memory.create` | Pass path and content together. Creates parents. Use YAML description front matter under knowledge/. Fails if the file exists. |
| `gateway.memory.append` | Pass path and content including any newline. Optional expected_revision. Requires an existing document. |
| `gateway.memory.update` | Pass path, full content and expected_revision. On conflict read again and reconcile with the user. |

Bind the completion action of gateway.card to the registered tool ID and version. For a validated integer field called steps and an existing document, the handler can be:

```python
def run(request, operation):
    steps = request["arguments"]["steps"]
    receipt = operation("gateway.memory.append", path="knowledge/운동기록.md",
                        content=f"- {steps} steps\n")
    return {"status": receipt["status"], "revision": receipt["revision"]}
```

The Gateway commits one write per path per job or card action. Retrying identical arguments returns the original receipt with replayed=true. A changed submission on the same action fails. Use a new card for another record. Show status in the same card and never submit during rendering or restoration. A permission failure requires administrator review.
