# MARUI (`은주영준마루이뱀톨집`) — Architecture & Developer Handoff Guide

> 이 문서는 다른 AI 에이전트나 개발자가 **MARUI** 안드로이드 스마트홈·AI 비서·대시보드 앱의 구조, 구현 내용, 외부 API 스펙, 개발 제약 사항을 빠르게 파악하고 연속적으로 개발할 수 있도록 작성된 기술 문서입니다.

---

## 1. 프로젝트 개요 및 타겟 환경

| 항목 | 내용 |
|---|---|
| **프로젝트 경로** | `/Users/yyjun.song/Desktop/LLMServer/marui` |
| **패키지명** | `com.home.edjooyyjunmarui` |
| **앱 표시 이름** | `은주영준마루이뱀톨집` (브랜드명: `MARUI`) |
| **언어 / UI 스택** | Kotlin, Android XML Layout + ViewBinding (`LinearLayout` 기반, **Jetpack Compose 미사용**) |
| **타겟 단말** | `Toss_Front` 거치형 단말 (`800×1280px`, `260dpi`, `arm64-v8a`, Android 13 / LineageOS 20) |
| **단말 하드웨어 특이사항** | - 내장 물리 마이크 없음 → 블루투스 스피커/마이크(`JBL GO`) 페어링 및 `com.google.android.tts` 사용<br>- GPS 하드웨어 없음 → Open-Meteo 지오코딩 기반 **사용자 직접 지역 검색** 지원<br>- 상시 전원 + 거치형 환경 → 대기화면(`FLAG_KEEP_SCREEN_ON`) 및 `AlarmManager` 예약 실행에 최적화 |

---

## 2. 필수 개발 규칙 및 제약 사항 (MUST FOLLOW)

1. **APK 빌드 및 단말 설치 금지**: 사용자가 직접 빌드 및 배포합니다. 에이전트가 `./gradlew assembleDebug`나 `adb install`을 임의로 실행하지 마세요.
2. **UI 레이아웃 규칙**: 모든 화면과 다이얼로그는 **XML 레이아웃 + `LinearLayout` 기반**으로 작성합니다. Jetpack Compose를 도입하지 마세요.
3. **공통 테마 시스템 사용**: 하드코딩 색상을 피하고 `paletteFor(prefs.getThemeId())`에서 반환하는 `MaruiPalette`를 사용합니다.
4. **글로벌 폰트 & 전환 애니메이션**: `themes.xml`에 전역 `serif` 폰트가 적용되어 있으며, 화면 전환 시 `applyFadeTransition()`을 사용합니다.
5. **수정 금지 파일**: 프로젝트 루트의 `TTS_API_SPEC.md`는 사용자 권한 정책상 수정하지 마세요.

---

## 3. 패키지 및 파일 구조

