# 5. Android XML과 iOS 구현 설계

이 장의 파일명과 구조는 구현 제안이다. 공통 기준은 화면 ID, 한국어 문구, 저장 범위, 상태 전이와 서버 호출이다. 모바일 운영체제의 시스템 선택기·공유·권한 창은 각 플랫폼의 구성요소를 쓴다.

## 5.1 테마와 시각 기준

[ui.json](reference/ui.json)의 themes 배열을 양쪽에서 같은 순서로 사용한다. 시스템 설정은 라이트와 다크 색을 반씩 보여 준다. 선택된 항목에는 선택 표시를 주고 시스템 → 라이트 → 다크로 그룹을 나눈다. 저장한 값이 없으면 auto, 인식 불가능한 ID는 warm-paper다. 기존 값 claude/claude-dark/ocean/forest/lavender/rose/mono/midnight는 순서대로 warm-paper/charcoal-ink/nordic-mist/matcha-sage/soft-lavender/blush-peach/mono-stone/midnight-slate로 바꾼다.

|토큰|시스템 밝음 · 모노 스톤|시스템 어두움 · 로즈우드 엠버|사용처|
|---|---|---|---|
|bg|#F4F4F5|#1D1518|화면·설정 패널·코드 배경|
|surface|#FFFFFF|#281D21|상단·서랍·입력·답변 카드|
|border|#E4E4E7|#3E2E34|구분선·테두리|
|text|#18181B|#F8EFF2|기본 글자|
|muted|#71717A|#B098A1|시간·비활성·도움말|
|accent|#27272A|#E89A68|전송·강조·고양이 몸|
|accentFg|#FFFFFF|#1D1518|전송 화살표·고양이 눈과 코|
|accentSoft|#E4E4E7|#3B272B|선택·누름·고양이 귀|
|userBubble|#EAEAEC|#332429|사용자 말풍선·인라인 코드|

링크는 sRGB에서 accent 65%와 text 35%를 섞는다. 선택 글자와 accentSoft 명암비가 4.5 미만이면 링크 색으로 대체한다. 성공은 밝음 #326540/어두움 #8DCEA3, 위험은 #AD303F/#FFA1AA다. 테마에 맞춰 상태·내비게이션 바 바탕과 아이콘 명암을 동시에 바꾼다. 테마 변경으로 화면이나 카드 인스턴스를 재생성하지 않는다.

### 크기와 애니메이션

웹 기본 크기에서 CSS 1px은 Android 1dp, iOS 1pt를 비교 출발점으로 삼는다. 글자는 sp/스케일 가능한 시스템 글꼴을 사용한다. 웹의 rem 치수는 설정한 화면 크기 B를 기준으로 환산한다. em은 해당 요소 글자 크기다. OS 접근성 배율은 글자에 한 번만 반영한다. 비교 캡처는 B=16, 배율 100%다.

