# Marui 네이티브 채팅 앱 설계서

> 이 문서와 reference, 화면 자료, ZIP은 최초 설계 당시의 기록입니다. 2026년 12월 28일 이후 대화와 알림은 [네이티브 앱 안내](../../MaruiAndroidNative/README.md)와 [현재 API](../../client-dev.md)를 따릅니다.

2026년 12월 21일 15시 14분 KST 기준 · Android 우선 구현, iOS 공통 동작 기준

**첫 버전의 목표는 기존 사용자가 같은 위치에서 같은 조작으로 같은 결과를 얻는 것이다.** Android는 XML과 LinearLayout 중심의 네이티브 화면으로 만든다. iOS도 아래 화면 ID와 상태 전이, 서버 계약, 검수 시나리오를 사용한다. 현재 단계는 설계이며 앱 구현과 배포는 포함하지 않는다.

## 설계서 읽는 순서

|문서|구현자가 확인할 내용|
|---|---|
|[1. 대화 화면과 사용자 동작](01-chat.md)|로그인, 고양이, 서랍, 태그·분할, 세션, 작성·대기·중지, 서비스와 기록|
|[2. 설정 전체 목록](02-settings.md)|4개 그룹의 12개 진입 메뉴, 저장 시점, 조건부 항목, 범위와 실패 처리|
|[3. 첨부·카드·승인](03-cards.md)|첨부 변환, 미디어, 시각화, 외부 저장, 보안 입력, Plan·도구 승인|
|[4. 클라이언트와 Gateway](04-protocol.md)|로그인 쿠키, 요청 예시, SSE, 복구와 중복 방지, 설정별 호출|
|[5. Android XML과 iOS 구현 설계](05-platform.md)|테마·치수·동작, 화면별 XML과 UIKit 대응, 데이터 승계, 플랫폼 차이|
|[6. 구현 순서와 인수 검수](06-acceptance.md)|단계별 종료 조건, 공통 검수 30건, 확인 기록과 미검증 범위|
|[화면 모음](screens/README.md)|모의 데이터로 렌더링한 모바일·분할 화면 38장|
|[HTTP 경로 색인](reference/routes.md)|98개 경로에서 메서드별 124개 항목, 쿼리·본문 유형·서버 근거|

## 핵심 화면 흐름

```text
저장한 키 확인 ── 연결 필요 → Gateway 키 입력 / 발급
       └ 연결 성공 → 알림·링크 대상 또는 Instant
                         ├ 고양이 → 새 일반 대화 → 첫 전송 → 세션 생성
                         ├ 목록 → 현재 / 고정 / 태그 / 일반 / 서비스 → 분할
                         ├ 정보 → 예약 / 사용량 / 분기 또는 Instant 기록 삭제
                         └ 목록 하단 → 설정 / 업데이트 / 안내 / 키 관리
```

일반·Instant는 작성 가능하고 지침과 장기기억을 공유한다. 서비스 세션은 실행 기록과 편집을 제공한다. 설정은 기기 표시값, 키별 설정, 세션별 상태, 서비스별 문서로 나누어 관리한다. 외부 실행의 접수와 실제 완료를 구별한다.

## 구현 전에 알아둘 결정

- **기존 동작**은 웹 채팅 `/conversions`와 `/marui`, Android 2.12의 연결·파일·알림 기능을 기준으로 했다. 운영자 키 관리와 서버 안내는 별도 사이트로 연결한다. 브라우저 전용 PWA 기능은 플랫폼별 대응을 기록했다.
- **제안**은 Android Java 17과 XML, iOS Swift와 UIKit이다. 각 플랫폼의 네이티브 화면에서 같은 API를 직접 사용한다. 임의 HTML과 공식 영상 플레이어만 제한된 렌더러에 두는 안은 확정 전이다. 웹 엔진을 전혀 쓰지 않는 조건이라면 카드 규격 변경이 선행되어야 한다.
- **추가 연동**은 iOS 백그라운드 푸시와 기존 Android WebView 로컬 설정 이관이다. 서버에 있는 대화·설정과 기기에만 있는 태그·테마가 자동으로 함께 이전된다고 가정하지 않는다.

## 구현용 자료

- [ui.json](reference/ui.json)에는 20개 테마의 9색, 태그 8색, 환영·입력 문구, 진행 단계, 일반 오류 120개와 상호작용 오류 24개가 있다.
- [controls.json](reference/controls.json)은 index.html에서 추출한 정적 요소 649개다. line·parent·id·type·inputType과 접근성 이름, 도움말, 초기 숨김·제한값을 담는다. 숨김 요소도 포함되며 동적 화면은 본문 규칙을 따른다.
- [icons.json](reference/icons.json)에는 공통 동작 아이콘 30개의 벡터 경로와 고양이 원본 도형이 있다. 고양이는 body·shine=accent, ear=accentSoft, eye·nose·line=accentFg, cheek=accentFg 55%로 그린다.
- [requests.json](reference/requests.json)은 요청 데이터와 53개 스키마를 담은 개발용 OpenAPI 발췌다. 모든 응답을 형식화한 문서는 아니다. [sources.sha256](reference/sources.sha256)은 기준 파일 목록이다.

## 원본을 찾는 방법

실제 소스 루트는 `~/Desktop/LLMServer`다. 웹은 `server/app/chat_web`, 공통 색상·아이콘은 `server/app/key_web`, HTTP는 `server/app/main.py`와 `server/app/schedules.py`, 앱은 `MaruiAndroid/app/src/main`에 있다. 이 설계서의 참조 경로는 이 구조를 기준으로 한다.

|기능|원본에서 찾을 지점|
|---|---|
|A01~A06|app.js의 connect, renderSessions, createChatPanes, syncSessionHistory, handleChatBack, renderDetails와 updates.js|
|C01~C03|updateControls, sendMessage, startBackgroundTurn, renderQueuedTurns, followHistoryGestures, renderHistoryPage|
|F01~F02, K01~K05|prepareAttachment, appendDownloads, presentFinalAnswer, runCardMessage, expenseCard, approvalCard, watchPlan, refreshToolJobs|
|G01~G04|saveCommonSettings, saveInstant, loadWorkspaceTree, applyServiceRecordToEditor, schedules.js|
|D01~D03|theme.js, style.css, renderThemeOptions, applyFontSize, applyCardFont|
|L01, V01~02, R01~02|skills.js, loadToolLibrary, vaultSettings, sdkBrowser, runner.js|
|기기 연결|MainActivity, GatewayKeyStore, GatewayClient, MessageService, SkillFolderReader, ChatImageProvider|