```text
app/src/main/
├── AndroidManifest.xml                  # 권한(INTERNET, LOCATION, RECORD_AUDIO, EXACT_ALARM, BOOT_COMPLETED) & Activity/Receiver 등록
├── java/com/home/edjooyyjunmarui/
│   ├── MainActivity.kt                  # 메인 허브 (시계, 날씨, 3개 메뉴 카드: 대시보드/스마트홈/마루이랑 대화, 앱 설정 팝업)
│   ├── ui/
│   │   ├── common/
│   │   │   ├── BaseMaruiActivity.kt     # 공통 Base Activity (무입력 대기화면 자동 진입 타이머, 커스텀 포인트 색 동기화)
│   │   │   └── CommonUi.kt              # 몰입형 전체화면, 페이드 전환, 날씨/기기/루틴 아이콘 매핑 (`deviceIconRes`, `routineIconRes`)
│   │   └── theme/
│   │       └── MaruiTheme.kt            # 7종 테마 + 커스텀 포인트 색상(`MaruiThemeConfig.customAccentColor`) 동적 오버라이드
│   ├── data/
│   │   ├── AppPreferences.kt            # SharedPreferences 중앙 저장소 (토큰, 테마, 포인트색, 위젯 바인딩, 예약, 루틴, 순서 등)
│   │   └── WeatherRepository.kt         # Open-Meteo 실시간 날씨 조회 및 도시/지역 검색(지오코딩)
│   ├── monitor/
│   │   └── MonitorActivity.kt           # 대시보드 화면 (실시간 시계, 실외 날씨, 실내 6개 위젯, 하단 빠른 제어 3슬롯)
│   ├── standby/
│   │   └── StandbyActivity.kt           # 대기화면 (MonitorActivity 상속, 상단 버튼 숨김, 화면 켜짐 유지, 더블탭 복귀)
│   ├── smarthome/
│   │   ├── SmartHomeActivity.kt         # 스마트홈 화면 (탭, 2x3 그리드, 편집 모드 드래그 순서 변경, 설정/방변경/숨김/루틴/예약)
│   │   ├── SmartHomeViewModel.kt        # 상태 관리(StateFlow), 탭 필터링(즐겨찾기/모든 기기/방/기타/숨김), 2단계 안전 토글
│   │   ├── DeviceCardAdapter.kt         # 2열 기기 카드 RecyclerView 어댑터 (편집 모드 드래그 지원)
│   │   ├── data/
│   │   │   ├── SmartHomeModels.kt       # SmartHomeDevice, DeviceCategory, DeviceControlState, SavedDeviceOnState 등
│   │   │   ├── SmartHomeProvider.kt     # 플랫폼 공통 인터페이스
│   │   │   ├── SmartHomeRepository.kt   # SmartThings + LG ThinQ 통합 조회, 방 오버라이드, 2단계 안전 토글(syncThenToggle)
│   │   │   ├── SmartThingsProvider.kt   # SmartThings REST API v1 클라이언트 (온습도/미세먼지/환기/로봇청소기/상태복원)
│   │   │   └── LgThinQProvider.kt       # LG ThinQ Connect Open API (PAT) 클라이언트
│   │   └── ui/
│   │       └── DeviceControllerDialog.kt # 기기 길게 누르기 컨트롤러 팝업 (전원/온도/모드/바람세기/청소제어/흡입력/숨기기)
│   ├── assistant/
│   │   └── AssistantActivity.kt         # '마루이랑 대화' 화면 (대화 모드/텍스트 모드 분리, 연속 음성인식, TTS, 설정 팝업)
│   ├── ai/
│   │   ├── AiGatewayClient.kt           # Private LLM Gateway 클라이언트 (Codex + Antigravity 모델 조회, 세션, 채팅, /v1/tts)
│   │   ├── AssistantToolExecutor.kt     # 클라이언트 측 AI 도구 실행기 (기기 조회/상세제어, 예약, 복합 루틴, 사용자 기본 지침)
│   │   └── MarkdownRenderer.kt          # 말풍선 마크다운 렌더링 + TTS 텍스트 정제(마크다운/이모지/URL/괄호 제거)
│   ├── schedule/
│   │   ├── ScheduleModels.kt            # DeviceSchedule 모델 (반복 요일, 1회성, 상세 옵션)
│   │   ├── ScheduleManager.kt           # AlarmManager 스케줄 등록/취소/재등록 (@Synchronized)
│   │   ├── ScheduleAlarmReceiver.kt     # 예약 시각 도달 시 백그라운드 기기 제어 실행 + 반복 재등록
│   │   ├── BootCompletedReceiver.kt     # 부팅/시간변경 시 활성 예약 자동 재등록
│   │   └── ScheduleEdit.kt              # 시간 변경 단위 검증
│   └── routine/
│       ├── RoutineStore.kt              # 기존 데이터 변환, 동작과 시각 일괄 저장
│       ├── TimeEditor.kt                # 1회·반복·상대 시간 편집
│       ├── RoutineHistory.kt            # 최근 100회 기기 명령 결과
│       ├── RoutineModels.kt             # SmartRoutine, RoutineAction (유지시간 자동꺼짐, 실행 시간 조건 포함)
│       ├── RoutineExecutor.kt           # 복합 루틴 및 단일 상세 제어 통합 실행 엔진 (SmartThings + LG ThinQ)
│       └── RoutineListDialog.kt         # 루틴 목록 원터치 실행 + 루틴/동작(시간조건·유지시간 포함) 편집 팝업
└── res/
    ├── anim/                            # marui_fade_in.xml, marui_fade_out.xml
    ├── drawable/                        # 벡터 아이콘 (조명 on/off, 환기 바람, 로봇청소기, 외출/도착 루틴, 시계, 번개 등)
    ├── layout/                          # 모든 Activity/Dialog/Item XML (100% LinearLayout 기반)
    └── values/                          # strings.xml, themes.xml (전역 serif, non-fullscreen IME 지원)
```