|구성|기준|
|---|---|
|글자|본문 시스템 고딕, 큰 제목과 설정 제목 명조 계열. 기본 행간 1.55, 읽기·입력은 `1.65 − (B − 16) × 0.012`. 카드 입력은 최소 16.|
|상단|높이 3.125B + 상단 안전 영역. 고양이 36, 중앙 터치 2.5B, 말풍선 .72B. 분할에서는 말풍선 숨김. 공통 아이콘 도형은 [icons.json](reference/icons.json)의 24 좌표계, 크기 20, 획 1.8, 둥근 끝.|
|대화|본문·작성기 최대 49B 중앙. 기록 여백은 clamp(.85B, 가로폭 3%, 2B). 사용자 폭 최대 92%, 모서리 .8B, 안쪽 세로 .55B·가로 .85B. 행 간격 B. 답변 카드 안쪽 .85em·1em, 모서리 .9B, 선 1.|
|작성기|가로 여백 clamp(.65B, 2%, 1.1B), 하단 max(.8B, 안전 영역). 모서리 .85B. 기본 입력 높이 최소 4B, 최대 가용 높이 27%. 키보드 노출 시 2.8B~22%, 하단 .45B.|
|서랍·분할|좁은 폭은 전면. 넓은 조건 A04는 min(화면 80%, clamp(20B, 35%, 24B)). 두 창 각각 50%, 중앙선 1, 교환 터치 44. 분할 시 기록 좌우 max(20, 3%).|
|설정|기본 640 이하 전면, 좌우 1B, 상하 .75B 이상과 안전 영역. 641 이상은 메뉴와 본문 각각 스크롤. 너비 min(64B, 가용폭−1.5B), 라이브러리·보관함·SDK는 72B. 높이 min(46B, 가용 높이−2B).|
|선택기|기본 모델과 같은 선택기. 필드 아래 4 간격, 최대 19B와 남는 본문 높이 중 작은 값. 부모 본문을 올려 아래로 펼친다. 선택 행 강조, 방향키·Home·End·Enter, Escape/Tab·외부 탭·리사이즈 시 닫기. 기본 OS 선택 메뉴로 대체하지 않는다.|
|동작|서랍 340ms (.17,.85,.23,1), 메뉴 열기 360ms (.24,.52,.26,1)·닫기 260ms (.35,.05,.24,1), 작성기 높이 220ms·불투명도 160ms. 동작 줄이기에서는 즉시 전환한다.|

모든 확인·편집은 제목 → 독립 스크롤 본문 → 고정 결정 영역을 사용한다. 적용·저장 등 주 동작은 오른쪽 끝, 삭제는 위험색, 좁으면 줄바꿈한다. 항목 조작에는 접근성 이름과 도움말을 준다. 아이콘을 확대하지 않고 터치 범위를 Android 48dp, iOS 44pt 수준으로 확보한다. TalkBack·VoiceOver는 선택 여부와 접힘·오류·완료를 읽으며 스트리밍 토큰마다 발표하지 않는다.

## 5.2 공통 상태와 책임

```text
AppState
  authScope, appearance, capabilityCatalog, notifications
  navigation = rootInstant + optionalConversation + overlays[]
  panes = primary, secondary?, order, focusedPane, modalOwner
  sessions[sessionId] = metadata, orderedTurnIds, pageCursor, unread
  turns[sessionId, turnId] = status, input, raw, lastEventId, reports, approvals, routes
  drafts[sessionId | newSlot] = text, attachments, plan, chosenOptions
  cards[sessionId, turnId, artifactPosition] = revision, state, display, pendingAction
  jobs[sessionId, jobId] = progress, questionId, result, finished
  settings = panel, subroute, savedSnapshot, editableCopy, dirty, revision
```

- 화면은 사용자 의도를 전달하고 현재 상태를 그린다. 네트워크, 미디어 변환, Markdown 해석은 UI 스레드 밖에서 수행한다. 관찰자는 owner·pane·session·generation을 대조한 뒤 그린다. 같은 키의 다른 창에서 온 응답이 포커스나 초안을 바꾸지 않는다.
- 세션 저장소가 진행 중 턴을 소유한다. 셀 재사용이나 창 닫힘은 해당 구독만 해제한다. 실제 중지 버튼만 cancel을 보낸다. 데이터 기준은 서버 이력·턴·카드 state다. 복귀 시 실행을 새로 제출하지 않는다.
- 로그인 갱신과 일회성 파일·알림·공유 요청은 앱 단위에서 조정한다. 결과는 호출자 ID로 돌려주며 호출자가 사라지면 민감한 임시 내용을 폐기한다.
- 렌더링은 같은 ID 행을 부분 갱신한다. 새 항목 추가, 정렬, 이미지 크기 변화, 전체화면 복원 전에 첫 가시 행 ID와 상대 위치를 잡는다. 최신 추적 중일 때만 하단을 우선한다.

## 5.3 Android 구현안

기존 `MaruiAndroid`는 applicationId `local.llmgateway.marui`, namespace `local.llmgateway.test`, Java 17, minSdk 26, compile/target 35, 버전 2.12(23)이다. 기존 로그인과 기기 기능을 유지하기 위해 Java 17을 우선 제안한다. **모든 화면과 재사용 행은 XML로 정의하고 수직·수평 LinearLayout을 기본으로 한다.** 동적 항목도 XML을 inflate한다. 이 설계에서 채팅 홈은 서버 페이지를 로드하지 않는다.

```text
activity_main.xml · LinearLayout vertical
  include view_login.xml
  FrameLayout shellHost                    겹치는 서랍·모달·교환 버튼만 담당
    LinearLayout paneRow horizontal
      FragmentContainerView primary        width=0dp weight=1
      FragmentContainerView secondary      width=0dp weight=1 또는 GONE
    include view_swap.xml
    include view_session_drawer.xml

fragment_chat.xml · LinearLayout vertical
  include view_chat_header.xml              중앙 고양이 정렬에만 FrameLayout
  RecyclerView transcript                  height=0dp weight=1
  include view_queue.xml
  include view_composer.xml                 vertical
    첨부 행과 여러 줄 EditText
    LinearLayout horizontal                 + / Plan / 가변 공간 / 모델·추론 / 전송·중지
    안내 또는 오류
  include view_service_notice.xml           서비스에서 작성기와 교체

dialog_decision.xml · LinearLayout vertical
  include view_dialog_title.xml
  FrameLayout bodyHost                     height=0dp weight=1
  include view_decision_actions.xml         안전 영역 포함
```

목록은 RecyclerView, 문서 본문은 단일 스크롤 소유자, 오버레이만 FrameLayout을 쓴다. 동일 축의 중첩 weight와 RecyclerView를 감싼 전체 ScrollView를 피한다. 값·문구·간격·버튼 스타일은 res/values로 분리한다. View Binding으로 XML ID와 코드 참조를 연결하고, 창 크기 변경은 현재 영역을 측정해 처리한다. 회전만으로 세션이나 스트림을 새로 만들지 않는다.

## 5.4 화면별 파일 대응

아래는 생성할 파일의 이름이다. 상세의 공통 행은 Android의 item_*.xml과 iOS의 재사용 셀을 공유 기준으로 둔다. iOS는 Swift와 UIKit을 제안하며 화면마다 같은 ID의 접근성 식별자를 쓴다.

|기능|Android XML|iOS 화면·구성요소|
|---|---|---|
|A01, A06|view_login, fragment_updates, view_offline|LoginViewController, UpdatesViewController, OfflineBanner|
|A02~A04|fragment_chat, view_session_drawer, item_session, item_tag, dialog_tag, dialog_rename|ChatHostController, SessionDrawerController, SessionCell, TagEditorController|
|A05|dialog_session_info, dialog_instant_guide|SessionInfoController, InstantGuideController|
|C01~C03|view_composer, dialog_model, item_queue, item_user, item_assistant, item_clarification|ComposerView, ModelPickerController, QueueCell, MessageCell, ClarificationView|
|F01~F02|item_draft_file, item_download, dialog_image|AttachmentCell, DownloadCell, ImageViewerController|
|K01~K03|item_answer, item_preview, view_card_actions, view_expense, view_secure_input, dialog_preview|AnswerCell, PreviewHostView, ExpenseView, SecureInputController, PreviewController|
|K04~K05|item_plan, item_approval, item_progress, item_job, item_schedule_result, item_optimization|PlanCell, ApprovalView, ProgressCell, JobCell, ScheduleResultCell, OptimizationCell|
|설정 공통|dialog_settings, item_setting, view_dropdown, dialog_help, fragment_editor, item_file_tree|SettingsController, OptionCell, DropdownView, HelpController, DocumentController, TreeCell|
|G01~G02|panel_common, panel_general, item_model_default, item_cache|DefaultsController, MemoryController, ModelDefaultView, CacheCell|
|G03|panel_automation, dialog_schedule, view_tool_review, panel_proactive, panel_notifications, item_run|AutomationController, ScheduleEditorController, ToolReviewView, ProactiveController, NotificationSettingsController, RunCell|
|G04|panel_services, dialog_service, dialog_binding, item_sheet|ServiceListController, ServiceEditorController, BindingPickerController, SheetCell|
|D01~D03|panel_display, panel_theme, item_theme, panel_conversation|DisplayController, ThemeController, ThemeCell, CardAppearanceController|
|L01|panel_library, panel_skill, dialog_import, item_tool, panel_tool_detail, panel_diagnostics, dialog_restore|LibraryController, SkillEditorController, ImportController, ToolCell, ToolDetailController, DiagnosticsController, RestoreController|
|V01~V02|panel_vault, dialog_vault, item_secret_field, panel_sdk|VaultController, VaultEditorController, SecretFieldCell, SDKController|
|R01~R02|panel_task_runner, view_runner_files, item_runner_file, dialog_runner_menu, panel_tool_runner|RunnerController, FileBrowserController, RunnerFileCell, FileActionsController, SlotMonitorController|