---

## 4. 화면 및 모듈별 상세 구현

### 4.1 공통 기반 (`BaseMaruiActivity`, `MaruiTheme`, `AppPreferences`)
- **대기 모드 자동 진입**: `BaseMaruiActivity`가 모든 터치 이벤트를 감지해 설정된 무입력 시간(`0/30/60/180/300/600초`, 기본 60초) 경과 시 `StandbyActivity`로 자동 전환합니다. (`StandbyActivity`는 `enableStandbyTimer = false`)
- **테마 & 커스텀 포인트 색상**:
  - 7종 프리셋 테마: `PURE_WHITE`, `WARM_LINEN`, `SOFT_PASTEL`, `PURE_BLACK`, `BLACK_ELECTRIC`, `IOS_LIGHT`, `IOS_DARK`
  - **커스텀 포인트 색상**: `MaruiThemeConfig.customAccentColor`가 설정되면 `paletteFor()`가 `smartHomeAccent`, `assistantAccent`, `monitorAccent`, `borderActive`, `surfaceActive`, `chipSelectedBg`를 일괄 오버라이드하고, 휘도 기반 `contrastTextFor()`로 버튼 글자색을 자동 계산합니다.
  - 메인 화면 우측 상단 `⚙️` (`dialog_theme_settings.xml`)에서 대기 시간, 12종 포인트 색상 프리셋 + HEX 직접 입력, 7종 테마를 실시간 미리보기로 변경할 수 있습니다.

### 4.2 메인 화면 (`MainActivity`)
- 상단: 집 이름(`은주영준마루이뱀톨집`), 설정(`⚙️`), 실시간 시계/날짜, 실외 날씨 요약
- 중앙 3개 메뉴 카드 (순서 고정):
  1. **대시보드** (`MonitorActivity`)
  2. **스마트홈** (`SmartHomeActivity`)
  3. **마루이랑 대화** (`AssistantActivity`)
- 앱 실행 시 `ScheduleManager.rescheduleAll(this)` 호출로 예약 알람을 재동기화합니다.

### 4.3 대시보드 & 대기화면 (`MonitorActivity`, `StandbyActivity`)
- `StandbyActivity`는 `MonitorActivity`를 상속(`isStandbyMode = true`)하여 상단 뒤로가기/새로고침/설정 버튼을 숨기고 화면을 상시 유지하며, **화면 아무 곳이나 더블탭**하면 이전 화면으로 복귀합니다.
- **실외 날씨**: Open-Meteo API 사용. 날씨 카드 길게 누르기 또는 대시보드 설정(`⚙️`)에서 도시/구 단위 직접 검색(`dialog_weather_location.xml`) 가능.
- **실내 6개 위젯**:
  - 통합 온도 카드: `거실`(대형) + 3열(`침실 | 컴퓨터방 | 게스트룸`)
  - 하단 2열 카드: `습도`, `미세먼지`
  - **길게 누르기**: 위젯 설정 팝업(`dialog_widget_settings.xml` — 값 읽어올 소스 기기 & 터치 시 제어할 기기 매핑)
  - **한 번 터치**: 연결된 제어 기기의 컨트롤러 팝업 오픈
- **하단 빠른 제어 3슬롯**:
  - `84dp` 대형 원형 아이콘 버튼 (최대 3개, 길게 누르기 또는 설정에서 편집)
  - **개별 기기** 또는 **직접 실행이 허용된 루틴(`routine:<id>`, `componentId = "__routine__"`)** 모두 등록 가능
  - 기기 슬롯 터치 시: 2단계 안전 토글 + **끄기 직전 상세 상태 저장 / 켜기 직후 이전 상태(`SavedDeviceOnState`) 자동 복원**
  - 루틴 슬롯 터치 시: `RoutineExecutor.runRoutine()`으로 즉시 또는 지연 실행 후 화면 상태 갱신
- **자동 갱신 주기**: 대시보드 설정(`⚙️`) 드롭다운에서 `사용 안 함 / 30초 / 1분 / 5분(기본) / 10분 / 30분 / 1시간` 선택 (대기화면도 동일 주기 적용).

### 4.4 스마트홈 (`SmartHomeActivity`, `SmartHomeViewModel`, `SmartThingsProvider`, `LgThinQProvider`)
- **다중 플랫폼 통합**: SmartThings PAT + LG ThinQ PAT 기기를 병렬 조회해 하나의 목록으로 통합 표시 (`SmartHomeRepository`).
- **탭 구성**: `즐겨찾기` (기본) → `모든 기기` → 방별 탭 → `기타` → `숨김` (숨김 기기가 1개 이상일 때 표시).
- **카드 인터랙션**:
  - **일반 모드**: 한 번 터치 = 2단계 안전 토글 (`GET 상태조회` → 설정 인터벌 `500~3000ms` 대기 → `POST 토글`), 길게 누르기 = `DeviceControllerDialog` 팝업, 방 배지 터치 = 기기 설정 팝업(방 변경 + 기기 숨기기/해제).
  - **편집 모드 (`★`)**: 한 번 터치 = 즐겨찾기 토글, **길게 눌러 드래그** = `ItemTouchHelper`로 2열 그리드 내 순서 자유 변경 (탭별 영구 저장).
- **지원 기기 & Capability**:
  - **조명**: `switch`, `switchLevel` (밝기 복원), `ic_light_on`/`ic_light_off`
  - **에어컨/보일러**: `thermostatCoolingSetpoint`, `thermostatHeatingSetpoint`, `airConditionerMode`, `thermostatMode`, `airConditionerFanMode`
  - **공기청정기/환기**: `airPurifierFanMode`, **`fanSpeed` (`setFanSpeed` 정수 `Int` 인자 전송)**, `thermostatFanMode`, `mode`, 전용 바람 아이콘 `ic_ventilation`
  - **삼성 로봇청소기**: `robotCleanerMovement` (`cleaning`/`idle`/`homing`), `robotCleanerCleaningMode`, `robotCleanerTurboMode` (`silence`/`off`/`on`), `switch`가 없어도 제어 가능 기기로 인식, 전용 아이콘 `ic_robot_vacuum`
  - **LG ThinQ**: `operation` 키 기반 전원 제어 및 상태 조회
- **스마트홈 설정 팝업 순서**: `SmartThings 연동` → `LG ThinQ 연동` → `상태 조회 → 제어 인터벌` (버튼 색상 스마트홈 포인트 색으로 통일).

### 4.5 마루이랑 대화 (`AssistantActivity`, `AiGatewayClient`, `AssistantToolExecutor`)
- **모드 분리 (AI 비서 설정 `⚙️`)**:
  - **대화 모드 (`voice`)**: 텍스트 입력창 숨김, 중앙 음성 버튼만 표시. 진입 시 자동 듣기 시작 → 질문 → AI 답변 → TTS 재생 완료(`MediaPlayer` / `UtteranceProgressListener`) 후 `450ms` 뒤 **자동으로 다음 음성 요청 듣기**.
  - **텍스트 모드 (`text`)**: 음성 인식/TTS 없이 키보드 입력창 + 전송 버튼 전용 채팅.

  Hardware Enter sends after composition completes. Shift+Enter inserts a line break. Each answer is one selectable text view. A mouse drag stays in the answer while touch swipes scroll the conversation.