iOS의 ChatHostController는 자식 대화 컨트롤러를 수평 UIStackView에 같은 폭으로 배치한다. 각 대화는 제목·UICollectionView·작성기를 수직으로 구성한다. 화면 회전, iPad 분할 창, 키보드 높이 변화 때 실제 가용 폭으로 다시 배치한다. 뒤로 제스처가 A02와 동일한 한 단계만 소모하게 한다. UIMenu나 기본 선택기가 선택기 위치·문구를 바꾸면 별도 목록 오버레이를 쓴다.

## 5.5 기기 저장·이전

|범위|키 또는 자료|처리|
|---|---|---|
|서버|세션·고정·예약·설정·스킬·비밀값·상태가 있는 카드|동일 Gateway 키의 서버값을 다시 읽는다. 로컬 기본값으로 초기화하지 않는다.|
|기기 표시|marui-chat-theme, marui-font, marui-chat-card-width, marui-chat-card-font|처음 그리기 전 검증해 적용한다. 카드 글자 크기 키 없음은 상속이다.|
|웹 로컬|marui-session-tags-v1의 tags[]와 bindings, plan-mode:{sid}, marui-retried-turns 최근 500개|기존 웹은 로컬 저장이다. 신규 앱은 서버와 계정별 공간으로 나누며 자동 서버 동기화는 없다.|
|실행 중|작성 중 텍스트·첨부, 펼침과 스크롤, 분할, 미확정 편집|세션 이동·회전에서 유지한다. 앱 종료 후 복구를 보장하지 않는다. 미확인 쓰기 ID는 결과 대조용으로만 사용한다.|
|인증|장기 키, 채팅 쿠키, 알림 cursor|Android 기존 GatewayKeyStore와 MessageService 저장 형식 검토 후 승계. iOS 키는 Keychain, 표시 설정은 UserDefaults. 세션과 자격 증명을 분석 로그·백업에서 제외한다.|

**Android 업그레이드 제안**. 기존 앱과 같은 applicationId·서명 및 더 높은 versionCode를 사용해야 기존 데이터 승계를 시험할 수 있다. WebView localStorage는 네이티브 환경설정에서 바로 읽을 수 없다. 이전 빌드에서 동일 출처의 표시 설정·태그·Plan만 내보내는 일회성 이관 단계가 필요하다. 소유자를 확인할 수 없는 태그는 임의로 다른 키에 연결하지 않는다. 검증 → 임시 저장 → 다시 읽어 비교 → 완료 마커 순서로 처리하며 실패하면 원본을 보존한다. 웹 저장소 전체, 비밀값, 미결제 실행 요청을 복제하지 않는다. 이 단계는 아직 구현되지 않았다. iOS 최초 설치는 서버값과 표시 기본값부터 시작한다.

## 5.6 플랫폼 기능과 남은 차이