- **LLM Gateway 연동 (`AiGatewayClient`)**:
  - 기본 URL: `https://58.232.206.129:5447` (사설 Caddy Self-Signed CA 허용 `OkHttpClient` 내장)
  - **Codex** (`GET /v1/models?details=true`, `backend="codex"`) + **Antigravity** (`GET /v1/antigravity/models?details=true`, `backend="antigravity"`) 동시 지원
  - **중요 스키마 주의사항**:
    - 세션 생성 `POST /v1/sessions` → `{"backend", "name", "model", "reasoning_effort"}`
    - 세션 옵션 변경 `PATCH /v1/sessions/{id}/options` → `{"model", "reasoning"}` (**`reasoning_effort`가 아니라 `reasoning`!**)
    - Codex는 세션 생성 후 모델/강도 변경 불가 → 변경 시 새 세션 생성 필요.
- **TTS (`POST /v1/tts`)**:
  - 서버 Edge Neural TTS MP3 재생 (`ko-KR-SunHiNeural` 선희 / `ko-KR-InJoonNeural` 인준, 속도 `-15% / +0% / +15% / +30%`), 서버 실패 시 로컬 Android `TextToSpeech`로 폴백.
  - `MarkdownRenderer.stripForTts()`가 마크다운, 이모지, URL, 괄호 부연설명을 제거한 텍스트만 읽음.
- **사용자 지정 기본 지침**: 설정에서 입력한 텍스트가 새 세션 시작 시 `[사용자 지정 기본 지침]`으로 자동 주입됨.
- **AI 도구 호출 루프 (`AssistantActivity` 최대 20회 + `AssistantToolExecutor` 30초 기기 캐시)**:
  - `ToolInstructions.kt`와 `RoutineTools.kt`에 도구 계약과 실행 경로를 정의한다. 기기 조회/직접 제어 4개, 루틴 관리 7개, 동작 편집 4개, 시각 관리 5개, 기록 조회 2개, 자동 꺼짐 타이머 3개다.
  - 앱 비서와 Marui 원격 요청의 control_device는 단일 스위치의 power=on과 duration_seconds(1~59 정수)를 함께 받는다. TimedPower.kt에서 기기와 구성 요소·계정을 고정한 채 켜기, 앱 내부 대기, 끄기를 처리한다. 모델 응답과 무관하게 끄기를 한 번 시도하며 대기 중 취소되면 곧바로 끄기를 시도한다. 시도한 명령은 같은 요청에서 동일 인자로 반복하지 않는다. 응답이 없으면 전송 여부가 불확실하므로 재전송하지 않는다. 마지막 전원은 최대 세 번 읽고 확인할 수 없으면 unknown으로 돌려준다. 앱 프로세스 종료나 네트워크 장애에 대한 실행 보장은 없다.
  - 입력에 시간 없는 즉시 제어는 저장하지 않는다. 같은 루틴에 대한 일괄 변경은 `update_routine.edits`로 검증 후 저장한다. 원격 요청 ID는 최근 128개를 보관한다.

### 4.6 직접 실행 및 시간 자동화
- `RoutineStore`는 기존 두 저장 키를 유지한다. 앱 최초 실행과 백업 복원 시 기기 예약을 1개 동작의 루틴으로 변환한다. `routine_timer_`는 내부 종료용이므로 변환에서 제외한다.
  - 루틴 관리에서 직접 실행 여부와 실행 시각을 독립적으로 설정한다. 요일은 월요일 1부터 일요일 7까지다. 시간은 기기 시간대를 사용한다. 센서 변화는 자동 실행 계기로 사용하지 않는다.
  - 정확한 알람 권한이 없으면 일반 절전 허용 알람으로 전환한다. 이 경우 실행이 지연될 수 있다.
  - 루틴 예약은 `DeviceSchedule.routineId`로 저장된 루틴을 참조한다. 수신기가 `RoutineStartJobService`에 작업을 전달하면 `takeScheduledRoutine`이 활성 상태와 회차 ID를 검사해 중복·취소된 작업을 거른다. 다음 회차를 등록하거나 1회 예약을 끈 뒤 `executeRoutine`으로 수동 시작 지연 없이 실행한다.
  - 루틴과 예약을 함께 변경할 때는 백업 복원과 동일하게 `ScheduleManager`, `RoutineStartScheduler` 순서로 잠근다.
- **복합 루틴 (`RoutineExecutor` + `RoutineListDialog`)**:
  - 여러 기기의 상세 제어 동작을 하나의 씬으로 묶어 원터치 또는 AI 음성으로 실행.
  - **유지 시간 (`durationMinutes`)**: 켜기 응답 후 `AutoOffTimers`에서 같은 제공자·기기·구성 요소의 기존 타이머를 일회성 자동 꺼짐으로 교체한다. 기존 `routine_timer_` 예약도 조회할 수 있다. 데모는 등록하지 않는다.
  - 앱 비서 및 연결된 원격 서비스는 `ToolInstructions.kt`를 공유한다. `control_device`, `control_devices`, 즉시 실행한 `run_routine`의 기기별 `timer`와 루틴 실행 기록에서 등록 결과를 확인한다. `power_applied`는 전송 응답이다. `scheduled`는 알람 요청과 저장 확인을 뜻한다. `exact_alarm=false`면 지연될 수 있다. 미확인 명령을 재전송하지 않는다.
  - `list_auto_off_timers`는 활성 목록, `include_history=true`는 최근 100건도 표시하며 `timer_id`로 한 건의 결과를 찾는다. `update_auto_off_timer`는 최신 ID와 `after_minutes`(지금부터), `add_minutes`(기존 시각에 증감), `off_at`(UTC 오프셋 포함 ISO 시각) 중 하나로 새 ID를 발급한다. `cancel_auto_off_timer`는 명시한 대기 ID만 취소한다. 두 변경 모두 전원 명령을 보내지 않는다.
  - `ScheduleAlarmReceiver`가 기존 작업 서비스에 넘기고 큐 등록 실패 시 수신기에서 시도한다. 실행 직전 ID와 시각을 검사해 한 번만 소비하고 미확인 상태를 먼저 저장한다. 끄기 시도 후 전원을 최대 세 번 읽는다. `off_accepted`와 `observed_power`는 별개다. `checked_at`은 점검 시각이다. `overdue`는 예정 시각을 넘긴 미처리 항목이다. 백업 복원, 앱 강제 종료, 통신 장애 시 실행을 보장하지 않는다. 기록은 앱에서 요청 시 조회하며 Gateway 예약이나 Instant 알림을 추가하지 않는다.
  - **실행 시간 조건 (`conditionStartHour` ~ `conditionEndHour`)**: 자정 넘김 야간(`18~06시`) 및 주간(`06~18시`) 등 시간대 조건을 만족하는 동작만 선별 실행.
  - 상단 번개 아이콘(`ic_play_scene`, 스마트홈·마루이랑 대화) 및 대시보드/대기화면 하단 슬롯에서 원터치 실행 가능.
  - 루틴 이름 기반 자동 아이콘 (`ic_routine_away` 외출, `ic_routine_arrive` 도착, `ic_ventilation` 환기, `ic_light_on` 조명, `ic_play_scene` 기본).

---

## 5. `AppPreferences` 주요 저장 키 일람