|웹 또는 기존 앱 동작|Android|iOS|
|---|---|---|
|사진·파일·폴더|기존 Photo Picker와 문서 선택 흐름, SAF 폴더, SkillFolderReader. 선택 URI를 스트림으로 읽는다.|사진 선택기, 문서·폴더 선택기와 허용된 범위의 파일 읽기. 원본 바이트와 상대경로를 검증한다.|
|저장·공유|문서 만들기, ChatImageProvider의 일시적 읽기 URI와 공유 창. 기존 이미지 8MiB, 첨부·Runner 16MiB 한도를 회귀 기준으로 둔다.|임시 파일과 내보내기·공유 창, 사진 저장 권한은 사용 시 요청한다. 공유 종료 후 정리한다.|
|키 관리·사용 안내|기본 브라우저 또는 별도 브라우저 탭에서 연다. 키를 앱으로 자동 전달한다고 가정하지 않는다.|시스템 브라우저에서 연다. 복귀 시 로그인 입력과 이전 화면을 유지한다.|
|웹 푸시·알림|기존 앱 알림 켜기/끄기와 권한 안내를 유지한다.|우선 화면 활성 중 메시지 조회와 알림 진입 경로를 구현한다. 백그라운드 동등성은 아래 추가 연동이 필요하다.|
|PWA 설치·업데이트|웹의 설치 가능/설치됨/브라우저별 안내와 서비스 워커 ‘새로고침/나중에’는 브라우저에서 유지한다. 설치된 앱에서는 설치 링크를 웹 안내로 한정하는 제안이다.|같은 원칙. 업데이트 내역과 네트워크 단절 안내는 두 플랫폼에 그대로 구현한다.|

**Android 알림**. 기존 MessageService는 알림 권한과 저장 키를 확인해 포그라운드 수신 상태를 표시한다. A/notifications에 별도 Bearer로 최초 after 없이 요청한 뒤 cursor를 저장한다. data[]의 id·body·sound·session을 사용한다. 일반 20초, 50건이면 1초 후 다음 조회, 장애는 15초부터 최대 300초까지 늘린다. 권한 해제·401/403·로그아웃 시 중지한다. 소리·무음 채널과 수신 상태를 구별한다. 최근 1시간 범위, 절전·강제 종료·재부팅의 지연 가능성을 안내한다. 알림 탭은 로그인 확인 후 해당 세션으로 한 번만 이동한다.

**iOS 알림**. 현재 채팅 API에서 브라우저 push 구독과 알림 조회를 확인했다. 네이티브 APNs 기기 등록·해제·발송 경로는 확인되지 않았다. 이를 별도 서버 작업으로 두고 키 교체·다중 기기·권한 철회·중복 방지와 탭 후 이동을 검증해야 한다. 앱이 닫힌 상태의 즉시 수신은 현 단계 완료 항목에서 제외해 기록한다.

**임의 HTML의 처리 결정**. 채팅 목록·대화·설정·일반 답변·파일·정형 카드·승인·비밀 입력은 네이티브 뷰로 구현한다. 서버가 반환하는 임의 HTML/JavaScript와 YouTube 공식 플레이어의 동작까지 유지하려면 이 콘텐츠만 격리된 WebView/WKWebView에 한정하는 방안을 제안한다. 앱 전체 페이지 로딩과 범용 네이티브 브리지는 허용하지 않는다. 네트워크 계층에서 받은 미리보기만 별도 비영속 환경에 전달하고 출처·프레임·카드 ID·허용 메서드를 검증한다. 파일 접근, 임의 네트워크, 팝업, 키·쿠키 전달을 차단한다. YouTube는 별도 플레이어 경계로 분리한다. 격리를 검증하지 못한 경우 실행을 막고 원본 링크와 사유를 제공한다.

앱 내 웹 엔진을 완전히 배제하는 경우 임의 콘텐츠를 표현할 서버 공통 카드 규격과 기존 카드 이관, 동영상 대체 경로가 선행되어야 한다. 임의 JavaScript를 XML로 자동 변환할 수 있다고 가정하지 않는다. 두 방식 모두 현재 설계 단계의 선택지이며, 제한된 호환 렌더러 사용은 사용자 확정 사항이 아니다.