| 키 | 용도 |
|---|---|
| `auto_off_history` | 종료·취소·교체 등 최근 타이머 결과 100건. 로컬 전용 |
| `theme_id`, `custom_accent_color` | 선택 테마 ID, 사용자 커스텀 포인트 색상 (`Int`) |
| `standby_timeout_sec` | 무입력 대기화면 진입 시간 (초, 기본 60) |
| `smartthings_token`, `lg_thinq_token`, `demo_mode` | 스마트홈 플랫폼 토큰 및 데모 모드 |
| `toggle_interval_ms` | 2단계 안전 토글 대기 인터벌 (500~3000ms) |
| `favorite_device_ids`, `hidden_device_ids` | 즐겨찾기 기기 ID, 숨김 탭 전용 기기 ID |
| `custom_room_overrides`, `custom_room_names` | 사용자 지정 기기 방 매핑 및 커스텀 방 목록 |
| `device_order_by_tab` | 탭별 기기 카드 사용자 드래그 정렬 순서 (`JSONObject`) |
| `last_device_on_states` | 기기별 마지막 켜짐 상세 상태 (`SavedDeviceOnState` 맵) |
| `room_temp_sensors`, `humidity_sensor`, `dust_sensor` | 대시보드 6개 실내 위젯 소스 센서 매핑 |
| `widget_control_devices`, `monitor_quick_devices` | 대시보드 위젯 제어 기기 & 하단 빠른 제어 3슬롯(기기/루틴) |
| `monitor_refresh_interval_sec`, `custom_weather_location` | 대시보드/대기화면 자동 갱신 주기, 수동 날씨 지역 |
| `ai_gateway_url`, `ai_gateway_key`, `ai_session_*` | 공용 LLM Gateway 주소/키 및 채널별 세션 ID |
| `assistant_backend`, `assistant_model`, `assistant_reasoning_effort` | 선택 AI 백엔드/모델/추론 강도 |
| `assistant_mode`, `assistant_custom_prompt` | 대화(`voice`)/텍스트(`text`) 모드, 사용자 기본 지침 |
| `assistant_tts_enabled`, `assistant_tts_voice`, `assistant_tts_rate` | TTS 활성화, 목소리, 속도 |
| `device_schedules`, `smart_routines` | 기기 예약 목록, 복합 루틴 목록 (`JSONArray`) |

---

## 6. 기능 확장 가이드 (다음 에이전트를 위한 팁)

- **새 SmartThings 기기 Capability 추가 시**:
  1. `SmartThingsProvider.fetchDeviceControlState()`에서 capability 파싱 추가
  2. 정수형 인자가 필요한 명령이면 `DeviceControlState.fanArgIsInt` 패턴처럼 타입 플래그 활용
  3. `DeviceControllerDialog.kt`, `RoutineExecutor.kt`, `ScheduleAlarmReceiver.kt`에 명령 전송/라벨 매핑 반영
- **새 AI 비서 도구 추가 시**:
  1. `AssistantToolExecutor.kt`의 `AssistantToolCall` sealed class에 추가
  2. `buildSystemToolInstructions()`, `parseToolCall()`, `statusLabelFor()`, `execute()` 4곳 업데이트
  3. *(안내)* 시스템 지침 변경 후 사용자가 기존 세션을 초기화(`새 대화 시작`)해야 새 도구가 LLM에 즉시 인식됩니다.
- **새 기기/루틴 아이콘 추가 시**:
  - `res/drawable/`에 `28dp` (`24x24` viewport, `strokeColor="#FFFFFF"`, `strokeWidth="2.0"`) 벡터 추가 후 `CommonUi.kt` (`deviceIconRes` / `routineIconRes`)와 `MonitorActivity.kt` (`quickDeviceIconRes`)에 매핑합니다.

## Live development cards

Marui Developer opens a live progress card in the original chat. Use 작업 기록 to inspect stages. Select 작업 취소 and confirm to request a stop before publication. Wait for cancellation to be acknowledged. Ask in the original chat to resume. The same card displays the verified PR link after publication.

In assistant settings, use 개발 작업 모델 to select separate models and reasoning levels for analysis, local edits, PR implementation and independent review. The registered Mac supplies the supported choices. Changes apply on the next start or resume. 추천값 복원 resets all four. The chat also shows a detailed result.
